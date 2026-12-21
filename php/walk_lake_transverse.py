"""Isolated transverse joins and splits on a timed stack.

Use python -m php.walk_lake_transverse. Inputs are even on the union
of two patches. The negative control removes the extra link lifetime.
"""

import json

from .walk_ca import parity
from .walk_lake_stack import inputs, simulate


def run():
    timers = [6, 18, 54, 162]
    duration = sum(timers) + 1
    results = []
    for width, height, rows, full in ((3, 2, 3, True), (5, 4, 4, False)):
        events, shots = inputs(width, height, rows, exhaustive=full)
        odd = parity(
            bits
            for row in events.values()
            for (_, y), bits in row.items()
            if y < height // 2
        )
        for phase in range(3):
            for name, contact, grace in (
                ("at_join", (rows - 1, rows - 1 + duration), True),
                ("at_split", (-duration, 0), True),
                ("no_grace", (-duration, 0), False),
            ):
                outcome = simulate(
                    events,
                    timers,
                    3,
                    phase,
                    transverse=contact,
                    grace=grace,
                    charges_only=True,
                )
                if not grace and outcome["overflow"] < odd.bit_count():
                    raise AssertionError("odd separated patches cannot annihilate")
                results.append(
                    {
                        "box": [width, height, rows],
                        "shots": shots,
                        "exhaustive": full,
                        "phase": phase,
                        "case": name,
                        "contact": contact,
                        "odd_on_each": odd.bit_count(),
                        **outcome,
                    }
                )
    return {"timers": timers, "period": 3, "cases": results}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
