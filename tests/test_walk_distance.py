"""Checks on packet retirement, the third scale and fixed-path scoring."""
from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HAVE=all(find_spec(p) for p in ("numpy","pymatching","stim"))
if HAVE:
    from php import walk_filter_sweep as sweep
    from php.walk_distance import config
    from php.walk_resident_geometry import previous_packet_rows
    from php.walk_stream_check import deadlines


@unittest.skipUnless(HAVE,"requires walking dependencies")
class DistanceTests(unittest.TestCase):
    def test_cutoff_scans_all_offsets(self):
        # One 20-row seam. Only the last answer on page 1 can sign
        # the preceding packet. The upper level must reject one at +16.
        window=dict(size=20,incoming=1,head=20,tail=20,physical_first=0,
                    physical_main=0,box_first=0,box_main=0)
        meta=dict(dimensions=dict(back=11,levels=4,d=11),row_lengths={"B":[1]*20},
                  descriptors={"A -> B":window})
        phys=dict(pin=[0]+[1]*19,directory=[1,0],slot=[0],word=[16385<<33])
        def tables(_,level):
            if not level:
                return phys
            return dict(pin=[int(i==rows[level]) for i in range(20)],
                        page=[0]*31+[1],quartet=[0]*7+[1])
        with TemporaryDirectory() as tmp,patch("php.walk_resident_shards._tables",tables):
            root=Path(tmp)
            (root/"layout.json").write_text(json.dumps(meta))
            rows=[0,3,7,15]
            last=previous_packet_rows(root)
            self.assertEqual([v["A -> B"] for v in last.values()],rows)
            rows[3]=16
            with self.assertRaisesRegex(ValueError,"late contribution"):
                previous_packet_rows(root)

    def test_watermark_and_actual_changes(self):
        c=config(dict(period=84,time=13,id=22,row=984,fan=48,levels=4))
        levels=[dict(commits=[t*64 for t in range(0,5892,b)],changes=[])
                for b in (1,1,2,4)]
        # After the first lap, the cell beginning at +12 retires on
        # time. The cell beginning at +20 misses the prior deadline.
        levels[-1]["commits"][(168+20)//4]=(168+80)*64+190
        def read():
            return deadlines(c,SimpleNamespace(laps=sweep.NAMES),
                             dict(levels=levels,stalls=0),64,selector_tail=13)
        self.assertEqual(read()["packet"]["through_20"],
                         dict(at_step_80=-191,at_step_96=833,missed_laps_at_80=[1]))
        levels[-1]["changes"]=[((168+80)*64,1)]
        with self.assertRaisesRegex(ValueError,"late correction"):
            read()

    def test_one_input_and_unresolved(self):
        selector=[0]*36
        selector[2]=1024
        wire_error=[0]*36
        wire_error[1]=32
        arm=[sweep.classify([4,2,2,2,0,*selector]),
             sweep.classify([2,1,1,0,0,*wire_error]),
             sweep.classify([1,1,1,1,1,*wire_error])]
        scored=sweep.totals(arm,by_resource=True)
        self.assertEqual(scored["complete"],2)
        self.assertEqual(scored["nonzero"],2)
        self.assertEqual(scored["one_input_compatible"],1)
        self.assertEqual(scored["one_input_positive_loss"],0)
        self.assertEqual(scored["outside_one_input"],1)
        self.assertEqual(scored["positive_loss"],1)
        self.assertEqual(scored["after_second_box"],3)

