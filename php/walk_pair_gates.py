"""Compile a distance-seven walking gate vocabulary for walk_pair_gates.sv.

The physical gate pins use the same coordinate numbering as Drive. A vector
holds up to eight pairs of displacements relative to one physical site. A
word translates a vector inside a segment. A segment translates the whole
sequence again and selects one gate opcode. Entire rounds of segments are
also shared. No clock, syndrome, branch decisions or fault data enter the build.

The CX compiler numbers qubits by first use. Map these back to physical
sites before interning any vectors. Keep Stim's original order even across
the independently clocked Y operations, so the measurement counter has a
well-defined meaning all the way from the sensor to the comparison logic.
"""

from functools import lru_cache
from pathlib import Path

from .walk_address_circuit import compile_checked
from .walk_pair_cover import NAMES
from .walk_pair_parities import _source

OPS = ("I", "R", "RX", "RT", "CX", "M", "MX", "CZ", "H", "C_XYZ", "C_ZYX", "SQRT_X")
SEED = 56 + (5 * 16 + 7 + 2) // 2
STRIP = 32 * 56


@lru_cache(maxsize=1)
def _cx_sites():
    tile = compile_checked(7, [("CX", 0, 4)]).tile.circuit
    return {
        k: int(y) * 56 + int(x) // 2
        for k, (x, y) in tile.get_final_qubit_coordinates().items()
    }


def _ticks(name, circuit, footprints=None):
    """Yield the clocked groups, restoring the physical seed from its Clifford proxy."""
    site = _cx_sites() if name == "CX" else None
    live, before, after, layers = set(), set(), set(), []
    offset = STRIP if name in ("CX", "WAIT", "FIX0", "FIX1") else 0

    def check_layer():
        # Include retained idle data and freshly reset or just measured
        # sites. The crossing port is the only factory program on strip 2.
        if name in ("PORT", "CX", "WAIT"):
            layers.append({q + offset for q in live | occupied})
        elif (live or occupied) and max(live | occupied) >= STRIP:
            raise ValueError(("gate outside strip", name, tick))

    tick = -1
    groups = []
    occupied = set()
    seeded = False
    for op in circuit:
        kind = op.name
        if kind == "MPP":
            support = {v.value for v in op.targets_copy() if not v.is_combiner}
            if site is not None:
                support = {site[q] for q in support}
            if tick < 0:
                live.update(support)
                before = {q + offset for q in support}
            else:
                after = {q + offset for q in support}
            continue
        if kind in ("DETECTOR", "OBSERVABLE_INCLUDE"):
            continue
        if kind == "TICK":
            if tick >= 0:
                check_layer()
                yield groups or [("I", ())]
            tick += 1
            groups = []
            occupied.clear()
            continue
        targets = [q.value for q in op.targets_copy()]
        if site is not None:
            targets = [site[q] for q in targets]
        if tick < 0 or occupied.intersection(targets) or len(set(targets)) != len(targets):
            raise ValueError(("invalid physical layer", name, tick, kind))
        occupied.update(targets)
        if kind in ("RX", "R"):
            if not live.isdisjoint(targets):
                raise ValueError(("reset on live site", name, tick))
            live.update(targets)
        elif not live.issuperset(targets):
            raise ValueError(("uninitialized site", name, tick))
        elif kind in ("M", "MX"):
            live.difference_update(targets)
        if kind in ("CX", "CZ"):
            pairs = tuple(zip(targets[::2], targets[1::2], strict=True))
            for a, b in pairs:
                ya, xa = divmod(a, 56)
                yb, xb = divmod(b, 56)
                dx = 2 * (xa - xb) + (ya & 1) - (yb & 1)
                if abs(ya - yb) != 1 or dx % 112 not in (1, 111):
                    raise ValueError(("nonlocal gate", name, tick, a, b))
            groups.append((kind, pairs))
        elif name == "T+Y" and tick == 0 and kind == "RX" and SEED in targets:
            # Stim coalesces the final RX with the noiseless substitute for RT.
            if targets[-1] != SEED:
                raise ValueError("unexpected T input")
            if len(targets) > 1:
                groups.append((kind, tuple((q,) for q in targets[:-1])))
            groups.append(("RT", ((SEED,),)))
            seeded = True
        else:
            groups.append((kind, tuple((q,) for q in targets)))
    if (name == "T+Y") != seeded or tick < 0:
        raise ValueError(("invalid template", name))
    check_layer()
    if {q + offset for q in live} != after:
        raise ValueError(("wrong physical output", name))
    if footprints is not None:
        footprints[name] = before, after, layers
    yield groups or [("I", ())]


def _handoff(footprints):
    """A first-try delivery coincides with CX. A retry coincides with WAIT."""
    _, dock, crossing = footprints["PORT"]
    for partner in ("CX", "WAIT"):
        _, registers, occupied = footprints[partner]
        for tick, (a, b) in enumerate(zip(crossing, occupied, strict=True)):
            if not a.isdisjoint(b):
                raise ValueError(("cross-ring collision", partner, tick, a & b))
        for arm in ("FIX0", "FIX1"):
            if dock | registers != footprints[arm][0]:
                raise ValueError(("unmatched dock", partner, arm))


def _hex(folder, name, entries, width, size):
    if len(entries) > size or max(entries) >= 1 << width or min(entries) < 0:
        raise ValueError(("gate ROM overflow", name, len(entries), width))
    with (folder / f"gate_{name}.hex").open("w") as f:
        digits = (width + 3) // 4
        for value in entries:
            f.write(f"{value:0{digits}x}\n")
        f.write(("0" * digits + "\n") * (size - len(entries)))
    return size * width // 8


def _fingerprint(h, layer, opcode, bundle):
    # Only used in the testbench. Compute from the uncompressed physical gates.
    bits = 0
    for pair in reversed(bundle):
        target = pair[1] if len(pair) == 2 else 0
        bits = (bits << 28) | (opcode << 24) | (pair[0] << 12) | target
    h = ((h << 5) | (h >> 27)) ^ layer ^ (len(bundle) << 4)
    while bits:
        h ^= bits
        bits >>= 32
    return h & 0xFFFFFFFF


def write(folder, flows=None):
    """Return the expected per-round testbench counters and write shared gate ROMs."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    pointers = [0] * 4096
    segments, words, patterns = [0], [], {}
    sequences, programs = {}, {}
    stats = {}
    footprints = {}
    for code, name in enumerate(NAMES, 1):
        circuit = _source(code)[1].without_noise()
        mpp = circuit[0].num_measurements if circuit[0].name == "MPP" else 0
        readout = 0
        ticks = _ticks(name, circuit, footprints)
        for dt in range(circuit.num_ticks // 6):
            if mpp >= 512 or readout >= 1 << 17:
                raise ValueError(("readout index overflow", name, dt))
            program = []
            gates = reads = bundles = h = 0
            for layer in range(6):
                groups = next(ticks)
                for j, (kind, sites) in enumerate(groups):
                    opcode = OPS.index(kind)
                    base = sites[0][0] if sites else 0
                    seq = []
                    for k in range(0, max(len(sites), 1), 8):
                        bundle = sites[k:k + 8]
                        h = _fingerprint(h, layer, opcode, bundle)
                        bundles += 1
                        gates += len(bundle)
                        if kind in ("M", "MX"):
                            if flows is not None:
                                flows.bundle(name, dt, readout + reads, len(bundle))
                            reads += len(bundle)
                        first = bundle[0][0] if bundle else 0
                        pattern = len(bundle) << 192
                        for lane, pair in enumerate(bundle):
                            # Site deltas use modular 12-bit addition in RTL.
                            a = (pair[0] - first) & 4095
                            b = (pair[-1] - first) & 4095
                            pattern |= ((a << 12) | b) << (24 * lane)
                        vec = patterns.setdefault(pattern, len(patterns))
                        seq.append((((first - base) & 4095) << 12) | vec)
                    seq[-1] |= 1 << 24
                    key = tuple(seq)
                    if key not in sequences:
                        sequences[key] = len(words)
                        words.extend(key)
                    end = int(j + 1 == len(groups))
                    program.append((end << 32) | (opcode << 28) | (base << 16) | sequences[key])
            key = tuple(program)
            if key not in programs:
                programs[key] = len(segments)
                segments.extend(key)
            pointers[code * 256 + dt] = (programs[key] << 26) | (readout << 9) | mpp
            if mpp + reads > 1023:
                raise ValueError(("too many readings", name, dt))
            stats[f"{code}/{dt}"] = dict(bundles=bundles, gates=gates, reads=reads, fingerprint=h)
            readout += reads
            mpp = 0
        if next(ticks, None) is not None:
            raise ValueError(("incomplete layer group", name))
    _handoff(footprints)
    # The caller fuses each gate pointer with the detector instruction for
    # the same round. Only the three indirect ROMs belong to the gate unit.
    _hex(folder, "round", pointers, 40, 4096)
    size = _hex(folder, "segment", segments, 33, 8192)
    size += _hex(folder, "word", words, 25, 65536)
    size += _hex(folder, "vector", list(patterns), 196, 4096)
    return dict(
        bytes=size, words=len(words), vectors=len(patterns),
        segments=len(segments), programs=len(programs), rounds=stats
    )
