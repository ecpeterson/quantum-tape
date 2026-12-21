"""Physical input frames for compiled station visits, prior to the first gate."""
import unittest

from php.circuit import Circuit
from php.experiments import EXAMPLES, system_experiment
from php.s5_3_system import run


INTERFERENCE = Circuit.parse((EXAMPLES / "interference.phpq").read_text())
CLEAN = ["0x0", "0x0"]


class VisitInputTests(unittest.TestCase):
    def test_input_precedes_preparation_transport_and_switches(self):
        track = run(INTERFERENCE, full=True, faults=[
            "15:q0:z.correct:6:Y", "16:q0:move1:6:X",
            "17:q0:z.correct:3:X", "18:q0:move1:4:Z",
            "18:H0:prepare:1:Y", "18:H0:z.correct:2:X",
        ]).tracks[0]

        # The end of lap one feeds lap two, including the late X and Z.
        self.assertEqual(track[16]["inputs"], {"q0": ["0x40", "0x40"]})
        self.assertEqual(track[16]["before"], ["0x0", "0x40"])
        # The fresh H block's preparation error ends up on the memory path.
        enter = track[18]
        self.assertEqual(enter["inputs"], {"q0": ["0x8", "0x0"], "H0": CLEAN})
        self.assertEqual(enter["before"], ["0x8", "0x10"])
        self.assertEqual(enter["parallel"]["q0"]["before"], ["0x2", "0x2"])
        self.assertEqual(track[19]["inputs"]["H0"], ["0x4", "0x0"])
        self.assertEqual(track[19]["before"], ["0x0", "0x4"])

    def test_cs_inputs_include_both_arms_and_spares(self):
        shot = system_experiment(INTERFERENCE, full=True, faults=[
            "57:CS.a0:z.correct:3:Y", "57:CS.b1:z.correct:2:X",
            "57:CS.a1:z.correct:5:X", "57:CS.b0:z.correct:6:Z",
        ])
        a, b = shot["tracks"][:2]
        self.assertEqual(a[58]["tick"], b[57]["tick"])
        self.assertEqual(a[58]["inputs"], {
            "q0": CLEAN, "CS.a0": ["0x8", "0x8"], "CS.b0": ["0x0", "0x40"]})
        self.assertEqual(b[57]["inputs"], {
            "q1": CLEAN, "CS.a1": ["0x20", "0x0"], "CS.b1": ["0x4", "0x0"]})

    def test_full_trace_tracks_all_travellers_without_affecting_noise(self):
        opts = dict(seed=17, physical_p=.0008, logic_p=.0002, p=.01)
        full = run(INTERFERENCE, full=True, **opts)
        sparse = run(INTERFERENCE, trace=True, **opts)
        self.assertEqual(full.output, sparse.output)
        self.assertEqual(full.stats, sparse.stats)
        for q, track in enumerate(full.tracks):
            previous = {}
            for i, visit in enumerate(track):
                plain = sparse.tracks[q][i]
                self.assertNotIn("inputs", plain)
                self.assertEqual(visit["faults"], plain["faults"])
                expected = {f"q{q}"}
                s = visit["station"]
                if 2 <= s <= 4:
                    expected.add(f"H{q}")
                if 5 <= s <= 7:
                    expected.add(f"T{q}")
                if 8 <= s <= 12:
                    expected.update((f"CS.a{q}", f"CS.b{q}"))
                self.assertEqual(visit["inputs"], {k: previous.get(k, CLEAN) for k in expected})
                blocks = [visit, *visit.get("parallel", {}).values()]
                previous = {b["register"]: b["after"] for b in blocks}
