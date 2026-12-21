"""Regenerate the offline decoder comparison. Requires the walk packages and Icarus.

Run from the root with python -m php.walk_noise_sweep. Use --resume to keep
completed samples. Regenerating the entire set can take many minutes.
"""

import argparse
import json
from pathlib import Path
from shutil import copyfile

from .walk_graph import ComponentMachine, GraphMachine, GuardedMachine, WalkingMachine
from .walk_noisy import Machine, attempt
from .walk_processor import run
from .walk_seed_ca import benchmark


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--samples-only", action="store_true", help="skip hardware jobs")
    args = parser.parse_args()
    root = Path("build/noisy")
    root.mkdir(parents=True, exist_ok=True)
    compiled = set()

    def save(path, obj):
        path.write_text(json.dumps(obj, indent=2) + "\n")

    def job(tag, cls, d, p=0.0001, count=1000, seed=420, rtl=False, fast=8):
        print(tag, flush=True)
        path = root / (tag + ".json")
        if args.resume and path.is_file():
            report = json.loads(path.read_text())
            if (
                report["d"],
                report["p"],
                report["shots"],
                seed if tag == "graph3-reject" else report["seed"],
                report.get("decoder", "matching"),
            ) != (d, p, count, seed, cls.decoder_name):
                raise ValueError("incompatible saved job " + tag)
        else:
            engine = cls(d, p, p / 10, seed, raw=True)
            if isinstance(engine, GuardedMachine):
                engine.check = True
            if tag == "graph3-reject":
                # Pick a rejected replay for the UI. The random streams
                # continue across batches. This is never a rate estimate.
                for i in range(25):
                    report = attempt(engine, count, seed + i, 0.001, capture=True)
                    if not report["first"]["accepted"]:
                        break
                else:
                    raise ValueError("no rejected trace found")
            else:
                report = attempt(engine, count, seed, 0.001, capture=True)
            save(path, report)
        if rtl and not args.samples_only:
            target = Path("build/walk-rtl") / ("branch" if tag == "branch" else f"job{d}")
            out = run(report, target, fast=fast, reuse=target in compiled)
            compiled.add(target)
            copyfile(target / "signals.vcd", root / (tag + ".vcd"))
            save(root / (tag + "-rtl.json"), out)

    for p, suffix in [(0.0001, "ca"), (0.001, "stress")]:
        path = Path(f"docs/walk-seed-{suffix}.json")
        if not (args.resume and path.is_file()):
            save(path, [benchmark(d, 100000, p, p / 10) for d in (3, 5, 7)])
        for d in (3, 5, 7):
            tag = f"d{d}" if d < 7 and p < 0.001 else f"d{d}-p{p:g}"
            job(tag, Machine, d, p, count=500 if d == 7 else 1000)
        job("split5" + f"{p:g}"[1:], ComponentMachine, 5, p)
    job("guard5-stress", GuardedMachine, 5, 0.001)
    job("walking5-stress", WalkingMachine, 5, 0.001)
    job("branch", WalkingMachine, 3, 0.001, count=1, seed=432, rtl=True, fast=12)
    job("graph3-reject", GraphMachine, 3, count=8, seed=718, rtl=True)
    for d in (3, 5):
        for prefix, cls in (
            ("graph", GraphMachine),
            ("guard", GuardedMachine),
            ("walking", WalkingMachine),
        ):
            job(prefix + str(d), cls, d, rtl=True)


if __name__ == "__main__":
    main()
