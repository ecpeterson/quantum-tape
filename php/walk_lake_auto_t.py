"""Run a measurement-controlled T and a separate interference and reuse check."""

import argparse
import json
from functools import partial
from pathlib import Path

import numpy as np

from .walk_lake_pair import Run
from .walk_lake_gallery import interference
from .walk_lake_program import compile_auto_t, pack_sequence

ROOT = Path(__file__).resolve().parents[1]
SAVED = ROOT / "docs" / "walk-lake-auto-t.json"
# Exercise the four (T read, Y read) outcomes of this specific fixture.
BRANCH_SEEDS = (1, 3, 4, 6)


def encode(images):
    return pack_sequence(im.to_bytes() for im in images)


def branch_score(sim, *, meter_bits=2, inverse=False):
    """Compare the realized Kraus operator on the whole clean-scratch subspace.

    All eight columns use one phase, and all 32 rows (even dirty outputs)
    enter the error. Keep the probability of this meter record in the target.
    """
    op = sim.evolution.corrected_operator()[:, :8]
    target = np.eye(32, 8, dtype=complex) / np.sqrt(1 << meter_bits)
    target[:, 4:] *= np.exp((-1j if inverse else 1j) * np.pi / 4)
    overlap = np.vdot(target, op)
    phase = overlap / abs(overlap) if overlap else 1
    return {
        "max_entry_error": float(np.max(np.abs(op - phase * target))),
        "min_probability": float(np.min(np.sum(abs(op) ** 2, axis=0))),
        "max_probability": float(np.max(np.sum(abs(op) ** 2, axis=0))),
    }


def _experiment(images, *, seed, p, strikes, echo, run_cls, meter_bits=2):
    wire = encode(images)
    sim = run_cls(p=p, seed=seed, input_label=5 if echo else 0)
    r = sim.execute_sequence(wire, strikes=strikes)
    report = {
        "seed": seed,
        "p": p,
        "d": sim.d,
        "input_label": sim.input_label,
        "seed_strikes": list(strikes),
        "wire": wire.hex(),
        "bytes": len(wire),
        "checks": [a["syndrome"] for a in sim.attempts],
        "released": r["released"],
        "rejected": r["rejected"],
        "exhausted": r["exhausted"],
        "decisions": [d for d in sim.decisions if d["kind"] not in ("T", "H")],
        "ticks": r["ticks"],
        "terminal_tick": r["terminal_tick"],
        "hits": r["hits"],
        "faults": r["faults"],
        "blocks": len(sim.steps),
        "sources": len(sim.ch.sources),
        "requests": [
            {
                "listing": images[j].listing(),
                "start": req["start"],
                "stop": req["stop"],
                "status": req["status"],
                "mid": req.get("mid"),
            }
            for j, req in enumerate(sim.requests)
        ],
    }
    if hasattr(sim, "rtl"):
        report["rtl"] = sim.rtl
    if r["released"]:
        report.update(mid=r["mid"], branch_probability=r["branch_probability"])
        if echo:
            report.update(readout=r["readout"], expected=sim.input_label)
        else:
            report.update(
                score=branch_score(sim, meter_bits=meter_bits),
                residual=r["residual"],
                known=r["known_frame"],
            )
    return report, sim


def experiment(*, seed=1, p=2e-6, echo=False, run_cls=Run):
    images = interference() if echo else compile_auto_t(2)
    strikes = ((1,) if echo else (0,)) if seed == 1 else ()
    return _experiment(
        images, seed=seed, p=p, echo=echo, strikes=strikes, run_cls=run_cls
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--protected", action="store_true", help="compile and run protected spatial RTL"
    )
    parser.add_argument(
        "--write", action="store_true", help="refresh the protected recordings"
    )
    parser.add_argument(
        "--output", type=Path, help="directory for the two binary programs"
    )
    args = parser.parse_args()
    if args.write and not args.protected:
        parser.error("--write requires --protected")
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        for name, job in (("auto-t", compile_auto_t(2)), ("reuse", interference())):
            (args.output / (name + ".lake")).write_bytes(encode(job))
    make = Run
    if args.protected:
        from .walk_lake_rtl import RTLRun, compile_rtl

        exe = compile_rtl(protected=True, build=ROOT / "build/lake-auto-t")
        make = partial(RTLRun, protected=True, executable=exe)
    records = {
        "branches": [experiment(seed=s, run_cls=make)[0] for s in BRANCH_SEEDS],
        "reuse": experiment(echo=True, run_cls=make)[0],
    }
    encoded = json.dumps(records, indent=2)
    if args.write:
        SAVED.write_text(encoded + "\n")
    print(encoded)


if __name__ == "__main__":
    main()
