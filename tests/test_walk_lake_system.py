"""End-to-end acceptance tests. The large archived suite has its own runner."""

import unittest
from importlib.util import find_spec
from shutil import which
from tempfile import TemporaryDirectory

HAVE = all(find_spec(k) for k in ("stim", "numpy", "pymatching"))
if HAVE:
    from php.walk_lake_program import Image, compile_phase
    from php.walk_lake_rtl import RTLRun, compile_rtl
    from php.walk_lake_sequence import CUT, FAULTS
    from php.walk_pair_program import Program, fix, port, run


@unittest.skipUnless(
    HAVE and which("iverilog") and which("vvp"), "walk extras and Icarus"
)
class SystemTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.exe = compile_rtl(build=cls.temp.name)

    def test_saved_head_survives_new_meter_and_retry(self):
        # One T feedback bit enables a SWAP and writes r2. The next T
        # overwrites head but the undo uses the saved bit. Retry starts
        # with the previous data frame and invalidated T and CHECK bits.
        body = Program.compile(
            run(3),
            run(1, when="head", write=("r2", 1)),
            run(1),
            run(1, when="r2", write=("r2", 0)),
            run(28),
            port(0, when="check_ok"),
            fix(when=True),
        )
        swap, cx = ("SWAP", 2, 3), ("CX", 1, 4)
        request = Image.bind(body, {1: swap, 3: swap, 5: cx}, tail=(("CX", 0, 4), cx))
        sim = RTLRun(executable=self.exe, seed=2, p=2e-6, strike=True)
        result = sim.execute(request=request.to_bytes(), coin=0)
        self.assertEqual([item["syndrome"] for item in sim.attempts], [3, 0])
        self.assertEqual([i["gate"] for i in sim.issues if i["gate"]], [swap, swap, cx])
        self.assertIsNone(sim.issues[35]["head"])
        self.assertEqual(sim.known_frame, 18 << 5)
        self.assertEqual(result["residual"], 0)
        self.assertTrue(result["released"])
        self.assertGreater(sim.rtl["snapshots"][1], 0)

    def test_live_correction_crosses_cut_and_immediate_swap(self):
        body = Program.compile(
            run(2, when=True), run(32), port(0, when="check_ok"), fix()
        )
        second = Image.bind(body, {0: ("SWAP", 1, 2)})
        sim = RTLRun(executable=self.exe, p=0)
        for fault in FAULTS:
            sim.ch.add_idle_fault(*fault)
        result = sim.execute_sequence(
            [compile_phase(1).to_bytes(), second.to_bytes()], coins=(1, 1)
        )
        step = sim.requests[1]["step"]
        self.assertEqual(sim.steps[step]["start"], CUT)
        self.assertEqual(sim.steps[step - 1]["packets"][1], [130, 0])
        self.assertEqual(sim.steps[step]["packets"][1], [0, 68])
        self.assertEqual(result["residual"], 0)
        self.assertAlmostEqual(result["fidelity"], 1)

    def test_receiver_abort_uses_real_promotions(self):
        # Deliberately unmatched detector in the open D0 tile. This
        # exercises the full receiver path without forcing internal state.
        exe = compile_rtl(phase=1, build=self.temp.name)
        sim = RTLRun(executable=exe, phase=1, p=0)
        sim.ch.pending.add((sim.ch.active["D0"], 0, 4, 1))
        result = sim.execute()
        self.assertTrue(result["rejected"])
        self.assertFalse(result["released"] or result["exhausted"])
        self.assertEqual(sim.rtl["snapshots"], [21, 36, 108, 324])
        self.assertEqual(sim.rtl["received"], 1)
        self.assertEqual(sim.decisions, [])
        self.assertIsNone(sim.rtl["outframe"])

    def test_exhaustion_on_second_request(self):
        word = compile_phase(17, limit=1).to_bytes()
        sim = RTLRun(executable=self.exe, p=0)
        result = sim.execute_sequence([word] * 3, strikes=(1,))
        self.assertTrue(result["exhausted"])
        self.assertFalse(result["released"] or result["rejected"])
        self.assertEqual([r["status"] for r in sim.requests], ["done", "exhausted"])
        self.assertEqual(sim.steps[-1]["left"], "REJECT")
        self.assertIsNone(sim.rtl["outframe"])

    def test_wider_geometry_and_phased_drift(self):
        for d, phase in ((9, 2), (17, 0)):
            with self.subTest(d=d):
                exe = compile_rtl(d=d, phase=phase, build=self.temp.name)
                sim = RTLRun(executable=exe, d=d, phase=phase, p=0)
                sim.ch.add_idle_fault(1, "D1", (2, 6), "X")
                result = sim.execute(coin=1)
                self.assertTrue(result["released"])
                self.assertEqual(result["residual"], 0)
                self.assertGreater(sim.rtl["snapshots"][0], 0)
