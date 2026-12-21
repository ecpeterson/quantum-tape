"""Checks on the physical record supplied by the two-ring instrument."""

from importlib.util import find_spec
import unittest


@unittest.skipUnless(find_spec("stim") and find_spec("numpy"), "walking dependencies")
class ProjectionTests(unittest.TestCase):
    def test_all_branches_at_fixed_noise(self):
        import numpy as np
        from php.walk_pair_logical import rec_word
        from php.walk_pair_parts import noisy, part
        from php.walk_pair_readouts import _condition, draw

        for name in ("T+Y", "CHECK", "FIX0", "FIX1"):
            with self.subTest(name=name):
                piece = part(7, name)
                circuit = noisy(7, name, 0)
                converter = circuit.compile_m2d_converter()
                (shot, _) = draw(7, 0.001, name, 5383)[0]
                original = shot.raw.copy()
                word = rec_word(name, original)
                mask = 15 if name == "CHECK" else 1
                n_in, n_out = len(piece.inputs), len(piece.outputs)
                records = []
                for wanted in range(mask + 1):
                    actual = _condition(name, shot.raw, wanted)
                    records.append(actual)
                    self.assertEqual(
                        rec_word(name, actual), (word & ~(mask << 10)) | (wanted << 10)
                    )
                    # The projection must leave both incident cuts intact.
                    np.testing.assert_array_equal(actual[:n_in], original[:n_in])
                    np.testing.assert_array_equal(actual[-n_out:], original[-n_out:])
                np.testing.assert_array_equal(shot.raw, original)
                # Stim's converter sees the record terms of observables.
                # Comparing to the original cancels any fixed reference sign.
                detectors, signs = converter.convert(
                    measurements=np.stack([original, *records]), separate_observables=True
                )
                self.assertTrue(shot)
                for row in detectors:
                    self.assertEqual(tuple(np.flatnonzero(row)), tuple(shot))
                for wanted, sign in enumerate(signs[1:]):
                    changed = np.packbits(sign ^ signs[0], bitorder="little")
                    delta = int.from_bytes(changed, "little")
                    self.assertEqual(delta, ((word >> 10 & mask) ^ wanted) << 10)

    def test_consumer_prefix_precedes_choice_of_arm(self):
        import numpy as np
        from php.walk_pair_parts import noisy
        from php.walk_pair_readouts import _condition, draw

        prefixes = []
        for name in ("FIX0", "FIX1"):
            bits = tick = 0
            for op in noisy(7, name, 0):
                if op.name == "TICK":
                    tick += 1
                    if tick > 65 * 6:
                        break
                bits += op.num_measurements
            (shot, _) = draw(7, 2e-4, name, 41273)[0]
            prefixes.append([_condition(name, shot.raw, i)[:bits] for i in (0, 1)])
        np.testing.assert_array_equal(*prefixes)
        self.assertTrue((prefixes[0][0] != prefixes[0][1]).any())


if __name__ == "__main__":
    unittest.main()
