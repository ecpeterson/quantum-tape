"""Continuous operation on one noisy channel, including nonempty request cuts."""

import unittest
from importlib.util import find_spec
from itertools import pairwise
from zlib import crc32

from php.walk_lake_program import (
    IDENTITY,
    Image,
    compile_ccz,
    compile_phase,
    pack_sequence,
    unpack_sequence,
)
from php.walk_pair_program import Program, fix, port, run

HAVE = all(find_spec(name) for name in ("stim", "numpy", "pymatching"))
if HAVE:
    from php.walk_lake_pair import Run
    from php.walk_lake_sequence import CUT, FAULTS, experiment


class WireTests(unittest.TestCase):
    def test_order_and_integrity(self):
        images = compile_ccz(0, 1, 2)
        packets = tuple(i.to_bytes() for i in images)
        word = pack_sequence(packets)
        self.assertEqual(len(word), 124)
        self.assertEqual(unpack_sequence(word), images)
        for k in range(8 * len(word)):
            data = bytearray(word)
            data[k // 8] ^= 1 << (k % 8)
            with self.assertRaises(ValueError):
                unpack_sequence(bytes(data))
        swapped = pack_sequence((packets[1], packets[0], *packets[2:]))
        with self.assertRaises(ValueError):
            unpack_sequence(swapped[:-4] + word[-4:])
        # Try a wrong count and a truncated inner packet with repaired outer CRC.
        for body in (b"\xa5" + word[1:-4], word[:-5], word[:-4] + b"\0"):
            with self.assertRaises(ValueError):
                unpack_sequence(body + crc32(body).to_bytes(4, "big"))
        for bad in ([], packets * 3):
            with self.assertRaises(ValueError):
                pack_sequence(bad)


@unittest.skipUnless(HAVE, "walking dependencies")
class SequenceTests(unittest.TestCase):
    def test_late_bad_packet_prevents_early_issue(self):
        sim = Run(p=0)
        data = bytearray(pack_sequence([Image.bind().to_bytes()] * 2)[:-4])
        data[-1] ^= 1
        with self.assertRaises(ValueError):
            sim.execute_sequence(bytes(data) + crc32(data).to_bytes(4, "big"))
        self.assertFalse(sim.issues)
        self.assertEqual(sim.ch.t, 0)
        self.assertIsNone(sim.image)
        for kw in ({"strikes": [2]}, {"coins": [1]}, {"coins": [0, 0.5]}):
            with self.assertRaises(ValueError):
                sim.execute_sequence([Image.bind().to_bytes()] * 2, **kw)
        self.assertEqual(sim.ch.t, 0)

    def test_live_ccz(self):
        report, sim = experiment()
        result = report["result"]
        self.assertTrue(result["released"])
        self.assertEqual(
            result["powers"], [4 if (x & 7) == 7 else 0 for x in range(32)]
        )
        self.assertEqual(result["rows"], IDENTITY)
        self.assertEqual(result["residual"], 0)
        self.assertAlmostEqual(result["fidelity"], 1)
        requests = result["requests"]
        self.assertEqual([r["checks"] for r in requests], [[0], [3, 0]] + [[0]] * 5)
        self.assertGreater(result["faults"], 1000)
        self.assertEqual(len(sim.steps), 300)
        self.assertEqual(len(sim.ch.sources), 8 * 30 + 7)
        self.assertEqual(sum(s["left"] == "INIT" for s in sim.steps), 2)
        self.assertEqual(sum(s["left"] == "INIT+NARROW" for s in sim.steps), 7)
        # One final probe and drain, with no omitted time at any cut.
        self.assertEqual(result["terminal_tick"], sim.steps[-1]["stop"])
        self.assertEqual(result["ticks"] - result["terminal_tick"], 1 + 2 * sim.ch.h)
        self.assertTrue(all(a["stop"] == b["start"] for a, b in pairwise(sim.steps)))
        self.assertFalse(requests[0]["prefetched"])
        for a, b in pairwise(requests):
            self.assertTrue(b["prefetched"])
            self.assertEqual(a["stop"], b["start"])
            step = b["step"]
            self.assertEqual(sim.steps[step]["start"], b["start"])
            self.assertEqual(
                [s["left"] for s in sim.steps[step : step + 2]], ["HOLD"] * 2
            )
            for slot, lifetime in a["active"].items():
                patch = sim.ch.geo.life[lifetime]
                self.assertEqual(patch.slot, slot)
                self.assertLess(patch.birth, b["start"])
                self.assertTrue(patch.end is None or patch.end > b["start"])
            # Each request gets new local control bits, unlike a retry.
            self.assertEqual(sim.issues[b["issue"]]["before"], 0)
        self.assertEqual(requests[0]["levels"][1], (1, 3))
        self.assertEqual(requests[0]["pending"], 1)
        self.assertEqual(
            [(e["t"], e["writes"]) for e in report["edges"] if e["writes"]],
            [(CUT + 1, ["X D1"]), (CUT + 10, ["Z D2"])],
        )
        self.assertTrue(any(r["known"] for r in requests))
        with self.assertRaises(ValueError):
            sim.ch.finish()

    def test_discarding_a_live_plane_or_pending_record_is_observable(self):
        class Control(Run):
            def attempt(self):
                if self.ch.t == CUT:
                    if lose == "active":
                        for field in self.ch.ca.fields[1]:
                            field.clear()
                    if lose == "pending":
                        self.ch.pending.clear()
                return super().attempt()

        images = [compile_phase(m).to_bytes() for m in (1, 2)]
        for lose in (None, "active", "pending"):
            with self.subTest(lose=lose):
                sim = Control(p=0)
                for fault in FAULTS:
                    sim.ch.add_idle_fault(*fault)
                result = sim.execute_sequence(images, coins=(0, 0), strikes=(1,))
                self.assertEqual([a["syndrome"] for a in sim.attempts], [0, 3, 0])
                self.assertTrue(result["released"])
                self.assertEqual(sim.steps[37]["packets"][1], [130, 0])
                self.assertEqual(sim.requests[-1]["installed"], int(lose == "active"))
                if lose is None:
                    self.assertEqual(sim.steps[38]["packets"][1], [0, 130])
                    self.assertAlmostEqual(result["fidelity"], 1)
                else:
                    self.assertAlmostEqual(result["fidelity"], 0)

    def test_first_gate_transports_delayed_writes(self):
        body = Program.compile(
            run(2, when=True), run(32), port(0, when="check_ok"), fix()
        )
        second = Image.bind(body, {0: ("SWAP", 1, 2)})
        sim = Run(p=0)
        for fault in FAULTS:
            sim.ch.add_idle_fault(*fault)
        out = sim.execute_sequence(
            [compile_phase(1).to_bytes(), second.to_bytes()], coins=(1, 1)
        )
        step = sim.requests[1]["step"]
        self.assertEqual(sim.steps[step]["start"], CUT)
        # X1 Z2 at the cut becomes X2 Z1 at the exit of the first SWAP.
        self.assertEqual(sim.steps[step - 1]["packets"][1], [130, 0])
        self.assertEqual(sim.steps[step]["packets"][1], [0, 68])
        self.assertEqual(out["residual"], 0)
        self.assertAlmostEqual(out["fidelity"], 1)

    def test_nonidentity_output_becomes_next_input(self):
        # No outward gate, so FIX first phases D4 and then changes D4 to D0+D4.
        first = Image.bind(Program.compile(run(34), port(0), fix()))
        second = compile_phase(16, inverse=True)
        sim = Run(p=0)
        out = sim.execute_sequence([first.to_bytes(), second.to_bytes()], coins=(0, 0))
        self.assertEqual(out["rows"], (1, 2, 4, 8, 17))
        self.assertEqual(
            out["powers"], [((x >> 4) - ((x ^ (x >> 4)) & 1)) % 8 for x in range(32)]
        )
        self.assertAlmostEqual(out["fidelity"], 1)
        self.assertEqual(out["known_frame"], 512)

    def test_exhaustion_ends_sequence(self):
        sim = Run(p=0)
        one = compile_phase(17, limit=1).to_bytes()
        result = sim.execute_sequence([one] * 3, strikes=(1,))
        self.assertTrue(result["exhausted"])
        self.assertFalse(result["released"] or result["rejected"])
        self.assertEqual([r["status"] for r in sim.requests], ["done", "exhausted"])
        self.assertEqual(len(sim.issues), 36 + 35)
        self.assertIsNotNone(result["terminal_tick"])
        self.assertNotIn("fidelity", result)
        self.assertEqual(sim.steps[-1]["left"], "REJECT")

    def test_receiver_abort_is_not_a_retry(self):
        class Abort(Run):
            def attempt(self):
                if len(self.requests) == 1:
                    self.ch.ca._receive(self.ch.t, {(self.ch.active["D0"], 0, 3, 1): 1})
                return super().attempt()

        sim = Abort(p=0)
        result = sim.execute_sequence([Image.bind().to_bytes()] * 3)
        self.assertTrue(result["rejected"])
        self.assertFalse(result["released"] or result["exhausted"])
        self.assertEqual([r["status"] for r in sim.requests], ["done", "abort"])
        self.assertIsNone(result["terminal_tick"])
        self.assertNotIn("fidelity", result)
        self.assertEqual(len(sim.attempts), 1)
        self.assertEqual(len(sim.issues), 36)
