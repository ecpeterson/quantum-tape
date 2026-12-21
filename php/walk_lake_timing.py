"""Clock sensitivity and extra cleanout on identical decoder input records.

No noisy interval is added. This measures the decoder on a closed memory.
"""

import argparse
import json
from pathlib import Path

import numpy as np

from .walk_lake import unrotated
from .walk_lake_path import physical
from .walk_stream_fast import decode


def compare(row, threads):
    d, p, stage, seed = (row[k] for k in ("d", "p", "stage", "seed"))
    if stage in ("narrow", "square"):
        sample = unrotated(d, p, seed, height=d if stage == "square" else (d + 1) // 2)
    else:
        sample = physical(d, p, stage).sampler(seed)
    budget = (1 << row["K"]) - 2 + 30 * d
    # Prepend 0..9 empty steps with an empty initial state. This changes
    # the position of the first drift within the record and nothing else.
    phases = 1 if stage == "lap" else 10
    wrong = np.zeros(phases, dtype=int)
    residual = np.zeros_like(wrong)
    lost = np.zeros_like(wrong)
    gained = np.zeros_like(wrong)
    late_wrong = late_good = 0
    nshots = row["shots"]
    for start in range(0, nshots, 1024):
        phi, obs = sample(min(1024, nshots - start))
        data = np.zeros((len(obs), phi.shape[1] + phases - 1, *phi.shape[2:]), dtype=bool)
        data[:, phases - 1 :] = phi
        for i in range(phases):
            guess, flag = decode(data[:, phases - 1 - i :], threads=threads)
            wrong[i] += int(((guess != obs) & ~flag).sum())
            residual[i] += int(flag.sum())
            failed = flag | (guess != obs)
            if not i:
                base = failed
                if flag.any():
                    more, pending = decode(phi[flag], cleanout=4 * budget, threads=threads)
                    late_wrong += int(((more != obs[flag]) & ~pending).sum())
                    late_good += int(((more == obs[flag]) & ~pending).sum())
            lost[i] += int((~base & failed).sum())
            gained[i] += int((base & ~failed).sum())
    if (wrong[0], residual[0]) != (row["wrong"], row["residual"]):
        raise AssertionError("lost sample alignment")
    return dict(
        d=d,
        p=p,
        stage=stage,
        shots=nshots,
        seed=seed,
        rounds=row["rounds"],
        cleanout=budget,
        wrong=wrong.tolist(),
        residual=residual.tolist(),
        failed=(wrong + residual).tolist(),
        lost=lost.tolist(),
        gained=gained.tolist(),
        extended=4 * budget,
        newly_wrong=late_wrong,
        newly_correct=late_good,
    )


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--threads", type=int, default=2)
    a.add_argument("--source", type=Path, default=Path("docs/walk-lake-path.json"))
    a.add_argument("--save", type=Path, default=Path("docs/walk-lake-timing.json"))
    args = a.parse_args()
    results = []
    for row in json.loads(args.source.read_text()):
        if row["stage"] not in ("square", "narrow", "rotated", "idle", "lap"):
            continue
        if (row["d"], row["p"]) not in ((7, 0.001), (7, 0.003), (13, 0.003)):
            continue
        timed = compare(row, args.threads)
        print(
            timed["d"],
            timed["p"],
            timed["stage"],
            timed["failed"],
            timed["newly_correct"],
            timed["newly_wrong"],
            flush=True,
        )
        results.append(timed)
    args.save.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
