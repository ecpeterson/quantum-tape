"""Audit the resource station and launch into a moving vacancy."""
from importlib.util import find_spec
import json
import os
import unittest
from zipfile import ZipFile

from php.walk_circuit import checks, data_sites, emit_round, logical_sites, step
from php.walk_drive import Drive, Window
from php.walk_source import source


class SourceTests(unittest.TestCase):
    def test_require_odd_distance(self):
        for d in (1, 4, 8, 10):
            with self.assertRaises(ValueError):
                source(d)

    def test_clearance_and_departure(self):
        for d in (3, 5, 7, 9, 11):
            s = source(d)
            pitch = 2*d+2
            drive = Drive(d, slots=7, start=6*pitch, live=range(5))
            def place(q):
                return q[0]+5*pitch, q[1]
            footprint = set(map(place, s.footprint))
            self.assertTrue(footprint <= drive.ids.keys())
            self.assertEqual(len(s.layers), 6*pitch)
            self.assertEqual(sum(bool(layer) for layer in s.layers), 5*d+18)
            self.assertTrue(s.layers[-1])
            self.assertEqual(s.checks.keys(), checks(d).keys())
            held = set()
            for r, f in enumerate(drive.run(Window(rounds=pitch))):
                self.assertTrue(f.active.isdisjoint(footprint))
                for layer in s.layers[6*r:6*r+6]:
                    touched = set()
                    for name, *sites in layer:
                        self.assertFalse(touched.intersection(sites))
                        touched.update(sites)
                        if name == "CZ":
                            (x, y), (u, v) = sites
                            self.assertEqual((abs(x-u), abs(y-v)), (1, 1))
                        else:
                            self.assertEqual(len(sites), 1)
                        if name == "R":
                            self.assertFalse(held.intersection(sites))
                            held.update(sites)
                        else:
                            self.assertTrue(held.issuperset(sites))
                            if name == "M":
                                held.difference_update(sites)
            self.assertEqual(held, data_sites(d))
            self.assertEqual(set(map(place, held)), drive.data(5))
            a, b = drive.run(Window(load=(5,), rounds=2))
            self.assertEqual(a.load, set(map(place, held)))
            self.assertEqual(a.live, b.before)
            a.check(drive.width, drive.height)
            b.check(drive.width, drive.height)

    @unittest.skipUnless(find_spec("stim"), "optional Stim dependency")
    def test_signed_launch(self):
        import stim

        for d in (3, 5, 7, 9, 11):
            # Clearance above makes this causal cone independent of all
            # other slots. Restrict Stim to the sites in this cone.
            s = source(d)
            c = stim.Circuit()
            ids = {q: i for i, q in enumerate(sorted(s.footprint))}
            for layer in s.layers:
                c.append("TICK")
                for op, *sites in layer:
                    c.append(op, [ids[q] for q in sites])
            self.assertEqual(c.num_measurements, s.num_measurements)
            self.assertEqual(c.num_ticks, 6*(2*d+2))
            detector_flows = [
                stim.Flow(output=stim.PauliString("-" if expected else "+"),
                          measurements=records)
                for expected, records in s.detectors
            ]
            self.assertTrue(c.has_all_flows(detector_flows))
            self.assertEqual(c.count_determined_measurements(), len(s.detectors))
            sign = set(s.sign)
            previous = s.checks

            def verify(t):
                def pauli(b, sites):
                    p = stim.PauliString(len(ids))
                    for q in sites:
                        p[ids[q]] = b
                    return p

                flows = [stim.Flow(output=pauli(b, sites), measurements=previous[q])
                         for q, (b, sites) in checks(d, t).items()]
                x, z = (pauli(b, logical_sites(d, b, t)) for b in "XZ")
                flows.append(stim.Flow(output=1j*x*z, measurements=sorted(sign)))
                self.assertTrue(c.has_all_flows(flows))

            verify(0)
            for t in (0, 1):
                g = step(d, t)
                for site in g.reset:
                    ids.setdefault(site, len(ids))
                m = emit_round(c, ids, g)
                previous = {q: [m[u] for u in ms] for q, ms in g.expand.items()}
                for b in "XZ":
                    sign ^= {m[u] for u in g.observable[b]}
                verify(t+1)

    @unittest.skipUnless(os.environ.get("GIDNEY_Y_ZIP") and find_spec("stim"),
                         "optional published circuits.zip")
    def test_rebuild(self):
        from php.walk_source import _PATH, _compile
        from php.walk_y import read_archive

        bundled = json.loads(_PATH.read_text())
        with ZipFile(read_archive(os.environ["GIDNEY_Y_ZIP"])) as archive:
            for d in (3, 5, 7):
                self.assertEqual(json.loads(json.dumps(_compile(archive, d))), bundled[str(d)])
