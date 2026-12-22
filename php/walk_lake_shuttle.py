"""Westbound six-layer walking extraction on the same diagonal couplers."""

from functools import lru_cache

from .walk_circuit import Step, _template, logical_sites


@lru_cache(maxsize=24)
def west_template(height, width, dy):
    """Advance (-1,dy) by rotating the opposite-y eastbound gate pattern.

    At odd height and width a half-turn preserves both check colors and
    boundary types. Keep the gate order, including reset and measurement.
    The canonical logical lines still live at the top and left, so derive
    their taps on those lines instead of rotating the eastbound signs.
    """
    if dy not in (-1, 1):
        raise ValueError("expected a walking vertical half-step")
    east = _template(height, width, -dy)

    def rotate(q):
        return 2 * width - q[0], 2 * height - q[1]

    def rotate_checks(table):
        return {rotate(q): frozenset(map(rotate, sites)) for q, sites in table.items()}

    measure = {rotate(q): b for q, b in east.measure.items()}
    observable = {}
    for label in east.observable:
        line = logical_sites(height, label, width=width)
        observable[label] = frozenset(q for q in line if measure.get(q) == label[0])

    return Step(
        {rotate(q): b for q, b in east.reset.items()},
        tuple(tuple((rotate(c), rotate(t)) for c, t in layer) for layer in east.cx),
        measure, rotate_checks(east.contract), rotate_checks(east.expand), observable,
    )
