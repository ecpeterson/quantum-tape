"""Fast classical paths change the ring's transport schedule, not its program."""
import json
import unittest
from unittest.mock import patch

from php.browser_runtime import simulate
from php.circuit import Circuit
from php.experiments import EXAMPLES, system_experiment
from php.s5_2_operations import compile_circuit
from php.s5_3_system import run
from php.s5_3_transport import count_swaps


class BroadcastTests(unittest.TestCase):
    source = (EXAMPLES / "interference.phpq").read_text()
    circuit = Circuit.parse(source)
    program = compile_circuit(circuit)

    def test_identical_trajectory_with_ideal_transport(self):
        opts = dict(seed=11, full=True, swap_p=0., physical_p=.0001,
                    logic_p=.00003, p=.012)
        a, b = (run(self.program, **opts, broadcast=fast) for fast in (False, True))
        self.assertEqual(a.tracks, b.tracks)
        self.assertEqual(a.signals, b.signals)
        self.assertEqual(a.output, b.output)
        self.assertEqual(a.state.probabilities(), b.state.probabilities())
        self.assertGreater(a.stats["physical_faults"], 0)
        self.assertEqual(dict(a.stats, quantum_swaps=b.stats["quantum_swaps"]), b.stats)

    def test_full_shot_at_fixed_transport_rate(self):
        for fast, volume, faults in ((False, 301_283_752, 14), (True, 131_949_748, 6)):
            shot = system_experiment(self.circuit, seed=7, swap_p=4e-8,
                                     full=True, broadcast=fast)
            self.assertIs(shot["broadcast"], fast)
            self.assertEqual(shot["layouts"]["local"]["memory"][1], 4176)
            self.assertEqual(shot["layouts"]["broadcast"]["memory"][1], 1284)
            self.assertEqual(shot["ticks"], 96)
            self.assertEqual(shot["swap_counts"][1], volume)
            self.assertEqual(shot["stats"]["quantum_swaps"], volume)
            self.assertEqual(shot["stats"]["swap_faults"], faults)
        for level in range(5):
            local = count_swaps(self.program, level)
            fast = count_swaps(self.program, level, True)
            if level == 0:
                self.assertEqual(local, fast)
            else:
                self.assertLess(fast, local)

    def test_injection_uses_shorter_coordinates(self):
        shot = run(self.program, broadcast=True, swap_p=4e-8, seed=7, full=True)
        visit = shot.tracks[2][44-2]
        self.assertIn("CS.b2:x.correct:6:Y", visit["faults"])
        manual = run(self.program, broadcast=True, swap_p=0, seed=7, full=True,
                     faults=["44:CS.b2:swap.1087.1.d:6:Y"])
        self.assertEqual(visit["swaps"], manual.tracks[2][44-2]["swaps"])
        # A genuine local-relay fault falls beyond the fast memory output.
        with self.assertRaisesRegex(ValueError, "no live quantum SWAP"):
            run(self.program, broadcast=True, faults=["43:q5:swap.2500.1.a:3:Y"])

    def test_worker_budget_checks_selected_volume(self):
        request = dict(circuit=self.source, levels=1, physical_p=0, swap_p=.00075)
        with patch("php.experiments.system_experiment", return_value={}) as shot:
            with self.assertRaisesRegex(ValueError, "ring faults"):
                simulate(json.dumps(request))
            with self.assertRaisesRegex(ValueError, "wiring"):
                simulate(json.dumps(dict(request, broadcast="local")))
            shot.assert_not_called()
            simulate(json.dumps(dict(request, broadcast=True)))
            self.assertTrue(shot.call_args.kwargs["broadcast"])
