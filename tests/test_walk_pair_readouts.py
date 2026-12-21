"""Check that raw measurement capture preserves noise and removes internal probes."""

from importlib.util import find_spec
import unittest


@unittest.skipUnless(find_spec("stim") and find_spec("numpy"), "walking dependencies")
class ReadoutTests(unittest.TestCase):
    def test_same_draw(self):
        from php.walk_pair import _draw
        from php.walk_pair_parts import noisy
        from php.walk_pair_readouts import capture, capturing

        self.assertFalse(capturing())
        for name in ("PORT", "REJECT", "WAIT", "T+Y"):
            args = (7, 2e-4, name, 2112543, 4)
            original = _draw(*args)
            with capture():
                shot = _draw(*args)
            self.assertEqual(original, shot)
            self.assertFalse(capturing())
            sampler = noisy(7, name, 2e-4).compile_sampler(seed=args[3])
            for observed, (hits, _) in zip(sampler.sample(4), shot, strict=True):
                self.assertTrue((observed == hits.raw).all())

    def check_record(self, tape, stream, end):
        """Use Stim's full measurement converter as an independent link oracle."""
        import numpy as np
        from php.walk_pair_parts import noisy

        rows = [[int(x, 16) for x in line.split()] for line in stream.splitlines()]
        self.assertEqual(len(rows), end + 1)
        self.assertTrue(all(row[:2] == [0, 0] for row in rows[:-1]))
        self.assertTrue(any(rows[-1][:2]))
        hits = set()
        for owner, b in enumerate(tape.blocks):
            tick = 0
            bits, cursor = [], {}
            circuit = noisy(7, b.piece.name, 0)
            for op in circuit:
                if op.name == "TICK":
                    tick += 1
                elif op.num_measurements:
                    probe = op.name == "MPP"
                    t = b.start + (tick if probe else tick - 1) // 6
                    column = (0 if probe and tick else 2) + int(bool(b.dy))
                    offset = cursor.get(t, 0)
                    count = op.num_measurements
                    word = rows[t][column] >> offset
                    if probe and t != end:
                        self.assertEqual(word & ((1 << count) - 1), 0)
                    bits.extend((word >> i) & 1 for i in range(count))
                    cursor[t] = offset + count
            dets = circuit.compile_m2d_converter().convert(
                measurements=np.array([bits], dtype=bool), append_observables=False
            )
            for index in np.flatnonzero(dets[0]):
                hits.symmetric_difference_update([tape.address(owner, int(index))])
        self.assertEqual(hits, tape.hits)

    def test_clean_y_source_cut(self):
        from php.walk_pair import _draw
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import part
        from php.walk_pair_readouts import capture, samples

        tape = Tape(7)
        with capture():
            for i, name in enumerate(("T+Y", "S")):
                (shot,) = _draw(7, 0, name, 4024 + i)
                tape.add(part(7, name), i * 112, shot)
        self.assertFalse(tape.hits)
        self.check_record(tape, samples(tape.blocks, 0, 224), 224)

    def test_handoff_and_s_suffix(self):
        from php.walk_pair import _draw, _xor, seam
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import part
        from php.walk_pair_readouts import capture, samples

        prefix = None
        for suffix in ("FIX0", "FIX1"):
            tape = Tape(7)
            with capture():
                for i, name in enumerate(("PORT", "WAIT", suffix)):
                    (shot,) = _draw(7, 2e-4, name, 41271 + i)
                    if name == "PORT":
                        shot = _xor(shot, *seam(7, "YY"))
                    tape.add(part(7, name), 112 if i == 2 else 0, shot, compute=i > 0)
            before = samples(tape.blocks, 0, 112 + 64)
            if prefix is not None:
                self.assertEqual(before, prefix)
            prefix = before
            stream = before + samples(tape.blocks, 112 + 65, 336)
            self.check_record(tape, stream, 336)


if __name__ == "__main__":
    unittest.main()
