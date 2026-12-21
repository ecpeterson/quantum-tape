"""Joined checks, adaptive timing, retry control and parity-phase observables."""

from importlib.util import find_spec
import json
from math import sqrt
from pathlib import Path
from random import Random
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(find_spec("stim") and find_spec("numpy"), "walking dependencies")
class PairTests(unittest.TestCase):
    def test_matching_open_probes_cancel_before_decoding(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import part

        w = part(3, "WAIT")
        end = len(w.pos) - len(w.outputs)
        t = Tape(3)
        t.add(w, 0, ((end,), 0), True)
        t.add(w, w.rows, ((0, 1), 0), True)
        self.assertEqual(t.hits, {(0, end + 1)})
        self.assertEqual(t.address(1, 0), (0, end))
        self.assertEqual(t.solve(through=w.rows - 1).hits, 0)
        self.assertEqual(t.solve(through=w.rows).hits, 1)
        self.assertEqual({b for _, (b, i) in t.neighbors((0, end), None)}, {0, 1})
        with self.assertRaisesRegex(ValueError, "unconnected"):
            Tape(3).add(w, w.rows, ((), 0))

    def test_noiseless_program_and_injected_seam_on_both_branches(self):
        from php.walk_pair import Run

        for coin in (0, 1):
            for fault in (None, "YY"):
                run = Run(3, 0, 119, fault=fault)
                r = run.execute(verify=True, record=True, coin=coin)
                self.assertEqual((r["raw"], r["decision"]), (coin ^ int(bool(fault)), coin))
                self.assertEqual((r["cx_count"], r["laps"], r["checked"]), (2, 37, 16))
                self.assertLess(r["ready"], r["deadline"])
                self.assertEqual(r["hit_count"], 2 if fault else 0)
                self.assertAlmostEqual(r["fidelity"], 1)
                # Only the two sets of terminal probes remain open.
                self.assertEqual({k[0] for k in run.tape.ports}, {37 * run.lap})
                self.assertEqual(len(run.tape.ports), 10 * (3**2 - 1))

    def test_reject_first_batch_and_carry_first_cx(self):
        from php.walk_pair import Run, _draws

        def reject_first(d, p, rng, names):
            # Logical test fixture. Flip F1's X report on the first
            # CHECK and leave all memory and the second batch ideal.
            nonlocal used
            draws = _draws(d, p, rng, names)
            if not used and "CHECK" in names:
                draws[names.index("CHECK")] = ((), 1 << 10)
                used = True
            return draws

        for limit in (1, 2):
            used = False
            with patch("php.walk_pair._draws", side_effect=reject_first):
                run = Run(3, 0, 19)
                r = run.execute(limit=limit, verify=True)
            self.assertEqual(r["cx_count"], limit)
            self.assertEqual(r["attempts"][0]["syndrome"], 1)
            self.assertEqual(r["attempts"][0]["names"][-1], "REJECT")
            self.assertEqual([i for i, (_, op) in enumerate(run.segments) if op == "CX"], [34])
            if limit == 1:
                self.assertTrue(r["exhausted"])
                self.assertNotIn("fidelity", r)
            else:
                self.assertAlmostEqual(r["fidelity"], 1)
                self.assertEqual((r["laps"], r["checked"]), (72, 32))
                self.assertEqual(r["attempts"][1]["names"][-1], "PORT")

    def test_all_sixteen_check_outcomes(self):
        from php.walk_pair import read_check

        for i in range(16):
            packets = [0] * 35
            packets[32] = i << 10
            for coin in (0.0, 0.31, 0.999):
                self.assertEqual(read_check(packets, 17, coin), i)

    def test_score_against_basis_state_contraction(self):
        """Compute the normalized Choi overlap explicitly on all 32 inputs."""
        from php.walk_pair import score

        def apply(v, frame):
            sign = (-1) ** ((v & (frame >> 5)).bit_count())
            return v ^ (frame & 31), sign

        rng = Random(104)
        w = (1 + 1j) / sqrt(2)
        nonzero = 0
        for i in range(256):
            a, j, x, port = [rng.randrange(2) for _ in range(3)] + [rng.randrange(4)]
            # Include nonorthogonal returns as well as general Pauli errors.
            data = rng.randrange(1024) if i % 2 else rng.choice((0, 16, 512, 528))
            end = rng.randrange(1024) if i % 2 else rng.choice((0, 16, 544, 560))
            vec = [complex(rng.random(), rng.random()) for _ in range(2)]
            norm = sqrt(sum(abs(v) ** 2 for v in vec))
            r = SimpleNamespace(amplitudes=[v / norm for v in vec], x=x, fidelity=None)
            physical_zz = a ^ x ^ (port & 1) ^ ((data >> 4) & 1)
            trace = 0j
            for k in range(32):
                bit = ((k >> 4) ^ k) & 1
                v, sign = apply(k ^ ((k & 1) << 4), data)
                y = v >> 4
                q = y ^ physical_zz
                amp = (
                    sign * r.amplitudes[q ^ (port & 1)] * (-1) ** ((port >> 1) * q) * 1j ** (j * y)
                )
                z, correction = apply(v ^ ((v & 1) << 4), end)
                if z == k:
                    trace += amp * correction * w.conjugate() ** bit
            expected = 2 * abs(trace / 32) ** 2
            nonzero += expected > 1e-8
            self.assertAlmostEqual(score(r, a, j, data, port, end)["fidelity"], expected)
        self.assertGreater(nonzero, 40)

    def test_memory_example_has_a_two_fault_explanation(self):
        from php.walk_filter_witness import _force
        from php.walk_pair_parts import noisy, part
        from php.walk_pair_graph import Tape
        from php.walk_box_decoder import Boxes

        errors = [(628, "DEPOLARIZE2", (673, 728), "ZZ"), (630, "MX", (505,), "F")]
        draw = _force(noisy(7, "WAIT", 0.001), errors)
        self.assertEqual(draw, ((24977, 24980, 25216), 0))
        piece = part(7, "WAIT")
        t = Tape(7)
        t.add(piece, 0, draw, True)
        result = t.solve(record=True)
        self.assertEqual((result.pending, result.word), (0, 32))
        self.assertEqual([b["hits"] for b in result.history["boxes"]], [[0, 1], [2]])
        bare = Boxes(piece.pos, piece.edges, period=t.period, trace=True)
        repair, left, _ = bare.decode(draw[0], t.scales, prefer_count=True)
        self.assertEqual((repair, left), (0, []))


class SavedTraceTests(unittest.TestCase):
    def test_saved_records(self):
        data = json.loads((ROOT / "docs/walk-pair-traces.json").read_text())
        runs = {r["id"]: r for r in data["runs"]}
        for r in runs.values():
            hits = r["hits"]
            self.assertEqual(r["checked"], 16 * len(r["attempts"]))
            self.assertEqual(len(hits), r["hit_count"])
            self.assertEqual(r["pending"], 0)
            self.assertEqual(
                sorted(h for g in r["boxes"] for h in g["hits"]), list(range(len(hits)))
            )
            parity = r["raw"]
            for g in r["boxes"]:
                self.assertLessEqual(max(hits[h][0] for h in g["hits"]), g["at"])
                if g["selector"]:
                    self.assertLessEqual(g["at"], r["ready"])
                    parity ^= 1
            self.assertEqual(parity, r["decision"])
        self.assertEqual([a["syndrome"] for a in runs["retry"]["attempts"]], [11, 0])
        self.assertEqual(runs["retry"]["laps"], 72)
        self.assertEqual(runs["memory"]["residual"], 32)
        self.assertEqual(runs["memory"]["fidelity"], 0)
        self.assertEqual(runs["seam"]["decision"], runs["noise"]["decision"])
        self.assertNotEqual(runs["seam"]["raw"], runs["noise"]["raw"])
        self.assertEqual(
            set(map(tuple, runs["noise"]["hits"])) ^ set(map(tuple, runs["seam"]["hits"])),
            {(3905, 66, 30), (3905, 66, 32)},
        )
