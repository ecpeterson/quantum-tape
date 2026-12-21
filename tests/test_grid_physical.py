"""§6 physical group display, replay and navigation."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

from php.circuit import Circuit
from php.experiments import EXAMPLES
from php.s4_3_steane import encoder
from php.s6_5_encoded import encoded_grid


class GridPhysicalTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js is optional for circuit views")
    def test_trace_bell_reports_to_physical_fixups(self):
        circuit = Circuit.parse("QUBITS 8\nH 7\nM 7")
        options = dict(side=2, seed=7, levels=1, physical_p=2e-5,
                       logic_p=2e-7, p=.012, swap_p="auto")
        run = encoded_grid(circuit, **options)
        local = encoded_grid(circuit, broadcast=False, **options)
        bare = encoded_grid(circuit, side=2, seed=7, levels=0)
        marked = encoded_grid(Circuit.parse((EXAMPLES / "broadcast.phpq").read_text()),
                              seed=7, levels=1,
                              faults=["265:q13:x.prepare:1:Z", "511:i1b:swap.727.2.d:0:X"])
        subprocess.run(["node", Path(__file__).with_name("grid_physical.cjs")],
                       input=json.dumps(dict(encoder=encoder(), run=run, local=local, bare=bare,
                                             marked=marked)),
                       text=True, check=True, timeout=45)

