"""Differential checks for concurrent, overlapping horizontal banks."""
from importlib.util import find_spec
from pathlib import Path
from random import Random
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest

from php.walk_pool import bank_counts
from php.walk_stream_check import Edge, Shot, images, parse, reference, simulate
from php.walk_stream_ring import emit, schedule, sources
from php.walk_stream_rtl import Config


def bench(c,rows,ids,banks,channel_latency):
    """Dense ROM models and bank-level instrumentation for an unrolled ring."""
    w,d,l = c.width,c.bits,len(c.slots)
    counts = bank_counts(banks,l)
    decl,read,probe = [],[],[]
    base = 0
    for j,(t,n,e) in enumerate(zip(c.scales,c.slots,counts,strict=True)):
        k = c.box_key if t else c.physical_key
        if t:
            decl.append(f"""    reg [W+15:0] words{j} [0:IDS*64-1];
    initial $readmemh("{j}.hex",words{j});""")
            read.append(f"""        for (integer b={base};b<{base+e};b=b+1) if (rom_en[b]) begin
            pipe[0][b*(W+16)+:W+16] <= words{j}[rom_addr[b*(D+6)+:D+6]];
            reads[b] <= reads[b]+1;
        end""")
        else:
            shift = (c.fan-1).bit_length()
            decl.append(f"""    localparam R={c.channel_width}, A=D+{shift}, C={channel_latency};
    wire [{e}*A-1:0] channel_addr;
    reg [R-1:0] words [0:IDS*{1<<shift}-1];
    reg [{e}*R-1:0] physical [0:C-1];
    wire [{e}*R-1:0] channel_data=physical[C-1];
    initial $readmemh("channels.hex",words);
    always @(posedge clk)
        for (integer i=1;i<C;i=i+1) physical[i]<=physical[i-1];""")
            read.append(f"""        for (integer b=0;b<{e};b=b+1) if (rom_en[b]) begin
            physical[0][b*R+:R]<=words[channel_addr[b*A+:A]];
            reads[b]<=reads[b]+1;
        end""")
        probe.append(f"""            if (dut.valid[{j+1}] && dut.ready[{j+1}])
                $display("F {j} %0d %0d",dut.finish[{j+1}],dut.id[{j+1}]);
            if (commit[{j}]) $display("C {j} %0d %0d %h",
                cycle,commit_time[T*{j}+:T],delta[W*{j}+:W]);
            for (b=0;b<{e};b=b+1) begin
                if (dut.valid[{j}] && dut.ready[{j}] && !dut.finish[{j}] && dut.level{j}.map[b])
                    copies[{base}+b]=copies[{base}+b]+1;
                if (dut.level{j}.bank_commit[b]) begin
                    for (i=b*{n};i<(b+1)*{n};i=i+1)
                        if (dut.level{j}.bank_selected[i])
                            $display("W {j} %0d %0d",dut.level{j}.bank_time[T*b+:T],
                                    dut.level{j}.bank_keys[i*{k}+:{k}]);
                end
            end""")
        base += e
    return f"""module bench;
    localparam W={w}, D={d}, L={l}, M={c.row}, BANKS={sum(counts)}, T={c.time_bits};
    localparam IDS={ids}, ROWS={rows}, LAT={c.latency};
    reg clk=0,rst=1,row_valid,row_last,out_ready;
    reg [D-1:0] row_base;
    reg [M-1:0] row_hits;
    wire row_ready,overflow,out_valid,out_end,out_last;
    wire [D-1:0] out_id,xy_addr;
    reg [{2*c.coord_bits-1}:0] xy_data, xy[0:IDS-1];
    wire [BANKS-1:0] rom_en;
    wire [BANKS*(D+6)-1:0] rom_addr;
    reg [BANKS*(W+16)-1:0] pipe [0:LAT-1];
    wire [BANKS*(W+16)-1:0] rom_data=pipe[LAT-1];
    wire [L-1:0] commit;
    wire [L*T-1:0] commit_time;
    wire [L*W-1:0] delta;
    reg [M+D-1:0] vectors [0:ROWS-1];
    reg blocked=0;
    reg [D+1:0] held;
    integer reads [0:BANKS-1], copies [0:BANKS-1];
    integer cycle=0, next_row=0, t=0, waits=0, b, i, interval, pauses;
{chr(10).join(decl)}
    walk_stream dut(.*);
    always @(posedge clk) begin
        xy_data<=xy[xy_addr];
        for (integer i=1;i<LAT;i=i+1) pipe[i]<=pipe[i-1];
{chr(10).join(read)}
    end
    initial begin
        if (!$value$plusargs("interval=%d",interval)) interval=1;
        pauses=$test$plusargs("stalls");
        $readmemh("xy.hex",xy);
        $readmemh("rows.hex",vectors);
        for (b=0;b<BANKS;b=b+1) begin reads[b]=0; copies[b]=0; end
        repeat (3) begin #1 clk=1; #1 clk=0; end
        rst=0;
        while (cycle<500000) begin
            out_ready=!pauses || cycle%11>6;
            row_valid=t<ROWS && cycle>=next_row;
            row_last=t==ROWS-1;
            {{row_base,row_hits}}=t<ROWS ? vectors[t] : 0;
            #1;
            if ((^{{row_ready,overflow,rom_en,out_valid,commit}})===1'bx)
                $fatal(1,"unknown control");
            if (row_valid && row_ready) begin
                $display("A %0d",cycle);
                next_row=cycle+interval; t=t+1;
            end else if (row_valid) waits=waits+1;
            if (blocked && (out_valid!==1 || held!=={{out_id,out_end,out_last}}))
                $fatal(1,"out changed under stall");
            blocked=out_valid && !out_ready;
            held={{out_id,out_end,out_last}};
{chr(10).join(probe)}
            if (out_valid && out_ready) begin
                $display("O %0d %0d",out_end,out_id);
                if (out_last) begin
                    if (!out_end || t!=ROWS) $fatal(1,"premature end");
                    $display("Z %0d %0d %0d",cycle,waits,overflow);
                    for (b=0;b<BANKS;b=b+1) $display("B %0d %0d",reads[b],copies[b]);
                    $finish;
                end
            end
            clk=1; #1 clk=0; cycle=cycle+1;
        end
        $fatal(1,"timeout");
    end
endmodule
"""


@unittest.skipUnless(which("iverilog") and which("vvp"),"requires Icarus")
class RingTests(unittest.TestCase):
    def compare(self,c,s,halos,*,banks=4,period=2,latency=4,overflow=False):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows,ids,_ = images(root,c,s,dense=True)
            (root/"top.sv").write_text(emit(c,halos,banks,latency))
            (root/"tb.sv").write_text(bench(c,rows,ids,banks,latency))
            subprocess.run(["iverilog","-g2012","-s","bench","-o","sim",
                            *sources(c),"top.sv","tb.sv"],cwd=root,check=True)
            ref = reference(c,s)
            model = schedule(c,s,ref,period,halos,banks,latency)
            for pauses in (False,True):
                text = simulate(root,period,stalls=pauses)
                counted,trace = [],[]
                for line in text.splitlines():
                    if line.startswith("B "):
                        counted.append(tuple(map(int,line.split()[1:])))
                    else:
                        trace.append(line)
                result = parse("\n".join(trace),c)
                self.assertEqual(result["overflow"],int(overflow))
                if overflow:
                    continue
                self.assertEqual(result["output"],ref["levels"][-1]["rows"])
                counts = bank_counts(banks,len(c.scales))
                self.assertEqual(len(counted),sum(counts))
                base = 0
                for j,(a,b) in enumerate(zip(result["levels"],ref["levels"],strict=True)):
                    self.assertEqual(a["rows"],b["rows"])
                    self.assertEqual(sorted(a["winners"]),b["winners"])
                    self.assertEqual(a["word"],b["word"])
                    self.assertEqual(len(a["commits"]),len(a["rows"]))
                    self.assertEqual(counted[base:base+counts[j]],list(zip(
                        model["bank_reads"][j],model["bank_copies"][j],strict=True)))
                    base += counts[j]
                    if not pauses:
                        self.assertEqual(a["commits"],model["commits"][j])
                if not pauses:
                    for field in ("accepted","last","stalls"):
                        self.assertEqual(result[field],model[field])
            return ref

    def test_halo_validation(self):
        with self.assertRaises(ValueError):
            emit(Config(),(5,12))
        with self.assertRaises(ValueError):
            emit(Config(),(6,12),8)  # 7 bins per bank split a two-bin cell

    def test_bank_geometry(self):
        c = Config()
        self.assertEqual(emit(c,(6,12)),emit(c,(6,12),(4,4)))
        for banks in ((4,), (4,4,4), (4,0), (4,3)):
            with self.subTest(banks=banks), self.assertRaises(ValueError):
                emit(c,(6,12),banks)

    @unittest.skipUnless(find_spec("stim"),"requires Stim")
    def test_four_cycle_channels_and_two_boxes(self):
        # A physical quadruple spans banks 3/0. AB loses to BCD across
        # banks 0/1 and A survives. The following two pairs cross 1/2
        # and 2/3 and are paid by the fine and coarse box levels.
        pos = [(0,55,0),(0,0,0),(1,0,0),(2,1,0),
               (6,13,2),(7,15,2),(7,16,2),(8,17,2),
               (10,27,5),(11,28,5),(17,41,4),(22,46,4),(30,0,10)]
        channels = [[] for _ in pos]
        channels[3] = [((0,1,2,3),1),((0,3),8)]
        channels[5] = [((4,5),16)]
        channels[7] = [((5,6,7),2)]
        edges = [Edge((8,9),4),Edge((10,11),8)]
        shot = Shot(pos,edges,tuple(range(len(pos))),channels=channels)
        for count in (False,True):
            c = Config(slots=(5,4,5),scales=(0,2,4),bits=5,row=2,
                       depth=2,latency=3,fan=12,prefer_count=count)
            ref = self.compare(c,shot,(4,6,12))
            self.assertEqual(ref["word"],15)
            self.assertEqual([sum(map(len,v["rows"])) for v in ref["levels"]],[6,4,2])

    @unittest.skipUnless(find_spec("stim"),"requires Stim")
    def test_wide_coordinates_and_split_cells(self):
        # A wraparound physical pair, then a pair spanning the x=70
        # bank boundary that only fits the third-scale core. All
        # commits occur beyond the old 12-bit time range.
        c=Config(slots=(4,4,4,4),scales=(0,2,4,8),bits=22,time_bits=13,
                 row=2,period=84,latency=3,fan=48,prefer_count=True)
        with self.assertRaises(ValueError):
            emit(c,(4,6,12,25),6)
        pos=[(4096,83,3),(4096,0,3),(4100,65,4),(4109,74,4)]
        shot=Shot(pos,[Edge((2,3),64)],(0,1,2,3),
                  channels=[[],[((0,1),4)],[],[]])
        ref=self.compare(c,shot,(4,6,12,26),banks=6)
        self.assertEqual([sum(map(len,v["rows"])) for v in ref["levels"]],[2,2,2,0])
        self.assertEqual(ref["word"],68)

    @unittest.skipUnless(find_spec("stim"),"requires Stim")
    def test_pooled_coarse_levels(self):
        # First resolve the physical pair across the ring seam. Two
        # more pairs cross the x=28 and x=56 owner boundaries. A final
        # pair wraps through x=0 and needs the single coarsest bank.
        # Two unmatched detectors remain in the output stream.
        c = Config(slots=(4,4,4,4),scales=(0,2,4,8),bits=22,time_bits=13,
                   row=2,period=84,latency=3,fan=48,prefer_count=True)
        pos = [(4096,83,3),(4096,0,3),(4100,27,4),(4101,28,4),
               (4104,54,6),(4109,57,6),(4112,79,8),(4121,4,8),
               (4126,26,9),(4128,28,9)]
        channels = [[] for _ in pos]
        channels[1] = [((0,1),1)]
        edges = [Edge((2,3),2),Edge((4,5),4),Edge((6,7),8)]
        shot = Shot(pos,edges,tuple(range(len(pos))),channels=channels)
        ref = self.compare(c,shot,(4,6,12,0),banks=(6,3,3,1))
        self.assertEqual([v["word"] for v in ref["levels"]],[1,2,4,8])
        self.assertEqual([sum(map(len,v["rows"])) for v in ref["levels"]],[8,6,4,2])

    def test_overlap_and_tail(self):
        # Three-way competitors reach the outer edge of the halo.
        # Include co-located hits and a chain overlapping the ring seam.
        pos = [(0,x,1) for x in (13,16,19,19,27,30,33,52,55,2)]
        pos += [(1,x,9) for x in (54,1,4,4)]
        pos += [(2,31,1)]
        shot = Shot(pos,[Edge((u,),u+1) for u in range(14)],tuple(range(15)))
        for count in (False,True):
            c = Config(slots=(11,11),bits=5,row=12,depth=1,latency=2,
                       prefer_count=count)
            self.compare(c,shot,(6,12))

    @unittest.skipUnless(find_spec("stim"),"requires Stim")
    def test_isolated_singletons(self):
        # The second member of the pair (0,1) must mark singleton 2 at
        # time 4, even though the pair is erased at this very CLOSE.
        # Later pairs hit opposite banks and test both simultaneous and
        # delayed marking. Isolated detector 9 reuses a marked slot.
        pos = [(0,55,1),(2,0,1),(4,2,1),(7,14,0),(9,13,3),
               (11,15,5),(13,15,9),(15,41,1),(15,42,3),(21,1,3)]
        channels = [[((i,),1<<i)] for i in range(len(pos))]
        channels[1].insert(0,((0,1),1024))
        edges = [Edge((4,5),2048),Edge((7,8),4096)]
        shot = Shot(pos,edges,tuple(range(10)),channels=channels)
        for isolated in (False,True):
            c = Config(slots=(4,5,3),scales=(0,2,4),bits=4,row=2,
                       depth=2,latency=3,fan=12,prefer_count=True,isolate=isolated)
            ref = self.compare(c,shot,(4,6,12))
            forward = [v for row in ref["levels"][0]["rows"] for v in row]
            self.assertEqual(forward,[2,4,5,7,8] if isolated else [])

    def test_random_rolling_slots(self):
        for count in (False,True):
            rng = Random(273)
            pos = [(i,rng.choice((0,13,27,41,55))+rng.randrange(-4,5),rng.randrange(3))
                   for i in range(43) for _ in range(rng.randrange(3))]
            pos = [(t,x%56,y) for t,x,y in pos]
            edges = [Edge((v,),1<<rng.randrange(14)) for v in range(len(pos))
                     if rng.random()<0.55]
            edges += [Edge((v-1,v),rng.getrandbits(14)) for v in range(1,len(pos))]
            c = Config(slots=(12,18),bits=8,row=2,depth=2,latency=3,
                       prefer_count=count)
            self.compare(c,Shot(pos,edges,tuple(range(len(pos)))),(6,12),period=32)

    def test_overflow_in_one_bank(self):
        pos = [(0,x,0) for x in (7,8,9)]+[(12,42,0)]
        c = Config(slots=(2,),scales=(2,),bits=3,row=3,depth=1)
        self.compare(c,Shot(pos,[],(0,1,2)),(6,),overflow=True)
