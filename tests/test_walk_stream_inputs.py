"""Check sparse and packed factory samples against the physical circuits."""
from contextlib import redirect_stdout
from importlib.util import find_spec
from io import StringIO
import json
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


HAVE = all(find_spec(name) for name in ("stim", "numpy", "pymatching"))
if HAVE:
    import numpy as np
    from php.walk_resident_data import _joined, sample
    from php.walk_stream_inputs import _circuit, _samples, fixed_continuation, local_inputs


@unittest.skipUnless(HAVE, "requires walking dependencies")
class InputTests(unittest.TestCase):
    def test_local_inputs(self):
        # Include the diagonal reset, mixed Y source, and a common cut.
        with patch("php.walk_stream_inputs._schedule", return_value=("INIT", "NARROW", "T+Y")):
            full = list(fixed_continuation(3, 0.001, 42))
            with patch("php.walk_stream_inputs.incidence", side_effect=AssertionError):
                sparse = local_inputs(3, 0.001, 42)
        self.assertEqual(sparse, [dict(name=s.name, hits=list(s.hits), physical=s.mask)
                                  for s in full])

    def test_sparse_join(self):
        a, b, c = (np.array(row, dtype=np.int64)
                   for row in ((0, 10, 11, 13), (10, 12, 15, 20, 21), (20, 24, 25)))
        self.assertEqual(_joined([a, b, c]), [0, 11, 12, 13, 15, 21, 24, 25])
        self.assertEqual(_joined([a, a]), [])

    def test_large_park(self):
        # The terminal probe has d*d-1 checks, independently of how many
        # logical sign bits this stationary output uses.
        for d in (9, 11):
            with TemporaryDirectory() as folder, redirect_stdout(StringIO()):
                with patch("php.walk_resident_data._schedule", return_value=("PARK",)):
                    sample(folder, n=8, seed=9, rates=[0.001], d=d)
                data = json.loads(Path(folder, "samples.json").read_text())
                self.assertEqual(data["distance"], d)
                circuit = _circuit(d, "PARK", 0.001)
                self.assertEqual(circuit.num_detectors, (d+1)*(d*d-1))
                expected = _samples(circuit, Random(9).getrandbits(63), 8)
                actual = Path(folder, "shots.txt").read_text().splitlines()
                for j, ((hits, mask), line) in enumerate(zip(expected, actual, strict=True)):
                    self.assertEqual(list(map(int, line.split())), [0, j, len(hits), mask, *hits])
                    self.assertEqual(mask & ~33, 0)
