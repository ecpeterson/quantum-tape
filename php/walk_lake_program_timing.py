"""Compare the standard and retimed forward-only processors at distance seven.

python -m php.walk_lake_program_timing
python -m php.walk_lake_program_timing --rtl --timing fast short --cases pass reuse

The default comparison runs the live Python decoder. Add --rtl to drive
the same jobs from protected RTL and audit the physical gate descriptors.
An abort is a failed trial, never a fast completion.
"""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .walk_lake_aperture import LENGTHS
from .walk_lake_auto_t import branch_score
from .walk_lake_emission import verify
from .walk_lake_flyby import _FlybyRun
from .walk_lake_flyby_gates import apertures, audit
from .walk_lake_flyby_view import CASES, SEEDS, stimulus
from .walk_lake_gallery import compile_examples
from .walk_lake_pair import TIMINGS
from .walk_lake_rtl import RTLRun, compile_rtl

JOBS = ("dirRaw", "pass", "carry", "dirRetry", "auto01", "reuse", "retry")


def trial(case, timing, *, executable=None, folder=None, seed=None):
    program = CASES[case]
    payload = compile_examples(optimized=timing != "standard")[program]
    options = dict(
        p=3e-5 if program == "handoff" else 2e-6,
        seed=SEEDS.get(case, 4) if seed is None else seed,
        input_label=5 if case == "reuse" else 0, timing=timing,
    )
    if executable is None:
        sim = _FlybyRun(reverse=False, **options)
    else:
        path = folder / (case + ".log")
        sim = RTLRun(
            protected=True, flyby=True, executable=executable, snapshots=False,
            gate_log=path, upset=case == "retry", **options,
        )
    if case == "carry":
        stimulus(case, sim.ch)
    strike = case in ("dirRetry", "auto01", "retry")
    result = sim.execute_sequence(payload, strikes=(0,) if strike else ())
    c = sim.ch
    row = dict(
        case=case, timing=timing, program=program, bytes=len(payload),
        seed=options["seed"], p=options["p"], first_seed_z=strike,
        checks=[a["syndrome"] for a in sim.attempts],
        released=result["released"], rejected=result["rejected"],
        exhausted=result["exhausted"], rounds=c.terminal_tick if result["released"] else None,
        comparisons=c.t,
    )
    if executable is not None:
        spatial = sim.rtl["spatial"]
        row.update(stall_clocks=spatial["stall_clocks"], clocks_per_round=spatial["period"],
                   upset_tick=sim.rtl["control"]["upset_tick"])
    if not result["released"]:
        row["correct"] = False
        return row
    if case == "reuse":
        row["readout"] = result["readout"]["value"]
        row["correct"] = row["readout"] == options["input_label"]
    elif program == "handoff":
        # A Z0 Z4 frame discrepancy can cancel a parity-dependent phase.
        # Score the corrected operation and retain the raw frame for audits.
        row.update(residual=result["residual"], fidelity=float(result["fidelity"]))
        row["correct"] = abs(row["fidelity"] - 1) < 1e-10
    else:
        score = branch_score(sim, meter_bits=4 if program.startswith("direct") else 2)
        row.update(residual=result["residual"], max_entry_error=score["max_entry_error"])
        row["correct"] = row["max_entry_error"] < 1e-10
    record = dict(sim.record(), d=sim.d, timers=c.cal.timers, terminal=c.terminal_tick,
                  id=case, physical=[])
    ports = apertures(record, LENGTHS)
    row["port_starts"] = [p["join"] for p in ports]
    if executable is not None:
        row["descriptors"] = verify(path, record, sim.d, c.terminal_tick, full=False)
        # Audit all link rounds and a sample of station shots at full gate
        # resolution. The comparison above covers every descriptor.
        row["gate_frames"] = audit(folder, [record])["frames"]
    return row


def compare(timings, cases, rtl=False, *, seeds=None):
    for timing in timings:
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            exe = (compile_rtl(build=folder, protected=True, flyby=True, timing=timing)
                   if rtl else None)
            for case in cases:
                for seed in seeds if seeds is not None else (None,):
                    yield trial(case, timing, executable=exe, folder=folder, seed=seed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timing", choices=TIMINGS, nargs="+", default=TIMINGS)
    jobs = parser.add_mutually_exclusive_group()
    jobs.add_argument("--cases", choices=JOBS, nargs="+", default=JOBS)
    jobs.add_argument("--handoff-seeds", type=int, nargs="+",
                      help="repeat only the ordinary handoff at these noise seeds")
    parser.add_argument("--rtl", action="store_true")
    args = parser.parse_args()
    cases = ("pass",) if args.handoff_seeds else args.cases
    rows = list(compare(args.timing, cases, args.rtl, seeds=args.handoff_seeds))
    print(json.dumps(rows, indent=2))
    if any(not r["correct"] for r in rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
