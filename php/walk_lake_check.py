"""Compare the packed CA with the pinned authors' numerical decoder.

    python -m php.walk_lake_check /path/to/surface_ca.py --save docs/walk-lake-check.json

Requires jax in addition to the regular walk dependencies. The SHA256
selects the exact version used. Only this validation step needs JAX.
"""

import argparse
import importlib.util
import json
import sys
from hashlib import sha256
from pathlib import Path

import numpy as np

from .walk_stream_fast import decode

SOURCE = "https://github.com/a7b/local-decoders/blob/64b3ce2bf2948cf29b0b5214dd3150bcaa229614/phenomenological/surface_ca.py"
SHA = "dadb33a4d9038bab5efbcfb0dc69d38b0578481cdeb7389138e2263137c49402"
CACHE = Path("build/lake")


def original(path):
    if sha256(path.read_bytes()).hexdigest() != SHA:
        raise ValueError("Wrong source version for the validation")
    spec = importlib.util.spec_from_file_location("surface_ca", path)
    oracle = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = oracle
    spec.loader.exec_module(oracle)
    return oracle


def validate(oracle, resume=False):
    summary = dict(source=SOURCE, source_sha256=SHA, jax=oracle.jax.__version__, rows=[])
    CACHE.mkdir(exist_ok=True, parents=True)
    for d, shots, horizon in (
        (7, 128, None),
        (7, 128, 0),
        (13, 64, None),
        (19, 16, None),
        (25, 8, None),
        (31, 8, None),
        (31, 8, 11),
    ):
        k = oracle.K_for_L(d)
        cutoff = oracle.cleanout_steps(d, k) if horizon is None else horizon
        path = CACHE / f"ref-{d}-{shots}-{cutoff}.npz"
        if resume and path.exists():
            a = np.load(path)
            phi, pred, flags, obs = (a[key] for key in ("phi", "pred", "flags", "obs"))
        else:
            phi, obs = oracle.sample_phenom(oracle.jax.random.PRNGKey(120 + d), d, d, 0.014, shots)
            phi, obs = np.asarray(phi).copy(), np.asarray(obs)
            # Use half the lanes for non-physical streams exercising the
            # direction tie-break and late promotions, including the back wall.
            rng = np.random.default_rng(d)
            phi[shots // 2 :] = rng.random(phi[shots // 2 :].shape) < 0.11
            phi[-1] = False
            phi[-1, 2, (d - 1) // 2, 1] = True
            ref = oracle.run_states(phi, K=k, cleanout=cutoff)
            pred, flags = np.asarray(ref.pred_flip), ~np.asarray(ref.terminated)
            np.savez_compressed(path, phi=phi, pred=pred, flags=flags, obs=obs)
        actual, pending = decode(phi, k, cutoff, threads=2)
        row = dict(
            d=d,
            K=k,
            shots=shots,
            cutoff=cutoff,
            physical=shots // 2,
            predicted=int(pred.sum()),
            residual=int(flags.sum()),
            mismatched_signs=int((pred != actual).sum()),
            mismatched_flags=int((flags != pending).sum()),
        )
        print(row, flush=True)
        summary["rows"].append(row)
    if any(r["mismatched_signs"] or r["mismatched_flags"] for r in summary["rows"]):
        raise AssertionError("native and reference outputs differ")
    return summary


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("oracle", type=Path)
    a.add_argument("--resume", action="store_true")
    a.add_argument("--save", type=Path)
    a.add_argument("--smoke", action="store_true", help="also run the upstream Monte Carlo driver")
    args = a.parse_args()
    oracle = original(args.oracle)
    report = validate(oracle, args.resume)
    if args.smoke:
        path = CACHE / "smoke.npz"
        if not (args.resume and path.exists()):
            oracle.run_monte_carlo([7, 13], [0.006, 0.011, 0.014], 256, filename=str(path))
        with np.load(path) as record:
            report["upstream_monte_carlo"] = {k: v.tolist() for k, v in record.items()}
    if args.save:
        args.save.write_text(json.dumps(report, indent=2) + "\n")
