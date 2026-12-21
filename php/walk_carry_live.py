"""Six launches at one station with every decision before terminal readout."""

import json

from .walk_carry import Carry, CarryGeometry
from .walk_carry_audit import registers
from .walk_carry_trials import trial
from .walk_sequence import single_station


def long_run(d, shots=2500):
    pairs = (0, 1) * 3
    g = CarryGeometry(d, pairs=pairs, gap=single_station(d, pairs), after=3 * (2 * d + 2))
    c = Carry(g)
    if c.offset >= len(pairs) or max(c.deadline) >= g.ring.steps:
        raise ValueError("expected live sign reuse")
    return {
        "d": d,
        "register_check": registers(g),
        "steps": g.ring.steps,
        "commit_after": list(c.deadline),
        "bridge_x": g.ring.bridge_x,
        "reports": g.circuit.num_measurements,
        "shots_per_rate": shots,
        "runs": [
            {"p": p, **trial(g, p, shots, 1570 * d + i)} for i, p in enumerate([0.0001, 0.001])
        ],
    }


if __name__ == "__main__":
    print(json.dumps([long_run(5), long_run(7)], indent=2))
