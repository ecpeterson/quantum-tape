"""Compare the offline Pauli propagation and matching with Stim/PyMatching."""
from importlib.util import find_spec
import json
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(find_spec("stim") and find_spec("pymatching") and shutil.which("node"),
                     "optional walk packages and Node")
class BrowserWalkTests(unittest.TestCase):
    def test_motion_and_surgery(self):
        from php.walk_circuit import walking_memory
        from php.walk_head import parity_head

        for d in (3, 5):
            for basis in "XZ":
                with self.subTest(d=d, basis=basis, kind="single"):
                    self.cross_check(walking_memory(d, 4, basis, circumference=2*d+2,
                                                    offset=2*d, pause=(2, d)))
                for moving in (False, True):
                    with self.subTest(d=d, basis=basis, kind="pair", moving=moving):
                        self.cross_check(parity_head(d, basis, moving=moving))

    def cross_check(self, circuit):
        from php.walk_decode import Decoder
        from php.walk_ring import _layers

        # Aim for a few faults per shot, comfortably inside the interactive
        # matching budget, including two-output errors and boundary matches.
        decoder = Decoder(circuit, p=.004)
        model = decoder.manifest()
        layers = [[[g.name, *[q.value for q in g.targets_copy()]]
                   for g in layer if g.name not in ("DETECTOR", "OBSERVABLE_INCLUDE")]
                  for layer in _layers(circuit)]
        model.update(layers=layers, sample=decoder.baseline(4),
                     coords=list(circuit.get_final_qubit_coordinates().values()))
        cases = [[]]
        for t, layer in enumerate(layers):
            op, q, *_ = layer[0]
            cases.append([[t, q, "Y" if op == "CX" else ("Z" if op.endswith("X") else "X")]])
        cases.extend(decoder.sample(seed)["faults"] for seed in range(8))
        proc = subprocess.run(["node", Path(__file__).with_name("walk_browser_math.cjs")],
                              input=json.dumps(dict(model=model, cases=cases)), text=True,
                              stdout=subprocess.PIPE, timeout=20, check=True)
        solved = 0
        for js in json.loads(proc.stdout):
            ref = decoder.shot(js["faults"])
            self.assertEqual(js["changes"], ref["flips"])
            self.assertEqual(js["events"], ref["events"])
            self.assertEqual(js["actual"], ref["actual"])
            bits = model["sample"].copy()
            for i in ref["flips"]:
                bits[i] ^= 1
            self.assertEqual(js["raw"], bits)
            if js["matching"] is None:
                self.assertGreater(len(js["events"]), 18)
                self.assertIsNone(js["failed"])
                continue
            solved += 1
            # The solver can choose a different minimum-weight path. Its
            # endpoints, total weight and inferred mask must still agree.
            endpoints = set()
            predicted = 0
            cost = 0.
            for i in js["matching"]:
                u, v, weight, mask = model["edges"][i]
                endpoints ^= {u, v} - {-1}
                predicted ^= mask
                cost += weight
            self.assertEqual(sorted(endpoints), ref["events"])
            reference_cost = sum(model["edges"][i][2] for i in ref["matching"])
            self.assertAlmostEqual(cost, reference_cost, delta=1e-5)
            self.assertEqual(js["predicted"], predicted)
            self.assertEqual(predicted, ref["predicted"])
            self.assertEqual(js["failed"], ref["failed"])
        self.assertGreater(solved, len(layers))
