"""Independent physical gate oracle for the four-strip RTL.

The circuit sampler supplies the individual reset, gate, read and idle
locations of each rectangle. Map both endpoints of each gate to the lab,
including a change of circumference across an XX edge. The RTL computes
panel templates from coordinates and rotates packed strips instead.
"""

from bisect import bisect_right
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from .walk_lake_rect import PARKED, _plan

_SINGLE = {"I": 1, "R": 2, "RX": 3, "M": 4, "MX": 5}


def _column(row, col):
    # Count W0 after W6 so that the installed wrap gate stays local.
    return 7 if row == 1 and col == 0 else col


def _x(length, position, row, col, pitch):
    return (position[row] + _column(row, col) * pitch) % (length[row] * pitch)


def _adjacent(length, row, col):
    gap = _column(row, (col + 1) % 7) - _column(row, col)
    return gap % length[row] == 1


def _site(d, length, row, origin, layer, x, y):
    a = 2 * d + 2
    dy, y = divmod(y, a)
    row += dy
    panel, x = divmod((origin + x) % (a * length[row]), a)
    if (x - y) % 2:
        raise ValueError("off-lattice gate")
    panel += sum(length[:row]) + layer * sum(length)
    return (panel * a + y) * (d + 1) + x // 2


@lru_cache(maxsize=2048)
def _packed(d, length, row, origin, shape, phase, prep, read, opening, split):
    plan = _plan(d, shape, phase, prep, read, opening, split)
    # Insert packed codes into byte pairs. Cache complete rectangle masks
    # for repeated cycles and the many identical idle laps of the factory.
    data = bytearray((30 * sum(length) * 2 * (d + 1) ** 2 + 7) // 8 + 1)
    for layer, op, sites in plan.locations:
        for j, (x, y) in enumerate(sites):
            if op == "CX":
                u, v = sites[1 - j]
                code = 6 + 4 * j + (u > x) + 2 * (v > y)
            else:
                code = _SINGLE[op]
            lab = _site(d, length, row, origin, layer, x, y + phase % 2)
            i, shift = divmod(5 * lab, 8)
            data[i] |= (code << shift) & 255
            data[i + 1] |= (code << shift) >> 8
    return int.from_bytes(data, "little")


def _instrument(d, length, row, origin, kind, tick, gates):
    from .walk_lake_station_gates import station

    if not 0 <= kind < 3 or not 0 <= row < 4:
        raise ValueError("invalid instrument")
    a = 2 * d + 2
    if origin % 2 or not 0 <= origin < a * length[row]:
        raise ValueError("invalid instrument location")
    words = station(d, ("T", "Y", "MY")[kind]).gates
    if not 0 <= tick < len(words):
        raise ValueError("invalid instrument tick")
    word = words[tick]
    for i in range(6 * a * (d + 1)):
        code = word & 31
        word >>= 5
        if code:
            ky, x = divmod(i, d + 1)
            layer, y = divmod(ky, a)
            q = _site(d, length, row, origin, layer, 2 * x + y % 2, y)
            if (gates >> (5 * q)) & 31:
                raise ValueError("instrument overlaps occupied site")
            gates |= code << (5 * q)
    return gates


def encode(
    d,
    length,
    banks,
    position,
    walk,
    live,
    zz,
    xx,
    init_x,
    init_z,
    read_x,
    read_z,
    opening,
    split,
    st_valid=0,
    st_kind=0,
    st_row=0,
    st_x=0,
    st_tick=0,
):
    """Expand one descriptor into a packed six-layer laboratory gate word.

    length and position contain four values in F,W,D,V order. banks are
    the three physical column masks FW,WD,DV. walk and the logical control
    masks use the same little-endian bit order as walk_lake_strip_grid.sv.
    """
    length = tuple(length)
    if len(length) != 4 or min(length) < 7:
        raise ValueError("expected four strips of at least seven panels each")
    if len(position) != 4 or len(banks) != 3 or not 0 <= walk < 16:
        raise ValueError("invalid strip descriptor")
    a = 2 * d + 2
    for r, x in enumerate(position):
        if not 0 <= x < a * length[r] or (x % 2 and not (walk >> r & 1)):
            raise ValueError("invalid extraction position")
    if any(not 0 <= m < 1 << 28 for m in (live, zz, xx, init_x, init_z, read_x, read_z)):
        raise ValueError("invalid logical mask")
    if (opening or split) and not (zz or xx):
        raise ValueError("missing seam")
    if init_x & init_z or read_x & read_z:
        raise ValueError("conflicting basis")
    heads, hidden, joined = {}, 0, 0
    for axis, mask in enumerate((zz, xx)):
        for i in range(28):
            if not (mask >> i & 1):
                continue
            r, col = divmod(i, 7)
            if axis:
                if r == 3 or (walk >> r) & 3:
                    raise ValueError("XX requires two adjacent parked strips")
                x, y = (_x(length, position, s, col, a) for s in (r, r + 1))
                if x != y or x % a or not (banks[r] >> (x // a) & 1):
                    raise ValueError("XX away from an installed bank")
                j = i + 7
            else:
                if not _adjacent(length, r, col):
                    raise ValueError("ZZ across unused physical panels")
                j = r * 7 + (col + 1) % 7
            pair = (1 << i) | (1 << j)
            if pair & joined:
                raise ValueError("two joins share a slot")
            heads[i] = ("horizontal", "vertical")[axis]
            hidden |= 1 << j
            joined |= pair
    edges = init_x | init_z | read_x | read_z
    if (joined | edges) & ~live or edges & joined:
        raise ValueError("dead or joined endpoint")
    gates = 0
    for i in range(28):
        bit = 1 << i
        if not (bit & live & ~hidden):
            continue
        r, col = divmod(i, 7)
        x = _x(length, position, r, col, a)
        gates |= _packed(
            d,
            length,
            r,
            x,
            heads.get(i, "single"),
            x % 2 if walk >> r & 1 else PARKED,
            "X" if init_x & bit else "Z" if init_z & bit else None,
            "X" if read_x & bit else "Z" if read_z & bit else None,
            bool(opening and i in heads),
            bool(split and i in heads),
        )
    if st_valid:
        gates = _instrument(d, length, st_row, st_x, st_kind, st_tick, gates)
    return gates


@lru_cache(maxsize=512)
def _virtual(mask, shift):
    """The seven-place decoder register file rotates in comparison time."""
    wrapped = ((1 << shift) - 1) * sum(1 << (7 * r) for r in range(4))
    return ((mask << shift) & ~wrapped & ((1 << 28) - 1)) | (
        (mask >> (7 - shift)) & wrapped
    )


def verify(path, run, d=7, *, full=False, on_span=None):
    """Check the acquisition log produced by walk_lake_seam_observe.svh.

    Derive logical operands from lifetimes, physical visits and contacts.
    Compare the virtual decoder masks, physical coordinates and strip speeds
    independently. A compressed descriptor may cross a physical wrap, but
    never a speed change, comparison-bank hop or instrument pulse. When the
    bus is logged, also compare every gate with the circuit noise sampler.
    Optional on_span receives the independently reconstructed controls at
    the start of each descriptor for the archive's physical index check.
    """
    pitch = 2 * d + 2
    strips = run["strips"]
    length = tuple(strips["lengths"])
    banks = tuple(sum(1 << col for col in row) for row in strips["banks"])
    segments = strips["segments"]
    stop = 0
    distance = [0] * 4
    cuts = set()
    for a, b, start, walk in segments:
        if (
            a != stop or b <= a or (a | b) & 1
            or list(start) != distance or not 0 <= walk < 16
        ):
            raise ValueError(f"discontinuous or invalid motion at {a}")
        cuts.add(a)
        for r in range(4):
            distance[r] += (b - a) * (walk >> r & 1)
        stop = b
    if run.get("terminal", stop) != stop:
        raise ValueError("motion and terminal comparison disagree")
    cuts.add(stop)

    def motion(t):
        if t == stop:
            a, start, walk = stop, distance, 0
        else:
            if not 0 <= t < stop:
                raise ValueError(f"missing acquisition at {t}")
            a, _, start, walk = segments[bisect_right(segments, t, key=lambda s: s[0]) - 1]
        pos = tuple(
            (x + (t - a) * (walk >> r & 1)) % (pitch * length[r])
            for r, x in enumerate(start)
        )
        return pos, walk

    # Slot masks are in unrotated logical order. Track just transitions so
    # even a many-lap replay needs space proportional to the number of cuts.
    lives = run["life"]
    slots = ["FWDV".index(q["slot"][0]) * 7 + int(q["slot"][1:]) for q in lives]
    births, ends = Counter(), Counter()
    pulse = defaultdict(lambda: [0, 0, 0, 0])
    for i, q in enumerate(lives):
        start, end, bit = q["birth"], q["end"], 1 << slots[i]
        if births[start] & bit:
            raise ValueError(f"duplicate birth at {start}")
        births[start] |= bit
        cuts.add(start)
        if q["prep"] in ("X", "Z"):
            pulse[start]["XZ".index(q["prep"])] |= bit
        if end is not None:
            ends[end] |= bit
            cuts.add(end)
            if q["read"] in ("X", "Z"):
                pulse[end - 1][2 + "XZ".index(q["read"])] |= bit

    joins, splits = Counter(), Counter()
    toggle = defaultdict(lambda: [0, 0])
    stats = Counter()
    for c in run["contacts"]:
        a, b, axis = c["start"], c["stop"], c["axis"]
        i, j = slots[c["a"]], slots[c["b"]]
        r, col = divmod(i, 7)
        if axis not in (0, 1) or not 0 <= a < b <= stop:
            raise ValueError(f"invalid contact at {a}")
        for index in (c["a"], c["b"]):
            life = lives[index]
            if life["birth"] > a or (life["end"] is not None and life["end"] < b):
                raise ValueError(f"contact outside a lifetime at {a}")
        if axis:
            pos, walk = motion(a)
            if j != i + 7 or r >= 3 or walk >> r & 3:
                raise ValueError(f"invalid XX at {a}")
            upper, lower = (_x(length, pos, s, col, pitch) for s in (r, r + 1))
            if upper != lower or upper % pitch or not (banks[r] >> (upper // pitch) & 1):
                raise ValueError(f"uninstalled XX at {a}")
            stats["xx"] += 1
        elif j != 7 * r + (col + 1) % 7 or not _adjacent(length, r, col):
            raise ValueError(f"nonadjacent ZZ at {a}")
        joins[a] += 1
        splits[b - 1] += 1
        toggle[a][axis] ^= 1 << i
        toggle[b][axis] ^= 1 << i

    visits = {}
    for reader, name in enumerate(("sources", "readers")):
        for s in run.get(name, []):
            t = s["t"]
            row, col = divmod(slots[s["i"]], 7)
            vpanel = 7 * row + (col + t // pitch) % 7
            x = _x(length, motion(t)[0], row, col, pitch)
            kind = "MY" if reader else s["kind"]
            code = 1 + ("T", "Y", "MY").index(kind)
            for tick in range(s["rounds"]):
                at = t + tick - (0 if reader else s["rounds"])
                if at in visits:
                    raise ValueError(f"two instruments at {at}")
                visits[at] = (code, vpanel, t % pitch, tick, row, x)
                stats[kind] += 1
    for t in set(visits) | set(joins) | set(splits) | set(pulse):
        cuts.update((t, t + 1))
    boundaries = sorted(cuts)
    live = zz = xx = next_t = 0
    with Path(path).open() as stream:
        for line in stream:
            fields = line.split()
            if len(fields) not in (19, 20) or (full and len(fields) != 20):
                raise ValueError(f"missing gate data at {next_t}")
            t, n = map(int, fields[:2])
            if t != next_t or t >= stop or not 1 <= n <= pitch - t % pitch:
                raise ValueError(f"bad acquisition at {t}, expected {next_t}")
            next_t = t + n
            if next_t > boundaries[bisect_right(boundaries, t)]:
                raise ValueError(f"crossed an instruction or motion edge at {t}+{n}")
            live &= ~ends[t]
            if live & births[t]:
                raise ValueError(f"occupied lifetime at {t}")
            live |= births[t]
            if t in toggle:
                zz ^= toggle[t][0]
                xx ^= toggle[t][1]
            masks = (live, zz, xx, *pulse.get(t, (0, 0, 0, 0)))
            expected = tuple(_virtual(mask, t // pitch % 7) for mask in masks)
            if tuple(int(x, 16) for x in fields[2:9]) != expected:
                raise ValueError(f"logical masks disagree at {t}")
            edges = (int(t in joins), int(t in splits))
            if tuple(map(int, fields[9:11])) != edges:
                raise ValueError(f"join or split disagrees at {t}")
            pos, walk = motion(t)
            packed = sum(x << (16 * r) for r, x in enumerate(pos))
            if (int(fields[15], 16), int(fields[16], 16)) != (packed, walk):
                raise ValueError(f"physical displacement or speed disagrees at {t}")
            endpoints = xx | (xx << 7)
            for r in range(4):
                if (walk >> r & 1) and (endpoints >> (7 * r) & 127):
                    raise ValueError(f"motion while joined across a bridge at {t}")
            code, addr, phase, tick, row, x = visits.get(t, (0,) * 6)
            visit = tuple(int(fields[i]) for i in (11, 14, 17, 18))
            if visit != (code, tick, row, x) or (
                code and tuple(map(int, fields[12:14])) != (addr, phase)
            ):
                raise ValueError(f"station differs at {t}")
            if on_span is not None:
                station = (code - 1, row, x, tick) if code else None
                on_span(t, n, pos, walk, masks, edges, station)
            if len(fields) == 20:
                if n != 1:
                    raise ValueError("full gate record is compressed")
                wanted = encode(
                    d, length, banks, pos, walk, *masks, *edges, bool(code),
                    max(0, code - 1), row, x, tick,
                )
                got = int(fields[19], 16)
                if diff := got ^ wanted:
                    q = ((diff & -diff).bit_length() - 1) // 5
                    panel, loc = divmod(q, pitch * (d + 1))
                    k, panel = divmod(panel, sum(length))
                    raise ValueError(f"gate at {t} layer {k} panel {panel} site {loc}")
                stats["words"] += 6 * sum(length) * pitch * (d + 1)
            stats["rows"] += n
            stats["descriptors"] += 1
            stats["joins"] += joins[t]
            stats["parked_strip_rounds"] += n * (4 - walk.bit_count())
    if next_t != stop:
        raise ValueError(f"truncated acquisition {next_t} != {stop}")
    return dict(stats)
