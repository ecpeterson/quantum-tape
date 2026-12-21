"""Pair alternative controllers by shot, instruction and sampled gate branch.

Draw the complete population for each possible template on *every* lap.
Indexing a chosen branch by its stable shot ID means a changed S count
cannot shift the noise for subsequent jobs or for unrelated shots.
"""

import argparse
import json
from collections import Counter

import numpy as np

from .walk_dual import DualMachine
from .walk_noisy import PARK, Chunk, Machine, attempt
from .walk_program import sequence
from .walk_reconsider import Reconsider


def alternatives():
    for req in sequence("1", 1):
        if req.name == "FIX":
            yield (("S", False, ""), ("DUMP", False, ""))
        elif req.name == "EXIT":
            yield (("ACCEPT", False, ""), ("REJECT", False, ""))
        else:
            yield ((req.name, req.source, req.wait_for),)
    yield (PARK,)


def run(d, engine, shots, seed, p, **settings):
    class Paired(engine):
        def draw(self, key, rows, incoming):
            if key not in self.current:
                keys = next(self.program)
                self.current = {k: Machine.draw(self, k, np.arange(shots), None) for k in keys}
            c = self.current.pop(key)
            return Chunk(key, rows, c.events[rows], c.errors[rows], c.packet[rows])

    machine = Paired(d, p, p / 10, seed, **settings)
    machine.program = iter(alternatives())
    machine.current = {}
    branch = []

    def observe(lap, op, raw, pred, truth, state):
        if op == "T":
            branch.append(state.need_s.copy())
        if op == "PARK":
            branch.append(state.checks == 0)
            branch.append(state.fidelity.copy())

    report = attempt(machine, shots, seed, 0.001, observe=observe)
    if len(branch) != 17:
        raise ValueError("missing choices")
    return report, np.stack(branch[:16]), branch[-1]


def report(d=7, shots=500, seed=30717, p=0.001, **local):
    summary = {}
    history = {}
    for engine in [Reconsider, Machine, DualMachine]:
        row, path, fidelity = run(
            d, engine, shots, seed, p, **(local if engine is Reconsider else {})
        )
        summary[engine.decoder_name] = row
        history[engine.decoder_name] = (path, fidelity)
    comparison = {}
    for a, b in [("dual", "matching"), ("reconsider", "matching"), ("dual", "reconsider")]:
        x, fa = history[a]
        y, fb = history[b]
        diff = x != y
        first = np.where(diff.any(axis=0), diff.argmax(axis=0) + 1, 0)
        comparison[f"{a}_to_{b}"] = dict(
            first_choice=dict(sorted(Counter(first.tolist()).items())),
            identical_choices=int((first == 0).sum()),
            both_perfect=int(((fa == 1) & (fb == 1)).sum()),
            gained=int(((fa != 1) & (fb == 1)).sum()),
            lost=int(((fa == 1) & (fb != 1)).sum()),
        )
    return dict(
        scope="Counterfactual circuit samples fixed per shot, lap and template, with shared seed Z and Born uniforms. First differing physical action 1..15 is a T visit, 16 is release, 0 means none. Each job follows its own decisions.",
        runs=summary,
        paired=comparison,
    )


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--shots", type=int, default=500)
    arg.add_argument("--seed", type=int, default=30717)
    arg.add_argument(
        "--compare", action="store_true", help="include the original and matching baselines"
    )
    arg.add_argument("--steps", type=int, help="re-run only the local rule with this message count")
    arg.add_argument("--six", action="store_true", help="enumerate groups up to six")
    arg.add_argument("--bounded", action="store_true", help="compress edge weights into 160..212")
    args = arg.parse_args()
    settings = {} if args.steps is None else {"steps": args.steps}
    if args.bounded:
        settings["weighted"] = "bounded"
    if args.six:
        settings["six"] = True
    if settings and not args.compare:
        result = run(7, Reconsider, args.shots, args.seed, 0.001, **settings)[0]
    else:
        result = report(shots=args.shots, seed=args.seed, **settings)
    print(json.dumps(result, indent=2))
