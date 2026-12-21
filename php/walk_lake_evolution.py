"""Continuous five-wire frames and a separate conditional-operator oracle.

Only the estimated lane and known byproduct are computer state. The truth
lane, rows, exponents and complex amplitudes serve the simulator and scorer.
"""

from cmath import exp, pi
from math import isclose, sqrt

import numpy as np

from .walk_lake_machine import carry_gate
from .walk_lake_program import CX04, IDENTITY, rows_after

_ROOTS = tuple(exp(1j * k * pi / 4) for k in range(8))
_ZERO = np.array([1, 0])
_PLUS = np.array([1, 1]) / sqrt(2)
_RESETS = {"Z": _ZERO, "X": _PLUS, "Y": np.array([1, 1j]) / sqrt(2)}
_MAGIC = np.array([1, _ROOTS[1]]) / sqrt(2)


def _labels(rows):
    return [
        sum(((r & x).bit_count() & 1) << i for i, r in enumerate(rows))
        for x in range(32)
    ]


def _monomial(rows, amplitudes):
    op = np.zeros((32, 32), dtype=complex)
    op[_labels(rows), np.arange(32)] = amplitudes
    return op


def _strip_resource(out):
    """Remove the factory's X and Z discrepancies from its amplitudes once."""
    a, b = out.amplitudes[::-1] if out.x else out.amplitudes
    return a, -b if out.z else b


def _on_wire(wire, frame):
    """Embed a two-bit X + 2Z frame in the full X0..4, Z0..4 word."""
    return ((frame & 1) | ((frame & 2) << 4)) << wire


def _apply(op, wire, matrix):
    """Left-multiply a branch by one two-by-two operator on the output."""
    pairs = op.reshape(-1, 2, 32 << wire)
    pairs[:] = matrix @ pairs


def read_flip(frame, x_mask):
    """X readout sees Z discrepancies. Z readout sees X discrepancies."""
    return ((frame >> 5) & x_mask) | (frame & (31 ^ x_mask))


class Evolution:
    """Ideal and realized branches up to global phase, followed by Paulis.

    The first H, projection or conditional Pauli promotes the sparse
    representation to full operators. Keep unnormalized Kraus operators
    for the data measurements so their probabilities are available for
    arbitrary inputs. No dense state enters the frame update or controller.
    """

    def __init__(self):
        self.frames = [0, 0]
        self.known = 0
        self.rows = IDENTITY
        self.powers = [0] * 32
        self.amplitudes = [1 + 0j] * 32
        self._ideal = self._actual = None
        self._projected = False

    @property
    def operator(self):
        """Ideal branch matrix in little-endian wire order (output, input)."""
        if self.rows is None:
            return self._ideal.copy()
        return _monomial(self.rows, [_ROOTS[p] for p in self.powers])

    def _realized(self):
        return (
            self._actual if self.rows is None else _monomial(self.rows, self.amplitudes)
        )

    def _promote(self):
        if self.rows is not None:
            self._ideal = self.operator
            self._actual = self._realized()
            self.rows = self.powers = self.amplitudes = None

    def corrected_operator(self):
        """Realized matrix after output-frame removal, up to a global phase."""
        op = self._realized()
        x, z = self.residual & 31, self.residual >> 5
        signs = np.array([(-1) ** (y & z).bit_count() for y in range(32)])
        return (signs[:, None] * op)[np.arange(32) ^ x]

    def read_probabilities(self, label, x_mask):
        """Simulated physical product measurement before the last read faults.

        Start with the realized branch and its *true* Pauli, never the
        tracked estimate. The simulator input is a computational basis label.
        """
        state = self._realized()[:, label].copy()
        for i in range(5):
            if x_mask >> i & 1:
                pairs = state.reshape(-1, 2, 1 << i)
                a, b = pairs[:, 0], pairs[:, 1]
                pairs[:, 0], pairs[:, 1] = (a + b) / sqrt(2), (a - b) / sqrt(2)
        flip = read_flip(self.known ^ self.frames[0], x_mask)
        weights = abs(state[np.arange(32) ^ flip]) ** 2
        norm = weights.sum()
        if norm == 0:
            raise ValueError("no support on this measurement branch")
        return weights / norm

    def branch_probability(self, label):
        """Joint probability of the retained data projections for input label."""
        state = self._realized()[:, label]
        return float(np.vdot(state, state).real)

    def projection_probability(self, label, wire, basis):
        """Conditional probability of one, before either frame or meter flips."""
        state = self._realized()[:, label].reshape(-1, 2, 1 << wire)
        a, b = state[:, 0], state[:, 1]
        if basis in ("X","Y"):
            if basis=="Y":
                b=-1j*b
            a, b = a + b, a - b  # common normalization cancels in the ratio
        elif basis != "Z":
            raise ValueError("expected X, Y or Z measurement")
        w0, w1 = np.vdot(a, a).real, np.vdot(b, b).real
        if w0 + w1 == 0:
            raise ValueError("no support on this measurement branch")
        return float(w1 / (w0 + w1))

    def project(
        self,
        wire,
        basis,
        bit,
        reset,
        packet,
        *,
        resource=None,
        resource_frames=None,
        teleport=0,
    ):
        """Keep one unframed measurement branch and replace the measured wire.

        The caller handles the old lifetime's measurement sign in bit 10.
        The low ten packet bits concern survivors and the fresh lifetime.
        The T transfer uses X + 2Z for each incoming resource frame and for
        the two raw teleportation byproducts.
        """
        if basis not in ("X","Y","Z") or bit not in (0, 1):
            raise ValueError("expected a binary Pauli outcome")
        if (
            reset == "T"
            and resource is None
            and resource_frames is None
            and not teleport
        ):
            # The raw launcher already supplied both Pauli lanes in the
            # packet. Even a silent seed strike lives there exactly once.
            ideal = actual = _MAGIC
            resource_frames = (0, 0)
        elif reset == "T":
            if resource is None or resource_frames is None:
                raise ValueError("missing T state or its frames")
            amp = np.asarray(_strip_resource(resource))
            norm = np.linalg.norm(amp)
            if not norm:
                raise ValueError("zero T resource")
            ideal, actual = _MAGIC, amp / norm
        elif reset in _RESETS:
            if resource is not None or resource_frames is not None or teleport:
                raise ValueError("resource transfer requires a T reset")
            ideal = actual = _RESETS[reset]
            resource_frames = (0, 0)
        else:
            raise ValueError("unknown reset state")

        self._promote()
        if basis in ("X","Y"):
            bra = np.array([1, (-1) ** bit * (-1j if basis=="Y" else 1)]) / sqrt(2)
        else:
            bra = _ZERO[::-1] if bit else _ZERO
        _apply(self._ideal, wire, np.outer(ideal, bra))
        _apply(self._actual, wire, np.outer(actual, bra))
        self._projected = True
        keep = ~_on_wire(wire, 3)
        self.known = (self.known & keep) ^ _on_wire(wire, teleport)
        for lane in range(2):
            self.frames[lane] = (
                (self.frames[lane] & keep)
                ^ (packet[lane] & 1023)
                ^ _on_wire(wire, resource_frames[lane])
            )

    def conditional_pauli(self, wire, axis, enabled, packet):
        """Change the logical frame while the physical patch keeps walking."""
        if axis not in ("X", "Z"):
            raise ValueError("expected an X or Z correction")
        if enabled:
            self._promote()
            pauli = np.array([[0, 1], [1, 0]]) if axis == "X" else np.diag([1, -1])
            _apply(self._ideal, wire, pauli)
            _apply(self._actual, wire, pauli)
            self.known ^= _on_wire(wire, 1 if axis == "X" else 2)
        self.route(None, packet)

    def _route_operator(self, gate):
        if gate[0] == "H":
            self._promote()
            for op in self._ideal, self._actual:
                # Pair output rows that differ only on the addressed wire.
                blocks = op.reshape(-1, 2, 1 << gate[1], 32)
                a, b = blocks[:, 0], blocks[:, 1]
                blocks[:, 0], blocks[:, 1] = (a + b) / sqrt(2), (a - b) / sqrt(2)
        elif self.rows is None:
            labels = _labels(rows_after(IDENTITY, gate))
            for op in self._ideal, self._actual:
                op[labels] = op.copy()
        else:
            self.rows = rows_after(self.rows, gate)

    def route(self, gate, pair):
        """Transport both lanes even through walking memory."""
        if gate is not None:
            self.known = carry_gate(gate, self.known)
            self._route_operator(gate)
        for lane, packet in enumerate(pair):
            frame = self.frames[lane]
            self.frames[lane] = (carry_gate(gate, frame) if gate else frame) ^ packet

    def dock(self, out, actual, j, inverse, factory_z, port, consumer):
        """Absorb a signed resource and FIX. The caller handles subsequent gates."""
        if factory_z[0] ^ factory_z[1] != out.z:
            raise ValueError("factory Z lanes disagree with accepted resource")
        # Remove the discrete frame once. The X has entered the selector.
        # Carry Z through the real frames so it reaches subsequent requests.
        r = _strip_resource(out)
        if not isclose(abs(r[0]), abs(r[1]), abs_tol=1e-12, rel_tol=0) or not r[0]:
            raise ValueError("fair dock coins require an equatorial factory output")
        odd = (1j**j) * r[1 - actual] / r[actual]
        if inverse and j:
            odd = -odd
        # The known X is included on both sides of the ZZ comparison.
        # It still acquires Z when carried through the physical S.
        known_x = (self.known >> 4) & 1
        self.known ^= (j & (inverse ^ known_x)) << 9
        power = -1 if inverse else 1
        if self.rows is None:
            self._ideal[16:] *= _ROOTS[power]
            self._actual[16:] *= odd
        else:
            for x in range(32):
                if (self.rows[4] & x).bit_count() & 1:
                    self.amplitudes[x] *= odd
                    self.powers[x] = (self.powers[x] + power) % 8
        for lane in range(2):
            x4 = (self.frames[lane] >> 4) & 1
            z = factory_z[lane] ^ (port[lane] >> 1 & 1) ^ (j & x4)
            self.frames[lane] ^= z << 9
        # Bit 10 belongs to the already consumed ZZ selector.
        self.route(CX04, [packet & 1023 for packet in consumer])

    @property
    def residual(self):
        return self.frames[0] ^ self.frames[1]

    def fidelity(self):
        """Conditional branch overlap, excluding the probability of that branch.

        After projection this compares the two normalized Choi vectors for
        the same retained bits. It cannot score the classical outcome law.
        """
        if self.rows is None:
            actual = self.corrected_operator()
            overlap = np.vdot(self._ideal, actual)
            norm = np.vdot(actual, actual).real
            reference = (
                np.vdot(self._ideal, self._ideal).real if self._projected else 32
            )
            if not (norm and reference):
                raise ValueError("zero Kraus operator has no normalized overlap")
            return min(1.0, float(abs(overlap) ** 2 / (reference * norm)))
        if self.residual & 31:
            return 0.0  # Every basis vector misses its intended output.
        z_input = 0
        for i, row in enumerate(self.rows):
            if self.residual >> (i + 5) & 1:
                z_input ^= row
        overlap = sum(
            _ROOTS[-power] * amp * (-1 if (x & z_input).bit_count() & 1 else 1)
            for x, (amp, power) in enumerate(zip(self.amplitudes, self.powers))
        )
        norm = sum(abs(amp) ** 2 for amp in self.amplitudes)
        return min(1.0, abs(overlap) ** 2 / (32 * norm))
