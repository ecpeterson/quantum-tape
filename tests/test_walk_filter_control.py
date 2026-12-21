"""Signed paired control on an exactly known four-detector graph."""
from importlib.util import find_spec
from types import SimpleNamespace
import unittest

HAVE = all(find_spec(k) for k in ("numpy","stim","pymatching"))
if HAVE:
    import numpy as np
    from php.walk_filter_control import matcher,paired
    from php.walk_stream_channels import Book


@unittest.skipUnless(HAVE,"needs walking dependencies")
class FilterControlTests(unittest.TestCase):
    def test_singleton_ablation(self):
        # A losing singleton at 1 cannot change the overlapping pair.
        # Two ties at 2 exercise the choice of earliest singleton.
        graph = matcher([SimpleNamespace(detectors=(u,),label=1<<u) for u in range(4)])
        groups = [((1,),128),((0,1),3),((1,3),6),((2,),256),((2,),64),((3,),8)]
        pages = Book(4,groups)
        removed = Book(4,[(g,m) for g,m in groups if len(g)>1])
        events = np.array([[(j>>i)&1 for i in range(4)] for j in range(16)],dtype=bool)
        truth = np.arange(16,dtype=np.uint16)
        result = paired(graph,pages,events,truth,False)
        expected = paired(graph,removed,events,truth,False)
        for field in ("any_packet","residual_hits"):
            self.assertEqual(result["no_singletons"][field],expected[field])
        self.assertGreater(result["enable_singletons"]["any_packet"]["introduced"],0)

    def test_paired_error_classes(self):
        # Keep the first parallel-edge label (zero). The filter uses
        # a different label for that same pair. Last two edges are free.
        graph = matcher([SimpleNamespace(detectors=h,label=m) for h,m in (
            ((0,1),0),((1,0),3),((2,),8192),((3,),1024))])
        self.assertEqual(graph.num_edges,3)
        self.assertEqual(graph.num_fault_ids,14)
        pages = Book(4,[((0,1),1024)])
        events = np.array([[0,0,0,0],[1,1,0,0],[1,1,0,0],[1,1,0,0],
                           [1,1,0,1],[0,0,1,0]],dtype=bool)
        saved = events.copy()
        truth = np.array([0,0,1024,8192,1024,0],dtype=np.uint16)
        data = paired(graph,pages,events,truth,True)
        np.testing.assert_array_equal(events,saved)
        self.assertEqual((data["shots"],data["hits"],data["residual_hits"]),(6,10,2))
        self.assertEqual(data["any_packet"],dict(
            both_clean=1,introduced=2,rescued=1,both_wrong=2,changed_among_both_wrong=1,
            without_filter_wrong=3,with_filter_wrong=4))
        self.assertEqual(data["selector"],dict(
            both_clean=2,introduced=3,rescued=1,both_wrong=0,changed_among_both_wrong=0,
            without_filter_wrong=1,with_filter_wrong=3))
        self.assertEqual(data["introduced_example"]["shot"],1)
        self.assertEqual(data["rescued_example"]["shot"],2)
