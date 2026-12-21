"""Host compilation and lap-by-lap feedback for the two-ring controller."""

import unittest

from php.walk_address import crc8
from php.walk_pair_program import (
    DEFAULT,
    EARLY,
    JUST_IN_TIME,
    NEGATIVE,
    Program,
    fix,
    port,
    run,
    store,
)


class ProgramTests(unittest.TestCase):
    def test_wire_format(self):
        self.assertEqual(DEFAULT.to_bytes().hex(), "2d00224cc0800009")
        self.assertEqual(NEGATIVE.to_bytes().hex(), "2d00224cc084005d")
        self.assertEqual(JUST_IN_TIME.to_bytes().hex(), "2d002270008000c5")
        self.assertEqual(EARLY.to_bytes().hex(), "69040100214004800000224004800084")
        for program in (DEFAULT, NEGATIVE, JUST_IN_TIME, EARLY):
            data = program.to_bytes()
            self.assertEqual(Program.from_bytes(data), program)
            self.assertEqual(crc8(data), 0)
            self.assertEqual(len(program.listing()), len(program.words))
            for bit in range(8 * len(data)):
                broken = bytearray(data)
                broken[bit // 8] ^= 1 << (bit % 8)
                with self.assertRaises(ValueError):
                    Program.from_bytes(broken)

    def test_bad_header_or_length_even_with_valid_crc(self):
        body = DEFAULT.to_bytes()[1:-1]
        for data in (b"", b"\x2c" + body, b"\x3c" + body, b"\x2d" + body + b"\0"):
            with self.assertRaises(ValueError):
                Program.from_bytes(data + bytes([crc8(data)]))
        with self.assertRaises(ValueError):
            Program.from_bytes(b"")

    def test_invalid_fields_even_with_valid_crc(self):
        for pc, word in (
            (0, 0xC022),
            (0, 0x3822),
            (0, 0x02A2),
            (0, 0x0062),  # reserved fields
            (0, 0),
            (0, 35),
            (0, 33),
            (0, 0x2822),
            (0, 0x3022),  # RUN timing
            (1, 0x4010),
            (1, 0x4003),
            (1, 0x4001),
            (1, 0x4002),  # retry PC
            (2, 0x8001),
            (2, 0x8080),
            (2, 0x4000),  # FIX
        ):
            with self.subTest(pc=pc, word=word):
                data = bytearray(DEFAULT.to_bytes()[:-1])
                data[1 + 2 * pc : 3 + 2 * pc] = word.to_bytes(2, "big")
                with self.assertRaises(ValueError):
                    Program.from_bytes(data + bytes([crc8(data)]))

    def test_labels_and_paths(self):
        for items in (
            (),
            (run(34),),
            (run(34), port(0)),
            (run(34), fix(), port(0)),
            ("a", "a", run(34), port("a"), fix()),
            (run(34), port("missing"), fix()),
            (run(34), port(0), fix(), "end"),
            (run(34), port(0), fix(), run(34), port(0), fix()),
            (run(2), "middle", run(32), port("middle"), fix()),
            (run(34), port("late"), fix(), "late", run(33), port(0), fix()),
            (run(34), port("late"), fix(), "late", run(34, when="head"), port(0), fix()),
        ):
            with self.subTest(items=items), self.assertRaises(ValueError):
                Program.compile(*items)
        # Five distinct entries fit. Their retry PCs need not be monotonic.
        program = Program.compile(
            "a",
            run(1),
            run(33),
            port("d"),
            fix(),
            "b",
            run(34),
            port("e"),
            fix(),
            "c",
            run(34),
            port("a"),
            fix(),
            "d",
            run(34),
            port("b"),
            fix(),
            "e",
            run(34),
            port("c"),
            fix(),
        )
        self.assertEqual(program.to_bytes()[0], 0xF0)
        replay = Program.from_bytes(program.to_bytes()).machine()
        for entry in (0, 10, 4, 13, 7, 0):
            self.assertEqual(replay.step(0)[0], entry)
            for lap in range(1, 34):
                replay.step(lap)
            replay.step(34, checks=7)
        with self.assertRaises(ValueError):
            Program((*program.words, 0x8000))

    def test_invalid_operands(self):
        for predicate in ("r4", "!r7", "!!head", 2, None):
            with self.assertRaises(ValueError):
                run(34, when=predicate)
        for write in (("r4", 1), ("head", 0), ("r0", 2), ("r1",), "r3"):
            with self.assertRaises(ValueError):
                port("start", write=write)
        for size in (-1, 0, 35, 64, 34.0, "34"):
            with self.assertRaises(ValueError):
                Program.compile(run(size), port(0), fix())

    def test_examples_survive_rejection(self):
        for program, cx, invert in (
            (DEFAULT, (0, 34), False),
            (NEGATIVE, (0, 34), True),
            (JUST_IN_TIME, (2, 34), False),
            (EARLY, (0, 0), False),
        ):
            machine = program.machine()
            selected = []
            for attempt, check in enumerate((1, 15, 0)):
                for lap in range(35):
                    _, issue, regs = machine.step(lap, checks=check if lap == 34 else None)
                    if issue:
                        selected.append((attempt, lap))
                self.assertEqual(regs, int(program in (DEFAULT, NEGATIVE)))
            self.assertEqual(selected, [cx])
            self.assertEqual(machine.step(35)[1], invert)
            with self.assertRaises(ValueError):
                machine.step(35)

    def test_all_feedback_targets(self):
        for program in (DEFAULT, EARLY, JUST_IN_TIME, NEGATIVE):
            targets, exhausted = program.targets()
            phase = "T†" if program == NEGATIVE else "T"
            self.assertEqual(targets, ({phase + " on D0 XOR D4"},) * 3)
            self.assertEqual(exhausted, {"identity" if program == JUST_IN_TIME else "CX04"})
        # Two reads of the same head have to agree. A new head can change.
        same = Program.compile(run(3), run(2, when="head"), run(29), port(0), fix())
        different = Program.compile(run(4), run(2, when="head"), run(28), port(0), fix())
        bare = "T on D4 followed by CX04"
        self.assertEqual(same.targets(1), (({bare},), {"identity"}))
        self.assertEqual(different.targets(1), (({bare, "T on D0 XOR D4"},), {"identity", "CX04"}))
        # A conditional classical write can affect FIX across retries.
        changed = Program.compile(
            run(3),
            store(1, write=("r1", 1), when="head"),
            run(30),
            port(0, when="check_ok"),
            fix(when="r1"),
        )
        self.assertEqual(changed.targets(2)[0], ({"T on D0 XOR D4", "T† on D0 XOR D4"},) * 2)

    def test_repeated_run_reads_previous_lap_write(self):
        # Set each bit once, then clear it. The next iteration of the same
        # word must observe the write before deciding whether to issue CX04.
        commands = []
        for i in range(4):
            r = f"r{i}"
            commands.append(run(3, when=f"!{r}", write=(r, 1)))
            commands.append(run(3, when=r, write=(r, 0)))
        replay = Program.compile(*commands, run(10), port(0), fix()).machine()
        for lap in range(24):
            pc = lap // 3
            after = (1 << (pc // 2)) if pc % 2 == 0 else 0
            self.assertEqual(replay.step(lap), (pc, lap % 3 == 0, after))

    def test_head_and_check_feedback(self):
        program = Program.compile(
            run(3),
            run(31, when="head", write=("r2", 1)),
            port(0, when="!check_ok", write=("r2", 0)),
            fix(when="r2"),
        )
        machine = program.machine()
        with self.assertRaises(ValueError):
            machine.step(1)
        for checks in (8, 0):
            for lap in range(3):
                self.assertEqual(machine.step(lap), (0, False, 0))
            with self.assertRaises(ValueError):
                machine.step(3)
            for lap in range(3, 34):
                # A single corrected 1 on lap 4, visible on laps 5 and 6.
                high = 5 <= lap <= 6
                self.assertEqual(machine.step(lap, head=high), (1, high, 4 if lap >= 5 else 0))
            for bad in (None, -1, 16):
                with self.assertRaises(ValueError):
                    machine.step(34, checks=bad)
            self.assertEqual(machine.step(34, checks=checks), (2, bool(checks), 0 if checks else 4))
        self.assertEqual(machine.step(35), (3, True, 4))


if __name__ == "__main__":
    unittest.main()
