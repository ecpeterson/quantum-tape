"""Size the stationary T/Y/MY service and replay the protected d=7 demos.

The graph is built and checked offline. Clock counts describe a parallel
word circuit, not wall-clock times for Python. See walking-lake-buffer-bound.
"""

import argparse
import json
from dataclasses import asdict, dataclass
from functools import partial
from tempfile import TemporaryDirectory

from .walk_lake_bounded_join import bounded_matching, station
from .walk_lake_patient import Calendar
from .walk_lake_sources import _matching, _support
from .walk_lake_y_read import readout


def ceil_ratio(n, d):
    return (n + d - 1) // d


def log4(n):
    return ceil_ratio((n - 1).bit_length(), 2)


@dataclass(frozen=True)
class Station:
    vertices: int
    edges: int
    reports: int
    sweeps: int
    activity: int
    contraction: int
    forest: int
    peeling: int
    interface: int
    clocks: int


def size_station(d, kind, p=2e-6):
    """Bound full sweeps and all forest rounds even for a dense syndrome."""
    graph, _ = station(_matching(d, kind, p, p / 10))
    m = _support(d, kind)[0].num_measurements
    if kind == "Y":
        m = max(m, readout(d).body.num_measurements)
    v, e = graph.n + 1, len(graph.edges)
    q = (v - 1).bit_length()
    l, a = log4(v), log4(e)
    k, b = q + 1, log4(2 * v)
    activity = 2 * (l + 1) + 2
    contraction = 10 + 2 * l + (q + 2) * (l + 1)
    forest = graph.radius * (activity + q * contraction)
    peeling = (2 * k + 5) * (b + 3) + 4
    interface = 16 + log4(m) + 2 * l + 2 * a
    return Station(
        v,
        e,
        m,
        graph.radius,
        activity,
        contraction,
        forest,
        peeling,
        interface,
        forest + peeling + interface,
    )


@dataclass(frozen=True)
class Admission:
    d: int
    guard: int
    pitch: int
    row: int
    control: int
    reservation: int
    min_period: int
    period: int
    depth: int
    upstream_bits: int
    launch_rows: int
    reader_rows: int
    launch_slack: int
    reader_slack: int
    restart_slack: int


def admit(d, *, reservation, period=None, depth=None, when_limit=16):
    """Check silicon sizing before arming the quantum program.

    A station's computation budget excludes the fixed pitch of MY
    acquisition. No result-dependent optimization of that budget.
    """
    c = Calendar.scaled(d)
    if not 0 <= when_limit <= 16 or reservation <= 0:
        raise ValueError("invalid control or station reservation")
    pitch = 2 * d + 2
    h = c.slot
    base = 16 + min(5, (d - 1) // 2) + 4 * c.levels + 3
    control = 16 + 2 * when_limit

    def work(rows):
        return rows * base + ceil_ratio(rows, pitch) * d

    # Allow programs containing an unfused MY + non-Z preparation.
    # This is stricter than the extra pitch allowed for an MY + Z reset.
    minimum = max(
        base + d + control, ceil_ratio(reservation + work(h) + control, h - pitch)
    )
    if period is None:
        period = max(100, 10 * ceil_ratio(minimum, 10))
    if period < minimum:
        raise ValueError(f"need at least {minimum} clocks per round")
    launch = ceil_ratio(reservation, period)
    reader = pitch + launch
    if depth is None:
        depth = 1 << (reader - 1).bit_length()
    if depth < reader:
        raise ValueError(f"need at least {reader} upstream rows")

    def slack(guard, late):
        finish = max(late + work(guard), (guard - 1) * period + base + d)
        return guard * period - finish - control

    return Admission(
        d,
        h,
        pitch,
        base,
        control,
        reservation,
        minimum,
        period,
        depth,
        56 * (d + 1) ** 2 * depth,
        launch,
        reader,
        slack(h, reservation),
        slack(h, reservation + pitch * period),
        slack(h + pitch, reservation + pitch * period),
    )


def certify(d, *, p=2e-6, period=None, depth=None, when_limit=16):
    """Install a common fixed reservation, rounded to thousands of clocks."""
    graphs = {kind: size_station(d, kind, p) for kind in "TY"}
    reservation = 1000 * ceil_ratio(max(g.clocks for g in graphs.values()), 1000)
    design = admit(
        d, reservation=reservation, period=period, depth=depth, when_limit=when_limit
    )
    return {
        "T": asdict(graphs["T"]),
        "Y": asdict(graphs["Y"]),
        "design": asdict(design),
    }


def _simulator(exe, design):
    from .walk_lake_rtl import RTLRun

    budget = design["reservation"]
    return partial(
        RTLRun,
        d=design["d"],
        protected=True,
        executable=exe,
        period=design["period"],
        reader_extra=budget,
        source_extra=budget,
    )


def _check(sim, design):
    budget = design["reservation"]
    stats = sim.rtl["spatial"]
    if not (
        not stats["stall_clocks"]
        and not stats["stalled_rows"]
        and stats["source_lag"] == budget
        and stats["source_clocks"] == len(sim.ch.sources) * budget
        and stats["source_rows"] == design["launch_rows"]
    ):
        raise AssertionError("unexpected source service or stall")
    if sim.ch.readers and (
        stats["reader_lag"] != budget + design["pitch"] * design["period"]
        or stats["upstream_rows"] != design["reader_rows"]
    ):
        raise AssertionError("unexpected reader occupancy")


def exercise(exe, design):
    """Run both launches and both reader guard lengths at the chosen distance."""
    from .walk_lake_program import Measure, pack_sequence

    images = (
        Measure(4, reset="T"),
        Measure(4, reset="Y"),
        Measure(0, basis="Y", reset="X"),
        Measure(0, basis="Y", reset="Z"),
    )
    wire = pack_sequence(image.to_bytes() for image in images)
    with bounded_matching():
        sim = _simulator(exe, design)(seed=29, p=2e-6)
        result = sim.execute_sequence(wire)
    _check(sim, design)
    if not (result["released"] and len(sim.ch.readers) == len(sim.ch.sources) == 2):
        raise AssertionError("incomplete station run")
    return {
        "wire": wire.hex(),
        "seed": 29,
        "p": 2e-6,
        "residual": result["residual"],
        "ticks": result["ticks"],
        "rtl": sim.rtl,
    }


def replay(exe, design, *, raw):
    """Compare the delayed protected run with statevector and bitwise oracles."""
    from .walk_lake_parity_view import experiment

    if design["d"] != 7:
        raise ValueError("replay requires d=7")
    with bounded_matching():
        result, sim = experiment(
            name="raw_direct" if raw else "distilled_direct",
            seed=29 if raw else 1,
            p=2e-6,
            echo=False,
            run_cls=_simulator(exe, design),
        )
    _check(sim, design)
    if result["residual"]:
        raise AssertionError("nonzero residual")
    if raw and not sim.ch.readers:
        raise AssertionError("expected a Y read")
    if not raw and not (
        len(result["checks"]) == 2 and result["checks"][0] and not result["checks"][1]
    ):
        raise AssertionError("expected rejection then acceptance")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("distances", nargs="*", type=int, default=[7])
    parser.add_argument(
        "--rtl",
        action="store_true",
        help="also replay protected d=7 direct T, raw and retry",
    )
    parser.add_argument(
        "--stations",
        nargs="+",
        type=int,
        default=[],
        help="also exercise T, Y, MY+X and MY+Z in protected RTL at these distances",
    )
    args = parser.parse_args()
    report = {str(d): certify(d) for d in args.distances}
    if args.rtl and "7" not in report:
        parser.error("include 7 for --rtl")
    for d in sorted(set(args.stations) | ({7} if args.rtl else set())):
        if d not in range(7, 18, 2) or str(d) not in report:
            parser.error("station RTL requires a sized distance 7,9,…,17")
        from .walk_lake_rtl import compile_rtl

        design = report[str(d)]["design"]
        with TemporaryDirectory() as tmp:
            exe = compile_rtl(
                d, build=tmp, protected=True, reader_depth=design["depth"]
            )
            if d in args.stations:
                report[str(d)]["exercise"] = exercise(exe, design)
            if d == 7 and args.rtl:
                for raw, key in [(True, "raw"), (False, "retry")]:
                    report[key] = replay(exe, design, raw=raw)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
