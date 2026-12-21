"""Signed walking-to-Y join and the noise reaching the two CSS planes."""

import unittest
from importlib.util import find_spec
from itertools import product

HAVE = all(find_spec(k) for k in ("stim", "numpy", "pymatching"))
if HAVE:
    import numpy as np
    import stim

    from php.walk_circuit import checks, data_sites, emit_round, step
    from php.walk_lake_channel import Channel, parity, site, wire
    from php.walk_lake_patient import Calendar
    from php.walk_lake_rect import Sampler, _plan
    from php.walk_lake_source_certificate import decode_checked
    from php.walk_lake_sources import _circuit, _matching, rounds
    from php.walk_lake_y_read import readout
    from php.walk_source import source
    from php.walk_y import _operators


def _arrive(reader):
    """End one northeast walking step at the origin of the fixed station."""
    d = reader.d
    g = step(d, 1, offset=-2)
    ids = dict(reader.ids)
    for q in sorted(data_sites(d, 1, offset=-2) | g.reset.keys()):
        ids.setdefault(q, len(ids))
    stabilizers, y = _operators(d, 1, {(x + 2, v): i for (x, v), i in ids.items()})
    circuit = stim.Circuit()
    record = emit_round(circuit, ids, g)
    checks = {q: [record[v] for v in vs] for q, vs in g.expand.items()}
    frame = [record[v] for v in g.observable["X"] ^ g.observable["Z"]]
    return circuit, stabilizers, y, checks, frame


@unittest.skipUnless(HAVE, "walking dependencies")
class YReadTests(unittest.TestCase):
    def test_read_clearance_and_guard(self):
        """Park D4 after the two ZZ joins and retire D3 at the even cut."""
        for d in range(7, 20, 2):
            with self.subTest(d=d):
                cal = Calendar.scaled(d)
                pitch, ring = rounds(d, "Y"), cal.revolution
                # Two join/split pairs take 4H. The last walk before
                # destructive MX3 adds H. Translate to D4's position there.
                cut = 5 * cal.slot
                self.assertEqual(cut % 2, 0)
                parked = {(x % ring, y) for x, y in source(d).footprint}
                memory = [data_sites(d, k) | step(d, k).reset.keys() for k in range(2)]
                conflicts = set()
                for row, i in product("FWDV", range(7)):
                    top = ("FWDV".index(row) - 2) * pitch
                    for dt in range(pitch):
                        left = dt - dt % 2 + (i - 4) * pitch
                        if any(
                            ((left + x) % ring, top + y) in parked
                            for x, y in memory[dt % 2]
                        ):
                            conflicts.add(f"{row}{i}")
                            break
                self.assertEqual(conflicts, {"D3", "D4"})
                # At E-1 D3's northeast step measures every outgoing data
                # site in X. Nothing in this last layer needs the station.
                last = _plan(d, "single", 1, None, "X", False, False)
                mx = {
                    ((x - pitch - 1) % ring, y + 1)
                    for k, op, sites in last.locations
                    if k == 5 and op == "MX"
                    for x, y in sites
                }
                self.assertTrue(data_sites(d, offset=-pitch, circumference=ring) <= mx)
                self.assertTrue(parked.isdisjoint(mx))
                # If D3 kept walking there would even be a simultaneous
                # gate conflict in the fourth CX layer of the third round.
                # The reader starts by reversing ceil(d/2) stationary rounds.
                self.assertIn(((0, 2), (-1, 1)), step(d, 2, offset=-pitch).cx[-1])
                self.assertIn(((0, 2), (1, 3)), step(d, stationary=True).cx[0])
                # Pause the isolated D4 decoder at E until the terminal
                # comparison arrives. Budget B for the drain after that
                # input. Matching time would have to fit the leftover slack.
                self.assertLess(pitch + cal.drain, cal.slot)

        # Also check the actual compiled inverse at the experimental distance.
        reader = readout(7)
        tick, gates = -1, set()
        for op in reader.body:
            if op.name == "TICK":
                tick += 1
            elif tick == 2 * 6 + 4 and op.name == "CX":
                ids = [t.value for t in op.targets_copy()]
                gates.update(zip(ids[::2], ids[1::2], strict=True))
        self.assertIn((reader.ids[0, 2], reader.ids[1, 3]), gates)

    def test_clean_arrival_without_probes(self):
        for d in (3, 5, 7, 9):
            with self.subTest(d=d):
                reader = readout(d)
                self.assertEqual(reader.body.num_ticks, 6 * rounds(d, "Y"))
                walk, stabilizers, y, checks, frame = _arrive(reader)
                n = walk.num_measurements
                program = walk + reader.body
                logical = frame + [n + i for i in reader.sign]
                self.assertTrue(
                    program.has_flow(stim.Flow(input=y, measurements=logical))
                )
                for sign in (1, -1):
                    prep = stim.Tableau.from_stabilizers(
                        [*stabilizers.values(), sign * y], allow_underconstrained=True
                    )
                    c = prep.to_circuit() + program
                    self.assertFalse(any(op.name == "MPP" for op in c))
                    for row in c.compile_sampler(seed=123).sample(8):
                        previous = {
                            q: int(row[js].sum()) % 2 for q, js in checks.items()
                        }
                        result, residual = reader.decode(row[n:], previous, 0)
                        self.assertFalse(residual)
                        self.assertEqual(
                            result ^ (int(row[frame].sum()) % 2), sign == -1
                        )

    def test_reversed_noise_matches_forward_graph(self):
        """All internal, port and logical labels, including occupied idles."""
        for d in (3, 5, 7, 9):
            with self.subTest(d=d):
                reader = readout(d)
                forward, ports = _circuit(d, "Y", 0.001, 0.0001, 0)
                self.assertEqual(ports, tuple(reader.checks))
                reference = forward.detector_error_model()
                inverse = reader.scoring_circuit(0.001).detector_error_model()
                self.assertTrue(inverse.approx_equals(reference, atol=1e-12))
                # Replace the artificial input probes by a clean walk.
                c, _, y, checks, frame = _arrive(reader)
                n = c.num_measurements
                c += reader.noisy(0.001)

                def rec(before, after, offset=n, end=c.num_measurements):
                    indices = [*before, *(offset + i for i in after)]
                    return [stim.target_rec(i - end) for i in indices]

                for row in reader.detectors:
                    c.append("DETECTOR", rec([], row))
                for q, row in reader.checks.items():
                    c.append("DETECTOR", rec(checks[q], row))
                c.append("OBSERVABLE_INCLUDE", rec(frame, reader.sign), 1)
                initial = stim.Circuit()
                initial.append(
                    "OBSERVABLE_INCLUDE",
                    [stim.target_pauli(i, b) for i, b in enumerate(y) if b],
                    1,
                )
                joined = (initial + c).detector_error_model()
                self.assertTrue(inverse.approx_equals(joined, atol=1e-12))

    def test_single_reader_faults_and_terminal_drain(self):
        d = 7
        reader = readout(d)
        c = reader.scoring_circuit(0.001)
        model = c.detector_error_model()
        events = np.zeros((model.num_errors, c.num_detectors), np.uint8)
        flips = np.zeros((model.num_errors, 2), np.uint8)
        for i, term in enumerate(t for t in model if t.type == "error"):
            for target in term.targets_copy():
                field = events if target.is_relative_detector_id() else flips
                field[i, target.val] ^= 1
        n = len(reader.detectors)
        predictions = decode_checked(_matching(d, "Y", 0.001, 0.0001), events[:, :n])
        # Deduplicate only after checked matching, preserving both sign bits.
        residual = np.hstack((flips, events[:, n:])) ^ predictions
        unique = np.unique(residual, axis=0)
        self.assertGreater(len(unique), 1)
        for phase in range(Channel(d).ca.schedule.period):
            for row in unique:
                channel = Channel(d, phase=phase)
                i = channel.prep("D4")
                channel.span(10)
                channel.pending = {
                    site(d, i, None, u // 2, v // 2)
                    for j, (u, v) in enumerate(reader.checks)
                    if row[2 + j]
                }
                channel.finish()
                self.assertFalse(channel.ca.rejected)
                mask = wire(i, 0) | wire(i, 1)
                self.assertEqual(parity(channel.ca.word, mask), row[0] ^ row[1])

    def test_live_final_walking_faults(self):
        """Every last-layer data Pauli, both reader slots and every CA phase."""
        d = 7
        sites = [
            qs[0]
            for layer, op, qs in _plan(
                d, "single", 1, None, None, False, False
            ).locations
            if layer == 5 and op == "I"
        ]
        self.assertEqual(len(sites), d * d)
        seen = set()
        for slot, phase, q, pauli in product(
            ("D0", "D4"), range(Channel(d).ca.schedule.period), sites, "XYZ"
        ):
            c = Channel(d, phase=phase)
            for i in range(5):
                c.prep(f"D{i}")
            i = c.active[slot]
            c.add_idle_fault(c.h - 1, slot, q, pauli)
            c.span(c.h, read={"D3": "X"} if slot == "D4" else {})
            expansion = set(c.pending)
            mask = c.read_y(slot, seed=1)
            self.assertEqual(mask, wire(i, 0) | wire(i, 1))
            self.assertEqual(c.pending, expansion)
            self.assertNotIn(slot, c.active)
            self.assertEqual((c.geo.life[i].read, c.geo.life[i].end), ("Y", c.h))
            c.span(c.h)
            self.assertFalse(c.ca.rejected)
            self.assertFalse(any(map(any, c.ca.fields)))
            self.assertEqual({(c.h, *v) for v in expansion}, set(c.hits))
            (truth,), (decoded,) = c.readings([mask])
            self.assertEqual(truth, decoded, (slot, phase, q, pauli))
            seen.add((c.truth & mask) >> (3 * i))
            c.prep(slot, "Z")
        self.assertEqual(seen, {0, 1, 2, 3})

    def test_noisy_reader_record_and_last_comparison(self):
        """The same fault signs must work on random records and on live pins."""
        d, p = 7, 0.001
        reader = readout(d)
        walk, stabilizers, y, prior, frame = _arrive(reader)
        prep = stim.Tableau.from_stabilizers(
            [*stabilizers.values(), -y], allow_underconstrained=True
        )
        clean = prep.to_circuit() + walk + reader.body
        sampler = clean.compile_sampler(seed=7)
        touched = set()
        for seed, record in enumerate(sampler.sample(256)):
            shot = reader.sample(p, seed)
            previous = {q: int(record[js].sum()) % 2 for q, js in prior.items()}
            raw = record[walk.num_measurements :] ^ reader.flips(p, seed)
            sign, hits = reader.decode(raw, previous, p)
            self.assertEqual(sign ^ (int(record[frame].sum()) % 2), 1 ^ shot.z)
            self.assertEqual(hits, shot.checks)
            # Keep the rest of the machine quiet except for a directed
            # final-layer error. Force a cancellation on the input face.
            c = Channel(d, p=p, sampler=Sampler(d, 0, seed=2))
            for i in range(5):
                c.prep(f"D{i}")
            i = c.active["D4"]
            if shot.checks:
                basis, support = checks(d)[shot.checks[0]]
                x, y0 = min(support)
                c.add_idle_fault(
                    c.h - 1, "D4", (x + 1, y0 - 1), "Z" if basis == "X" else "X"
                )
                touched.add("port")
            if shot.correct_z:
                touched.add("sign")
            c.span(c.h, read={"D3": "X"})
            before = c.pending.copy()
            truth, estimate = c.truth, c.ca.word
            pins = []
            c.pin_tap = lambda t, slot, old, new, pins=pins: pins.append(
                (t, slot, tuple(old), tuple(new))
            )
            mask = c.read_y("D4", seed)
            centers = tuple((x // 2, y // 2) for x, y in shot.checks)
            self.assertEqual(pins, [(c.h, "D4", centers, ())])
            incoming = {site(d, i, None, x, y) for x, y in centers}
            if incoming:
                self.assertTrue(before & incoming)
            self.assertEqual(c.pending, before ^ incoming)
            self.assertEqual(c.truth ^ truth, shot.raw_z * wire(i, 1))
            self.assertEqual(c.ca.word ^ estimate, shot.correct_z * wire(i, 1))
            self.assertEqual(c.readers[0]["internal"], shot.internal)
            c.span(c.h)
            self.assertEqual(set(c.hits), {(c.h, *q) for q in before ^ incoming})
            c.clear([mask])
            self.assertEqual((c.truth | c.ca.word) & mask, 0)
            if seed >= 15 and len(touched) == 2:
                break
        self.assertEqual(touched, {"port", "sign"})

    def test_reader_runway_runtime_guards(self):
        for slot, upstream in (("D0", "D6"), ("D4", "D3")):
            c = Channel()
            c.prep(slot)
            c.prep(upstream)
            with self.assertRaisesRegex(ValueError, "occupied upstream"):
                c.read_y(slot, seed=1)
            with self.assertRaisesRegex(ValueError, "use read_y"):
                c.span(c.h, read={slot: "Y"})
            c.span(1)
            with self.assertRaisesRegex(ValueError, "even"):
                c.read_y(slot, seed=1)
            c.span(c.h - 1, read={upstream: "X"})
            c.read_y(slot, seed=1)
            c.span(c.readers[-1]["rounds"] - 1)
            for q in (slot, upstream):
                with self.assertRaisesRegex(ValueError, "reserved"):
                    c.prep(q)
            c.span(1)
            c.prep(slot)
            c.prep(upstream)
