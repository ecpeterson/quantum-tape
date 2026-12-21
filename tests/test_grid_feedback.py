"""§6.1, §§6.3–4. Decoded Bell outputs through the peripheral XOR gates."""
import unittest

from php.circuit import Circuit
from php.experiments import EXAMPLES
from php.s6_5_encoded import encoded_grid
from php.s6_fast import correction


class FeedbackTests(unittest.TestCase):
    def test_or_bus_and_odd_layers(self):
        # Two writers share C1. The repeated XX stays high on the bus.
        reports = [
            dict(cell=[1, 4], xx=1, zz=1),
            dict(cell=[1, 4], xx=1, zz=0),
            dict(cell=[4, 4], xx=0, zz=1),
            dict(cell=[0, 4], xx=0, zz=1),
        ]
        feedback = {}
        bits = correction(5, 4, reports, trace=feedback)
        self.assertEqual(feedback["columns"], [[0, 3, 0, 0, 1], [3, 0, 1], [3, 1], [2]])
        self.assertEqual(feedback["rows"], [[0, 0, 0, 0, 1], [0, 0, 1], [0, 1], [1]])
        self.assertEqual(feedback["word"], 3)
        self.assertEqual(bits, [1, 1])

    def test_decoded_bits_reach_the_correct_slot(self):
        # Initialization alone exercises both axis-aligned paths, corners,
        # and several independent slots in flight on consecutive ticks.
        c = Circuit.parse((EXAMPLES / "broadcast.phpq").read_text())
        run = encoded_grid(c, seed=7, levels=1, faults=["511:i1b:swap.727.2.d:0:X"])
        exchanges = {e["tick"]: e for e in run["events"] if e["kind"] == "exchange"}
        self.assertTrue({(0, 2), (2, 0), (2, 2)} <= {tuple(e["cell"]) for e in exchanges.values()})
        for t, event in exchanges.items():
            for direction in ("primary", "remote"):
                words = event["feedback"][direction]
                columns, rows = [0] * run["side"], [0] * run["side"]
                for group in run["physical"][t]:
                    if group["kind"] == "measure" and group["dir"] == direction:
                        x, y = group["cell"]
                        xx, zz = [reg["meter"]["decoded"] for reg in group["regs"]]
                        if x or not event["cell"][1]:
                            columns[x] |= 2 * xx + zz
                        else:
                            rows[y] |= 2 * xx + zz
                self.assertEqual(words["columns"][0], columns)
                self.assertEqual(words["rows"][0], rows)
                value = words["columns"][-1][0] ^ words["rows"][-1][0]
                self.assertEqual(words["word"], value)
                pulses = next(g for g in run["physical"][t + run["slots"]]
                              if g["kind"] == "fix" and g["dir"] == direction)
                self.assertEqual(pulses["slot"], event["slot"])
                self.assertEqual(pulses["bits"], [value & 1, value >> 1])

        self.assertEqual(exchanges[511]["primary_ideal"][0], 1)
        self.assertEqual(exchanges[511]["feedback"]["primary"]["word"] & 1, 0)
