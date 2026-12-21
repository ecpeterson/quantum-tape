"""Exact dictionary round trip and synchronous ROM timing, including bubbles.

After generating the full stand-alone lap tables, run
    python -m tests.test_walk_stream_dictionary build/walk-rtl/stream
for an exhaustive hardware traversal in both directions.
"""
import argparse
import json
from pathlib import Path
from random import Random
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest

from php.walk_stream_rom import bench_banks, emit_dictionary, verify_dictionary


RTL = Path(__file__).resolve().parents[1]/"rtl/walk_stream_dictionary.sv"


def bench(dense, folders):
    stats = [json.loads((p/"stats.json").read_text()) for p in folders]
    n = stats[0]["pins"]*64
    d = max(1,(stats[0]["pins"]-1).bit_length())
    w = stats[0]["width"]
    banks = "\n".join(bench_banks(j,s,p) for j,(s,p) in enumerate(zip(stats,folders)))
    return f"""module bench;
    localparam integer D={d}, W={w}, N={n};
    reg clk=0, rst;
    reg [1:0] rom_en;
    reg [2*(D+6)-1:0] rom_addr;
    wire [2*(W+16)-1:0] rom_data;
    reg [W+15:0] golden0 [0:N-1], golden1 [0:N-1];
{banks}
    integer n, t;
    reg [2:0] valid;
    reg [2*(W+16)-1:0] a,b,c;
    initial begin
        $readmemh("{dense[0]}",golden0);
        $readmemh("{dense[1]}",golden1);
        // Abort three reads on a reset, then traverse each ROM once.
        n=0;
        for(t=0;t<N*2+32;t=t+1) begin
            rst=t==0 || t==4;
            if (rst) n=0;
            rom_en=!rst && n<N && (t<4 || t%13!=7) ? 2'b11 : 2'b00;
            rom_addr='x;
            valid=rst ? 0 : {{valid[1:0],rom_en[0]}};
            c=b; b=a;
            if (rom_en==3) begin
                rom_addr[0+:D+6]=n;
                rom_addr[D+6+:D+6]=N-1-n;
                a={{golden1[N-1-n],golden0[n]}};
                n=n+1;
            end
            #1 clk=1; #1 clk=0;
            if (rom_valid0!==valid[2] || rom_valid1!==valid[2])
                $fatal(1,"bad valid at %0d",t);
            if (valid[2] && rom_data!==c)
                $fatal(1,"bad word at %0d expected %h got %h",t,c,rom_data);
            if (n==N && valid==0) begin
                $display("verified %0d words",2*N);
                $finish;
            end
        end
        $fatal(1,"incomplete test");
    end
endmodule
"""


def simulate(tmp,dense,folders):
    Path(tmp,"bench.sv").write_text(bench(dense,folders))
    subprocess.run(["iverilog","-g2012","-s","bench","-o","sim",RTL,"bench.sv"],
                   cwd=tmp,check=True)
    result = subprocess.run(["vvp","sim"],cwd=tmp,text=True,capture_output=True,timeout=180)
    if result.returncode:
        raise ValueError(result.stdout+result.stderr)
    return result.stdout


def audit(root):
    """Check every full-lap word without supplying detector traces."""
    root = Path(root).resolve()
    for name in ("head","narrow"):
        dense = [root/"dense"/name/f"{i}.hex" for i in range(2)]
        folders = [root/"dictionary"/name/str(i) for i in range(2)]
        tables = [json.loads((p/"stats.json").read_text()) for p in folders]
        sizes = [verify_dictionary(f,p) for f,p in zip(dense,folders,strict=True)]
        if sizes[0]!=sizes[1] or sizes!=[s["verified_words"] for s in tables]:
            raise ValueError("inconsistent level dimensions")
        with TemporaryDirectory() as tmp:
            out = simulate(tmp,dense,folders)
            if f"verified {sum(sizes)} words" not in out:
                raise ValueError(out)
        yield dict(lap="T+Y" if name=="head" else "NARROW",
                   verified_rtl_words=sum(sizes),levels=tables)


class StreamDictionaryTests(unittest.TestCase):
    def test_compaction(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            dense = root/"input.hex"
            dense.write_text("1\n2\n3\n4\n"*16*7)
            stats = emit_dictionary(dense,root)
            self.assertEqual((stats["pins"],stats["pages"],stats["quartets"]),(7,1,1))
            self.assertEqual(stats["stored_bits"],7+16+4*30)
            self.assertEqual(stats["verified_words"],7*64)
            (root/"quartet.hex").write_text("0\n2\n3\n4\n")
            with self.assertRaises(ValueError):
                verify_dictionary(dense,root)
            dense.write_text("0\n"*65)
            with self.assertRaises(ValueError):
                emit_dictionary(dense,root)
            dense.write_text("40000000\n"*64)
            with self.assertRaises(ValueError):
                emit_dictionary(dense,root)

    @unittest.skipUnless(which("iverilog") and which("vvp"),"requires Icarus")
    def test_pipeline(self):
        rng = Random(401)
        with TemporaryDirectory() as temp:
            root = Path(temp)
            dense = [root/f"{i}.hex" for i in range(2)]
            folders = [root/str(i) for i in range(2)]
            for j in range(2):
                pool = [tuple(rng.getrandbits(44) for _ in range(4)) for _ in range(32)]
                pages = [tuple(x for _ in range(16) for x in rng.choice(pool))
                         for _ in range(1+31*j)]
                words = [x for _ in range(120) for x in rng.choice(pages)]
                dense[j].write_text("".join(f"{w:x}\n" for w in words))
                emit_dictionary(dense[j],folders[j],width=28)
            self.assertIn("verified 15360 words",simulate(root,dense,folders))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    print(json.dumps(list(audit(parser.parse_args().root)),indent=2))
