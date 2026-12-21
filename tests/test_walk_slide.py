"""State transport on the physical checkerboard, independently of CA arithmetic."""

import subprocess
import unittest
from importlib.util import find_spec
from pathlib import Path
from random import Random
from shutil import which
from tempfile import TemporaryDirectory

from php.walk_bottom_local import Bottom
from php.walk_ca import Schedule, SeamCA
from php.walk_circuit import checks

SOURCE = Path(__file__).resolve().parents[1] / "rtl/walk_slide.sv"


def simulate(width, bits, lanes, frames):
    """Each tuple gives physical writes by x and the expected state after motion."""
    vectors = []
    for writes, expected in frames:
        mask = sum(1 << x for x in writes)
        word = sum(v << (x * bits) for x, v in writes.items())
        result = sum(v << (x * bits) for x, v in expected.items())
        vector = (((mask << (width * bits)) | word) << (width * bits)) | result
        vectors.append(f"{vector:x}\n")
    bench = f"""
module tb;
    localparam integer WIDTH={width}, BITS={bits}, LANES={lanes};
    localparam integer N=WIDTH*BITS, STEPS={len(vectors)}, BEATS={-(-bits // lanes)};
    reg clk=0, rst=1, en=0, start=0;
    reg [WIDTH-1:0] write_mask;
    reg [N-1:0] next_state, expected, held;
    wire [N-1:0] state;
    wire ready, busy;
    reg [2*N+WIDTH-1:0] vectors [0:STEPS-1];
    integer t, beat;
    walk_slide #(.WIDTH(WIDTH), .BITS(BITS), .LANES(LANES)) dut(.*);
    task tick;
        begin #1; clk=1; #1; clk=0; #1; end
    endtask
    initial begin
        $readmemh("vectors.hex",vectors);
        tick;
        if (state!==0 || busy!==0 || ready!==0) $fatal(1,"bad reset");
        rst=0;
        for(t=0; t<STEPS; t=t+1) begin
            {{write_mask,next_state,expected}} = vectors[t];
            start=1;
            en=0;
            held=state;
            tick;
            if (state!==held || busy!==0 || ready!==0) $fatal(1,"bad input stall");
            en=1; #1;
            if (ready!==1) $fatal(1,"not ready at step %0d",t);
            tick;
            // Attempts to overwrite data during motion must be ignored.
            write_mask='1;
            next_state='x;
            for(beat=0; beat<BEATS; beat=beat+1) begin
                if (ready!==0 || busy!==1) $fatal(1,"short move %0d/%0d",t,beat);
                if ((t+beat)%9==0) begin
                    held=state; en=0; tick; en=1;
                    if (state!==held || busy!==1) $fatal(1,"bad shift stall");
                end
                tick;
            end
            if (ready!==1 || busy!==0 || state!==expected) $fatal(1,"step %0d",t);
            start=0; tick;
            if (state!==expected || busy!==0) $fatal(1,"bad coast");
        end
        start=1; tick;
        rst=1; tick;
        if (state!==0 || busy!==0) $fatal(1,"bad mid-transfer reset");
        $finish;
    end
endmodule
"""
    with TemporaryDirectory() as tmp:
        Path(tmp, "tb.sv").write_text(bench)
        Path(tmp, "vectors.hex").write_text("".join(vectors))
        subprocess.run(
            ["iverilog", "-g2012", "-s", "tb", "-o", "sim", SOURCE, "tb.sv"], cwd=tmp, check=True
        )
        subprocess.run(["vvp", "sim"], cwd=tmp, check=True, stdout=subprocess.PIPE)


def snapshots(d, ticks):
    """Actual one-hot fields from the closed memory run in co-moving coordinates."""
    front = Bottom(d, "walk")
    upper = SeamCA(d, ticks, Schedule((4, 8, 16, 32), split_phase=1, prefer_young=True))
    random = Random(26741)
    sites = [(x, j) for x in range(1, d) for j in range((d - x) % 2, d + 1, 2)]
    for t in range(ticks):
        # This center charge reaches the untimed layer on update 30.
        hits = [(0, 3, 4)] if not t else []
        if t > 31:
            hits = [(t, x, j) for x, j in sites if random.random() < 0.1]
        up, _ = front.push(t, hits)
        upper.push({q: 1 for q in up})
        words = {}
        for x, j in sites:
            word = 0
            for age in (0, 1):
                hit = (t - age, x, j)
                word |= ((hit in front.q) + 2 * (hit in front.rim)) << (2 * age)
            pos = 4
            for layer, count in zip(upper.layers, (4, 8, 16, 1), strict=True):
                for field in layer:
                    for age, flag in field.get((x, j // 2), {}).items():
                        assert age < count and flag == 1
                        word |= 1 << (pos + age)
                    pos += count
            words[2 * (d - x), j] = word
        yield words


def spatial_snapshot(ca):
    """Pack all persistent local fields of the spatial hierarchy at d=9."""
    words = {}
    for k, level in enumerate(ca.layout):
        stride = level.stride
        age_bits = max(1, level.timer.bit_length())
        for site, q in enumerate(level.sites):
            x, y = q
            col = ca.d - (2 * x - 1 - level.w) * stride
            row = min(ca.d, 2 * y * stride + stride - 1) if k else 2 * y + (x - 1) % 2
            assert (col, row) not in words
            word = 0
            for idx, field in enumerate(ca.fields[k]):
                ages = [a + 1 for a, flag in field.get(q, {}).items() if flag]
                assert len(ages) < 2
                word |= sum(ages) << (idx * age_bits)
            flags = []
            if level.timer:
                flags.extend(pipe.get(q, 0) for pipe in ca.pipes[k])
            if k:
                flags.append(ca.inbox[k].get(q, 0))
            else:
                for i in (site, site + ca.bottom.n):
                    flags.extend((ca.bottom.q[i], ca.bottom.rim[i]))
            for idx, flag in enumerate(flags):
                word |= flag << (4 * age_bits + idx)
            assert word.bit_length() <= level.bits + (4 if k == 0 else 0)
            words[col, row] = word
    return words


def physical_frames(d, width, trajectory):
    """Simulate independent hardware rows consecutively, resetting at each start."""
    frames = []
    for row in range(d + 1):
        previous = {}
        for t, words in enumerate(trajectory):
            writes = dict.fromkeys(range(width), 0) if not t else {}
            expected = {}
            after = checks(d, t + 1, circumference=width)
            for (col, j), word in words.items():
                if j != row:
                    continue
                # Only update changed local words. Others must survive
                # subsequent steps solely on the physical links.
                if word != previous.get((col, j), 0):
                    writes[(t + col) % width] = word
                x = (t + 1 + col) % width
                if col % 2 == 0:
                    assert after[x, 2 * j + x % 2][0] == "Z"
                expected[x] = word
            frames.append((writes, expected))
            previous = words
    return frames


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus Verilog")
class SlideTest(unittest.TestCase):
    def test_random_payloads_and_adjacent_traffic(self):
        width = 16
        random = Random(9151)
        for bits, lanes in ((15, 4), (16, 4), (56, 1), (64, 4), (120, 120)):
            with self.subTest(bits=bits, lanes=lanes):
                frames = []
                orbit = {}
                for t in range(2 * width + 1):
                    writes = {
                        x: random.getrandbits(bits)
                        for x in range(width)
                        if t == 0 or (t > width and random.randrange(4) == 0)
                    }
                    orbit.update(writes)
                    orbit = {(x + 1) % width: v for x, v in orbit.items()}
                    frames.append((writes, orbit.copy()))
                simulate(width, bits, lanes, frames)

    def test_docked_source(self):
        # The T station stays put for d+1 rounds. Load its state locally
        # on the first moving edge of D5, alongside an ordinary D4 track.
        d, j = 7, 4
        pitch = 2 * d + 2
        width = 7 * pitch
        frames = []
        for t in range(width):
            writes, expected = {}, {}
            for slot, launch in ((4, 0), (5, d + 1)):
                if t < launch:
                    continue
                offset = slot * pitch + launch
                for i in range(1, d):
                    word = (slot << 8) + i
                    if t == launch:
                        writes[offset + 2 * i] = word
                    dest = ((slot * pitch + t + 1 + 2 * i) % width, 2 * j + (t + 1) % 2)
                    self.assertIn(
                        dest, checks(d, t + 1 - launch, circumference=width, offset=offset)
                    )
                    expected[dest[0]] = word
            frames.append((writes, expected))
        simulate(width, 16, 4, frames)

    def test_one_hot_over_a_full_lap(self):
        d = 7
        width = 7 * (2 * d + 2)
        trajectory = list(snapshots(d, width))
        self.assertTrue(any(word >> 116 for word in trajectory[30].values()))
        simulate(width, 120, 4, physical_frames(d, width, trajectory))

    @unittest.skipUnless(find_spec("numpy"), "requires walking hierarchy dependencies")
    def test_spatial_hierarchy_over_a_full_lap(self):
        from php.walk_hierarchy import Hierarchy

        d = 9
        width = 7 * (2 * d + 2)
        ca = Hierarchy(d, timer=4, exit_width=1)
        random = Random(17837)
        trajectory = []
        for t in range(width):
            hits = [0] * ca.bottom.n
            if t in (0, 35):
                hits[17] = 1
            if t >= 60:
                hits = [int(random.random() < 0.1) for _ in hits]
            ca.push(hits)
            if t == 20:
                self.assertTrue(ca.fields[-1][0])
            if t == 43:
                self.assertTrue(ca.inbox[1])
            trajectory.append(spatial_snapshot(ca))
        self.assertEqual(len(trajectory[0]), 40 + 12 + 4)
        simulate(width, 18, 4, physical_frames(d, width, trajectory))
        ca = Hierarchy(d)
        trajectory = []
        for t in range(width):
            hits = [int(random.random() < 0.1) for _ in range(ca.bottom.n)]
            ca.push(hits)
            trajectory.append(spatial_snapshot(ca))
        assert all(ca.reached)
        simulate(width, 22, 4, physical_frames(d, width, trajectory))
