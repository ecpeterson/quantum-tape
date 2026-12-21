"""Check bank-private dictionary compaction and address translation.

python -m tests.test_walk_resident_shards build/walk-rtl/resident
"""
from importlib.util import find_spec
import json
from pathlib import Path
from random import Random
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest

if find_spec("stim"):
    from php import walk_resident_boxes as boxes, walk_resident_channels as channels
    from php import walk_resident_shards as shards
    from php.walk_pool import bank_counts, bank_layout


def bench(rows,banks=4,pin=18,id_bits=20,back=10,levels=3):
    """One request per reachable pin. Vary offsets and rotate packet lanes."""
    readers=[]
    comparisons=[]
    counts=bank_counts(banks,levels)
    for level,count in enumerate(counts):
        start=sum(counts[:level])
        kind=f"box{level}" if level else "physical"
        width="58" if level else "51+4*ID"
        latency="m2" if level else "m3"
        readers.append(f"""
    wire [{width}-1:0] expected{level}, actual{level} [0:{count-1}];
    wire ref_valid{level};
    wire [{count-1}:0] valid{level};
    reference_{kind} ref{level}(.en(|mask[{start}+:{count}]),.data(expected{level}),.valid(ref_valid{level}),.*);
    for (genvar g=0;g<{count};g=g+1) begin : level{level}
        walk_resident_{kind} #(.BANK(g)) bank(.en(mask[{start}+g]),
            .data(actual{level}[g]),.valid(valid{level}[g]),.*);
    end""")
        comparisons.append(f"""
            if (valid{level}!=={latency}[{start}+:{count}] || ref_valid{level}!==( |valid{level} ))
                $fatal(1,"wrong latency at level {level} row %0d",t);
            for(j=0;j<{count};j=j+1)
                if (valid{level}[j] && ((^expected{level})===1'bx ||
                    actual{level}[j]!==expected{level}))
                    $fatal(1,"level {level} mismatch at row %0d bank %0d",t,j);""")
    return f"""module bench;
    localparam integer ROWS={rows}, B={sum(counts)}, ID={id_bits}, K={1<<back};
    reg clk=0;
    reg [{pin-1}:0] pin=0;
    reg [1:0] lane=0;
    reg [5:0] offset;
    wire [ID-1:0] id=K+pin;
    reg [B-1:0] destinations [0:ROWS-1], mask=0;
    reg [B-1:0] m0=0,m1=0,m2=0,m3=0;
{chr(10).join(readers)}
    integer t,j,observed=0;
    initial begin
        $readmemh("pins.hex",destinations);
        for (t=0;t<ROWS+4;t=t+1) begin
            if (t<ROWS) pin=t;
            lane=t%3;
            offset=(t*17+t/64)%48;
            mask=t<ROWS ? destinations[t] : 0;
            m3=m2; m2=m1; m1=m0; m0=mask;
            #1 clk=1; #1 clk=0;
{chr(10).join(comparisons)}
            observed=observed+$countones(mask);
        end
        $display("verified %0d requests",observed);
        $finish;
    end
endmodule
"""


def verify_physical_halo(root):
    """All stored mechanisms, including backward offsets across a cut.

    Unwrap every location relative to the anchor. The resulting diameter
    bounds every cyclic pairwise distance, including pairs of non-anchors.
    """
    dims=shards.sizes(root)
    back,period=dims["back"],dims["period"]
    counts,margins=bank_layout(dims)
    mask=(1<<back)-1
    xs = [word>>dims["y"] for word in shards._load(root/"xy.hex")]
    image = shards._tables(root,0)
    descriptors = json.loads((root/"layout.json").read_text())["descriptors"]
    previous = {p.split(" -> ")[1]:shards.Window(**v) for p,v in descriptors.items()}
    count = span = 0
    seen = set()
    for pair,desc in descriptors.items():
        old,_ = pair.split(" -> ")
        w = shards.Window(**desc)
        coords = []
        if old!="None":
            before = previous[old]
            coords.extend(xs[before.physical(u)] for u in range(max(0,before.size-mask),before.size))
        base = len(coords)
        coords.extend(xs[w.physical(i)] for i in range(w.size))
        for i in range(w.size):
            pin = w.physical(i)
            if pin in seen:
                continue
            seen.add(pin)
            anchor = coords[base+i]
            for entry in shards._page(image,image["pin"][pin]):
                low = high = 0
                count += 1
                for shift in (0,back,2*back):
                    d = (entry>>shift)&mask
                    if not d:
                        break
                    if d>base+i or (i>=w.incoming and d>i):
                        raise ValueError("invalid backward detector offset")
                    delta = (coords[base+i-d]-anchor+period//2)%period-period//2
                    if delta<low:
                        low = delta
                    if delta>high:
                        high = delta
                span = max(span,high-low)
    records = json.loads((root/"physical/stats.json").read_text())["records"]
    if len(seen)!=len(xs) or count!=records or (counts[0]>1 and 2*span>margins[0]):
        raise ValueError(("incomplete mechanism halo",count,span))
    return dict(physical_records=count,max_span=span,halo=margins[0])


def audit(root):
    """Compare the sharded RTL against the original memory interfaces."""
    root = Path(root).resolve()
    source = shards.module(root)
    original = channels.module(root/"physical")+"\n"+boxes.module(root/"boxes")
    source += "\n"+original.replace("walk_resident_", "reference_")
    dims=shards.sizes(root)
    counts,margins=bank_layout(dims)
    period=dims["period"]
    axes = shards._axes(root)
    rows = max(map(len,axes))
    destinations = [0]*rows
    for j,(xs,halo,banks) in enumerate(zip(axes,margins,counts,strict=True)):
        width=period//banks
        start=sum(counts[:j])
        for u,x in enumerate(xs):
            for bank in range(banks):
                # Independent inclusive distance to either bank endpoint.
                begin = width*bank
                end = begin+width-1
                if begin<=x<=end or (begin-x)%period<=halo or (x-end)%period<=halo:
                    destinations[u] |= 1<<(start+bank)
    expected = sum(m.bit_count() for m in destinations)
    stats = json.loads((root/"shards/stats.json").read_text())
    if expected!=sum(b["reachable"] for level in stats["levels"] for b in level):
        raise ValueError("wrong pin count")
    with TemporaryDirectory() as tmp:
        path = Path(tmp)
        (path/"audit.sv").write_text(source+"\n"+bench(rows,counts,dims["pin"],dims["id"],dims["back"],len(axes)))
        digits=(sum(counts)+3)//4
        (path/"pins.hex").write_text("".join(f"{m:0{digits}x}\n" for m in destinations))
        subprocess.run(["iverilog","-g2012","-s","bench","-o","sim","audit.sv"],
                       cwd=tmp,check=True)
        proc = subprocess.run(["vvp","sim"],cwd=tmp,timeout=650,
                              text=True,capture_output=True)
        if proc.returncode or f"verified {expected} requests" not in proc.stdout:
            raise ValueError(proc.stdout+proc.stderr)
    return dict(distinct_bank_pins=expected,rtl_requests=expected)


@unittest.skipUnless(find_spec("stim"),"requires Stim")
class ShardTests(unittest.TestCase):
    def test_original_halos(self):
        self.assertEqual(shards.halos({}),shards.HALOS)
        self.assertEqual(shards.halos(dict(levels=4)),shards.HALOS+(26,))

    def test_address_limit(self):
        with TemporaryDirectory() as tmp:
            for count in (1,2):
                with self.assertRaises(OverflowError):
                    shards._write(Path(tmp),dict(pin=[0]*129),[0]*129,0,0,count=count,pin=7)

    def test_span_across_both_seams(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = root/"physical"
            store.mkdir()
            one = dict(size=4,incoming=0,head=0,tail=4,physical_first=0,
                       physical_main=0,box_first=0,box_main=0)
            two = dict(one,size=1,incoming=1,tail=1,physical_first=4)
            (root/"layout.json").write_text(json.dumps(dict(descriptors={
                "None -> A":one,"A -> B":two})))
            (store/"stats.json").write_text('{"records":1}')
            (store/"pin.hex").write_text("0 0 0 0 1")
            (store/"directory.hex").write_text("0 1")
            (store/"slot.hex").write_text("0")
            (store/"word.hex").write_text("402")
            # The new lap's first detector at x=0 shares one mechanism
            # with two earlier detectors at x=55 and x=1.
            (root/"xy.hex").write_text("0 0 6e0 20 0")
            self.assertEqual(verify_physical_halo(root)["max_span"],2)
            # Moving the x=1 endpoint over by one still leaves each
            # endpoint within two of the anchor, but the pair spans three.
            (root/"xy.hex").write_text("0 0 6e0 40 0")
            with self.assertRaises(ValueError):
                verify_physical_halo(root)

    def test_packing(self):
        rng = Random(472)
        for n in (103,2065):
            for shift in (4,6):
                keys = [u for u in range(n) if rng.random()<0.33]
                table,size = shards._pack(n,keys,shift)
                mask = (1<<shift)-1
                indices = [(table[u>>shift]<<shift)+(u&mask) for u in keys]
                self.assertEqual(len(set(indices)),len(keys))
                self.assertLess(max(indices),size)
        # Complementary offsets in two blocks share one new block.
        table,size = shards._pack(128,[0,20,63,65,96],6)
        self.assertEqual((table,size),([0,0],64))

    @unittest.skipUnless(which("iverilog") and which("vvp"),"requires Icarus")
    def test_full_wrappers(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)
            for d in ("boxes/1","boxes/2","physical"):
                (path/d).mkdir(parents=True)
            def save(name,items):
                (path/name).write_text("".join(f"{v:x}\n" for v in items))
            # One interior and one legal join. Both tails and incoming
            # checks share X with neighboring banks on the ring.
            one=dict(size=112,incoming=0,head=0,tail=104,physical_first=0,
                     physical_main=0,box_first=0,box_main=0)
            two=dict(size=8,incoming=2,head=8,tail=8,physical_first=118,
                     physical_main=110,box_first=112,box_main=0)
            (path/"layout.json").write_text(json.dumps(dict(descriptors={
                "None -> A":one,"A -> B":two})))
            save("xy.hex",[(x%56)<<5 for x in range(120)])
            box = dict(pins=120,pages=4,quartets=7,page_bits=2,quartet_bits=3,stored_bits=617)
            (path/"boxes/stats.json").write_text(json.dumps(dict(
                pins=120,stored_bits=1234,levels=[box,box])))
            (path/"physical/stats.json").write_text(json.dumps(dict(
                pins=120,stored_bits=1234,pages=3,slots=48,words=12)))
            for d in ("boxes/1","boxes/2"):
                save(f"{d}/pin.hex",[u%4 for u in range(120)])
                save(f"{d}/page.hex",[u%7 for u in range(64)])
                save(f"{d}/quartet.hex",[u*137 for u in range(28)])
            save("physical/pin.hex",[u%3 for u in range(120)])
            save("physical/directory.hex",[(16*i<<6)|16 for i in range(3)])
            save("physical/slot.hex",[u%12 for u in range(48)])
            save("physical/word.hex",[(u<<30)|u for u in range(12)])
            stats = shards.build(path)
            self.assertEqual(stats["replicated_bits"],4*stats["unbanked_bits"])
            self.assertEqual(audit(path)["rtl_requests"],
                             sum(b["reachable"] for l in stats["levels"] for b in l))

            # Rebuild with wider homes at each box level. The last stage
            # has one global bank and must retain all 120 pins, in order.
            dims = dict(shards.sizes(path),d=11,period=84,banks=6,levels=4,
                        bank_counts=[6,3,2,1])
            (path/"layout.json").write_text(json.dumps(dict(dimensions=dims,
                descriptors={"None -> A":one,"A -> B":two})))
            save("xy.hex",[(x%84)<<5 for x in range(120)])
            (path/"boxes/3").mkdir()
            save("boxes/3/pin.hex",[u%4 for u in range(120)])
            save("boxes/3/page.hex",[u%7 for u in range(64)])
            save("boxes/3/quartet.hex",[u*491 for u in range(28)])
            (path/"boxes/stats.json").write_text(json.dumps(dict(
                pins=120,stored_bits=3*617,levels=[box,box,box])))
            stats = shards.build(path)
            self.assertEqual([len(l) for l in stats["levels"]],dims["bank_counts"])
            self.assertEqual(stats["replicated_bits"],6*1234+(3+2+1)*617)
            self.assertEqual(stats["halos"],(4,6,12,0))
            global_bank, = stats["levels"][-1]
            self.assertEqual(global_bank["pins"],120)
            self.assertEqual(global_bank["translation_width"],0)
            self.assertNotIn("translation",global_bank["bits"])
            self.assertFalse((path/"shards/3/0/translation.hex").exists())
            self.assertEqual(audit(path)["rtl_requests"],
                             sum(b["reachable"] for l in stats["levels"] for b in l))

            # Refuse an image compiled for a stale placement.
            dims["bank_counts"] = [6,3,1,1]
            (path/"layout.json").write_text(json.dumps(dict(dimensions=dims)))
            with self.assertRaisesRegex(ValueError,"rebuild"):
                shards.module(path)


if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--span",action="store_true",help="check physical halo instead")
    args = parser.parse_args()
    print(json.dumps(verify_physical_halo(args.root) if args.span else audit(args.root),indent=2))
