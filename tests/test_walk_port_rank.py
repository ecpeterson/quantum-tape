from importlib.util import find_spec
import unittest

HAVE = all(find_spec(x) for x in ("numpy", "stim", "pymatching"))


@unittest.skipUnless(HAVE, "walking dependencies")
class PortTests(unittest.TestCase):
    def test_covered(self):
        from php.walk_port_rank import windows
        width = 56
        for t in (0, 1, 111, 112):
            for x in range(width):
                common = windows(t, 2*x, 0, 2, width)
                for u in range(3):
                    for v in range(3):
                        common &= windows(t+u, 2*((x+v) % width), 4, 2, width)
                self.assertTrue(common)

    def test_projected_labels(self):
        from php.walk_factory_theory import Signature, signature, MASKS, canonical
        from php.walk_port_rank import classify
        def sig(row, m, j):
            packets = [0]*35
            packets[row] = m
            return signature(packets, j)
        zero = Signature(0, 0, 0)
        for m in range(32):
            self.assertEqual(canonical(sig(1, m, 7), 7), zero)
        for i in range(15):
            word = 1536 if i == 14 else 1280
            self.assertEqual(sig(3+2*i, word, 1 << i), zero)
            self.assertNotEqual(sig(3+2*i, word, 0), zero)
            for j in (0, 32767):
                self.assertEqual(sig(2+2*i, 1536, j), Signature(1 << i, MASKS[i], 0))
        self.assertEqual(classify([16], "S", "NARROW", False), "unexplained")
        self.assertEqual(classify([1280], "T+Y", "DUMP+NARROW", False), "unexplained")

    def test_all_handoffs(self):
        from php.walk_dual import forward
        from php.walk_factory_theory import signature, canonical
        from php.walk_frame_trace import _key_for
        from php.walk_port_rank import JOINS
        covered = set()
        for j in (0, 1, 32767, 0x5555):
            ops = ["INIT", "NARROW"]
            for i in range(15):
                op = "S" if j >> i & 1 else "DUMP"
                ops += ["T+Y", op + ("+NARROW" if i < 14 else "")]
            ops += ["CHECK", "WAIT_OUT", "ACCEPT", "PARK"]
            for i, (prev, op) in enumerate(zip(ops, ops[1:])):
                covered.add((prev, op))
                masks = [1, 32] if i >= 32 else [1 << k for k in range(10)]
                if prev == "T+Y":
                    masks.append(8192)
                for m in masks:
                    late, early = [0]*35, [0]*35
                    early[i] = m
                    late[min(i+1,34)] = forward(m, _key_for(op)[0])
                    self.assertEqual(canonical(signature(early, j), j),
                                     canonical(signature(late, j), j), (i, op, m))
        self.assertEqual(covered, {(l, r) for l in JOINS for r in JOINS[l]})

    def test_joint_kernel(self):
        from php.walk_port_rank import Span, join
        old, new = Span(), Span()
        old.add(frozenset([11]), 8192)
        new.add(frozenset([0]), 1024)
        def check():
            return join(7, 2, "T+Y", "S", (("q",), {(0,0,0):old}, 11),
                        (("q",), {(0,0,0):new}))
        self.assertEqual(check()["nontrivial"][0]["kind"], "S_byproduct")
        new.add(frozenset([0]), 1025)
        self.assertEqual(check()["violations"], 1)
