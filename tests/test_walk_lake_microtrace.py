"""Motion-level observation of the timed walking decoder."""

import unittest
from collections import defaultdict
from importlib.util import find_spec

HAVE = all(find_spec(k) for k in ("stim", "numpy", "pymatching"))
if HAVE:
    from php.walk_lake_overlap import Decoder
    from php.walk_lake_patient import Calendar
    from php.walk_lake_patient_seam import address
    from php.walk_lake_patient_witness import _position


@unittest.skipUnless(HAVE, "walking dependencies")
class MicrotraceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Calendar.scaled(7).schedule()

    def compare(self, schedule, hits, phase=0):
        """All four fields and the frame must match at every comparison."""
        edges, states = [], {}
        arrivals = defaultdict(list)
        frame = 0

        def trace(event, **data):
            nonlocal frame
            t, k, sub = (data[name] for name in ("t", "k", "sub"))
            if event == "edge":
                edges.append(data)
                if data["mask"] is not None:
                    frame ^= data["mask"]
                if sub and data["kind"] in ("move", "in"):
                    arrivals[data["dst"]].append(data["age"])
                return
            self.assertEqual(event, "state")
            self.assertNotIn((t, k, sub), states)
            fields = states[t, k, sub] = data["fields"]
            # Reconstruct each substep by XORing every recorded destination,
            # including holds and arrivals, and choosing the youngest age.
            self.assertEqual(
                fields[0],
                {q: {min(a): 1} for q, a in arrivals.items() if len(a) % 2},
            )
            arrivals.clear()

        plain = Decoder(schedule, phase)
        traced = Decoder(schedule, phase, trace=trace)
        plain.t = traced.t = min(hits)
        for t in range(min(hits), max(hits) + schedule.delta[-1] + 1):
            for v, bits in hits.get(t, {}).items():
                if bits:
                    frame ^= schedule.geom.phi[v]
            plain.push(hits.get(t, {}))
            traced.push(hits.get(t, {}))
            self.assertEqual(frame, sum(b << i for i, b in enumerate(plain.output)))
            for name in (
                "fields",
                "output",
                "reached",
                "received",
                "rejected",
                "seam",
                "prepared",
                "read",
            ):
                self.assertEqual(getattr(plain, name), getattr(traced, name))
            for k, fields in enumerate(plain.fields):
                if any(fields) or (t, k, 3) in states:
                    self.assertIn((t, k, 1), states)
                    self.assertIn((t, k, 2), states)
                    self.assertEqual(fields, states[t, k, 3])
        self.assertEqual(traced.residual(), (0, 0))
        self.assertFalse(arrivals)
        return edges, states

    def test_three_substeps_and_message_tail(self):
        s = Calendar.scaled(17).schedule()
        points = [_position(17, 0, u) for u in (6, 8, 9, 11)]
        hits = {10: {s.geom.vertex(10, 36 + x, y): 1 for x, y in points}}
        edges, states = self.compare(s, hits)
        self.assertEqual(
            [(e["t"], e["age"]) for e in edges if e["kind"] == "up"],
            [(17, 7), (17, 7)],
        )
        self.assertEqual(
            [sorted(q[2] for q in states[24, 1, j][0]) for j in (1, 2, 3)],
            [[4, 10], [4, 9], [4, 8]],
        )
        # After the upper collision its messages are still present.
        self.assertFalse(states[26, 1, 1][0])
        self.assertTrue(all(states[26, 1, 1][1:]))
        self.assertFalse(any(states[28, 1, 3]))

    def test_lips_and_newborn_cancellation(self):
        g = self.s.geom
        hits = {
            10: {g.vertex(10, x, y): 1 for x, y in ((1, 1), (6, 2), (10, 2))},
            11: {g.vertex(11, 10, 2): 1},
        }
        edges, states = self.compare(self.s, hits, phase=1)
        self.assertEqual(
            sorted(
                e["kind"]
                for e in edges
                if e["t"] == 11
                and e["sub"] == 0
                and e["dst"] is not None
                and e["dst"][0] == 1
            ),
            ["hold", "in"],
        )
        self.assertEqual(len(states[11, 0, 1][0]), 2)
        self.assertEqual(
            {e["kind"]: e["mask"] for e in edges if e["mask"] is not None},
            {"low": g.lip(0, 0, -1, 10), "high": g.lip(0, 0, 1, 10)},
        )

    def test_split_wall_and_terminal_receiver(self):
        c = self.s.geom.contacts[0]
        x, y, _ = address(self.s.geom, c)
        for j, k, subtime, kind, label in (
            (1, 1, 8, "exit", 576),
            (100, 4, 263, "exit", 576),
            (163, 4, 326, "reject", None),
            (302, 2, 347, "exit", 0),
        ):
            t = c.start + j
            edges, states = self.compare(self.s, {t: {self.s.geom.vertex(t, x, y): 1}})
            expected = (c.start + subtime, k, kind, label)
            self.assertEqual(
                [
                    (e["t"], e["k"], e["kind"], e["mask"])
                    for e in edges
                    if e["kind"] in ("exit", "reject")
                ],
                [expected],
            )
            if j == 302:
                # A subsequent clean() must not mutate the preceding snapshot.
                self.assertTrue(states[c.start + 346, k, 3][0])
                self.assertFalse(states[c.start + 347, k, 1][0])

    def test_no_ambiguous_multi_shot_trace(self):
        ca = Decoder(self.s, trace=lambda *args, **kw: None)
        with self.assertRaisesRegex(ValueError, "single shot"):
            ca.push({self.s.geom.vertex(0, 1, 1): 3})
