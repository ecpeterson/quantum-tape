"""Finite-lip controls on the long NARROW calendar.

At comparison 10 the patch F2 is walking in isolation. Certify idle
channels on a small Stim memory circuit for that same walk. Translate
their hits into the signed NARROW chart and run the actual receiver.
Run python -m php.walk_lake_patient_witness to repeat the sweep.
"""

import json
from itertools import pairwise

import stim

from .walk_ca import union
from .walk_circuit import walking_memory
from .walk_lake_overlap import Decoder
from .walk_lake_patient import Calendar
from .walk_lake_real import certify
from .walk_route import frame

STRIKE = 10
PATCH = 2
DISTANCES = (7, 9, 11, 13, 15, 17, 21, 29)


def _position(d, s, u):
    """Compressed check row d//4, transposed in the X sheet."""
    b = 2 * (d // 4) + (u + s) % 2
    return (b, u) if s else (u, b)


def certify_row(d, s):
    """Check every channel of a zigzag row, including both endpoints.

    Detector signatures for an interior edge have logical truth zero.
    Only the low lip hits the representative of this memory experiment.
    """
    raw = walking_memory(d, STRIKE + 1, "ZX"[s])
    wires = {tuple(p): q for q, p in raw.get_final_qubit_coordinates().items()}
    dets = {tuple(p): v for v, p in raw.get_detector_coordinates().items()}

    def placed(x, y):
        return x + STRIKE, y + STRIKE % 2

    checks = [None]
    for u in range(1, d):
        x, y = _position(d, s, u)
        checks.append(dets[(*placed(2 * x, 2 * y), STRIKE, s)])
    checks.append(None)
    sites = []
    for u in range(d):
        a, b = 2 * u + 1, 4 * (d // 4) + 1
        point = placed(b, a) if s else placed(a, b)
        sites.append(wires[point])
    cut = [i for i, op in enumerate(raw) if op.name == "TICK"][6 * STRIKE] + 1
    physical = raw[:cut]
    pauli = "XZ"[s]
    physical.append(pauli + "_ERROR", sites, 0.0001)
    physical += raw[cut:]
    edges = [
        (tuple(sorted(v for v in pair if v is not None)), int(i == 0))
        for i, pair in enumerate(pairwise(checks))
    ]
    channels = [(u, u + 1, u + 3, u + 4) for u in range(1, d - 5)] + [(0, d - 1)]
    proofs = certify(physical, [[edges[i] for i in case] for case in channels])
    for ids, proof in zip(channels, proofs, strict=True):
        if not proof or any(
            f["targets"] != [sites[i]]
            for i, f in zip(ids, proof["faults"], strict=True)
        ):
            raise AssertionError("unverified idle channel")
    return {"pauli": pauli, "sites": sites, "certified": len(proofs)}


class _Replay(Decoder):
    """Collect each signed payment before the decoder XORs them."""

    def __init__(self, schedule, phase):
        super().__init__(schedule, phase)
        self.payments = []
        self.active = []
        self.top = []

    def exit(self, mask, bits):
        # Entry taps are applied before Decoder.push increments its time.
        if self.t > STRIKE:
            self.payments.append((self.t - 1, mask, bits))
        super().exit(mask, bits)

    def push(self, hits):
        super().push(hits)
        # Equal-age inputs can enter the last timed plane on only this
        # comparison. Record the surviving columns relative to the divider.
        if self.t - 1 == STRIKE + self.schedule.delta[-2]:
            self.top = [
                (x - self.schedule.geom.d // 2, union(ages.values()))
                for (_, _, x, _), ages in self.fields[-1][0].items()
            ]
        self.active.append(
            union(
                bits
                for f in self.fields
                for ages in f[0].values()
                for bits in ages.values()
            )
        )


def probe(schedule, s, phase):
    """One lane per translated string and one opposite-lip control."""
    g = schedule.geom
    d = g.d
    if (
        g.life[PATCH].slot != PATCH
        or STRIKE + schedule.delta[-1] >= Calendar.switches(g)[1]
    ):
        raise ValueError("need uninterrupted initial F2 memory through cleanout")
    vertices = {}
    for u in range(1, d):
        x, y = _position(d, s, u)
        v = g.vertex(STRIKE, PATCH * (d + 1) + x, y)
        if g.site[v] != (PATCH, s, u, d // 4):
            raise AssertionError("wrong comoving address")
        vertices[u] = v
    taps = {g.phi[v] for v in vertices.values()}
    low, high = (g.lip(PATCH, s, side, STRIKE) for side in (-1, 1))
    logical = frame(1 << PATCH, "XZ"[s]) << (5 * s)
    if taps != {high} or (low ^ high) != logical or not logical:
        raise AssertionError("inconsistent input frame")
    # Lane 0 holds the opposite-lip control. A translation starting
    # at check u uses lane u. Its internal endpoints cancel in pairs.
    hits = {vertices[1]: 1, vertices[d - 1]: 1}
    starts = range(1, d - 5)
    for u in starts:
        for x in (u, u + 2, u + 3, u + 5):
            v = vertices[x]
            hits[v] = hits.get(v, 0) | (1 << u)
    ca = _Replay(schedule, phase)
    ca.run({STRIKE: hits})
    if any(ca.residual()) or ca.t > STRIKE + schedule.delta[-1] + 1:
        raise AssertionError("surviving fields after the drain deadline")

    def lane(u):
        bit = 1 << u
        truth = 0 if u else logical
        raw = sum(1 << j for j, bits in enumerate(ca.output) if bits & bit)
        labels = [(t, m) for t, m, bits in ca.payments if bits & bit]
        paid = 0
        for _, label in labels:
            if label not in (low, high):
                raise AssertionError("unexpected wall in memory")
            paid ^= label
        # An even number of equal entry taps XOR to zero in every lane.
        if raw != paid:
            raise AssertionError("payment and raw frame disagree")
        clear = STRIKE + max(
            (i + 1 for i, bits in enumerate(ca.active) if bits & bit), default=0
        )
        return {
            "truth": truth,
            "raw": raw,
            "paid": labels,
            "clear": clear,
            "received": bool(ca.received & bit),
            "rejected": bool(ca.rejected & bit),
        }

    rows = {u: lane(u) for u in starts}
    return {
        "phase": phase,
        "center": rows[d // 2 - 2],
        "opposite": lane(0),
        "translations": len(rows),
        "wrong_accepted": [
            u for u, r in rows.items() if r["raw"] and not r["rejected"]
        ],
        "rejected": [u for u, r in rows.items() if r["rejected"]],
        "received": [u for u, r in rows.items() if r["received"]],
        "top_tick": STRIKE + schedule.delta[-2],
        "top_columns": {
            str(u): sorted(x for x, bits in ca.top if bits & (1 << u))
            for u in starts
            if ca.reached[-1] & (1 << u)
        },
        "payments": {str(u): r["paid"] for u, r in rows.items() if r["paid"]},
        "last_clear": max(r["clear"] for r in rows.values()),
        "last_drain": ca.t - 1,
    }


def trial(d, first, *, rotate=False):
    calendar = Calendar(d, first, rotate=rotate)
    schedule = calendar.schedule()
    sectors = {}
    for s, basis in enumerate("ZX"):
        phases = [probe(schedule, s, p) for p in range(schedule.period)]
        sectors[basis] = {
            "lips": [schedule.geom.lip(PATCH, s, side, STRIKE) for side in (-1, 1)],
            "trials": sum(p["translations"] for p in phases),
            "wrong_accepted": sum(len(p["wrong_accepted"]) for p in phases),
            "rejected": sum(len(p["rejected"]) for p in phases),
            "center_failed": sum(
                bool(p["center"]["raw"] or p["center"]["rejected"]) for p in phases
            ),
            "opposite_failed": sum(
                p["opposite"]["raw"] != p["opposite"]["truth"]
                or p["opposite"]["rejected"]
                for p in phases
            ),
            "phases": phases,
        }
    return {"timers": calendar.timers, "drain": calendar.drain, "sectors": sectors}


def experiment():
    return {
        "stim": stim.__version__,
        "comparison": STRIKE,
        "patch": "F2",
        "cases": [
            {
                "d": d,
                "center": d // 2 - 2,
                "memory_idles": {
                    basis: certify_row(d, s) for s, basis in enumerate("ZX")
                },
                "clocks": [trial(d, 6), trial(d, 12), trial(d, 12, rotate=True)],
            }
            for d in DISTANCES
        ],
    }


if __name__ == "__main__":
    print(json.dumps(experiment(), indent=2))
