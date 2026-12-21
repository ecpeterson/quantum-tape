"""Audit both one-lap routes. Run python -m php.walk_route_audit > docs/walk-route.json."""

import json

from .walk_gate_audit import route_trial
from .walk_lap import compile_lap
from .walk_meter_rtl import layout
from .walk_program import BODY, windows
from .walk_route import MACROS
from .walk_syndrome import _plan


def measure(d, macro):
    lap = compile_lap(d, macro)
    plan = _plan(d, macro, False, "")
    rows = [(r.stop - r.start, len(r.expected)) for r in plan.rounds]
    limits = layout(d)
    peak = list(map(max, zip(*rows)))
    return dict(
        macro=macro,
        active_rounds=sum(w.rounds or d for w in windows(d, macro) if w.joins),
        peak_sites=lap.peak,
        lap_reports=lap.circuit.num_measurements,
        physical_cx=lap.counts["CX"],
        peak_row=peak,
        meter_width=limits,
        fits_width=all(n <= k for n, k in zip(peak, limits, strict=True)),
        **route_trial(d, (macro,), witnesses=False),
    )


if __name__ == "__main__":
    print(
        json.dumps(
            dict(
                target=BODY[:-1],
                rows="Peak and existing meter width count raw reports and detector outputs including carry.",
                flows="Signed open X, Y, Z generators compared with the target Clifford on five inputs.",
                distances="Fewest silent physical faults per output with common X or Z preparation and readout. Includes resets, measurements, CX and occupied idles. Witnesses replayed in Stim.",
                trials=[measure(d, op) for d in (3, 5, 7) for op in MACROS],
            ),
            indent=2,
        )
    )
