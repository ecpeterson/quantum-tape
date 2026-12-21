"""§4.3. Physical reference for a concrete level-one Steane realization.

This is a cross-check for the encoded ring. It expands *every* data block
to seven physical lanes and reuses one seven-qubit work block. The encoder
circuit is shared with the compact model. Syndrome extraction, Hamming
decoding, transversal gates and magic-state injection are evaluated here
directly on physical qubits. Use small circuits with few entangled blocks.

Indices are zero-based. Block i starts at 7*i. Measurement masks put lane
zero in the least significant bit. Magic inputs and fresh encoders are ideal
unless a fault is introduced explicitly. No ancilla verification is assumed.
"""

from copy import deepcopy

from .s4_3_steane import encoder
from .state import State


def _correction(word: int) -> int:
    """XOR the Hamming columns with nonzero measured bits, then flip one lane."""
    column = 0
    for lane in range(7):
        if word >> lane & 1:
            column ^= lane + 1
    return 1 << (column - 1) if column else 0


def _decode(word: int) -> int:
    # All simplex words have even weight. Their complements have odd weight.
    return (word ^ _correction(word)).bit_count() & 1


def _cx(state: State, control: int, target: int) -> None:
    state.h(target)
    state.cz(control, target)
    state.h(target)


def _encode(state: State, start: int, *, inverse=False) -> None:
    gates = encoder()
    for op, *args in reversed(gates) if inverse else gates:
        if op == "H":
            state.h(start + args[0])
        elif op == "CX":
            _cx(state, start + args[0], start + args[1])
        else:
            raise ValueError(f"unexpected encoding gate {op}")


class SteaneReference:
    """Start in |0_L> on n blocks. .state holds the expanded physical state."""

    def __init__(self, n: int, *, seed=0, max_terms=262144):
        if not isinstance(n, int) or n < 1:
            raise ValueError("expected a positive number of data blocks")
        self.n = n
        self.ancilla = 7 * n
        self.state = State(self.ancilla + 7, seed=seed, max_terms=max_terms)
        for i in range(n):
            _encode(self.state, 7 * i)

    def _start(self, i):
        if not isinstance(i, int) or not 0 <= i < self.n:
            raise IndexError("invalid data block")
        return 7 * i

    def _measure(self, start, *, x_basis=False):
        """Destructive physical measurement, leaving all seven lanes clean."""
        word = 0
        for lane in range(7):
            q = start + lane
            if x_basis:
                self.state.h(q)
            word |= self.state.reset(q, 0) << lane
        return word

    def reset(self, i, value=1):
        """Return the decoded Z result, then encode a fresh basis state."""
        if value not in (0, 1):
            raise ValueError("expected a bit")
        base = self._start(i)
        bit = _decode(self._measure(base))
        if value:
            self.state.x(base)
        _encode(self.state, base)
        return bit

    def fault(self, i, lane, pauli):
        """Apply a single physical Pauli, discarding any overall phase."""
        if not 0 <= lane < 7 or pauli not in ("I", "X", "Y", "Z"):
            raise ValueError("expected a lane in [0, 7) and a Pauli")
        q = self._start(i) + lane
        if pauli in ("X", "Y"):
            self.state.x(q)
        if pauli in ("Z", "Y"):
            self.state.z(q)

    def _apply(self, i, x=0, z=0):
        base = self._start(i)
        for lane in range(7):
            if x >> lane & 1:
                self.state.x(base + lane)
            if z >> lane & 1:
                self.state.z(base + lane)

    def x(self, i):
        self._apply(i, x=127)

    def z(self, i):
        self._apply(i, z=127)

    def h(self, i):
        base = self._start(i)
        for lane in range(7):
            self.state.h(base + lane)

    def s(self, i, dagger=False):
        # Codeword weights are 0 mod 4 in |0_L>, 3 mod 4 in |1_L>.
        # Physical S† on each lane therefore implements logical S.
        base = self._start(i)
        for lane in range(7):
            q = base + lane
            self.state.t(q)
            self.state.t(q)
            if not dagger:
                self.state.z(q)

    def _transversal(self, control, target):
        for lane in range(7):
            _cx(self.state, control + lane, target + lane)

    def cx(self, a, b):
        if a == b:
            raise ValueError("CX requires distinct blocks")
        self._transversal(self._start(a), self._start(b))

    def t(self, i, dagger=False):
        """Inject T or T† and return the decoded magic-block outcome."""
        data, aux = self._start(i), self.ancilla
        self.state.h(aux)
        for _ in range(7 if dagger else 1):
            self.state.t(aux)
        _encode(self.state, aux)
        self._transversal(data, aux)
        bit = _decode(self._measure(aux))
        if bit:
            self.s(i, dagger=dagger)
        return bit

    def cs(self, a, b):
        """The relative exponent of ω = exp(iπ/4) is a+b−(a XOR b)=2ab."""
        if a == b:
            raise ValueError("CS requires distinct blocks")
        self._start(a)
        self._start(b)
        self.t(a)
        self.t(b)
        self.cx(a, b)
        self.t(b, dagger=True)
        self.cx(a, b)

    def recover(self, i, hook=None):
        """Steane extraction. Return the two applied physical correction masks.

        hook(stage, data_start, ancilla_start) runs on each encoded ancilla
        just before or after its transversal CNOT. Stages are 'x.prepare',
        'x.extract', 'z.prepare' and 'z.extract'. A hook can, for instance,
        call chip.state.x(ancilla_start + lane) at 'x.extract'.
        """
        data, aux = self._start(i), self.ancilla
        # X faults. Adding a codeword to uniform |+_L> hides the payload.
        self.state.h(aux)
        _encode(self.state, aux)
        if hook:
            hook("x.prepare", data, aux)
        self._transversal(data, aux)
        if hook:
            hook("x.extract", data, aux)
        x = _correction(self._measure(aux))
        self._apply(i, x=x)

        # Z faults. Reverse CNOT and prepare |0_L>, then measure in X.
        _encode(self.state, aux)
        if hook:
            hook("z.prepare", data, aux)
        self._transversal(aux, data)
        if hook:
            hook("z.extract", data, aux)
        z = _correction(self._measure(aux, x_basis=True))
        self._apply(i, z=z)
        return x, z

    def decoded(self):
        """Inverse encode a copy. In the codespace only lanes 7*i hold data."""
        state = deepcopy(self.state)
        for i in range(self.n):
            _encode(state, 7 * i, inverse=True)
        return state

    def bloch(self, i):
        """Logical Bloch vector for a block returned to the codespace."""
        base = self._start(i)
        state = deepcopy(self.state)
        _encode(state, base, inverse=True)
        return state.bloch(base)

    def probability(self, i):
        return (1 - self.bloch(i)[2]) / 2
