"""Physical source checks at the walking CSS boundary."""

import unittest
from functools import lru_cache
from importlib.util import find_spec
from unittest.mock import patch

HAVE = all(find_spec(k) for k in ("stim", "numpy", "pymatching"))
if HAVE:
    import numpy as np
    import stim

    from php.walk_circuit import checks, data_sites, emit_round, step
    from php.walk_faults import _wire
    from php.walk_lake_overlap import Decoder
    from php.walk_lake_patient import Calendar
    from php.walk_lake_source_check import audit as audit_source
    from php.walk_lake_source_graph import check_graph
    from php.walk_lake_sources import (
        _circuit,
        _matching,
        _t_preparation,
        rounds,
        sample,
    )
    from php.walk_tip_audit import basis


@unittest.skipUnless(HAVE, "walking dependencies")
class SourceTests(unittest.TestCase):
    def test_matching_edge_lifts_and_fault_comparators(self):
        """Check the open matcher after graph projection and parallel merges."""
        for d in (3, 5, 7, 9, 13):
            for kind, stats in audit_source(d).items():
                with self.subTest(d=d, kind=kind):
                    self.assertGreater(stats["edges"], 0)
                    self.assertLess(stats["ratio"], 3)
                    self.assertLessEqual(stats["max_hits"], 4)

    def test_reference_graph(self):
        for d in (3, 5, 7, 9, 13):
            for kind, stats in audit_source(d, reference=True).items():
                with self.subTest(d=d, kind=kind):
                    self.assertEqual(stats["ratio"], 1)
                    self.assertLessEqual(stats["max_hits"], 4)

    def test_reject_bad_source_lift(self):
        # Leave the internal syndrome and cost alone but corrupt the port.
        c, ports = _circuit(5, "T", 0.001, 0.0001, 0)
        graph = _matching(5, "T", 0.001, 0.0001)
        changed = graph.edges()
        changed[0][2]["fault_ids"] = set(range(graph.num_fault_ids))
        with (
            patch.object(graph, "edges", return_value=changed),
            self.assertRaisesRegex(ValueError, "intact lift"),
        ):
            check_graph(c, ports, graph)
        with (
            patch.object(graph, "edges", return_value=changed),
            patch("php.walk_lake_sources._projected_matching", return_value=graph),
            self.assertWarnsRegex(RuntimeWarning, "intact lift"),
        ):
            rebuilt = _matching.__wrapped__(5, "T", 0.001, 0.0001)
        self.assertEqual(check_graph(c, ports, rebuilt)["ratio"], 1)

    def test_reference_source_delivery(self):
        from php.walk_lake_pair import Run

        # Bypass only the graph cache. Both launches must reach the live
        # handoff, including retry, with the unit-cost graph.
        uncached = lru_cache(maxsize=2)(_matching.__wrapped__)
        with (
            patch("php.walk_lake_sources._matching", uncached),
            patch(
                "php.walk_lake_sources._projected_matching",
                side_effect=ValueError("unavailable"),
            ),
            self.assertWarnsRegex(RuntimeWarning, "unit-cost"),
        ):
            out = Run(p=2e-6, seed=1, strike=True).execute()
        self.assertTrue(out["released"])
        self.assertEqual([r["syndrome"] for r in out["attempts"]], [3, 0])
        self.assertAlmostEqual(out["fidelity"], 1)

    def test_inclusive_initial_checks(self):
        """Insert one Z per shot directly after each nonseed top RX reset."""
        for d in (3, 5, 7, 9, 17):
            with self.subTest(d=d):
                sites = data_sites(d) - {(1, 1)}
                # Link the physical source's basis pattern to the line proof.
                self.assertEqual(
                    _t_preparation(d), {q: basis("inclusive", *q) for q in sites}
                )
                live = _circuit(d, "T", 0, 0, 0)
                # Reproduce the old row-only preparation without caching it.
                old = {q: basis("row", *q) for q in sites}
                with patch("php.walk_lake_sources._t_preparation", return_value=old):
                    original = _circuit.__wrapped__(d, "T", 0, 0, 0)
                for (circuit, ports), expected in ((original, 0), (live, 1)):
                    end = next(
                        i for i, op in enumerate(circuit) if i and op.name == "TICK"
                    )
                    sim = stim.FlipSimulator(
                        batch_size=d - 1, disable_stabilizer_randomization=True
                    )
                    sim.do(circuit[:end])
                    for i in range(1, d):
                        sim.set_pauli_flip(
                            "Z",
                            qubit_index=_wire(d, (2 * i + 1, 1)),
                            instance_index=i - 1,
                        )
                    sim.do(circuit[end:])
                    hits = sim.get_detector_flips().T
                    n = circuit.num_detectors - len(ports)
                    first = n - (rounds(d, "T") - 1) * len(ports)
                    self.assertTrue(np.all(hits[:, :first].sum(axis=1) == expected))
                    self.assertFalse(hits[:, first:].any())
                    x, z = sim.get_observable_flips()
                    self.assertFalse(x.any())
                    self.assertTrue(z.all())
                    if not expected:
                        continue
                    # The first pair of sites still has an ambiguous syndrome
                    # near the exposed seed. Check recovery outside that pair.
                    prediction = _matching(d, "T", 0.001, 0.0001).decode_batch(
                        hits[:, :n].copy()
                    )
                    self.assertTrue(prediction[2:, 1].all())
                    self.assertFalse(prediction[:, 0].any() or prediction[:, 2:].any())

    def test_clean_and_unprotected_seed(self):
        for kind in ("T", "Y"):
            for shot in sample(7, kind, 0, 20, shots=8):
                self.assertEqual(shot.rounds, 8 if kind == "T" else 16)
                self.assertFalse(shot.internal or shot.reject)
                self.assertFalse(shot.raw_x or shot.raw_z or shot.raw_checks)
                self.assertFalse(shot.x or shot.z or shot.checks)
        for shot in sample(7, "T", 0, 20, shots=8, seed_z=1):
            self.assertFalse(shot.internal or shot.reject)
            self.assertEqual((shot.x, shot.z, shot.checks), (0, 1, ()))

    def test_noisy_batch(self):
        for d, kind in ((7, "T"), (7, "Y"), (9, "Y")):
            batch = sample(d, kind, 0.001, 20, shots=128)
            self.assertEqual(len(batch), 128)
            self.assertTrue(any(shot.internal for shot in batch))
            self.assertTrue(any(shot.raw_checks for shot in batch))
            self.assertTrue(any(shot.correct_checks for shot in batch))
            self.assertTrue(any(shot.checks for shot in batch))
            for shot in batch:
                self.assertFalse(shot.reject)
                self.assertTrue(set(shot.checks) <= checks(d).keys())
                if kind == "Y":
                    self.assertFalse(shot.raw_x or shot.correct_x)

    def test_departure_probes_equal_first_walking_comparisons(self):
        """Replace the artificial probes by the next six gate layers.

        The full joint distribution, including internal detectors and
        logical signs, must be unchanged when the next round is clean.
        """
        d = 7
        g = step(d)
        ids = {q: _wire(d, q) for q in data_sites(d) | g.reset.keys()}
        for kind in ("T", "Y"):
            c, ports = _circuit(d, kind, 0.001, 0.0001, 0)
            self.assertEqual(c.num_ticks, 6 * rounds(d, kind))
            self.assertEqual(ports, tuple(sorted(checks(d))))
            join = len(c) - len(ports) - 1
            self.assertEqual(c[join].name, "MPP")
            continued = c[:join]
            n = continued.num_measurements
            record = emit_round(continued, ids, g)
            for i, q in enumerate(ports):
                old = [
                    t.value + c.num_measurements for t in c[join + 1 + i].targets_copy()
                ]
                self.assertEqual(old[-1], n + i)
                now = old[:-1] + [record[v] for v in g.contract[q]]
                continued.append(
                    "DETECTOR",
                    [stim.target_rec(j - continued.num_measurements) for j in now],
                )
            self.assertEqual(c.detector_error_model(), continued.detector_error_model())

    def test_single_source_faults_into_lake(self):
        """Pass every distinct circuit signature through idle F2 at d=7."""
        d, t, slot = 7, 10, 2
        s = Calendar.scaled(d).schedule()
        g = s.geom

        def bits(column):
            return int.from_bytes(np.packbits(column, bitorder="little"), "little")

        for kind in ("T", "Y"):
            c, ports = _circuit(d, kind, 0.001, 0.0001, 0)
            n = c.num_detectors - len(ports)
            model = c.detector_error_model()
            events = np.zeros((model.num_errors, c.num_detectors), np.uint8)
            signs = np.zeros((model.num_errors, 2), np.uint8)
            for i, term in enumerate(row for row in model if row.type == "error"):
                for tgt in term.targets_copy():
                    field = events if tgt.is_relative_detector_id() else signs
                    field[i, tgt.val] ^= 1
            prediction = _matching(d, kind, 0.001, 0.0001).decode_batch(events[:, :n])
            departure = events[:, n:] ^ prediction[:, 2:]
            x, z = map(bits, (signs ^ prediction[:, :2]).T)
            hits = {
                g.vertex(t, slot * (d + 1) + u // 2, v // 2): bits(col)
                for (u, v), col in zip(ports, departure.T, strict=True)
                if col.any()
            }
            for phase in range(s.period):
                ca = Decoder(s, phase)
                ca.run({t: hits})
                self.assertEqual(ca.rejected, 0)
                self.assertFalse(any(ca.residual()))
                if kind == "Y":
                    # For a +Y launch only the XOR of the two low-line
                    # discrepancies matters. T has unprotected growth.
                    residual = x ^ z
                    for axis in (0, 1):
                        mask = g.lip(slot, axis, -1, t) ^ g.lip(slot, axis, 1, t)
                        self.assertNotEqual(mask, 0)
                        residual ^= ca.output[mask.bit_length() - 1]
                    self.assertEqual(residual.bit_count(), 0)
