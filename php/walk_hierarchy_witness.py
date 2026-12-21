"""Finite erasure certificate for a quiet ten-update chart.

Run python -m php.walk_hierarchy_witness. See docs/walking-hierarchy-eroder.md
for why these finite inputs cover the terminal case of the contraction.
"""
import json

from .walk_ca import parity
from .walk_hierarchy import Hierarchy


def _even_lanes(n):
    """Column i of the truth table of all n-bit even strings, bit-sliced."""
    # A lane number is the first n-1 input bits, low bit first.
    all_lanes = (1 << (1 << (n - 1))) - 1
    bits = []
    for j in range(n - 1):
        block = 1 << j
        bits.append((all_lanes // ((1 << block) + 1)) << block)
    return bits + [parity(bits)]


def _window(masks, phase, left):
    """Two intake ticks. Coordinate zero is the first column right of center."""
    chart = Hierarchy(33)
    center = chart.layout[0].w // 2
    chart.t = phase
    last_charge = last_field = -1
    for j in range(12):
        inputs = {}
        if j < 2:
            for x in range(4):
                for y in range(2):
                    inputs[center + 1 + left + x, y] = masks[8*j + 2*x + y]
        chart.advance(inputs)
        if chart.cut or any(chart.pipes[0]) or any(chart.reached[1:]):
            raise AssertionError(f"exit or promotion at phase {phase}, left {left}, tick {j}")
        if chart.fields[0][0]:
            last_charge = j
        if any(chart.fields[0]):
            last_field = j
    if last_field == 11:
        raise AssertionError(f"uncleared chart at phase {phase}, left {left}")
    return last_charge, last_field


def certificate():
    """All even subsets of a 4-column, 2-row, 2-tick window in the bulk."""
    masks = _even_lanes(16)
    latest = {}
    for phase in range(10):
        results = [_window(masks, phase, left) for left in range(-5, 2)]
        latest[phase] = list(map(max, zip(*results)))
    return dict(
        sites=16,
        even_subsets=2**15,
        offsets=list(range(-5, 2)),
        phases=len(latest),
        cases=7 * len(latest) * 2**15,
        last_charge_and_field_by_phase=latest,
        promotions=0,
    )


def wider_example():
    """A four-point configuration showing why reducing to four columns matters."""
    chart = Hierarchy(33)
    center = chart.layout[0].w // 2
    chart.t = 7
    events = [(1, 1, 0), (-3, 1, 1), (-2, 0, 1), (-1, 0, 1)]
    up = []
    for j in range(12):
        chart.advance({(center + 1 + x, y): 1 for x, y, t in events if j == t})
        up.extend((x - center - 1, y, j) for x, y in sorted(chart.pipes[0][1]))
    return dict(phase=7, events=events, promotions=up)


if __name__ == "__main__":
    print(json.dumps(dict(kernel=certificate(), wider=wider_example()), indent=2))
