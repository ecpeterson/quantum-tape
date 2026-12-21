"""Noisy Bell handoff, paired cut probes and an intact cross-strip fault."""

from importlib.util import find_spec
import unittest


@unittest.skipUnless(find_spec("stim") and find_spec("numpy"), "walking dependencies")
class PairPortTests(unittest.TestCase):
    def test_open_surgery_and_comparison_count(self):
        from php.walk_pair_port import build
        from php.walk_port_rank import layout
        from php.walk_circuit import checks

        d = 3
        port = build(d)
        self.assertEqual(port.verify(), dict(signed_flows=2, determined=664, reports=964))
        p = 2 * d + 2
        self.assertEqual(port.rows, 7 * p)
        self.assertEqual(port.inputs, layout(d, "WAIT_OUT")[1])
        self.assertEqual(port.outputs, tuple(sorted((x + 5 * p, y + 2 * p) for x, y in checks(d))))
        n = d * d - 1
        self.assertEqual(port.positions[:n], [(0, *s) for s in port.inputs])
        self.assertEqual(port.positions[-n:], [(port.rows, *s) for s in port.outputs])
        self.assertEqual(port.body.num_ticks, 6 * port.rows)
        c = port.annotated()
        self.assertEqual(c.num_detectors, len(port.pos))
        self.assertEqual(c.num_observables, 2)
        self.assertEqual(sum(op.name == "MPP" for op in c), 2)
        dets, signs = c.compile_detector_sampler(seed=62).sample(16, separate_observables=True)
        self.assertFalse(dets.any() or signs.any())

    def test_elementary_probes(self):
        from php.walk_pair_port import build
        from php.walk_incidence import probe_components, ordered_signatures

        port = build(3)
        c = port.annotated(0.001)
        elementary, counts = probe_components(c.without_noise(), port.live, 3, 6 * port.rows)
        self.assertEqual(counts["readout_flips"], port.body.num_measurements)
        columns = ordered_signatures(elementary)
        self.assertTrue(columns)
        self.assertTrue(all(1 <= len(hits) <= 2 for hits, _ in columns))

    def test_intact_fault_signatures(self):
        """Within the open port, two identical syndromes cannot disagree on a sign."""
        from php.walk_pair_port import build

        for d in (3, 5, 7):
            observed = {}
            model = build(d).annotated(0.001).detector_error_model(decompose_errors=False)
            for op in model:
                if op.type != "error":
                    continue
                terms = op.targets_copy()
                hits = tuple(sorted(t.val for t in terms if t.is_relative_detector_id()))
                label = sum(1 << t.val for t in terms if t.is_logical_observable_id())
                self.assertTrue(hits)
                self.assertEqual(observed.setdefault(hits, label), label)
            self.assertTrue(observed)

    def test_seam_fault_claims_both_strips(self):
        from php.walk_pair_port import build
        from php.walk_stream_channels import _ordered, Book, select

        p = build(3)
        pages = Book(len(p.pos), _ordered(p.annotated(0.001)))
        for paulis, expected in (("YY", 3), ("XY", 1)):
            hits, actual = p.witness(paulis)
            self.assertEqual(actual, expected)
            self.assertEqual({p.pos[v][2] // p.drive.pitch for v in hits}, {0, 1})
            mask, left, claims = select(hits, pages, isolate=p.pos, period=p.rows // 2)
            self.assertEqual((mask, left, claims), (actual, (), [hits]))
        with self.assertRaises(ValueError):
            p.seam_fault("II")

    def test_seam_witness_d7_geometry(self):
        from php.walk_pair_port import build

        p = build(7)
        self.assertEqual(p.seam_fault(), (581, "DEPOLARIZE2", (1768, 1825), "YY"))
        hits, mask = p.witness()
        self.assertEqual(mask, 3)
        self.assertEqual([p.positions[i] for i in hits], [(97, 67, 31), (97, 67, 33)])

    def test_independent_strip_decoding_loses_a_sign(self):
        """Keep even the full geometry, withholding only the other strip's hits."""
        from php.walk_box_decoder import Boxes
        from php.walk_filter_witness import _force
        from php.walk_incidence import ordered_signatures, probe_components
        from php.walk_pair_port import build
        from php.walk_stream_channels import _ordered, Book, select
        from php.walk_stream_check import Edge
        from php.walk_teleport_noise import levels

        port = build(7)
        circuit = port.annotated(0.001)
        fault = (580, "DEPOLARIZE2", (1772, 1828), "YY")
        hits, truth = _force(circuit, [fault])
        self.assertEqual((hits, truth), ((4636, 4796, 4825), 2))
        elementary, _ = probe_components(circuit.without_noise(), port.live, 7, 6 * port.rows)
        geometry = [Edge(h, s) for h, s in ordered_signatures(elementary)]
        period = port.rows // 2
        graph = Boxes(port.pos, geometry, period=period)
        pages = Book(len(port.pos), _ordered(circuit))

        def decode(group):
            first, remaining, _ = select(group, pages, isolate=port.pos, period=period)
            second, left, _ = graph.decode(remaining, levels(7), prefer_count=True)
            self.assertFalse(left)
            return first ^ second

        a = [v for v in hits if port.pos[v][2] < port.drive.pitch]
        b = [v for v in hits if port.pos[v][2] >= port.drive.pitch]
        self.assertEqual(decode(hits), truth)
        self.assertEqual(decode(a) ^ decode(b), truth ^ 1)
