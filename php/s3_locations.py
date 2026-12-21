"""§3. A finite stochastic Pauli model and addressable fault paths.

Each output of a quantum gate has independent probability p of a uniform
nonidentity Pauli. Measured bits and Boolean gate outputs can flip with p.
Use separated random streams so diagnostics never change an experiment.
"""

from collections import defaultdict
from dataclasses import dataclass
from math import log1p
from random import Random

from .s4_3_steane import GATES_PER_NODE


@dataclass(frozen=True)
class Fault:
    tick: int
    block: str
    site: str
    lane: int
    pauli: str

    @classmethod
    def parse(cls, token):
        try:
            tick, block, site, lane, pauli = token.split(":")
            return cls(int(tick), block, site, int(lane), pauli.upper())
        except ValueError:
            raise ValueError(f"expected tick:block:site:lane:Pauli, got {token!r}") from None

    def __post_init__(self):
        if (self.tick < 0 or self.lane < 0 or not self.block or not self.site or
                self.pauli not in ("X", "Y", "Z")):
            raise ValueError(f"invalid physical fault {self}")


def hits(rng, p, length):
    """Geometric skips through independent Bernoulli trials."""
    if p == 1:
        yield from range(length)
    elif p:
        step = log1p(-p)
        i = -1
        while (i := i + 1 + int(log1p(-rng.random()) / step)) < length:
            yield i


def _positions(mask):
    """Serialize one nonempty fault plane. Dense batches are cheaper in hex."""
    # A decimal bit index plus a separator costs up to six characters.
    # Keep isolated faults as indices even when they hit the first few bits.
    if mask.bit_count() > max(4, mask.bit_length() // 24):
        return hex(mask)
    positions = []
    while mask:
        bit = mask & -mask
        positions.append(bit.bit_length() - 1)
        mask ^= bit
    return positions


class Locations:
    def __init__(self, code, *, seed=0, physical_p=0., logic_p=None, faults=(), trace=False):
        self.p = physical_p
        self.logic = physical_p if logic_p is None else logic_p
        if not (0 <= self.p <= 1 and 0 <= self.logic <= 1):
            raise ValueError("physical and logic probabilities must be between 0 and 1")
        self.code = code
        self.rng = Random(f"locations:{seed}")
        self.classical = Random(f"classical:{seed}")
        self.tick = 0
        self.trace = trace
        self.compiled = False
        self.plan = defaultdict(list)
        for fault in faults:
            f = Fault.parse(fault) if isinstance(fault, str) else fault
            self.plan[f.tick, f.block, f.site].append((f.lane, f.pauli))
        self.stats = dict(physical_faults=0, quantum_faults=0, logic_faults=0,
                          classical_faults=0, protected_bits=0, classical_changes=0,
                          injections=0, branch_changes=0, recoveries=0, corrected_lanes=0,
                          switches=0, switch_changes=0, lost_blocks=0, moves=0)
        self.log = defaultdict(list)
        self.layers = []
        # Set by the full system tracer. Sparse traces retain only the
        # aggregate counts and decoded changes in layers.
        self.protection = None

    def finish(self):
        if self.plan:
            tick, block, site = next(iter(self.plan))
            raise ValueError(f"fault did not reach a live location at {tick}:{block}:{site}")

    def _events(self, name, site, size, *, boolean=False):
        p = self.logic if boolean else self.p
        scheduled = self.plan.pop((self.tick, name, site), ()) if self.plan else ()
        for lane, op in scheduled:
            if lane >= size or (boolean and op != "X"):
                raise ValueError(f"{name}:{site} expects {'X' if boolean else 'Pauli'} on [0,{size})")
        events = list(scheduled)
        if p:
            # The compiled model samples the incoming link along with
            # every other SWAP. Keep the original RNG sequence at all
            # other gates for comparisons using the same seed.
            replaced = self.compiled and site in ("move1", "move2")
            for k in hits(self.rng, p, size):
                op = "X" if boolean else self.rng.choice("XYZ")
                if not replaced:
                    events.append((k, op))
        if events:
            self.stats["physical_faults"] += len(events)
            self.stats["logic_faults" if boolean else "quantum_faults"] += len(events)
            if self.trace:
                self.log[self.tick, name].extend(f"{name}:{site}:{k}:{op}" for k, op in events)
        return events

    def pauli(self, name, site, images=None):
        """Return two leaf masks. Images propagate internal encoder faults."""
        if not self.p and not self.plan:
            return 0, 0
        x = z = 0
        for k, op in self._events(name, site, self.code.n if images is None else len(images)):
            if images is None:
                x ^= (op != "Z") << k
                z ^= (op != "X") << k
            else:
                for use, (a, b) in zip((op != "Z", op != "X"), images[k]):
                    if use:
                        x ^= a
                        z ^= b
        return x, z

    def flips(self, name, site, width):
        if not self.logic and not self.plan:
            return 0
        mask = 0
        for k, _ in self._events(name, site, width, boolean=True):
            mask ^= 1 << k
        return mask

    def decoder(self, name, site):
        """§4.3. Address each elementary Hamming-decoder gate by output index."""
        if not self.logic and not self.plan:
            return None
        gates = GATES_PER_NODE * ((self.code.n - 1) // 6)
        return self.flips(name, site, gates) or None

    def _sample(self, width, p):
        """Bit-sliced Boolean faults. Use a byte buffer for large sparse sets."""
        if p == 1:
            return (1 << width) - 1
        if p * width < 40:
            return sum(1 << k for k in hits(self.classical, p, width))
        if p < .01:
            bits = bytearray((width + 7) // 8)
            for k in hits(self.classical, p, width):
                bits[k // 8] |= 1 << (k % 8)
            return int.from_bytes(bits, "little")
        # Compare width random binary fractions to p in parallel, LSB first.
        n, d = p.as_integer_ratio()
        result = 0
        while d > 1:
            plane = self.classical.getrandbits(width)
            result = (plane | result) if n & 1 else (plane & result)
            n >>= 1
            d >>= 1
        return result

    def protect(self, stage, tick, value, width):
        """§5.1. A batch of encoded basis bits with fresh recovery per layer.

        A codeword XOR any physical error decodes equivariantly under
        logical complementation. It suffices to decode the errors themselves.
        The classical model places a bit flip with probability p on each
        basis lane. Phases have no influence on these classical wires.
        """
        stats, code = self.stats, self.code
        stats["protected_bits"] += width
        scheduled = self.plan.pop((tick, "pins", stage), ()) if self.plan else ()
        logic = self.plan.pop((tick, "pins", stage+".logic"), ()) if self.plan else ()
        if not self.p and not self.logic and not scheduled and not logic:
            return value
        if self.p:
            planes = [self._sample(width, self.p) for _ in range(code.n)]
            count = sum(x.bit_count() for x in planes)
        else:
            planes = [0] * code.n
            count = 0
        for k, op in scheduled:
            index, lane = divmod(k, code.n)
            if index >= width or op != "X":
                raise ValueError(f"pins:{stage} expects X on [0,{width * code.n})")
            planes[lane] ^= 1 << index
            count += 1

        gates = GATES_PER_NODE * ((code.n - 1) // 6)
        targeted = defaultdict(int)
        for k, op in logic:
            gate, bit = divmod(k, width)
            if gate >= gates or op != "X":
                raise ValueError(f"pins:{stage}.logic expects X on [0,{width * gates})")
            targeted[gate] ^= 1 << bit
            count += 1

        # Record only nonempty planes, after scheduled and sampled flips
        # have been XORed. Plane n + j is the jth decoder gate output.
        detail = None
        if self.protection is not None:
            detail = [[lane, _positions(bits)] for lane, bits in enumerate(planes) if bits]
        cursor = 0

        def noise():
            nonlocal count, cursor
            flip = self._sample(width, self.logic) if self.logic else 0
            count += flip.bit_count()
            flip ^= targeted.get(cursor, 0)
            if flip and detail is not None:
                detail.append([code.n + cursor, _positions(flip)])
            cursor += 1
            return flip

        change = code.decode_many(planes, width, noise if self.logic or logic else None)
        if detail:
            self.protection.append((stage, tick, width, detail))
        stats["classical_faults"] += count
        stats["physical_faults"] += count
        stats["classical_changes"] += change.bit_count()
        if self.trace and count:
            self.layers.append(dict(stage=stage, tick=tick, width=width, faults=count,
                                    changes=hex(change), scheduled=scheduled, logic=logic))
        return value ^ change
