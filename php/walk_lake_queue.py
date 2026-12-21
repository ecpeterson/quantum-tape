"""Replay the measured shared Lake decoder at 100 MHz and 1 µs per comparison.

Run python -m php.walk_lake_queue --jobs 3 --write to refresh the report.
Each shot starts with an empty queue, after the serial loader and initial
controller setup. No noise, waits or idle comparisons are added to a shot.
"""

import argparse
import json
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

PERIOD = 100
DEPTHS = (0, 1, 2, 4, 8)
EDGES = ("layer", "open", "close", "fold", "meter")
ROOT = Path(__file__).resolve().parents[1]
SAVED = ROOT / "docs" / "walk-lake-queue.json"


@dataclass
class Queue:
    """FCFS with same-edge dequeue and enqueue. Slots exclude the active row."""

    slots: int | None = None
    pending: deque = field(default_factory=deque)
    ready: int = 0
    blocked_rows: int = 0
    blocked_clocks: int = 0
    waited_rows: int = 0
    waited_clocks: int = 0
    peak_depth: int = 0
    peak_wait: int = 0
    peak_tick: int | None = None

    def offer(self, tick, count, service, gap, barrier=0):
        # Gap and barrier start at the end of the previous row. If the source
        # is held, the next comparison is due PERIOD clocks after admission.
        due = tick * PERIOD + self.blocked_clocks
        earliest = self.ready + barrier if barrier else 0
        self.ready += gap
        while count and self.ready > due:
            admit = max(due, earliest)
            if self.slots == 0:
                admit = self.ready
            elif len(self.pending) == self.slots:
                admit = max(admit, self.pending[0])
            while self.pending and self.pending[0] <= admit:
                self.pending.popleft()
            if admit > due:
                self.blocked_rows += 1
                self.blocked_clocks += admit - due
            if self.ready > admit:
                self.pending.append(self.ready)
                self.peak_depth = max(self.peak_depth, len(self.pending))
                self.waited_rows += 1
                wait = self.ready - admit
                self.waited_clocks += wait
                if wait > self.peak_wait:
                    self.peak_wait, self.peak_tick = wait, tick
            self.ready += service
            due = admit + PERIOD
            count -= 1
            tick += 1
        if count:
            # Only quiescent, one-clock rows are coalesced. Once caught up,
            # every remaining row in the run starts on its own arrival edge.
            self.pending.clear()
            self.ready = due + (count - 1) * PERIOD + service


@dataclass
class Trial:
    name: str
    rows: int = 0
    startup: int = 0
    drain: int = 0
    service: Counter = field(default_factory=Counter)
    gaps: Counter = field(default_factory=Counter)
    slack: dict = field(default_factory=lambda: {k: [] for k in (*EDGES, "interval")})
    misses: list = field(default_factory=list)
    fixed: Queue = field(default_factory=Queue)
    fifo: dict = field(default_factory=lambda: {d: Queue(d) for d in DEPTHS})
    gated: dict = field(default_factory=lambda: {d: Queue(d) for d in (*DEPTHS, None)})

    def deadline(self, event, tick, offset):
        slack = tick * PERIOD - (self.fixed.ready + offset)
        self.slack[event].append(slack)
        if slack < 0:
            self.misses.append(
                {"id": self.name, "tick": tick, "event": event, "late": -slack}
            )


def replay(name, lines, cycles):
    """Map the unstalled bench's logical clock numbers onto physical arrivals."""
    trial = Trial(name)
    end = barrier = 0
    for line in lines:
        tag, t, edge, *rest = line.split()
        t, edge = int(t), int(edge)
        if t != trial.rows or edge < end + barrier:
            raise ValueError(f"out-of-order service trace at {line!r}")
        if tag in EDGES:
            if not t:
                continue  # the first layer is configured before the source starts
            # A control sampled on edge k has completed at k+1. It must be
            # usable by the first comparison following the preceding row.
            barrier = edge + 1 - end
            trial.deadline(tag, t, barrier)
            continue
        if tag != "row":
            raise ValueError(f"unknown event {tag!r}")
        count, service = map(int, rest)
        if count < 1 or service < 1 or (count > 1 and service != 1):
            raise ValueError(f"invalid elision at {line!r}")
        if not t:
            trial.startup = edge
            end = edge
        gap = edge - end
        if gap:
            # The shared bench sends immediately when row_ready returns.
            # A gap separates intervals, including padding and probe entry.
            trial.deadline("interval", t, gap)
        if t:
            trial.gaps[gap] += 1
        trial.gaps[0] += count - 1
        trial.service[service] += count
        trial.fixed.offer(t, count, service, gap)
        for q in trial.fifo.values():
            q.offer(t, count, service, gap)
        for q in trial.gated.values():
            q.offer(t, count, service, gap, gap)
        trial.rows += count
        end = edge + count * service
        barrier = 0
    trial.drain = cycles - end
    if not trial.rows or trial.drain < barrier:
        raise ValueError("missing rows or inconsistent end of trace")
    return trial


def weighted(hist):
    return sum(key * count for key, count in hist.items())


def summarize(trials):
    rows = sum(t.rows for t in trials)
    service = sum(weighted(t.service) for t in trials)
    gaps = sum(weighted(t.gaps) for t in trials)
    waiting = sum(t.fixed.waited_clocks for t in trials)
    worst = max(trials, key=lambda t: t.fixed.peak_wait)

    def pressure(queues):
        blocked = sum(q.blocked_clocks for q in queues)
        return {
            "blocked_rows": sum(q.blocked_rows for q in queues),
            "clocks": blocked,
            "mean_clocks": blocked / rows,
            "throughput_loss": blocked / (PERIOD * rows + blocked),
        }

    edges = {}
    for event in (*EDGES, "interval"):
        slack = [s for t in trials for s in t.slack[event]]
        edges[event] = {
            "checks": len(slack),
            "missed": sum(s < 0 for s in slack),
            "min_slack": min(slack, default=None),
        }
    return {
        "rows": rows,
        "startup_clocks": sum(t.startup for t in trials),
        "drain_clocks": sum(t.drain for t in trials),
        "service_clocks": service,
        "between_clocks": gaps,
        "mean_busy_clocks": (service + gaps) / rows,
        "peak_service": max(max(t.service) for t in trials),
        "over_period": sum(
            n for t in trials for s, n in t.service.items() if s > PERIOD
        ),
        "fixed": {
            "waited_rows": sum(t.fixed.waited_rows for t in trials),
            "wait_clocks": waiting,
            "mean_wait": waiting / rows,
            "mean_latency": (waiting + service) / rows,
            "peak_wait": worst.fixed.peak_wait,
            "peak_tick": worst.fixed.peak_tick,
            "peak_case": worst.name,
            "peak_waiting_rows": max(t.fixed.peak_depth for t in trials),
            "edges": edges,
            "missed_edges": [e for t in trials for e in t.misses],
        },
        "fifo": {str(d): pressure([t.fifo[d] for t in trials]) for d in DEPTHS},
        "with_barriers": {
            str(d) if d is not None else "unlimited": pressure(
                [t.gated[d] for t in trials]
            )
            for d in (*DEPTHS, None)
        },
    }


def report(trials):
    return {
        "clock_MHz": 100,
        "period_clocks": PERIOD,
        "assumptions": [
            "Shared d=7 RTL, independent saved shots, first arrival at first row_ready.",
            "One arrival per 100 clocks, including elided zero rows. Count service from acceptance through the last decoder write.",
            "Include measured inter-row control gaps. Exclude initial setup and terminal drain from throughput.",
            "Fixed arrivals use an unlimited FIFO. Same-edge dequeue frees a waiting slot. The row in service occupies no slot.",
            "A control after row t-1 must finish by arrival t. Initial configuration precedes row 0. Raw inputs are available on request.",
            "The fifo model holds the source on full. The with_barriers model also waits for row_ready at each new interval, after layer, geometry, fold or meter control.",
            "After any hold, schedule the next arrival 100 clocks after admission. Throughput loss is blocked clocks divided by elapsed clocks.",
            "Means weight all rows. Timing replay only. No extra noisy comparisons or fault-rate inference.",
        ],
        "summary": summarize(trials),
        "service_histogram": dict(
            sorted(sum((t.service for t in trials), Counter()).items())
        ),
        "between_histogram": dict(
            sorted(sum((t.gaps for t in trials), Counter()).items())
        ),
        "cases": [dict(id=t.name, **summarize([t])) for t in trials],
    }


def measure(case, *, executable, archive):
    from .walk_lake_rtl_check import run

    name = case["id"]
    trace = executable.parent / f"{name}.log"
    result = run(case, executable, service_log=trace)
    if result != archive[name]:
        raise AssertionError(f"{name}: shared RTL no longer matches walk-lake-rtl.json")
    with trace.open() as stream:
        trial = replay(name, stream, result["cycles"])
    if (trial.rows, max(trial.service)) != (result["ticks"], result["peak_row_cycles"]):
        raise AssertionError(f"{name}: service trace does not match RTL totals")
    if (
        len(trial.slack["close"]) != result["layers"]
        or len(trial.slack["fold"]) != result["layers"] + result["blocks"]
    ):
        raise AssertionError(f"{name}: incomplete boundary trace")
    return trial


def main():
    from .walk_lake_rtl_check import SAVED as ARCHIVE
    from .walk_lake_rtl_check import cases, compile_rtl

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="*")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    selected = [c for c in cases() if not args.names or c["id"] in args.names]
    if not selected or set(args.names) - {c["id"] for c in selected}:
        parser.error("unknown case")
    if args.write and args.names:
        parser.error("only refresh complete reports")
    archive = {r["id"]: r for r in json.loads(ARCHIVE.read_text())}
    build = ROOT / "build" / "lake-queue"
    build.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=build) as work, ProcessPoolExecutor(args.jobs) as pool:
        worker = partial(measure, executable=compile_rtl(build=work), archive=archive)
        trials = list(pool.map(worker, selected))
    data = report(trials)
    print(json.dumps(data["summary"], indent=2))
    if args.write:
        SAVED.write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    main()
