"""A live Toffoli, including H before and after seven parity phases and a retry."""

import argparse
import json
from functools import partial
from pathlib import Path

import numpy as np

from .walk_lake_pair import Run
from .walk_lake_program import Readout, compile_toffoli, pack_sequence

ROOT = Path(__file__).resolve().parents[1]
SAVED = ROOT / "docs" / "walk-lake-universal.json"
MEASURED = ROOT / "docs" / "walk-lake-toffoli-readout.json"


def toffoli_matrix(a, b, target):
    """Independent specification in D0-first bit numbering."""
    matrix = np.zeros((32, 32))
    for x in range(32):
        y = x ^ (1 << target) if x >> a & x >> b & 1 else x
        matrix[y, x] = 1
    return matrix


def experiment(*, p=2e-6, seed=1, run_cls=Run, measure=False):
    images = compile_toffoli(0, 1, 2)
    if measure:
        images += (Readout(),)
    wire = pack_sequence(im.to_bytes() for im in images)
    sim = run_cls(p=p, seed=seed, input_label=19 if measure else 0)
    # The second T batch is in request 2 after the leading H request.
    result = sim.execute_sequence(wire, strikes=(2,))
    report = {
        "wire": wire.hex(),
        "bytes": len(wire),
        "seed_strike_request": 2,
        "blocks": len(sim.steps),
        "sources": len(sim.ch.sources),
        "decisions": [d for d in sim.decisions if d["kind"] in ("H", "DOCK", "READ")],
        "result": result,
    }
    if hasattr(sim, "rtl"):
        report["rtl"] = sim.rtl
    if result["released"]:
        target = toffoli_matrix(0, 1, 2)
        # Compare all columns with one phase for the entire matrix. Independent
        # column phases would miss errors on superpositions of basis inputs.
        np.testing.assert_allclose(sim.evolution.operator, target, atol=1e-12, rtol=0)
        if measure:
            report["expected_bits"] = int(target[:, sim.input_label].argmax())
            return report, sim
        op = sim.evolution.corrected_operator()
        overlap = np.vdot(target, op) / 32
        phase = overlap / abs(overlap) if overlap else 1
        report["worst_entry_error"] = float(np.max(np.abs(op - phase * target)))
        np.testing.assert_allclose(
            result["fidelity"], abs(overlap) ** 2, atol=1e-12, rtol=0
        )
    return report, sim


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--measure",
        action="store_true",
        help="measure all data wires in Z on input 10011",
    )
    parser.add_argument(
        "--protected", action="store_true", help="use protected spatial RTL"
    )
    parser.add_argument(
        "--write", action="store_true", help="refresh the protected experiment"
    )
    parser.add_argument("--output", type=Path, help="write the binary program")
    args = parser.parse_args()
    if args.write and not args.protected:
        parser.error("--write requires --protected")
    make = Run
    if args.protected:
        from .walk_lake_rtl import RTLRun, compile_rtl

        exe = compile_rtl(protected=True, build=ROOT / "build" / "lake-universal")
        make = partial(RTLRun, executable=exe, protected=True)
    report, _ = experiment(run_cls=make, measure=args.measure)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(bytes.fromhex(report["wire"]))
    encoded = json.dumps(report, indent=2)
    if args.write:
        (MEASURED if args.measure else SAVED).write_text(encoded + "\n")
    print(encoded)


if __name__ == "__main__":
    main()
