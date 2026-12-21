"""Check the physical Y reader queue against a deque of full pin rows."""

import subprocess
import unittest
from collections import deque
from pathlib import Path
from random import Random
from shutil import which
from tempfile import TemporaryDirectory

RTL = Path(__file__).resolve().parents[1] / "rtl" / "walk_lake_reader_fifo.sv"

BENCH = r"""
module tb #(parameter integer D=7, DEPTH=32);
    localparam integer M=28*(D+1)*(D+1);
    reg clk=0,rst=1,push_valid=0,face_valid=0,ready=0;
    reg [2*M-1:0] push_pins,expected;
    reg [M-1:0] face_pins;
    wire [2*M-1:0] pins;
    wire valid,push_ready;
    wire [$clog2(DEPTH+1)-1:0] fill;
    walk_lake_reader_fifo #(.D(D),.DEPTH(DEPTH)) dut(.*);
    integer n=0,size;
    reg [3:0] controls;
    reg [1:0] handshake;
    initial begin
        #1; clk=1; #1; clk=0;
        while($fscanf(32'h80000000, "%b %h %h %d %b %h",
                      controls,push_pins,face_pins,size,handshake,expected)==6) begin
            {rst,push_valid,face_valid,ready}=controls;
            #1;
            if(fill!==size || {valid,push_ready}!==handshake)
                $fatal(1,"cycle %0d: fill=%0d valid=%b push_ready=%b",n,fill,valid,push_ready);
            if(valid && pins!==expected) $fatal(1,"wrong head on cycle %0d",n);
            clk=1; #1; clk=0; n=n+1;
        end
        $display("checked %0d",n);
    end
endmodule
"""


def vectors(d, depth):
    rng = Random(347 + depth)
    width = 28 * (d + 1) ** 2
    queue = deque()
    face = 0
    rows = []

    def payload():
        return rng.getrandbits(2 * width)

    def cycle(push=None, *, amend=None, ready=False, reset=False):
        nonlocal face
        pop = bool(queue) and ready
        space = len(queue) < depth or pop
        head = queue[0] ^ face if queue else 0
        control = (reset, push is not None, amend is not None, ready)
        flags = "".join(str(int(b)) for b in control)
        data = push if push is not None else payload()
        correction = amend if amend is not None else rng.getrandbits(width)
        rows.append(
            f"{flags} {data:x} {correction:x} {len(queue)} "
            f"{int(bool(queue))}{int(space)} {head:x}"
        )
        if reset:
            queue.clear()
            face = 0
            return
        if pop:
            queue.popleft()
            face = 0
        if space and push is not None:
            queue.append(push)
        if amend is not None:
            face = amend

    # Empty reads, simultaneous first push and face, stalled head, and
    # two all-zero physical rows. Only the first has its low half changed.
    cycle(ready=True)
    cycle(0, amend=(1 << width) - 1)
    cycle()
    cycle(0, ready=True)
    cycle(ready=True)
    # A face can arrive before the row. A reset drops both the face and
    # buffered data without requiring any reset logic on the row storage.
    cycle(amend=rng.getrandbits(width))
    cycle(payload())
    cycle(ready=True)
    cycle(payload(), amend=rng.getrandbits(width))
    cycle(reset=True)
    cycle(0)
    cycle(ready=True)
    # Fill completely, hold the unaccepted word, then replace the old
    # head on every edge through multiple pointer wraps.
    for _ in range(depth):
        cycle(payload())
    held = payload()
    cycle(held)
    cycle(held, amend=rng.getrandbits(width))
    cycle(held)
    cycle(held, ready=True)
    for _ in range(3 * depth):
        cycle(payload(), ready=True)
    while queue:
        cycle(ready=True)
    # Repeat without a reset. Randomly stall both endpoints.
    for _ in range(3):
        cycle(payload(), amend=rng.getrandbits(width))
        held = None
        for _ in range(64):
            if held is None and rng.randrange(3):
                held = payload()
            ready = bool(rng.randrange(2))
            accepted = len(queue) < depth or ready
            cycle(held, ready=ready)
            if accepted:
                held = None
        cycle(held, ready=True)
        while queue:
            cycle(ready=True)
    cycle(ready=True)
    return rows


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
class ReaderFIFOTests(unittest.TestCase):
    def test_pins_face_backpressure_and_wrap(self):
        with TemporaryDirectory() as temp:
            bench = Path(temp) / "tb.sv"
            bench.write_text(BENCH)
            exe = Path(temp) / "tb.vvp"
            for d, depth in ((7, 32), (7, 1), (9, 3), (17, 19)):
                with self.subTest(d=d, depth=depth):
                    subprocess.run(
                        [
                            "iverilog",
                            "-g2012",
                            "-Wall",
                            "-s",
                            "tb",
                            f"-Ptb.D={d}",
                            f"-Ptb.DEPTH={depth}",
                            "-o",
                            exe,
                            RTL,
                            bench,
                        ],
                        check=True,
                    )
                    rows = vectors(d, depth)
                    proc = subprocess.run(
                        ["vvp", exe],
                        check=False,
                        input="\n".join(rows) + "\n",
                        capture_output=True,
                        text=True,
                        timeout=20,
                    )
                    self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                    self.assertEqual(proc.stdout.strip(), f"checked {len(rows)}")
