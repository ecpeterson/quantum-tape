"""Test rolling ID translations, seam selection and failed dispatch."""
import json
from importlib.util import find_spec
from pathlib import Path
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

HAVE=all(find_spec(name) for name in ("numpy","stim","pymatching"))
if HAVE:
    from php.walk_resident_geometry import Window, ROOT, code, constants, sizes


def bench(table,*,id_bits=20,pin_bits=18,size=15):
    lines=[]
    def load(name):
        lines.append(f"load(6'd{code(name)});")

    def query(bank,idx,pin,lane):
        lines.append(f"check({bank},{idx},{pin},{lane});")

    # The long loop crosses the 18-bit pin address range repeatedly.
    # Exercise both branch alternatives and both final destinations.
    for dock in ("S","DUMP"):
        names=["INIT","NARROW"]+[
            name for i in range(14) for name in
            ("T+Y",("S" if i%2 else "DUMP")+"+NARROW")
        ]+["T+Y",dock,"CHECK","WAIT_OUT","ACCEPT","PARK"]
        base=0
        ws=[table[a,b] for a,b in zip([None,*names],names)]
        lines.append("clear;")
        load(names[0])
        for i,(name,w) in enumerate(zip(names,ws,strict=True)):
            following=ws[i+1] if i+1<len(ws) else None
            for n in (0,w.incoming-1,w.incoming,w.tail-1):
                if 0<=n<w.size:
                    query(1,base+n,w.physical(n),i%3)
            if following:
                load(names[i+1])
            for n in (0,w.head-1,w.head,w.tail-1,w.tail,w.size-1):
                if 0<=n<w.size:
                    query(2,base+n,w.box(n,following),i%3)
            base+=w.size
    lines+=["clear;", "load(14);",f"fail_read({table[None,'INIT'].tail});",
            "clear;", "load(14);","load(25);","load(22);","load(31);","fail_read(0);",
            "clear;","template_code=31; install=1; #1; if(fault!==1) $fatal(1);",
            "tick; install=0; #1; if(fault!==1) $fatal(1);", "clear;"]
    return f"""
module bench;
    localparam integer ID={id_bits},PIN={pin_bits},SIZE={size};
    reg clk=0,rst=1,install=0;
    reg [5:0] template_code;
    reg [4*ID-1:0] ids=0;
    reg [3:0] request=0;
    wire [4*PIN-1:0] pins;
    wire [7:0] lanes;
    wire fault;
    walk_resident_directory #(.BANKS(1),.ID(ID),.PIN(PIN),.SIZE(SIZE)) dut(.*);
    task tick;
        begin #1 clk=1; #1 clk=0; end
    endtask
    task clear;
        begin rst=1; tick; rst=0; #1; if(fault!==0) $fatal(1); end
    endtask
    task load(input [5:0] op);
        begin template_code=op; install=1; tick; install=0; #1;
        if (fault!==0) $fatal(1,"unexpected install fault"); end
    endtask
    task check(input integer port,id,expected,lane);
        begin ids[port*ID+:ID]=id; request=1<<port; #1;
        if(fault!==0 || pins[port*PIN+:PIN]!==expected || lanes[port*2+:2]!==lane)
            $fatal(1,"wrong pin %d (%d) at %d",pins[port*18+:18],expected,id);
        tick; request=0; end
    endtask
    task fail_read(input integer id);
        begin ids[2*ID+:ID]=id; request=4; #1;
        if(fault!==1) $fatal(1,"unchecked missing descriptor");
        tick; request=0; #1; if(fault!==1) $fatal(1,"forgot fault"); end
    endtask
    initial begin
        """+"\n        ".join(lines)+"""
        $display("passed");
        $finish;
    end
endmodule
"""


def check(root):
    data=json.loads((root/"layout.json").read_text())
    table={}
    for k,w in data["descriptors"].items():
        a,b=k.split(" -> ")
        table[None if a=="None" else a,b]=Window(**w)
    with TemporaryDirectory() as tmp:
        dims=sizes(root)
        Path(tmp,"bench.sv").write_text(constants(root)+bench(table,
            id_bits=dims["id"],pin_bits=dims["pin"],size=dims["size"]))
        subprocess.run(["iverilog","-g2012","-s","bench","-o","sim","bench.sv",
                        ROOT/"rtl/walk_resident_directory.sv"],cwd=tmp,check=True)
        text=subprocess.run(["vvp","sim"],cwd=tmp,text=True,stdout=subprocess.PIPE)
        if text.returncode or "passed" not in text.stdout:
            raise ValueError(text.stdout)


@skipUnless(HAVE and which("iverilog") and which("vvp"),"requires walking dependencies and Icarus")
class DirectoryTests(TestCase):
    def test_reuse_and_errors(self):
        from php.walk_port_rank import JOINS
        entries={}
        for i,(a,b) in enumerate([(None,"INIT")]+[(a,b) for a in JOINS for b in JOINS[a]]):
            end=8 if b=="PARK" else 26500
            entries[f"{a} -> {b}"]=dict(size=end,incoming=0 if not a else 3,
                head=8 if a else 0,tail=8 if b=="PARK" else end-8,physical_first=190000+20*i,
                physical_main=101*i,box_first=9999+130*i,box_main=-8 if a else 0)
        with TemporaryDirectory() as tmp:
            Path(tmp,"layout.json").write_text(json.dumps(dict(descriptors=entries)))
            check(Path(tmp))


if __name__=="__main__":
    from php.walk_resident_geometry import RESIDENT
    check(RESIDENT)
