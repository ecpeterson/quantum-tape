"""The live quantum links and projected Pauli sites of the §6 compiler."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

from php.circuit import Circuit
from php.experiments import EXAMPLES
from php.s4_3_steane import encoder
from php.s6_1_transport import grid_timeline
from php.s6_5_encoded import encoded_grid


class GridTransportTests(unittest.TestCase):
    def test_bare_lifetimes(self):
        for kind, width, links in (("bell", 16, 56), ("measure", 13, 44), ("read", 3, 2),
                                   ("fix", 6, 10), ("S", 3, 4)):
            g = grid_timeline(0, kind)
            self.assertEqual((g.width, g.opportunities), (width, links))
            expected = {(x, p, b, 0, 0) for x in range(width) for p in (1, 2)
                        for b in range(g.blocks) if g.project(x, p, b, 0, 0)}
            self.assertEqual({g.locate(i) for i in range(links)}, expected)

    def test_bell_preparation_and_measurement_boundaries(self):
        bell = grid_timeline(0, "bell")
        self.assertEqual(bell.project(0, 1, 0, 0, 0), ("prepare.encode", 0))
        self.assertIsNone(bell.project(0, 1, 1, 0, 0))
        self.assertEqual(bell.project(6, 2, 0, 0, 0), ("h", 0))
        self.assertEqual(bell.project(6, 2, 1, 0, 0), ("move2", 0))
        for b in (0, 1):
            self.assertEqual(bell.project(14, 2, b, 0, 0), ("cx", 0))
        meter = grid_timeline(0, "measure")
        self.assertEqual(meter.project(10, 1, 0, 0, 0), ("h", 0))
        self.assertEqual(meter.project(10, 1, 1, 0, 0), ("cx", 0))
        for b in (0, 1):
            self.assertIsNone(meter.project(11, 1, b, 0, 0))

    @unittest.skipUnless(shutil.which("node"), "Node.js is optional for circuit tests")
    def test_noisy_encoded_trajectories(self):
        distant = Circuit.parse((EXAMPLES / "broadcast.phpq").read_text())
        compact = Circuit.parse("QUBITS 4\nH 0\nT 0\nS 0\nCS 0 3\nM 0\nM 3")
        runs = [encoded_grid(distant, seed=7, levels=1, physical_p=2e-5, logic_p=2e-7,
                             swap_p="auto", trace=True)]
        for levels, fast, p, logic in ((0, True, 2e-5, 2e-7), (1, False, 2e-4, 1e-4),
                                      (2, False, 2e-5, 2e-6), (3, True, 0., 0.)):
            runs.append(encoded_grid(compact, side=2, seed=7, levels=levels,
                                     broadcast=fast, physical_p=p, logic_p=logic,
                                     swap_p="auto", trace=True))
        self.assertGreater(sum(r["stats"]["logic_faults"] for r in runs), 0)
        self.assertGreater(sum(r["stats"]["swap_faults"] for r in runs), 0)
        subprocess.run(["node", Path(__file__).with_name("grid_replay.cjs")],
                       input=json.dumps(dict(encoder=encoder(), runs=runs)),
                       text=True, timeout=30, check=True)

    @unittest.skipUnless(shutil.which("node"), "Node.js is optional for circuit tests")
    def test_browser_compiler_and_frame_replay(self):
        result = subprocess.run(["node", Path(__file__).with_name("grid_transport.cjs")],
                                input=json.dumps(encoder()), stdout=subprocess.PIPE,
                                text=True, timeout=45, check=True)
        self.assertEqual(len(result.stdout.splitlines()), 10 * 2 * 5)
        for raw in result.stdout.splitlines():
            case = json.loads(raw)
            levels, kind, broadcast = case["levels"], case["kind"], case["broadcast"]
            with self.subTest(kind=kind, levels=levels, broadcast=broadcast):
                g = grid_timeline(levels, kind, broadcast)
                self.assertEqual(case["width"], g.width)
                self.assertEqual(case["count"], g.opportunities)
                self.assertEqual(case["local"], grid_timeline(levels, kind, False).width)
                self.assertEqual(case["fast"], grid_timeline(levels, kind, True).width)
                for x, p, b, leaf, rail, site, index in case["checks"]:
                    self.assertEqual(g.project(x, p, b, leaf, rail),
                                     site and (site, index), (x, p, b, leaf, rail))
