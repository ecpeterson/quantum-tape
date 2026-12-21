"""Protected MY and no-helper injection, from serial packets to signed outputs."""

import unittest
from importlib.util import find_spec
from itertools import product
from shutil import which
from tempfile import TemporaryDirectory
from unittest.mock import patch

from php.walk_lake_program import (
    Measure,
    Readout,
    When,
    compile_parity_t,
    pack_sequence,
)

HAVE = all(find_spec(name) for name in ("numpy", "stim", "pymatching"))
if HAVE:
    import numpy as np

    from php.walk_lake_channel import site
    from php.walk_lake_rtl import RTLRun, compile_rtl
    from php.walk_lake_y_read import YRead, readout


def encode(job):
    return pack_sequence(op.to_bytes() for op in job)


def block(ch, slots):
    lap = ch.cal.revolution
    return slots * ch.h + (-slots * ch.h) % lap


def report_errors(q):
    """Flip two physical reports, leaving matching and both CA planes live."""
    reader = readout(7)
    flips = np.zeros(reader.body.num_measurements, np.bool_)
    flips[reader.sign[0]] = True
    flips[reader.checks[q][0]] = True
    return patch.object(YRead, "flips", return_value=flips)


@unittest.skipUnless(
    HAVE and which("iverilog") and which("vvp"), "walking dependencies and Icarus"
)
class DirectReadRTLTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.exe = compile_rtl(protected=True, build=temp.name)

    def machine(self, seed=1, label=0):
        return RTLRun(
            p=0,
            seed=seed,
            input_label=label,
            executable=self.exe,
            protected=True,
            delay_meters=True,
        )

    def check_cut(self, sim, slot, cut, q):
        """One report and one last walking expansion cancel on this face."""
        (shot,) = sim.ch.readers
        i = shot["i"]
        life = sim.ch.geo.life[i]
        self.assertEqual((life.slot, life.end, life.read), (slot, cut, "Y"))
        self.assertEqual(shot["t"], cut)
        self.assertTrue(shot["internal"])
        self.assertEqual((shot["raw_z"], shot["correct_z"]), (1, 1))
        self.assertIn(q, shot["raw_checks"])
        self.assertNotIn(q, shot["correct_checks"])
        hits = [v for t, *v in sim.ch.hits if t == cut and v[0] == i]
        self.assertEqual({s for _, s, _, _ in hits}, {0, 1})
        cancelled = site(7, i, None, q[0] // 2, q[1] // 2)
        self.assertNotIn(list(cancelled), hits)
        pins = sim.rtl["pins"]
        self.assertEqual(pins["checked_hits"], len(sim.ch.hits))
        self.assertGreater(pins["contraction_bits"], 0)
        self.assertGreater(pins["expansion_bits"], 0)
        self.assertFalse(sim.ch.idle_faults)

    def test_guarded_d0_y_or_x_and_when(self):
        # m3 selects the read and survives m2's write. The first When
        # sets an incoming X frame exactly on the Y path. The two later
        # When instructions turn the stored bits into observable outputs.
        job = (
            Measure(1, dest=3),
            When(0, "X", 3, invert=True),
            Measure(0, "Y", dest=2, when=3),
            When(1, "X", 2),
            When(2, "X", 3),
            Readout(),
        )
        for guard in (0, 1):
            with self.subTest(m3=guard):
                sim = self.machine(label=guard << 1)
                ch = sim.ch
                cut = block(ch, 3) + ch.h
                q = (2, 8)
                if not guard:
                    ch.add_idle_fault(cut - 1, "D0", q, "Y")
                with report_errors(q) as reports:
                    result = sim.execute_sequence(encode(job))
                self.assertTrue(result["released"])
                self.assertEqual(reports.call_count, 1 - guard)
                _, before, read, low, high, _ = sim.decisions
                self.assertEqual(before["value"], 1 - guard)
                self.assertEqual(read["basis"], "YX"[guard])
                self.assertEqual((read["raw"], read["correction"]), (0, 1 - guard))
                self.assertEqual((low["value"], high["value"]), (1 - guard, guard))
                self.assertEqual(result["mid"], 8 if guard else 4)
                self.assertEqual(sim.rtl["read_bits"], 4 if guard else 2)
                if guard:
                    self.assertFalse(ch.readers)
                else:
                    self.check_cut(sim, "D0", cut, q)
                    # X from the preceding expansion and Z from the
                    # checked matcher both contribute to this Y meter.
                    self.assertEqual(sim.steps[2]["packets"][1], [0, 0])

    def test_independent_histories_at_reset(self):
        # Inject on the new data while the measured D0 still owns its
        # history. Also force a live charge across V0 -> D0 transfer.
        for basis in "XY":
            birth = 328 + 16 * (basis == "Y")
            wire = encode((Measure(0, basis), When(1, "X", 0), Readout()))
            quiet = self.machine().execute_sequence(wire)
            for dt in (1, 325):
                with self.subTest(basis=basis, dt=dt):
                    sim = self.machine()
                    sim.ch.add_idle_fault(birth + dt, "D0", (2, 8), "Y")
                    result = sim.execute_sequence(wire)
                    self.assertFalse(sim.ch.idle_faults)
                    self.assertTrue(result["released"])
                    self.assertEqual(result["mid"], quiet["mid"])
                    self.assertEqual(
                        result["readout"]["value"], quiet["readout"]["value"]
                    )
                    self.assertEqual(
                        result["readout"]["raw"] ^ quiet["readout"]["raw"], 1
                    )
                    self.assertEqual(
                        result["readout"]["correction"]
                        ^ quiet["readout"]["correction"],
                        1,
                    )
                    (fresh,) = sim.ch.spare_until
                    self.assertEqual(sim.ch.geo.life[fresh].birth, birth)
                    self.assertEqual(sim.ch.spare_until[fresh], birth + 328)
                    self.assertTrue(any(i == fresh for t, i, *_ in sim.ch.hits))

    def test_consecutive_frame_only_instructions(self):
        sim = self.machine(label=1)
        wire = encode(
            (
                Measure(0),
                *(When(1, "X", 0) for _ in range(13)),
                When(2, "X", 0),
                Readout(),
            )
        )
        self.assertTrue(sim.execute_sequence(wire)["released"])
        self.assertEqual(sim.rtl["read_bits"], 6)
        self.assertEqual(sim.rtl["spatial"]["stall_clocks"], 0)
        self.assertTrue(all(s["start"] == s["stop"] for s in sim.steps[1:-1]))

    def test_finite_reader_fifo_backpressure(self):
        # Keep acquiring at one row per microsecond (100 clocks). Force
        # real nonzero rows in the queue, including its last address.
        wire = encode(compile_parity_t(raw=True, direct=True))
        previous = None
        for extra, peak, delay in (
            (0, 16, 0),
            (800, 24, 0),
            (1600, 32, 0),
            (1601, 32, 1),
            (3200, 32, 1600),
        ):
            with self.subTest(extra=extra):
                sim = RTLRun(
                    p=2e-6,
                    seed=29,
                    executable=self.exe,
                    protected=True,
                    delay_meters=True,
                    reader_extra=extra,
                )
                for tick, slot, error in (
                    (3993, "D1", "X"),
                    (4007, "D2", "Y"),
                    (4023, "D0", "Z"),
                ):
                    sim.ch.add_idle_fault(tick, slot, (2, 8), error)
                r = sim.execute_sequence(wire)
                self.assertTrue(r["released"])
                self.assertFalse(sim.ch.idle_faults)
                self.assertEqual((r["mid"], r["residual"]), (3, 0))
                self.assertEqual(sim.ch.readers[0]["t"], 3992)
                self.assertTrue({3994, 4008, 4024}.issubset(t for t, *_ in sim.ch.hits))
                self.assertEqual(sim.rtl["pins"]["checked_hits"], len(sim.ch.hits))
                stats = sim.rtl["spatial"]
                self.assertEqual(stats["reader_lag"], 1600 + extra)
                self.assertEqual(stats["upstream_rows"], peak)
                self.assertEqual(stats["stall_clocks"], delay)
                self.assertEqual(stats["stalled_rows"], int(bool(delay)))
                if previous is not None:
                    self.assertEqual(sim.decisions, previous)
                previous = sim.decisions

    def test_both_direct_suffixes_on_t_and_inverse(self):
        for seed, inverse in product((1, 2), (False, True)):
            with self.subTest(seed=seed, inverse=inverse):
                job = compile_parity_t(raw=True, inverse=inverse, direct=True)
                sim = self.machine(seed=seed)
                ch = sim.ch
                start = block(ch, 4) + block(ch, 3)
                cut = start + 5 * ch.h
                # X4 crosses into the first joint packet. The controller
                # needs its correction before choosing the terminal basis.
                ch.add_idle_fault(start - 1, "D4", (2, 8), "X")
                j = int(seed == 1) ^ inverse
                q = (12, 8)
                if j:
                    ch.add_idle_fault(cut - 1, "D4", q, "Y")
                with (
                    report_errors(q) as reports,
                    patch.object(sim, "layer", wraps=sim.layer) as layers,
                ):
                    result = sim.execute_sequence(encode(job))
                self.assertTrue(result["released"])
                self.assertEqual(reports.call_count, j)
                self.assertEqual([s["kind"] for s in ch.sources], ["T"])
                self.assertEqual(
                    [call.args[0] for call in layers.call_args_list[-3:]],
                    [
                        [("join", "Z", "D2", "D3")],
                        [("join", "Z", "D3", "D4")],
                        [("read", "X", "D3", "Z"), ("read", "XY"[j], "D4", "Z")],
                    ],
                )
                basis, parity, action = sim.decisions[-3:]
                self.assertEqual((basis["correction"], basis["value"]), (1, j))
                self.assertEqual(basis["t"], cut - ch.h)
                self.assertEqual(result["terminal_tick"], 4368)
                self.assertEqual(parity["t"], action["t"])
                self.assertEqual(sim.steps[-1]["start"], sim.steps[-1]["stop"])
                for slot in ("D3", "D4"):
                    fresh = ch.geo.life[ch.active[slot]]
                    self.assertEqual((fresh.birth, fresh.prep), (cut + 16 * j, "Z"))
                self.assertEqual(sim.steps[1]["packets"][1], [16, 0])
                self.assertEqual(sim.steps[2]["packets"][1], [j << 7, 1024])
                r, d = parity["meters"]
                self.assertEqual(result["mid"], j | ((r ^ d) << 1))
                self.assertEqual(action["value"], r ^ d)
                self.assertEqual(sim.rtl["outframe"], (r ^ d) << 7)
                self.assertEqual(result["residual"], 0)
                if j:
                    self.check_cut(sim, "D4", cut, q)
                # Check an arbitrary superposition, both spectators and
                # the branch probability 1/16 using one common phase.
                target = np.zeros((32, 32), complex)
                target[:8, :8] = np.eye(8) / 4
                target[4:8] *= np.exp((-1 if inverse else 1) * 1j * np.pi / 4)
                actual = sim.evolution.corrected_operator()
                phase = np.vdot(target, actual) / np.vdot(target, target)
                self.assertAlmostEqual(abs(phase), 1)
                np.testing.assert_allclose(actual, phase * target, rtol=0, atol=1e-12)

    def test_direct_retirement_preserves_both_high_bits(self):
        # D0 and D3 start at one. Their two Z reads write m3 and m2.
        job = (
            Measure(0, dest=3),
            *compile_parity_t(raw=True, direct=True),
            When(0, "X", 3),
            When(1, "X", 2),
            Readout(),
        )
        sim = self.machine(label=9)
        result = sim.execute_sequence(encode(job))
        self.assertTrue(result["released"])
        (parity,) = [d for d in sim.decisions if d["kind"] == "PARITY"]
        self.assertEqual((parity["before"], parity["after"]), (12, 15))
        self.assertEqual(result["mid"], 15)
        self.assertEqual(sim.rtl["read_bits"], 3)
