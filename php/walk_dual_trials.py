"""Fixed-budget comparisons on the full adaptive, noisy resident program."""

import argparse
import json
from pathlib import Path

from .walk_dual import DualMachine
from .walk_noisy import Machine, attempt


def run(d, decoder, shots, index):
    p = (0.0001, 0.001)[index]
    seed = 15000 + d * 100 + index
    engine = decoder(d, p, p / 10, seed)
    summary = attempt(engine, shots, seed, raw_p=0.001)
    if isinstance(engine, DualMachine):
        stats = summary["resources"]
        if (
            engine.live
            or stats["hits"] != summary["events"]
            or stats.get("promotions", 0)
            != stats.get("wave_exits", 0) + 2 * stats.get("wave_pairs", 0)
        ):
            raise ValueError("detector or promotion accounting mismatch")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--d", type=int, choices=(3, 5, 7), nargs="+", default=[3, 5, 7])
    parser.add_argument("--read", type=Path, help="aggregate existing individual trial results")
    args = parser.parse_args()
    trials = []
    for d in args.d:
        for decoder in (DualMachine, Machine):
            for ix in range(2):
                n = 1000 if d != 7 else 500
                if args.read:
                    filename = f"{decoder.decoder_name}-d{d}-p{ix}.json"
                    row = json.loads((args.read / filename).read_text())
                    assert (row["shots"], row["seed"], row["decoder"]) == (
                        n,
                        15000 + d * 100 + ix,
                        decoder.decoder_name,
                    )
                else:
                    row = run(d, decoder, n, ix)
                trials.append(row)
    print(
        json.dumps(
            dict(
                scope="One full 124-lap resident job per shot. Includes d receiver rounds and final ideal closure for scoring. Matched seed parameters. Adaptive histories can diverge, so samples are not paired records.",
                trials=trials,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
