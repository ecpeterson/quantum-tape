"""Exercise every resident fault signature against the original Pages helper.

    python -m tests.test_walk_resident_channels build/walk-rtl/resident/physical
"""
import argparse
from importlib.util import find_spec
import json
from pathlib import Path
from shutil import which
from subprocess import run
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

if all(find_spec(pkg) for pkg in ("numpy","stim","pymatching")):
    from php import walk_resident_channels as resident
else:
    resident = None


def _references(d=7):
    """Independently join full detector arrays, then normalize absolute IDs."""
    slabs = {}
    tables = {}
    for name in resident.JOINS:
        incoming,outgoing,rows = resident.layout(d,name)
        n = sum(map(len,rows))+len(outgoing)+(len(incoming) if name=="PARK" else 0)
        slabs[name] = SimpleNamespace(name=name,pos=range(n),outgoing=len(outgoing))
        tables[name] = resident.channels.pages(d,[slabs[name]])
        for v in range(len(incoming),n-len(outgoing)):
            yield tuple((tuple(u-v for u in g[:-1]),0,m) for g,m in tables[name][v])
    for before,afters in resident.JOINS.items():
        for after in afters:
            old = slabs[before]
            table = resident.channels.pages(d,[old,slabs[after]])
            for v in range(len(old.pos)-old.outgoing,len(old.pos)):
                yield tuple((tuple(u-v for u in g[:-1]),m&16383,m>>14) for g,m in table[v])


def _golden(tmp,d=7,id_bits=20):
    # Keep the testbench compact by sharing exact output vectors. No data
    # come from compiled ROM files, including page membership and length.
    groups = {}
    pins = records = 0
    with (tmp/"locations.hex").open("w") as loc, (tmp/"answers.hex").open("w") as answer:
        for page in _references(d):
            if len(page)>48:
                raise ValueError("page exceeds reader fan-in")
            if page not in groups:
                groups[page] = len(groups)*48
                for i in range(48):
                    value = 0
                    if i<len(page):
                        offsets,old,new = page[i]
                        # Exercise all high bits even in the short synthetic fixtures.
                        anchor = (1<<id_bits)-(1<<20)+10000+21107*i
                        current = i%3
                        value = (1<<(id_bits+8))+(anchor<<8)+i
                        ids = [anchor+d for d in offsets]+[anchor]*(3-len(offsets))
                        for u in reversed(ids):
                            value = (value<<id_bits)+u
                        value = (value<<42)+(new<<(14*current))+(old<<(14*((current-1)%3)))
                    answer.write(f"{value:x}\n")
            loc.write(f"{groups[page]:x}\n")
            pins += 1
            records += len(page)
    return pins,48*len(groups),records


def _bench(pins,answers,pin_bits=18,id_bits=20):
    high = 50+4*id_bits
    return f"""module bench;
    reg clk=0,en;
    reg [{pin_bits-1}:0] pin;
    reg [{id_bits-1}:0] id;
    reg [5:0] offset;
    reg [1:0] lane;
    wire [{high}:0] data;
    wire valid;
    walk_resident_physical dut(.*);
    reg [31:0] locations[0:{pins-1}];
    reg [{high}:0] answers[0:{answers-1}];
    reg [{high}:0] a,b,c,d;
    reg [3:0] want=0;
    integer issued=0,t=0,seen=0,present=0;
    initial begin
        $readmemh("locations.hex",locations);
        $readmemh("answers.hex",answers);
        pin=0;
        offset=0;
        while (seen<{48*pins}) begin
            en=(issued<{48*pins}) && t%113!=37;
            t=t+1;
            d=c; c=b; b=a;
            want={{want[2:0],en}};
            id={(1<<id_bits)-(1<<20)+10000}+21107*offset;
            lane=offset%3;
            a=answers[locations[pin]+offset];
            #1 clk=1; #1 clk=0;
            if (valid!==want[3]) $fatal(1,"wrong valid at %d",t);
            if (valid) begin
                if (d!==data) $fatal(1,"pin %d offset %d want %h got %h",seen/48,seen%48,d,data);
                seen=seen+1;
                present=present+data[{high}];
            end
            if (en) begin
                issued=issued+1;
                if (offset==47) begin
                    offset=0;
                    if (issued<{48*pins}) pin=pin+1'b1;
                end else offset=offset+1'b1;
            end
            if (t>{48*pins*2+8}) $fatal(1,"drain timeout");
        end
        $display("verified %0d %0d",seen,present);
        $finish;
    end
endmodule
"""


def audit(root):
    with TemporaryDirectory() as name:
        tmp = Path(name)
        stats = json.loads((Path(root)/"stats.json").read_text())
        id_bits,pin_bits = stats.get("id_bits",20),stats.get("pin_bits",18)
        pins,answers,records = _golden(tmp,stats["d"],id_bits)
        if (pins,records)!=(stats["pins"],stats["records"]):
            raise ValueError("unexpected resident program size")
        (tmp/"test.sv").write_text(resident.module(root)+_bench(pins,answers,pin_bits,id_bits))
        run(["iverilog","-g2012","-s","bench","-o","sim","test.sv"],check=True,cwd=tmp)
        result = run(["vvp","sim"],cwd=tmp,text=True,capture_output=True,
                     timeout=max(500,pins//1000))
        if result.returncode or f"verified {48*pins} {records}" not in result.stdout:
            raise ValueError(result.stdout+result.stderr)
    return dict(pins=pins,records=records,verified_rtl_words=48*pins,
                padding=48*pins-records,stored_bits=stats["stored_bits"])


@unittest.skipUnless(resident and which("iverilog") and which("vvp"),"needs walking deps, Icarus")
class ResidentChannelTests(unittest.TestCase):
    def test_maximum_job_includes_every_correction_branch(self):
        # There are 14 combined S or DUMP laps and one standalone one.
        # Choose different maxima in the two cases to catch using a
        # single preferred branch or only the seed-42 fixture.
        profiles = {name:dict(size=10) for name in resident.JOINS}
        profiles["S+NARROW"]["size"] += 7
        profiles["DUMP"]["size"] += 3
        self.assertEqual(resident._max_job_ids(profiles),36*10+14*7+3)

    def test_arbitration_order_and_latency(self):
        # Equal hit tuples between laps and within a lap, a repeated pin
        # page, a label-zero singleton, empty pages, and a full page.
        books = {
            "A":resident.channels.Book(8,[
                ((0,),0),((1,),0),((1,2,3,4),7),((2,4),1),((2,4),8),
                ((4,),3),((5,),4),((6,),27),((7,),8192)]),
            "B":resident.channels.Book(6,[
                ((0,),1),((1,),2),((2,),3),((3,),4),((0,1,2),1),((1,2),2),
                *(( (2,3,4,5),k ) for k in range(48))]),
        }
        ports = tuple((2*i,0) for i in range(4))
        layouts = {"A":((),ports,[ports]), "B":(ports,(),[ports,ports[:2]])}
        with TemporaryDirectory() as tmp, \
             patch.object(resident,"JOINS",{"A":("B",),"B":()}), \
             patch.object(resident,"layout",side_effect=lambda d,k: layouts[k]), \
             patch.object(resident.channels,"book",side_effect=lambda d,k: books[k]):
            result = resident.build(tmp)
            self.assertEqual(result["max_page"],48)
            self.assertEqual(result["interior"],{"A":0,"B":4})
            self.assertEqual(result["joins"],{"A -> B":6})
            self.assertEqual(audit(tmp)["verified_rtl_words"],480)

    def test_large_relative_offset_and_cyclic_span(self):
        row = [(0,0)]*1156
        # The last endpoint is one cyclic bin left of x=0.
        rows = [row,[(138,4)]]
        table = resident.channels.Book(1157,[((0,1,2,1156),8193)])
        with TemporaryDirectory() as tmp, \
             patch.object(resident,"JOINS",{"A":()}), \
             patch.object(resident,"layout",return_value=((),(),rows)), \
             patch.object(resident.channels,"book",return_value=table):
            result = resident.build(tmp,9)
            self.assertEqual((result["max_back"],result["back_bits"],result["word_bits"]),
                             (1156,11,48))
            self.assertEqual([result[k] for k in ("max_span","max_x_span","max_y_span",
                                                   "max_weight")],[1,1,2,4])
            # Use the address widths of the full d=9 image on this short geometry.
            result.update(id_bits=21,pin_bits=19)
            (Path(tmp)/"stats.json").write_text(json.dumps(result))
            self.assertEqual(audit(tmp)["records"],1)

    def test_reject_overflow(self):
        entry = resident.channels.Book.entry
        with TemporaryDirectory() as tmp:
            for page in [entry.pack(1024,0,0,0),entry.pack(0,0,0,32768),
                         entry.pack(0,0,0,0)*49]:
                with self.assertRaises(ValueError):
                    resident._emit(tmp,[page])


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    print(json.dumps(audit(parser.parse_args().root),indent=2))
