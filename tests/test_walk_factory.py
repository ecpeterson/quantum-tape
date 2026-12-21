"""End-to-end assertions at the controller pins, adaptive branches and output."""
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    import numpy as np
    from php.walk_bus import deliver, receive, replay, verify_record, waveform
    from php.walk_distill import MASKS, outcome, verify
    from php.walk_factory import Controller, run
    from php.walk_lap import compile_lap
    from php.walk_program import (commands, pin_samples, pin_words, program, sequence, tour,
                                  wiring)
    from php.walk_readout import trial, window
    from php.walk_syndrome import audit


@unittest.skipUnless(HAVE, "needs optional walking packages")
class FactoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clean = run(3, save_records=True, verify=True)

    def test_fifteen_masks(self):
        self.assertEqual(tuple(program()), tuple(commands(pin_words(False))))
        self.assertCountEqual(tour(), MASKS)
        self.assertEqual(verify(tour()), 32768)
        self.assertEqual(outcome(1, tour()), (3, 1))
        self.assertEqual(outcome(608, tour()), (0, 1))
        with self.assertRaises(ValueError):
            run(3, pin='011101111')  # INIT and CHECK only

    def test_pin_equivalence(self):
        for d in (3, 5, 7):
            width = 7*(2*d+2)
            parent, depth = wiring(d)
            self.assertEqual(len(parent), width*(2*d+2))
            self.assertEqual(max(depth.values()), width//2)
            for word in range(23):
                self.assertEqual(len(deliver(word, parent, depth, width)), len(parent))
            for slack in (0, 1, 2):
                for auto in (False, True):
                    pin = pin_words(auto)
                    samples = pin_samples(pin, slack, width)
                    self.assertEqual(len(samples), 1 if auto else 369)
                    self.assertEqual(list(receive(samples, slack, width)), list(sequence("1", slack)))

    def test_data_only_replay(self):
        s = self.clean
        self.assertEqual(s["rounds"], 7000)
        self.assertEqual(s["phase"], 1)
        self.assertTrue(s["accepted"])
        self.assertEqual(s["counts"]["RT"], 15)
        self.assertEqual(s["samples"], {0: 1})
        self.assertEqual(len(s["trace"]), 124)
        self.assertFalse(audit(s)["events"])
        self.assertEqual(replay(3, pin_samples(pin_words(False), 1, 56), 1,
                                [x["packed"] for x in s["trace"]]), verify_record(s))
        with TemporaryDirectory() as tmp:
            f = Path(tmp)/'job.vcd'
            words = waveform(s, f)
            lines = f.read_text().splitlines()
            self.assertIn('$var wire 1 & bus_bit $end', lines)
            self.assertEqual([x for x in lines if x.endswith(')')], ['1)', '0)'])
            self.assertEqual(lines.count('1*'), 124)
            self.assertEqual([int(x[1:15], 2) for i, x in enumerate(lines)
                              if lines[i-1] == '1*'], [q['packet'] for q in words])
            self.assertEqual([int(x[0]) for x in lines if x in ('0#', '1#')][-4:],
                             [1, 1, *s['frame']])

    def test_reject_and_false_accept(self):
        for f, ok, phase in ((1, False, None), (608, True, 5)):
            shot = run(3, seed=31, faults=f, save_records=True)
            self.assertEqual(shot["accepted"], ok)
            self.assertEqual(shot["phase"], phase)
            self.assertEqual(shot["trace"][-1]["op"], "ACCEPT" if ok else "REJECT")
            self.assertEqual(shot["syndrome"], outcome(f, tour())[0])
            verify_record(shot)
            self.assertFalse(audit(shot)["events"])

    def test_parked_branch_signature(self):
        # Even an isolated flipped bit was capable of changing the branch
        # with immediate growth. Every parked single-bit signature has
        # an unambiguous ZZ label up to the cut in the next lap.
        for d in (3, 5, 7):
            w = window(d, ("T", False, ""), ("WAIT", True, ""), d)
            labels = {(): 0}
            a = w.f.getrow(w.keys.index("a")).toarray()[0]
            for j, label in enumerate(a):
                key = tuple(w.h.indices[w.h.indptr[j]:w.h.indptr[j+1]])
                self.assertEqual(labels.setdefault(key, label), label)
            code = compile_lap(d, "T")
            self.assertEqual(code.exact.count("RT "), 1)
            # Inject one corrupting report into the branch expression.
            m = code.signs['a'][0]
            delta = np.zeros((1, w.n+w.more), np.uint8)
            delta[0, m] = 1
            syn = ((w.h @ delta.T).T & 1)
            guess = w.matcher.decode_batch(syn)
            self.assertEqual(guess[0, w.keys.index('a')], 1)

    def test_online_agreement(self):
        for receiver in ("open", "moving", "parked"):
            stats = trial(self.clean, p=0, shots=3, receiver=receiver)
            self.assertEqual(stats['agree'], 3)
        with self.assertRaises(ValueError):
            trial(self.clean, lookahead=23)
        stats = trial(self.clean, p=.001, shots=8)
        self.assertEqual(sum(stats[k] for k in
                         ('agree','invalid','wrong_s','wrong_release','wrong_frame')), 8)

    def test_preannounce_s(self):
        ctl = Controller(need_s=1)
        self.assertEqual(ctl.choose("FIX"), "S")
        with self.assertRaisesRegex(ValueError, "Y sign"):
            ctl.latch("S", dict(a=0, b=0, x=0))
