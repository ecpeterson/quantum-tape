"""Exercise the serial program input and compare issued laps with the compiler."""

from pathlib import Path
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
from typing import NamedTuple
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


ROOT = Path(__file__).resolve().parents[1]


def clock(lap=0, *, reset=False, bit=None, issue=False, head=None, checks=None):
    pins = (
        reset,
        bit is not None,
        bit or 0,
        issue,
        lap,
        head is not None,
        head or 0,
        checks is not None,
        checks or 0,
    )
    return " ".join(str(int(pin)) for pin in pins)


def load(packet):
    return [clock(bit=(byte >> i) & 1) for byte in packet for i in reversed(range(8))]


class Trace(NamedTuple):
    loaded: int
    pc: int
    word: int
    regs: int
    execute: int
    fault: int
    loaded_after: int
    pc_after: int
    regs_after: int
    fault_after: int


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
class ProgramTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.exe = Path(temp.name) / "program"
        subprocess.run(
            [
                "iverilog",
                "-g2012",
                "-s",
                "walk_pair_program_tb",
                "-o",
                cls.exe,
                ROOT / "rtl/walk_pair_program.sv",
                ROOT / "tests/walk_pair_program_tb.sv",
            ],
            check=True,
        )

    def simulate(self, rows):
        path = self.exe.with_suffix(".txt")
        path.write_text("\n".join(rows) + "\n")
        result = subprocess.run(
            ["vvp", self.exe, f"+INPUT={path}"], capture_output=True, text=True, check=True
        )
        trace = [
            Trace(*map(int, line.split()[1:]))
            for line in result.stdout.splitlines()
            if line.startswith("P ")
        ]
        self.assertEqual(len(trace), len(rows))
        return trace

    def compare(self, program, attempts):
        reference = program.machine()
        rows = load(program.to_bytes())
        last_bit = len(rows) - 1
        rows.extend([clock()] * 112)  # the separate route packet
        expected = {}
        for attempt, syndrome in enumerate(attempts):
            head = None
            for lap in range(35 if syndrome else 36):
                old = reference.regs
                pc, take, new = reference.step(
                    lap, head=head, checks=syndrome if lap == 34 else None
                )
                expected[len(rows)] = Trace(
                    1, pc, program.words[pc], old, take, 0, 1, reference.pc, new, 0
                )
                rows.append(clock(lap, issue=True))
                rows.append(clock(lap))
                if 2 <= lap <= 30 and lap % 2 == 0:
                    head = (attempt + lap // 2) % 2
                    rows.append(clock(lap, head=head))
                if lap == 33:
                    rows.append(clock(lap, checks=syndrome))
        trace = self.simulate(rows)
        for i, value in enumerate(trace):
            self.assertEqual(value.loaded_after, int(i >= last_bit))
            self.assertFalse(value.fault_after, (i, rows[i], value))
            if i in expected:
                self.assertEqual(value, expected[i], (i, rows[i]))
        return [trace[i] for i in expected]

    def test_compiled_examples(self):
        for program in (DEFAULT, EARLY, JUST_IN_TIME, NEGATIVE):
            with self.subTest(words=program.words):
                issued = self.compare(program, [4, 0])
                self.assertEqual(issued[35].pc, 4 if program == EARLY else 0)
                self.assertEqual(issued[-1].execute, program == NEGATIVE)

    def test_writes_and_head(self):
        program = Program.compile(
            run(3, when="!r0", write=("r0", 1)),
            run(1, when="head", write=("r1", 1)),
            run(1, when="r1", write=("r2", 1)),
            run(1, when="!head", write=("r3", 1)),
            run(28, when="r3", write=("r3", 0)),
            port(0, when="!check_ok", write=("r0", 0)),
            fix(when="r2"),
        )
        issued = self.compare(program, [2, 0])
        self.assertEqual([i.execute for i in issued[:8]], [1, 0, 0, 1, 1, 1, 1, 0])
        self.assertEqual([i.regs_after for i in issued[:7]], [1, 1, 1, 3, 7, 15, 7])
        self.assertEqual((issued[34].regs_after, issued[35].regs), (6, 6))

    def test_store_without_a_quantum_gate(self):
        program = Program.compile(
            run(3),
            store(1, when="head", write=("r3", 1)),
            run(1, when="r3", write=("r3", 0)),
            run(29),
            port(0),
            fix(),
        )
        issued = self.compare(program, [4, 0])
        self.assertEqual((issued[3].execute, issued[3].regs_after), (0, 8))
        self.assertEqual((issued[4].execute, issued[4].regs_after), (1, 0))
        self.assertEqual((issued[38].execute, issued[38].regs_after), (0, 0))

    def test_longest_packet_and_retry_chain(self):
        program = Program.compile(
            run(1),
            run(33),
            port(4),
            fix(),
            run(34),
            port(7),
            fix(),
            run(34),
            port(10),
            fix(),
            run(34),
            port(13),
            fix(),
            run(34),
            port(0),
            fix(when="check_ok"),
        )
        issued = self.compare(program, [1, 2, 4, 8, 0])
        self.assertEqual([i.pc for i in issued[:-1:35]], [0, 4, 7, 10, 13])
        self.assertEqual((issued[-1].pc, issued[-1].execute, issued[-1].pc_after), (15, 1, 15))

    def test_every_single_bit_error(self):
        packet = DEFAULT.to_bytes()
        rows = []
        for i in range(8 * len(packet)):
            damaged = bytearray(packet)
            damaged[i // 8] ^= 1 << (i % 8)
            rows += [clock(reset=True), *load(damaged), clock(issue=True)]
        trace = self.simulate(rows)
        for result in trace[8 * len(packet) + 1 :: 8 * len(packet) + 2]:
            self.assertEqual((result.loaded, result.fault_after, result.execute), (0, 1, 0))

    def test_bad_program_with_good_crc(self):
        wait, dispatch, dock = DEFAULT.words
        for words in (
            (0,),
            (wait,),
            (wait, dispatch),
            (wait, dispatch, 0xC000),
            (0, dispatch, dock),
            (33, dispatch, dock),
            (35, dispatch, dock),
            (wait, 0x4010, dock),
            (wait, 0x4003, dock),
            (wait, 0x4001, dock),
            (wait, dispatch, dock, wait, 0x4003, dock),  # unreachable
            (wait, dispatch, dock | 1),
            (wait, dispatch, dock | 128),
            *((wait | bits, dispatch, dock) for bits in (64, 5 << 7, 5 << 11, 6 << 11, 7 << 11)),
        ):
            with self.subTest(words=words):
                count = len(words) - 1
                body = bytes([count << 4 | (15 ^ count)])
                body += b"".join(w.to_bytes(2, "big") for w in words)
                last = self.simulate(load(body + bytes([crc8(body)])))[-1]
                self.assertEqual((last.loaded_after, last.fault_after), (0, 1))

    def test_stale_or_missing_feedback(self):
        reader = Program.compile(run(3), run(31, when="head"), port(0), fix())
        start = load(reader.to_bytes()) + [clock(i, issue=True) for i in range(3)]
        valid = start + [clock(2, head=1), clock(3, issue=True), clock(4, issue=True)]
        normal = load(DEFAULT.to_bytes()) + [clock(i, issue=True) for i in range(34)]
        failed = normal + [clock(33, checks=1), clock(34, issue=True)]
        done = normal + [clock(33, checks=0), clock(34, issue=True), clock(35, issue=True)]
        for prefix, invalid in (
            (start, clock(3, issue=True)),  # no first head
            (valid, clock(5, issue=True)),  # stale head from lap 2
            (start + [clock(2, head=1)], clock(2, head=1)),  # duplicate
            (normal, clock(34, issue=True)),  # no CHECK
            (failed + normal[-34:], clock(34, issue=True)),  # stale CHECK on retry
            (failed, clock(35, issue=True)),  # FIX after rejection
            (done, clock(36, issue=True)),  # halted
            (load(DEFAULT.to_bytes())[:-1], clock(issue=True)),  # incomplete load
            (load(DEFAULT.to_bytes()), clock(1, issue=True)),  # skipped lap
        ):
            with self.subTest(length=len(prefix), pins=invalid):
                trace = self.simulate(prefix + [invalid, clock()])
                self.assertFalse(trace[-3].fault_after)
                self.assertEqual((trace[-2].fault, trace[-2].execute), (1, 0))
                self.assertEqual(trace[-1].fault_after, 1)


if __name__ == "__main__":
    unittest.main()
