"""Scoring checks with independent lap labels and selected packet deltas."""
from importlib.util import find_spec
import unittest

if find_spec("stim"):
    from php.walk_stream_signature import signature


def names(bits="000110001100111"):
    result = ["INIT", "NARROW"]
    for i, value in enumerate(bits):
        dock = "S" if value == "1" else "DUMP"
        result.extend(["T+Y", dock + ("+NARROW" if i < 14 else "")])
    return tuple(result + ["CHECK", "WAIT_OUT", "ACCEPT", "PARK"])


def pack(errors):
    return sum(v << (14*(i-1)) for i, v in errors.items())


@unittest.skipUnless(find_spec("stim"), "requires walking circuits")
class StreamSignatureTests(unittest.TestCase):
    def test_quotients(self):
        clean = signature(names(), 0)
        self.assertEqual(clean["branches"], 29464)
        self.assertEqual(clean["acceptance"], "1")
        self.assertEqual(clean["conditional_infidelity"], "0")
        for x in (1, 2, 4, 8, 16, 31):
            r = signature(names(), pack({2: x}))
            self.assertEqual(r["differing_laps"], [2])
            self.assertTrue(r["selector_disagreements"])
            self.assertEqual(r["canonical_word"], 0)
            self.assertEqual(r["check_probabilities"], clean["check_probabilities"])
        # A shared Y/S sign can be charged to either packet. X and Z
        # discrepancies likewise cancel at the final receiver boundary.
        for shifts in ({31: 8192, 32: 1024}, {35: 33, 36: 33}):
            self.assertEqual(signature(names(), pack(shifts))["canonical_word"], 0)

    def test_receiver_and_postselection(self):
        self.assertEqual(signature(names(), pack({36: 32}))["conditional_infidelity"], "1")
        self.assertEqual(signature(names(), pack({36: 1}))["conditional_infidelity"], "1/2")
        shifted = signature(names(), pack({33: 5 << 10}))
        self.assertEqual(shifted["check_probabilities"][5], "1")
        self.assertEqual(shifted["acceptance"], "0")
        self.assertIsNone(shifted["conditional_infidelity"])
        # The two-route witness is independent of the prescribed S bits.
        for bits in ("0"*15, "1"*15, "000110001100111"):
            r = signature(names(bits), pack({10: 16, 18: 16}))
            self.assertEqual(r["selector_disagreements"], [5, 8, 11, 12, 14])
            self.assertEqual((r["acceptance"], r["accepted_infidelity_mass"],
                              r["conditional_infidelity"]), ("1/16", "1/32", "1/2"))

    def test_low_noise_continuation(self):
        # Local deltas from d=7 p=.0001, seed 42. Distinct priorities
        # and numbers of radius-two passes produce different signatures.
        a = {4: 16, 5: 64, 6: 576, 11: 6, 12: 16, 14: 1, 15: 1, 16: 256,
             17: 128, 19: 32, 20: 32, 22: 128, 31: 4, 34: 32}
        b = {4: 16, 6: 160, 11: 2, 12: 16, 14: 1, 15: 1, 17: 128, 20: 32, 22: 128, 31: 4}
        c = b.copy()
        del c[22]
        for errors, word, expected in [(a, 58494, {2: "1/2", 14: "1/2"}),
                                       (b, 4587, {6: "1"}), (c, 48484, {9: "1"})]:
            r = signature(names(), pack(errors))
            self.assertEqual(r["canonical_word"], word)
            self.assertEqual(r["acceptance"], "0")
            self.assertEqual({i: v for i, v in enumerate(r["check_probabilities"])
                              if v != "0"}, expected)

    def test_shape(self):
        self.assertEqual(signature(names()[:-1], 0), signature(names(), 0))
        for path, word in [(names()[:-2], 0), (names(), 1 << 504),
                           (names(), -1), (names(), pack({36: 2})),
                           (names()[:3]+("S",)+names()[4:], 0)]:
            with self.assertRaises(ValueError):
                signature(path, word)
