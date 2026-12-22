"""An ideal station's heralds, open CSS face and continuous acquisition."""

import unittest
from importlib.util import find_spec
from itertools import product

HAVE = all(find_spec(k) for k in ("stim", "numpy", "pymatching"))
if HAVE:
    from php.walk_lake_cultivation_port import experiment
    from php.walk_lake_flyby_gates import apertures


@unittest.skipUnless(HAVE, "walking dependencies")
class CultivationPort(unittest.TestCase):
    def check_output(self, result):
        self.assertTrue(result["released"])
        self.assertFalse(result["exhausted"] or result["rejected"])
        self.assertLess(result["score"]["max_entry_error"], 1e-12)
        for side in ("min", "max"):
            self.assertAlmostEqual(result["score"][side + "_probability"], 1 / 16)

    def test_all_signs_and_both_read_bases(self):
        bases = set()
        for signs, seed in product(range(4), (1, 2, 3, 4)):
            with self.subTest(signs=signs, seed=seed):
                sim, result = experiment(ready=257, rejects=(53, 121), signs=signs, seed=seed)
                self.check_output(result)
                self.assertEqual(sim.steps[0]["packets"][0], [signs, signs])
                self.assertEqual([s["left"] for s in sim.steps], ["PORT"] + ["EMPTY"] * 4)
                self.assertIsNone(sim.prepared)
                self.assertFalse(any(q.startswith(("F", "W")) for q in sim.ch.active))
                bases.add(next(d["value"] for d in sim.decisions if d["kind"] == "BASIS"))
        self.assertEqual(bases, {0, 1})

    def test_station_alignment_and_actual_bell_contact(self):
        for ready, rejects, expected in (
            (0, (), (0, 2080, 3808, 6160, 9184)),
            (257, (53, 121), (384, 2080, 3808, 6160, 9184)),
            (1024, (201,), (1024, 2080, 3808, 6160, 9184)),
            (1025, (111, 298, 432, 900), (1152, 3232, 4928, 7280, 10304)),
            (9500, (), (9600, 11296, 12992, 15344, 18368)),
        ):
            with self.subTest(ready=ready, rejects=rejects):
                sim, r = experiment(ready=ready, rejects=rejects)
                self.check_output(r)
                self.assertEqual(tuple(r[k] for k in ("departure", "joint", "d5", "d4", "terminal_tick")),
                                 expected)
                self.assertEqual(r["heralds"], [dict(t=t, accepted=False) for t in rejects]
                                 + [dict(t=ready, accepted=True)])
                self.assertEqual([s["t"] for s in sim.ch.sources], [r["departure"]])
                self.assertEqual(r["departure"] % 128, 0)
                f0, = [life for life in sim.ch.geo.life if life.slot == "F0"]
                self.assertEqual(f0.birth, r["departure"])
                port, = apertures(dict(sim.record(), timers=sim.ch.cal.timers,
                                       d=sim.d, terminal=r["terminal_tick"]))
                self.assertEqual(port["join"], r["joint"])
                self.assertEqual(port["guard"], r["joint"] + 16 + 328)

    def test_memory_continues_through_rejection_and_alignment_wait(self):
        # The first fault lands one round before a rejected herald, the
        # second one round before F0 departs. Both reach the WAIT packet.
        faults = [(52, "D0", (2, 2), "Z"), (383, "D1", (2, 6), "X")]
        sim, r = experiment(ready=257, rejects=(53, 121), signs=3, idle_faults=faults)
        self.check_output(r)
        self.assertEqual(r["faults"], 2)
        self.assertTrue(sim.ch.hits)
        self.assertEqual(sim.steps[0]["packets"], [[3, 3], [34, 34]])
        self.assertEqual(r["requests"][0]["data"][1] & 34, 34)
        self.assertFalse(sim.ch.idle_faults)

    def test_measured_face_is_needed(self):
        # A single escape signature in the pinned circuit. The same
        # hidden Z without its first comparison corrupts the T operation.
        sim, r = experiment(ready=128, source_error=2, source_face=((0, 2),))
        self.check_output(r)
        self.assertEqual(r["hits"], 1)
        self.assertEqual(sim.steps[0]["packets"][0], [2, 2])
        sim, r = experiment(ready=128, source_error=2)
        self.assertEqual(sim.steps[0]["packets"][0], [2, 0])
        self.assertGreater(r["score"]["max_entry_error"], 0.1)

    def test_first_lap_per_attempt_calendar(self):
        # Cycle through all relative phases of the port and block padding.
        for n in range(1, 65):
            _, result = experiment(ready=128 * n)
            j = 2080 + 1152 * (n // 9)
            self.assertEqual(result["joint"], j)
            self.assertEqual(result["terminal_tick"], ((j + 1656 + 111) // 112) * 112 + 5376)

    def test_undeclared_source_error_stays_hidden(self):
        for error in (1, 2, 3):
            with self.subTest(error=error):
                sim, r = experiment(ready=257, signs=1, source_error=error)
                self.assertTrue(r["released"])
                self.assertEqual(sim.steps[0]["packets"][0], [1 ^ error, 1])
                self.assertGreater(r["score"]["max_entry_error"], 0.1)

    def test_no_ghost_birth_when_exhausted(self):
        sim, result = experiment(ready=None, rejects=(13, 49, 275))
        self.assertTrue(result["exhausted"])
        self.assertFalse(result["released"] or result["rejected"])
        self.assertEqual(result["terminal_tick"], 275)
        self.assertFalse(sim.ch.sources or sim.ch.links or sim.steps)
        for k in ("departure", "joint", "d5", "d4", "score"):
            self.assertIsNone(result[k])

    def test_invalid_heralds(self):
        for opts in (dict(ready=None), dict(ready=-1), dict(ready=True), dict(ready=0, signs=4),
                     dict(ready=2, rejects=(1, 1)), dict(ready=2, rejects=(3,)),
                     dict(ready=None, rejects=(1,), signs=2)):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                experiment(**opts)
