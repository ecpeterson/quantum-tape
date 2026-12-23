"""A bounded, two-strip schedule for repeated cultivated T requests.

The fixed-Y B profile also has a pin-level RTL implementation. The separate
A controller retains the original programs. The only live feedback is local. The plan
does not specify outcomes or a list of successful launch times.
"""

from dataclasses import asdict, dataclass
from types import SimpleNamespace
from zlib import crc32

from .walk_lake_aperture import LENGTHS, check_phase, rendezvous
from .walk_lake_channel import Channel
from .walk_lake_cultivation_live import LAP, take
from .walk_lake_cultivation_source import Readout, Source, decode
from .walk_lake_flyby import _FlybyRun
from .walk_lake_fusion import consume, finish, matches
from .walk_lake_landing import land
from .walk_lake_machine import LOCAL_H, local_h_byproduct, physical_steps
from .walk_lake_pair import ReceiverTimeout
from .walk_lake_patient import Calendar
from .walk_lake_program import (
    Clifford, Image, Measure, TakeT, When, _decode_requests,
    compile_h, compile_parity_t,
)


# The two instrument footprints share one longitudinal lab coordinate.
# At the Bell opening D4 starts at x=0. The unpadded read cut occurs
# 1656 + 328 rounds later, i.e. x=112 modulo 144.
Y_ORIGIN = 112


@dataclass(frozen=True)
class Schedule:
    data_phase: int = 5
    receiver: str = "D4"
    fuse: bool = True
    prefetch: bool = True
    fixed_y: bool = False

    def __post_init__(self):
        check_phase(self.data_phase)
        if self.receiver not in ("D4", "D5") or any(
            type(flag) is not bool for flag in (self.fuse, self.prefetch, self.fixed_y)
        ):
            raise ValueError("invalid pipeline schedule")
        if self.fixed_y and (self.receiver != "D4" or not self.fuse):
            raise ValueError("fixed Y requires fused D4 delivery")

    def pack(self, images):
        packets = [op.to_bytes() for op in images]
        if not 1 <= len(packets) <= 16:
            raise ValueError("expected one to sixteen requests")
        flags = (self.data_phase | (self.receiver == "D4") << 4
                 | self.fuse << 5 | self.prefetch << 6 | self.fixed_y << 7)
        body = bytes([0xB0 | (len(packets) - 1), flags]) + b"".join(packets)
        wire = body + crc32(body).to_bytes(4, "big")
        unpack(wire)
        return wire


def unpack(wire):
    if (not isinstance(wire, bytes) or len(wire) < 6 or wire[0] >> 4 != 11
            or crc32(wire[:-4]) != int.from_bytes(wire[-4:], "big")):
        raise ValueError("bad pipeline header or CRC")
    flags = wire[1]
    plan = Schedule(flags & 15, "D4" if flags & 16 else "D5",
                    bool(flags & 32), bool(flags & 64), bool(flags & 128))
    images = _decode_requests(wire[2:-4], wire[0] & 15, repeat_cultivation=True)
    for op in images:
        if (isinstance(op, Image) or isinstance(op, TakeT) and op.supply != "cultivated"
                or isinstance(op, Measure) and op.reset == "T"):
            raise ValueError("pipeline reserves the factory for cultivated states")
    if plan.fixed_y:
        # A direct T returns D3 and D4 in Z+. Local H preserves this
        # invariant, so it can replace compile_h(2) only after a T.
        index = 0
        while index < len(images):
            if index and images[index] == compile_h(2):
                index += 1
            elif (matches(images, index) and index + 3 < len(images)
                  and images[index + 3] == When(2, "Z", 1)):
                index += 4
            else:
                raise ValueError("fixed Y requires a direct T followed by direct T or local H")
    return plan, images


def cold_phase(receiver, attempts):
    """Earliest common opening reachable even on the last budgeted try.

    Both transfer layouts take three full slots from F0 to Bell readiness.
    Use a fixed displacement for the whole program, including all retries.
    """
    TakeT(attempts, "cultivated")  # same attempt bounds as the packet
    ready = attempts * LAP + 3 * Calendar.scaled(7).slot
    return min(range(LENGTHS[1]), key=lambda phase:
               rendezvous(ready, 16, data_phase=phase, receiver=receiver))


def benchmark(name="tht", *, limit=3):
    """T H T† uses the same H packet with either physical implementation."""
    t = compile_parity_t(supply="cultivated", direct=True, limit=limit)
    if name == "single":
        return t
    if name == "tht":
        return (*t, compile_h(2), *compile_parity_t(
            supply="cultivated", direct=True, inverse=True, limit=limit))
    if name == "pair":
        return t * 2
    if name == "train":
        return t * 4
    raise ValueError("unknown pipeline benchmark")


class _ConcurrentChannel(Channel):
    """Deliver the station cut even if it falls inside a data read or guard."""

    job = None

    def span(self, n, *, prep=None, read=None, joined=False, walk=15):
        if n <= 0 or self.terminal_tick is not None:
            raise ValueError("expected positive span before the terminal probe")
        end = self.t + n
        while self.job and self.job.event is not None and self.job.event <= end:
            # Only standalone rectangles may be subdivided. A join has
            # special first/last-round fault templates at its two ends.
            if joined or self.geo.contacts:
                raise ValueError("station crossing an unsplittable rectangle")
            length = self.job.event - self.t
            if length:
                super().span(length, prep=prep, read=read if self.t + length == end else None,
                             walk=walk)
                prep = None
            if self.ca.rejected:
                raise ReceiverTimeout
            self.job.advance()
        if self.t < end:
            super().span(end - self.t, prep=prep, read=read, joined=joined, walk=walk)


class _Supply:
    """One pending request, at most one accepted walking patch, no host branch."""

    def __init__(self, sim, index, early):
        c = sim.ch
        if (c.job is not None or sim.prepared is not None
                or any(q[0] in "FW" for q in c.active)
                or any(life.slot[0] in "FW" and life.end + c.h > c.t for life in c.geo.life)):
            raise ValueError("factory still occupied or retiring")
        self.sim = sim
        self.index = index
        self.early = early
        self.limit = sim.images[index].limit
        self.event = c.t + (-c.t) % LAP
        self.source = Source(sim.rng.getrandbits(62))
        self.attempts = []
        self.trial = None
        self.accepted = None
        c.job = self

    def advance(self):
        sim = self.sim
        now = sim.ch.t
        if now != self.event or now % LAP or any(q[0] in "FW" for q in sim.ch.active):
            raise ValueError("unaligned or occupied station")
        if self.trial is not None:
            r = decode(self.trial.reports)
            if sim.station is not None:
                pins = sim.station.attempt(self.trial.reports)
                physical = Readout(pins["detectors"], pins["frame"], pins["face"])
                n = len(self.attempts) + 1
                if (physical != r or pins["tick"] != n * LAP
                        or pins["accepted"] != r.accepted
                        or pins["exhausted"] != (n == self.limit and not r.accepted)):
                    raise RuntimeError("station RTL and physical report model disagree")
                r = physical
            completed = dict(
                request=self.index, start=now - LAP, stop=now, supply="cultivated",
                accepted=r.accepted, syndrome=r.detectors, station_faults=self.trial.faults,
            )
            self.attempts.append(completed)
            sim.attempts.append(completed)
            sim.decisions.append(dict(
                t=now, kind="CULTIVATE", request=self.index, attempt=len(self.attempts) - 1,
                value=int(r.accepted), reports=f"{self.trial.reports:076x}",
            ))
            if r.accepted:
                sim.ch.source("F0", "accepted", self.trial.cut(r))
                self.accepted = self.trial
            if r.accepted or len(self.attempts) == self.limit:
                self.event = None
                return
        if sim.station is not None and not self.attempts:
            sim.station.start(self.limit, rearm=bool(sim.deliveries))
        sim._cultivated_issue(len(self.attempts), 47, 0)
        sim.issues[-1]["request"] = self.index
        strike = not self.attempts and self.index in sim.strikes
        self.trial = self.source.sample(sim.p, strike=strike)
        self.event = now + LAP


class Pipeline(_FlybyRun):
    channel_class = _ConcurrentChannel

    def __init__(self, *, seed=1, p=2e-6, input_label=0, phase=0, trace=None, station=None):
        super().__init__(reverse=False, p=p, seed=seed, input_label=input_label,
                         phase=phase, trace=trace)
        self.station = station
        self.deliveries = []
        self._reads_left = 0

    def execute(self, *, request):
        return self.execute_sequence(request)

    def execute_sequence(self, wire, *, strikes=()):
        if self.image is not None:
            raise ValueError("a pipeline executes one job")
        self.plan, self.images = unpack(wire)
        self.data_phase = self.plan.data_phase
        self.strikes = tuple(strikes)
        result = self._execute(self.images, (None,) * len(self.images), self.strikes, legacy=False)
        # The consumer issue is at demand. An earlier station launch is
        # separately tagged with this same request index.
        by_index = {rec["index"]: rec for rec in self.requests}
        # A station verdict may have arrived during another request.
        # Keep it even if a data abort prevents the next TAKE from issuing.
        for index, rec in by_index.items():
            rec["checks"] = [a["syndrome"] for a in self.attempts if a["request"] == index]
        for d in self.deliveries:
            rec = by_index[d["request"]]
            rec.update(prefetched=d["early"], launch=d["first"])
        result.update(schedule=asdict(self.plan), deliveries=self.deliveries,
                      station_rtl=self.station is not None)
        return result

    def _block_slots(self):
        # F0's two signs stay in the live channel throughout the hold.
        # No EMPTY/WAIT data packet can clear or consume them.
        if self.ch.job and self.ch.job.accepted:
            return self.ch.active.keys() - {"F0"}
        return super()._block_slots()

    def _clifford(self, image, terminal):
        if self.plan.fixed_y:
            return self._local_h(image, terminal)
        self._reads_left = sum(
            any(op[0] == "read" for op in layer)
            for gate in image.gates for layer in physical_steps(gate)
        )
        return super()._clifford(image, terminal)

    def _local_h(self, image, terminal):
        if image != compile_h(2):
            raise ValueError("local H expects the compiled D2 gate")
        self.issues.append(dict(t=self.ch.t, block=36, gate=LOCAL_H, request=self.request_index))
        self._reads_left = 4  # scratch MZ pair and one destructive meter per leg
        _, pair = self.block("EMPTY", LOCAL_H, finish=terminal)

        # Known scratch has no ideal projection loss. Its old Pauli
        # frames expire at the destructive reads. Its new signs are in
        # the output packet. Use the requested ideal gate sequence as
        # the independent oracle, with no physical routing operations.
        for wire in (3, 4):
            self.evolution.project(wire, "Z", 0, "Z", (0, 0))
        for gate in image.gates:
            self.evolution.route(gate, (0, 0))
        self.evolution.route(None, pair)
        byproduct = local_h_byproduct(self.h_meters)
        self.evolution.known ^= byproduct
        self.decisions.append(dict(t=self.steps[-1]["stop"], kind="H", wire=2,
                                   raw=self.h_meters, value=byproduct, known=self.evolution.known))
        self.h_meters = None
        return {"exhausted": False, "actual": None, "installed": None}

    def _fixed_station(self, ops):
        c = self.ch
        pitch = 2 * (self.d + 1)
        for kind, basis, q, *_ in ops:
            if basis != "Y":
                continue
            # A Y+ launch ends at the fixed origin. The inverse circuit
            # for MY starts there, immediately after the final X/Z walk.
            cut = c.t + (pitch if kind == "prep" else c.h)
            origin = cut + pitch * (int(q[1]) + self.data_phase)
            wait = (Y_ORIGIN - origin) % (pitch * LENGTHS[1])
            if kind == "prep":
                if wait:
                    c.span(wait)
                    if c.ca.rejected:
                        raise ReceiverTimeout
                if self.h_meters is None:
                    # The two discarded scratch reads preceded this
                    # first launch. Only the next six outcomes matter.
                    self.h_meters = []
            elif kind != "read" or wait:
                raise ValueError("Y read missed the fixed station")

    def layer(self, ops):
        if self.plan.fixed_y:
            self._fixed_station(ops)
        if self.plan.prefetch and ops[0][0] == "read":
            i = self.request_index
            if isinstance(self.image, Clifford):
                self._reads_left -= 1
                if not self._reads_left:
                    self._prefetch(i + 1)
            elif self.parity_signs is not None and {op[2] for op in ops} == {"D3", "D4"}:
                # A fused block still points to its original TAKE.
                self._prefetch(i + (3 if isinstance(self.image, TakeT) else 1))
        return super().layer(ops)

    def _prefetch(self, index):
        # No conditional request can revoke a queued TAKE. A failed
        # speculative trial only changes that future request's status.
        while index < len(self.images) and isinstance(self.images[index], When):
            index += 1
        if index < len(self.images) and isinstance(self.images[index], TakeT):
            _Supply(self, index, True)

    def _acquire(self, terminal):
        i, c = self.request_index, self.ch
        job = c.job or _Supply(self, i, False)
        if job.index != i:
            raise ValueError("wrong buffered destination")
        self.strike = False  # the stimulus belongs to the launch, not the transfer
        requested = c.t
        while job.event is not None:
            if job.event == c.t:
                job.advance()
            else:
                c.span(job.event - c.t)
        c.job = None
        ready = job.attempts[-1]["stop"]
        delivery = dict(request=i, demand=requested, early=job.early,
                        first=job.attempts[0]["start"], accepted=job.accepted is not None,
                        completed=ready, blocked=c.t - requested,
                        held=c.t - ready if job.accepted else 0)
        self.deliveries.append(delivery)
        if job.accepted is None:
            self._finish_exhausted()
            return {"exhausted": True}

        fuse = self.plan.fuse and matches(self.images, i)
        final = i + 3 == len(self.images) if fuse else terminal
        measure, parity = self.images[i + 1:i + 3] if fuse else (None, None)
        attempt = len(job.attempts) - 1
        self._cultivated_issue(attempt, 34, 1)
        trial = job.accepted
        if self.plan.receiver == "D4":
            self._cultivated_issue(attempt, 43, 2)
            prefix = land(self, trial, terminal=terminal, measure=measure, merge=fuse, dual=fuse,
                          fixed_y=self.plan.fixed_y)
            if fuse:
                zz23, zz34 = prefix
                result = finish(self, zz23, parity, zz34=zz34, terminal=final)
            else:
                result = dict(exhausted=False, actual=None, installed=None)
        else:
            port, data = self.block("PORT", "WAIT")
            self.evolution.route(None, data)
            self._cultivated_issue(attempt, 43, 2)
            if fuse:
                resource = SimpleNamespace(x=0, z=0, amplitudes=trial.amplitudes)
                result = consume(self, resource, port, measure, parity, terminal=final)
            else:
                result = take(self, trial, port, terminal)
        delivery.update(aperture=self.aperture.start, wait=self.wait, stop=self.steps[-1]["stop"])
        if fuse:
            result["through"] = i + 2
        return result

    def record(self):
        return dict(super().record(), receiver=self.plan.receiver, deliveries=self.deliveries,
                    d=self.d, timers=list(self.ch.ca.schedule.timers), terminal=self.ch.terminal_tick)


def branch_error(sim, name):
    """Compare all spectator superpositions and leakage with one common phase.

    A direct T contributes four fair parity/read meters. Keep their joint
    normalization even when two successive phases cancel on a basis input.
    """
    import numpy as np

    t = np.diag([1, np.exp(1j * np.pi / 4)])
    h = np.array([[1, 1], [1, -1]]) / np.sqrt(2)
    expected, count = {
        "single": (t, 1),
        "pair": (t @ t, 2),
        "train": (np.linalg.matrix_power(t, 4), 4),
        "tht": (t.conj().T @ h @ t, 2),
    }[name]
    target = np.zeros((32, 8), dtype=complex)
    target[:8] = np.kron(expected, np.eye(4))
    actual = sim.evolution.corrected_operator()[:, :8] * (4 ** count)
    overlap = np.vdot(target, actual)
    phase = overlap / abs(overlap) if overlap else 1
    return float(np.max(np.abs(actual - phase * target)))


def main():
    import argparse
    from contextlib import nullcontext
    from dataclasses import is_dataclass
    import json
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=("single", "pair", "train", "tht"))
    parser.add_argument("--receiver", choices=("D4", "D5"), default="D4")
    parser.add_argument("--data-phase", type=int, choices=range(9),
                        help="override phase chosen to cover the first request's retry budget")
    parser.add_argument("--limit", type=int, choices=(1, 2, 3), default=3)
    parser.add_argument("--no-fuse", action="store_true")
    parser.add_argument("--no-prefetch", action="store_true")
    parser.add_argument("--fixed-y", action="store_true",
                        help="align all Y operations at fixed D/V sites and use local H on D2")
    parser.add_argument("--strike-at", type=int, action="append", default=[],
                        help="strike first seed of the zero-based TAKE request index")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--p", type=float, default=2e-6)
    hardware = parser.add_mutually_exclusive_group()
    hardware.add_argument("--rtl", action="store_true",
                          help="replay the fixed-Y processor in RTL and check every walking command")
    hardware.add_argument("--rtl-gates", action="store_true",
                          help="also expand the full physical bus inside the processor (slow)")
    hardware.add_argument("--station-rtl", action="store_true",
                        help="co-simulate the protected station in Icarus, including rearm")
    parser.add_argument("--audit-grid", action="store_true",
                        help="check the simulated schedule against the Icarus walking gate grid")
    parser.add_argument("--trace", type=Path, help="save timed steps, lifetimes and decoding inputs")
    parser.add_argument("--output", type=Path, help="save the experimental B-format program")
    args = parser.parse_args()
    if not 0 <= args.p <= 1:
        parser.error("noise probability must be between 0 and 1")
    phase = args.data_phase
    if phase is None:
        phase = cold_phase(args.receiver, args.limit)
    if args.rtl or args.rtl_gates:
        args.fixed_y = True
    if args.fixed_y and (args.no_fuse or args.receiver != "D4"):
        parser.error("--fixed-y requires fused D4 delivery")
    plan = Schedule(phase, args.receiver, not args.no_fuse, not args.no_prefetch, args.fixed_y)
    wire = plan.pack(benchmark(args.name, limit=args.limit))
    if args.output:
        args.output.write_bytes(wire)
    if args.rtl or args.rtl_gates:
        from .walk_lake_pipeline_rtl import execute
        sim, result = execute(wire, seed=args.seed, p=args.p, strikes=args.strike_at,
                              expand=args.rtl_gates)
    else:
        station = nullcontext()
        if args.station_rtl:
            from .walk_lake_cultivator_rtl import Cultivator
            station = Cultivator()
        with station as unit:
            sim = Pipeline(seed=args.seed, p=args.p, station=unit)
            result = sim.execute_sequence(wire, strikes=args.strike_at)
    summary = dict(name=args.name, binary=wire.hex(), **result)
    if result["released"]:
        summary["branch_error"] = branch_error(sim, args.name)
    if args.audit_grid and result["released"]:
        from .walk_lake_flyby_gates import audit_schedule
        summary["grid"] = audit_schedule(sim.record())
    if args.trace:
        trace = dict(summary, **sim.record(), issues=sim.issues)
        args.trace.write_text(json.dumps(
            trace, default=lambda v: asdict(v) if is_dataclass(v) else int(v)
        ) + "\n")
    del summary["requests"]
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
