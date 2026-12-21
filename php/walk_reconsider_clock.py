"""Instrument the native decoder with an independently checked RTL work count."""

import argparse
import ctypes as ct
import json
from pathlib import Path

import numpy as np

from .walk_blind import verify
from .walk_noisy import PARK, attempt
from .walk_reconsider import Reconsider


class Timed(Reconsider):
    def __init__(self, d, p, seed, shots):
        super().__init__(d, p, p / 10, seed, six=True, weighted="bounded")
        self.width = 14 * (d + 1)
        self.counts = np.zeros((shots, 124 * self.width + d, 2), np.int32)
        self.counts[:, :, 0] = 2
        self.lap = np.zeros(shots, int)

    def decode_rows(self, key, following, events, out, ids):
        if key == PARK:
            return super().decode_rows(key, following, events, out, ids)
        g = self.make_decoder(key, following)
        assert g.nt == self.width
        stats = np.zeros((len(ids), g.nt, 2), np.int32)
        stats[:, :, 0] = 2
        g.fn.service_trace.argtypes = [ct.c_void_p, ct.c_int, ct.c_void_p]
        g.fn.service_trace.restype = None
        g.fn.service_trace(g.ptr, g.end, stats.ctypes.data)
        try:
            result = super().decode_rows(key, following, events, out, ids)
        finally:
            g.fn.service_trace(g.ptr, 0, None)
        start = self.d + self.width * self.lap[ids]
        self.counts[ids[:, None], start[:, None] + np.arange(g.nt)] = stats
        self.lap[ids] += 1
        return result


def check(path, directory):
    report = json.loads(path.read_text())
    engine = Timed(report["d"], report["p"], 0, 1)
    verify(report, engine)
    expected = np.array(json.loads((directory / "service.json").read_text()))[:, :2]
    np.testing.assert_array_equal(expected, engine.counts[0])
    return dict(name=path.stem, d=report["d"], rows=len(expected), clocks=int(expected[:, 0].sum()))


def sample(d, p, seed, shots, target):
    engine = Timed(d, p, seed, shots)
    row = attempt(engine, shots, seed, 0.001)
    if (engine.lap != 124).any() or engine.live:
        raise ValueError("lost history")
    print(row, flush=True)
    np.savez_compressed(target, service=engine.counts, report=json.dumps(row))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="NPZ sample or JSON comparison")
    parser.add_argument("--check", type=Path, nargs="+", help="validate raw reports against RTL")
    parser.add_argument("--rtl", type=Path, default=Path("build/walk-rtl/reconsider7"))
    parser.add_argument("-d", type=int, choices=[5, 7], default=7)
    parser.add_argument("--shots", type=int, default=500)
    parser.add_argument("--seed", type=int, default=15701)
    parser.add_argument("--p", type=float, default=0.001)
    args = parser.parse_args()
    if args.check:
        results = [check(path, args.rtl / path.stem) for path in args.check]
        args.out.write_text(json.dumps(results, indent=2) + "\n")
    else:
        sample(args.d, args.p, args.seed, args.shots, args.out)
