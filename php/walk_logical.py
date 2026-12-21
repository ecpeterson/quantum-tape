"""Exact five-wire evolution through a noisy, adaptive distillation attempt.

Keep separate physical and controller Pauli frames. Every pre-check
operation permutes computational basis labels or adds an eighth-root
phase. Even a missed S changes only those phases. The four X measurements
can then require a *joint* Born draw, leaving a conditional state on D0.
Only that final projection uses floating point.
"""

from functools import lru_cache

import numpy as np

from .walk_program import BODY, PAIRS, split_action
from .walk_route import MACROS

_BASIS = np.arange(32, dtype=np.uint8)
_ROOT = np.exp(1j * np.pi / 4)
_OMEGA = _ROOT ** np.arange(8)
_WALSH = np.array([[(-1) ** (i & j).bit_count() for j in range(16)] for i in range(16)])


@lru_cache(maxsize=12)
def _permutations(op):
    """The self-inverse basis permutation and its action on Z masks."""
    a = 1 << int(op[-1])
    b = a << 1
    if op.startswith("SWAP"):
        flip = ((_BASIS & a) != 0) ^ ((_BASIS & b) != 0)
        perm = _BASIS ^ (flip.astype(np.uint8) * (a | b))
        return perm, perm
    c, t = (a, b) if op.startswith("CX") else (b, a)
    return _BASIS ^ ((_BASIS // c) & 1) * t, _BASIS ^ ((_BASIS // t) & 1) * c


def _paulis(packet, op, consume):
    """Combine the walk signs with the extra signs of the active operation."""
    x = packet[:, :5] @ (1 << _BASIS[:5])
    z = packet[:, 5:10] @ (1 << _BASIS[:5])
    if op in PAIRS:
        shift = int(op[-1])
        x ^= (packet[:, 10] | packet[:, 11] << 1) << shift
        z ^= (packet[:, 12] | packet[:, 13] << 1) << shift
    elif op in ("T", "T+Y", "S", "FIX"):
        x ^= (packet[:, 12] & consume) << 4
        z ^= (packet[:, 11] & consume) << 4
    return x, z


class LogicalBatch:
    """One adaptive job per row, all following the same lap clock.

    physical and decoded use the fourteen columns of walk_bus.pack_signs
    in increasing bit order. physical is the true conditional instrument,
    decoded is the controller's inference. They can differ on every lap.
    A paired gate's byproducts and a resource's b,x may equivalently be
    folded into the first ten columns before calling apply().

    x and z are the controller's masks. need_s is its pending decision.
    checks packs the four corrected X readouts, low bit D1. wrong_s counts
    requests differing from the sign of the actual T instrument in the
    incoming physical X frame. A wrong request does not terminate the shot.
    fidelity is the overlap squared with |T> after applying the controller
    frame, NaN before the release decision or for a discarded candidate.
    """

    def __init__(self, shots, seed=None):
        if shots < 1:
            raise ValueError("need at least one shot")
        self.shots = shots
        self._rng = np.random.default_rng(seed)
        self._phase = np.zeros((shots, 32), dtype=np.uint8)
        self._output = None
        self._released = None
        self._y = self._true_y = None
        self._true_x = np.zeros(shots, dtype=np.uint8)
        self._true_z = np.zeros(shots, dtype=np.uint8)
        self.x = np.zeros(shots, dtype=np.uint8)
        self.z = np.zeros(shots, dtype=np.uint8)
        self.need_s = np.zeros(shots, dtype=bool)
        self.wrong_s = np.zeros(shots, dtype=np.uint8)
        self.checks = np.zeros(shots, dtype=np.uint8)
        self.fidelity = np.full(shots, np.nan)

    def _project(self, physical, decoded):
        """Measure D1..D4 together and retain the normalized survivor."""
        # Index 2*j + b means four-wire input j and surviving bit b.
        state = _OMEGA[self._phase].reshape(self.shots, 16, 2)
        amplitudes = (_WALSH @ state) / np.sqrt(32 * 16)
        p = np.sum(np.abs(amplitudes) ** 2, axis=2)
        # Exact cancellations of eighth roots may leave numerical dust.
        p[p < 1e-25] = 0
        # Other wires' true X byproducts change only the global phase of
        # a selected branch. Their Z byproducts reorder the X sectors.
        signs = self._true_z >> 1
        ordered = np.take_along_axis(p, signs[:, None] ^ _BASIS[:16], axis=1)
        cdf = np.cumsum(ordered, axis=1)
        draws = self._rng.random(self.shots) * cdf[:, -1]
        outcomes = (cdf <= draws[:, None]).sum(axis=1).astype(np.uint8)
        m = outcomes ^ signs
        row = np.arange(self.shots)
        self._output = amplitudes[row, m] / np.sqrt(p[row, m, None])

        actual = (outcomes[:, None] >> _BASIS[:4]) & 1
        inferred = actual ^ physical[:, 10:14] ^ decoded[:, 10:14]
        physical[:, 10:14] = actual
        decoded[:, 10:14] = inferred
        self.checks = (decoded[:, 10:14] @ (1 << _BASIS[:4])) ^ (self.z >> 1)
        self._true_x &= 1
        self._true_z &= 1
        self.x = (self.x & 1) ^ 1  # Convert the ideal T dagger output to T.
        self.z &= 1

    def _score(self):
        # X^x Z^z acts on the one surviving wire, up to global phase.
        x = (self._true_x ^ self.x) & 1
        z = (self._true_z ^ self.z) & 1
        row = np.arange(self.shots)
        overlap = (
            self._output[row, x] + _ROOT.conjugate() * (1.0 - 2.0 * z) * self._output[row, x ^ 1]
        )
        f = np.abs(overlap) ** 2 / 2
        f[f < 1e-14] = 0
        f[f > 1 - 1e-14] = 1
        self.fidelity = np.where(self._released, f, np.nan)
        self.x[~self._released] = self.z[~self._released] = 0

    def discard_x(self):
        """Draw D0's physical X bit before EXIT, used only on rejected rows.

        A caller discards the other rows' draws without collapsing those
        survivors. Fold the subsequent REJECT walk into the X readout label.
        """
        if self._output is None or self._released is not None:
            raise ValueError("sample a discard between CHECK and EXIT")
        minus = np.abs(self._output[:, 0] - self._output[:, 1]) ** 2 / 2
        m = (self._rng.random(self.shots) < minus).astype(np.uint8)
        return (m ^ self._true_z)[:, None]

    def apply(self, op, physical, decoded, raw_z=None):
        """Execute a lap. FIX and EXIT can mix the two branches within one batch.

        T accepts a vector of raw seed Z faults. At CHECK supply the readout
        error in physical[:,10:14] and the predicted error in decoded[:,10:14].
        Those columns are replaced in place with the actual and inferred
        readouts, respectively, by XORing in the newly generated raw report.
        All other packet fields are untouched. PARK can supply a final
        receiver correction after EXIT.
        """
        if physical.shape != (self.shots, 14) or decoded.shape != physical.shape:
            raise ValueError("expected one 14-bit packet per shot")
        if self._output is not None and op not in (
            "WAIT_OUT",
            "WAIT",
            "EXIT",
            "ACCEPT",
            "REJECT",
            "PARK",
        ):
            raise ValueError("only D0 survives CHECK")
        if self._output is None and op in ("EXIT", "ACCEPT", "REJECT", "PARK"):
            raise ValueError("output operation before CHECK")
        p = physical.astype(np.uint8, copy=False)
        q = decoded.astype(np.uint8, copy=False)
        dock, macro = split_action(op)
        if dock and macro:
            # The injection acts on the old D4, which the route moves to D3.
            # End-of-lap byproducts (columns 0..9) already use output slots.
            # Columns 10..12 still refer to the resource on the input side.
            before, inferred = np.zeros_like(p), np.zeros_like(q)
            before[:, 10:13] = p[:, 10:13]
            inferred[:, 10:13] = q[:, 10:13]
            self.apply(dock, before, inferred)
            self.apply(macro, p, q)
            return
        consume = self.need_s if op == "FIX" else 1
        px, pz = _paulis(p, op, consume)
        dx, dz = _paulis(q, op, consume)
        if self._output is not None:
            for mask in px, pz, dx, dz:
                mask &= 1

        if op in PAIRS or op in MACROS:
            # Each factor is self-inverse. Applying them in circuit order
            # pulls phases back by the inverse route and pushes frames
            # forward. The lap's joint byproducts are added only once below.
            gates = BODY[:-1] if op in MACROS else (op,)
            for gate in gates:
                xp, zp = _permutations(gate)
                self._phase = self._phase[:, xp]
                self._true_x, self._true_z = xp[self._true_x], zp[self._true_z]
                self.x, self.z = xp[self.x], zp[self.z]
        elif op in ("T", "T+Y", "S", "FIX"):
            # Commute the diagonal through the incoming X frame. Up to
            # global phase, a XOR x selects the sign of the rotation.
            sign = p[:, 10] ^ (self._true_x >> 4)
            branch = q[:, 10] ^ (self.x >> 4)
            if op in ("T", "T+Y"):
                faults = 0 if raw_z is None else np.asarray(raw_z, dtype=np.uint8)
                power = 1 + 4 * faults
                self.need_s = branch.astype(bool)
                self.wrong_s += sign ^ branch
            else:
                if self._y is None:
                    raise ValueError("missing Y source")
                power = (2 + 4 * self._true_y) * consume
                dz ^= ((branch ^ self._y) & consume) << 4
            self._phase[:, 16:] += np.where(sign, 8 - power, power).astype(np.uint8)[:, None]
            self._phase[:, 16:] &= 7
        elif op == "INIT":
            # X byproducts of the initial |+> states are free.
            px.fill(0)
            dx.fill(0)
        elif op not in (
            "DUMP",
            "WAIT",
            "WAIT+Y",
            "WAIT_OUT",
            "CHECK",
            "EXIT",
            "ACCEPT",
            "REJECT",
            "PARK",
        ):
            raise ValueError(f"unknown action {op}")

        self._true_x ^= px
        self._true_z ^= pz
        self.x ^= dx
        self.z ^= dz
        if op in ("WAIT+Y", "T+Y"):
            self._true_y = p[:, 13].copy()
            self._y = q[:, 13].copy()
        if op in ("S", "DUMP", "FIX"):
            self._true_y = self._y = None
            self.need_s = np.zeros(self.shots, dtype=bool)
        if op == "CHECK":
            self._project(p, q)
            physical[:, 10:14] = p[:, 10:14]
            decoded[:, 10:14] = q[:, 10:14]
        if op in ("ACCEPT", "REJECT", "EXIT"):
            self._released = (
                self.checks == 0
                if op == "EXIT"
                else np.full(self.shots, op == "ACCEPT", dtype=bool)
            )
        if self._released is not None:
            self._score()
