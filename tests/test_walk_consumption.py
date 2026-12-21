from importlib.util import find_spec
from itertools import product
import unittest


@unittest.skipUnless(find_spec("stim"), "requires optional Stim")
class ReceiverTests(unittest.TestCase):
    def test_physical_signs(self):
        from php.walk_consumption import verify
        for j in (0, 1):
            audit = verify(3, j)
            self.assertEqual(audit["measures"], "-Y" if j else "X")
            self.assertEqual(audit["incoming"], 8)
            self.assertEqual(audit["comparisons"], 12*8+6)
            self.assertEqual(audit["next_dock"]-audit["last_selector"], 7*8)

    def test_common_prefix(self):
        from php.walk_consumption import branch, receiver, result
        d = 3
        c, a = receiver(d, False)
        s, b = receiver(d, True)
        def prefix(circuit):
            steps = 0
            for op in circuit:
                steps += op.name == "TICK"
                if steps > 6*a["second"]:
                    return
                yield op
        self.assertEqual(list(prefix(c)), list(prefix(s)))
        self.assertEqual(a["selector"], b["selector"])
        self.assertEqual(a["incoming"], b["incoming"])
        for j, info in enumerate((a,b)):
            bits = [0]*max(c.num_measurements,s.num_measurements)
            for x,z,k in product((0,1), repeat=3):
                self.assertEqual(branch(info,bits,x,k), x^k)
                self.assertEqual(result(info,bits,x,z,k), j^z^(j & x)^k)

    def test_projection(self):
        # Direct complex amplitudes for two encoded injections. Check
        # signs on arbitrary input, including choices inconsistent with a.
        for v in ((1,0), (0,1), (1,1j), (2+1j,-3-4j)):
            for j,x,z,a,b,h,y,c,e in product((0,1), repeat=9):
                w = [(-1)**(z*(i^x))*v[i^x] for i in (0,1)]
                first = [(-1)**(b*(i^h))*w[i^h^a] for i in (0,1)]
                if j:
                    second = [first[i]*(-1)**(i*e)*((-1)**y*1j)**(i^c) for i in (0,1)]
                else:
                    second = [first[i]*(-1)**(i*e) for i in (0,1)]
                flip = z ^ b ^ e ^ (j & (1 ^ x ^ a ^ h ^ y ^ c))
                measured = (second[0].conjugate()*second[1]).real
                target = v[0].conjugate()*v[1]
                self.assertEqual((-1)**flip * measured, target.imag if j else target.real)

