"""Placement, seam and timing checks independent of production-size images."""
from dataclasses import dataclass, replace
from importlib.util import find_spec
import json
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory
import unittest

from php.walk_pool import bank_layout, bank_counts, PLACEMENTS, SLOTS, DEPTH, INTERVAL
from php import walk_pool_timing as timing
from php.walk_stream_check import by_time, Shot
from php.walk_stream_ring import schedule
from php.walk_stream_rtl import Config


class PoolTests(unittest.TestCase):
    def test_replays_and_capacity(self):
        archive = Path(__file__).resolve().parents[1]/"docs"/"walk-pool.json"
        data = json.loads(archive.read_text())
        for tag,counts in PLACEMENTS.items():
            layout = data["layouts"][tag]
            self.assertEqual(layout["banks"],list(counts))
            self.assertEqual(layout["total_bits"],sum(layout["bits_by_level"])+layout["coordinate_bits"])
            self.assertEqual(layout["audit"]["rtl_requests"],layout["audit"]["distinct_bank_pins"])
            for batch in data["holdout"]:
                load = batch["placements"][tag]
                hist = load["required_depth_histogram"]
                self.assertEqual(sum(hist.values()),batch["jobs"])
                self.assertEqual(sum(n for k,n in hist.items() if int(k)>DEPTH),len(load["stalls_at_12"]))
        completed = [case["tapered"] for name,case in data["rtl"].items()
                     if name.startswith("buffered")]
        self.assertEqual(len(completed),7)
        for run in completed:
            self.assertEqual(run["slots"],data["buffered"]["slots"])
            self.assertEqual(run["depth"],data["buffered"]["depth"])
            self.assertLessEqual(run["model_required_depth"],run["depth"])
            self.assertEqual((run["stalls"],run["oracle_packets"]),(0,36))
            self.assertGreater(min(run["selector_spare"],run["packet_spare"]),0)
        # Matching the software algorithm permits a physical sign error.
        self.assertEqual(data["rtl"]["buffered_job1908"]["tapered"]["packet_differences"],
                         [dict(lap=31,mask=1024)])
        self.assertEqual(data["rtl"]["overload"]["shared"]["overflow_level"],1)
        self.assertEqual(data["rtl"]["combo"]["tapered"]["overflow_level"],2)

    def test_aligned_split_and_single_banks(self):
        dims = dict(banks=6,period=84,levels=4)
        self.assertEqual(bank_layout(dims),((6,)*4,(4,6,12,26)))
        self.assertEqual(bank_layout(dict(dims,bank_counts=[6,3,3,3]))[1],(4,6,12,24))
        self.assertEqual(bank_layout(dict(dims,bank_counts=[6,3,1,1]))[1],(4,6,0,0))
        self.assertEqual(bank_layout(dict(dims,bank_counts=[1]*4))[1],(0,)*4)
        with self.assertRaises(ValueError):
            bank_layout(dict(dims,bank_counts=[6,5,3,1]))
        for bad in [False,0,(),(1,2,0,4),(6,3,1.0,1)]:
            with self.assertRaises(ValueError):
                bank_counts(bad,4)

    @unittest.skipUnless(find_spec("stim"),"requires walking dependencies")
    def test_incoming_sides_and_terminal(self):
        from php.walk_pool_run import holdout_job

        @dataclass
        class Slab:
            name: str
            pos: tuple
            outgoing: int = 2
            mask: int = 0
            hits: tuple = ()

        slabs = [Slab("INIT",tuple(range(6))),Slab("PARK",tuple(range(5)))]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"holdout").mkdir()
            (root/"holdout/shots.txt").write_text("1 3 4 10 11 0 3 4 8\n")
            a,b = holdout_job(root,slabs,3)
            self.assertEqual((a.hits,b.hits,a.mask,b.mask),((0,3),(0,4),10,11))

    @unittest.skipUnless(which("c++"),"requires C++17")
    def test_fast_timing_including_tail_and_depth(self):
        # Empty physical pages, a distinct nonzero tag for each hit. No
        # box can be neutral. Exercise wrap, contention and a late drain.
        pos = [(t,x,2) for t in (16,17,18,5891) for x in (0,1,24,50,83)]
        hits = tuple(range(len(pos)))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            def write(name,s):
                path = root/name
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_text(s)
            write("noise/graph",f"{len(pos)} 84 11\n"+"".join(
                f"1 {t} {x} {y} 0 {i}\n" for i,(t,x,y) in enumerate(pos)))
            for name in ("pin","directory","slot","word"):
                write(f"physical/{name}.hex","0")
            for j in (1,2,3):
                write(f"boxes/{j}/pin.hex"," ".join(f"{i:x}" for i in hits))
                write(f"boxes/{j}/page.hex"," ".join(f"{i:x}" for i in hits for _ in range(16)))
                write(f"boxes/{j}/quartet.hex"," ".join(f"{(i+1)<<42:x}" for i in hits for _ in range(4)))
            write("holdout/shots.txt"," ".join(map(str,[0,0,len(hits),*([0]*36),*hits]))+"\n")
            timing.measure(root,root)
            _,_,actual = timing.parse((root/"timing.txt").read_text())

        c = Config(slots=SLOTS,scales=(0,2,4,8),period=84,depth=DEPTH,latency=3,fan=48)
        s = Shot(pos,(),hits,channels=[[] for _ in hits])
        ref = dict(rows=by_time(pos,hits),levels=[
            dict(ratio=r,rows=by_time(pos,hits,b)) for r,b in ((1,1),(1,1),(2,2),(2,4))])
        for tag,counts in PLACEMENTS.items():
            _,h = bank_layout(dict(banks=counts,levels=4,period=84))
            def model(depth):
                return schedule(replace(c,depth=depth),s,ref,INTERVAL,h,counts)
            depth = actual[tag]["depth"]
            self.assertGreater(depth,DEPTH)
            bounded = model(DEPTH)
            for field in ("stalls","last"):
                self.assertEqual(actual[tag][field],bounded[field])
            self.assertEqual(model(depth)["stalls"],0)
            self.assertGreater(model(depth-1)["stalls"],0)
