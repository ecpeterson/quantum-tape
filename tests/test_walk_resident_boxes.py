"""Check resident ROMs on uncropped pairs, both sides of every cut and wrap.

    python -m tests.test_walk_resident_boxes
    python -m tests.test_walk_resident_boxes -d 9 --root build/walk-rtl/scale/d9/boxes
    python -m tests.test_walk_resident_boxes -d 11 --root build/walk-rtl/scale/d11w/boxes
"""
from bisect import bisect_left
from importlib.util import find_spec
from pathlib import Path
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest

HAVE = all(find_spec(p) for p in ("numpy","pymatching","stim"))
if HAVE:
    from php.walk_port_rank import JOINS
    from php.walk_stream_check import Edge, stitch
    from php.walk_stream_inputs import InputSlab
    from php.walk_stream_rom import Geometry
    from php.walk_resident_boxes import build, module


BENCH = r"""
module bench;
    reg clk=0, en;
    reg [PIN_BITS-1:0] pin;
    reg [5:0] offset;
    reg [1:0] lane;
    wire [58*LEVELS-1:0] result;
    wire [LEVELS-1:0] valid;
    READERS

    reg [58*LEVELS-1:0] expected, q1,q2,q3;
    reg [2:0] val=0;
    integer f,i,n=0;
    initial begin
        f=$fopen("vectors.txt","r");
        if (!f) $fatal(1,"no input");
        for (i=0;i<2000000;i=i+1) begin
            en = i%19!=11 && !$feof(f);
            if (en) begin
                if ($fscanf(f,"%h %h %h %h\n",pin,offset,lane,expected)!=4)
                    $fatal(1,"missing test vector");
                n=n+1;
            end else {pin,offset,lane,expected}='x;
            q3=q2; q2=q1; q1=expected;
            val={val[1:0],en};
            #1 clk=1; #1 clk=0;
            if (valid!=={LEVELS{val[2]}}) $fatal(1,"bad valid at %d",i);
            if (val[2] && result!==q3)
                $fatal(1,"mismatch at %d expected %h got %h",i,q3,result);
            if (val==0 && $feof(f)) begin
                $display("verified %0d",n*LEVELS);
                $finish;
            end
        end
        $fatal(1,"timeout");
    end
endmodule
"""


def _count(pos,t):
    return bisect_left(pos,(t,))


def _ranges(templates,margin):
    # Reconstruct the layout directly from detector counts.
    lap = templates["INIT"].rows
    base = 0
    starts = {}
    for name in JOINS:
        s = templates[name]
        offset = 0 if name == "INIT" else _count(s.pos,margin)
        starts[name] = base-offset
        end = s.rows+1 if name=="PARK" else lap-margin
        base += _count(s.pos,end)-offset
    for before, afters in JOINS.items():
        old = templates[before]
        for after in afters:
            starts[before,after] = base-_count(old.pos,lap-margin)
            base += _count(old.pos,lap)-_count(old.pos,lap-margin)+_count(templates[after].pos,margin)
    return starts,base


def _vectors(templates,starts,out,d,margin,scales):
    total = 0
    period = 7*(d+1)
    lap = period*2
    for before, afters in JOINS.items():
        old = templates[before]
        count = _count(old.pos,lap)
        for after in afters:
            pair = stitch([old,templates[after]])
            geometry = Geometry(pair.pos,pair.edges,period,scales)
            rows = [margin,margin+1,period-2,lap-margin-2,lap-margin-1,
                    *range(lap-margin,lap+margin)]
            if after=="PARK":
                # At d>=9 the terminal port has left the join image.
                rows.extend(range(lap+margin,lap+d+1))
            else:
                rows.extend((lap+margin,lap+margin+1,lap+32,2*lap-margin-1))
            if before=="INIT":
                rows.extend((0,1,6,7))
            for t in rows:
                lo = _count(pair.pos,t)
                hi = _count(pair.pos,t+1)
                if hi==lo:
                    continue
                for u in sorted({lo,(lo+hi)//2,hi-1}):
                    if t<lap-margin:
                        pin = starts[before]+u
                    elif t<lap+margin:
                        pin = starts[before,after]+u
                    else:
                        pin = starts[after]+u-count
                    pages = [geometry.page(j,u) for j in range(len(scales))]
                    for off,words in enumerate(zip(*pages,strict=True)):
                        # Rotate the pair together. The two queries on opposite
                        # sides of a cut have different current-lap numbers.
                        lane = (total+int(t>=lap))%3
                        old_slot = total%3
                        new_slot = (total+1)%3
                        expected = 0
                        for j,(tag,mask) in enumerate(words):
                            folded = (mask&16383) << (14*old_slot)
                            folded |= (mask>>14) << (14*new_slot)
                            expected |= ((tag<<42)|folded) << (58*j)
                        out.write(f"{pin:x} {off:x} {lane:x} {expected:x}\n")
                        total += 1
    return total*len(scales)


def audit(root,templates,d=7):
    """Read sampled pages in all RTL dictionaries against whole pairs."""
    import json
    stats = json.loads((Path(root)/"stats.json").read_text())
    levels = len(stats["levels"])
    scales = (2,4,8)[:levels]
    margin = 8 if levels==2 else 20
    starts,count = _ranges(templates,margin)
    if levels not in (2,3) or margin!=stats["margin"]:
        raise ValueError("seam width or level count")
    if d!=stats.get("d",7) or count!=stats["pins"]:
        raise ValueError("address-space length")
    with TemporaryDirectory() as tmp:
        with Path(tmp,"vectors.txt").open("w") as f:
            words = _vectors(templates,starts,f,d,margin,scales)
        pins = stats.get("pin_bits",18)
        readers = "\n".join(f"walk_resident_box{i+1} b{i}(.valid(valid[{i}]),"
                            f".data(result[{58*i}+:58]),.*);" for i in range(levels))
        bench = BENCH.replace("PIN_BITS",str(pins)).replace("LEVELS",str(levels))
        Path(tmp,"bench.sv").write_text(module(root)+bench.replace("READERS",readers))
        subprocess.run(["iverilog","-g2012","-s","bench","-o","sim","bench.sv"],
                       cwd=tmp,check=True)
        r = subprocess.run(["vvp","sim"],cwd=tmp,text=True,capture_output=True,timeout=180)
        if r.returncode or f"verified {words}\n" not in r.stdout:
            raise ValueError(r.stdout+r.stderr)
    return dict(joins=sum(map(len,JOINS.values())),pins=count,rtl_words=words)


def _toy(d=7):
    result = {}
    for k,name in enumerate(JOINS):
        n = d if name=="PARK" else 14*(d+1)
        # A shared port and its immediate interior have different signs,
        # with no free path except exactly at each outgoing boundary.
        pos = [(t,7*(d+1)-1 if t%2 else 0,3) for t in range(n+1)]
        edges = [Edge((t,t+1),1<<((k+t)%14)) for t in range(n)]
        edges += [Edge((n,),1<<k)]
        result[name] = InputSlab(name,pos,edges,n,1,(),0)
    return result


@unittest.skipUnless(HAVE and which("iverilog") and which("vvp"),"requires Stim and Icarus")
class TestResidentBoxes(unittest.TestCase):
    def test_pairs(self):
        templates = _toy()
        with TemporaryDirectory() as tmp:
            stats = build(tmp,templates)
            self.assertLess(stats["stored_bits"],stats["dense_bits"])
            result = audit(tmp,templates)
            self.assertEqual(result["joins"],13)
            self.assertGreater(result["rtl_words"],30000)

    def test_park_interior(self):
        templates = _toy(9)
        with TemporaryDirectory() as tmp:
            stats = build(tmp,templates,9)
            self.assertEqual(stats["spans"]["PARK"]["size"],2)
            self.assertEqual(audit(tmp,templates,9)["pins"],stats["pins"])
            with self.assertRaisesRegex(ValueError,"aligned"):
                build(tmp,templates,9,levels=3)

    @unittest.skipUnless(which("c++"),"requires C++17")
    def test_native_identical(self):
        # Exercise tied paths, multiple exits, parallel labels, and a
        # component with two sites in one cell on the periodic seam.
        templates = _toy(11)
        s = templates["NARROW"]
        for i in range(0,s.rows-1,2):
            s.edges.extend((Edge((i,i+1),53),Edge((i,i+2),303),
                            Edge((i,),1),Edge((i,),2)))
        for i in range(1,s.rows,4):
            t,_,y = s.pos[i]
            s.pos[i] = (t,0,y)
        with TemporaryDirectory() as tmp:
            a,b = Path(tmp,"native"),Path(tmp,"reference")
            stats = build(a,templates,11,native=True,levels=3)
            self.assertEqual(stats,build(b,templates,11,native=False,levels=3))
            self.assertEqual(stats["margin"],20)
            self.assertNotIn("PARK",stats["spans"])
            self.assertEqual(audit(a,templates,11)["pins"],stats["pins"])
            for level in ("1","2","3"):
                for rom in ("pin.hex","page.hex","quartet.hex"):
                    self.assertEqual((a/level/rom).read_bytes(),(b/level/rom).read_bytes())


if __name__=="__main__":
    import argparse
    import json
    from php.walk_resident_geometry import RESIDENT, templates
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("-d","--distance",type=int,default=7)
    options.add_argument("--root",type=Path)
    args = options.parse_args()
    d = args.distance
    base = RESIDENT if d==7 else RESIDENT.parent/"scale"/f"d{d}"
    print(json.dumps(audit(args.root or base/"boxes",dict(templates(d)),d),indent=2))
