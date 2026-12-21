"""Check the voted controller at every cut, including stalls and late parity."""

from dataclasses import replace
from importlib.util import find_spec
from random import Random
from shutil import which
from types import SimpleNamespace
import unittest

from php.walk_pair_control import Beat, drive, observations, simulate, transactions

RTL = which("iverilog") and which("vvp")
WALK = find_spec("stim") and find_spec("numpy")


@unittest.skipUnless(RTL, "requires Icarus")
class ControlProtocolTests(unittest.TestCase):
    def test_programmed_stall(self):
        beats = [Beat(0, compute=513), Beat(63, valid=False), Beat(1), Beat(2)]
        rows = simulate(beats, schedule=2)
        # X0 and Z4 propagate to X4 and Z0 just once, on beat 1.
        self.assertEqual([r["data_frame"] for r in rows], [513, 513, 561, 561])
        self.assertFalse(any(r["fault"] for r in rows))

    def test_state_upsets_and_stalls(self):
        rng = Random(67)
        beats = [Beat(i, compute=rng.randrange(1024)) for i in range(36)]
        beats[1] = replace(beats[1], raw=1)
        beats[2] = replace(beats[2], packet=8192)
        beats[3] = replace(beats[3], packet=1024)
        beats[34] = replace(beats[34], packet=3, zz=1)
        beats[35] = replace(beats[35], packet=1024 | 512)
        expected = simulate(beats)
        perturbed = []
        for i, b in enumerate(beats):
            perturbed.extend((replace(b, flip=1 << (i % 3)), Beat(63, valid=False)))
        rows = simulate(perturbed)
        for target, r, hold in zip(expected, rows[::2], rows[1::2], strict=True):
            self.assertEqual(r, {**target, "disagree": 1})
            self.assertEqual(hold["disagree"], 0)
            self.assertFalse(
                any(
                    hold[k]
                    for k in ("head_valid", "select_valid", "check_valid", "start_cx", "return_cx")
                )
            )
            for k in ("fx", "fz", "port_frame", "data_frame", "out_frame", "done"):
                self.assertEqual(hold[k], target[k])
        self.assertEqual(rows[-1]["done"], 1)

    def test_late_disagreement_and_wrong_tags_fail_closed(self):
        beats = [Beat(i) for i in range(36)]
        for index in (2, 30, 35):
            broken = beats.copy()
            broken[index] = replace(broken[index], packet=1024)
            rows = simulate(broken)
            self.assertEqual(rows[index - 1]["fault"], 0)
            self.assertTrue(all(r["fault"] and not r["done"] for r in rows[index:]))
        self.assertEqual(simulate([Beat(1)])[0]["fault"], 1)
        self.assertEqual(simulate(beats + [Beat(0)])[-1]["fault"], 1)

    def test_raw_and_correction_independently_change_dispatch(self):
        beats = [Beat(i) for i in range(36)]
        for k, tap in ((1, "branch"), (32, "retry"), (34, "install")):
            for m in (0, 1):
                for correction in (0, 1):
                    altered = beats.copy()
                    altered[k] = replace(
                        altered[k],
                        raw=m,
                        zz=correction if k != 32 else 0,
                        packet=correction << 10 if k == 32 else 0,
                    )
                    record = simulate(altered[: k + 1])[-1]
                    self.assertEqual(record[tap], m ^ correction)


@unittest.skipUnless(RTL and WALK, "requires Icarus and the walking dependencies")
class ControlDifferentialTests(unittest.TestCase):
    def fixture(self, seed, count, exhausted=False):
        """Sample independent dense correction masks and condition CHECK."""
        from php.walk_factory_theory import signature

        rng = Random(seed)
        word = 0
        run = SimpleNamespace(attempts=[], segments=[])
        taps = []
        for trial in range(count):
            base = trial * 70
            indices = list(range(base, base + 68, 2))
            packets = [rng.getrandbits(14) for _ in indices]
            for k, p in zip(indices, packets, strict=True):
                word |= p << (14 * k)
            for k in range(35):
                i = base + 2 * k + 1
                run.segments.append((i, "CX" if trial == 0 and k == 34 else "WAIT"))
                word |= rng.getrandbits(10) << (14 * i)
            branches = rng.getrandbits(15)
            expected = signature(packets + [0], branches)
            checks = rng.randrange(1, 16) if trial + 1 < count or exhausted else 0
            taps.append((branches ^ expected.selector, checks ^ (expected.z >> 1)))
            run.attempts.append(SimpleNamespace(indices=indices, branches=branches, checks=checks))
        run.port = count * 70 - 2
        run.tail = count * 70 + 2
        word |= rng.getrandbits(2) << (14 * run.port)
        word |= rng.getrandbits(11) << (14 * run.tail)
        return run, word, taps, expected

    def test_dense_corrections(self):
        from php.walk_pair import transport
        from php.walk_pair_graph import field
        from php.walk_pair_instrument import joined

        for seed in range(24):
            count = 1 + seed % 3
            run, word, taps, f = self.fixture(1900 + seed, count)
            raw = seed % 2
            out = drive(run, word, raw=raw, upstream=taps)
            data = transport(run.segments, word)
            port, fix = field(word, run.port), field(word, run.tail)
            j = raw ^ joined(f, data, port, fix, 0).selector
            self.assertEqual(out["decision"], j)
            self.assertEqual(out["factory"], f.x0 | ((f.z & 1) << 1))
            self.assertEqual(out["frame"], joined(f, data, port, fix, j).output)
            self.assertEqual(out["data"], data)
            self.assertEqual(out["port"], port)
            self.assertEqual(out["cx_count"], 2)
            self.assertEqual(out["cycles"], 35 * count + 1)
            for k, (attempt, actual) in enumerate(zip(run.attempts, out["attempts"], strict=True)):
                self.assertEqual(actual["branches"], attempt.branches)
                self.assertEqual(actual["syndrome"], attempt.checks)
                self.assertEqual(actual["cx"], k == 0)
                self.assertEqual(actual["retry"], k + 1 < count)
                self.assertEqual(actual["accepted"], k + 1 == count)

    def test_programmed_retries_and_phase(self):
        from php.walk_pair import transport
        from php.walk_pair_graph import field
        from php.walk_pair_instrument import joined

        for seed in range(12):
            run, word, taps, factory = self.fixture(230 + seed, 3)
            run.program = True
            # Vary every computer lap independently, including the first
            # beat of a retry and the two distinct PORT/retire choices.
            rng = Random(seed)
            run.segments = [(i, rng.choice(("CX", "WAIT"))) for i, _ in run.segments]
            moves = [gate == "CX" for _, gate in run.segments]
            prefix = drive(run, word, upstream=taps, stage="check")
            self.assertFalse(prefix["attempts"][-1]["cx"])
            self.assertEqual(prefix["cx_count"], sum(moves[:-2]))
            data = transport(run.segments, word)
            port, fix = field(word, run.port), field(word, run.tail)
            raw = seed % 2
            for inverted in (False, True):
                run.invert_s = inverted
                out = drive(run, word, upstream=taps, raw=raw)
                j = raw ^ joined(factory, data, port, fix, 0).selector ^ inverted
                self.assertEqual(out["decision"], j)
                self.assertEqual(out["frame"], joined(factory, data, port, fix, j).output)
                self.assertEqual(out["data"], data)
                self.assertEqual(out["cx_count"], sum(moves) + 1)
                self.assertEqual([job["cx"] for job in out["attempts"]], moves[34::35])

    def test_programmed_all_wait_exhaustion(self):
        run, word, taps, _ = self.fixture(731, 2, exhausted=True)
        run.program = True
        run.segments = [(i, "WAIT") for i, _ in run.segments]
        out = drive(run, word, upstream=taps, limit=2)
        self.assertTrue(out["exhausted"])
        self.assertEqual(out["cx_count"], 0)
        self.assertFalse(any(job["cx"] for job in out["attempts"]))

    def test_exhaustion(self):
        for n in (1, 3):
            run, word, taps, _ = self.fixture(5, n, True)
            out = drive(run, word, upstream=taps, limit=n)
            self.assertEqual(out["cycles"], 35 * n)
            self.assertEqual(out["cx_count"], 1)
            self.assertTrue(out["exhausted"])
            self.assertTrue(out["attempts"][-1]["exhausted"])
            self.assertIsNone(out["decision"])
            self.assertIsNone(out["frame"])

    def test_only_earlier_fields_visible(self):
        run, word, taps, _ = self.fixture(867, 2)
        expected = drive(run, word, raw=1, upstream=taps)
        early = drive(run, word, raw=1, upstream=taps, stage="select")
        self.assertEqual(early["decision"], expected["decision"])
        self.assertIsNone(early["frame"])
        self.assertEqual(early["cycles"], 70)
        del run.port, run.tail
        prefix = drive(run, word, upstream=taps, stage="check")
        self.assertEqual(prefix["cycles"], 68)
        self.assertTrue(prefix["attempts"][-1]["accepted"])
        self.assertIsNone(prefix["decision"])
        for i in reversed(range(15)):
            k = 2 * i + 2
            run.attempts[-1].indices = run.attempts[-1].indices[: k + 1]
            run.segments = run.segments[: 35 + k + 1]
            mutate = 0x3BFF << (14 * run.attempts[-1].indices[k])
            self.assertEqual(
                transactions(run, word, upstream=taps, stage=i),
                transactions(run, word ^ mutate, upstream=taps, stage=i),
            )
            prefix = drive(run, word, upstream=taps, stage=i)
            self.assertEqual(
                prefix["attempts"][-1]["heads"], expected["attempts"][-1]["heads"][: i + 1]
            )
            self.assertIsNone(prefix["attempts"][-1]["syndrome"])

    def test_actual_seam(self):
        from php.walk_pair import Run

        for parity in (0, 1):
            r = Run(3, 0, 11, fault="YY", policy="pairs")
            info = r.execute(coin=parity)
            w = r.tape.solve().word
            taps = observations(r, w)
            out = drive(r, w, upstream=taps, raw=info["raw"])
            self.assertEqual(out["decision"], parity)
            self.assertEqual(out["attempts"][0]["branches"], r.attempts[0].branches)
            self.assertEqual(out["port"], 3)
            # Z from the Bell transfer reaches both ends of the return CX.
            self.assertEqual(out["frame"], 544)
            self.assertEqual(drive(r, 0, upstream=taps, raw=info["raw"])["decision"], 1 ^ parity)
