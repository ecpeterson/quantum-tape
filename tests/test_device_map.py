"""Physical wiring, navigation, and live execution in the exported artifact."""
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

from php.circuit import Circuit
from php.experiments import EXAMPLES, system_experiment
from php.viewer import render


@unittest.skipUnless(shutil.which("node"), "Node.js is optional for interactive tests")
class DeviceMapTests(unittest.TestCase):
    def invoke(self, script, html=None):
        subprocess.run(["node", Path(__file__).with_name(script), sys.executable],
                       input=html, text=True, check=True, timeout=100, stdout=subprocess.PIPE)

    def test_planar_memory_and_automaton(self):
        self.invoke("planar.cjs")

    def test_routed_steane_encoders(self):
        self.invoke("routing.cjs")

    def test_exchange_comparison(self):
        self.invoke("exchange.cjs")

    def test_device_map_and_live_run(self):
        c = Circuit.parse((EXAMPLES / "interference.phpq").read_text())
        # Flip the last parity gate of a level-two basis block on the
        # second control wire at source tick 5, before it fans out.
        gate = 287 * 8 * 96 + 96 + 5
        faults = [f"0:pins:control.inject.logic:{gate}:X"]
        runs = {f"L{k}": system_experiment(c, full=True, levels=k, seed=7,
                                           faults=faults if k == 2 else (),
                                           physical_p=2e-5, logic_p=2e-7, p=.012)
                for k in (1, 2, 0)}
        self.invoke("device_map.cjs", render(dict(systems=runs)))
