"""Local per-contact signs compared to the whole-lap NARROW frame."""

import unittest
from collections import defaultdict
from dataclasses import replace
from importlib.util import find_spec


def _stream(schedule, hits, phase, trace=None):
    """Replay just the detector input, with no access to the global sign chart."""
    from php.walk_lake_channel import Channel, meter, wire
    from php.walk_lake_machine import packet

    g = schedule.geom
    ch = Channel(g.d, phase=phase, trace=trace)
    for i, p in enumerate(g.life):
        ch.geo.life.append(replace(p))
        for s in (0, 1):
            ch.geo.faces["birth", i, s] = ch.geo.faces["end", i, s] = 0
    rows = defaultdict(set)
    for v in hits:
        rows[g.time[v]].symmetric_difference_update((g.site[v],))
    opens, closes, reads = defaultdict(list), defaultdict(list), defaultdict(list)
    boundaries = {g.times + ch.cal.drain}
    for c in g.contacts:
        opens[c.start].append(c)
        closes[c.stop + ch.h].append(c)
        boundaries.update((c.start, c.stop, c.stop + ch.h))
    for i, p in enumerate(g.life):
        if p.prep:
            boundaries.add(p.birth)
        if p.read:
            reads[p.end + ch.cal.drain].append(wire(i, int(p.read == "X")))
            boundaries.update((p.end, p.end + ch.cal.drain))

    m = []
    for t in sorted(boundaries):
        ch.ca.schedule.planes.ports = {}
        ch.consume({k: rows[k] for k in range(ch.t, t) if k in rows}, t)
        if t in opens:
            ch.geo.contacts = opens[t]
            ch.change(True)
        if t in closes:
            ch.change(False)
            ch.geo.contacts = []
            masks = [meter(c) for c in closes[t]]
            m.extend(ch.readings(masks)[1])
            ch.clear(masks)
        if t in reads:
            m.extend(ch.readings(reads[t])[1])
            ch.clear(reads[t])

    x, z = {}, {}
    for i, p in enumerate(g.life):
        if p.read:
            continue
        slot = f"F{p.slot}"
        x[slot], z[slot] = ch.readings([wire(i, 0), wire(i, 1)])[1]
    return packet("NARROW", m, x, z), ch


@unittest.skipUnless(
    all(find_spec(k) for k in ("stim", "numpy", "pymatching")), "walking dependencies"
)
class SignedChannelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from php.walk_lake_patient import Calendar

        cls.schedule = Calendar.scaled(7).schedule()

    def compare(self, hits, phase=0, *, motion=False):
        """Compare all fields and moves in small probes, ignoring the two gauges' local labels."""
        from php.walk_lake_overlap import Decoder

        def record(events):
            def trace(event, **data):
                data.pop("mask", None)
                events.append((event, data))

            return trace if motion else None

        g = self.schedule.geom
        events = defaultdict(dict)
        for v in sorted(hits, key=g.site.__getitem__):
            row = events[g.time[v]]
            if v in row:
                del row[v]
            else:
                row[v] = 1
        reference, local = [], []
        ca = Decoder(self.schedule, phase, trace=record(reference))
        ca.run(events)
        out, ch = _stream(self.schedule, hits, phase, record(local))
        self.assertEqual(reference, local)
        for attr in ("reached", "received", "rejected", "seam", "prepared", "read"):
            self.assertEqual(getattr(ch.ca, attr), getattr(ca, attr))
        self.assertEqual(ch.ca.residual(), (0, 0))
        self.assertEqual(out, sum(b << i for i, b in enumerate(ca.output)))
        return out, ch, [d for kind, d in local if kind == "edge"]

    def test_saved_narrow_signed_replay(self):
        from php.walk_lake_examples import examples

        g = self.schedule.geom
        records = {r["id"]: r for r in examples()}
        for key in ("walk", "reject", "wall", "split"):
            with self.subTest(key=key):
                r = records[key]
                hits = [g.vertex(*h) for h in r["hits"]]
                out, ch, _ = self.compare(hits, r["phase"])
                self.assertEqual(out, r["output"])
                self.assertEqual(bool(ch.ca.rejected), r["rejected"])

    def test_live_charge_at_each_change_of_sign_origin(self):
        from php.walk_lake_channel import meter, wire
        from php.walk_lake_patient_causes import vertices

        g = self.schedule.geom
        for c in g.contacts:
            close = c.stop + (c.stop - c.start)
            for t in (c.start - 1, c.start, c.stop - 1, close - 1):
                for u in (1, g.d - 1):
                    with self.subTest(contact=c, tick=t, column=u):
                        hits = vertices(g, [(t, c.a, c.axis, u, 1)])
                        out, ch, _ = self.compare(hits, motion=True)
                        self.assertFalse(ch.ca.rejected)
                        # One unpaired charge on A at the physical join or
                        # delayed close changes the local reference line.
                        # Crossing the physical split alone leaves it alone.
                        b = wire(c.b, c.axis)
                        expected = []
                        if t + 1 == c.start:
                            expected = [(c.start, c.a, c.axis, b ^ meter(c))]
                        if t + 1 == close:
                            expected = [(close, c.a, c.axis, b)]
                        self.assertEqual(ch.changes, expected)
                        if u == g.d - 1 and t != c.start:
                            self.assertEqual(out, 0)

    def test_crossing_transverse_grace_link_pays_zero(self):
        from php.walk_lake_patient_causes import vertices

        g = self.schedule.geom
        c = g.contacts[0]
        t = c.stop + 1
        hits = vertices(g, [(t, c.a, 0, 3, 1), (t, c.b, 0, 3, 2)])
        out, ch, edges = self.compare(hits, motion=True)
        self.assertTrue(
            any(
                e["kind"] == "move" and e["src"][0] != e["dst"][0] and e["k"] > 0
                for e in edges
            )
        )
        self.assertFalse(ch.ca.rejected)
        self.assertEqual(out, 0)
