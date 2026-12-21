"""Serial PAR packets and live protected execution with delayed meters."""

import unittest
from importlib.util import find_spec
from itertools import product
from shutil import which
from tempfile import TemporaryDirectory
from unittest.mock import patch

from php.walk_lake_program import (
    Measure,
    Parity,
    Readout,
    When,
    compile_h,
    compile_parity_t,
    pack_sequence,
    unpack_sequence,
)
from tests import test_walk_lake_program_rtl as serial

ICARUS = which("iverilog") and which("vvp")
HAVE = all(find_spec(k) for k in ("numpy", "stim", "pymatching"))
if HAVE:
    import numpy as np

    from php.walk_lake_rtl import RTLRun, compile_rtl


def encode(job):
    return pack_sequence(i.to_bytes() for i in job)


def bad_frames():
    # Recompute the outer CRC so the receiver must inspect the inner packet.
    for octet in range(0xF4, 0x100):
        yield serial.envelope(b"\xa0" + serial.checked(bytes([octet])))
    for header in (b"\xf0", b"\xf1", b"\xf2", b"\xf3"):
        par = serial.checked(header)
        for corrupt in (header, header + bytes([par[1] ^ 1]), par + b"\x00"):
            yield serial.envelope(b"\xa0" + corrupt)
        # Definite assignment only applies to m0 and m1, only after PAR.
        for register in range(4):
            use = When(2, "Z", register).to_bytes()
            body = use + par if register < 2 else par + use
            yield serial.envelope(b"\xa1" + body)


class ParityPacketTests(unittest.TestCase):
    def test_compiled_bytes(self):
        for raw, inverse in product((False, True), repeat=2):
            job = compile_parity_t(raw=raw, inverse=inverse)
            ops = (
                b"\xc4\x70" if raw else b"\xe2",  # raw T on D4 or TAKE, limit 3
                b"\xc3\x30",  # X reset on D3
                b"\xf1" if inverse else b"\xf0",
                b"\xda\x01",  # Z on D2 if m1
            )
            wire = serial.envelope(b"\xa3" + b"".join(map(serial.checked, ops)))
            self.assertEqual(encode(job), wire)
            self.assertEqual(unpack_sequence(wire), job)
            self.assertEqual(job[2], Parity(inverse))
        for invalid in (0, 1, 2, "raw", None):
            with self.assertRaises(ValueError):
                compile_parity_t(raw=invalid)
            with self.assertRaises(ValueError):
                compile_parity_t(inverse=invalid)

    def test_invalid_frames(self):
        for wire in bad_frames():
            with self.subTest(wire=wire.hex()), self.assertRaises(ValueError):
                unpack_sequence(wire)


@unittest.skipUnless(ICARUS, "requires Icarus")
class ParityIssueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        serial.LakeProgramRTL.setUpClass()
        cls.addClassCleanup(serial.LakeProgramRTL.doClassCleanups)
        cls.bench = serial.LakeProgramRTL()

    def test_invalid_frames_never_issue(self):
        self.bench.assert_rejected([serial.load(wire) for wire in bad_frames()])

    def test_two_bit_retirement_and_stalls(self):
        job = (
            Measure(0, dest=2),
            Measure(1, dest=3),
            Parity(),
            Parity(True),
            When(0, "X", 0),
            When(2, "Z", 1),
        )
        # Set m2 and m3. Retire a PAR and then its complement so that the
        # second write has to clear as well as set bits. Vary unused pins.
        for bits in range(4):
            rows = [serial.RESET, *serial.load(encode(job)), serial.IDLE]
            rows += ["1" + serial.ADVANCE] * 2
            for pair in (bits ^ 3, bits):
                rows += ["10000011111", serial.IDLE, f"00010111{pair:02b}"]
            rows += [serial.ADVANCE] * 2
            trace = self.bench.simulate(rows, include_mid=True)
            first, second = trace[2:5], trace[5:8]
            for issued, inv, prior in ((first, 0, 12), (second, 1, 12 | (bits ^ 3))):
                self.assertEqual(issued, [issued[0]] * 3)
                self.assertEqual(issued[0][7:12], (46, 0, 0, 0, inv))
                self.assertEqual(issued[0][-2], prior)
            x, z, done = trace[-3:]
            self.assertEqual((x[10], z[10]), (16 * (bits & 1), 10 + 16 * (bits >> 1)))
            self.assertEqual([row[-2] for row in (x, z, done)], [12 | bits] * 3)
            self.assertEqual(done[:5], (0, 0, 1, 0, 0))


@unittest.skipUnless(ICARUS and HAVE, "walking dependencies and Icarus")
class ParityExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.exe = compile_rtl(protected=True, build=tmp.name)

    def machine(self, input_label=0):
        return RTLRun(
            seed=1,
            p=0,
            input_label=input_label,
            protected=True,
            executable=self.exe,
            delay_meters=True,
        )

    def assert_t(self, sim, inverse):
        # An entire branch, including both spectators and scratch resets.
        # One common phase is free. Every valid input has probability 1/64.
        expected = np.zeros((32, 32), complex)
        expected[:8, :8] = np.eye(8) / 8
        expected[4:8] *= np.exp((-1 if inverse else 1) * 1j * np.pi / 4)
        actual = sim.evolution.corrected_operator()
        phase = np.vdot(expected, actual) / np.vdot(expected, expected)
        self.assertAlmostEqual(abs(phase), 1)
        np.testing.assert_allclose(actual, phase * expected, rtol=0, atol=1e-12)

    def test_cross_cut_x_changes_selector_sign_and_suffix_frame(self):
        # X in the last idle before PAR crosses a packet cut. The syndrome
        # arrives during PAR, in time to change the basis. Its Z4 read sign
        # must also reach the output frame, but only for the V4 Z read.
        for inverse in (False, True):
            sim = self.machine()
            sim.ch.add_idle_fault(2351, "D4", (2, 8), "X")
            with patch.object(sim, "layer", wraps=sim.layer) as layers:
                r = sim.execute_sequence(
                    encode(compile_parity_t(raw=True, inverse=inverse))
                )
            self.assertTrue(r["released"])
            self.assertFalse(r["attempts"])
            self.assertFalse(sim.ch.idle_faults)
            self.assertEqual([s["kind"] for s in sim.ch.sources], ["T", "Y"])
            self.assertEqual(r["terminal_tick"], 6048)
            basis, parity, action = sim.decisions[-3:]
            j = 1 ^ inverse
            self.assertEqual(
                (basis["raw"], basis["correction"], basis["value"]), (0, 1, j)
            )
            self.assertEqual((basis["t"], parity["t"]), (4320, 6048))
            # Inspect the actual RTL layer stream. The three reads share
            # one command. D3 immediately restarts, V4 still holds the helper.
            self.assertEqual(
                [call.args[0] for call in layers.call_args_list[-6:]],
                [
                    [("join", "Z", "D2", "D3")],
                    [("join", "Z", "D3", "D4")],
                    [("prep", "Y", "V4")],
                    [("join", "X", "D4", "V4")],
                    [
                        ("read", "X", "D3", "Z"),
                        ("read", "Z", "D4"),
                        ("read", "XZ"[j], "V4"),
                    ],
                    [("prep", "Z", "D4")],
                ],
            )
            self.assertEqual(sim.steps[1]["packets"][1], [16, 0])
            self.assertEqual(sim.steps[2]["packets"][1], [0, 1024 | (j << 7)])
            self.assertEqual(parity["meters"], [1, 0, 0, 0])
            self.assertEqual(r["mid"], j | ((1 ^ j) << 1))
            self.assertEqual(action["value"], 1 ^ j)
            self.assertEqual(r["known_frame"], (1 ^ j) << 7)
            self.assertEqual(sim.rtl["outframe"], 128)
            self.assertEqual(r["residual"], 0)
            self.assert_t(sim, inverse)

    def test_distilled_inverse_after_retry(self):
        sim = self.machine()
        r = sim.execute_sequence(encode(compile_parity_t(inverse=True)), strikes=(0,))
        self.assertTrue(r["released"])
        self.assertEqual(r["requests"][0]["checks"], [3, 0])
        self.assertEqual(sum(d["kind"] == "TAKE" for d in sim.decisions), 1)
        self.assertEqual(r["residual"], 0)
        self.assert_t(sim, True)

    def test_raw_echo_with_persistent_register_and_seed_strike(self):
        # Save D0=1, then H|1> on D2. A first-seed Z flips only the X2
        # output of T followed by T†. Neither raw request can reject it.
        job = (
            Measure(0, dest=3),
            compile_h(2),
            *compile_parity_t(raw=True),
            *compile_parity_t(raw=True, inverse=True),
            When(0, "X", 3),
            Readout(4),
        )
        for strikes, expected in (((), 5), ((2,), 1)):
            sim = self.machine(input_label=5)
            r = sim.execute_sequence(encode(job), strikes=strikes)
            self.assertTrue(r["released"])
            self.assertFalse(r["attempts"])
            self.assertEqual(r["mid"] >> 3, 1)
            seeds = [s["raw_z"] for s in sim.ch.sources if s["kind"] == "T"]
            self.assertEqual(seeds, [int(bool(strikes)), 0])
            self.assertEqual(sum(d["kind"] == "PARITY" for d in sim.decisions), 2)
            self.assertEqual(sim.rtl["read_bits"], expected)
