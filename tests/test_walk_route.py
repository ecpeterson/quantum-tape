"""Single-lap routing against the original five gates and physical records."""

import unittest
from importlib.util import find_spec
from itertools import product

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    from php.walk_bus import verify_record
    from php.walk_distill import outcome
    from php.walk_factory import Controller, run
    from php.walk_gate_audit import ROUTE, stretch, stretch_flows
    from php.walk_lap import compile_lap
    from php.walk_meter_rtl import layout
    from php.walk_program import DATA, pin_words, program, tour
    from php.walk_route import block, frame
    from php.walk_route_noise import run as noisy
    from php.walk_surgery_distance import audit as distances
    from php.walk_syndrome import _plan, audit

WINDOWS = {"ROUTE": 5, "NARROW": 7}


@unittest.skipUnless(HAVE, "needs walk extras")
class RouteTests(unittest.TestCase):
    def test_all_input_frames_and_masks(self):
        for x, z in product(range(32), repeat=2):
            expected = Controller(x, z)
            for op in ROUTE:
                expected.latch(op, {"XA": 0, "XB": 0, "ZA": 0, "ZB": 0})
            self.assertEqual((frame(x, "X"), frame(z, "Z")), (expected.x, expected.z))
        for macro in WINDOWS:
            self.assertEqual(tour(program(macro=macro)), tour())
            with self.assertRaises(ValueError):
                run(3, pin=pin_words(False), macro=macro)

    def test_open_block_and_full_lap(self):
        d, width = 3, 56
        for macro, windows in WINDOWS.items():
            with self.subTest(macro=macro):
                tile = block(d, width, macro)
                self.assertEqual(tile.rounds, windows * d)
                self.assertEqual(tile.circuit.num_ticks, 6 * tile.rounds)
                self.assertEqual(len(tile.flows), 10)
                self.assertEqual(len(tile.incoming), 5 * (d * d - 1))
                self.assertEqual(len(tile.outgoing), len(tile.incoming))
                code = compile_lap(d, macro)
                self.assertEqual(code.output, compile_lap(d, "WAIT").output)
                self.assertEqual(set(code.signs), {f"{b}{i}" for i in DATA for b in "xz"})
                self.assertEqual(stretch_flows(d, (macro,)), 15)
                for axis in "XZ":
                    c = stretch(d, axis, (macro,))
                    self.assertEqual(c.num_ticks, 6 * width + 1)
                    self.assertEqual(c.count_determined_measurements(), c.num_detectors + 5)
                    signs = distances(c, axis)["signs"]
                    self.assertEqual([s["distance"] for s in signs], [d] * 5)

    def test_meter_budget(self):
        # Count actual raw reports and all emitted bits, including carry.
        raw, out = layout(3)
        for macro in WINDOWS:
            rounds = _plan(3, macro, False, "").rounds
            self.assertEqual(max(g.stop - g.start for g in rounds) <= raw, macro == "NARROW")
            self.assertEqual(max(len(g.expected) for g in rounds) <= out, macro == "NARROW")

    def test_factory_from_raw_records(self):
        # Include a rejected seed and an undetected triple, and exercise both
        # Y-source launch schedules. Replay gets DIN and packed readouts only.
        for macro, faults, slack, phase in (
            ("ROUTE", 0, 1, 1),
            ("NARROW", 0, 1, 1),
            ("ROUTE", 1, 0, None),
            ("NARROW", 608, 0, 5),
        ):
            with self.subTest(macro=macro, faults=faults):
                shot = run(
                    3,
                    macro=macro,
                    faults=faults,
                    slack=slack,
                    verify=not faults,
                    save_records=True,
                )
                self.assertEqual(shot["samples"], {0: 1})
                self.assertEqual(shot["rounds"], (49 + 16 * slack) * shot["width"])
                self.assertEqual(shot["counts"]["RT"], 15)
                self.assertEqual(shot["masks"], tour())
                self.assertEqual(shot["syndrome"], outcome(faults, tour())[0])
                self.assertEqual((shot["accepted"], shot["phase"]), (phase is not None, phase))
                words = verify_record(shot)
                self.assertEqual(sum(w["template"] == macro for w in words), 15)
                for w, lap in zip(words, shot["trace"], strict=True):
                    if w["template"] == macro:
                        x, z = lap["inputs"]
                        u, v = w["frame"]
                        packet = (frame(x, "X") ^ u) | ((frame(z, "Z") ^ v) << 5)
                        self.assertEqual(w["packet"], packet)
                self.assertFalse(audit(shot)["events"])
                if macro == "ROUTE" and not faults:
                    self.check_split(shot)

    def test_hierarchy_and_blind_replay(self):
        report = noisy(d=5, shots=2)
        self.assertEqual(report["first_shot"]["verified_laps"], 64)
        self.assertEqual(report["resources"]["packets"], 128)
        self.assertEqual(report["resources"]["hits"], report["events"])

    def check_split(self, shot):
        # Flip the final bridge read at the D4 split. The retiring patch
        # and the next round of walking memory must both see the change.
        init, route = shot["trace"][:2]
        m = block(3, 56, "ROUTE").measurements.index((14, (50, 8)))
        bits = bytearray.fromhex(route["packed"])
        bits[m // 8] ^= 1 << (m % 8)
        prefix = {
            "d": 3,
            "trace": [init, dict(route, packed=bits.hex())],
            "measurements": init["records"] + route["records"],
        }
        events = audit(prefix)["events"]
        self.assertEqual(
            [(e["round"], e["kind"], e["basis"], e["site"]) for e in events],
            [(14, "surgery", "Z", [51, 9]), (15, "memory", "Z", [49, 7])],
        )
