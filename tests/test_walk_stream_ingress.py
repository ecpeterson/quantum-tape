"""Exercise a full-rate detector serializer with a synchronous geometry ROM."""
from collections import deque
from pathlib import Path
from random import Random
from shutil import which
from subprocess import run
from tempfile import TemporaryDirectory
import unittest

RTL = Path(__file__).resolve().parents[1]/"rtl/walk_stream_ingress.sv"
BENCH = """
module bench;
    localparam M=`BITS, DEPTH=`DEPTH_ROWS, ID=16;
    logic clk=0,rst,row_valid,row_last,out_ready;
    logic [M-1:0] row_hits;
    logic [ID-1:0] row_base;
    wire row_ready,out_valid,out_end,out_last;
    wire [ID-1:0] xy_addr,out_id;
    logic [11:0] xy_data;
    wire [5:0] out_x,out_y;
    walk_stream_ingress #(.M(M),.ID(ID),.DEPTH(DEPTH)) dut(.*);

    always @(posedge clk) xy_data <= xy_addr[11:0] ^ xy_addr[15:12] ^ 12'h5ad;
    integer f,i;
    logic [3:0] ctl;
    logic [31:0] expect_word;
    wire [31:0] got={row_ready,out_valid,out_end,out_last,out_id,out_x,out_y};
    initial begin
        f=$fopen("vectors.txt","r");
        for(i=0;i<`N;i=i+1) begin
            if ($fscanf(f,"%h %h %h %h",ctl,row_base,row_hits,expect_word)!=4)
                $fatal(1,"short input");
            {rst,row_valid,row_last,out_ready}=ctl;
            #1;
            if (!rst && got!==expect_word)
                $fatal(1,"cycle %0d got %h expected %h",i,got,expect_word);
            clk=1; #1 clk=0;
        end
        $display("verified %0d cycles",`N);
        $finish;
    end
endmodule
"""


def vectors(m,depth):
    rng = Random(200+m+depth)
    for trial in range(3):
        yield 15,0,0,0  # reset even with all input strobes asserted
        rows = deque()
        output = 0
        incoming = None
        for tick in range(10000):
            source = tick < 1500 and (tick < 100 or rng.randrange(10) < 8)
            if incoming is None and source:
                # Continuous empty rows, a maximal burst, then sparse
                # traffic across bank boundaries with arbitrary markers.
                if tick < 50:
                    hits = 0
                elif tick < 60:
                    hits = (1 << m)-1
                else:
                    hits = 0
                    for _ in range(rng.randrange(6)):
                        hits |= 1 << rng.randrange(m)
                incoming = (rng.randrange((1 << 16)-m+1),hits,rng.randrange(5)==0)
            ready = tick<100 or tick>=1500 or rng.randrange(5)<3
            advance = not output or ready
            space = len(rows)<depth or (advance and len(rows[0])==1)
            if incoming:
                base,hits,last = incoming
            else:
                base,hits,last = rng.getrandbits(16),rng.getrandbits(m),rng.randrange(2)
            yield (int(bool(incoming))*4 + 2*last + ready, base, hits, (space<<31)+output)
            if advance:
                output = 0
                if rows:
                    output = rows[0].popleft()
                    if not rows[0]:
                        rows.popleft()
            if incoming and space:
                tokens = deque()
                for i in range(m):
                    if hits >> i & 1:
                        addr = base+i
                        xy = (addr & 4095) ^ (addr >> 12) ^ 0x5ad
                        tokens.append((1<<30) | addr<<12 | xy)
                tokens.append((1<<30) | (1<<29) | last<<28)
                rows.append(tokens)
                incoming = None
            if trial==0 and tick==62:
                break  # force a reset with queued rows
            if tick>1501 and not rows and not incoming and not output:
                yield 1,0,0,1 << 31
                break
        else:
            raise AssertionError("queue did not drain")


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
class StreamIngressTests(unittest.TestCase):
    def test_fifo(self):
        for m,depth in [(1,1),(13,2),(16,3),(33,7),(400,8)]:
            with self.subTest(m=m,depth=depth), TemporaryDirectory() as tmp:
                Path(tmp,"bench.sv").write_text(BENCH)
                with Path(tmp,"vectors.txt").open("w") as stream:
                    for count,vector in enumerate(vectors(m,depth),1):
                        print(*(f"{x:x}" for x in vector),file=stream)
                run(["iverilog","-g2012","-Wall","-s","bench","-o","sim",
                     f"-DBITS={m}",f"-DDEPTH_ROWS={depth}",f"-DN={count}",RTL,"bench.sv"],
                    cwd=tmp,check=True,timeout=90)
                result = run(["vvp","sim"],cwd=tmp,text=True,capture_output=True,timeout=60)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                self.assertIn(f"verified {count} cycles",result.stdout)
