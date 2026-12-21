"""Compare serial issue, stalls, local feedback and terminal states with the compiler."""

import subprocess
import unittest
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory
from zlib import crc32

from php.walk_address import crc8
from php.walk_lake_program import (
    ROUTES,
    Image,
    Measure,
    TakeT,
    When,
    compile_ccz,
    issue,
    pack_sequence,
)
from php.walk_pair_program import DEFAULT, Program, fix, port, run, store

ROOT = Path(__file__).resolve().parents[1]
RESET = "1000000000"
IDLE = "0000000000"
ADVANCE = "0001000000"
ABORT = "0001100000"


def load(wire):
    return ["01" + bit + "0000000" for b in wire for bit in f"{b:08b}"]


def envelope(body):
    return body + crc32(body).to_bytes(4, "big")


def checked(body):
    return body + bytes([crc8(body)])


def clifford(*ids):
    """Encode independently of the compiler to test the literal wire format."""
    return checked(bytes([0x60 | len(ids), *ids]))


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
class LakeProgramRTL(unittest.TestCase):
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
                "walk_lake_program_tb",
                "-o",
                cls.exe,
                ROOT / "rtl/walk_lake_program.sv",
                ROOT / "tests/walk_lake_program_tb.sv",
            ],
            check=True,
        )

    def simulate(self, rows, *, include_mid=False):
        path = self.exe.with_suffix(".txt")
        path.write_text("\n".join(rows) + "\n")
        result = subprocess.run(
            ["vvp", self.exe, f"+INPUT={path}"],
            capture_output=True,
            text=True,
            check=True,
        )
        return [
            tuple(map(int, line.split()[1:] if include_mid else line.split()[1:-2]))
            for line in result.stdout.splitlines()
            if line.startswith("P ")
        ]

    def compare(self, images, verdicts):
        wire = pack_sequence(i.to_bytes() for i in images)
        rows = [RESET, *load(wire), IDLE]
        expected = []
        exhausted = False
        for req, image in enumerate(images):
            machine = image.program.machine()
            for attempt, syndrome in enumerate(verdicts[req]):
                head = checks = None
                stop = 35 if syndrome else 36 + len(image.tail)
                for index in range(stop):
                    block = 43 if index == 35 and isinstance(image, TakeT) else index
                    pc, regs = machine.pc, machine.regs
                    if index < 36:
                        op = issue(image, machine, block, head, checks)
                        gate, inverse = op.gate, op.inverse
                    else:
                        gate, inverse = image.tail[block - 36], False
                    last = req == len(images) - 1 and not syndrome and index == stop - 1
                    row = (
                        1,
                        0,
                        0,
                        0,
                        0,
                        req,
                        attempt,
                        block,
                        pc,
                        regs,
                        ROUTES.index(gate),
                        inverse,
                        last,
                        head is not None,
                        head or 0,
                        checks is not None,
                        checks or 0,
                    )
                    # Change the feedback pins during a stall. The issued
                    # gate, locals, and both measurement registers must hold.
                    expected.extend((row, row))
                    rows.append("0000011111")
                    bit = (req + attempt + block // 2) % 2
                    rows.append(f"00010{bit}{syndrome:04b}")
                    if block in range(2, 31, 2):
                        head = bit
                    if block == 33:
                        checks = syndrome
                if not syndrome:
                    break
            if syndrome:
                self.assertEqual(attempt + 1, image.limit)
                exhausted = True
                break
        trace = self.simulate(rows + [ADVANCE])
        self.assertEqual(len(trace), len(expected) + 2)
        for i, (actual, target) in enumerate(zip(trace[:-2], expected, strict=True)):
            self.assertEqual(actual, target, f"issue {i // 2}")
        self.assertEqual(trace[-1], trace[-2])
        self.assertEqual(trace[-1][:5], (0, 0, 1, exhausted, 0))
        self.assertEqual(trace[-1][9:13], (machine.regs, 0, 0, 0))

    def test_ccz_retry_and_tail(self):
        self.compare(compile_ccz(0, 1, 2), [[0], [3, 0], [0], [0], [6, 9, 0], [0], [0]])

    def test_take_t_is_a_factory_with_a_transfer_instead_of_fix(self):
        self.compare([TakeT(), Image.bind(), TakeT(2)], [[1, 1, 0], [0], [0]])
        for limit in range(1, 4):
            self.compare([TakeT(limit), Image.bind()], [[3] * limit])

    def test_mid_retirement_and_reuse(self):
        # Each instruction is held with a nonzero input, then retired
        # with its actual mid value. A later Measure can read and write
        # the very same register. Its own basis uses the previous value.
        for reg in range(4):
            mask = 1 << reg
            sequence = (
                Measure(3, "Z", "X", reg),
                When(1, "Z", reg),
                Measure(4, "X", "Y", reg, reg),
                When(2, "X", reg, True),
                Measure(4, "Z", "Z", reg, reg),
                When(0, "X", reg),
            )
            rows = [RESET, *load(pack_sequence(i.to_bytes() for i in sequence)), IDLE]
            for bit in (1, 0, 0, 1, 1, 0):
                rows.extend(["1" + IDLE, "0" + IDLE, str(bit) + ADVANCE])
            trace = self.simulate(rows, include_mid=True)
            for i, (block, route, inverse, mid, dest) in enumerate(
                (
                    (44, 19, 0, 0, reg),
                    (45, 25, 0, mask, 0),
                    (44, 4, 1, mask, reg),
                    (45, 18, 0, 0, 0),
                    (44, 4, 0, 0, reg),
                    (45, 16, 0, mask, 0),
                )
            ):
                expected = (
                    1,
                    0,
                    0,
                    0,
                    0,
                    i,
                    0,
                    block,
                    0,
                    0,
                    route,
                    inverse,
                    i == 5,
                    0,
                    0,
                    0,
                    0,
                    mid,
                    dest,
                )
                self.assertEqual(trace[3 * i : 3 * i + 3], [expected] * 3)
            self.assertEqual(trace[-1][:5], (0, 0, 1, 0, 0))
            self.assertEqual(trace[-1][-2:], (mask, 0))

    def test_mid_survives_retry_and_reset(self):
        # Literal encoding independent of the host packer. Set m3, reject
        # one T batch, accept another, then use m3 twice.
        wire = envelope(
            b"\xa3"
            + checked(b"\xc1\x18")
            + checked(b"\xe1")
            + checked(b"\xcc\x47")
            + checked(b"\xdb\x03")
        )
        rows = [RESET, *load(wire), IDLE, "1" + ADVANCE]
        rows += ["0001000011"] * 35 + [ADVANCE] * 36 + [ADVANCE] * 2
        trace = self.simulate(rows, include_mid=True)
        self.assertEqual(trace[0][-2:], (0, 3))
        self.assertTrue(all(r[-2] == 8 for r in trace[1:]))
        self.assertEqual(trace[36][5:8], (1, 1, 0))
        self.assertEqual(trace[-4][5:12], (1, 1, 43, 2, 0, 0, 0))
        self.assertEqual(trace[-3][5:12], (2, 0, 44, 0, 0, 4, 1))
        self.assertEqual(trace[-2][5:12], (3, 0, 45, 0, 0, 27, 0))
        self.assertEqual(trace[-1][:5], (0, 0, 1, 0, 0))
        # Abort beats meter capture even on a simultaneous advance.
        trace = self.simulate(
            rows + [RESET, *load(wire), IDLE, "1" + ABORT], include_mid=True
        )
        self.assertEqual(trace[-1][:5], (0, 0, 1, 0, 1))
        self.assertEqual(trace[-1][-2:], (0, 0))

    def test_both_basis_and_pauli_branches(self):
        # Write m1 and perform two non-overwriting reads. Independent
        # changes to m2 must never affect the conditional Pauli.
        rows, expected = [], []
        for wire in range(5):
            for bit in (0, 1):
                for axis in "XZ":
                    for inv in (False, True):
                        sequence = (
                            Measure(4, dest=1),
                            Measure(wire, axis, dest=2, when=1),
                            When(wire, axis, 1, inv),
                        )
                        job = pack_sequence(i.to_bytes() for i in sequence)
                        rows.extend(
                            [
                                RESET,
                                *load(job),
                                IDLE,
                                str(bit) + ADVANCE,
                                "1" + ADVANCE,
                                ADVANCE,
                            ]
                        )
                        basis = (axis == "X") ^ bit
                        expected.append(
                            (
                                wire + 8 * basis,
                                wire + 8 * (axis == "Z") + 16 * (bit ^ inv),
                            )
                        )
        trace = self.simulate(rows, include_mid=True)
        for i, (measure, action) in enumerate(expected):
            first, dependent, when, done = trace[4 * i : 4 * i + 4]
            self.assertEqual(first[-2:], (0, 1))
            self.assertEqual((dependent[10], when[10]), (measure, action))
            self.assertEqual(when[-2], dependent[-2] | 4)
            self.assertEqual(done[:5], (0, 0, 1, 0, 0))

    def test_invalid_mid_packets(self):
        first = checked(b"\xc4\x08")  # writes m1
        bodies = (
            b"\xc5\x00",
            b"\xc4\x01",
            b"\xc4\x06",
            b"\xc1\x40",
            b"\xc3\x60",
            b"\xc4\x80",
            b"\xd1\x00",
            b"\xd1\x09",
            b"\xdf\x01",
            b"\xe3",
            b"\xe4",
        )
        bad = [b"\xa1" + first + checked(x) for x in bodies]
        bad.extend([b"\xa0" + checked(b"\xc1\x0d"), b"\xa0" + checked(b"\xdb\x05")])
        for req in (checked(b"\xcc\x45"), checked(b"\xdb\x05"), checked(b"\xe0")):
            bad.extend(
                (
                    b"\xa1" + first + req[:-1],
                    b"\xa1" + first + req[:-1] + bytes([req[-1] ^ 1]),
                )
            )
        self.assert_rejected([load(envelope(body)) for body in bad])

    def test_terminal_readout(self):
        rows = []
        for mask in range(32):
            wire = envelope(b"\xa0" + checked(bytes([0x80 | mask])))
            rows.extend([RESET, *load(wire), IDLE, "0000011111", ADVANCE, ADVANCE])
        trace = self.simulate(rows)
        self.assertEqual(len(trace), 4 * 32)
        for mask in range(32):
            first, held, done, idle = trace[4 * mask : 4 * mask + 4]
            self.assertEqual(
                first, (1, 0, 0, 0, 0, 0, 0, 42, 0, 0, mask, 0, 1, 0, 0, 0, 0)
            )
            self.assertEqual(held, first)
            self.assertEqual(idle, done)
            self.assertEqual(done[:5], (0, 0, 1, 0, 0))

        # In the same job, route 31 is H4 at block 36 and all-X at 42.
        wire = envelope(
            b"\xaf" + Image.bind().to_bytes() + clifford(31) * 14 + checked(b"\x9f")
        )
        trace = self.simulate([RESET, *load(wire), IDLE] + [ADVANCE] * (36 + 14 + 1))
        self.assertEqual([r[12] for r in trace[:-1]], [0] * 50 + [1])
        self.assertEqual(trace[-3][5:11], (14, 0, 36, 0, 0, 31))
        self.assertEqual(trace[-2][5:11], (15, 0, 42, 0, 0, 31))
        self.assertEqual(trace[-1][:5], (0, 0, 1, 0, 0))

    def test_terminal_readout_after_factory(self):
        body = Image.bind(limit=1, tail=(ROUTES[1],) * 6).to_bytes()
        wire = envelope(b"\xa1" + body + checked(b"\x80"))
        start = [RESET, *load(wire), IDLE]
        trace = self.simulate(start + [ADVANCE] * 43)
        # The consecutive block indices 41 and 42 straddle a request boundary.
        self.assertEqual(trace[-3][5:8], (0, 0, 41))
        self.assertEqual(trace[-2][5:11], (1, 0, 42, 0, 0, 0))
        self.assertEqual(trace[-2][12:], (1, 0, 0, 0, 0))
        self.assertEqual(trace[-1][:5], (0, 0, 1, 0, 0))
        rejected = self.simulate(start + ["0001000011"] * 43)
        self.assertTrue(all(r[5] == 0 and not r[12] for r in rejected))
        self.assertEqual(rejected[-1][:5], (0, 0, 1, 1, 0))

    def test_invalid_terminal_readout(self):
        last = checked(b"\x9f")
        bad = [
            b"\xa1" + last + following
            for following in (last, clifford(31), Image.bind().to_bytes())
        ]
        bad.extend((b"\xa0\x9f\xd5", b"\xa0\x80", b"\xa0" + last + b"\x00"))
        self.assert_rejected([load(envelope(body)) for body in bad])

    def test_clifford_all_routes_and_packet_lengths(self):
        packets = [tuple(1 + (6 * i + j) % 31 for j in range(6)) for i in range(10)]
        packets += [(31,) * n for n in range(1, 7)]
        wire = envelope(b"\xaf" + b"".join(clifford(*ids) for ids in packets))
        rows = [RESET, *load(wire), IDLE]
        expected = []
        for req, ids in enumerate(packets):
            for i, route in enumerate(ids):
                last = req == 15 and i == len(ids) - 1
                # Zero PC, locals and feedback, even with changing meter
                # inputs during stalls and at every advance edge.
                row = (1, 0, 0, 0, 0, req, 0, 36 + i, 0, 0, route, 0, last, 0, 0, 0, 0)
                expected.extend([row] * 3)
                rows.extend(["0000011111", IDLE, "0001011111"])
        trace = self.simulate(rows + [ADVANCE])
        self.assertEqual(trace[:-2], expected)
        self.assertEqual(trace[-1], trace[-2])
        self.assertEqual(trace[-1][:5], (0, 0, 1, 0, 0))

    def test_clifford_around_retries_and_tails(self):
        program = Program.compile(
            run(34, when="!r0", write=("r0", 1)), port(0), fix(when=True)
        )
        job = Image.bind(program, tail=(ROUTES[22],), limit=2).to_bytes()
        wire = envelope(
            b"\xa4" + clifford(31) + job + clifford(25, 31, 25) + job + clifford(31)
        )
        rows = [RESET, *load(wire), IDLE, ADVANCE]  # first H4
        # CHECK 3, then CHECK 0 on the retry, followed by a second successful job.
        rows += ["0001010011"] * 35 + ["0001010000"] * 37
        rows += [ADVANCE] * 3 + ["0001010000"] * 37 + [ADVANCE]
        trace = self.simulate(rows)
        self.assertEqual(trace[-1][:5], (0, 0, 1, 0, 0))
        self.assertTrue(all(r[:5] == (1, 0, 0, 0, 0) for r in trace[:-1]))
        self.assertEqual([r[12] for r in trace[:-1]], [0] * (len(trace) - 2) + [1])
        for req in (1, 3):
            issued = [r for r in trace[:-1] if r[5] == req]
            self.assertEqual(issued[0][6:11], (0, 0, 0, 0, 4))
            self.assertEqual(issued[0][13:], (0, 0, 0, 0))
            self.assertEqual(issued[-1][6:11], (int(req == 1), 36, 2, 1, 22))
            self.assertEqual(issued[-1][13:], (1, 1, 1, 0))
        for req, ids in ((0, [31]), (2, [25, 31, 25]), (4, [31])):
            issued = [r for r in trace[:-1] if r[5] == req]
            self.assertEqual([r[10] for r in issued], ids)
            for i, row in enumerate(issued):
                self.assertEqual(row[6:10], (0, 36 + i, 0, 0))
                self.assertEqual(row[11], 0)
                self.assertEqual(row[13:], (0, 0, 0, 0))

    def test_clifford_abort_and_exhaustion(self):
        single = envelope(b"\xa0" + clifford(31, 4, 31))
        for count in range(3):
            rows = [RESET, *load(single), IDLE] + [ADVANCE] * count
            trace = self.simulate(rows + [ABORT, ADVANCE])
            self.assertEqual(trace[-1], trace[-2])
            self.assertEqual(trace[-1][:5], (0, 0, 1, 0, 1))
            self.assertEqual(trace[-1][5:10], trace[-3][5:10])
        wire = envelope(b"\xa1" + Image.bind(limit=1).to_bytes() + clifford(31))
        trace = self.simulate([RESET, *load(wire), IDLE] + ["0001000011"] * 36)
        self.assertEqual(trace[-1][:5], (0, 0, 1, 1, 0))
        self.assertEqual(trace[-1][5:8], (0, 0, 34))

    def test_invalid_clifford_packets(self):
        valid = clifford(31)
        malformed = [
            clifford(),
            clifford(*range(1, 8)),
            clifford(0),
            clifford(32),
            clifford(255),
            checked(bytes([0x69, 31])),
            checked(bytes([0x62, 31])),
            checked(bytes([0x61, 31, 31])),
            valid[:-1] + bytes([valid[-1] ^ 1]),
        ]
        self.assert_rejected(
            [load(envelope(b"\xa1" + valid + bad)) for bad in malformed]
        )

    def test_old_locals_feedback_and_alternate_entry(self):
        body = Program.compile(
            run(3, when="!r0", write=("r0", 1)),
            store(1, when="head", write=("r1", 1)),
            run(30, when="r1", write=("r1", 0)),
            port("retry", when="!check_ok", write=("r2", 1)),
            fix(when="check_ok"),
            "retry",
            store(3, when="r2", write=("r0", 0)),
            run(31, when="head", write=("r3", 1)),
            port(0, when="check_ok", write=("r2", 0)),
            fix(when="r3"),
        )
        self.compare([Image.bind(body)] * 3, [[15, 0], [1, 2, 0], [0]])

    def test_maximum_frame_and_all_routes(self):
        program = Program.compile(
            run(1, when=True),
            run(33),
            port(13),
            fix(),
            run(34),
            port(0),
            fix(),
            run(34),
            port(4),
            fix(),
            run(34),
            port(7),
            fix(),
            run(34),
            port(10),
            fix(when="check_ok"),
        )
        images = [
            Image.bind(
                program,
                {0: ROUTES[i + 1]},
                tail=[ROUTES[1 + (6 * i + j) % 30] for j in range(6)],
            )
            for i in range(16)
        ]
        self.compare(images, [[1] * (i % 3) + [0] for i in range(16)])

    def test_exhaustion_skips_fix_tail_and_later_requests(self):
        for limit in range(1, 4):
            first = Image.bind(limit=limit, tail=(ROUTES[1],))
            self.compare([first, Image.bind()], [[3] * limit])

    def test_abort_preempts_even_final_advance(self):
        wire = pack_sequence([Image.bind().to_bytes()])
        for block in (0, 2, 33, 34, 35):
            rows = [RESET, *load(wire), IDLE] + [ADVANCE] * block
            trace = self.simulate(rows + [ABORT, ADVANCE])
            self.assertEqual(trace[-1], trace[-2])
            self.assertEqual(trace[-1][:5], (0, 0, 1, 0, 1))
            self.assertEqual(trace[-1][5:10], trace[-3][5:10])

    def assert_rejected(self, frames):
        rows = []
        for frame in frames:
            rows.extend([RESET, *frame, IDLE, ADVANCE])
        trace = self.simulate(rows)
        self.assertEqual(len(trace), 2 * len(frames))
        for i, status in enumerate(trace):
            self.assertEqual(status[:5], (0, 1, 0, 0, 0), f"frame {i // 2}")

    def test_bit_errors_truncation_overrun_and_interrupted_load(self):
        wire = pack_sequence([Image.bind().to_bytes()])
        frames = []
        for bit in range(len(wire) * 8):
            damaged = bytearray(wire)
            damaged[bit // 8] ^= 1 << (bit % 8)
            frames.append(load(damaged))
        valid = load(wire)
        frames.extend([valid[:1], valid[:-1], valid + valid[:1], valid[:80]])
        self.assert_rejected(frames)
        trace = self.simulate([RESET, ADVANCE, *valid, IDLE])
        self.assertEqual(trace[-1][:2], (0, 1))

    def test_invalid_fields_with_repaired_checksums_in_second_request(self):
        good = Image.bind().to_bytes()
        wait, dispatch, dock = DEFAULT.words
        malformed = [
            checked(bytes([header]) + good[1:-1]) for header in (0, 0x58, 0x57)
        ]
        malformed += [
            checked(good[:9] + bytes(ids))
            for ids in ((31, 4, 0), (0, 4, 0), (4, 0, 0), (4, 4, 2))
        ]
        malformed += [
            checked(bytes([0x51]) + good[1:-1] + bytes([tail])) for tail in (0, 31)
        ]
        malformed += [
            good[:-1] + bytes([good[-1] ^ 1]),
            checked(good[:8] + bytes([good[8] ^ 1]) + good[9:-1]),
            checked(good[:1] + checked(b"\x2c" + good[2:8]) + good[9:-1]),
        ]
        for words in (
            (0, dispatch, dock),
            (33, dispatch, dock),
            (35, dispatch, dock),
            (wait, dispatch | 1, dock),
            (wait, dispatch, dock | 1),
            (wait, dispatch, dock) * 2,
            (wait, dispatch, wait),
            *(
                (wait | field, dispatch, dock)
                for field in (64, 5 << 7, 5 << 11, 6 << 11, 7 << 11)
            ),
        ):
            n = len(words) - 1
            inner = checked(
                bytes([n << 4 | (15 ^ n)])
                + b"".join(w.to_bytes(2, "big") for w in words)
            )
            malformed.append(
                checked(b"\x50" + inner + bytes(4 if w < 32768 else 0 for w in words))
            )
        frames = [load(envelope(b"\xa1" + good + bad)) for bad in malformed]
        frames += [load(envelope(bytes([tag]) + good)) for tag in (0x90, 0xA1)]
        self.assert_rejected(frames)
