"""Check the actual injection head against raw physical lap measurements."""

import subprocess
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.test_walk_filter_rtl import BENCH, IVERILOG, RTL, VVP, _vectors

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    import numpy as np
    import stim

    from php.walk_ca import Schedule
    from php.walk_filter_rtl import emit
    from php.walk_inline import Meter, Stream, local, pack
    from php.walk_raw import Sampler
    from php.walk_seed_ca import KEY, SeedWiring


def _verify(d, shots=8, p=0.003):
    class Recorder(Stream):
        def _filtered(self, v):
            self.passed[v] = super()._filtered(v)
            return self.passed[v]

    w = SeedWiring(d, p, p / 10)
    incoming = np.random.default_rng(217).integers(2, size=(shots, w.nin), dtype=np.uint8)
    sample = Sampler(d, KEY, w.full, 840).sample(incoming)
    measurements = np.concatenate((incoming, sample.records), axis=1)
    words = pack(measurements)
    hits = pack(sample.dets[:, w.full_index])
    (raw_a,) = pack(sample.packet[:, 10:11])
    vectors = []
    for skip in (0, 1):
        radius = 0 if skip else 4
        meter = Meter(w)
        stream = meter.stream = Recorder(w, radius=radius, schedule=Schedule())
        stream.passed = {}
        for ms in w.records:
            meter.push([words[m] for m in ms])
        sign, flags = meter.finish()
        correction, rejected = local(w, hits, radius, Schedule())
        if (sign, flags) != (raw_a ^ correction, rejected):
            raise ValueError("measured a and direct fault projection disagree")
        ref = dict(
            sign=sign,
            reject=flags,
            flipped=stream.flips,
            passed=stream.passed,
            hits=hits,
            raw=meter.raw,
        )
        vectors.extend(_vectors(w, measurements, skip, ref, stalls=True))
    with TemporaryDirectory() as tmp:
        Path(tmp, "vectors.txt").write_text("\n".join(vectors) + "\n")
        Path(tmp, "bench.sv").write_text(BENCH)
        Path(tmp, "filter.sv").write_text(emit(w))
        for cmd in (
            [
                IVERILOG,
                "-g2012",
                "-Wall",
                "-s",
                "bench",
                "-o",
                "sim",
                f"-DSAMPLES={len(vectors)}",
                f"-DDETECTORS={d * (d + 1)}",
                f"-DREADOUTS={max(map(len, w.records))}",
                str(RTL),
                "filter.sv",
                "bench.sv",
            ],
            [VVP, "sim"],
        ):
            proc = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=90)
            if proc.returncode:
                raise AssertionError(proc.stdout + proc.stderr)
        if f"verified {len(vectors)} samples" not in proc.stdout:
            raise AssertionError("incomplete simulation")
    return len(vectors)


@unittest.skipUnless(HAVE, "needs walking packages")
class SeedTests(unittest.TestCase):
    def test_noise_geometry(self):
        for d in (3, 5, 7):
            w = SeedWiring(d)
            self.assertEqual(sum(w.silent.values()), 29)
            self.assertEqual(len(w.conflicts), 1)
            self.assertEqual(w.conflicts[0]["vertices"], [(d + 2, 1, 1)])
            self.assertGreater(w.silent_p, 0)
            self.assertEqual(len(w.loc), w.matching.num_detectors)

    def test_silent_idle(self):
        w = SeedWiring(5)
        # Inject on the idle seed in round zero. The whole lap has no
        # detector change, including X checks and the perfect output probe.
        clean = w.full.without_noise()
        t = [i for i, op in enumerate(clean) if op.name == "TICK"]
        fault = stim.Circuit("X_ERROR(1) 75")
        experiment = clean[: t[4]] + fault + clean[t[4] :]
        det, obs = experiment.compile_detector_sampler(seed=91).sample(
            16, separate_observables=True
        )
        self.assertFalse(det.any())
        self.assertTrue(obs[:, 10].all())
        self.assertEqual(obs.sum(), 16)

    @unittest.skipUnless(IVERILOG and VVP, "needs Icarus")
    def test_seed_rtl(self):
        _verify(3)


if __name__ == "__main__":
    for d in (3, 5, 7):
        print(d, _verify(d), flush=True)
