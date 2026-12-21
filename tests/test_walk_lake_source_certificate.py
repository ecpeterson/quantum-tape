"""Attack the correction itself, even when every edge has a valid lift."""

import unittest
from importlib.util import find_spec
from itertools import combinations
from unittest.mock import patch

HAVE = all(find_spec(k) for k in ("networkx", "numpy", "pymatching", "stim"))
if HAVE:
    import numpy as np
    import pymatching

    from php.walk_circuit import checks, step
    from php.walk_lake_source_certificate import (
        OUTSIDE_COST,
        certify_long,
        checked_chain,
        decode_checked,
        edge,
        short_components,
        verify_cuts,
    )
    from php.walk_lake_source_graph import reference_matching
    from php.walk_lake_sources import _circuit, _matching, _support


def _odd(chain):
    hits = set()
    for e in chain:
        hits ^= set(e)
    return hits - {-1}


def _labels(g, chain):
    answer = set()
    for i, j in chain:
        data = g.get_boundary_edge_data(j) if i == -1 else g.get_edge_data(i, j)
        answer ^= data["fault_ids"]
    return answer


def _column(d, n):
    """Z on every row of the leftmost column after the same CSS extraction."""
    entries = list(step(d, stationary=True).contract)
    data = checks(d)
    for r in range(d):
        hits = [
            n - 3 * len(entries) + i
            for i, q in enumerate(entries)
            if data[q][0] == "X" and (1, 2 * r + 1) in data[q][1]
        ]
        yield edge(*hits) if len(hits) == 2 else (-1, hits[0])


@unittest.skipUnless(HAVE, "walking dependencies")
class SourceCertificateTests(unittest.TestCase):
    def test_global_cost_can_hide_a_logical_change(self):
        # Distinct comparison times keep the singletons and the background
        # disjoint. These are physical supports in the actual T matcher.
        for d in (11, 13):
            g = _matching(d, "T", 0.001, 0.0001)
            n, w = g.num_detectors, d * d - 1
            first, *rest = _column(d, n)
            self.assertEqual(first[0], -1)
            background = {(n - d * w + i, n - (d - 1) * w + i) for i in range(w)}
            good, bad = background | {first}, background | set(rest)
            hits = _odd(good)
            self.assertEqual(hits, _odd(bad))
            self.assertEqual(len(good), (len(hits) + 1) // 2)
            self.assertLess(len(bad) / len(good), 1 + 1 / d)
            self.assertEqual(_labels(g, good), {1})
            self.assertEqual(_labels(g, bad), set())
            self.assertTrue(short_components(good, hits))
            self.assertFalse(short_components(bad, hits))

        # Feed a bad candidate with a smaller background to the live checker.
        few = set(sorted(background)[:3])
        bad = few | set(rest)
        syndrome = np.zeros(n, dtype=np.uint8)
        syndrome[list(_odd(bad))] = 1
        with patch.object(
            g, "decode_to_edges_array", return_value=np.array(sorted(bad))
        ):
            selected, reason = checked_chain(g, syndrome)
        self.assertEqual(reason, "repaired")
        self.assertEqual(selected, few | {first})
        self.assertEqual(_labels(g, selected), {1})

    def test_long_minimum_and_missing_hint(self):
        # A long path is legitimate. Failure to certify a short component
        # must not cause a source abort or a fixed search radius.
        n = 50
        g = pymatching.Matching()
        for i in range(n - 1):
            g.add_edge(i, i + 1, fault_ids={0})
        hits = np.zeros(n, dtype=np.uint8)
        hits[0] = hits[-1] = 1
        chain, reason = checked_chain(g, hits)
        self.assertEqual(reason, "cuts")
        self.assertEqual(len(chain), n - 1)
        for proposal in (np.array([[0, 1]]), np.array([[0, n - 1]])):
            with patch.object(g, "decode_to_edges_array", return_value=proposal):
                self.assertEqual(checked_chain(g, hits), (chain, "repaired"))
        with patch.object(g, "decode_to_edges_array", side_effect=OverflowError):
            self.assertEqual(checked_chain(g, hits), (chain, "repaired"))

    def test_boundaries_do_not_subsidize_one_another(self):
        # The virtual boundary belongs in the optimization, never in the
        # counting of physically connected short components.
        many = {(-1, i) for i in range(20, 120)}
        long = {(i, i + 1) for i in range(19)} | {(-1, 19)}
        self.assertFalse(short_components(many | long, _odd(many | long)))
        self.assertFalse(short_components({(0, 1), (1, 2), (0, 2)}, set()))

    def test_checker_independent_of_optimizer(self):
        # Enumerate every join of a small nonbipartite graph with
        # boundary edges and a separate closed component.
        edges = [(-1, 0), (-1, 2), (0, 1), (1, 2), (0, 2), (2, 3), (4, 5)]
        joins = [set(c) for k in range(len(edges) + 1) for c in combinations(edges, k)]
        for j, hint in enumerate(joins):
            hits = _odd(joins[(23 * j + 7) % len(joins)])
            got, levels = certify_long(edges, hint, hits)
            costs = {e: 1 if e in hint else OUTSIDE_COST for e in edges}
            self.assertTrue(verify_cuts(costs, got, hits, levels))
            self.assertFalse(verify_cuts(costs, got, hits, {**levels, 0: 10000}))
            feasible = [s for s in joins if _odd(s) == hits]
            minimum = min(sum(costs[e] for e in s) for s in feasible)
            self.assertEqual(sum(costs[e] for e in got), minimum)
            for other in feasible:
                if sum(costs[e] for e in other) > minimum:
                    self.assertFalse(verify_cuts(costs, other, hits, levels))

    def test_predictions_on_source_shots(self):
        for d in (5, 9):
            for kind in ("T", "Y"):
                c, ports = _circuit(d, kind, 0.001, 0.0001, 0)
                batch = c.compile_detector_sampler(seed=9821).sample(256)
                records = batch[:, : -len(ports)]
                for graph in (
                    _matching(d, kind, 0.001, 0.0001),
                    reference_matching(*_support(d, kind)),
                ):
                    predictions = decode_checked(graph, records)
                    np.testing.assert_array_equal(
                        predictions, graph.decode_batch(records)
                    )
