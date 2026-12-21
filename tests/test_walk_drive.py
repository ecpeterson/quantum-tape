"""Audit local masks independently against the signed circuit generators."""
from importlib.util import find_spec
import unittest

from php.walk_circuit import data_sites, logical_sites, step
from php.walk_drive import Drive, Window


class DriveTests(unittest.TestCase):
    def test_repeated_laps_and_bridge_lifetimes(self):
        drive = Drive(5, slots=7, start=17)
        self.assertEqual(len(drive.ids), drive.width*drive.height//2)
        self.assertTrue(all(drive.ids[x, y] == y*(drive.width//2)+x//2 for x, y in drive.ids))
        sequence = [
            Window(rounds=1),
            Window(prep={i: "Z" for i in range(14)}),
            Window(joins=((6, 0), (13, 7), (5, 12), (1, 2), (10, 11)), rounds=1),
            Window(joins=tuple((i, i+7) for i in range(7))),
            Window(joins=((6, 0), (13, 7)), read={0: "X", 13: "Z"}),
            Window(load=(0, 13), joins=((0, 7), (6, 13)), rounds=4),
            Window(read={i: "X" for i in range(14)}),
        ]
        for _ in range(4):
            for w in sequence:
                held = drive.physical
                start = drive.t
                for k, frame in enumerate(drive.run(w)):
                    with self.subTest(t=frame.t):
                        self.assertEqual(frame.t, start+k)
                        self.assertEqual(frame.before, held)
                        frame.check(drive.width, drive.height)
                        self.assertEqual(frame.load, frozenset(
                            q for i in w.load for q in drive.data(i, start)) if k == 0 else set())
                        bridge = len(w.joins)*drive.d if k+1 < (w.rounds or drive.d) else 0
                        self.assertEqual(len(frame.live), len(drive.live)*drive.d**2 + bridge)
                        held = frame.live
                self.assertEqual(held, frozenset(q for i in drive.live for q in drive.data(i)))
            self.assertFalse(drive.live)
        self.assertGreater(drive.t, drive.width)

    def test_rectangles(self):
        # Compare both orientations with a full rectangle before and after
        # splitting it into the two independently selected drive masks.
        for d in (3, 5, 7):
            for phase in (0, 1):
                for vertical in (True, False):
                    drive = Drive(d, slots=4, start=phase)
                    a, b = (3, 7) if vertical else (7, 4)
                    h, w = (2*d+1, d) if vertical else (d, 2*d+1)
                    basis = "Z" if vertical else "X"

                    def point(q):
                        return ((q[0]+3*drive.pitch) % drive.width,
                                q[1] + (0 if vertical else drive.pitch))

                    def bridge(t):
                        return (set(map(point, data_sites(h, t, width=w)))
                                - drive.data(a, t) - drive.data(b, t))

                    window = Window(((a, b),), prep={a: "X", b: "Z"}, read={a: "Z", b: "X"})
                    for k, f in enumerate(drive.run(window)):
                        g = step(h, f.t, width=w)
                        init = {point(q): v for q, v in g.reset.items()}
                        read = {point(q): v for q, v in g.measure.items()}
                        if not k:
                            init.update(dict.fromkeys(bridge(f.t), basis))
                            for i, v in window.prep.items():
                                init.update(dict.fromkeys(drive.data(i, f.t), v))
                        if k == d-1:
                            read.update(dict.fromkeys(bridge(f.t+1), basis))
                            for i, v in window.read.items():
                                read.update(dict.fromkeys(drive.data(i, f.t+1), v))
                        self.assertEqual(init, f.step.reset)
                        self.assertEqual(read, f.step.measure)
                        for layer, actual in zip(g.cx, f.step.cx):
                            self.assertCountEqual(actual, [(point(u), point(v)) for u, v in layer])
                        f.check(drive.width, drive.height)

    def test_invalid(self):
        for w in (Window(prep={0: "X"}), Window(read={2: "Z"}), Window(load=(0,)),
                  Window(joins=((0, 1), (1, 2))), Window(joins=((1, 0),)),
                  Window(joins=((0, 2),)), Window(joins=((0, 5),)),
                  Window(prep={1: "X"}, load=(1,)), Window(load=(-1,)),
                  Window(prep={2: "I"}), Window(read={0: "T"}), Window(rounds=0)):
            with self.subTest(w=w), self.assertRaises(ValueError):
                list(Drive(3, live=(0, 1)).run(w))
        drive = Drive(3, live=(0, 1))
        ongoing = drive.run(Window(((0, 1),)))
        next(ongoing)
        with self.assertRaises(ValueError):
            list(drive.run(Window()))
        list(ongoing)
        self.assertEqual(len(list(drive.run(Window(rounds=1)))), 1)

    def test_stationary_seed_to_walking_slot(self):
        for d in (3, 5, 7):
            p = 2*d+2
            drive = Drive(d, slots=7, start=7*p, live=range(5))
            origin = 5*p+d+1
            socket = data_sites(d, offset=origin)
            fixed = step(d, offset=origin, stationary=True)
            prepare = {q: "X" if q[1] == 1 else "Z" for q in socket}
            prepare[origin+1, 1] = "T"
            for k, f in enumerate(drive.run(Window(park=5, rounds=d+1))):
                f.check(drive.width, drive.height)
                self.assertEqual(f.roles, "IIIIIP........")
                self.assertFalse(f.load)
                self.assertEqual(f.live, socket.union(*(drive.data(i) for i in range(5))))
                # Compare all four couplings plus entry and exit to
                # five independent walks and a fixed square.
                parts = [step(d, f.t, offset=i*p, circumference=drive.width)
                         for i in range(5)] + [fixed]
                init = {q: v for g in parts for q, v in g.reset.items()}
                if not k:
                    init.update(prepare)
                self.assertEqual(f.step.reset, init)
                self.assertEqual(f.step.measure, {q: v for g in parts for q, v in g.measure.items()})
                for j, layer in enumerate(f.step.cx):
                    self.assertCountEqual(layer, [pair for g in parts for pair in g.cx[j]])
            self.assertEqual(drive.data(5), socket)
            self.assertEqual(drive.live, set(range(6)))
            last = drive.physical
            for f in drive.run(Window(((4, 5),), read={5: "X"})):
                self.assertEqual(f.before, last)
                f.check(drive.width, drive.height)
                last = f.live
            self.assertEqual(drive.live, set(range(5)))
            self.assertEqual(drive.physical, set().union(*(drive.data(i) for i in range(5))))

    def test_invalid_park(self):
        for t, duration, live in ((1, 4, ()), (0, 3, ()), (0, 4, (5,)), (0, 4, (6,))):
            drive = Drive(3, 7, start=t, live=live)
            with self.assertRaises(ValueError):
                list(drive.run(Window(park=5, rounds=duration)))
            self.assertEqual(drive.t, t)
            self.assertEqual(drive.live, set(live))

    @unittest.skipUnless(find_spec("stim"), "optional Stim dependency")
    def test_raw_injection_isometry(self):
        import stim
        from php.walk_circuit import emit_round

        for d in (3, 5):
            for phase, raw in enumerate(("T", "Y")):
                drive = Drive(d, slots=7, start=phase+3)
                offset = 6*drive.pitch
                corner = ((drive.t+offset+1) % drive.width, drive.t%2+1)
                circuit = stim.Circuit()
                signs = {"X": set(), "Z": set()}
                for k, f in enumerate(drive.run(Window(prep={6: raw}))):
                    if not k:
                        self.assertEqual(f.step.reset[corner], raw)
                    self.assertEqual(list(f.step.reset.values()).count(raw), int(k == 0))
                    # Omit the special reset on purpose to leave an open
                    # input. Check that an arbitrary qubit survives intact.
                    m = emit_round(circuit, drive.ids, f.step)
                    g = step(d, f.t, offset=offset, circumference=drive.width)
                    for b in "XZ":
                        signs[b] ^= {m[q] for q in g.observable[b]}
                for b in "XZ":
                    entry = stim.PauliString(len(drive.ids))
                    entry[drive.ids[corner]] = b
                    out = stim.PauliString(len(drive.ids))
                    for q in logical_sites(d, b, drive.t, offset=offset, circumference=drive.width):
                        out[drive.ids[q]] = b
                    self.assertTrue(circuit.has_flow(stim.Flow(
                        input=entry, output=out, measurements=sorted(signs[b]))))

    @unittest.skipUnless(find_spec("stim"), "optional Stim dependency")
    def test_signed_tiles(self):
        from php.walk_tile import tile

        for d in (3, 5):
            for kind in ("CX", "XC", "SWAP"):
                for phase in (0, 1):
                    a, b, u, v = 5, 0, 11, 6
                    drive = Drive(d, start=phase, live=(a, b))
                    if kind == "SWAP":
                        windows = [
                            Window(((a, u),), {u: "Z"}, {a: "Z"}),
                            Window(((a, b), (u, v)), {a: "X", v: "X"}, {b: "X", u: "X"}),
                            Window(((b, v),), {b: "Z"}, {v: "Z"}),
                        ]
                    else:
                        i, j = (b, v) if kind == "CX" else (a, u)
                        windows = [
                            Window(((i, j),), {j: "Z"}),
                            Window(((a, b),), read={i: "X"}),
                            Window(((i, j),), {i: "Z"}, {j: "Z"}),
                        ]
                    compiled = tile(d, kind, phase=phase, before=0, after=0,
                                    offset=a*drive.pitch, circumference=drive.width)
                    by_tick = []
                    coords = compiled.circuit.get_final_qubit_coordinates()
                    for op in compiled.circuit:
                        if op.name == "TICK":
                            by_tick.append([])
                        elif op.name in ("M", "MX", "R", "RX", "CX"):
                            qs = [tuple(coords[q.value]) for q in op.targets_copy()]
                            arity = 2 if op.name == "CX" else 1
                            by_tick[-1].extend((op.name, *qs[j:j+arity]) for j in range(0, len(qs), arity))
                    clock = iter(by_tick)
                    for w in windows:
                        for f in drive.run(w):
                            g = f.step
                            self.assertCountEqual(next(clock), [
                                ("RX" if b == "X" else "R", q) for q, b in g.reset.items()])
                            for pairs in g.cx:
                                self.assertCountEqual(next(clock), [("CX", *pair) for pair in pairs])
                            self.assertCountEqual(next(clock), [
                                ("MX" if b == "X" else "M", q) for q, b in g.measure.items()])
                    self.assertIsNone(next(clock, None))
                    self.assertEqual(drive.live, {a, b})
