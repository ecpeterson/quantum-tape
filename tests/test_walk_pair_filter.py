"""Physical cancellation, support bounds and the link to the hierarchy."""

from importlib.util import find_spec
from itertools import combinations, chain
from pathlib import Path
from shutil import which
import json
import unittest


class SavedAuditTests(unittest.TestCase):
    """Check the hypotheses and witnesses reported in the finite audit."""

    docs = Path(__file__).resolve().parents[1] / "docs"

    def test_template_limits(self):
        results = json.loads((self.docs / "walk-pair-cover.json").read_text())
        for d, entry in results["distances"].items():
            self.assertEqual(len(entry["templates"]), 15)
            for piece in entry["templates"]:
                with self.subTest(d=d, name=piece["template"]):
                    self.assertLessEqual(piece["max_raw_diameter"], 2)
                    self.assertEqual(sum(piece["arity"][:4]), piece["signatures"])
                    self.assertEqual(piece["uncovered_at_entry"], len(piece["uncovered"]))
            self.assertEqual(entry["uncovered"], 176 if d == "5" else 0)

    def test_projected_cycles(self):
        results = json.loads((self.docs / "walk-pair-distance.json").read_text())
        signs = 0
        for row in results["templates"] + results["joins"]:
            with self.subTest(name=row["template"]):
                self.assertLessEqual(row["max_time_span"], 1)
                for sector in row["projections"]:
                    self.assertEqual(sector["invisible_mask"], 0)
                    self.assertLessEqual(max(map(int, sector["endpoint_counts"])), 2)
                    for sign in sector["signs"]:
                        odd = set()
                        mask = 0
                        for u, v, label in sign["projected_cycle"]:
                            odd.symmetric_difference_update((u, v))
                            mask ^= label
                        self.assertFalse(odd)
                        self.assertTrue(mask & (1 << sign["bit"]))
                        self.assertEqual(len(sign["projected_cycle"]), sign["lower_bound"])
                        self.assertEqual(sign["lower_bound"], 7)
                        signs += 1
        self.assertEqual(signs, 54)


@unittest.skipUnless(find_spec("stim") and find_spec("numpy"), "walking dependencies")
class PhysicalFilterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from php.walk_pair_parts import part

        cls.memory = part(7, "WAIT")

    def solve(self, ids, *, policy="pairs", through=None):
        from php.walk_pair_graph import Tape

        t = Tape(7, policy=policy)
        t.add(self.memory, 0, (ids, 0), True)
        return t.solve(through=through, record=True)

    def test_five_hits_at_end_of_memory_lap(self):
        from php.walk_pair_filter import explain, links
        from php.walk_pair_graph import Lookup, Tape

        group = (24977, 24980, 25216)
        all_hits = (24729, 24967, *group)
        tape = Tape(7)
        tape.add(self.memory, 0, (all_hits, 0), True)
        tri = frozenset((0, v) for v in group)
        near = links(tape, tape.hits, Lookup(tape.raw))
        self.assertTrue(all(near[v] == tri for v in tri))
        self.assertEqual(
            explain(tape, tri),
            ((frozenset({(0, 24977)}), 0), (frozenset({(0, 24980), (0, 25216)}), 0)),
        )
        self.assertEqual(self.solve(all_hits, policy="guard").word, 32)
        result = self.solve(all_hits)
        self.assertEqual((result.replacements, result.word, result.forwarded), (1, 0, 0))

    def test_two_errors_with_cancelled_middle_report(self):
        from php.walk_filter_witness import _force
        from php.walk_pair_parts import noisy

        c = noisy(7, "WAIT", 0.001)
        a = (33, "DEPOLARIZE2", (174, 231), "XX")
        b = (34, "DEPOLARIZE2", (232, 175), "XX")
        self.assertEqual(_force(c, [a]), ((1236, 1240), 0))
        self.assertEqual(_force(c, [b]), ((1240, 1485), 0))
        hits, mask = _force(c, [a, b])
        self.assertEqual((hits, mask), ((1236, 1485), 0))
        self.assertEqual(self.solve(hits, policy="guard").word, 1)
        self.assertEqual(self.solve(hits, policy="bare").word, 0)
        r = self.solve(hits)
        self.assertEqual((r.word, r.forwarded, r.replacements), (0, 0, 1))

    def test_hidden_partner_and_shared_port(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import Part
        from php.walk_stream_channels import Book

        # The second mechanism is entirely hidden. The shared detector
        # names the very same physical check at exit and entry.
        port = ((2, 2),)
        before = Part("a", 1, [(0, 0, 1), (1, 1, 1)], (), port, [], Book(2, [((0, 1), 9)]))
        after = Part("b", 1, [(0, 1, 1)], port, (), [], Book(1, [((0,), 3)]))
        tape = Tape(7, policy="pairs")
        tape.add(before, 0, ((0, 1), 9))
        tape.add(after, 1, ((0,), 3))
        self.assertEqual(tape.hits, {(0, 0)})
        r = tape.solve(record=True)
        self.assertEqual((r.word, r.forwarded), (9 ^ (3 << 14), 0))

    def test_every_pair_of_small_signed_patterns(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import Part
        from php.walk_stream_channels import Book

        # Include adjacent components, periodic wrap and two co-located
        # detector IDs. No assumption about logical sign uniqueness here.
        pos = [(i // 3, (55 + i // 2) % 56, i % 2) for i in range(18)]
        pos[1] = pos[0]
        records = []
        for k in range(1, 5):
            for ids in combinations(range(10), k):
                if ids[-1] - ids[0] <= 4 and all(
                    abs(pos[i][0] - pos[j][0]) <= 2 for i, j in combinations(ids, 2)
                ):
                    records.append((ids, len(records)))
        records.extend([((13, 14), 300), ((16, 17), 301)])
        book = Book(len(pos), records)
        piece = Part("artificial", 10, pos, (), (), [], book)
        t = Tape(7, policy="pairs")
        t.add(piece, 0, ((), 0))
        patterns = [set(ids) for ids, _ in records]
        for active in chain(patterns, (a ^ b for a, b in combinations(patterns, 2))):
            t.hits = {(0, h) for h in active}
            self.assertEqual(t.solve(record=True).forwarded, 0)

    def test_do_not_consume_a_partial_record(self):
        # One intact mechanism is only partly visible at comparison 1.
        hits = (262, 286, 500)
        early = self.solve(hits, through=1)
        self.assertEqual(early.forwarded, 2)
        self.assertEqual(early.word, 32)
        r = self.solve(hits, through=13)
        self.assertEqual((r.forwarded, r.word), (0, 0))

    @unittest.skipUnless(which("c++"), "C++17 for cover check")
    def test_isolated_replacement_preserves_survivors_and_can_hurt(self):
        from php.walk_filter_witness import _force
        from php.walk_pair_parts import noisy, part
        from php.walk_pair_cover import uncovered
        from php.walk_pair_graph import Tape

        draw = _force(
            noisy(7, "WAIT", 0.001),
            [(32, "DEPOLARIZE2", (735, 680), "YY"), (53, "DEPOLARIZE2", (789, 732), "IX")],
        )
        self.assertEqual(draw, ((1217, 1220, 1947), 1))
        for policy, word in (("bare", 0), ("isolated", 0), ("pairs", 1), ("guard", 1)):
            self.assertEqual(self.solve(draw[0], policy=policy).word, word)
        p = part(5, "WAIT")
        ids = (83, 86, 87, 92)
        self.assertIn(ids, uncovered(5, p))
        for policy in ("bare", "isolated"):
            tape = Tape(5, policy=policy)
            tape.add(p, 0, (ids, 0))
            self.assertEqual(tape.solve().forwarded, 4)

    def test_matched_recording(self):
        data = json.loads(
            (Path(__file__).resolve().parents[1] / "docs/walk-pair-traces.json").read_text()
        )
        runs = {r["id"]: r for r in data["runs"]}
        before, after = runs["memory"], runs["repair"]
        self.assertEqual(before["hits"], after["hits"])
        self.assertEqual(before["attempts"], after["attempts"])
        self.assertEqual((before["residual"], after["residual"]), (32, 0))
        self.assertAlmostEqual(after["fidelity"], 1.0)
        self.assertEqual(after["ready"], 35 * 112 + 64)
        self.assertEqual(after["checked"], 16)
