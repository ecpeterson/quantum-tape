"""A stationary memory test of the upper slices of the walking decoder.

Run with python -m php.walk_lake_drift. The physical example uses a full
NARROW lap. The timing experiments isolate one unmerged patch, with one
batch of simultaneous detections and no later faults.
"""

import json
from itertools import pairwise
from types import SimpleNamespace

import stim

from .walk_circuit import walking_memory
from .walk_lake_distance import combine
from .walk_lake_overlap import Decoder, Schedule, compile_schedule, guarded_schedule
from .walk_lake_real import certify
from .walk_lake_route import Life
from .walk_lake_spaced import circuit
from .walk_lake_triples import replay


def memory_schedule(d, dx, timers, period, *, row, fine):
    """Two sites dx columns apart, centered on the cut between 0 and 1.

    Input is directly to the first timed message layer unless fine=True.
    The last slice has no active surgery clock, so its timer is unused.
    The two output bits count left and right boundary crossings mod 2.
    """
    if (
        type(d) is not int
        or type(dx) is not int
        or d < 7
        or not d % 2
        or not 1 <= dx <= d - 2
    ):
        raise ValueError("need odd d >= 7 and two distinct interior sites")
    if not isinstance(period, int) or period < 1:
        raise ValueError("expected a positive integer drift period")
    u, v = d // 2 - (dx - 1) // 2, 0 if row else d // 4
    geometry = SimpleNamespace(
        d=d,
        life=[Life(0, 0)],
        contacts=[],
        times=1,
        site=[(0, 0, u, v), (0, 0, u + dx, v)],
        time=[0, 0],
        phi=[0, 0],
        lip=lambda i, s, step, t: 1 if step < 0 else 2,
    )
    timers = tuple(timers)
    if any(type(t) is not int or t < 1 for t in timers):
        raise ValueError("expected positive integer timeouts")
    if fine and timers == (6,) and period == 2:
        schedule = guarded_schedule(geometry)
    else:
        live = guarded_schedule(geometry) if fine else None
        schedule = Schedule(
            geometry,
            timers=((live.timers[0],) if fine else ()) + timers + (8,),
            drift_periods=((0,) if fine else ()) + (period,) * (len(timers) + 1),
            live_radii=live.live_radii if fine else (),
            live_guard=live.live_guard if fine else None,
        )
    if row:
        # Exact for charge trajectories. The two east-going fields stay
        # on or above and on or below the source row respectively. Neither
        # sees a vertical predecessor there. Neither north-going field can
        # reach the row immediately below, so no defect can move down.
        # The one-row model makes no claim about off-row message tails.
        for layers in schedule.planes:
            for plane in layers:
                plane.h = 1
    return schedule


def trajectory(schedule, phase, *, trace=None):
    """Time to loss of the last charge, separately from message drainage."""
    ca = Decoder(schedule, phase)
    cut = schedule.geom.d // 2
    history = []
    seen = set()
    while True:
        t = ca.t
        if t == len(schedule.planes):
            # An unchanging memory has no next operation or stop time.
            schedule.planes.append(schedule.planes[-1])
            schedule.tops.append(schedule.tops[-1])
        ca.push(dict.fromkeys(range(len(schedule.geom.site)), 1) if t == 0 else {})
        active = [
            (i, sorted(x - cut for _, _, x, _ in fields[0]))
            for i, fields in enumerate(ca.fields)
            if fields[0]
        ]
        if trace is not None:
            trace.append(active)
        if not active:
            status = "opposite_exits" if ca.output[0] else "neutral"
            break
        if len(active) != 1:
            raise AssertionError("simultaneous equal-age charges separated in age")
        level, xs = active[0]
        if not history or history[-1]["level"] != level:
            history.append({"level": level, "t": t, "x": xs})
        if level == len(ca.fields) - 1:
            # On the untimed top with no more arrivals, recurrence of the
            # same state and drift phase suffices to certify a cycle. All
            # top ages are zero. Lower messages cannot reach the top.
            state = (t % schedule.period, *(frozenset(f) for f in ca.fields[-1]))
            if state in seen:
                status = "cycle"
                break
            seen.add(state)
    return {
        "phase": phase,
        "status": status,
        "tick": t,
        "exit_parities": ca.output[:2],
        "entries": history,
    }


def phases(d, dx, timers, period=2, *, row=True, fine=False):
    schedule = memory_schedule(d, dx, timers, period, row=row, fine=fine)
    return [trajectory(schedule, p) for p in range(period)]


def contact_bounds(a):
    """Timer lower obstruction and sufficient bound for a centered pair.

    Coordinates at entry are -a and 1+a. With period two, reaching the
    cut takes at least 2a-1 ticks. At least 2a-1 more relative east steps
    are needed before attraction. For the other direction, central copies
    preserve a contiguous signal interval from the left defect. It reaches
    column 1 by 2a+1, the right defect's west neighbor by 4a+2. Closing
    the gap takes at most 3a+2 more ticks with three movement substeps.
    Leave the last timer tick free of message expiry. These estimates
    assume no physical exits before the claimed time.
    """
    if not isinstance(a, int) or a < 1:
        raise ValueError("expected a positive integer offset")
    return 4 * a - 2, 7 * a + 6


def bound_trial(a):
    blocked, enough = contact_bounds(a)
    # Even a drifting charge has not reached a lip by the larger timeout.
    d = 2 * (a + (enough + 1) // 2 + 1) + 1
    dx = 2 * a + 1
    slow = phases(d, dx, (blocked,))
    fast = phases(d, dx, (enough,))
    b = a + blocked // 2
    if not all(
        r["entries"][-1] == {"level": 1, "t": blocked, "x": [-b, 1 + b]} for r in slow
    ):
        raise AssertionError("contact earlier than lower bound")
    if not all(len(r["entries"]) == 1 and r["status"] == "neutral" for r in fast):
        raise AssertionError("sufficient timer failed")
    return {
        "a": a,
        "d": d,
        "blocked": blocked,
        "sufficient": enough,
        "collision_ticks": [r["tick"] for r in fast],
    }


def pair_budget(a, timers):
    """Upper bound on the surviving interval of a centered same-row pair.

    Period two, timed layers with central copies. At entry the endpoints
    have coordinates -a, b with b <= 1+a. Retain a bound on b, including
    progress made in a layer too short to finish. The returned distance
    keeps the lips entirely out of the argument. See the accompanying
    derivation for the scope of this sufficient condition.
    """
    if type(a) is not int or a < 1:
        raise ValueError("positive initial offset required")
    b = 1 + a
    stages = []
    for t in timers:
        if type(t) is not int or t < 2 or t % 2:
            raise ValueError("expected positive even timeouts")
        contact = 3 * a + max(b, 0) + 2
        moves = 3 * max(0, t - 2 - contact)
        stages.append(
            {
                "timer": t,
                "a": a,
                "max_b": b,
                "contact_bound": contact,
                "required_moves_if_surviving": moves,
            }
        )
        a += t // 2
        b += t // 2 - moves
        if a + b <= 0:
            return {"sufficient": True, "distance": 2 * a + 3, "stages": stages}
    return {"sufficient": False, "distance": 2 * a + 3, "stages": stages}


def witness(geom, physical):
    """Five consecutive signed faults through the F2 Z row on NARROW."""
    if geom.d != 13:
        raise ValueError("the physical replay uses d=13")
    sites = {geom.site[v]: v for v in range(geom.cuts[10], geom.cuts[11])}
    path = [sites[2, 0, x, 3] for x in range(4, 10)]
    edges = [(tuple(sorted(edge)), 0) for edge in pairwise(path)]
    models = {"guarded": guarded_schedule(geom)}

    def evaluate(subset):
        return {"hits": combine(subset)[0], **replay(models, physical, subset)}

    return {
        "path": path,
        **evaluate(edges),
        "without_middle": evaluate(edges[:2] + edges[3:]),
    }


def idle_witness(d, t):
    """Realize the same four charges with four data idles on a moving patch.

    Restrict the noise to these channels in the reset layer of round t.
    An idle on data commutes with all resets. Each selected X is between
    successive Z checks along a zigzag through one compressed row. Use
    the left logical Z representative, then allow noiseless cleanout.
    """
    if t not in (1, 2) or d < 7:
        raise ValueError("use either walking parity and d >= 7")
    raw = walking_memory(d, t + 1, "Z")
    wires = {tuple(p): q for q, p in raw.get_final_qubit_coordinates().items()}
    dets = {tuple(p): v for v, p in raw.get_detector_coordinates().items()}
    k, row = d // 2, d // 4
    starts = (k - 2, k - 1, k + 1, k + 2)
    sites = [wires[2 * x + 1 + t, 4 * row + 1 + t % 2] for x in starts]
    path = {
        x: dets[2 * x + t, 4 * row + 2 * (x % 2) + t % 2, t, 0]
        for x in range(k - 2, k + 4)
    }
    cut = [i for i, op in enumerate(raw) if op.name == "TICK"][6 * t] + 1
    physical = raw[:cut]
    physical.append("DEPOLARIZE1", sites, 0.0001)
    physical += raw[cut:]
    edges = [(tuple(sorted((path[x], path[x + 1]))), 0) for x in starts]
    (proof,) = certify(physical, [edges])
    if not proof or [
        [p.split("[")[0] for p in f["paulis"]] for f in proof["faults"]
    ] != [[f"X{q}"] for q in sites]:
        raise AssertionError("missing idle X fault")
    hits, mask = combine(edges)
    # Time zero below is the strike. Both upper phases are tested.
    s = memory_schedule(d, 5, (6,), 2, row=False, fine=True)
    s.geom.site = [(0, 0, x, row) for x, v in path.items() if v in hits]
    s.geom.time = [0] * len(hits)
    s.geom.phi = [0] * len(hits)
    return {
        "distance": d,
        "round": t,
        "idle_qubits": sites,
        "hits": hits,
        "truth": mask,
        "results": [trajectory(s, p) for p in range(2)],
    }


def experiment(geom, physical):
    controls = []
    for base in (2, 3, 4, 5, 6):
        timers = [6 * base**i for i in range(4)]
        controls.append(
            {
                "factor": base,
                "timers": timers,
                "budget": pair_budget(2, timers),
                "results": phases(257, 5, timers),
            }
        )
    return {
        "stim": stim.__version__,
        "witness": witness(geom, physical),
        "idle_witnesses": [
            idle_witness(d, t) for d in (7, 9, 11, 13, 17, 21, 33, 49) for t in (1, 2)
        ],
        "full_memory": {
            str(d): phases(d, 5, (6,), row=False, fine=True) for d in (13, 21, 33)
        },
        "post_fine": {
            "distance": 257,
            "period": 2,
            "dx": 5,
            "growth": controls,
            "period_controls": {
                str(p): phases(257, 5, (6,), p) for p in (2, 3, 4, 5, 6, 10)
            },
            "separation_controls": {
                str(dx): phases(257, dx, (6,)) for dx in (1, 3, 5, 7, 9, 11, 13, 15)
            },
        },
        "bound_checks": [bound_trial(a) for a in range(1, 17)],
    }


if __name__ == "__main__":
    _, schedule = compile_schedule(13)
    print(json.dumps(experiment(schedule.geom, circuit(13)), indent=2))
