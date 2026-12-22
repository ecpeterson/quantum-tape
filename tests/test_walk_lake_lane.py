"""Compare independent hardware lane transactions against live signed planes."""

import itertools
import subprocess
import unittest
from importlib.util import find_spec
from pathlib import Path
from random import Random
from shutil import which
from tempfile import TemporaryDirectory

RTL = Path(__file__).resolve().parents[1] / "rtl"
HAVE = all(find_spec(name) for name in ("stim", "numpy", "pymatching"))


def vectors(d, phase, flyby=False):
    from php.walk_lake_channel import FrameDecoder
    from php.walk_lake_patient import Calendar
    from php.walk_lake_route import Contact, Life

    h, cal = (d + 1) // 2, Calendar.scaled(d)
    n = d * h
    rng = Random(7851 + d)

    def pack(fields):
        word = occupied = parity = 0
        for level, plane in enumerate(fields):
            for channel, field in enumerate(plane):
                for (tile, _, u, v), ages in field.items():
                    age = next(iter(ages)) + 1
                    pos = (u - 1) * h + v
                    offset = tile * 99 * n
                    if level:
                        offset += (3 + 32 * (level - 1)) * n + 32 * pos
                        word |= age << (offset + 8 * channel)
                    else:
                        for k in range(3):
                            word |= ((age >> k) & 1) << (offset + k * n + pos)
                    occupied |= 1 << tile
                    if channel == 0:
                        parity ^= 1 << tile
        return word, occupied, parity

    # Exercise both edges of every delayed switch, including the receiver.
    delays = list(itertools.accumulate(cal.timers, initial=0))
    duration = 2*d + 2 if flyby else cal.slot
    switches = {tick for x in delays for tick in (x, 2 * x, duration + x)}
    for kind in (("axis", "link") if flyby else ("axis", "link", "prep", "read")):
        joint, axis = kind in ("axis", "link"), kind == "axis"
        prep, read = kind == "prep", kind == "read"
        controls = joint << 4 | axis << 3 | (not joint) << 2 | prep << 1 | read
        sector = int(flyby and axis)
        sites = list(
            itertools.product(range(1 + joint), [sector], range(1, d + 1), range(h))
        )
        for switch in sorted(switches):
            ages = [None]
            if flyby and axis and switch == duration + delays[1]:
                # All L1 ages, plus a cancelling pair and a message.
                ages.extend(range(13))
            for elapsed, resident in itertools.product((switch - 1, switch), ages):
                if elapsed < 0:
                    continue
                epoch = 10000
                reference = FrameDecoder(cal, phase, None)
                reference.t = now = epoch + elapsed
                geo = reference.schedule.geom
                geo.resident = flyby
                geo.life = [
                    Life(
                        0,
                        epoch,
                        "X" if prep else "",
                        epoch + cal.slot,
                        "X" if read else "",
                    ),
                    Life(1, 0),
                ]
                geo.faces["birth", 0, 0] = geo.faces["end", 0, 0] = 0
                if joint:
                    geo.contacts = [
                        Contact(epoch, epoch + duration, 0, 1, 1 if flyby else int(not axis))
                    ]
                hits = {}
                if resident is not None:
                    for v in range(1 + (resident == 12)):
                        reference.fields[1][0][0, 1, d, v] = {min(resident, 11): 1}
                    reference.fields[1][1][0, 1, d, 2] = {10: 1}
                elif axis and switch == 2 * cal.drain:
                    # The same promotion pays the closed lip one tick before
                    # opening and times out without paying on the next tick.
                    reference.fields[3][0][0, sector, d, 0] = {cal.timers[-1] - 1: 1}
                elif kind == "link" and switch == delays[1]:
                    # Only B is active. A promotion starts an empty upper plane.
                    reference.fields[0][0][1, 0, 2, 0] = {cal.timers[0] - 1: 1}
                elif read and switch == delays[1]:
                    # No charge on any level. L2 still has messages to advance.
                    for u in range(1, d):
                        reference.fields[2][1][0, 0, u, 0] = {0: 1}
                elif elapsed:
                    for k, timer in enumerate(cal.timers):
                        for field in reference.fields[k][: 4 if k else 1]:
                            for site in rng.sample(sites, rng.randrange(9)):
                                age = rng.choice((timer - 1, rng.randrange(timer)))
                                field[site] = {age: 1}
                    hits = {i: sites[i] for i in rng.sample(range(len(sites)), 3)}
                old, _, _ = pack(reference.fields)
                incoming = sum(1 << i for i in hits)
                reference.push({(now, *q): 1 for q in hits.values()})
                new, occupied, parity = pack(reference.fields)
                reached = sum(v << i for i, v in enumerate(reference.reached))
                word = reference.word
                if sector:
                    word = ((word & 18) >> 1) | (word & 4)
                flags = (
                    reference.received << 13
                    | reference.rejected << 12
                    | reached << 8
                    | parity << 6
                    | occupied << 4
                    | word
                )
                yield now, elapsed, controls, incoming, old, new, flags


BENCH = """
module bench #(parameter integer D=7, PHASE=0, N=D*((D+1)/2), W=99*N);
    localparam MAX_CYCLES=29+((D-1)/2<5 ? (D-1)/2 : 5);
    reg clk=0,rst=1,start=0,joint,axis,opposite,preparing,reading;
    reg [4:0] controls;
`ifdef WALK_LAKE_FLYBY
    wire flyby=1;
`endif
    reg [31:0] now,elapsed;
    reg [2*N-1:0] incoming;
    reg [2*W-1:0] state_in,expected;
    reg [13:0] flags;
    wire done,flip_a,flip_b,flip_m,rejected,received;
    wire [2*W-1:0] state_out;
    wire [1:0] open_end,occupied;
    wire [3:0] reached;
    wire [13:0] result={received,rejected,reached,open_end,occupied,flip_b,flip_m,1'b0,flip_a};
    walk_lake_lane #(.D(D),.PHASE(PHASE)) dut(.*);
    always #1 clk=~clk;
    integer f,i,cycles;
    initial begin
        @(negedge clk);
        rst=0;
        f=$fopen("vectors","r");
        for(i=0;i<COUNT;i=i+1) begin
            if($fscanf(f,"%h %h %h %h %h %h %h",now,elapsed,controls,
                       incoming,state_in,expected,flags)!=7)
                $fatal(1,"missing vector %0d",i);
            {joint,axis,opposite,preparing,reading}=controls;
            start=1;
            @(negedge clk);
            start=0;
            cycles=1;
            while(!done && cycles<MAX_CYCLES) begin
                @(negedge clk);
                cycles=cycles+1;
            end
            if(done!==1 || result!==flags || state_out!==expected)
                $fatal(1,"vector %0d cycles=%0d done=%b flags=%h expected=%h state xor=%h",
                       i,cycles,done,result,flags,state_out^expected);
            state_in='x;
            incoming='x;
            @(negedge clk);
            if(done!==0 || state_out!==expected) $fatal(1,"bad hold at %0d",i);
        end
        $finish;
    end
endmodule
"""


@unittest.skipUnless(
    HAVE and which("iverilog") and which("vvp"), "walk deps and Icarus"
)
class LaneTests(unittest.TestCase):
    def test_delayed_geometry_and_timed_planes(self):
        self._run(((7, 2), (11, 0)), False)

    def test_flying_seam_and_resident_labels(self):
        self._run(((7, 0), (9, 1), (11, 2)), True)

    def _run(self, cases, flyby):
        for d, phase in cases:
            with self.subTest(d=d), TemporaryDirectory() as tmp:
                rows = list(vectors(d, phase, flyby))
                Path(tmp, "vectors").write_text(
                    "".join(" ".join(f"{x:x}" for x in row) + "\n" for row in rows)
                )
                Path(tmp, "bench.sv").write_text(BENCH.replace("COUNT", str(len(rows))))
                subprocess.run(
                    [
                        "iverilog",
                        "-g2012",
                        "-Wall",
                        *(["-DWALK_LAKE_FLYBY"] if flyby else []),
                        "-s",
                        "bench",
                        "-o",
                        "sim",
                        f"-Pbench.D={d}",
                        f"-Pbench.PHASE={phase}",
                        RTL / "walk_lake_fine_parallel.sv",
                        RTL / "walk_lake_upper.sv",
                        RTL / "walk_lake_lane.sv",
                        "bench.sv",
                    ],
                    cwd=tmp,
                    check=True,
                )
                subprocess.run(["vvp", "sim"], cwd=tmp, check=True)
