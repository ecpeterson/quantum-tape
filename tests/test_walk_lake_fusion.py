"""Independent checks of the fused D5 consumption schedule and signed flow."""
from cmath import exp, pi
from dataclasses import replace
from importlib.util import find_spec
from types import SimpleNamespace
import unittest

from php.walk_lake_program import Measure, compile_parity_t

HAVE = all(find_spec(m) for m in ("numpy", "stim", "pymatching"))
if HAVE:
    import numpy as np
    import stim
    from php.walk_lake_flyby import _FlybyRun
    from php.walk_lake_fusion import consume, matches


def _direct(inverse=False):
    return compile_parity_t(supply="cultivated", direct=True, inverse=inverse)


def _consume(seed, *, inverse=False, label=0, p=0):
    # Start at the open D5 interface. Exercise all resource Paulis, both
    # signs of each old scratch read, and a nontrivial incoming data frame.
    sim = _FlybyRun(reverse=False, seed=seed, p=p, input_label=label)
    sim.image, mr, parity, when = _direct(inverse)
    sim.ch.prep("D5")
    sim.mid = 12 ^ (label >> 1 & 4)  # m3 set, m2 initially opposite to D3
    sim.evolution.known = 915
    sim.data[:] = [333, 333]
    resource = SimpleNamespace(x=0, z=0, amplitudes=(1, exp(1j * pi / 4)))
    consume(sim, resource, [seed % 4] * 2, mr, parity)
    sim.image = when
    sim._adaptive(when, True)
    return sim


def _physical_circuit(c):
    """Recover the logical instruments from the actual contact/lifetime log."""
    events = []
    for life in c.geo.life:
        i = int(life.slot[1])
        if life.prep:
            events.append((life.birth, 2, (i,), "R" + life.prep))
        if life.read:
            events.append((life.end, 1, (i,), "M" + life.read))
    for joint in c.links:
        qs = tuple(int(c.geo.life[i].slot[1]) for i in (joint.a, joint.b))
        events.append((joint.stop, 0, qs, "M" + 2 * "ZX"[joint.axis]))
    circuit = stim.Circuit()
    for _, _, qs, gate in sorted(events):
        circuit.append(gate, qs)
    return circuit


@unittest.skipUnless(HAVE, "walking dependencies")
class FusionTests(unittest.TestCase):
    def test_only_exact_unguarded_scratch_sequence(self):
        a, b, c, _ = _direct()
        self.assertTrue(matches(_direct(), 0))
        self.assertTrue(matches((None, *_direct(True)), 1))
        for instructions in (
            (a, b), (a, replace(b, when=0), c), (a, replace(b, dest=3), c),
            (a, Measure(3), c), (a, b, replace(c, direct=False)),
            (replace(a, supply="distilled"), b, c),
        ):
            self.assertFalse(matches(instructions, 0))

    def test_disjoint_full_guard_required(self):
        c = _FlybyRun(reverse=False).ch
        ops = [("join", "Z", "D3", "D4")]
        for kw in (dict(read={"D4": "X"}), dict(read={"D2": "X"}, guard=c.h // 2),
                   dict(read={"D2": "Y"})):
            with self.assertRaises(ValueError):
                c.join(ops, **kw)
        self.assertFalse(c.geo.contacts or c.links or c.t)

    def test_signed_flow_at_both_reader_choices(self):
        seen = set()
        for seed in range(8):
            sim = _consume(seed)
            c = sim.ch
            j = sim.mid & 1
            seen.add(j)
            a, b, z = c.links
            self.assertEqual((a.start, b.start, z.start), (3*c.h, 3*c.h, 5*c.h))
            self.assertEqual(c.geo.life[5].end, z.stop)
            self.assertEqual(sim.decisions[2]["t"], z.stop + c.h)
            self.assertEqual(c.terminal_tick, 3024)
            # MZ3, MZ4, ZZ23, ZZ45, ZZ34, MX5, MX3, MX/Y4.
            circuit = _physical_circuit(c)
            self.assertEqual(circuit.num_measurements, 8)
            for flow in (
                "___Z__ -> rec[0]", "____Z_ -> rec[1]",
                "__Z___ -> __Z___", "__Z__Z -> rec[2] xor rec[3] xor rec[4]",
                ("__X__Y -> __X___ xor rec[3] xor rec[5] xor rec[6] xor rec[7]"
                 if j else "__X__X -> __X___ xor rec[5] xor rec[6] xor rec[7]"),
                "1 -> ___Z__", "1 -> ____Z_",
            ):
                self.assertTrue(circuit.has_flow(stim.Flow(flow)), flow)
        self.assertEqual(seen, {0, 1})

    def test_noisy_transfers_with_dirty_scratch_and_frame(self):
        for seed in range(8):
            inverse = seed >= 4
            label = (seed % 4) << 3
            sim = _consume(seed, inverse=inverse, label=label, p=3e-5)
            self.assertFalse(sim.ch.ca.rejected)
            self.assertTrue(sim.ch.faults)
            self.assertEqual(sim.mid >> 2, 2 | (label >> 3 & 1))
            # All eight columns, including arbitrary coherent spectators.
            op = sim.evolution.corrected_operator()[:, label:label + 8]
            self.assertAlmostEqual(abs(op[0, 0]), .25)
            target = np.eye(32, 8, dtype=complex) * op[0, 0]
            target[:, 4:] *= exp((-1j if inverse else 1j) * pi / 4)
            np.testing.assert_allclose(op, target, atol=1e-12)
