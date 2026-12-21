"""Full-resolution slices for overlapping surgery on the NARROW walk.

Each tick injects one row of detector bits. The two CSS grids evolve
independently. Circuit-dependent sign taps carry the effects of all the
merges, retirements and output representatives to the ten output signs.
"""

from collections import defaultdict
from itertools import accumulate
from math import lcm

from .walk_ca import union
from .walk_dual import WIDTH
from .walk_lake_leaf import Leaves
from .walk_lake_live import update_live
from .walk_lake_route import Geometry, Plane, add, update
from .walk_surgery import flip


class Stage(Plane):
    """Geometry of a single layer at one physical time."""

    def __init__(self, geom, t, delay, grace, multiplier):
        self.geom = geom
        self.w = geom.d - 1
        self.h = (geom.d + 1) // 2
        self.t = t - delay  # time of the condensing split and temporal read
        self.birth_time = t - multiplier * delay
        self.seams = {}
        self.links = {}
        self.back = {}
        for c in geom.contacts:
            s = c.axis
            if c.start <= self.birth_time and self.t < c.stop:
                if (c.a, s) in self.seams or (c.b, s) in self.back:
                    raise ValueError("occupied condensing port")
                self.seams[c.a, s] = c.b
                self.back[c.b, s] = c.a
            s ^= 1
            if c.start <= self.t < c.stop + grace:
                if (c.a, s, 1) in self.links or (c.b, s, -1) in self.links:
                    raise ValueError("occupied transverse port")
                self.links[c.a, s, 1] = c.b
                self.links[c.b, s, -1] = c.a

    def wall(self, q):
        i, s, u, _ = q
        if u > self.w:
            if (i, s) not in self.seams:
                return self.geom.lip(i, s, 1, self.t)
            return None
        p = self.geom.life[i]
        if p.prep and p.prep != "ZX"[s] and self.birth_time < p.birth:
            return self.geom.faces["birth", i, s]
        # A reversed Y station supplies the terminal comparisons for
        # both CSS sectors. Neither has a free temporal boundary there.
        if p.read in ("Z", "X") and p.read != "ZX"[s] and self.t >= p.end:
            return self.geom.faces["end", i, s]
        return None


class Schedule:
    """Precompile local switches independent of all detector inputs.

    With receiver=True every stored layer is timed. The final promotion
    queries a wall at delay sum(timers) and has no further dynamics.
    Otherwise clock controls the original temporarily timed top layer.
    """

    # Older compiled schedules have no instance attributes for these options.
    retain_departures = False
    receiver = False

    def __init__(
        self,
        geom,
        timers=(3, 6, 12),
        multiplier=2,
        *,
        clock="arrival",
        drift_periods=None,
        staggered=False,
        pair_first=False,
        leaves=False,
        fine_hops=None,
        fresh=False,
        live_radii=(),
        live_guard=None,
        contraction=None,
        retain_departures=False,
        receiver=False,
    ):
        self.geom = geom
        self.timers = tuple(timers)
        self.receiver = receiver
        self.multiplier = multiplier
        self.drift_periods = (
            (10,) * len(self.timers) if drift_periods is None else tuple(drift_periods)
        )
        if len(self.drift_periods) != len(self.timers) or any(
            not isinstance(p, int) or p < 0 for p in self.drift_periods
        ):
            raise ValueError("need one nonnegative drift period per level")
        self.period = lcm(*(p for p in self.drift_periods if p))
        if fine_hops is not None and (not isinstance(fine_hops, int) or fine_hops < 0):
            raise ValueError("invalid horizontal message range")
        self.fine_hops = fine_hops
        self.staggered = staggered
        self.fresh = fresh
        self.live_radii = tuple(live_radii)
        self.live_guard = live_guard
        self.contraction = contraction
        self.retain_departures = retain_departures
        if contraction is not None and (
            contraction not in ("pure", "deadline")
            or not self.live_radii
            or 2 * len(self.live_radii) < self.live_radii[0]
        ):
            raise ValueError("need enough live substeps to contract the box")
        if live_guard not in (None, "strict", "early", "settled", "isolated"):
            raise ValueError("unknown live guard")
        if live_guard and (not self.live_radii or self.live_radii[0] < 2):
            raise ValueError("live guards need at least two rings of ports")
        if self.live_radii and (
            not all(
                isinstance(r, int) and 1 <= r <= self.live_radii[0] <= 5
                for r in self.live_radii
            )
            or len(self.timers) < 2
            or self.drift_periods[0]
            or staggered
            or fresh
            or pair_first
            or leaves
            or fine_hops is not None
        ):
            raise ValueError("live charges replace all fine motion and input filtering")
        self.pair_first = pair_first
        if pair_first and leaves:
            raise ValueError("choose only one input rule")
        self.leaves = leaves
        self.latency = Leaves.latency if leaves else int(pair_first)
        self.clock = clock
        if clock not in ("commit", "split", "arrival"):
            raise ValueError("unknown top clock")
        if not self.timers or min(self.timers) < 1 or multiplier < 1:
            raise ValueError("positive timeouts and delay required")
        self.delta = list(accumulate(self.timers, initial=0))
        self.commit = multiplier * self.delta[-1]
        # Three controls. Keep the frame until the same deadline in all
        # cases. 'split' retires a merge and simultaneous preparation with
        # the condensing split on the last slice. 'arrival' also arms them
        # only when the first new defects could have traversed all timers.
        self.intervals = {}
        for c in geom.contacts:
            if c.start + multiplier * self.delta[-2] >= c.stop + self.delta[-2]:
                raise ValueError("split overtakes join")
            if receiver:
                continue
            end = c.start + self.commit - 1
            begin = c.start
            if clock != "commit":
                end = min(end, c.stop + self.delta[-2])
            if clock == "arrival":
                begin += self.delta[-2]
            for i in (c.a, c.b):
                self.intervals[i, c.axis, c.start] = (begin, end)
        self.planes = []
        self.tops = []
        wiring, extrema = {}, {}
        for t in range(geom.times + self.commit + 32 * geom.d):
            self.planes.append(
                [
                    Stage(geom, t, delay, grace, multiplier)
                    for delay, grace in zip(self.delta, self.timers)
                ]
            )
            if self.live_radii:
                # Reuse the fine ports for all ticks with identical links
                # and absorbing walls. This cache contains no shot data.
                plane = self.planes[-1][0]
                closed = tuple(
                    (i, s)
                    for i in range(len(geom.life))
                    for s in (0, 1)
                    if plane.wall((i, s, 1, 0)) is not None
                )
                key = tuple(plane.seams.items()), tuple(plane.links.items()), closed
                plane.ports = wiring.setdefault(key, {})
                if contraction:
                    plane.extrema = extrema.setdefault(key, {})
            if receiver:
                continue
            timed = set()
            cap = {}
            for c in geom.contacts:
                begin, end = self.intervals[c.a, c.axis, c.start]
                if begin <= t < end:
                    timed.update(((c.a, c.axis), (c.b, c.axis)))
                    if (c.a, c.axis, True) in cap:
                        raise ValueError("two active caps at the same seam")
                    cap[c.a, c.axis, True] = geom.lip(c.a, c.axis, 1, c.start)
            for i, p in enumerate(geom.life):
                s = int(p.prep == "Z")
                begin, end = self.intervals.get(
                    (i, s, p.birth), (p.birth, p.birth + self.commit - 1)
                )
                if p.prep and begin <= t < end:
                    timed.add((i, s))
                    cap[i, s, False] = geom.faces["birth", i, s]
            self.tops.append((timed, cap))

    def receiver_stage(self, t):
        """Virtual geometry at decoder tick t, evaluated only on promotion."""
        return Stage(self.geom, t, self.delta[-1], 0, self.multiplier)


def settling_schedule(
    geom, *, staggered=False, period=6, pair_first=False, fresh=False, leaves=False
):
    """Five fine ticks of local interaction before any outward drift.

    The first two timeouts still sum to nine. Keep the same physical
    contacts and the same top clock as the 18-round arrival experiment.
    """
    return Schedule(
        geom,
        timers=(5, 4, 12),
        drift_periods=(0, period, period),
        staggered=staggered,
        pair_first=pair_first,
        leaves=leaves,
        fresh=fresh,
    )


def rotated_schedule(geom, *, pair_first=False, fresh=True, leaves=False):
    """Local rotated-grid motion on level zero, four-tick upper drift."""
    return settling_schedule(
        geom,
        staggered=True,
        period=4,
        pair_first=pair_first,
        fresh=fresh,
        leaves=leaves,
    )


def extended_schedule(geom, *, leaves=True):
    """Longer fine dwell with a two-bit range on fine messages.

    A cell can sense a message one column beyond its last hop. Keep
    that reach below d-3, the distance from column 2 to column d-1.
    The two upper levels do not use this limit.
    """
    if geom.d < 7:
        raise ValueError("extended clock tested for distances >= 7")
    return Schedule(
        geom,
        timers=(9, 4, 8),
        drift_periods=(0, 2, 2),
        staggered=True,
        fresh=True,
        leaves=leaves,
        fine_hops=min(3, geom.d - 5),
    )


def compile_schedule(d=7, hold=18, gap=18, pad=0, **params):
    from .walk_lake_spaced import sheet, windows

    g = sheet(d, hold, gap, pad)
    geom = Geometry(d, g, windows(d, hold, gap, pad))
    return g, Schedule(geom, **params)


def live_schedule(geom, *, fine_ticks=7, single_move=False):
    """A one-row-per-tick automaton, using only active charges on level 0."""
    if geom.d < 7:
        raise ValueError("live schedule tested for distances >= 7")
    radius = min(4, (geom.d - 1) // 2)
    return Schedule(
        geom,
        timers=(fine_ticks, 13 - fine_ticks, 8),
        drift_periods=(0, 2, 2),
        live_radii=(radius,) if single_move else (radius, 2, 1),
    )


def guarded_schedule(
    geom, *, transverse=True, guard="isolated", period=2, retain_departures=False
):
    """Inhibit attraction near young charges on the unfiltered fine layer.

    The original four-column limit still applies. The transverse control
    permits a fifth row at d >= 11, where this fits within one tile.
    Set retain_departures to seed the old site on extra movement steps
    of the intermediate timed message layers. Fine and top stay unchanged.
    """
    if geom.d < 7:
        raise ValueError("guarded schedule tested for distances >= 7")
    radius = min(5 if transverse else 4, (geom.d - 1) // 2)
    return Schedule(
        geom,
        timers=(7, 6, 8),
        drift_periods=(0, period, period),
        live_radii=(radius, 2, 1),
        live_guard=guard,
        retain_departures=retain_departures,
    )


def contraction_schedule(geom, *, mode="deadline", period=2):
    """An opt-in geometric rule with the same timeouts and port bounds.

    Pure waits for age one. Deadline permits the guarded proposals until
    an expiry is imminent and every visible charge is at least age two.
    """
    if geom.d < 7 or mode not in ("pure", "deadline"):
        raise ValueError("need d >= 7 and a known contraction rule")
    radius = min(5, (geom.d - 1) // 2)
    return Schedule(
        geom,
        timers=(7, 6, 8),
        drift_periods=(0, period, period),
        live_radii=(radius, 2, 1),
        live_guard="isolated" if mode == "deadline" else None,
        contraction=mode,
    )


class _Trace:
    """Events from a single comparison on one plane of a single shot."""

    def __init__(self, callback, t, k):
        self.callback = callback
        self.t = t
        self.k = k

    def edge(self, sub, kind, src, dst, age, mask=None):
        self.callback(
            "edge",
            t=self.t,
            k=self.k,
            sub=sub,
            kind=kind,
            src=src,
            dst=dst,
            age=age,
            mask=mask,
        )

    def state(self, sub, fields):
        # Detach the snapshots. The next comparison may clean the final
        # dictionary in place when the wall changes at the start of a tick.
        snapshot = [{q: ages.copy() for q, ages in layer.items()} for layer in fields]
        self.callback("state", t=self.t, k=self.k, sub=sub, fields=snapshot)


class Decoder:
    """Top timers run through overlapping intervals.

    A promotion out of the timed top requires an active absorber at its
    actual location, otherwise the decoder rejects the shot. In receiver
    mode received counts any such promotion by lane. The seam, prepared,
    read and rejected masks record the destinations and can overlap.

    Optional trace(event, **data) records one unfiltered shot on a timed
    receiver schedule. Coordinates are (lifetime, sector, u, v). Edge
    events report pre-motion (sub=0) or a motion pass (sub=1,2,3),
    including every simultaneous destination before XOR. A promotion
    emits 'up' and then 'in' on the receiving plane. Open upper arrivals
    XOR with pass 1 destinations. Only 'exit', 'low' and 'high' pay masks.
    State events give [charges, NE, SE, NW] age maps after each motion
    pass. Wholly inactive planes and the stateless receiver have no states.
    """

    def __init__(self, schedule, phase=0, *, copy_top=False, trace=None):
        if trace is not None and (not schedule.receiver or schedule.latency):
            raise ValueError("trace requires an unfiltered timed receiver schedule")
        self.trace = trace
        self.schedule = schedule
        self.phase = phase
        self.copy_top = copy_top or schedule.receiver
        self.fields = [[{} for _ in range(4)] for _ in schedule.timers]
        self.output = [0] * WIDTH
        self.reached = [0] * len(self.fields)
        self.received = self.rejected = self.seam = self.prepared = self.read = 0
        self.t = 0
        self.pending = {}
        self.leaves = Leaves(schedule.geom) if schedule.leaves else None

    def exit(self, mask, bits):
        flip(self.output, mask, bits)

    def _receive(self, t, arrivals):
        # The last real layer already applied its drift. A promotion at a
        # split must use the receiver's current lip epoch, never a cached
        # cap from the previous join. A live site has no legal destination.
        stage = self.schedule.receiver_stage(t)
        obs = (
            _Trace(self.trace, t, len(self.fields)) if self.trace is not None else None
        )
        for q, bits in arrivals.items():
            self.received |= bits
            label = stage.wall(q)
            if obs is not None:
                obs.edge(0, "in", None, q, 0)
                obs.edge(0, "reject" if label is None else "exit", q, None, 0, label)
            if label is None:
                self.rejected |= bits
                continue
            self.exit(label, bits)
            i, s, u, _ = q
            if u > stage.w:
                self.seam |= bits
                continue
            p = stage.geom.life[i]
            if p.prep and p.prep != "ZX"[s] and stage.birth_time < p.birth:
                self.prepared |= bits
            else:
                self.read |= bits

    def push(self, hits):
        sched = self.schedule
        geo = sched.geom
        if self.trace is not None and any(bits not in (0, 1) for bits in hits.values()):
            raise ValueError("trace requires a single shot in bit zero")
        for v, bits in hits.items():
            if geo.time[v] != self.t:
                raise ValueError("hit on wrong comparison")
            self.exit(geo.phi[v], bits)
        t = self.t - sched.latency
        self.t += 1
        if self.leaves is not None:
            hits = self.leaves.push(self.t - 1, hits)
            if t < 0:
                return
        elif sched.pair_first:
            # Optionally cancel only pairs on physical one-fault links.
            # Both endpoint taps have already been paid. No boundary exits.
            hits, self.pending = self.pending, dict(hits)
            if t < 0:
                return
            if hits:
                for stripe in geo.edges[t]:
                    for a, b in stripe:
                        if a in hits:
                            other = hits if geo.time[b] == t else self.pending
                            both = hits[a] & other.get(b, 0)
                            add(hits, a, both)
                            add(other, b, both)
        arrivals = {}
        for v, bits in hits.items():
            add(arrivals, geo.site[v], bits)
        timed = None if sched.receiver else sched.tops[t][0]
        for k, plane in enumerate(sched.planes[t]):
            fields = self.fields[k]
            if not arrivals and not any(fields):
                continue
            self.reached[k] |= union(arrivals.values())
            obs = _Trace(self.trace, t, k) if self.trace is not None else None
            plane.clean(fields, arrivals, self.exit, trace=obs)
            period = sched.drift_periods[k]
            if period and (t + self.phase - 1) % period == 0:
                # An odd survivor can be pinned to its own central message
                # forever on an untimed full-width grid. Keep the original
                # copies on every permanently timed slice.
                fields = plane.drift(
                    fields,
                    self.exit,
                    copy_center=self.copy_top or k + 1 < len(self.fields),
                    trace=obs,
                )
            limit = sched.timers[k]
            if k == 0 and sched.live_radii:
                self.fields[k], arrivals = update_live(
                    plane,
                    fields[0],
                    arrivals,
                    limit,
                    sched.live_radii,
                    guard=sched.live_guard,
                    contraction=sched.contraction,
                    trace=obs,
                )
                continue
            active = timed if k == len(self.fields) - 1 else None
            staggered = k == 0 and sched.staggered
            fields, arrivals = update(
                plane,
                fields,
                arrivals,
                limit,
                False,
                timed=active,
                staggered=staggered,
                fresh=sched.fresh and k == 0,
                hops=sched.fine_hops if k == 0 else None,
                trace=obs,
            )
            for sub in (2, 3):
                fields, _ = update(
                    plane,
                    fields,
                    {},
                    limit,
                    True,
                    timed=active,
                    staggered=staggered,
                    fresh=sched.fresh and k == 0,
                    hops=sched.fine_hops if k == 0 else None,
                    retain_departures=sched.retain_departures
                    and (sched.receiver or 0 < k < len(self.fields) - 1),
                    trace=obs,
                    sub=sub,
                )
            self.fields[k] = fields
        if sched.receiver:
            if arrivals:
                self._receive(t, arrivals)
            return
        cap = sched.tops[t][1]
        for (i, s, u, _), bits in arrivals.items():
            key = i, s, u == geo.d
            if key not in cap:
                self.rejected |= bits
                continue
            self.exit(cap[key], bits)
            if key[-1]:
                self.seam |= bits
            else:
                self.prepared |= bits

    def residual(self):
        pending = (
            self.leaves.residual() if self.leaves else union(self.pending.values())
        )
        return tuple(
            (pending if a == 0 else 0)
            | union(
                union(vals.values())
                for layer in self.fields
                for field in layer[a:b]
                for vals in field.values()
            )
            for a, b in ((0, 1), (1, 4))
        )

    def run(self, events):
        if events:
            self.t = min(events)
            end = max(events)
            while (
                self.t <= end
                or self.pending
                or (self.leaves and self.leaves.live())
                or any(any(f) for f in self.fields)
            ):
                if self.t == len(self.schedule.planes) + self.schedule.latency:
                    break
                self.push(events.get(self.t, {}))
        return self.output


def batch(schedule, cases, phase=0, *, copy_top=False):
    events = defaultdict(dict)
    truth = [0] * WIDTH
    for i, (hits, mask) in enumerate(cases):
        for v in hits:
            add(events[schedule.geom.time[v]], v, 1 << i)
        flip(truth, mask, 1 << i)
    ca = Decoder(schedule, phase, copy_top=copy_top)
    result = ca.run(events)
    return union(a ^ b for a, b in zip(result, truth)), ca
