"""Check both Bell stabilizers, physical locality and the spacetime seam."""

from importlib.util import find_spec
from itertools import product
import unittest

if find_spec("stim"):
    import numpy as np
    import stim
    from php.walk_circuit import logical_sites
    from php.walk_head import head_records, parity_head


@unittest.skipUnless(find_spec("stim"), "requires optional Stim")
class ParityHeadTests(unittest.TestCase):
    def test_signed_logical_flows_without_preparation_or_readout(self):
        # A channel check independent of initialization. The measured
        # ZZ has a classical output, while both individual Zs and their
        # conjugate joint XX continue on the two departing patches.
        for d, moving in product((3, 5, 7), (False, True)):
            width = 4*d + 4
            opts = dict(distance=d, before=2, after=3, moving=moving, circumference=width)
            c = parity_head(**opts)
            z = head_records(**opts)
            x = head_records(**opts, basis="X")
            ticks = [i for i, op in enumerate(c) if op.name == "TICK"]
            body = c[ticks[0]:ticks[-1]]
            ids = {tuple(xy): q for q, xy in c.get_final_qubit_coordinates().items()}
            end = 5 + (d if moving else 0)

            def logical(basis, moved, *slots):
                p = stim.PauliString(c.num_qubits)
                for i in slots:
                    for site in logical_sites(d, basis, moved, offset=i*(2*d+2), circumference=width):
                        p[ids[site]] = basis
                return p

            def frame(records):
                return [i for i in records if i < body.num_measurements]

            self.assertTrue(body.has_all_flows([
                stim.Flow(input=logical("Z", 0, 0, 1), measurements=z["zz"]),
                stim.Flow(input=logical("Z", 0, 0), output=logical("Z", end, 0),
                          measurements=frame(z["left"])),
                stim.Flow(input=logical("Z", 0, 1), output=logical("Z", end, 1),
                          measurements=frame(z["right"])),
                stim.Flow(input=logical("X", 0, 0, 1), output=logical("X", end, 0, 1),
                          measurements=frame(x["xx"])),
            ]))

    def test_merge_split_across_wrap(self):
        for moving, before, after in product((False, True), (0, 1, 8), (0, 3)):
            opts = dict(before=before, after=after, circumference=16, offset=8,
                        moving=moving)
            c = parity_head(3, **opts)
            data = head_records(3, **opts)
            c.detector_error_model()
            self.assertEqual(c.num_ticks + 1, 2 + 6*(before + 3 + after))
            self.assertEqual(len(data["checks"]), 20)
            self.assertEqual(len(data["data"]), 21)
            self.assertEqual(len(data["bridge"]), 3)
            self.assertEqual(len(data["seam_checks"]), 4)
            self.assertEqual(set(data["seam"]) ^ set(data["frame"]), set(data["zz"]))
            coords = c.get_final_qubit_coordinates()
            active, live = set(), set()
            for op in c:
                if op.name == "TICK":
                    active.clear()
                    continue
                if op.name not in ("R", "RX", "CX", "M", "MX"):
                    continue
                qs = [t.value for t in op.targets_copy()]
                self.assertTrue(active.isdisjoint(qs))
                self.assertEqual(len(qs), len(set(qs)))
                active.update(qs)
                if op.name in ("R", "RX"):
                    self.assertTrue(live.isdisjoint(qs))
                    live.update(qs)
                elif op.name == "CX":
                    self.assertTrue(live.issuperset(qs))
                    for a, b in zip(qs[::2], qs[1::2]):
                        x, y = coords[a]
                        u, v = coords[b]
                        self.assertIn((u-x) % 16, (1, 15))
                        self.assertEqual(abs(v-y), 1)
                else:
                    self.assertTrue(live.issuperset(qs))
                    live.difference_update(qs)
            self.assertFalse(live)

    def test_bell_projection_and_parity_truth_table(self):
        for moving in (False, True):
            for basis, readout in (("X", "X"), ("X", "Z"), ("Z", "Z")):
                opts = dict(distance=3, basis=basis, readout=readout, moving=moving)
                c = parity_head(**opts)
                data = head_records(**opts)
                ideal = c.compile_sampler(seed=8).sample(128)
                self.assertEqual(c.count_determined_measurements(), c.num_detectors + c.num_observables)
                self.assertFalse(c.compile_detector_sampler().sample(16, append_observables=True).any())
                a, b, zz = [np.logical_xor.reduce(ideal[:, data[key]], axis=1)
                            for key in ("left", "right", "zz")]
                if basis == "X":
                    # Both signs occur. XX is +1, ZZ is fixed by the seam.
                    self.assertEqual(set(zip(a, zz)), set(product((0, 1), repeat=2)))
                    np.testing.assert_array_equal(a ^ b, zz if readout == "Z" else np.zeros_like(a))
                else:
                    # Inject logical X on either or both prepared |0> blocks.
                    coords = c.get_final_qubit_coordinates()
                    start = next(i for i, op in enumerate(c) if op.name == "TICK")
                    for left, right in product((0, 1), repeat=2):
                        row = [q for q, (x, y) in coords.items() if y == 1 and
                               ((1 <= x <= 5 and left) or (9 <= x <= 13 and right))]
                        changed = c[:start]
                        if row:
                            changed.append("X", row)
                        changed += c[start:]
                        shot = changed.compile_sampler(seed=17).sample(1)[0]
                        bits = [np.logical_xor.reduce(shot[data[key]])
                                for key in ("left", "right", "zz")]
                        self.assertEqual(bits, [left, right, left ^ right])

    @unittest.skipUnless(find_spec("pymatching"), "requires optional matching")
    def test_shortened_surgery_and_undetected_fault_path(self):
        from php.walk_decode import Decoder

        for moving, hold in product((False, True), (1, 2, 3, 4, 5)):
            opts = dict(distance=5, basis="Z", before=12, offset=2, circumference=24,
                        moving=moving, merge_rounds=hold)
            decoder = Decoder(parity_head(**opts))
            chain = head_records(**opts)["timelike"]
            self.assertEqual(len(decoder.noisy.shortest_graphlike_error()), hold)
            self.assertEqual(len(chain), hold)
            result = decoder.shot(chain)
            self.assertEqual(result["events"], [])
            self.assertEqual(result["actual"], 1)  # only ZZ
            self.assertTrue(result["failed"])
            if hold == 5:
                self.assertFalse(decoder.shot(chain[:2])["failed"])

    @unittest.skipUnless(find_spec("pymatching"), "requires optional matching")
    def test_graphlike_distance_of_both_bell_observables(self):
        from php.walk_decode import with_noise

        for d, readout in product((3, 5, 7), ("X", "Z")):
            c = parity_head(d, "X", readout=readout, moving=True)
            self.assertEqual(len(with_noise(c).shortest_graphlike_error()), d)

    def test_invalid_inputs(self):
        for opts in [dict(before=-1), dict(after=-1), dict(circumference=14),
                     dict(readout="X"), dict(merge_rounds=0)]:
            with self.assertRaises(ValueError):
                parity_head(3, **opts)
