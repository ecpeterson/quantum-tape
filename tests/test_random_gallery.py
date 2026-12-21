"""Seed and fault choices for the default encoded-ring replay."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from php import __main__ as cli
from php.circuit import Circuit
from php.experiments import EXAMPLES, gallery, system_experiment


def view(*args):
    """Run the CLI through gallery construction, skipping only HTML rendering."""
    with TemporaryDirectory() as folder, redirect_stdout(StringIO()):
        opts = cli.parser().parse_args(["view", *args, "-o", str(Path(folder) / "view.html")])
        with patch("php.viewer.render", return_value="") as render:
            cli.execute(opts)
        return list(render.call_args.args[0]["systems"].values())


class RandomGalleryTests(unittest.TestCase):
    def test_automatic_view_records_three_unconditioned_seeds(self):
        with patch.object(cli, "randbelow", return_value=7) as draw:
            samples = view()
        draw.assert_called_once()
        self.assertEqual([s["seed"] for s in samples], [7, 8, 9])
        self.assertTrue(all((s["physical_p"], s["logic_p"], s["swap_p"]) == (2e-5, 2e-7, 4e-8)
                            for s in samples))
        # Reproduce the middle shot directly without any scheduled faults.
        circuit = Circuit.parse((EXAMPLES / "interference.phpq").read_text())
        replay = system_experiment(circuit, seed=8, full=True, p=.012,
                                   physical_p=2e-5, logic_p=2e-7, swap_p=4e-8)
        self.assertGreater(replay["stats"]["quantum_faults"], 0)
        self.assertGreater(replay["stats"]["swap_faults"], 0)
        self.assertEqual(replay["stats"]["quantum_swaps"], replay["swap_counts"][1])
        self.assertEqual(samples[1]["stats"], replay["stats"])
        self.assertTrue(all(sample["full"] for sample in samples))
        self.assertEqual(samples[1]["routing"], replay["routing"])
        self.assertTrue(samples[1]["signals"] == replay["signals"])
        self.assertTrue(samples[1]["tracks"] == replay["tracks"])
        self.assertTrue(samples[1]["classical"] == replay["classical"])

    def test_explicit_zero_is_not_an_automatic_default(self):
        with patch.object(cli, "randbelow") as draw:
            samples = view(str(EXAMPLES / "phase.phpq"), "--seed", "0", "--samples", "2",
                           "--physical-p", "0", "--logic-p", "0", "--p", "0")
        draw.assert_not_called()
        self.assertEqual([s["seed"] for s in samples], [0, 1])
        for s in samples:
            self.assertEqual((s["p"], s["physical_p"], s["logic_p"]), (0, 0, 0))
            self.assertEqual(s["stats"]["physical_faults"], 0)
            self.assertEqual(s["errors"]["wire_flips"], 0)

    def test_custom_and_partial_rate_overrides(self):
        for options, rates in [({}, (2e-5, 2e-7)), ({"physical_p": .0001}, (.0001, .0001)),
                               ({"logic_p": .0001}, (0, .0001))]:
            sample, = gallery(EXAMPLES / "phase.phpq", **options)["systems"].values()
            self.assertEqual((sample["physical_p"], sample["logic_p"]), rates)
        with self.assertRaisesRegex(ValueError, "sample"):
            gallery(samples=0)

    def test_explicit_swap_rate_selects_compiled_model_alone(self):
        sample, = view("--seed", "7", "--p", "0", "--swap-p", "4e-8")
        stats = sample["stats"]
        self.assertEqual((sample["physical_p"], sample["logic_p"]), (0, 0))
        self.assertEqual(stats["physical_faults"], stats["swap_faults"])
        self.assertGreater(stats["swap_faults"], 0)

    def test_manual_fault_is_opt_in_without_automatic_background_noise(self):
        sample, = view("--seed", "7", "--p", "0", "--fault", "38:T0:gate:0:Y")
        self.assertEqual((sample["physical_p"], sample["logic_p"]), (0, 0))
        self.assertEqual(sample["stats"]["physical_faults"], 1)
        event = sample["tracks"][0][38]
        self.assertEqual(event["faults"], ["T0:gate:0:Y"])
        self.assertEqual(event["correction"], ["0x1", "0x1"])
