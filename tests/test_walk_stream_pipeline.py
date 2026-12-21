"""Compare complete row-to-row streaming RTL against the batch box solver."""
from pathlib import Path
from importlib.util import find_spec
from random import Random
from shutil import which
from tempfile import TemporaryDirectory
import unittest

from php.walk_stream_check import Edge, Shot, images, parse, reference, run, simulate, verify
from php.walk_stream_rom import emit_dictionary
from php.walk_stream_rtl import Config, build


def overlaps():
    # The two groups repeat 16 comparisons apart, reusing live slots.
    # Each group straddles the seam. At radius 2 a pair and a triple
    # overlap. The last two members of the triple share a single bin.
    pos = [(start+t,x,0) for start in (0,16) for t,x in ((0,63),(3,0),(6,1),(6,1))]
    # A partial final interval carries two unsolved IDs on one site.
    pos += [(28,16,60)]*2
    return Shot(pos,[Edge((u,),1<<u) for u in range(8)],tuple(range(10)))


@unittest.skipUnless(which("iverilog") and which("vvp"),"requires Icarus")
class StreamPipelineTests(unittest.TestCase):
    @unittest.skipUnless(find_spec("stim"),"requires Stim")
    def test_physical_then_two_boxes(self):
        # A quadruple beats two smaller competitors. An isolated pair
        # then closes at radius 2 and a wider pair at radius 4. There
        # is no connection between the graph labels and channel keys.
        pos = [(t,1,2) for t in (0,0,1,2,6,7,10,15)]
        channels = [[], [((0,1),256)], [], [((0,1,2,3),1), ((2,3),128)],
                    [], [], [], []]
        shot = Shot(pos,[Edge((4,5),2),Edge((6,7),4)],tuple(range(8)),7,
                    channels=channels)
        for count in (False,True):
            for trim in (False,True):
                with self.subTest(count=count,trim=trim), TemporaryDirectory() as tmp:
                    cfg = Config(slots=(6,4,3),scales=(0,2,4),period=32,
                                 bits=4,row=2,depth=2,latency=3,fan=5,
                                 prefer_count=count,trim=trim)
                    data = run(Path(tmp),cfg,shot,period=2)
                    self.assertEqual(data["decoded"],7)
                    self.assertEqual([r["forwarded"] for r in data["levels"]],[4,2,0])
                    self.assertEqual(data["levels"][0]["reads"],19 if trim else 40)

    def test_overlap_and_dictionary_backpressure(self):
        shot = overlaps()
        for count in (False,True):
            with self.subTest(count=count), TemporaryDirectory() as tmp:
                out = Path(tmp)
                c = Config(slots=(6,8),period=64,bits=6,row=3,depth=2,
                           prefer_count=count,latency=3)
                baseline = run(out,c,shot,period=1,dense=True)
                self.assertGreater(baseline["stalls"],0)
                self.assertEqual((baseline["decoded"],baseline["pending"]),(255,1))
                # With containment both overlaps are deferred. With count
                # the larger sets win, even though the cell counts tie.
                a,b = baseline["levels"]
                self.assertEqual((a["winners"],a["forwarded"]),(2,4) if count else (0,10))
                self.assertEqual((b["winners"],b["forwarded"]),(2,2))

                # Repeat with real three-bank synchronous reads and sink
                # pauses. The bench checks output stability during stalls.
                root = out/"banks"
                for level in range(2):
                    emit_dictionary(out/f"{level}.hex",root/str(level),c.width)
                build(out,c,29,len(shot.pos),len(shot.pos),dictionary=root)
                actual = parse(simulate(out,period=1,stalls=True),c)
                verify(c,reference(c,shot),actual,1,stalls=True)
                self.assertGreater(actual["last"],baseline["last"])
                self.assertEqual(actual["output"][-1],[8,9])

    def test_inactive_interior_and_partial_tail(self):
        # A singleton disappears at level 0. Both endpoints of the chain
        # reach level 2. All thirteen interior vertices have no hit.
        pos = [(0,62,2)]+[(t,0 if t%2 else 63,2) for t in range(1,16)]+[(16,24,0)]
        edges = [Edge((0,),128)]+[Edge((i,i+1),1<<(i-1)) for i in range(1,15)]
        shot = Shot(pos,edges,(0,1,15,16))
        for count in (False,True):
            with self.subTest(count=count), TemporaryDirectory() as tmp:
                c = Config(slots=(3,3,4),scales=(2,4,8),period=64,
                           row=1,bits=6,depth=1,prefer_count=count)
                result = run(Path(tmp),c,shot,period=17)
                self.assertEqual([s["forwarded"] for s in result["levels"]],[3,3,1])
                self.assertEqual([s["winners"] for s in result["levels"]],[1,0,1])
                self.assertEqual(result["decoded"],128 ^ ((1<<14)-1))

    def test_arbitrary_signed_graphs(self):
        rng = Random(1927)
        for count in (False,True):
            for trial in range(4):
                with self.subTest(count=count,trial=trial), TemporaryDirectory() as tmp:
                    pos = [(t,rng.randrange(-4,5)%32,rng.randrange(5))
                           for t in range(25) for _ in range(rng.randrange(3))]
                    pos.append((26,0,0))
                    edges = [Edge((u,),rng.getrandbits(14)) for u in range(len(pos))
                             if rng.random()<.25]
                    edges += [Edge((u,v),rng.getrandbits(14)) for u in range(len(pos))
                              for v in range(max(0,u-4),u) if rng.random()<.35]
                    hits = tuple(i for i in range(len(pos)) if trial and rng.random()<.65)
                    c = Config(slots=(14,24),period=32,bits=6,row=2,depth=trial+1,
                               prefer_count=count,latency=2)
                    result = run(Path(tmp),c,Shot(pos,edges,hits),period=trial*29+1)
                    self.assertEqual(result["levels"][0]["reads"],64*len(hits))

    def test_slot_overflow_drains_and_stays_high(self):
        # Deliberately overload first one stage and then the other. Leave
        # many empty rows after exhaustion to catch a transient-only alarm.
        shot = Shot([(0,1,0)]*5+[(22,2,2)],[],tuple(range(5)))
        for slots in ((2,6),(6,2)):
            with self.subTest(slots=slots), TemporaryDirectory() as tmp:
                out = Path(tmp)
                c = Config(slots=slots,period=32,bits=5,row=5,depth=1,latency=2)
                shape = images(out,c,shot,dense=True)
                build(out,c,*shape)
                actual = parse(simulate(out,period=1,stalls=True),c)
                self.assertEqual(actual["overflow"],1)
                self.assertEqual(len(actual["accepted"]),23)
                self.assertEqual(len(actual["output"]),12)
                self.assertEqual(actual["levels"][slots.index(2)]["peak"],2)
