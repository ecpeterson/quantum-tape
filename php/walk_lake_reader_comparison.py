"""Replay the same noisy destructive Y records through both station solvers.

Run `python -m php.walk_lake_reader_comparison` to verify archived counts.
Use --resample to draw new batches. Stim streams can depend on SIMD width.
"""

import argparse
import base64
import json
from pathlib import Path
import zlib

import numpy as np
import stim

from .walk_lake_bounded_join import bounded_enabled, bounded_matching
from .walk_lake_source_certificate import decode_checked
from .walk_lake_sources import _matching
from .walk_lake_y_read import readout

SAVED = Path(__file__).resolve().parents[1] / "docs" / "walk-lake-reader-comparison.json"


def sample(reader, p, shots, seed):
    """Return one row of flips per shot, with the same noise as YRead.flips."""
    sim = stim.FlipSimulator(
        batch_size=shots, disable_stabilizer_randomization=True, seed=seed
    )
    sim.do(reader.noisy(p))
    return sim.get_measurement_flips().T


def compare(reader, p, flips):
    """Score relative signs and open checks before any walking correction."""
    if bounded_enabled.get():
        raise ValueError("comparison must start in the default weighted profile")
    if flips.ndim != 2 or flips.shape[1] != reader.body.num_measurements:
        raise ValueError("expected one complete measurement record per shot")

    def parity(rows):
        return np.stack(
            [np.bitwise_xor.reduce(flips[:, row], axis=1) for row in rows], axis=1
        )

    # These are *changes* from an ideal record, so signed offsets cancel.
    # Only the internal columns are available to either solver.
    internal = parity(reader.detectors).astype(np.uint8)
    raw = parity((reader.sign, *reader.checks.values()))
    graph = _matching(reader.d, "Y", p, p / 10)

    def residuals():
        corrections = decode_checked(graph, internal)
        # Both logical Pauli components anticommute with a Y measurement.
        corrections[:, 1] ^= corrections[:, 0]
        return raw ^ corrections[:, 1:]

    def counts(bits):
        sign = bits[:, 0].astype(bool)
        face = np.any(bits[:, 1:], axis=1)
        return {
            "residual_y": int(sign.sum()),
            "nonempty_face": int(face.sum()),
            "clear_face_y": int((sign & ~face).sum()),
        }

    weighted = residuals()
    with bounded_matching():
        bounded = residuals()
    # Raw bits cancel pairwise, giving disagreements in the returned
    # correction even when both solvers leave a nonempty face.
    diff = weighted != bounded
    return {
        "weighted": counts(weighted),
        "bounded": counts(bounded),
        "disagreements": {
            "y": int(diff[:, 0].sum()),
            "face": int(diff[:, 1:].any(axis=1).sum()),
            "either": int(diff.any(axis=1).sum()),
        },
    }


def capture():
    reader = readout(7)
    shots = 8192
    batches = []
    for p, seed in ((2e-6, 2901), (6e-4, 2902)):
        flips = sample(reader, p, shots, seed)
        packed = np.packbits(flips, axis=1, bitorder="little").tobytes()
        batches.append(
            {
                "p": p,
                "seed": seed,
                "counts": compare(reader, p, flips),
                "flips": base64.b64encode(zlib.compress(packed, 9)).decode(),
            }
        )
    return {
        "d": reader.d,
        "shots": shots,
        "measurements": reader.body.num_measurements,
        "stim": stim.__version__,
        "batches": batches,
    }


def records(archive, batch):
    packed = zlib.decompress(base64.b64decode(batch["flips"], validate=True))
    n = archive["measurements"]
    rows = np.frombuffer(packed, dtype=np.uint8).reshape(archive["shots"], (n + 7) // 8)
    return np.unpackbits(rows, axis=1, count=n, bitorder="little")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resample", action="store_true")
    parser.add_argument("--output", type=Path, help="write a resampled archive")
    args = parser.parse_args()
    if args.output and not args.resample:
        parser.error("--output requires --resample")
    archive = capture() if args.resample else json.loads(SAVED.read_text())
    reader = readout(archive["d"])
    print(f"d={reader.d}, {archive['shots']} records per batch")
    for batch in archive["batches"]:
        p = batch["p"]
        counts = compare(reader, p, records(archive, batch))
        print(f"p={p}", json.dumps(counts))
        if counts != batch["counts"]:
            raise ValueError(f"station results changed at p={p}")
    if args.output:
        args.output.write_text(json.dumps(archive, indent=2) + "\n")


if __name__ == "__main__":
    main()
