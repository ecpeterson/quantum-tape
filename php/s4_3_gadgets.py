"""§4.3, Ingredient 4.2. Finite Steane gadgets for the §5.3 processor.

Maintain P(x,z) E |psi> with one pair of physical masks per block and a
joint logical state |psi>. Ancillas are contracted only after propagating
their faults and sampling the outcomes of the actual extraction circuits.
See docs/system.md for the model's scope.
"""

from functools import lru_cache
from random import Random

from .s3_locations import Locations
from .s4_3_steane import ActiveChecks, Steane, encoder
from .state import State


def _xor(u, v):
    return u[0] ^ v[0], u[1] ^ v[1]


@lru_cache(maxsize=5)
def encoder_images(levels):
    """Conjugate each possible encoder fault by the remaining Clifford suffix.

    Index inputs first, then gate outputs in forward circuit order. A CNOT
    contributes two locations, control before target. Reuse for every fresh
    block, including syndrome and magic ancillas.
    """
    n = 7 ** levels
    x = [(1 << i, 0) for i in range(n)]
    z = [(0, 1 << i) for i in range(n)]
    images = []
    for k in range(levels):
        width = 7 ** k
        for start in reversed(range(0, n, 7 * width)):
            for op, *args in reversed(encoder()):
                i = start + args[0] * width
                if op == "H":
                    images.append((x[i], z[i]))
                    x[i], z[i] = z[i], x[i]
                else:
                    j = start + args[1] * width
                    images.extend(((x[j], z[j]), (x[i], z[i])))
                    x[i] = _xor(x[i], x[j])
                    z[j] = _xor(z[i], z[j])
    return tuple(zip(x, z)) + tuple(reversed(images))


class Gadgets:
    def __init__(self, names, *, levels=1, seed=0, max_terms=262144, **noise):
        if type(levels) is not int or not 0 <= levels <= 4:
            raise ValueError("system supports 0 to 4 concatenation levels")
        self.code = Steane(levels)
        self.names = tuple(names)
        self.loc = Locations(self.code, seed=seed, **noise)
        self.rng = Random(f"ancillas:{seed}")
        self.state = State(len(names), seed=seed, max_terms=max_terms)
        self.x = [0] * len(names)
        self.z = [0] * len(names)
        self.stats = self.loc.stats
        self.injections = {}
        self.last_measurement = None

    def frame(self, i):
        return self.x[i], self.z[i]

    def _pauli(self, i, site):
        return self.loc.pauli(self.names[i], site)

    def noise(self, i, site):
        x, z = self._pauli(i, site)
        self.x[i] ^= x
        self.z[i] ^= z

    def _fresh(self, i, site):
        if not self.loc.p and not self.loc.plan:
            return 0, 0
        images = encoder_images(self.code.levels)
        internal = self.loc.pauli(self.names[i], site + ".encode", images)
        return _xor(internal, self._pauli(i, site))

    def prepare(self, i, bit=0):
        """Place a fresh encoded basis state on an unused path."""
        self.state.reset(i, bit, rng=self.rng)
        self.x[i], self.z[i] = self._fresh(i, "prepare")

    def discard(self, i):
        self.state.reset(i, 0, rng=self.rng)
        self.x[i] = self.z[i] = 0

    def move(self, i):
        # §2.2.2. The counterpropagating SWAP outputs never feed back.
        self.noise(i, "move1")
        self.noise(i, "move2")
        self.stats["moves"] += 2

    def switch(self, a, b, enabled, site):
        """§2.2. Three Toffolis with the same basis-state control.

        Each becomes a transversal CNOT or a wait. Contract the ideal
        permutation, but keep faults between the three operations.
        """
        if enabled:
            self.state.swap(a, b)
        for i, j, stage in ((a, b, site+".1"), (b, a, site+".2"), (a, b, site)):
            if enabled:
                self._cx_frame(i, j, stage)
            else:
                self.noise(i, stage)
                self.noise(j, stage)
        self.stats["switches"] += 1

    def _word(self, i, site, ideal, errors):
        raw = self.code.word(ideal, self.rng) ^ errors
        flips = self.loc.flips(self.names[i], site + "measure", self.code.n)
        return raw ^ flips, flips

    def _decode(self, i, site, ideal, errors):
        word, flips = self._word(i, site, ideal, errors)
        logic = self.loc.decoder(self.names[i], site + "logic")
        decoded = self.code.decode(word, fault=logic)
        event = None
        if self.loc.trace:
            # The same decoder drives both the destructive meter and
            # conditional phases. Preserve its actual inputs and gate faults.
            event = dict(ideal=ideal, decoded=decoded, word=hex(word))
            if flips:
                event["flips"] = hex(flips)
            if logic:
                event["logic"] = hex(logic)
        return decoded, event

    def measure(self, i):
        """Destructive encoded Z readout. Only the decoded result leaves."""
        bit = self.state.reset(i, 0)
        actual, self.last_measurement = self._decode(i, "", bit, self.x[i])
        self.x[i] = self.z[i] = 0
        return actual

    def h(self, i):
        self.state.h(i)
        self.x[i], self.z[i] = self.z[i], self.x[i]
        self.noise(i, "gate")

    def cx(self, a, b, site="cx"):
        self.state.h(b)
        self.state.cz(a, b)
        self.state.h(b)
        self._cx_frame(a, b, site)

    def _cx_frame(self, a, b, site):
        self.x[b] ^= self.x[a]
        self.z[a] ^= self.z[b]
        self.noise(a, site)
        self.noise(b, site)

    def _phase(self, i, power):
        for _ in range(power % 8):
            self.state.t(i)

    def _inject(self, i, dagger, prefix):
        """Contract data→magic CNOT, Z readout and conditional S or S†.

        The sampled ideal bit belongs to the unframed state. All X faults
        enter the measured word. Only the decoded bit drives the S gate.
        """
        ax, az = self._fresh(i, prefix + "magic")
        self.z[i] ^= az
        ax ^= self.x[i]
        self.noise(i, prefix + "couple")
        ax ^= self._pauli(i, prefix + "ancilla")[0]
        ideal = self.rng.getrandbits(1)
        decoded, event = self._decode(i, prefix, ideal, ax)
        sign = -1 if dagger else 1
        power = sign * (1 - 2 * ideal + 2 * decoded)
        if decoded:
            self.z[i] ^= self.x[i]   # S X S† ∝ XZ for either physical sign
        self.noise(i, prefix + "gate")
        self.stats["injections"] += 1
        self.stats["branch_changes"] += ideal != decoded
        if event is not None:
            event["dagger"] = dagger
            self.injections.setdefault(i, []).append(event)
        return decoded, power

    def t(self, i, dagger=False, prefix=""):
        bit, power = self._inject(i, dagger, prefix)
        self._phase(i, power)
        return bit

    def cs(self, a, b):
        """§5.2. a+b−(a XOR b) = 2ab, with one encoded injection per T."""
        if a == b:
            raise ValueError("CS requires distinct blocks")
        _, u = self._inject(a, False, "t.")
        _, v = self._inject(b, False, "t.")
        self._cx_frame(a, b, "cx1")
        _, w = self._inject(b, True, "tdg.")
        self._cx_frame(a, b, "cx2")
        # The CNOTs cancel on the unframed state. Retain the actual noisy
        # phase u*a + v*b + w*(a XOR b) as two vertex phases and one edge.
        self._phase(a, u + w)
        self._phase(b, v + w)
        for _ in range(-w % 4):
            self.state.cs(a, b)

    def recover(self, i, *, trace=False):
        """Steane extraction of both planes, with sequential noisy repair.

        For X use a |+> target and measure Z. For Z use a |0> control and
        measure X. The dual CNOTs propagate faults into the other plane.
        Only traced calls replace last_recovery, so a later untraced
        recovery on a parallel path leaves the payload's record intact.
        """
        if trace:
            self.last_recovery = []
        if not self.code.levels:
            return (0, 0), [[], []]
        self.stats["recoveries"] += 1
        record = ActiveChecks if self.code.levels >= 3 else list
        checks = [record(), record()] if trace else None
        correction = []
        for k, (site, plane, dual) in enumerate((("x.", self.x, self.z), ("z.", self.z, self.x))):
            anc = self._fresh(i, site + "prepare")
            dual[i] ^= anc[1-k]
            anc_fault = self._pauli(i, site + "ancilla")
            errors = plane[i] ^ anc[k] ^ anc_fault[k]
            self.noise(i, site + "extract")
            if trace:
                # Only the measured plane receives the incoming data mask.
                # A fault on the data output is too late to enter that mask.
                coupled = list(_xor(anc, anc_fault))
                coupled[k] = errors
                data = self.frame(i)
            word, flips = self._word(i, site, self.rng.getrandbits(1), errors)
            logic = self.loc.decoder(self.names[i], site + "logic")
            change = self.code.recover(word, fault=logic,
                                       trace=checks[k] if trace else None)
            plane[i] ^= change
            self.noise(i, site + "correct")
            if trace:
                event = dict(prepared=list(map(hex, anc)), coupled=list(map(hex, coupled)),
                             data=list(map(hex, data)), word=hex(word), repair=hex(change),
                             after=list(map(hex, self.frame(i))))
                if flips:
                    event["flips"] = hex(flips)
                if logic:
                    event["logic"] = hex(logic)
                self.last_recovery.append(event)
            correction.append(change)
        self.stats["corrected_lanes"] += (correction[0] | correction[1]).bit_count()
        return tuple(correction), checks

    def residual(self, i):
        """Diagnostic after hypothetical perfect recovery, never a control."""
        return "IXZY"[self.code.decode(self.x[i]) + 2*self.code.decode(self.z[i])]

    def bloch(self, i):
        a, b, c = self.state.bloch(i)
        r = self.residual(i)
        return (-a if r in "ZY" else a, -b if r in "XZ" else b, -c if r in "XY" else c)

    def finish(self, width):
        """Trace out workspace, decode the final data for the observer."""
        self.loc.finish()
        self.state.release(width)
        for i in range(width):
            r = self.residual(i)
            if r in "XY":
                self.state.x(i)
            if r in "ZY":
                self.state.z(i)
            self.x[i] = self.z[i] = 0
        return self.state
