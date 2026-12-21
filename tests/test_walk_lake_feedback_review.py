"""Try to falsify adaptive feedback identities on the issued packet code."""

import unittest
from functools import cache
from importlib.util import find_spec
from itertools import combinations, pairwise, product
from unittest.mock import patch

HAVE = all(find_spec(k) for k in ("stim", "numpy", "pymatching"))
if HAVE:
    from php.walk_factory_theory import (
        MASKS,
        Signature,
        accept_amplitudes,
        signature,
    )
    from php.walk_lake_channel import wire
    from php.walk_lake_evolution import Evolution
    from php.walk_lake_machine import columns, inputs, outputs, steps
    from php.walk_lake_pair import Run
    from php.walk_lake_program import CX04, Image, Target, compile_phase
    from php.walk_lake_rect import _plan
    from php.walk_pair_program import Program, fix, port, run
    from php.walk_route import frame
    from php.walk_teleport_factory import Prefix


@cache
def _incoming(name, q, axis):
    """Seed a single sign in the incoming register. Pay its measured lines.

    Track the affected lifetime only up to the first destructive read,
    even when a name is reused. Meter masks perform its onward transport.
    """
    assert q in inputs(name)
    m, x, z = columns(name)
    meter = iter(m)
    result = 0
    for layer in steps(name):
        for op, basis, *args in layer:
            if op == "prep":
                continue
            mask = next(meter)
            if q in args:
                if "ZX"[axis] == basis:
                    result ^= mask
                if op == "read":
                    return result
    return result ^ (x, z)[axis][q]


def _gauge(g, j):
    """Difference generated at the fused initial preparation."""
    return signature([0, frame(g, "X")] + [0] * 33, j)


def _branch_basis():
    yield 0
    for i in range(15):
        yield 1 << i
    for i, k in combinations(range(15), 2):
        yield (1 << i) | (1 << k)


@unittest.skipUnless(HAVE, "walking dependencies")
class FeedbackReviewTests(unittest.TestCase):
    def test_factory_cuts(self):
        """Cross every pair of consecutive pre-delivery factory blocks.

        Each pair depends on at most one branch bit. Holding that bit
        fixed makes the signature affine in the other fourteen.
        """
        zero = Signature(0, 0, 0)
        for j in _branch_basis():
            names = ["INIT", "NARROW"]
            for r in range(15):
                action = "S" if j >> r & 1 else "DUMP"
                names.extend(["T+Y", action + ("+NARROW" if r < 14 else "")])
            names.extend(["CHECK", "WAIT_OUT"])
            for k, (old, new) in enumerate(pairwise(names)):
                for axis, col in enumerate(columns(old)[1:]):
                    for q in outputs(old):
                        p = [0] * 35
                        p[k], p[k + 1] = col[q], _incoming(new, q, axis)
                        expected = zero
                        if not k and not axis:
                            # INIT omits the X, even when a later block
                            # still has a correction for the same lifetime.
                            expected = _gauge(1 << int(q[1]), j)
                        self.assertEqual(signature(p, j), expected, (j, k, q, axis))

    def test_initial_x_relations(self):
        # The first identity gives the intended T dagger. The second
        # cancels the mixed parity term of a gauge with arbitrary marks.
        votes = [
            sum(((x & m).bit_count() & 1) << i for i, m in enumerate(MASKS))
            for x in range(32)
        ]
        for x, g in product(range(32), repeat=2):
            self.assertEqual((votes[x].bit_count() + (x & 1)) % 8, 0)
            both = (votes[x] & votes[g]).bit_count()
            self.assertEqual((both + (x & g & 1)) % 4, 0)
            self.assertEqual(votes[x ^ g], votes[x] ^ votes[g])
        self.assertEqual(votes[31], 32767)

    def test_gauge_with_marks_and_all_check_results(self):
        """A changed selector must preserve every unnormalized projection."""
        cases = (
            (0, 0, 0),
            (0x471, 0x63, 0x19),
            (0x7FFF, 0x7FFF, 0),
            (0, 0x5536, 0x12),
            (0x5A5A, 0xAAA, 0x1F),
        )
        for (j, s, z), g in product(cases, range(32)):
            delta = _gauge(g, j)
            for check in range(16):
                base = Signature(s, z ^ (check << 1), 0)
                changed = Signature(s ^ delta.selector, base.z ^ delta.z, delta.x0)
                a, b = accept_amplitudes(base, j)
                c, d = accept_amplitudes(changed, j)
                self.assertEqual(abs(a), abs(b))
                self.assertEqual(abs(a), abs(c))
                self.assertEqual(abs(b), abs(d))
                # The second component has an extra exp(-i pi/4).
                # Compare by cross multiplication, including zero vectors.
                if changed.x0:
                    self.assertEqual(a * c, -1j * b * d)
                else:
                    self.assertEqual(a * d, b * c)

    def test_both_sides_of_delivery_with_initial_x(self):
        def resource(name, q, mask):
            return (_incoming(name, q, 0) if mask & 1 else 0) ^ (
                _incoming(name, q, 1) if mask & 2 else 0
            )

        # Check effects from both sides of PORT and from the data strip
        # simultaneously, with and without the low X and Z gauge bits.
        data = (0, *(1 << i for i in range(10)), 1023)
        for g, e in product((0, 1, 2, 3), range(4)):
            packets = [0, frame(g, "X")] + [0] * 33
            packets[33] = (e & 1) + ((e & 2) << 4)
            out = Prefix.from_packets(packets, 1, 0)
            self.assertTrue(out.accepted)
            for w, v, j, inv in product(range(4), data, range(2), range(2)):
                delivered = resource("PORT", "F0", e) ^ w
                name = f"FIX{j}"
                consumer = resource(name, "D5", w)
                for i in range(10):
                    if v >> i & 1:
                        consumer ^= _incoming(name, f"D{i % 5}", i // 5)
                # The observed j fixes the hidden ideal coin here.
                selector = out.x ^ ((v >> 4 ^ delivered ^ consumer >> 10) & 1)
                self.assertEqual(selector, g & 1)
                sim = Evolution()
                sim.frames[0] = v
                sim.dock(
                    out,
                    j ^ inv ^ selector,
                    j,
                    inv,
                    [out.z, 0],
                    [delivered, 0],
                    [consumer, 0],
                )
                self.assertEqual(sim.known, 0x220 if inv and j else 0)
                self.assertEqual(sim.residual, 0x220 if _gauge(g, 1).z & 1 else 0)
                self.assertAlmostEqual(sim.fidelity(), 1)

    def test_last_fault_needs_an_output_interface(self):
        # The last ideal closure is a scoring map. Removing it and treating
        # the bare packet as a finished logical output is not equivalent.
        def faulted(distance, terminal, location, sector):
            sim = Run(d=distance, p=0)
            sim.ch.add_idle_fault(terminal - 1, "D1", location, "XZ"[sector])
            return sim

        word = [Image.bind().to_bytes()]
        for d in (7, 19):
            reference = Run(d=d, p=0)
            t = reference.execute_sequence(word, coins=[1])["terminal_tick"]
            for axis, site in enumerate(((2, 6), (6, 0))):
                with self.subTest(d=d, axis=axis):
                    closed = faulted(d, t, site, axis).execute_sequence(word, coins=[1])
                    self.assertEqual(closed["residual"], 0)
                    self.assertAlmostEqual(closed["fidelity"], 1)

                    sim = faulted(d, t, site, axis)
                    ch = sim.ch
                    with patch.object(ch, "finish", lambda: None):
                        bare = sim.execute_sequence(word, coins=[1])
                    self.assertEqual(sim.decisions, reference.decisions)
                    self.assertFalse(ch.hits)
                    self.assertEqual(len(ch.pending), 1)
                    self.assertIsNone(ch.terminal_tick)
                    i = 1 + 5 * axis
                    self.assertEqual(bare["residual"], 1 << i)
                    self.assertAlmostEqual(bare["fidelity"], 0)

                    # Instead keep the open syndrome stream through actual
                    # destructive memory readout in the detecting basis.
                    label = wire(ch.active["D1"], axis)
                    ch.span(ch.h, read={q: "ZX"[axis] for q in ch.active})
                    ch.span(ch.h)
                    self.assertEqual(ch.readings([label]), [[0], [1]])
                    self.assertEqual(ch.ca.residual(), (0, 0))
                    self.assertFalse(ch.ca.rejected)
                    self.assertIsNone(ch.terminal_tick)

    def test_a_silent_fault_can_change_the_physical_schedule(self):
        class Perturbed(Run):
            def layer(self, ops):
                if ops != steps("INIT")[0] or len(self.attempts) != 1:
                    return super().layer(ops)
                # Apply IX at the first F0 extraction of the prefetched
                # second request. The noise plan is the production plan.
                self.ch.sampler = self
                try:
                    return super().layer(ops)
                finally:
                    self.ch.sampler = None

            def batch(self, t, n, shape, *, prep, read, join, split):
                if prep == "X" and not self.ch.faults:
                    loc = (1, "CX", ((0, 2), (1, 3)))
                    plan = _plan(self.d, shape, t % 2, prep, read, join, split)
                    if loc not in plan.locations:
                        raise ValueError("fixture is not a physical CX")
                    yield t, plan.fault(loc, "IX")

        program = Program.compile(
            run(3), run(2, when="head"), run(29), port(0), fix(when=True)
        )
        middle = Image.bind(program, tail=(CX04,))
        middle.verify(Target(mask=16, power=-1))
        wire = [r.to_bytes() for r in (compile_phase(1), middle, compile_phase(17))]
        observed = []
        for k, cls in enumerate((Run, Perturbed)):
            sim = cls(p=0, seed=3)
            result = sim.execute_sequence(wire, coins=[1, 0, 0])
            self.assertEqual(result["faults"], k)
            self.assertEqual(result["hits"], 0)
            self.assertTrue(result["released"])
            self.assertEqual(result["residual"], 512 * k)
            self.assertEqual(result["known_frame"], 512 * (1 - k))
            self.assertAlmostEqual(result["fidelity"], 1)
            i = sim.requests[1]["issue"]
            self.assertEqual(
                [s["gate"] for s in sim.issues[i + 3 : i + 5]],
                [CX04, CX04] if not k else [None, None],
            )
            observed.append(sim)
        a, b = observed
        self.assertNotEqual(a.requests[1]["stop"], b.requests[1]["stop"])
        self.assertEqual(
            a.attempts[1]["branches"] ^ b.attempts[1]["branches"],
            _gauge(1, 0).selector,
        )
