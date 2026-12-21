"""Check the live outputs and equivalent Pauli sites of the §4.4 ribbon."""

import json
from pathlib import Path
import shutil
import subprocess
import unittest

from php.s4_3_steane import encoder
from php.s4_4_transport import timeline


class TransportTimingTests(unittest.TestCase):
    def test_numbering_includes_only_live_quantum_outputs(self):
        for kind in ("mem", "prepare", "mr", "H", "T", "CS", "edge.a", "edge.b",
                     "enter.H", "exit.H", "enter.T", "exit.T", "enter.CS", "exit.CS"):
            with self.subTest(kind=kind):
                line = timeline(0, kind)
                expected = {(x, p, b, 0, r)
                            for x in range(line.width)
                            for p in (1, 2) for b in range(line.blocks) for r in range(5)
                            if line.project(x, p, b, 0, r)}
                self.assertEqual(len(expected), line.opportunities)
                self.assertEqual({line.locate(i) for i in range(line.opportunities)}, expected)
                with self.assertRaises(IndexError):
                    line.locate(line.opportunities)

    def test_magic_ancilla_stops_at_measurement(self):
        # At L0 the data travels 9 links, the ancilla only 5. The CNOT
        # at station 4 changes the site on both wires at the same time.
        line = timeline(0, "T")
        self.assertEqual(line.opportunities, 2*(9+5))
        for rail, sites in [
            (0, ["move2"]*4 + ["couple"]*4 + ["gate", None]),
            (2, [None, "magic.encode", "magic", "magic", "ancilla", "ancilla"] + [None]*4),
        ]:
            for x, expected in enumerate(sites):
                self.assertEqual(line.project(x, 2, 0, 0, rail), expected and (expected, 0))

    def test_incoming_blocks_and_two_switches(self):
        line = timeline(0, "enter.CS")
        # The second arm is still empty while the first is prepared.
        # Memory is already carrying information through those waits.
        self.assertEqual(line.project(0, 1, 0, 0, 0), ("prepare.encode", 0))
        self.assertEqual(line.project(0, 1, 1, 0, 0), ("move1", 0))
        self.assertIsNone(line.project(0, 1, 2, 0, 0))
        self.assertEqual(line.project(2, 1, 2, 0, 0), ("prepare.encode", 0))
        for b in range(3):
            for phase in (1, 2):
                self.assertEqual(line.project(line.incoming, phase, b, 0, 0),
                                 (f"move{phase}", 0))
        self.assertEqual(line.project(11, 1, 1, 0, 0), ("enter.CS.a.2", 0))
        self.assertEqual(line.project(22, 2, 1, 0, 0), ("enter.CS.b.1", 0))
        self.assertEqual(line.project(22, 2, 0, 0, 0), ("enter.CS.a", 0))

    def test_outer_and_inner_encoder_outputs(self):
        line = timeline(2, "prepare")
        # Three Hs, then 34 adjacent exchanges before the first CX
        # (leaves 21 and 14, separated by 35 lanes).
        for x, leaf, index in [(0, 7, 7), (1, 7, 49), (37, 21, 50), (37, 14, 14),
                               (38, 21, 52), (38, 14, 53)]:
            self.assertEqual(line.project(x, 2, 0, leaf, 0), ("prepare.encode", index))
        per = sum(len(gate)-1 for gate in encoder())
        for group in range(7):
            # Last inner gate is CX 6 → 0, with one outer node preceding
            # the seven inner nodes in the contracted encoder's numbering.
            for i, child in enumerate((6, 0)):
                leaf = 7*group + child
                index = line.n + (group+2)*per - 2 + i
                self.assertEqual(line.project(line.incoming-2, 1, 0, leaf, 0),
                                 ("prepare.encode", index))
                self.assertEqual(line.project(line.incoming-1, 2, 0, leaf, 0),
                                 ("prepare", leaf))

    def test_large_index_without_expanding_all_links(self):
        line = timeline(4, "enter.CS")
        self.assertGreater(line.opportunities, 2**36)
        for i in (0, 2**32, 2**35, line.opportunities-1):
            location = line.locate(i)
            self.assertIsNotNone(line.project(*location))

    @unittest.skipUnless(shutil.which("node"), "Node.js is optional for visualization tests")
    def test_timing_agrees_with_browser_compiler(self):
        result = subprocess.run(["node", Path(__file__).with_name("transport_timing.cjs")],
                                input=json.dumps(encoder()), stdout=subprocess.PIPE,
                                text=True, timeout=30, check=True)
        cases = result.stdout.splitlines()
        self.assertEqual(len(cases), 2*14*5)
        for case in cases:
            g = json.loads(case)
            with self.subTest(kind=g["kind"], levels=g["levels"], broadcast=g["broadcast"]):
                line = timeline(g["levels"], g["kind"], g["broadcast"])
                self.assertEqual(timeline(g["levels"], g["kind"], False).width, g["localWidth"])
                self.assertEqual(timeline(g["levels"], g["kind"], True).width, g["fastWidth"])
                self.assertEqual(line.width, g["width"])
                self.assertEqual(line.opportunities, g["count"])
                for x, phase, block, leaf, rail, site, index in g["checks"]:
                    args = (x, phase, block, leaf, rail)
                    self.assertEqual(line.project(*args), site and (site, index), args)
