"""Distance-seven physical input regions for the fixed box decoder.

Only the live detector pins are restricted. Each case retains the entire
signed incidence graph in lab bins, including parallel edges. Detector
numbers here are reproducible against the compiled circuits. The tests
check the underlying fault locations separately from the decoder.
"""
from dataclasses import dataclass
from functools import cache
from itertools import combinations

from .walk_local_lift import Column


@dataclass(frozen=True)
class PhysicalCase:
    name: str
    pos: list[tuple]
    edges: list[Column]
    pins: tuple[int, ...]
    vectors: dict[str, tuple[int, ...]]
    width: int = 14
    d: int = 7
    period: int = 56
    scales: tuple[int, ...] = (2, 4)


def _subsets(pins, names):
    """Exercise every subset of four pins. Give the witnesses stable names."""
    return {names.get(h, "hits_" + "_".join(map(str, h)) if h else "quiet"): h
            for k in range(len(pins)+1) for h in combinations(pins, k)}


def _join(old, new):
    """Identify the entire outgoing T+Y port with the incoming S checks."""
    from .walk_port_rank import layout

    old_pos, old_edges = old
    new_pos, new_edges = new
    _, outgoing, rows = layout(7, "T+Y")
    incoming, _, _ = layout(7, "S")
    if not outgoing or outgoing != incoming:
        raise ValueError("incompatible T+Y and S ports")
    offset = len(old_pos) - len(outgoing)
    pos = old_pos[:offset] + [(t+len(rows), x, y) for t, x, y in new_pos]
    if pos[:len(old_pos)] != old_pos:
        raise ValueError("misaligned shared comparisons")
    # Preserve both edge families, with the earlier lap first. Each
    # packet retains its own local convention until the frame consumes it.
    edges = old_edges.copy()
    for edge in new_edges:
        hits = frozenset(offset+v for v in edge.detectors)
        edges.append(Column(pos[min(hits)], hits, edge.label << 14))
    return pos, edges, offset


@cache
def _cases():
    from .walk_incidence import incidence

    narrow = incidence(7, "NARROW")[:2]
    source = incidence(7, "T+Y")[:2]
    joined_pos, joined_edges, offset = _join(source, incidence(7, "S")[:2])

    # X reset faults at ticks 49, 55, 61 along the first ZZ surgery.
    # A path to the seam at D2078 also realizes odd subsets.
    route = (2352, 2648, 2944, 3240)
    # Four signed ends on the top boundary. The first three block
    # one another at t=2. The fourth extends that conflict through t=4.
    promote = (1496, 2088, 2663, 3537)
    # D8434 and D8598 share one lab bin. D8598 and D8752 compare the
    # same check center on opposite sides of a retirement and reset.
    retire = (8434, 8598, 8752, 9045)
    # Inclusive wedge. D241 comes from an X on the left column. Each
    # adjacent pair of nonseed top-row Z faults gives the same singleton.
    wedge = (241, 243, 249, 255)
    vectors = _subsets(wedge, {(241,): "selector_reset", (243,): "top_z_1",
                               (249,): "top_z_2", (255,): "top_z_3"})
    # M on wire 205 in the first merged row (row 8, report bit 279).
    report = (2289, 2568)
    vectors["selector_report"] = report
    vectors["report_and_top_z"] = (249, *report)
    # The Y transition report touches the shared row. S's first
    # readout and a Z on its data contribute in the upper packet.
    y_s = (27818, 28104, offset+340, offset+341)
    return (
        PhysicalCase("route", *narrow, route, _subsets(route, {
            (route[0], route[-1]): "three_resets"})),
        PhysicalCase("promote", *narrow, promote, _subsets(promote, {
            promote[:3]: "promoted", promote: "unresolved"})),
        PhysicalCase("retire", *narrow, retire, _subsets(retire, {
            retire[1:3]: "retire_reset", retire[:2]: "same_bin"})),
        PhysicalCase("wedge", *source, wedge+report, vectors),
        PhysicalCase("y_s", joined_pos, joined_edges, y_s, _subsets(y_s, {
            y_s[:3]: "y_and_s", y_s[:2]: "y_report"}), width=28),
    )


def physical_cases():
    """Yield the shared, read-only fixtures in a deterministic order."""
    yield from _cases()
