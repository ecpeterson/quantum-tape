"""Check the local reverse Pauli flows used by the Lake geometry argument.

A slot holds two packet masks, for an X and a Z discrepancy respectively.
Selecting any linear functional of a packet selects one scalar coefficient
from each mask.  Equality of the two transverse coefficients at a join is
therefore checked simultaneously for every output functional.  This tests
packet discrepancies, not the signs of individual random surgery meters.

Run with python -m php.walk_lake_flow_check.  The check is independent of
distance, timing, noise and decoder success.
"""

import json
from collections import Counter
from itertools import product

from .walk_lake_machine import (
    DIRECT,
    PARITY,
    carry_gate,
    columns,
    inputs,
    outputs,
    steps,
)
from .walk_lake_program import CX04, H4, ROUTE_PACKETS, Measure, Readout
from .walk_route import frame

_FACTORY = (
    "INIT",
    "NARROW",
    "T+Y",
    "S+NARROW",
    "DUMP+NARROW",
    "S",
    "DUMP",
    "CHECK",
    "WAIT_OUT",
    "REJECT",
    "PORT",
    "HOLD",
)
_ROUTES = ("WAIT", "CX", *ROUTE_PACKETS)
_FIX = ("FIX0", "FIX1")
_FUSED = (*_FIX, "TAKE")
_READOUTS = tuple(Readout(mask) for mask in range(32))
# Once the guard is settled, the source and destination registers do
# not affect geometry. Audit both possible read bases on every lifetime.
_MEASURES = tuple(
    Measure(i, basis, reset)
    for i, basis in product(range(5), "ZX")
    for reset in ("ZXYT" if i == 4 else "ZX")
) + (Measure(0, "Y", "Z"), Measure(0, "Y", "X"))
_TEMPLATES = (
    *_FACTORY,
    *_ROUTES,
    *_FUSED,
    "EMPTY",
    H4,
    *_READOUTS,
    *_MEASURES,
    *PARITY,
)
_SELECTOR = 1 << 10
_Y_SIGN = 1 << 13


def parallel_pairs():
    """All allowed lane combinations except the fused INIT+NARROW blocks."""
    yield from product(_FACTORY, _ROUTES)
    # An independent linear gate may also run cold. The hot HOLD case
    # already occurs above. H4 borrows the port so it cannot overlap PORT.
    # A conditional frame operation uses WAIT regardless of the guard.
    yield from product(("EMPTY",), ("WAIT", *ROUTE_PACKETS))
    yield from product(("EMPTY", "HOLD"), (H4, *_READOUTS, *_MEASURES, *PARITY))


def _check(ok, name, message):
    if not ok:
        raise ValueError(f"{name}: {message}")


def _pull(name, meters, g, counts):
    """Undo an ordered list of projections, keeping each lifetime separate."""
    meters = list(meters)
    sources = []
    for layer in reversed(steps(name)):
        for op, axis, q, *rest in reversed(layer):
            counts[op] += 1
            if op == "prep":
                x, z = g.pop(q)
                if axis in ("X", "Z"):
                    # The prepared stabilizer acts trivially.
                    _check((x if axis == "X" else z) == 0, name, f"prep {axis} on {q}")
                    counts["css"] += 1
                else:
                    _check(axis in ("T", "Y"), name, "unknown source")
                    if axis == "Y":
                        _check(x == z, name, f"Y stabilizer on {q}")
                    # Keep distinct launches even when H4 reuses D5.
                    sources.append((axis, q, x, z))
                continue

            _check(bool(meters), name, "missing meter")
            m = meters.pop()
            # An X discrepancy flips a Z read or ZZ contact and conversely.
            if axis == "Y":
                _check(op == "read", name, "only a reader can use Y here")
                g[q] = [m, m]
                continue
            s = "ZX".index(axis)
            if op == "read":
                g[q] = [0, 0]
                g[q][s] = m
            else:
                _check(op == "join", name, "unknown operation")
                (r,) = rest
                _check(g[q][1 - s] == g[r][1 - s], name, f"transverse lips {q}, {r}")
                g[q][s] ^= m
                g[r][s] ^= m
    _check(not meters, name, "extra meter")
    _check(set(g) == set(inputs(name)), name, "entry support")
    return tuple(reversed(sources))


def _stock(slots):
    return {q: [1 << int(q[1]), 32 << int(q[1])] for q in slots}


def _reset_quotient(name, mask):
    """Keep all packet coordinates except the new stabilizer direction.

    Erase X for |+>, Z for |0>, or identify Z with X for |Y+>.
    A raw |T> source has no stabilizer ambiguity.
    The kernel is precisely the new preparation Pauli. In particular
    the retiring wire's read bit (10) is always independent of it.
    """
    x, z = 1 << name.wire, 32 << name.wire
    if name.reset == "X":
        return mask & ~x
    if name.reset == "Z":
        return mask & ~z
    if name.reset == "T":
        return mask
    return (mask & ~z) ^ (x if mask & z else 0)


def _contract(name):
    """Boundary maps computed from the ideal gates, independent of the meters."""
    before = _stock(inputs(name))
    after = _stock(outputs(name))
    sources = ()
    if isinstance(name, Readout):
        # A destructive X read retains only the Z discrepancy and vice versa.
        for i in range(5):
            bit = 1 << i
            before[f"D{i}"] = [0, bit] if bit & name.x_mask else [bit, 0]
    elif isinstance(name, Measure):
        q = f"D{name.wire}"
        before[q] = [
            0 if name.basis == "X" else _SELECTOR,
            0 if name.basis == "Z" else _SELECTOR,
        ]
        if name.reset == "Y":
            sign = 1 << name.wire
            sources = (("Y", q, sign, sign),)
        elif name.reset == "T":
            sources = (("T", q, 1 << name.wire, 32 << name.wire),)
    elif name in PARITY:
        # Frozen selector. Only D2 and its spectators survive. X3
        # anticommutes with both ZZ meters so its two terms cancel.
        jz = 128 if name in ("PAR1", "DIR1") else 0
        before["D2"] = [4 ^ _SELECTOR, 128]
        before["D3"] = [0, 128]
        before["D4"] = [_SELECTOR ^ jz, 128]
        if name not in DIRECT:
            sources = (("Y", "V4", jz, jz),)
    elif name == "TAKE":
        before["D4"] = [_SELECTOR, 0]
        before["D5"] = [1 << 4, 1 << 9]
    elif name == "INIT":
        for pair in after.values():
            pair[0] = 0
    elif name == "PORT":
        before["F0"] = after["D5"] = [1, 2]
    elif name == "REJECT":
        before["F0"] = [0, 1 << 10]
    elif name == "CHECK":
        for i in range(1, 5):
            before[f"F{i}"] = [0, 1 << (9 + i)]
    elif name == "T+Y":
        before["F4"][0] ^= _SELECTOR
        sources = (("T", "F5", _SELECTOR, 1 << 9), ("Y", "F5", _Y_SIGN, _Y_SIGN))
        after["F5"] = [_Y_SIGN, _Y_SIGN]
    elif name in _FIX or name == "CX" or isinstance(name, tuple):
        gate = name if isinstance(name, tuple) else CX04
        for i in range(5):
            before[f"D{i}"] = [carry_gate(gate, 1 << i), carry_gate(gate, 32 << i)]
        if name in _FIX:
            z = before["D4"][1]
            correction = z if name == "FIX1" else 0
            before["D4"][0] ^= _SELECTOR ^ correction
            before["D5"] = [_SELECTOR, z]
            sources = (("Y", "D5", correction, correction),)
        elif name == H4:
            # A wrong Y sign adds the leg's rotation axis. Conjugating
            # through the remaining legs sends the three errors to X,Y,Z.
            x, z = 1 << 4, 1 << 9
            sources = (
                ("Y", "D5", x, x),
                ("Y", "V4", x | z, x | z),
                ("Y", "D5", z, z),
            )
    else:
        if name.endswith("NARROW"):
            for i in range(5):
                before[f"F{i}"] = [frame(1 << i, "X"), frame(1 << i, "Z") << 5]
        if name.startswith("S"):
            # The factory folds the ZZ result into Z4 before the route.
            before["F4"][0] ^= _SELECTOR
            before["F5"] = [_SELECTOR, before["F4"][1]]
        elif name.startswith("DUMP"):
            before["F5"] = [0, 0]
    return before, after, sources


def _template(name, counts):
    meters, x, z = columns(name)
    before, after, sources = _contract(name)
    _check(x.keys() == z.keys() == after.keys(), name, "exit support")
    g = {q: [x[q], z[q]] for q in after}
    _check(g == after, name, "exit masks")
    if name in PARITY:
        _check(
            [i for i, m in enumerate(meters) if m & _SELECTOR] == [0, 1],
            name,
            "selector must use both ZZ meters only",
        )
        # Check the two fresh Z lifetimes modulo their stabilizers.
        for q in ("D3", "D4"):
            g[q][1] = 0
    if isinstance(name, Measure):
        # Validate the full exported frame above before taking the
        # quotient. Pull all functionals annihilating the gauge at once.
        # Forbid leaking even a gauge bit from the old wire into the new.
        _check(tuple(meters) == (_SELECTOR,), name, "retired read sign")
        g = {q: [_reset_quotient(name, mask) for mask in pair] for q, pair in g.items()}
    if name in (*_FIX, "T+Y"):
        q = "F" if name == "T+Y" else "D"
        first = next(op for layer in steps(name) for op in layer if op[0] != "prep")
        _check(first == ("join", "Z", q + "4", q + "5"), name, "selector location")
        _check(
            [j for j, m in enumerate(meters) if m & _SELECTOR] == [0],
            name,
            "selector depends on a later meter",
        )
    got = _pull(name, meters, g, counts)
    _check(sources == got, name, "launched source masks")
    _check(g == before, name, "incoming Pauli transport")
    return g


def _footprint(name):
    """Whole-template reservation, including source runways and work rows."""
    used = set(inputs(name))
    runways = set()
    for layer in steps(name):
        for op, axis, q, *rest in layer:
            used.update((q, *rest))
            if op == "join":
                if axis == "Z":
                    neighbor = q[0] + str((int(q[1]) + 1) % 7)
                else:
                    neighbor = {"F": "W", "W": "D", "D": "V"}.get(q[0], "?") + q[1]
                _check(rest == [neighbor], name, f"non-neighbor contact at {q}")
            if op == "read" and axis == "Y":
                # D6 remains free behind D0. D3 must retire at the
                # exact cut when D4 stops to begin its fixed reader.
                if q == "D0":
                    runways.add("D6")
                else:
                    _check(
                        q == "D4" and ("read", "X", "D3") in layer,
                        name,
                        "occupied Y reader runway",
                    )
            if op == "prep" and axis in ("T", "Y"):
                vertical = name in (H4, *PARITY) and (axis, q) == ("Y", "V4")
                reset = isinstance(name, Measure) and (axis, q) == (name.reset, "D4")
                _check(q in ("F5", "D5") or vertical or reset, name, "source location")
                runways.add(q[0] + str((int(q[1]) + 1) % 7))
    _check(used.isdisjoint(runways), name, "occupied source runway")
    return used | runways


def _pairs(names):
    used = {name: _footprint(name) for name in names}
    for right in _FIX:
        prefix = [
            [("join", "Z", "D4", "D5")],
            [("read", "X", "D5")],
            [("prep", "Y", "D5")],
        ]
        _check(steps(right)[:3] == prefix, right, "adaptive prefix")
    for variants, n in ((DIRECT, 2), (PARITY[:2], 3)):
        _check(
            steps(variants[0])[:n] == steps(variants[1])[:n],
            variants,
            "adaptive prefix",
        )
    pairs = tuple(parallel_pairs())
    _check(len(set(pairs)) == len(pairs), "catalogue", "duplicate pair")
    for left, right in pairs:
        _check(used[left].isdisjoint(used[right]), (left, right), "shared slot")
    for right in _FUSED:
        _check(
            (used["INIT"] | used["NARROW"]).isdisjoint(used[right]),
            right,
            "shared slot in fused block",
        )
    return len(pairs) + len(_FUSED)


def _dock(entry):
    # T+Y retains only the sign X5 xor Z5 of its fresh Y. The next packet
    # can use this sign because its ZZ byproduct is folded into Z4 before
    # the possible route. Its raw meter alone would not have this property.
    _, x, z = columns("T+Y")
    for name in ("S", "DUMP", "S+NARROW", "DUMP+NARROW"):
        target = entry["NARROW"]["F4"][1] if name.endswith("NARROW") else 1 << 9
        sign = target if name.startswith("S") else 0
        for old, new in zip((x["F5"], z["F5"]), entry[name]["F5"], strict=True):
            supplied = sign if old & _Y_SIGN else 0
            needed = (new & 1023) ^ (target if new & _SELECTOR else 0)
            _check(supplied == needed, name, "Y sign projection")


def _fused(narrow):
    # The fused block exports a NARROW packet, even though the five inputs
    # were fresh |+>. Exactly the functionals annihilating their X gauge
    # can be pulled through these preps. Check all of them, including zero.
    _check(not columns("INIT")[0] and len(steps("INIT")) == 1, "INIT", "fused prep")
    _check(outputs("INIT") == inputs("NARROW"), "INIT", "fused support")
    valid = [
        w
        for w in range(1024)
        if not any((w & x).bit_count() & 1 for x, _ in narrow.values())
    ]
    _check(valid == list(range(0, 1024, 32)), "INIT+NARROW", "initial X gauge")
    for w in valid:
        g = {q: [(v & w).bit_count() & 1 for v in pair] for q, pair in narrow.items()}
        _pull("INIT", (), g, Counter())
    return len(valid)


def audit():
    """Return JSON-safe counts or raise ValueError on a failed identity."""
    counts = Counter()
    entry = {name: _template(name, counts) for name in _TEMPLATES}
    _dock(entry)
    return {
        "templates": len(_TEMPLATES),
        "addressed_gates": len(ROUTE_PACKETS),
        "disjoint_pairs": _pairs(_TEMPLATES),
        "joins": counts["join"],
        "reads": counts["read"],
        "css_preparations": counts["css"],
        "source_preparations": counts["prep"] - counts["css"],
        "fused_valid_duals": _fused(entry["NARROW"]),
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
