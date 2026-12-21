"""Repeat Fig. 16 of Selub, Bhardwaj and Lake on a CPU.

    python -m php.walk_lake --threads 4 --resume

Independent NumPy sampling, authors' numerical update conventions.
The closing syndrome is perfect, but the authors draw data errors on
that last time slice too. 'wrong' and 'residual' are disjoint.
"""

import argparse
import json
from math import prod
from pathlib import Path
from statistics import NormalDist

import numpy as np

from .walk_stream_fast import decode

OUT = Path("build/lake")
SIZES = (7, 13, 19, 25, 31)
RATES = (0.011, 0.0115, 0.010, 0.012, 0.006, 0.014, 0.008, 0.003, 0.004, 0.005, 0.007, 0.009, 0.013)
SEED = 74291


def bits(rng, p, shape):
    """Independent Bernoulli draws via gaps between consecutive ones."""
    n = prod(shape)
    out = np.zeros(n, dtype=np.bool_)
    offset = -1
    while p and offset < n - 1:
        mean = p * (n - 1 - offset)
        gaps = rng.geometric(p, size=int(mean + 7 * mean**0.5 + 16))
        hits = gaps.cumsum() + offset
        out[hits[: hits.searchsorted(n)]] = True
        offset = int(hits[-1])
    return out.reshape(shape)


def differences(horizontal, vertical, readout):
    # By linearity, the difference of adjacent noiseless syndromes is
    # the boundary of the NEW errors in that round. A measurement flip
    # appears in two adjacent differences.
    phi = horizontal[:, :, :-1] ^ horizontal[:, :, 1:]
    phi[:, :, :, :-1] ^= vertical
    phi[:, :, :, 1:] ^= vertical
    phi[:, :-1] ^= readout
    phi[:, 1:] ^= readout
    truth = (horizontal[:, :, -1].sum(axis=(1, 2)) & 1).astype(bool)
    return phi, truth


def unrotated(d, p, seed, *, height=None, rounds=None):
    h = d if height is None else height
    r = d if rounds is None else rounds
    rng = np.random.default_rng(seed)

    def sample(n):
        return differences(
            bits(rng, p, (n, r + 1, d, h)),
            bits(rng, p, (n, r + 1, d - 1, h - 1)),
            bits(rng, p, (n, r, d - 1, h)),
        )

    return sample


def interval(f, n):
    """Two-sided Wilson 95% interval, including zero counts."""
    z = NormalDist().inv_cdf(0.975)
    mid = (f + 0.5 * z * z) / (n + z * z)
    half = z * (f * (1 - f / n) + z * z / 4) ** 0.5 / (n + z * z)
    return [max(0.0, mid - half) if f else 0.0, min(1.0, mid + half)]


def evaluate(sample, shots, threads, *, graph=None, k=None, batch=1024):
    hits = wrong = residual = mw = both = 0
    for i in range(0, shots, batch):
        n = min(batch, shots - i)
        phi, obs = sample(n)
        pred, flag = decode(phi, K=k, threads=threads)
        failed = pred != obs
        hits += int(np.count_nonzero(phi))
        wrong += int(np.count_nonzero(failed & ~flag))
        residual += int(np.count_nonzero(flag))
        if graph is not None:
            m = graph.decode_batch(phi.reshape(n, -1))[:, 0] != obs
            mw += int(m.sum())
            both += int(np.count_nonzero(m & (failed | flag)))
    total = wrong + residual
    row = dict(
        shots=shots,
        wrong=wrong,
        residual=residual,
        failed=total,
        rate=total / shots,
        ci=interval(total, shots),
        hits=hits,
        density=hits / (shots * prod(phi.shape[1:])),
    )
    if graph is not None:
        row.update(matching=mw, both=both, matching_ci=interval(mw, shots))
    return row


def run(d, p, n, threads):
    seed = SEED + 100000 * d + round(p * 1_000_000)
    return dict(
        d=d, p=p, seed=seed, K=5 if d <= 25 else 6, **evaluate(unrotated(d, p, seed), n, threads)
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--shots", type=int, default=100000)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--save", type=Path, default=Path("docs/walk-lake.json"))
    a = parser.parse_args()
    if a.shots < 1:
        parser.error("positive shots required")
    OUT.mkdir(exist_ok=True, parents=True)
    rows = []
    for p in RATES:
        for d in SIZES:
            file = OUT / f"memory-{d}-{p}-{a.shots}.json"
            if a.resume and file.exists():
                row = json.loads(file.read_text())
            else:
                row = run(d, p, a.shots, a.threads)
                print(d, p, row["failed"], row["residual"], flush=True)
                file.write_text(json.dumps(row, indent=2) + "\n")
            rows.append(row)
    a.save.write_text(json.dumps(sorted(rows, key=lambda r: (r["d"], r["p"])), indent=2) + "\n")


if __name__ == "__main__":
    main()
