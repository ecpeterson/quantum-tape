"""Exercise WebAssembly in an isolated worker when npm assets are installed."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

from php import browser_runtime
from php.circuit import Circuit
from php.experiments import EXAMPLES, system_experiment
from php.s5_2_operations import compile_circuit


class BrowserEngineTests(unittest.TestCase):
    def test_browser_fault_budget_counts_all_unpacked_outputs(self):
        # For p=1 *every* output gets a fault. The preflight count must
        # account for all spare paths and both CS stream-edge registers.
        for text in ("QUBITS 1", "QUBITS 1\nT 0"):
            c = Circuit.parse(text)
            for levels in (0, 1):
                estimate = browser_runtime._locations(compile_circuit(c), levels)
                stats = system_experiment(c, levels=levels, physical_p=1, logic_p=1)["stats"]
                self.assertEqual(estimate, (stats["quantum_faults"], stats["logic_faults"]))
                self.assertEqual(browser_runtime._protected_bits(compile_circuit(c)), stats["protected_bits"])

    @unittest.skipUnless(shutil.which("node"), "Node.js is optional for playback tests")
    def test_protected_interface_graph(self):
        subprocess.run(["node", Path(__file__).with_name("control.cjs"), sys.executable],
                       stdout=subprocess.PIPE, check=True)

    def test_without_npm_records_verified_runtime_metadata(self):
        with patch.object(browser_runtime, "PYODIDE", Path(__file__)):
            html = browser_runtime.bundle()
        self.assertIn('data-offline="false"', html)
        self.assertNotIn("<script", html)
        self.assertIn("sha256-", html)
        self.assertIn('"files":null', html)

    @unittest.skipUnless(shutil.which("node") and browser_runtime.PYODIDE.is_dir(),
                         "Node and npm ci are optional for WebAssembly tests")
    def test_offline_worker_matches_python_then_changes_levels(self):
        circuit = (EXAMPLES / "interference.phpq").read_text()
        settings = dict(levels=1, seed=7, p=.012, physical_p=2e-5, logic_p=2e-7, swap_p=4e-8)
        expected = system_experiment(Circuit.parse(circuit), trace=True, full=True, **settings)
        payload = dict(html=browser_runtime.bundle(), options=dict(circuit=circuit, **settings),
                       expected=expected)
        subprocess.run(["node", Path(__file__).with_name("browser_engine.cjs")],
                       cwd=Path(__file__).resolve().parents[1],
                       input=json.dumps(payload), text=True, timeout=100, check=True)
