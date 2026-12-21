"""Repeated surgery, uninterrupted support, causal cuts and sign transport."""

import unittest
from importlib.util import find_spec
from itertools import product

if find_spec("stim"):
    import numpy as np

    from php.walk_circuit import data_sites, logical_sites
    from php.walk_head import parity_head
    from php.walk_sequence import (
        circuit,
        distance_report,
        layout,
        records,
        single_station,
    )


@unittest.skipUnless(find_spec("stim"), "requires optional Stim")
class SequenceTests(unittest.TestCase):
    def test_one_merge_is_the_original_head(self):
        for b, r in ("ZZ", "XX", "XZ"):
            opts = {"basis": b, "readout": r, "before": 23, "after": 3}
            c = circuit(3, (0,), slots=2, **opts)
            self.assertEqual(c, parity_head(3, **opts, moving=True, circumference=24))

    def test_live_patches_and_physical_locality(self):
        for gap in (0, None):
            p = layout(3, gap=gap)
            c = circuit(3, gap=gap)
            sites = {q: tuple(map(int, xy)) for q, xy in c.get_final_qubit_coordinates().items()}
            live, used = set(), set()
            tick = 0
            for op in c:
                if op.name == "TICK":
                    if tick % 6 == 0:
                        # At the start and end of every operation, exactly
                        # three patches. While merged the bridge also lives.
                        t = tick // 6
                        wanted = set()
                        for j in range(p.slots):
                            wanted.update(
                                data_sites(3, t, offset=j * p.pitch, circumference=p.width)
                            )
                        for start, j in zip(p.starts, p.pairs, strict=True):
                            if start < t < start + 3:
                                wanted.update(
                                    data_sites(
                                        3, t, width=7, offset=j * p.pitch, circumference=p.width
                                    )
                                )
                        self.assertEqual({sites[q] for q in live}, wanted)
                    used.clear()
                    tick += 1
                elif op.name in ("R", "RX", "M", "MX", "CX"):
                    qs = [q.value for q in op.targets_copy()]
                    self.assertTrue(used.isdisjoint(qs))
                    self.assertEqual(len(set(qs)), len(qs))
                    used.update(qs)
                    if op.name in ("R", "RX"):
                        self.assertTrue(live.isdisjoint(qs))
                        live.update(qs)
                    else:
                        self.assertTrue(live.issuperset(qs))
                        if op.name == "CX":
                            for a, b in zip(qs[::2], qs[1::2], strict=True):
                                x, y = sites[a]
                                u, v = sites[b]
                                self.assertIn((u - x) % p.width, (1, p.width - 1))
                                self.assertEqual(abs(v - y), 1)
                        else:
                            live.difference_update(qs)
            self.assertFalse(live)
            self.assertEqual(tick, 6 * p.steps + 1)

    def test_prefix_is_literal(self):
        for gap in (0, None, single_station(3)):
            full = circuit(3, gap=gap)
            z = records(3, gap=gap)

            def physical(c):
                return [op for op in c if op.name not in ("QUBIT_COORDS", "OBSERVABLE_INCLUDE")]

            ops = physical(full)
            for i, n in enumerate(z["cuts"], 1):
                cut = circuit(3, prefix=i, gap=gap)
                early = physical(cut)
                self.assertEqual(early, ops[: len(early)])
                self.assertEqual(cut.num_measurements, n)
                self.assertEqual(cut.num_observables, i)
                self.assertEqual(records(3, prefix=i, gap=gap)["observables"], z["zz"][:i])
                self.assertEqual(cut.num_ticks, 6 * layout(3, gap=gap, prefix=i).steps)
                self.assertLess(max(z["bridge"][i - 1]), n)

    def test_z_truth_table(self):
        c = circuit(3, gap=0)
        p = layout(3, gap=0)
        z = records(3, gap=0)
        ids = {tuple(xy): q for q, xy in c.get_final_qubit_coordinates().items()}
        start = next(i for i, op in enumerate(c) if op.name == "TICK")
        for a, b, h in product((0, 1), repeat=3):
            run = c[:start]
            for j, bit in enumerate((a, b, h)):
                if bit:
                    sites = logical_sites(3, "X", offset=j * p.pitch, circumference=p.width)
                    run.append("X", [ids[s] for s in sites])
            run += c[start:]
            shot = run.compile_sampler(seed=23).sample(1)[0]
            signs = [np.logical_xor.reduce(shot[ms]) for ms in z["observables"]]
            self.assertEqual(signs, [a ^ b, b ^ h, a ^ b, a, b, h])

    def test_random_results_with_repeated_pair(self):
        for gap in (0, None):
            opts = {"gap": gap, "basis": "X", "readout": "Z"}
            c = circuit(3, **opts)
            taps = records(3, **opts)
            raw = c.compile_sampler(seed=118).sample(256)
            z = [np.logical_xor.reduce(raw[:, terms], axis=1) for terms in taps["zz"]]
            a, b, h = [np.logical_xor.reduce(raw[:, terms], axis=1) for terms in taps["out"]]
            self.assertEqual(set(zip(*z)), {(u, v, u) for u, v in product((0, 1), repeat=2)})
            np.testing.assert_array_equal(z[0], a ^ b)
            np.testing.assert_array_equal(z[1], b ^ h)
            self.assertEqual(c.count_determined_measurements(), c.num_observables + c.num_detectors)
            xx = circuit(3, basis="X", gap=gap)
            # AB1 xor AB2 is also fixed, omitted from the X decoder's
            # local detector inputs. The Z consistency test covers it.
            self.assertEqual(xx.count_determined_measurements(), xx.num_detectors + 2)
            self.assertFalse(
                xx.compile_detector_sampler().sample(32, append_observables=True).any()
            )

    def test_signed_flows_and_exact_distances(self):
        for gap in (0, None, single_station(3)):
            r = distance_report(3, gap)
            self.assertEqual(r["signed_flows_checked"], 7)
            self.assertEqual(r["prefix_ZZ"], [[3], [3, 3], [3, 3, 3]])
            self.assertEqual(r["Z_to_Z"], [3] * 6)
            self.assertEqual(r["X_to_X"], [3])
            self.assertEqual(r["X_to_Z"], [3] * 3)

    def test_fixed_station(self):
        gap = single_station(5)
        p = layout(5, gap=gap)
        self.assertEqual(gap, (31, 7))
        self.assertEqual(p.starts, (12, 48, 60))
        self.assertEqual(p.bridge_x, (23, 23, 23))
        c = circuit(5, gap=gap)
        coords = c.get_final_qubit_coordinates()
        # Check the actual fresh X preparations, including the second lap.
        expected = {(23, j) for j in range(1, 10, 2)}
        launches = {6 * t + 1 for t in p.starts}
        tick = 0
        for op in c:
            if op.name == "TICK":
                tick += 1
            if tick in launches and op.name == "RX":
                self.assertTrue(expected <= {tuple(coords[q.value]) for q in op.targets_copy()})
                launches.remove(tick)
        self.assertFalse(launches)
        # Strip each spectator and compare the physical gate schedules,
        # including the split. Even the absolute qubit IDs must repeat.
        traces = [[] for _ in p.starts]
        tick = 0
        for op in c:
            if op.name == "TICK":
                tick += 1
            if op.name not in ("M", "MX", "CX", "R", "RX"):
                continue
            t = (tick - 1) // 6
            for i, start in enumerate(p.starts):
                if not start <= t < start + p.distance:
                    continue
                origin = p.pairs[i] * p.pitch + t
                inside = [
                    (coords[q.value][0] - origin) % p.width <= 4 * p.distance + 2
                    for q in op.targets_copy()
                ]
                if op.name == "CX":
                    self.assertEqual(inside[::2], inside[1::2])
                qs = [q.value for q, ok in zip(op.targets_copy(), inside, strict=True) if ok]
                if qs:
                    traces[i].append((tick - 6 * start, op.name, qs))
        self.assertEqual({t for t, _, _ in traces[0]}, set(range(1, 6 * p.distance + 1)))
        self.assertEqual(traces[0], traces[1])
        self.assertEqual(traces[0], traces[2])
        self.assertEqual(single_station(5, (1, 1)), (43,))
        self.assertEqual(single_station(5, (0,)), ())
        self.assertEqual(layout(5, gap=gap, prefix=1).gap, ())
        with self.assertRaisesRegex(ValueError, "one gap"):
            layout(5, gap=(1,))
        with self.assertRaisesRegex(ValueError, "nonnegative"):
            layout(5, gap=(0, -1))

    def test_other_programs_and_invalid_inputs(self):
        for b, r in ("ZZ", "XX", "XZ"):
            c = circuit(3, (2, 1, 1, 0, 2), basis=b, readout=r, slots=4, before=0, gap=0, after=0)
            c.detector_error_model()
        for options in (
            {"slots": 2},
            {"prefix": 0},
            {"prefix": 4},
            {"gap": -1},
            {"basis": "X", "prefix": 2},
            {"readout": "X"},
        ):
            with self.assertRaises(ValueError):
                circuit(3, **options)
