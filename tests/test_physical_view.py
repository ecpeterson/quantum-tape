"""Check replay expansion on recorded branches, including sparse high levels."""
import shutil
import subprocess
import unittest
from pathlib import Path

from php.circuit import Circuit
from php.experiments import EXAMPLES, system_experiment
from php.viewer import render


class PhysicalViewTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js is optional for SVG playback tests")
    def test_recorded_branches_navigation_and_decoder(self):
        circuit = Circuit.parse((EXAMPLES / "interference.phpq").read_text())
        cases = [
            (1, ["38:T0:gate:0:Y"]),
            (2, ["38:T0:gate:0:Y", "38:T0:gate:1:Y"]),
            (1, ["14:q0:x.logic:0:X"]),
            (1, ["14:q0:x.prepare.encode:0:Z", "14:q0:x.prepare.encode:12:X",
                 "14:q0:z.measure:2:X", "14:q0:z.logic:26:X"]),
            (4, ["14:q0:move1:2400:Y", "14:q0:z.logic:14363:X"]),
            (0, []),
        ]
        systems = {}
        for i, (level, faults) in enumerate(cases):
            run = system_experiment(circuit, trace=True, seed=7, levels=level, faults=faults)
            # Only the first two slots are needed for the navigation check.
            run["tracks"] = run["tracks"][:2]
            systems[f"test-{i}"] = run
        subprocess.run(["node", Path(__file__).with_name("physical_view.cjs")],
                       input=render(dict(systems=systems)), text=True, check=True)

