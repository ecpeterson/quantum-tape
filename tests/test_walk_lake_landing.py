"""Independent signed-flow and frame checks for direct Bell delivery onto D4."""

from importlib.util import find_spec
import unittest

HAVE = all(find_spec(m) for m in ("numpy", "stim", "pymatching"))
if HAVE:
    import numpy as np
    import stim

    from php.walk_lake_auto_t import branch_score
    from php.walk_lake_channel import wire
    from php.walk_lake_cultivation_source import Source, decode
    from php.walk_lake_flyby import _FlybyRun
    from php.walk_lake_flyby_gates import apertures
    from php.walk_lake_fusion import finish
    from php.walk_lake_landing import land
    from php.walk_lake_machine import columns
    from php.walk_lake_pipeline import Pipeline, Schedule
    from php.walk_lake_program import compile_parity_t


def _observed_instrument(c):
    """Recover meter order from physical lifetimes, independent of steps()."""
    slots = ("D0", "D1", "D2", "D3", "D4", "F0", "W0", "W5", "W6")
    events = []
    for life in c.geo.life:
        q = (slots.index(life.slot),)
        if life.prep:
            events.append((life.birth, 2, q, "R" + life.prep))
        if life.read:
            events.append((life.end, 1, q, "M" + life.read))
    for joint in c.links:
        pair = tuple(slots.index(c.geo.life[i].slot) for i in (joint.a, joint.b))
        events.append((joint.stop, 0, pair, "M" + 2 * "ZX"[joint.axis]))
    circuit = stim.Circuit()
    for _, _, sites, op in sorted(events):
        circuit.append(op, sites)
    return circuit


def _tagged(trial, dual, truth, estimate, inverse):
    """Inject arbitrary D4 discrepancy bits before ZZ23 in a noiseless shot."""
    class Probe(_FlybyRun):
        def layer(self, ops):
            if ("join", "X", "F0", "W0") in ops:
                # Two consecutive bits address the receiver's X and Z signs.
                mask = wire(self.ch.active["D4"], 0)
                self.ch.truth ^= mask * truth
                self.ch.ca.word ^= mask * estimate
            return super().layer(ops)

    sim = Probe(reverse=False, seed=1, p=0, data_phase=4)
    sim.ch.span(128)
    sim.ch.source("F0", "accepted", trial.cut(decode(trial.reports)))
    sim.image, mr, parity, when = compile_parity_t(
        supply="cultivated", direct=True, inverse=inverse
    )
    prefix = land(sim, trial, measure=mr, merge=dual, dual=dual)
    sim.image = parity
    if dual:
        a, b = prefix
        finish(sim, a, parity, zz34=b)
    else:
        sim._parity(parity, False)
    sim.image = when
    sim._adaptive(when, True)
    return sim


@unittest.skipUnless(HAVE, "walking dependencies")
class LandingTests(unittest.TestCase):
    def test_split_birth_protection_and_port_signs(self):
        meters, x, z = columns("LAND4")
        self.assertEqual(meters, (1024, *columns("PORT")[0]))
        self.assertEqual((x, z), ({"D4": 1}, {"D4": 2}))
        c = _FlybyRun(reverse=False, p=0).ch
        ops = [("join", "Z", "D2", "D3")]
        for kw in (dict(split_prep={"D4": "Z"}, read={"D4": "Z"}),
                   dict(split_prep={"D5": "Z"}, guard=c.h // 2),
                   dict(split_prep={"D5": "Y"})):
            with self.assertRaises(ValueError):
                c.join(ops, **kw)
        self.assertFalse(c.links or c.geo.contacts or c.t)

    def test_both_signed_branches_in_the_noisy_contact_log(self):
        branches = set()
        for inverse in (False, True):
            sim = Pipeline(seed=1023, p=3e-5)
            ops = compile_parity_t(supply="cultivated", direct=True, inverse=inverse)
            result = sim.execute_sequence(Schedule(data_phase=4).pack(ops))
            self.assertTrue(result["released"])
            self.assertTrue(sim.ch.faults)
            self.assertEqual(result["terminal_tick"], 3696)
            self.assertLess(branch_score(sim, meter_bits=4, inverse=inverse)["max_entry_error"], 1e-12)
            (port,) = apertures(sim.record())
            self.assertEqual((port["birth"], port["join"], port["guard"]), (784, 1312, 1656))
            w, d = (sim.ch.geo.life[i] for i in port["ids"])
            self.assertEqual((w.slot, d.slot), ("W5", "D4"))
            old, fresh, _ = (life for life in sim.ch.geo.life if life.slot == "D4")
            self.assertEqual(fresh.birth - old.end, sim.ch.h)
            self.assertEqual(sum(item["block"] == 44 for item in sim.issues), 1)
            circuit = _observed_instrument(sim.ch)
            j = sim.mid & 1
            branches.add(j)
            self.assertEqual(circuit.num_measurements, 14)
            # Arbitrary F0 input. The Y branch uses both Bell signs.
            for flow in (
                "___Z_____ -> rec[0]", "____Z____ -> rec[1]",
                "__Z______ -> __Z______",
                "__Z__Z___ -> rec[2] xor rec[4] xor rec[6] xor rec[7] xor rec[8] xor rec[9]",
                ("__X__Y___ -> __X______ xor rec[2] xor rec[3] xor rec[5] xor rec[6] "
                 "xor rec[8] xor rec[9] xor rec[10] xor rec[11] xor rec[12] xor rec[13]"
                 if j else "__X__X___ -> __X______ xor rec[3] xor rec[5] xor rec[10] "
                 "xor rec[11] xor rec[12] xor rec[13]"),
                "1 -> ___Z_____", "1 -> ____Z____",
            ):
                self.assertTrue(circuit.has_flow(stim.Flow(flow)), flow)
        self.assertEqual(branches, {0, 1})

    def test_no_lost_or_double_counted_d4_signs(self):
        trial = Source(1).sample(0)
        for truth in range(4):
            for estimate in range(4):
                for inverse in (False, True):
                    serial, fused = (_tagged(trial, dual, truth, estimate, inverse)
                                     for dual in (False, True))
                    self.assertEqual(serial.mid, fused.mid)
                    self.assertEqual(serial.evolution.residual, fused.evolution.residual)
                    np.testing.assert_allclose(serial.evolution.corrected_operator(),
                                               fused.evolution.corrected_operator(), atol=1e-12)

    def test_old_scratch_projection_with_incoming_frames(self):
        # Both old scratch wires contain 1, and the saved register holds
        # the opposite answer. Check only the retained input branch.
        sim = Pipeline(seed=8, p=3e-5, input_label=24)
        sim.mid = 8
        sim.evolution.known = 915
        sim.data[:] = [333, 333]
        ops = compile_parity_t(supply="cultivated", direct=True, inverse=True)
        result = sim.execute_sequence(Schedule().pack(ops))
        self.assertTrue(result["released"])
        self.assertEqual(sim.mid >> 2, 3)
        op = sim.evolution.corrected_operator()
        self.assertAlmostEqual(abs(op[0, 24]), .25)
        target = np.eye(32, 8, dtype=complex) * op[0, 24]
        target[:, 4:] *= np.exp(-1j * np.pi / 4)
        np.testing.assert_allclose(op[:, 24:], target, atol=1e-12)
        np.testing.assert_allclose(op[:, :24], 0, atol=1e-12)
