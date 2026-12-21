"""Executable hypotheses of docs/walking-lake-threshold.md on the scaled decoder.

Inputs here are synthetic detector events or deliberately seeded cell states.
The separate circuit certificates address physical realizability and signs.
"""

import unittest
from importlib.util import find_spec
from itertools import accumulate

HAVE = all(find_spec(pkg) for pkg in ("numpy", "pymatching", "stim"))
if HAVE:
    from php.walk_lake_overlap import Decoder, batch
    from php.walk_lake_patient import Calendar
    from php.walk_lake_patient_causes import vertices


@unittest.skipUnless(HAVE, "walking dependencies")
class ProofTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Calendar.scaled(17).schedule()

    def test_stack_and_temporal_walls(self):
        # Include the first distance where the stack grows another plane.
        for d in (7, 17, 19):
            s = self.s if d == 17 else Calendar.scaled(d).schedule()
            upper = (12, 36, 108) if d < 19 else (12, 36, 108, 324)
            self.assertEqual(s.timers, (7, *upper))
            self.assertEqual(s.drift_periods, (0,) + (3,) * len(upper))
            self.assertEqual(s.delta, list(accumulate(s.timers, initial=0)))
            self.assertEqual(s.live_radii, (min(5, (d - 1) // 2), 2, 1))
            self.assertEqual(s.live_guard, "isolated")
            self.assertEqual(s.latency, 0)
            self.assertTrue(s.retain_departures and s.receiver)
            self.assertEqual(s.multiplier, 2)
            self.assertFalse(s.tops)
            for level, delay in enumerate(s.delta[:-1]):
                for i, life in enumerate(s.geom.life):
                    for kind, basis in (("birth", life.prep), ("end", life.read)):
                        if not basis:
                            continue
                        t = (
                            life.birth + 2 * delay
                            if kind == "birth"
                            else life.end + delay
                        )
                        before, after = s.planes[t - 1][level], s.planes[t][level]
                        closed, opened = (
                            (before, after) if kind == "birth" else (after, before)
                        )
                        opposite = int(basis == "Z")
                        site = (i, opposite, 1, 0)
                        self.assertEqual(
                            closed.wall(site), s.geom.faces[kind, i, opposite]
                        )
                        self.assertIsNone(opened.wall(site))
                        for stage in (before, after):
                            self.assertIsNone(stage.wall((i, 1 - opposite, 1, 0)))

    def test_youngest_collision_and_trail_on_every_message_plane(self):
        # One packet per plane. Three charges converge, leaving the youngest.
        # The next packet tests the second departure in a three-substep walk.
        for level in range(1, len(self.s.timers)):
            ca = Decoder(self.s, phase=0)
            center = (2, 0, 4, 4)
            for field in ca.fields[level]:
                field.update(
                    {center: {3: 1}, (2, 0, 5, 4): {2: 1}, (2, 0, 4, 5): {1: 1}}
                )
            ca.push({})
            self.assertEqual(ca.fields[level][0], {center: {2: 1}})

            ca = Decoder(self.s, phase=0)
            for field in ca.fields[level]:
                field.update({(2, 0, 7, 3): {0: 1}, (2, 0, 3, 4): {0: 1}})
            for _ in range(4):
                ca.push({})
            charges, *messages = ca.fields[level]
            self.assertEqual(set(charges), {(2, 0, 4, 3), (2, 0, 2, 3)})
            for field in messages:
                for u in (4, 5, 6):
                    self.assertEqual(field.get((2, 0, u, 3)), {4: 1}, (level, u))

    def test_transverse_pair_injected_after_split(self):
        # One endpoint on each half. The physical split has already happened.
        # The 12-tick plane runs out of time. The 36-tick plane still needs
        # the transverse links to carry the second charge across and cancel.
        g = self.s.geom
        for c in g.contacts[:2]:
            t = c.stop + 1
            s = 1 - c.axis
            packet = vertices(g, [(t, c.a, s, 9, 2), (t, c.b, s, 9, 5)])
            for phase in range(3):
                ca = Decoder(self.s, phase)
                ca.t = t
                crossed = False
                for j in range(56):
                    ca.push(dict.fromkeys(packet, 1) if not j else {})
                    charges = ca.fields[2][0]
                    if j == 19:
                        self.assertEqual({q[0] for q in charges}, {c.a, c.b})
                        # Exactly one drift on promotion, even when the
                        # lower plane expires on this very drift tick.
                        x = 10 if (t + j + phase - 1) % 3 == 0 else 9
                        self.assertEqual({q[2] for q in charges}, {x})
                    if len(charges) == 2 and all(q[0] == c.a for q in charges):
                        crossed = True
                self.assertTrue(crossed)
                self.assertEqual(ca.reached, [1, 1, 1, 0])
                self.assertEqual(ca.residual(), (0, 0))
                self.assertFalse(any(ca.output) or ca.rejected)

    def test_signed_seam_decisions(self):
        # Logical columns a,b,d,e,g,i,k,m,o,q of NARROW, independent of
        # the choice of a zero label for each connected component.
        expected = (576, 16, 64, 18, 16, 4, 16, 8, 16, 512)
        g = self.s.geom
        for k, (c, mask) in enumerate(zip(g.contacts, expected, strict=True)):
            cases = []
            offsets = (1, 327, 162, 163, 219, 220) if k == 0 else (1, 327)
            for j in offsets:
                hits = vertices(g, [(c.start + j, c.a, c.axis, 17, 4)])
                cases.append((hits, mask if j < 163 else 0))
            wrong, ca = batch(self.s, cases)
            # The last virtual wall pays the old lip at 162. Only 163
            # and 219 reject. At 220 the real split wins over expiry.
            self.assertEqual(ca.rejected, 0b011000 if not k else 0)
            self.assertEqual(ca.seam, 0b000100 if not k else 0)
            self.assertEqual(wrong & ~ca.rejected, 0)
            self.assertEqual(ca.residual(), (0, 0))

    def test_ancestry_and_deletion_in_a_busy_decoder(self):
        # Packed bits 0 and 1 run separately, bit 2 takes their union.
        # Once the pinned charge reaches the last plane, inject short
        # groups on the same patch, including one after rejection.
        g = self.s.geom
        ca = Decoder(self.s, phase=0)
        ca.t = 10
        events = {
            10: (0, 9, 0b101),
            73: (0, 1, 0b110),
            87: (0, 6, 0b110),
            88: (0, 11, 0b110),
            123: (0, 9, 0b110),
            124: (0, 10, 0b110),
            179: (1, 1, 0b110),
        }
        while ca.t <= 200:
            t = ca.t
            hits = {}
            if t in events:
                sector, x, bits = events[t]
                (v,) = vertices(g, [(t, 2, sector, x, 4)])
                hits[v] = bits
            ca.push(hits)
            sources = set()
            for level, fields in enumerate(ca.fields):
                for field in fields:
                    for (life, sec, u, v), ages in field.items():
                        for age, bits in ages.items():
                            born = t - self.s.delta[level] - age
                            self.assertIn(born, events)
                            sector, x, owner = events[born]
                            self.assertEqual((life, sec, bits), (2, sector, owner))
                            self.assertTrue(0 <= age < self.s.timers[level])
                            self.assertLessEqual(
                                max(abs(u - x), abs(v - 4)), 4 * (t - born)
                            )
                            if field is fields[0]:
                                self.assertNotIn(born, sources)
                                sources.add(born)
            # The old packet remains pinned through the final plane.
            self.assertEqual(10 in sources, t < 173)
            self.assertEqual(ca.rejected, 0 if t < 173 else 0b101)
            for bits in ca.output:
                self.assertEqual(bits.bit_count() % 2, 0)
        self.assertEqual(ca.residual(), (0, 0))
        self.assertEqual(ca.reached, [7, 7, 5, 5])
        masks = [
            sum((bits >> lane & 1) << i for i, bits in enumerate(ca.output))
            for lane in range(3)
        ]
        # The rejected singleton pays only its tap, which depends on the
        # gauge. The accepted low-edge exits have fixed physical signs.
        old = g.phi[vertices(g, [(10, 2, 0, 9, 4)])[0]]
        self.assertEqual(masks, [old, 18 ^ 64, old ^ 18 ^ 64])
