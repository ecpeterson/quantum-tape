"""Capture sparse physical syndromes of the original noisy rolling runs."""

import argparse
import json
from pathlib import Path

import numpy as np

from .walk_dual import DualMachine
from .walk_noisy import attempt


def words(bits):
    return bits.astype(np.uint16) @ (1 << np.arange(bits.shape[1], dtype=np.uint16))


def record(path, d, shots, seed, p=0.001):
    """Retain identical input for blinded per-prefix decoder comparisons."""
    path.mkdir(parents=True, exist_ok=True)
    calls = []

    class Capture(DualMachine):
        def decode_rows(self, key, following, events, out, ids):
            rows, cols = events.nonzero()
            if events.shape[1] >= 65536:
                raise ValueError("too many detectors")
            calls.append(
                (
                    key,
                    following,
                    out,
                    ids,
                    events.shape[1],
                    np.bincount(rows, minlength=len(ids)),
                    cols.astype(np.uint16),
                )
            )
            return super().decode_rows(key, following, events, out, ids)

    def observe(lap, op, raw, predicted, truth, state):
        data = dict(
            op=op,
            raw=words(raw),
            pred=words(predicted),
            truth=words(truth),
            x=state.x,
            z=state.z,
            true_x=state._true_x,
            true_z=state._true_z,
            wrong=state.wrong_s,
            need=state.need_s,
            checks=state.checks,
            fidelity=state.fidelity,
        )
        data["blocks"] = json.dumps(
            [(key, following, out, n) for key, following, out, ids, n, counts, cols in calls]
        )
        for i, (_, _, _, ids, _, counts, cols) in enumerate(calls):
            data[f"ids{i}"] = ids
            data[f"counts{i}"] = counts
            data[f"cols{i}"] = cols
        np.savez(path / f"{lap}.npz", **data)
        calls.clear()

    result = attempt(Capture(d, p, p / 10, seed), shots, seed, raw_p=0.001, observe=observe)
    (path / "report.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def blocks(data):
    for i, (key, following, out, n) in enumerate(json.loads(str(data["blocks"]))):
        ids = data[f"ids{i}"]
        events = np.zeros((len(ids), n), dtype=np.uint8)
        events[np.repeat(np.arange(len(ids)), data[f"counts{i}"]), data[f"cols{i}"]] = 1
        yield tuple(key), tuple(following) if following else None, out, ids, events


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("-d", type=int, choices=(5, 7), default=7)
    args = parser.parse_args()
    print(record(args.directory, args.d, 500 if args.d == 7 else 1000, 15001 + args.d * 100))
