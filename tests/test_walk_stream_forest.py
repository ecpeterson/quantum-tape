"""Check query membership and signed paths independently of cache order."""
from random import Random
import unittest

from php.walk_box_rtl import Forest
from php.walk_local_lift import Column
from php.walk_stream_forest import StreamForest


class StreamForestTests(unittest.TestCase):
    def test_halo_ties_and_colliding_sites(self):
        pos = [(0, 6, 0), (0, 7, 0), (0, 7, 0), (0, 0, 0), (0, 1, 0)]
        edges = [Column(pos[u], frozenset((u,v)), label) for u,v,label in
                 ((0,1,2), (0,2,4), (2,3,8), (3,4,16), (2,3,0))]
        edges += [Column(pos[u], frozenset([u]), label)
                  for u,label in ((3,5), (0,6), (0,0))]
        graph = StreamForest(pos,edges,period=8)
        # Clipping the edge to vertex 0 does not free vertex 1. The two
        # collocated vertices are distinct. Earlier parallel labels win.
        self.assertEqual(graph.maps((0,-1,0),2,0),{
            1:(1,0,None), 2:(2,0,13), 3:(2,8,13)})
        # The halo connects all of them. The lower-ID free endpoint wins,
        # while the root must still belong to the core.
        self.assertEqual(graph.maps((0,7,0),2,1),{
            1:(1,0,4), 2:(1,6,4), 3:(1,14,4)})

    def test_differential(self):
        rng = Random(1881)
        for period in (None, 7, 16):
            pos = [(rng.randrange(-4,8),rng.randrange(-5,15),rng.randrange(-4,6))
                   for _ in range(90)]
            edges = [Column(pos[u], frozenset((u,v)), rng.getrandbits(70))
                     for u in range(len(pos))
                     for v in [u, rng.randrange(len(pos)), rng.randrange(len(pos))]
                     if rng.random() < .70]
            oracle = Forest(pos,edges,period)
            stream = StreamForest(pos,edges,period,cache_entries=70)
            for _ in range(120):
                size,halo = rng.choice((1,2,4,8,12,20)),rng.randrange(4)
                low = t,x,y = tuple(z-rng.randrange(size) for z in rng.choice(pos))
                core = [i for i,(a,b,c) in enumerate(pos)
                        if t<=a<t+size and y<=c<y+size and
                        0<=((b-x)%period if period else b-x)<size]
                expected = oracle.maps(core,low,size,halo)
                self.assertEqual(stream.maps(low,size,halo),expected)
                self.assertLessEqual(stream.cache_weight,70)

    def test_bounded_lru(self):
        graph = StreamForest([(0,x,0) for x in range(3)],[],period=8,cache_entries=4)
        for x in (0,1,8,2,0,1):
            self.assertEqual(graph.maps((0,x,0),1,0),{x%8:(x%8,0,None)})
        self.assertEqual((graph.cache_hits,graph.cache_misses,graph.cache_weight),(2,4,4))
        self.assertEqual(len(graph.maps((0,0,0),10**6,4)),3)
        self.assertEqual(graph.cache_weight,4)  # oversize bypass
        graph.clear_cache()
        self.assertEqual(graph.cache_weight,0)
        for x in range(20):
            self.assertEqual(graph.maps((-1,x,0),1,0),{})
            self.assertLessEqual(graph.cache_weight,4)  # empty boxes cost one

    def test_invalid_graph_and_boxes(self):
        for ends in ((-1,), (3,), (0,1,2)):
            with self.assertRaises(ValueError):
                StreamForest([(0,0,0)]*3,[Column((0,0,0),frozenset(ends),0)])
        for size,halo in ((0,1), (1,-1)):
            with self.assertRaises(ValueError):
                StreamForest([],[]).maps((0,0,0),size,halo)
