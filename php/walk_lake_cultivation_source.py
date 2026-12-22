"""One physical d=3 T attempt followed by noisy d=5 to d=7 escape.

Stim samples the Clifford transfer on half an encoded Bell pair. We retain
the two Bell signs and the output stabilizers as simulator truth. The
hardware sees only the physical reports. The prefix's logical amplitudes
travel separately through this identity channel with Pauli byproducts.
"""
from dataclasses import dataclass
from functools import lru_cache
from math import log1p
from random import Random

import stim

from .walk_circuit import checks, data_sites, logical_sites
from .walk_lake_cultivation import D, position
from .walk_lake_cultivation_install import installed
from .walk_lake_cultivation_prefix import PrefixSampler
from .walk_lake_cultivation_seed import _DATA
from .walk_lake_sources import SourceShot

_CENTERS = tuple(sorted(checks(D)))


def _parity_mask(rows):
    return tuple(sum(1 << i for i in row) for row in rows)


def _parities(bits, masks):
    return sum(((bits & mask).bit_count() & 1) << i for i, mask in enumerate(masks))


def _centers(bits):
    return tuple(q for i, q in enumerate(_CENTERS) if bits >> i & 1)


@dataclass(frozen=True)
class Readout:
    detectors: int
    frame: int
    face: int

    @property
    def accepted(self):
        return not self.detectors


@dataclass(frozen=True)
class Trial:
    reports: int
    amplitudes: tuple
    faults: int
    physical_frame: int
    physical_face: int

    def cut(self, readout):
        if not readout.accepted:
            raise ValueError("a rejected attempt has no outgoing face")
        return SourceShot(0, (), self.physical_frame & 1, self.physical_frame >> 1,
                          _centers(self.physical_face), readout.frame & 1,
                          readout.frame >> 1, _centers(readout.face))


@lru_cache(None)
def _masks():
    rom = installed()
    return (_parity_mask(rom.detectors), _parity_mask((rom.x, rom.z)),
            _parity_mask((v,) for v in rom.face))


def decode(reports):
    if type(reports) is not int or not 0 <= reports < (1 << 304):
        raise ValueError("expected 304 report bits")
    return Readout(*(_parities(reports, masks) for masks in _masks()))


def _escape(rom, data):
    # Simulation fixture only. Three X-face generators with unique pivots
    # 1,3,6 prepare |0_L>. Controlled X146 entangles the untouched reference.
    pair = stim.Circuit()
    ref = rom.body.num_qubits
    pair.append("RX", [ref, data[1], data[3], data[6]])
    pair.append("R", [data[k] for k in (0, 2, 4, 5)])
    for pivot, targets in ((1, (0, 4, 5)), (3, (0, 2, 5)), (6, (0, 2, 4))):
        for target in targets:
            pair.append("CX", [data[pivot], data[target]])
    for i in (1, 4, 6):
        pair.append("CX", [ref, data[i]])

    # Track occupied wires through all 42 layers, including growth.
    live, row, busy, locations = set(data), [], set(), []
    start = max(i for i, op in enumerate(rom.body) if op.name == "TICK" and op.tag == "Check T")
    for op in rom.body[start+1:]:
        if op.name == "DETECTOR" or (op.name == "TICK" and op.tag):
            continue
        if op.name == "TICK":
            locations.extend(row)
            locations.extend(("I", q, None) for q in sorted(live - busy))
            live.update(q for name, q, _ in row if name in ("R", "RX"))
            live.difference_update(q for name, q, _ in row if name in ("M", "MX"))
            busy.clear()
            row.clear()
            continue
        ids = [t.value for t in op.targets_copy()]
        if op.name == "CX":
            row.extend(("CX", a, b) for a, b in zip(ids[::2], ids[1::2], strict=True))
        elif op.name in ("R", "RX", "M", "MX"):
            row.extend((op.name, q, None) for q in ids)
        else:
            raise ValueError(f"unsupported escape gate {op}")
        if busy.intersection(ids) or (op.name not in ("R", "RX") and not live.issuperset(ids)):
            raise ValueError("invalid wire lifetime in station")
        busy.update(ids)
        pair.append(op)
    tape = {position(rom.coords[q]): q for q in live}
    if set(tape) != set(data_sites(D)) or row or pair.num_measurements != 289:
        raise ValueError("unexpected transfer cut")

    # Backpropagate a bit mask for each possible X and Z. These include
    # flips of every later report and of the simulator's 50 output probes.
    x, z = dict.fromkeys(rom.coords, 0), dict.fromkeys(rom.coords, 0)
    probes = [checks(D)[s] for s in _CENTERS] + [(b, logical_sites(D, b)) for b in "ZX"]
    for k, (basis, sites) in enumerate(probes):
        targets = [tape[s] for s in sorted(sites)]
        for q in targets:
            (x if basis == "Z" else z)[q] |= 1 << pair.num_measurements
        if k >= 48:
            targets.append(ref)
        pair += stim.Circuit("MPP " + "*".join(basis + str(q) for q in targets))

    gates, idle, index = [], [], 289
    for name, q, r in reversed(locations):
        if name == "CX":
            gates.append((x[q], z[q], x[r], z[r]))
            x[q] ^= x[r]
            z[r] ^= z[q]
        elif name == "I":
            idle.append((x[q], z[q]))
        elif name in ("R", "RX"):
            gates.append((x[q] if name == "R" else z[q],))
            x[q] = z[q] = 0
        else:
            index -= 1
            gates.append((1 << index,))
            x[q], z[q] = (1 << index, 0) if name == "M" else (0, 1 << index)
    if index:
        raise ValueError("escape report count mismatch")
    return pair, tuple(gates), tuple(idle), tuple((x[q], z[q]) for q in data)


def _noise(locations, p, rng, *, fault_tap=None, family=None):
    """Skip runs of clean locations using independent geometric gaps."""
    mask = count = 0
    if p:
        log_survival = log1p(-p) if p < 1 else -float("inf")
        i = 0
        while True:
            i += int(log1p(-rng.random()) / log_survival)
            if i >= len(locations):
                break
            choices = locations[i]
            pauli = rng.randrange(1, 1 << len(choices))
            if fault_tap is not None:
                fault_tap(family, i, pauli)
            for j, v in enumerate(choices):
                if pauli >> j & 1:
                    mask ^= v
            count += 1
            i += 1
    return mask, count


class Source:
    def __init__(self, seed):
        self.rng = Random(seed)
        rom = installed()
        ids = {q: i for i, q in rom.coords.items()}
        self.prefix = PrefixSampler(rom.body, rom.coords)
        pair, self.gates, self.idle, self.start = _escape(rom, [ids[q] for q in _DATA])
        self.sampler = pair.compile_sampler(seed=self.rng.getrandbits(63))

    def sample(self, p, *, strike=False, idle=None, fault_tap=None):
        idle = p / 10 if idle is None else idle
        seed = self.prefix.sample(p, self.rng, strike=strike, idle=idle, fault_tap=fault_tap)
        record = int.from_bytes(self.sampler.sample(shots=1, bit_packed=True)[0], "little")
        for symbol, (x, z) in zip(seed.paulis, self.start, strict=True):
            if symbol in "XY":
                record ^= x
            if symbol in "ZY":
                record ^= z
        faults = seed.faults
        for family, locations, rate in (("escape", self.gates, p), ("idle", self.idle, idle)):
            mask, count = _noise(locations, rate, self.rng, fault_tap=fault_tap, family=family)
            record ^= mask
            faults += count
        record = record << 15 | sum(bit << i for i, bit in enumerate(seed.reports))
        return Trial(record & ((1 << 304) - 1), seed.amplitudes, faults,
                     record >> 352, record >> 304 & ((1 << 48) - 1))
