"""Compile the Clifford wiring into reusable, signed local gate stencils.

No shot or previous grid image is needed. X and Z legs at the output of a
physical gate each affect a few checks and frame bits. Number those checks
within a neighborhood. The device XORs the selected legs, then maps the
surviving local indices to the current detector addresses. A Y fault selects
both legs of one operand. A two-wire channel can select all four.
"""

from bisect import bisect_left
from functools import cache
from itertools import chain

from .walk_pair_cover import NAMES
from .walk_pair_parities import _source


def _gates(circuit):
    """Reverse Clifford flow. Positive tokens are checks, negative ones signs."""
    zero = frozenset()
    rec = [zero] * circuit.num_measurements
    ops = list(circuit)
    count = check = 0
    for op in ops:
        if op.name == "DETECTOR":
            check += 1
            token = {check}
        elif op.name == "OBSERVABLE_INCLUDE":
            token = {-1 - int(op.gate_args_copy()[0])}
        else:
            count += op.num_measurements
            continue
        for t in op.targets_copy():
            if t.is_measurement_record_target:
                rec[count + t.value] ^= token

    x = [zero] * circuit.num_qubits
    z = x.copy()
    for op in reversed(ops):
        a = op.name
        if a in ("TICK", "DETECTOR"):
            continue
        if a in ("OBSERVABLE_INCLUDE", "MPP"):
            groups = op.target_groups() if a == "MPP" else [op.targets_copy()]
            for group in reversed(groups):
                if a == "MPP":
                    count -= 1
                    token = rec[count]
                else:
                    token = {-1 - int(op.gate_args_copy()[0])}
                for t in group:
                    if t.is_x_target or t.is_y_target:
                        z[t.value] ^= token
                    if t.is_z_target or t.is_y_target:
                        x[t.value] ^= token
            continue
        wires = [t.value for t in op.targets_copy()]
        if a in ("CX", "CZ"):
            for u, v in zip(wires[::2], wires[1::2], strict=True):
                if a == "CX":
                    x[u] ^= x[v]
                    z[v] ^= z[u]
                else:
                    x[u] ^= z[v]
                    x[v] ^= z[u]
        elif a in ("M", "MX"):
            for u in reversed(wires):
                count -= 1
                x[u] = z[u] = zero
                (x if a == "M" else z)[u] = rec[count]
                yield (rec[count],)
        elif a in ("R", "RX"):
            for u in wires:
                x[u] = z[u] = zero
        elif a in ("X_ERROR", "Z_ERROR"):
            for u in wires:
                yield ((x if a == "X_ERROR" else z)[u],)
        elif a == "DEPOLARIZE1":
            for u in wires:
                yield x[u], z[u]
        elif a == "DEPOLARIZE2":
            for u, v in zip(wires[::2], wires[1::2], strict=True):
                yield x[u], z[u], x[v], z[v]
        elif a in ("H", "SQRT_X", "C_XYZ", "C_ZYX"):
            for u in wires:
                if a == "H":
                    x[u], z[u] = z[u], x[u]
                elif a == "SQRT_X":
                    z[u] ^= x[u]
                elif a == "C_XYZ":
                    x[u], z[u] = x[u] ^ z[u], x[u]
                else:
                    x[u], z[u] = z[u], x[u] ^ z[u]
        else:
            raise ValueError(f"unhandled Clifford channel {a}")
    if count or check != circuit.num_detectors:
        raise ValueError("record numbering mismatch")


def neighborhoods(circuit):
    """Give each check its incident gates, including the other operand's legs.

    Every retained channel is a full binary span. If different columns of
    one gate touch two checks then some combination hits both. This lets us
    form the neighbor list without expanding the 15 alternatives per CX.
    """
    groups = [set() for _ in range(circuit.num_detectors)]
    for legs in _gates(circuit):
        for v in frozenset().union(*legs):
            if v > 0:
                groups[v - 1].add(legs)
    for v, group in enumerate(groups, 1):
        neighbors = sorted({v} | {u for col in chain.from_iterable(group) for u in col if u > 0})
        if len(neighbors) > 25:
            raise ValueError("local check index overflow")
        columns = {u: 1 << i for i, u in enumerate(neighbors)}
        columns.update({-i - 1: 1 << (25 + i) for i in range(14)})
        legs = {col: sum(map(columns.__getitem__, col)) for col in chain.from_iterable(group)}
        yield (
            neighbors,
            neighbors.index(v),
            tuple(sorted(tuple(map(legs.__getitem__, g)) for g in group)),
        )


@cache
def programs(center, families):
    """Select an actual gate witness for each distinct visible signature."""
    candidates = {}
    for gate in families:
        paths = {0: ()}
        for col in gate:
            paths.update({s ^ col: path + (col,) for s, path in paths.items() if col})
        for s, path in paths.items():
            if s & (1 << center) and (s not in candidates or len(path) < len(candidates[s])):
                candidates[s] = path

    def rank(s):
        hits = tuple(i for i in range(25) if s & (1 << i))
        return hits[-1], -len(hits), hits

    return tuple((s, candidates[s]) for s in sorted(candidates, key=rank))


def _tie_keys(circuit, rows):
    """Break equal-support sign ties by original physical location, as in Stim.

    The only such ambiguity for these 15 pieces is at the unprotected T
    input. Ask for locations only for signatures found by our own gate walk.
    """
    import stim

    from .walk_stream_channels import _physical_key

    query = stim.DetectorErrorModel()
    for hits, sign in sorted(rows):
        query.append(
            "error",
            0.001,
            [stim.target_relative_detector_id(v) for v in hits]
            + [stim.target_logical_observable_id(i) for i in range(14) if sign >> i & 1],
        )
    keys = {}
    for item in circuit.explain_detector_error_model_errors(dem_filter=query):
        terms = [t.dem_target for t in item.dem_error_terms]
        hits = tuple(sorted(t.val for t in terms if t.is_relative_detector_id()))
        mask = sum(1 << t.val for t in terms if t.is_logical_observable_id())
        keys[hits, mask] = min(map(_physical_key, item.circuit_error_locations))
    if keys.keys() != rows:
        raise ValueError("missing physical alternatives")
    return keys


def _sites(circuit):
    """Local paths in stable anchor order, also serving inverse queries."""
    from itertools import pairwise

    mask = (1 << 25) - 1
    pending = []
    seen = {}
    tied = set()
    for neighbors, center, families in neighborhoods(circuit):
        if (center, families) not in seen:
            paths = programs(center, families)
            duplicates = {a & mask for (a, _), (b, _) in pairwise(paths) if a & mask == b & mask}
            seen[center, families] = paths, duplicates
        paths, duplicates = seen[center, families]
        if duplicates:
            keys = {}
            for s, _ in paths:
                if s & mask in duplicates:
                    hits = tuple(v - 1 for i, v in enumerate(neighbors) if s >> i & 1)
                    keys[s] = (hits, s >> 25)
                    tied.add(keys[s])
            pending.append((neighbors, center, paths, keys))
        else:
            pending.append((neighbors, center, paths, None))
    order = _tie_keys(circuit, tied) if tied else {}
    for neighbors, center, paths, keys in pending:
        if keys:

            def rank(entry, keys=keys):
                s = entry[0]
                hits = tuple(i for i in range(25) if s >> i & 1)
                return hits[-1], -len(hits), hits, order.get(keys.get(s), ())

            paths = tuple(sorted(paths, key=rank))
        yield neighbors, center, paths


def _write(folder, name, width, data, depth):
    if len(data) > depth or min(data) < 0 or max(data) >= 1 << width:
        raise ValueError(("ROM overflow", name, len(data), depth))
    with (folder / (name + ".hex")).open("w") as f:
        for w in data:
            f.write(f"{w:0{(width + 3) // 4}x}\n")
        if len(data) < depth:
            f.write(f"@{depth - 1:x}\n0\n")
    return (width * depth + 7) // 8


def write(folder):
    """Return placement fields for the common instruction and memory statistics."""
    import numpy as np

    from .walk_pair_parts import _path
    from .walk_teleport_factory import _cache_dir

    # A leg is {14 sign bits, 25 relative check bits}. The hardware
    # combines up to four legs of one physical gate in parallel.
    legs = {0: 0}
    offsets, rules, arc_lists, placements = {}, {}, {}, {}
    choices, arcs, checks = [], [], []
    layouts = [0] * 4096
    headers = [0] * 16
    times, prefix = [], [0] * 4096
    channels = 0
    cached = {}

    def gate_list(center, path):
        key = center, path
        if key in cached:
            return cached[key]
        pos = len(choices)
        first = count = 0
        for j, (s, cols) in enumerate(path):
            bits = s & ((1 << 25) - 1)
            if not 1 <= bits.bit_count() <= 4 or not 1 <= len(cols) <= 4:
                raise ValueError("gate signature width")
            if bits.bit_length() == center + 1:
                if count == 0:
                    first = j
                if j != first + count:
                    raise ValueError("noncontiguous anchors")
                count += 1
            choices.append(
                sum(legs.setdefault(v, len(legs)) << (12 * k) for k, v in enumerate(cols))
            )
        if len(path) >= 128:
            raise ValueError("cursor overflow")
        cached[key] = (pos, len(path), first, count)
        return cached[key]

    for code, name in enumerate(NAMES, 1):
        positions, circuit = _source(code)
        path = (
            _path(7, name)
            if name in ("PORT", "CX", "FIX0", "FIX1")
            else _cache_dir() / f"d7-{name}.npz"
        )
        # Elementary cuts for the upper box solver differ from physical
        # channels. Preserve generator order including parallel open arcs.
        graph = [[] for _ in positions]
        with np.load(path, allow_pickle=False) as data:
            for u, v, sign in data["edges"].tolist():
                graph[u].append((v + 1 if u != v else 0, sign))
                if u != v:
                    graph[v].append((u + 1, sign))
        rows = circuit.num_ticks // 6
        port = {0: 0, rows: 0}
        tick = 0
        for op in circuit:
            if op.name == "TICK":
                tick += 1
            if op.name == "MPP":
                port[tick // 6] += op.num_measurements
        base = (1 << 22) | (code << 18)
        headers[code] = (
            base
            | len(positions) << 32
            | rows << 52
            | port[0] << 68
            | port[rows] << 84
            | (65536 + (code << 8)) << 100
        )
        local_times = [p[0] for p in positions]
        first = [bisect_left(local_times, t) for t in range(rows + 2)]
        for t, i in enumerate(first):
            prefix[code * 256 + t] = i + 1
        times.extend(local_times)
        entries = []
        for i, (ns, center, paths) in enumerate(_sites(circuit)):
            _, x, y = positions[i]
            rel = tuple(u - i - 1 for u in ns)
            if min(rel) < -1024 or max(rel) > 1023 or x >= 64 or y >= 32:
                raise ValueError("stencil address overflow")
            shift = offsets.setdefault(rel, len(offsets))
            start, length, sub, number = gate_list(center, paths)
            channels += number
            arc = tuple((sign << 5) | (ns.index(v) if v else 31) for v, sign in graph[i])
            if len(arc) > 7:
                raise ValueError("arc count overflow")
            if arc not in arc_lists:
                arc_lists[arc] = len(arcs)
                arcs.extend(arc)
            desc = (
                start
                | length << 19
                | sub << 26
                | number << 33
                | len(ns) << 40
                | arc_lists[arc] << 45
                | len(arc) << 61
            )
            rule = rules.setdefault(desc, len(rules))
            entries.append(x | y << 6 | shift << 11 | rule << 26)
        for t in range(rows + 1):
            row = tuple(entries[first[t] : first[t + 1]])
            if row not in placements:
                placements[row] = len(checks)
                checks.extend(row)
            layouts[code * 256 + t] = (first[t] + 1) | (placements[row] << 16)
    # The common prefix was executed before the S bit existed. Retain
    # both frame conventions and choose the convention on a later query.
    for dt in range(65):
        a, b = 5 * 256 + dt, 6 * 256 + dt
        if layouts[a] & 65535 != layouts[b] & 65535:
            raise ValueError("FIX input numbering differs")
        layouts[a] |= (layouts[b] >> 16) << 35
    programs.cache_clear()
    if len(choices) >= 1 << 19 or len(arcs) >= 1 << 16 or len(legs) > 4096:
        raise ValueError("stencil dictionary overflow")
    size = sum(
        [
            _write(folder, "shape", 128, headers, 16),
            _write(folder, "prefix", 16, prefix, 4096),
            _write(folder, "times", 8, times, 411000),
            _write(folder, "checks", 40, checks, 262144),
            _write(
                folder,
                "offsets",
                275,
                [sum((v & 2047) << (11 * i) for i, v in enumerate(ns)) for ns in offsets],
                32768,
            ),
            _write(folder, "rules", 64, list(rules), 16384),
            _write(folder, "choices", 48, choices, 524288),
            _write(folder, "legs", 39, list(legs), 4096),
            _write(folder, "arcs", 19, arcs, 65536),
        ]
    )
    return layouts, {
        "bytes": size,
        "vertices": len(times),
        "channels": channels,
        "stencils": len(rules),
        "placements": len(checks),
        "offsets": len(offsets),
        "arcs": len(arcs),
        "choices": len(choices),
        "legs": len(legs),
    }
