"""Capacity checks on a tiny ring and the recorded distance-eleven experiment."""
from io import StringIO
from importlib.util import find_spec
import json
from pathlib import Path
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest

from php import walk_pool_pressure as pressure


def shot(i, hits, mask=0):
    return " ".join(map(str,(1,i,len(hits),mask,*([0]*35),*hits)))+"\n"


class PoolPressureTests(unittest.TestCase):
    @unittest.skipUnless(all(find_spec(p) for p in ("numpy","pymatching","stim")),
                         "needs walking dependencies")
    def test_combo_certificate(self):
        from php.walk_pool_combo import COMBO
        cert = json.loads((pressure.ROOT/"docs/walk-pool-combo.json").read_text())
        self.assertEqual(cert["joint_mask"],0)
        self.assertEqual(len(cert["joint_hits"]),31)
        self.assertEqual(len(COMBO),9)
        wires,hits = set(),set()
        for (a,j,h),item in zip(COMBO,cert["faults"],strict=True):
            self.assertEqual((a,j,h,0),(item["anchor"],item["index"],tuple(item["hits"]),item["mask"]))
            self.assertEqual(item["gate"],"DEPOLARIZE2")
            self.assertTrue(wires.isdisjoint(item["wires"]))
            wires.update(item["wires"])
            hits.symmetric_difference_update(h)
        self.assertEqual(len(wires),18)
        self.assertEqual(sorted(hits),cert["joint_hits"])

    def test_xor_groups_are_disjoint(self):
        rows = [shot(0,[2,4],7),shot(1,[4,6],3),shot(2,[2],1),shot(3,[2],1),shot(4,[9])]
        out = StringIO()
        self.assertEqual(pressure.stress(rows,out,group=2),2)
        a,b = [list(map(int,line.split())) for line in out.getvalue().splitlines()]
        self.assertEqual(a,[2,0,2,4,*([0]*35),2,6])
        self.assertEqual(b,[2,1,0,*([0]*36)])

    @unittest.skipUnless(which("c++"),"needs C++17")
    def test_early_release_and_ring_seam(self):
        # The only physical winner links x=83 and x=0 at t=0,2. Both
        # retire at t=4, before two fresh hits enter the same bank at t=5.
        # With no closed tags, the t=5,8 pair in the second job likewise
        # leaves the first box at t=11, before two new hits at t=12.
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            def write(name,text):
                path = root/name
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_text(text)
            write("noise/graph","7 84 11\n"+"".join(
                f"1 {t} {x} 1 {pin} 0\n" for t,x,pin in
                [(0,83,0),(2,0,1),(5,0,0),(5,1,0),(8,0,0),(12,0,0),(12,1,0)]))
            write("physical/pin.hex","0 1")
            write("physical/directory.hex","0 1")
            write("physical/slot.hex","0")
            write("physical/word.hex","1")
            for lev in (1,2,3):
                write(f"boxes/{lev}/pin.hex","0")
                write(f"boxes/{lev}/page.hex","0 "*16)
                write(f"boxes/{lev}/quartet.hex","0 "*4)
            write("holdout/shots.txt",shot(0,[0,1,2,3])+shot(1,[2,4,5,6]))
            write("extra","")
            binary = root/"test"
            subprocess.run(["c++","-std=c++17",pressure.ROOT/"php/walk_pool_pressure.cpp",
                            "-o",binary],check=True)
            run = subprocess.run([binary,root,root/"extra","0","6","4","1","1","0"],
                                 check=True,capture_output=True,text=True)
            a,b = [list(map(int,line.split())) for line in run.stdout.splitlines()]
            self.assertEqual(a[2:7],[4,2,0,0,0])
            self.assertEqual(a[43:],[4,21,2,*([0]*12),4,21,2,2,128,2])
            self.assertEqual(b[2:7],[4,4,0,0,0])
            self.assertEqual(b[-3:],[4,256,2])

    def test_archived_counts(self):
        report = json.loads((pressure.ROOT/"docs/walk-pool-pressure.json").read_text())
        for batch in [*report["holdout"],report["xor_stress"],report["six_faults"]]:
            for stage in batch["levels"]:
                hist = stage["job_peak_histogram"]
                self.assertEqual(sum(hist.values()),batch["jobs"])
                self.assertEqual(max(map(int,hist)),max(stage["peak"]))
                if stage["level"]:
                    self.assertEqual(stage["reads"],[64*n for n in stage["copies"]])
            shared = batch["placements"]["shared"]
            self.assertEqual(shared["box_reads"],64*sum(batch["hits_and_survivors"][1:4]))
        self.assertEqual(report["holdout"][1]["physical_over_capacity"],{"24":2,"28":0,"32":0})
        self.assertEqual(report["six_faults"]["placements"]["uniform"]["peak"],[13,11,6,2])
