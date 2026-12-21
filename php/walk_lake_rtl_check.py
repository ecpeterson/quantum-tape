"""Exercise the live RTL on the retained two-ring recordings and programs."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from functools import partial

from .walk_lake_patient import Calendar
from .walk_lake_program import compile_phase
from .walk_lake_rtl import ROOT, RTLRun, compile_rtl

DOC = ROOT / "docs"
SAVED = DOC / "walk-lake-rtl.json"


def compare(sim, result, expected):
    for key, val in result.items():
        sim.check("recorded " + key, json.loads(json.dumps(val)), expected[key])


def run(case, executable, *, service_log=None, **options):
    key = case["id"]
    make = partial(RTLRun, executable=executable, service_log=service_log, **options)
    if key.startswith("phase"):
        sim = make(p=case["p"], seed=case["seed"])
        result = sim.execute(request=bytes.fromhex(case["image"]), coin=case["actual"])
        compare(sim, result, case)
        sim.check("known", sim.known_frame, case["known"])
    elif key == "ccz":
        from .walk_lake_sequence import FAULTS
        from .walk_lake_sequence import SAVED as SEQUENCE

        ref = json.loads(SEQUENCE.read_text())
        sim = make(p=ref["result"]["p"], seed=ref["result"]["seed"])
        for fault in FAULTS:
            sim.ch.add_idle_fault(*fault)
        result = sim.execute_sequence(bytes.fromhex(ref["wire"]), strikes=(1,))
        compare(sim, result, ref["result"])
        sim.check(
            "docks",
            [x for x in sim.decisions if x["kind"] == "DOCK"],
            ref["dock_decisions"],
        )
    elif key.startswith("inverse"):
        sim = make(seed=1, strike=True)
        result = sim.execute(
            request=compile_phase(14, inverse=True).to_bytes(), coin=int(key[-1])
        )
        sim.check("retry", [a["syndrome"] for a in sim.attempts], [3, 0])
        sim.check("known", sim.known_frame, 448 if key[-1] == "0" else 0)
        sim.check("inverse residual", result["residual"], 0)
    else:
        from .walk_lake_view import BURST, BUSY
        from .walk_lake_view import SAVED as TRACES

        ref = next(
            x
            for x in json.loads(TRACES.read_text())["runs"]
            if x["id"] == ("retry" if key == "retry" else "pass")
        )
        if key == "burst":
            from .walk_lake_showcase import make_run

            sim = make_run(run_cls=make)
            ref.update(json.loads(BURST.read_text()))
        elif key == "busy":
            from .walk_lake_busy import make_run

            sim = make_run(run_cls=make)
            ref.update(json.loads(BUSY.read_text()))
        else:
            sim = make(p=3e-5, seed=ref["seed"], strike=key == "retry")
        result = sim.execute()
        compare(sim, result, ref)
        record = sim.record()
        record.pop("hits")
        compare(sim, record, ref)
    return dict(
        id=key,
        ticks=result["ticks"],
        hits=result["hits"],
        blocks=len(sim.steps),
        checks=[a["syndrome"] for a in sim.attempts],
        released=result["released"],
        residual=result["residual"],
        known=sim.known_frame,
        **sim.rtl,
    )


def cases():
    for key in ("ccz", "retry", "busy", "burst", "pass", "inverse0", "inverse1"):
        yield {"id": key}
    for case in json.loads((DOC / "walk-lake-program.json").read_text()):
        yield dict(
            id="phase" + ("-" if case["inverse"] else "+") + str(case["mask"]), **case
        )


def timing_summary(records):
    """Row-weighted totals for complete d=7 jobs at one detector cadence."""
    timings = [r["spatial"] for r in records]
    (period,) = {q["period"] for q in timings}
    (depth,) = {q["depth"] for q in timings}
    # All retained jobs run one terminal comparison and two ideal slots.
    rows = sum(r["ticks"] for r in records)
    physical = rows - len(records) * (1 + 2 * Calendar.scaled(7).slot)
    stalls = sum(q["stall_clocks"] for q in timings)
    result = {
        "runs": len(records),
        "period": period,
        "depth": depth,
        "physical_rows": physical,
        "mean_physical_row_clocks": sum(q["physical_row_cycles"] for q in timings)
        / physical,
        "total_rows": rows,
        "peak_row_clocks": max(r["peak_row_cycles"] for r in records),
        "min_boundary_slack": min(q["boundary_slack"] for q in timings),
        "min_meter_slack": min(q["meter_slack"] for q in timings),
        "peak_fill": max(q["peak_fill"] for q in timings),
        "queued_rows": sum(q["queued_rows"] for q in timings),
        "stalled_rows": sum(q["stalled_rows"] for q in timings),
        "stall_clocks": stalls,
        "throughput_loss": stalls / (period * rows + stalls),
        "hops": sum(q["hops"] for q in timings),
        "live_hops": sum(q["live_hops"] for q in timings),
    }
    if "control" in records[0]:
        result["isolations"] = sum(bool(r["control"]["isolated"]) for r in records)
        result["lost_agreement"] = sum(r["control"]["lost"] for r in records)
        result["pins"] = {
            k: sum(r["pins"][k] for r in records) for k in records[0]["pins"]
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="*")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--write", action="store_true")
    parser.add_argument(
        "--summary",
        action="store_true",
        help="summarize the saved spatial measurements without rerunning RTL",
    )
    parser.add_argument(
        "--spatial",
        action="store_true",
        help="use moving station banks at a fixed detector cadence",
    )
    parser.add_argument(
        "--protected",
        action="store_true",
        help="use physical parity inputs and protected control on the spatial array",
    )
    parser.add_argument(
        "--upset",
        action="store_true",
        help="flip a resident T measurement in controller copy 1",
    )
    parser.add_argument("--period", type=int, default=100, help="clocks per comparison")
    parser.add_argument("--depth", type=int, default=2, help="waiting rows per station")
    args = parser.parse_args()
    if args.upset and (not args.protected or args.write or args.summary):
        parser.error("--upset requires a live --protected run without --write")
    args.spatial |= args.protected
    name = "lake-protected" if args.protected else "lake-spatial"
    saved = DOC / f"walk-{name}.json" if args.spatial else SAVED
    if args.summary:
        if args.names or args.write or (args.period, args.depth) != (100, 2):
            parser.error(
                "--summary reads the complete saved report at its recorded cadence"
            )
        print(
            json.dumps(
                timing_summary(json.loads((DOC / f"walk-{name}.json").read_text())),
                indent=2,
            )
        )
        return
    if (args.period, args.depth) != (100, 2) and (args.write or not args.spatial):
        parser.error("custom clocks or buffers require --spatial without --write")
    selected = [c for c in cases() if not args.names or c["id"] in args.names]
    if not selected or set(args.names) - {c["id"] for c in selected}:
        parser.error("unknown experiment")
    if args.write and args.names:
        parser.error("only refresh complete reports")
    exe = compile_rtl(
        spatial=args.spatial,
        depth=args.depth,
        protected=args.protected,
        build=ROOT / "build" / name if args.spatial else None,
    )
    results = []
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for row in pool.map(
            partial(
                run,
                executable=exe,
                spatial=args.spatial,
                protected=args.protected,
                upset=args.upset,
                period=args.period,
            ),
            selected,
        ):
            print(json.dumps(row), flush=True)
            results.append(row)
    if args.spatial:
        import sys

        print(json.dumps(timing_summary(results), indent=2), file=sys.stderr)
    if args.write:
        saved.write_text(
            "[\n"
            + ",\n".join("  " + json.dumps(r, separators=(",", ":")) for r in results)
            + "\n]\n"
        )


if __name__ == "__main__":
    main()
