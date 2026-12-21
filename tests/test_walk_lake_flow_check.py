"""Positive and negative controls for the reverse Lake packet certificate."""

import unittest
from collections import Counter
from importlib.util import find_spec
from unittest.mock import patch


@unittest.skipUnless(find_spec("stim") and find_spec("numpy"), "walking dependencies")
class FlowCheckTests(unittest.TestCase):
    def test_catalogue(self):
        from php.walk_lake_flow_check import audit

        self.assertEqual(
            audit(),
            {
                "templates": 111,
                "addressed_gates": 30,
                "disjoint_pairs": 544,
                "joins": 391,
                "reads": 557,
                "css_preparations": 378,
                "source_preparations": 13,
                "fused_valid_duals": 32,
            },
        )

    def test_meter_mutations(self):
        from php import walk_lake_flow_check as flow

        for name, index, bit, error in (
            ("PORT", 2, 1, "transverse lips W6, W0"),
            ("PORT", 3, 1, "transverse lips W5, D5"),
            ("NARROW", 0, 1, "prep Z on W1"),
            ("FIX1", 3, 1, "Y stabilizer on D5"),
            ("T+Y", 0, 1, "launched source masks"),
            ("FIX0", 1, 1024, "selector depends on a later meter"),
            ("S+NARROW", 1, 1, "incoming Pauli transport"),
            (flow.H4, 2, 1, "Y stabilizer on V4"),
            (flow.H4, 3, 1, "transverse lips D4, V4"),
            (flow.Readout(5), 2, 1, "incoming Pauli transport"),
            ("TAKE", 0, 1024, "incoming Pauli transport"),
            ("TAKE", 1, 16, "prep X on D4"),
            ("TAKE", 2, 512, "transverse lips D4, D5"),
            ("PAR1", 0, 1024, "selector must use both ZZ"),
            ("PAR0", 4, 128, "transverse lips D4, V4"),
            (flow.Measure(2, "X", "Z"), 0, 128, "retired read sign"),
        ):
            with self.subTest(name=name, index=index):
                meters, x, z = flow.columns(name)
                bad = list(meters)
                bad[index] ^= bit
                with (
                    patch.object(flow, "columns", return_value=(bad, x, z)),
                    self.assertRaisesRegex(ValueError, error),
                ):
                    flow._template(name, Counter())

    def test_reset_quotient(self):
        from php import walk_lake_flow_check as flow

        # Every pair of physically equivalent discrepancies must have
        # the same representative. Exactly two words per class prevents
        # discarding a further bit, such as the old lifetime's meter.
        for name in flow._MEASURES:
            q = f"D{name.wire}"
            x, z = 1 << name.wire, 32 << name.wire
            reps = [flow._reset_quotient(name, v) for v in range(2048)]
            if name.reset == "T":
                self.assertEqual(reps, list(range(2048)))
                self.assertEqual(flow._contract(name)[2], (("T", q, x, z),))
                continue
            gauge = {"X": x, "Z": z, "Y": x | z}[name.reset]
            self.assertEqual(len(set(reps)), 1024)
            for v, rep in enumerate(reps):
                self.assertIn(rep, (v, v ^ gauge))
                self.assertEqual(rep, reps[v ^ gauge])
            # Before the quotient the physical output masks include an
            # unobservable gauge. They must fail the raw preparation test.
            meters, a, b = flow.columns(name)
            g = {slot: [a[slot], b[slot]] for slot in a}
            with self.assertRaisesRegex(ValueError, "prep|Y stabilizer"):
                flow._pull(name, meters, g, Counter())
            # Altering a gauge column is still a transport bug in RTL.
            a[q] ^= gauge
            with (
                patch.object(flow, "columns", return_value=(meters, a, b)),
                self.assertRaisesRegex(ValueError, "exit masks"),
            ):
                flow._template(name, Counter())

    def test_reset_lifetimes_and_basis(self):
        from php import walk_lake_flow_check as flow

        name = flow.Measure(4, "Z", "Y")
        # Keep the programmed masks and corrupt each physical basis.
        for read, prep, error in (
            ("X", "Y", "incoming Pauli transport"),
            ("Z", "X", "prep X on D4"),
        ):
            layers = [[("read", read, "D4")], [("prep", prep, "D4")]]
            with (
                patch.object(flow, "steps", return_value=layers),
                self.assertRaisesRegex(ValueError, error),
            ):
                flow._template(name, Counter())

    def test_h_launch_lifetimes(self):
        from php import walk_lake_flow_check as flow

        # Both D5 launches use the same slot, but exchanging their masks
        # changes how a sign error is transported to the output.
        before, after, launches = flow._contract(flow.H4)
        with (
            patch.object(
                flow, "_contract", return_value=(before, after, launches[::-1])
            ),
            self.assertRaisesRegex(ValueError, "launched source masks"),
        ):
            flow._template(flow.H4, Counter())

    def test_wrong_gate(self):
        from php import walk_lake_flow_check as flow

        with (
            patch.object(flow, "carry_gate", side_effect=lambda _, p: p),
            self.assertRaisesRegex(ValueError, "incoming Pauli transport"),
        ):
            flow._template(("CX", 0, 4), Counter())

    def test_fused_raw_x_and_unfolded_y_are_invalid(self):
        from php import walk_lake_flow_check as flow

        narrow = flow._template("NARROW", Counter())
        raw = {q: pair.copy() for q, pair in narrow.items()}
        with self.assertRaisesRegex(ValueError, "prep X"):
            flow._pull("INIT", (), raw, Counter())
        dock = flow._template("S", Counter())
        dock["F5"][0] = 0
        with self.assertRaisesRegex(ValueError, "Y sign projection"):
            flow._dock({"S": dock})

    def test_disjointness_includes_work_rows_and_runways(self):
        from php import walk_lake_flow_check as flow

        self.assertIn("F6", flow._footprint("T+Y"))
        self.assertIn("D6", flow._footprint("FIX0"))
        self.assertTrue({"D6", "V5"} <= flow._footprint(flow.H4))
        self.assertIn("D5", flow._footprint(flow.Measure(4, "X", "Y")))
        self.assertIn("D5", flow._footprint(flow.Measure(4, "X", "T")))
        self.assertIn("W6", flow._footprint("PORT"))
        pairs = set(flow.parallel_pairs())
        self.assertEqual({a for a, b in pairs if b == flow.H4}, {"HOLD", "EMPTY"})
        for name in flow._MEASURES:
            self.assertEqual({a for a, b in pairs if b == name}, {"HOLD", "EMPTY"})
        for mask in range(32):
            self.assertEqual(
                {a for a, b in pairs if b == flow.Readout(mask)}, {"HOLD", "EMPTY"}
            )
        self.assertEqual(
            {b for a, b in pairs if a == "EMPTY" and b in flow.ROUTE_PACKETS},
            set(flow.ROUTE_PACKETS),
        )
        original = flow._footprint
        for lane, slot in (
            ("WAIT", "D5"),
            ("WAIT", "F6"),
            ("WAIT", "W6"),
            ("HOLD", "V5"),
            ("TAKE", "F1"),
            (flow.Measure(0), "F0"),
        ):
            with self.subTest(lane=lane, slot=slot):

                def reserve(name, slot=slot, lane=lane):
                    return original(name) | ({slot} if name == lane else set())

                with (
                    patch.object(flow, "_footprint", side_effect=reserve),
                    self.assertRaisesRegex(ValueError, "shared slot"),
                ):
                    flow._pairs(flow._TEMPLATES)


if __name__ == "__main__":
    unittest.main()
