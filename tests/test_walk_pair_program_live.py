"""End-to-end check of programmed frame retirement, local bits and T dagger."""

from importlib.util import find_spec
from shutil import which
import unittest


@unittest.skipUnless(
    find_spec("stim") and find_spec("numpy") and which("verilator") and which("iverilog"),
    "requires walking dependencies and RTL simulation",
)
class ProgrammedStreamTest(unittest.TestCase):
    def test_head_register_and_inverse(self):
        from php.walk_pair_online import Coupled
        from php.walk_pair_program import Program, fix, port, run, store

        # STORE saves the first head without a quantum gate. A pair of
        # later CXs controlled by this bit cancels. The dock
        # sees parity zero, so T dagger installs S and requires a known Z.
        program = Program.compile(
            "start",
            run(3),
            store(1, when="head", write=("r2", 1)),
            run(1, when="r2"),
            run(1, when="r2", write=("r2", 0)),
            run(28),
            port("start", when="check_ok"),
            fix(when=True),
        )
        trial = Coupled(7, 0, 3, program=program)
        result = trial.run()
        stream = trial.verified
        issue = stream["computer"]["issues"]
        self.assertEqual(issue[3][-3:], [0, 0, 4])
        self.assertEqual(issue[5][-3:], [4, 1, 0])
        self.assertEqual([r[1] for r in issue if r[5]], [4, 5, 34, 35])
        self.assertEqual(result["cx_count"], 4)
        self.assertEqual(result["decision"], 1)
        self.assertEqual(stream["logical"]["nominal"], 544)
        self.assertEqual(stream["logical"]["physicalFrame"], stream["logical"]["gauge"] ^ 544)
        self.assertAlmostEqual(result["fidelity"], 1)


if __name__ == "__main__":
    unittest.main()
