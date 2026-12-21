"""One sequential chart engine, including age-preserving handoff collisions."""
from collections import Counter
from importlib.util import find_spec
from pathlib import Path
from random import Random
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

HAVE = all(find_spec(pkg) for pkg in ("numpy", "stim", "pymatching"))
if HAVE:
    from php.walk_bus import opcode
    from php.walk_dual import forward
    from php.walk_hierarchy_factory import StreamRow, occupied
    from tests.test_walk_chart import pack


RTL = Path(__file__).resolve().parents[1] / "rtl"


def _code(name):
    return 23 if name == "PARK" else opcode(name) if name else 63


def _action(name):
    return {"T+Y": "T", "WAIT_OUT": "WAIT"}.get(name, name)


def _transfers():
    for name in ("WAIT", "INIT", "T", "CHECK", "NARROW", "T+Y", "S", "S+NARROW", "DUMP",
                 "DUMP+NARROW", "WAIT_OUT", "ACCEPT", "REJECT", "PARK"):
        for mask in range(1024):
            yield _code(name), mask, forward(mask, _action(name))
        if name.startswith(("S", "DUMP")):
            yield _code(name), 8192, forward(8192, name)


def _exercise():
    # Drive the same _transfer and _step methods used by the factory. The
    # untrusted port timing, retention, and end-of-row XOR are checked in SV.
    rng = Random(1421)
    rows = []
    coverage = Counter()
    engine = SimpleNamespace(stats=coverage, log=[])

    def run(events):
        ref = StreamRow(SimpleNamespace(d=7, key=("T", True, "")), engine)
        for t, (op, hits) in enumerate(events):
            cycles = 2 + len(hits)
            if op:
                cycles += len(ref.charts)
                merges = coverage["merged_charts"]
                ref._transfer((_action(op), op == "T+Y", ""))
                cycles += coverage["merged_charts"] - merges
            inputs = {}
            for mask, site in hits:
                if not mask:
                    continue
                cells = inputs.setdefault(mask, {})
                x, y = divmod(site, 4)
                q = x+1, y
                if q in cells:
                    del cells[q]
                else:
                    cells[q] = 1
            ref.clock = t
            ref.pred = [0]*28
            cycles += 5 * len(ref.charts.keys() | inputs.keys())
            ref._step(inputs, 0)
            word = sum(int(b) << i for i, b in enumerate(ref.pred))
            assert len(ref.charts) <= 8
            busy = any(map(occupied, ref.charts.values()))
            coverage["messages_only"] += bool(ref.charts) and not busy
            slots = " ".join(f"{m:x} {pack(ca, t+1):x}" for m, ca in ref.charts.items())
            values = " ".join(f"{m:x} {site}" for m, site in hits)
            rows.append(f"{int(t==0)} {int(bool(op))} {_code(op)} {len(hits)} "
                        f"{values} {word:x} {int(busy)} {(t+1)%80} {len(ref.charts)} {cycles} {slots}")

    blank = (None, [])
    # CHECK folds four independent histories to X0 and two to Z0. Include
    # unequal ages, messages, inbox and pipe contents at differing phases.
    for t in (1, 3, 6, 10, 11, 12, 13, 20, 24, 26, 29, 38, 57, 80):
        tags = (7, 33, 5, 32, 1, 34, 3, 2)
        pre = [(None, [(m, 12 + int(j % 3 == 0)) for j, m in enumerate(tags)])]
        for k in range(1, t):
            pre.append((None, [(rng.choice(tags), rng.randrange(24))
                               for _ in range(rng.randrange(4))]))
        run(pre + [("CHECK", [(1, 4), (1, 4), (33, 21)])] + [blank]*110)

    for op in ("S", "DUMP", "S+NARROW", "DUMP+NARROW"):
        run([(None, [(8192, 12), (512, 14), (16, 6)]),
             (op, [(16, 4), (0, 0)])] + [blank]*110)
    for op in ("T+Y", "WAIT_OUT", "ACCEPT", "PARK", "REJECT", "NARROW", "INIT", "WAIT", "T"):
        run([(None, [(m, 12) for m in (1, 16, 32, 64, 512)]),
             (op, [(32, 13)])] + [blank]*110)
    # In this sequence only messages are left in a decision context when
    # the packet switches. They expire without reporting a late correction.
    run([(None, [(1024, 8)]), (None, [(1024, 0)]), ("NARROW", [])])
    # Saturate the bank repeatedly. Empty slots may disappear in the
    # middle. Verify context order, not just the set of surviving labels.
    run([(None, [(1 << rng.randrange(8), rng.randrange(24))
                 for _ in range(rng.randrange(8))]) for _ in range(300)] + [blank]*120)
    return rows, coverage


BENCH = r"""
module bench;
    reg clk=0, rst=0, start=0, transfer=0, add=0, finish=0;
    reg [13:0] mask;
    reg [4:0] site;
    reg [5:0] op;
    wire ready, done, failed, occupied;
    wire [13:0] correction;
    wire [7:0] count;
    wire [6:0] tick;
    walk_chart_bank dut(.*);
    integer f, reset, handoff, n, i, k, j, t, want_count, want_busy, want_tick;
    integer cycles, want_cycles;
    reg [13:0] want, tag;
    reg [593:0] want_data;
    task automatic edge_step;
        cycles=cycles+1;
        #1 clk=1; #1 clk=0; #1;
    endtask
    task automatic clear;
        rst=1; edge_step(); rst=0; #1;
        if (failed!==0 || done!==0 || ready!==1 || tick!==0 || count!==0)
            $fatal(1,"reset");
    endtask
    task automatic send(input integer kind);
        integer delay;
        delay=0;
        start=kind==0; add=kind==1; finish=kind==2;
        while(ready!==1 && delay<32) begin edge_step(); delay=delay+1; end
        if(ready!==1) $fatal(1,"bank never ready");
        edge_step();
        start=0; add=0; finish=0;
        if(kind==2) begin
            delay=0;
            while(done!==1 && delay<256) begin edge_step(); delay=delay+1; end
            if(done!==1 || ready!==1) $fatal(1,"bank never finished");
        end
    endtask
    initial begin
        f=$fopen("transfer.txt","r");
        while($fscanf(f,"%d %d %d",op,mask,want)==3)
            if(dut.forward(mask,op)!==want) $fatal(1,"bad retag %d %h",op,mask);
        $fclose(f);
        f=$fopen("rows.txt","r");
        for(t=0;t<`ROWS;t=t+1) begin
            if ($fscanf(f,"%d %d %d %d",reset,handoff,op,n)!=4) $fatal(1,"missing row");
            if (reset) clear();
            cycles=0;
            transfer=handoff;
            send(0); op='x; transfer=0;
            for(i=0;i<n;i=i+1) begin
                if($fscanf(f,"%h %d",mask,site)!=2) $fatal(1,"missing injection");
                send(1);
            end
            send(2);
            if($fscanf(f,"%h %d %d %d %d",want,want_busy,want_tick,want_count,want_cycles)!=5)
                $fatal(1,"missing status");
            if(cycles!==want_cycles) $fatal(1,"row %d latency %d/%d",t,cycles,want_cycles);
            if(failed!==0 || correction!==want || occupied!==want_busy ||
               tick!==want_tick || count!==want_count)
                $fatal(1,"row %d fault %b cut %h/%h occupancy %b/%d phase %d/%d count %d/%d",
                       t,failed,correction,want,occupied,want_busy,tick,want_tick,count,want_count);
            for(j=0;j<want_count;j=j+1) begin
                if($fscanf(f,"%h %h",tag,want_data)!=2) $fatal(1,"missing context");
                if(dut.tags[j]!==tag || dut.states[j]!==want_data)
                    $fatal(1,"row %d slot %d label %h/%h diff %h",
                           t,j,dut.tags[j],tag,dut.states[j]^want_data);
            end
        end
        $fclose(f);
        clear();
        send(0);
        for(k=0;k<9;k=k+1) begin
            mask=k+1; site=k; send(1);
            if(failed!==(k==8)) $fatal(1,"overflow %d",k);
        end
        send(2);
        if(!failed) $fatal(1,"lost overflow");
        clear();
        send(0); mask=1; site=24; send(1); send(2);
        if(!failed) $fatal(1,"invalid atlas index");
        clear();
        send(0); mask=1024; site=9; send(1); send(2);
        transfer=1; op=25; send(0); send(2);
        if(!failed) $fatal(1,"missed live decision");
        clear();
        transfer=1; op=63; send(0); send(2);
        if(!failed) $fatal(1,"unknown handoff");
        clear();
        transfer=0; send(1);
        if(!failed) $fatal(1,"add without start");
        clear();
        send(0); send(0);
        if(!failed) $fatal(1,"duplicate start");
        $display("verified %d row transactions",t);
        $finish;
    end
endmodule
"""


@unittest.skipUnless(HAVE and which("iverilog") and which("vvp"), "requires walking packages and Icarus")
class ChartBankTests(unittest.TestCase):
    def test_factory_transactions(self):
        rows, coverage = _exercise()
        for event in ("merged_charts", "right_exits", "retagged", "messages_only", "entered_2"):
            self.assertGreater(coverage[event], 0, event)
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "rows.txt").write_text("\n".join(rows) + "\n")
            (root / "transfer.txt").write_text("".join(f"{a} {b} {c}\n" for a, b, c in _transfers()))
            (root / "bench.sv").write_text(BENCH)
            subprocess.run(["iverilog", "-g2012", "-s", "bench", f"-DROWS={len(rows)}",
                            "-o", "sim", RTL/"walk_lake_cell.sv", RTL/"walk_chart.sv",
                            RTL/"walk_chart_bank.sv", "bench.sv"],
                           cwd=root, timeout=180, check=True)
            proc = subprocess.run(["vvp", "sim"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  cwd=root, timeout=180, text=True)
            self.assertEqual(proc.returncode, 0, proc.stdout)
            self.assertIn("row transactions", proc.stdout)
