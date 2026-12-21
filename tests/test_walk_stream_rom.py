"""Use just the compiled words to reconstruct the reference decoder."""
from collections import defaultdict
from itertools import product
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest

from php.walk_box_decoder import Boxes, winners
from php.walk_local_lift import Column
from php.walk_stream_rom import Geometry, emit_dense


def from_words(geometry, hits):
    """Drive all 64 proposals with the surviving original IDs each time."""
    live = set(hits)
    logs, packet = [], 0
    for level,t in enumerate(geometry.scales):
        b = t//2
        cells = {u:tuple(x//b*b for x in geometry.pos[u]) for u in live}
        groups, odd, labels = defaultdict(set), defaultdict(set), defaultdict(int)
        for u,p in cells.items():
            page = geometry.page(level,u)
            for d,(tag,label) in zip(product(range(-1,3),repeat=3),page,strict=True):
                a,x,y = (v+b*i for v,i in zip(p,d,strict=True))
                c = a,x%geometry.period if geometry.period else x,y
                groups[c].add(u)
                if tag:
                    odd[c].symmetric_difference_update([tag])
                labels[c] ^= label
        valid = {c:g for c,g in groups.items() if not odd[c]}
        selected = sorted(winners(valid))
        for c in selected:
            live.difference_update(valid[c])
            packet ^= labels[c]
        pending = sorted({cells[u] for u in live})
        logs.append(dict(t=t,input_cells=len(set(cells.values())),candidates=len(groups),
                         valid=len(valid),winners=selected,remaining=len(pending),
                         cumulative=packet))
        if not live:
            break
    return packet,pending,logs


class StreamROMTests(unittest.TestCase):
    def compare(self,pos,edges,hits,scales,period=None):
        g = Geometry(pos,edges,period,scales)
        expected = Boxes(pos,edges,period=period,trace=True).decode(hits,scales)
        self.assertEqual(from_words(g,hits),expected)

    def test_rank_and_order(self):
        pos = [(0,31,0),(0,0,0),(0,1,0),(0,0,0)]
        edges = [Column(pos[0],frozenset((0,1)),1<<20),
                 Column(pos[3],frozenset([3]),0)]
        g = Geometry(pos,edges,32,(2,4,8))
        for i in range(3):
            for u in range(4):
                self.assertEqual(g.page(i,u),[g.word(i,u,j) for j in range(64)])
        # Center (0,0,0) sees IDs 0 and 1 together. Moving the center
        # two steps east excludes 0, so 1 is now its own first component.
        self.assertEqual(g.word(0,1,0b010101),(1,1<<20))
        self.assertEqual(g.word(0,1,0b011101),(1,0))
        self.assertEqual(g.word(0,2,0b010001),(3,0))
        self.assertEqual(g.word(0,3,0b010101),(0,0))
        with self.assertRaises(IndexError):
            g.word(0,0,64)
        with self.assertRaises(ValueError):
            Geometry(pos,edges,32,(4,2))

    def test_multiple_promotions(self):
        pos = [(0,i,0) for i in range(67)]
        edges = [Column(pos[0],frozenset([0]),42)]
        edges += [Column(pos[i],frozenset((i,i+1)),1) for i in range(1,66)]
        self.compare(pos,edges,(0,1,66),(2,32,512))

    def test_dense_matches_all_offsets(self):
        pos = [(0,31,0),(0,0,0),(0,1,0),(0,0,0),(2,1,0),(1,0,-1)]
        edges = [Column(pos[u],frozenset((u,v)),m) for u,v,m in
                 ((0,1,1<<26),(2,3,8),(2,4,32),(4,4,16),(2,5,0))]
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"image.hex"
            for period in (None,32):
                g = Geometry(pos,edges,period,(2,4,8))
                for level in range(3):
                    emit_dense(g,level,path,width=28)
                    golden = [tag<<28|label for u in range(len(pos))
                              for tag,label in g.page(level,u)]
                    self.assertEqual([int(s,16) for s in path.read_text().splitlines()],golden)
                with self.assertRaises(OverflowError):
                    emit_dense(Geometry([(0,0,0)],[Column((0,0,0),frozenset([0]),1<<14)],
                                        period,(2,)),0,path)

    def test_halo_and_cycles(self):
        rng = Random(192)
        for k in range(40):
            period = 64 if k%2 else None
            pos = [(rng.randrange(8),rng.randrange(-5,5),rng.randrange(-3,4))
                   for _ in range(14)]
            if period:
                pos = [(a,x%period,y) for a,x,y in pos]
            edges = [Column(pos[i],frozenset((i,j)),rng.getrandbits(28))
                     for i in range(len(pos)) for j in range(i+1) if rng.random()<.23]
            hits = [u for u in range(len(pos)) if rng.random()<.5]
            self.compare(pos,edges,hits,(2,4,8,16),period)
