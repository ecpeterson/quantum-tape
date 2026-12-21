"""Exercise the generated offline viewer using its default random recordings."""
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from php.experiments import gallery
from php.viewer import render


@unittest.skipUnless(shutil.which("node"), "Node.js is optional for SVG playback tests")
class RandomRingTests(unittest.TestCase):
    def test_circuit_location_to_recovery_step(self):
        subprocess.run(["node", Path(__file__).with_name("site_labels.cjs"), sys.executable],
                       stdout=subprocess.PIPE, check=True)

    def test_follow_faults_in_original_incoming_only_model(self):
        # Keep the original fixed-seed walkthrough as a regression for
        # recordings without the expanded transport model.
        data = gallery(seed=7, physical_p=2e-5, logic_p=2e-7, samples=3)
        subprocess.run(["node", Path(__file__).with_name("random_ring.cjs")],
                       input=render(data), text=True, check=True)
