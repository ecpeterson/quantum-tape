"""Fix the packet convention at ordinary handoffs without any live retagging.

An incoming ordinary syndrome vertex should admit zero as its base. At an
outgoing port the base on the preceding vertex must include the intervening
edge label. Thus crossing the join preserves the left route, and a delayed
right exit has exactly the conjugated delta. The mixed Y dock requires
the receiving S chart as a reference on comparable outgoing edges.
"""

from functools import lru_cache

from .walk_dual import forward, sheet
from .walk_noisy import PARK
from .walk_parity_atlas import Atlas, compile_atlas
from .walk_program import DOCK, split_action


def reversals(d, key, receiver_rounds=None):
    """Solve one orientation constraint per chart at both ends of a lap."""
    rounds = receiver_rounds if key == PARK else None
    g = sheet(d, key, rounds)
    entries = compile_atlas(d, key, rounds).entries
    convention = {}

    def require(v, edge):
        base, delta, _ = entries[v]
        diff = base ^ edge
        if diff not in (0, delta):
            raise ValueError(f"no neutral choice for {key}, vertex {v}")
        if convention.setdefault(delta, diff) != diff:
            raise ValueError(f"inconsistent orientation for {key}, chart {delta}")

    dock = DOCK * (2 * d + 2)
    for v, (x, _) in enumerate(g.incoming):
        if x < dock:
            require(v, 0)
    for u, (x, _) in enumerate(g.outgoing, g.n):
        if x < dock:
            for v, mask in g.near[u].items():
                if v < g.n:
                    require(v, mask)
    if key[1]:
        # Both WAIT+Y and T+Y produce a tentative Y sign. S turns it into a
        # Z4 frame bit. DUMP erases the sign. Only the S branch gives
        # a nonzero comparison, so this is independent of the live choice.
        successor = ("S", False, "")
        target = aligned_atlas(d, successor).entries
        if g.outgoing != sheet(d, successor).incoming:
            raise ValueError("Y source and S receiver disagree on dock ports")
        y_mask = 1 << 13
        for i, (x, _) in enumerate(g.outgoing):
            if x < dock:
                continue
            dest, tag, _ = target[i]
            for v, edge in g.near[g.n + i].items():
                if v >= g.n:
                    continue
                base, m, _ = entries[v]
                if m != y_mask or forward(m, "S") != tag:
                    continue
                diff = forward(base ^ edge, "S") ^ dest
                if diff not in (0, tag):
                    raise ValueError("no consistent Y sign at dock")
                require(v, base ^ (m if diff else 0))
        if y_mask not in convention:
            raise ValueError("no comparable Y-to-S edges")
    return frozenset(m for m, diff in convention.items() if diff)


@lru_cache(maxsize=32)
def aligned_atlas(d, key, receiver_rounds=None):
    """Orient each chart once. A reversal preserves both response choices."""
    atlas = compile_atlas(d, key, receiver_rounds)
    reverse = reversals(d, key, receiver_rounds)
    if not reverse:
        return atlas
    entries = [
        (base ^ m, m, (d - q[0], q[1])) if m in reverse else (base, m, q)
        for base, m, q in atlas.entries
    ]
    return Atlas(entries, atlas.components, atlas.last, atlas.max_distance)


def _changed(old, new, edge, op):
    """Classify an edge outside the common, nonzero two-choice test."""
    base, m, _ = old
    dest, delta, _ = new
    tag = forward(m, op)
    before = "single" if not m else "erased" if not tag else "binary"
    after = "binary" if delta else "single"
    category = before + "_to_" + after
    if tag and delta:
        assert tag != delta
        category = "different_nonzero"
    carried = forward(base ^ edge, op)
    old_set = {carried, carried ^ tag}
    new_set = {dest, dest ^ delta}
    common = old_set & new_set
    assert len(common) <= 1
    return category, sorted(old_set), sorted(new_set), bool(common)


def _controller_masks(op, masks):
    """The S branch maps bit 10 to Z4, or to Z3 when routing."""
    dock, macro = split_action(op)
    if dock != "S":
        return sorted(set(masks))
    equivalent = 1024 | (256 if macro else 512)
    return sorted({m ^ equivalent if m & 1024 else m for m in masks})


def _audit_disjoint(section, op, old_set, new_set):
    """Keep a histogram of the raw disjoint sets and their controller images."""
    carried = _controller_masks(op, old_set)
    receiver = _controller_masks(op, new_set)
    shared = sorted(set(carried) & set(receiver))
    data = section.setdefault("controller_on_disjoint", dict(intersect=0, disjoint=0, patterns=[]))
    data["intersect" if shared else "disjoint"] += 1
    for pattern in data["patterns"]:
        if (pattern["transferred"], pattern["receiver"]) == (old_set, new_set):
            pattern["edges"] += 1
            break
    else:
        data["patterns"].append(
            dict(
                transferred=old_set,
                receiver=new_set,
                normalized_transferred=carried,
                normalized_receiver=receiver,
                intersection=shared,
                edges=1,
            )
        )


def _count(table, kind, amount, overlap):
    total = table.setdefault(kind, dict(edges=0, intersect=0, disjoint=0))
    total["edges"] += amount
    total["intersect"] += overlap
    total["disjoint"] += amount - overlap


def check_join(d, first, second):
    """Evaluate signed contributions on every physical cross-sheet edge."""
    from .walk_lap import name

    a = sheet(d, first)
    b = sheet(d, second)
    assert a.outgoing == b.incoming
    raw_a, raw_b = (compile_atlas(d, k).entries for k in (first, second))
    fixed_a, fixed_b = (aligned_atlas(d, k).entries for k in (first, second))
    sections = {}
    for u, (x, _) in enumerate(b.incoming):
        for v, edge in a.near[a.n + u].items():
            if v >= a.n:
                continue
            tag = forward(fixed_a[v][1], second[0])
            delta = fixed_b[u][1]
            group = "dock" if x >= DOCK * (2 * d + 2) else "data"
            section = sections.setdefault(
                group, dict(common=0, changed=0, bad_before=0, bad_after=0)
            )
            if tag != delta or not tag:
                section["changed"] += 1
                category, old_set, new_set, shared = _changed(
                    fixed_a[v], fixed_b[u], edge, second[0]
                )
                _count(section.setdefault("categories", {}), category, 1, int(shared))
                if not shared:
                    _audit_disjoint(section, second[0], old_set, new_set)
                    section.setdefault(
                        "first_disjoint",
                        dict(
                            old_vertex=v,
                            incoming_vertex=u,
                            edge=edge,
                            old_chart=fixed_a[v],
                            incoming_chart=fixed_b[u],
                            transferred=old_set,
                            receiver=new_set,
                        ),
                    )
                continue
            section["common"] += 1
            for phase, old, new in (("before", raw_a, raw_b), ("after", fixed_a, fixed_b)):
                # Both ways to finish (here or across the handoff) must
                # give the same packet for either choice of left/right.
                bad = any(
                    forward(old[v][0] ^ (old[v][1] * bit) ^ edge, second[0])
                    != new[u][0] ^ (new[u][1] * bit)
                    for bit in (0, 1)
                )
                section["bad_" + phase] += int(bad)
    assert all(part["bad_after"] == 0 for part in sections.values())
    return dict(first=name(*first), second=name(*second), **sections)


def audit(d):
    from .walk_dual_rtl import _keys
    from .walk_lap import name

    joins = [check_join(d, a, b) for a, b in _keys() if b is not None]
    keys = sorted({key for pair in _keys() for key in pair if key is not None})
    flipped = {name(*k): sorted(reversals(d, k)) for k in keys}
    totals = {
        key: sum(row["data"][key] for row in joins)
        for key in ("common", "changed", "bad_before", "bad_after")
    }
    categories = {"data": {}, "dock": {}}
    for region, table in categories.items():
        for row in joins:
            section = row.get(region, {})
            for kind, counts in section.get("categories", {}).items():
                _count(table, kind, counts["edges"], counts["intersect"])
        assert sum(item["edges"] for item in table.values()) == sum(
            row.get(region, {}).get("changed", 0) for row in joins
        )
    return dict(d=d, flipped=flipped, data=totals, categories=categories, joins=joins)


if __name__ == "__main__":
    import json

    print(json.dumps([audit(d) for d in (5, 7)], indent=2))
