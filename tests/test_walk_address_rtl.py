"""Drive the serial replay engine with packets and compare every control line."""

from itertools import combinations, permutations
from pathlib import Path
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest


RTL = Path(__file__).resolve().parents[1] / "rtl" / "walk_address_replay.sv"
IDLE = bytes(13) + b"\xff"

BENCH = r"""
module bench #(parameter integer D = 7);
    logic clk=0, rst, ce, bit_valid, din;
    wire [$clog2(14*(D+1))-1:0] step;
    wire play_valid, fault;
    wire [6:0] xx;
    wire [13:0] zz, prep_x, prep_z, read_x, read_z;
    walk_address_replay #(.D(D)) dut(.*);
    wire [78:0] actual = {fault, play_valid, xx, zz, prep_x, prep_z, read_x, read_z};
    logic [78:0] expected;
    logic [3:0] pins;
    integer fd, expected_step, ticks=0;

    initial begin
        fd = $fopen("vectors.txt", "r");
        if (!fd) $fatal(1, "cannot read replay vectors");
        while ($fscanf(fd, "%h %d %h", pins, expected_step, expected) == 3) begin
            {rst,ce,bit_valid,din} = pins;
            #1;
            if (!rst && (step !== expected_step || actual !== expected))
                $fatal(1, "tick %d, step %d/%d, controls %h/%h",
                       ticks,step,expected_step,actual,expected);
            #1 clk=1; #1 clk=0;
            ticks=ticks+1;
        end
        $display("Checked %0d clocks", ticks);
        $finish;
    end
endmodule
"""


def packet_bits(packet):
    return "".join(f"{octet:08b}" for octet in packet)


def crc_byte(data):
    remainder = 0
    for octet in data:
        remainder ^= octet
        for _ in range(8):
            remainder = ((remainder << 1) ^ (7 if remainder & 128 else 0)) & 255
    return remainder ^ 0xFF


def masks(window, first, last):
    vertical = sum(1 << a for a, b in window.joins if b == a + 7)
    horizontal = sum(1 << a for a, b in window.joins if b == a + 1)
    result = (vertical << 14) | horizontal
    for enabled, actions in ((first, window.prep), (last, window.read)):
        for axis in "XZ":
            bits = sum(1 << i for i, basis in actions.items() if enabled and basis == axis)
            result = (result << 14) | bits
    return result


class Stream:
    def __init__(self, d, clocks):
        self.d = d
        self.clocks = clocks
        self.vectors = []
        self.reset()

    def reset(self):
        self.vectors.append("8 0 0")
        self.playing = None
        self.fault = False

    def send(self, bits, successor, *, late=True):
        """Check the current lap during receipt, including edges with ce low."""
        ticks = 14 * (self.d + 1) * self.clocks
        assert len(bits) <= ticks
        offset = ticks - len(bits) if late else 0
        for t in range(ticks):
            step, substep = divmod(t, self.clocks)
            slot, phase = divmod(step, self.d)
            active = self.playing is not None
            expected = (int(self.fault) << 78) | (int(active) << 77)
            if active and slot < 13:
                expected |= masks(self.playing[slot], phase == 0, phase == self.d - 1)
            pos = t - offset
            # Keep DIN high when invalid so an accidental sample is visible.
            pins = 2 + int(bits[pos]) if 0 <= pos < len(bits) else 1
            if substep == self.clocks - 1:
                pins |= 4
            self.vectors.append(f"{pins:x} {step} {expected:x}")
        self.fault |= successor is None
        self.playing = None if self.fault else successor

    def check(self, case):
        with TemporaryDirectory() as work:
            Path(work, "vectors.txt").write_text("\n".join(self.vectors) + "\n")
            Path(work, "bench.sv").write_text(BENCH)
            subprocess.run(
                [
                    "iverilog",
                    "-g2012",
                    "-Wall",
                    "-s",
                    "bench",
                    f"-Pbench.D={self.d}",
                    "-o",
                    "replay.vvp",
                    RTL,
                    "bench.sv",
                ],
                cwd=work,
                check=True,
                timeout=30,
            )
            result = subprocess.run(
                ["vvp", "replay.vvp"],
                cwd=work,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=30,
            )
            case.assertEqual(result.returncode, 0, result.stdout)
            case.assertIn(f"Checked {len(self.vectors)} clocks", result.stdout)


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
class AddressReplayTests(unittest.TestCase):
    def test_back_to_back_all_addresses(self):
        from php.walk_address import compile_gate, decode

        packets = [compile_gate("CX", a, b) for a, b in permutations(range(5), 2)]
        packets += [compile_gate("SWAP", a, b) for a, b in combinations(range(5), 2)]
        for d, clocks in ((3, 2), (5, 2), (7, 1), (9, 1)):
            with self.subTest(d=d):
                stream = Stream(d, clocks)
                for j, packet in enumerate(packets):
                    self.assertEqual(len(packet), 14)
                    self.assertEqual(crc_byte(packet[:-1]), packet[-1])
                    windows = tuple(decode(packet))
                    self.assertEqual(len(windows), 13)
                    stream.send(packet_bits(packet), windows, late=j % 2 == 0)
                # Exercise both the final compiled command and a legal idle lap.
                stream.send(packet_bits(IDLE), tuple(decode(IDLE)))
                stream.send(packet_bits(IDLE), tuple(decode(IDLE)))
                stream.check(self)

    def test_bad_packets_never_reach_live_outputs(self):
        from php.walk_address import compile_gate, decode

        good = compile_gate("CX", 0, 4)
        windows = tuple(decode(good))
        valid = packet_bits(good)
        corrupt = [valid[:i] + str(1 - int(b)) + valid[i + 1 :] for i, b in enumerate(valid)]
        # Use a correct checksum on illegal commands to isolate field checks.
        for byte in (1, 0x80, 9 << 3, (1 << 3) | 5, (5 << 3) | 4, (8 << 3) | 4):
            data = bytes(12) + bytes([byte])
            corrupt.append(packet_bits(data + bytes([crc_byte(data)])))
        # Both short and overlong memory frames have the correct CRC residue.
        idle = packet_bits(IDLE)
        corrupt += ["", idle[1:], "0" + idle, "0" * 112, "1" * 112]
        stream = Stream(7, 2)
        for j, bad in enumerate(corrupt):
            stream.reset()
            stream.send(valid, windows)
            stream.send(bad, None, late=j % 2 == 0)
            stream.send(valid, windows)
            stream.send(valid, windows)  # a good packet cannot clear the fault
        stream.check(self)
