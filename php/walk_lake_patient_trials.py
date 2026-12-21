"""Circuit-level experiments for conservative NARROW.

Run python -m php.walk_lake_patient_trials. The largest signed
reference compilation in Stim can take several minutes.
"""

import json
from collections import Counter

import stim

from .walk_lake_overlap import batch
from .walk_lake_patient import Calendar
from .walk_lake_repeat import compile_walk
from .walk_lake_signs import audit_signs


def score(schedule, cases, phase):
    wrong, ca = batch(schedule, cases, phase)
    charges, messages = ca.residual()
    if charges or messages:
        raise AssertionError("terminal timeout failed to drain all fields")
    if (
        ca.t
        > max((schedule.geom.time[v] for h, _ in cases for v in h), default=0)
        + schedule.delta[-1]
        + 1
    ):
        raise AssertionError("age bound exceeded")
    good = ~ca.rejected
    return {
        "phase": phase,
        "shots": len(cases),
        "wrong_accepted": (wrong & good).bit_count(),
        "rejected": ca.rejected.bit_count(),
        "failed": (wrong | ca.rejected).bit_count(),
        "reached": [bits.bit_count() for bits in ca.reached],
        "receiver": ca.received.bit_count(),
        "receiver_seam": ca.seam.bit_count(),
        "receiver_prep": ca.prepared.bit_count(),
        "receiver_read": ca.read.bit_count(),
        "charges": charges.bit_count(),
        "messages": messages.bit_count(),
    }


def sample(calendar, schedule, p, shots, seed, *, layout=None):
    geo = schedule.geom
    run = compile_walk(calendar.d, calendar.windows(), p=p, idle=p / 10, layout=layout)
    cases = list(run.sample(geo, shots, seed))
    counts = Counter("ZX"[geo.site[v][1]] for hits, _ in cases for v in hits)
    return {
        "p": p,
        "idle": p / 10,
        "seed": seed,
        "detectors": run.circuit.num_detectors,
        "physical_layers": run.circuit.num_ticks,
        "hits": dict(counts),
        "nonzero_truth": sum(bool(m) for _, m in cases),
        "phases": [score(schedule, cases, phase) for phase in range(schedule.period)],
    }


def describe(calendar, schedule):
    g = schedule.geom
    switches = calendar.switches(g)
    return {
        "d": g.d,
        "timers": list(schedule.timers),
        "drain": calendar.drain,
        "slot": calendar.slot,
        "rounds": g.times - 1,
        "revolutions": (g.times - 1) // calendar.revolution,
        "changes": switches,
        "signs": audit_signs(g),
        "contacts": [
            [c.start, c.stop, g.life[c.a].slot, g.life[c.b].slot, "ZX"[c.axis]]
            for c in g.contacts
        ],
    }


def experiment(d, *, layout=None, shots=64):
    calendar = Calendar.scaled(d)
    sched = calendar.schedule()
    return {
        **describe(calendar, sched),
        "noise": [
            sample(calendar, sched, p, shots, 371149, layout=layout)
            for p in (1e-5, 1e-4)
        ],
    }


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "stim": stim.__version__,
                "runs": [experiment(d) for d in (7, 9, 11, 13, 15, 17)]
                + [experiment(19, shots=16)],
            },
            indent=2,
        )
    )
