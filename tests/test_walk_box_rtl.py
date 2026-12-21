"""Exercise the tile compiler and hardware, independently of the job fixture."""
from importlib.util import find_spec
from pathlib import Path
from random import Random
from shutil import which
from tempfile import TemporaryDirectory
import unittest

from php.walk_box_check import check, compile_case, synthetic, subsets
from php.walk_box_cases import PhysicalCase
from php.walk_box_rtl import compile_tile
from php.walk_local_lift import Column

HAVE = all(find_spec(pkg) for pkg in ("numpy","stim","pymatching"))
SIM = which("iverilog") and which("vvp")


class BoxCompiler(unittest.TestCase):
    def test_graph_validation(self):
        pos = [(0,0,0)]
        for edge in (Column(pos[0],frozenset((0,-1)),1),
                     Column(pos[0],frozenset((0,1)),1),
                     Column(pos[0],frozenset([0]),16384)):
            with self.assertRaises(ValueError):
                compile_tile(pos,[edge],[0],[2])
        for pins,scales in [((0,0),[2]), ((0,),[4,2]), ((0,),[])]:
            with self.assertRaises(ValueError):
                compile_tile(pos,[],pins,scales)

    @unittest.skipUnless(SIM,"requires Icarus")
    def test_multiscale(self):
        with TemporaryDirectory() as temp:
            for c in synthetic():
                s = check(c,Path(temp))
                self.assertEqual(s["clocks"],5*len(c.scales))
                self.assertEqual(s["unresolved"],len(c.vectors)//2)
                self.assertGreater(s["stalled_output_cycles"],0)

    @unittest.skipUnless(SIM,"requires Icarus")
    def test_wrapped_ties_and_pinned_halo(self):
        # Two vertices in one physical bin, paths through non-ports,
        # signed parallel exits and a clipped edge are all permitted.
        pos = [(0,x,0) for x in (0,0,31,30,3,4,11,20)]
        edges = [Column(pos[u],frozenset((u,v)),m) for u,v,m in
                 [(0,2,1),(1,2,2),(3,2,4),(0,4,8),(5,4,16),(6,7,32)]]
        edges += [Column(pos[3],frozenset([3]),m) for m in (1024,0)]
        pins = (0,1,3,5,6)
        c = PhysicalCase("wrap",pos,edges,pins,subsets(pins),period=32,scales=(2,4,8))
        stage = compile_case(c).stages[0]
        self.assertEqual((len(stage.cells),len(stage.roots)),(4,5))
        with TemporaryDirectory() as temp:
            s = check(c,Path(temp))
            self.assertEqual(s["unresolved"],16)

    @unittest.skipUnless(SIM,"requires Icarus")
    def test_all_masks_arbitrary_labels(self):
        rng = Random(771)
        pins = (1,3,4,5,6)
        with TemporaryDirectory() as temp:
            for i in range(8):
                pos = [(rng.randrange(4),rng.randrange(6),rng.randrange(3)) for _ in range(8)]
                edges = [Column(pos[u],frozenset((u,v)),rng.randrange(1<<14))
                         for u in range(8) for v in range(u+1) if rng.random()<0.32]
                c = PhysicalCase(str(i),pos,edges,pins,subsets(pins),period=None,
                                 scales=(2,4,8))
                check(c,Path(temp))

    @unittest.skipUnless(SIM and HAVE,"requires walking packages and Icarus")
    def test_receiver(self):
        from php.walk_box_check import receiver, receiver_sweep
        c = receiver()
        self.assertEqual(len(c.pins),len(c.pos))
        with TemporaryDirectory() as temp:
            s = check(c,Path(temp))
            self.assertEqual(s["vectors"],100)
        # An implementation match is compatible with a decoder failure.
        first = next(receiver_sweep())
        self.assertEqual((first["columns"],first["wrong"]),(66,9))
        self.assertEqual(first["first_error"],dict(hits=[10],expected=0,decoded=32))
