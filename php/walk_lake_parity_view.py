"""Benchmark both T circuits and sources and archive two protected replays."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

from .walk_lake_auto_view import _capture, _checked, _run
from .walk_lake_view import CHUNK, ROOT, serialize

SAVED = ROOT / "docs" / "walk-lake-parity-traces.json"
REFERENCE = ROOT / "docs" / "walk-lake-parity.json"

# The four seeds cover both basis and Z branches of each program. Seed 1
# includes a deliberate first-attempt rejection only on the factory route.
CASES = {
    "raw": (13, 1, 3, 9),
    "distilled": (1, 2, 3, 7),
    "raw_cx": (1, 2, 3, 5),
    "distilled_cx": (1, 3, 4, 6),
}


DIRECT_CASES = {"raw_direct": (29, 2, 4, 16), "distilled_direct": (1, 3, 4, 9)}
DIRECT_SAVED = SAVED.with_name("walk-lake-direct-traces.json")
DIRECT_REFERENCE = REFERENCE.with_name("walk-lake-direct.json")


def experiment(*, name, seed, p, echo, run_cls):
    from .walk_lake_auto_t import _experiment
    from .walk_lake_program import Measure, compile_auto_t, compile_parity_t

    raw = name.startswith("raw")
    cx = name.endswith("_cx")
    direct = name.endswith("_direct")
    if cx:
        images = compile_auto_t()
        if raw:
            images = (Measure(4, reset="T", dest=3), *images[1:])
    else:
        images = compile_parity_t(raw=raw, direct=direct)
    report, sim = _experiment(
        images,
        seed=seed,
        p=p,
        echo=echo,
        strikes=(0,) if not raw and seed == 1 else (),
        run_cls=run_cls,
        meter_bits=2 if cx else 4 if direct else 6,
    )
    if not report["released"] or report["score"]["max_entry_error"] > 1e-10:
        raise ValueError(f"unexpected output for {name} seed {seed}")
    lap = 7 * (2 * sim.d + 2)
    total = report["terminal_tick"]
    tail = total - sim.requests[1]["start"]
    if total % lap or tail % lap:
        raise ValueError("unexpected fractional lap")
    report.update(
        circuit="cx" if cx else "parity",
        raw=raw,
        inverse=False,
        laps=total // lap,
        tail_laps=tail // lap,
    )
    if direct:
        report["direct"] = True
    return report, sim


def _bench(case, *, exe):
    from .walk_lake_rtl import RTLRun

    name, seed = case
    cls = partial(RTLRun, protected=True, executable=exe)
    report, _ = experiment(name=name, seed=seed, p=2e-6, echo=False, run_cls=cls)
    print(name, seed, report["mid"], report["laps"], report["tail_laps"], flush=True)
    return report


def _pack(tape, sim, report):
    record = _capture(tape, sim, report)
    basis, parity = (d for d in record["decisions"] if d["kind"] in ("BASIS", "PARITY"))
    (step,) = (s for s in sim.steps if s["right"] in ("PAR0", "PAR1", "DIR0", "DIR1"))
    meters = [
        (layer["start"] + sim.ch.h, layer["stop"], sign)
        for layer in step["layers"]
        if layer["ops"][0][0] != "prep"
        for sign in layer["signs"]
    ]
    for d, group in ((basis, meters[:2]), (parity, meters[2:])):
        if len(group) != len(d["meters"]) or group[-1][1] > d["t"]:
            raise ValueError("misaligned meter record")
        samples, latches, signs = zip(*group, strict=True)
        d.update(samples=samples, latches=latches, signs=signs)
    raw = report["raw"]
    record.update(
        id="parRaw" if raw else "parRetry",
        title="Parity T · " + ("raw seed" if raw else "factory retry"),
        focus=basis["t"],
        note=(
            "An X sign on D4 changes the V4 read from Z to X."
            if raw
            else "After a rejected batch, the incoming frame selects a Z read on V4."
        ),
    )
    if report.get("direct"):
        # The last walking boundary is when D4 parks, not when MY is
        # available. Its sign cannot be observed until a pitch later.
        if basis["value"]:
            (reader,) = record["readers"]
            if reader["t"] != parity["samples"][1]:
                raise ValueError("bad reader start")
            parity["samples"] = list(parity["samples"])
            parity["samples"][1] += reader["rounds"]
        record.update(
            id="dirRaw" if raw else "dirRetry",
            title="Direct X/Y · " + ("raw seed" if raw else "factory retry"),
            focus=parity["samples"][0],
            note="D3 retires in X as D4 stops for the Y read. The reader needs one pitch of space behind D4.",
        )
    return tape.pack(record)


def _replay(case, *, exes, build):
    name, ref = case
    return _run(
        ref,
        exes=exes,
        build=build,
        experiment=partial(experiment, name=name),
        pack=_pack,
    )


def record(jobs, *, direct=False):
    from .walk_lake_rtl import compile_rtl

    cases = DIRECT_CASES if direct else CASES
    reference, saved = (
        (DIRECT_REFERENCE, DIRECT_SAVED) if direct else (REFERENCE, SAVED)
    )
    with TemporaryDirectory() as tmp, ProcessPoolExecutor(max_workers=jobs) as pool:
        build = Path(tmp)
        protected = compile_rtl(protected=True, build=build)
        futures = {
            name: [pool.submit(_bench, (name, seed), exe=protected) for seed in seeds]
            for name, seeds in cases.items()
        }
        exes = [protected, compile_rtl(protected=False, build=build)]
        shots = {
            name: pool.submit(
                _replay,
                (name, json.loads(serialize(futures[name][0].result()))),
                exes=exes,
                build=build,
            )
            for name in cases
            if not name.endswith("_cx")
        }
        reports = {
            name: [f.result() for f in values] for name, values in futures.items()
        }
        for name, group in reports.items():
            if {report["mid"] & 3 for report in group} != set(range(4)):
                raise ValueError(f"missing outcome in {name}")
        reference.write_text(json.dumps(reports, indent=2) + "\n")
        runs = [shot.result() for shot in shots.values()]
    saved.write_text(serialize({"chunk": CHUNK, "runs": runs}) + "\n")


def direct_recordings():
    cases = json.loads(DIRECT_REFERENCE.read_text())
    return _checked(
        json.loads(DIRECT_SAVED.read_text()), [cases[name][0] for name in DIRECT_CASES]
    )


def recordings():
    cases = json.loads(REFERENCE.read_text())
    return _checked(
        json.loads(SAVED.read_text()), [cases[name][0] for name in ("raw", "distilled")]
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--direct", action="store_true")
    args = parser.parse_args()
    record(args.jobs, direct=args.direct)
