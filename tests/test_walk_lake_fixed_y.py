"""Local D2 basis change, fixed lab cuts and continuous supply."""
from dataclasses import replace
from importlib.util import find_spec
from itertools import product
import unittest

from php.walk_lake_program import Clifford, When, compile_h, compile_parity_t

HAVE = all(find_spec(m) for m in ("numpy", "stim", "pymatching"))
if HAVE:
    import stim

    from php.walk_lake_machine import (
        LOCAL_H, columns, hadamard_byproduct, local_h_byproduct, packet,
    )
    from php.walk_lake_pipeline import Pipeline, Schedule, benchmark, branch_error, unpack


def _physical_h(sim):
    """Reconstruct H in the observed meter order, independent of the compiler."""
    slots = ("D0", "D1", "D2", "D3", "D4", "V2")
    step, = (s for s in sim.steps if s["right"] == LOCAL_H)
    start, stop = step["start"], step["stop"]
    c = sim.ch
    events = []
    launches = {s["i"]: s["kind"] for s in c.sources}
    for i, life in enumerate(c.geo.life):
        if life.slot not in slots:
            continue
        q = (slots.index(life.slot),)
        if start <= life.birth < stop:
            events.append((life.birth, q, "R" + (life.prep or launches[i])))
        if life.end is not None and start < life.end <= stop:
            events.append((life.end, q, "M" + life.read))
    for link in c.links:
        if start <= link.start < stop:
            pair = tuple(slots.index(c.geo.life[q].slot) for q in (link.a, link.b))
            events.append((link.stop, pair, "M" + 2*"ZX"[link.axis]))
    circuit = stim.Circuit()
    for _, qs, op in sorted(events):
        circuit.append(op, qs)
    return circuit


@unittest.skipUnless(HAVE, "walking dependencies")
class FixedYTests(unittest.TestCase):
    def test_checked_scratch_contract(self):
        plan = Schedule(fixed_y=True)
        ops = benchmark()
        wire = plan.pack(ops)
        self.assertEqual(len(wire), 31)
        self.assertEqual(wire[:2], bytes([0xB8, 0xF5]))
        self.assertEqual(unpack(wire), (plan, ops))
        self.assertEqual(wire[2:-4], Schedule().pack(ops)[2:-4])
        for kwargs in ({"receiver": "D5"}, {"fuse": False}, {"fixed_y": 1}):
            with self.assertRaises(ValueError):
                replace(plan, **kwargs)
        t = benchmark("single")
        for invalid in (
            (compile_h(2), *t), (*t, compile_h(1)), (*t, Clifford((("CX", 0, 1),))),
            t[:3], (*t[:3], When(2, "Z", 1, True)), (*t, *t[:1]),
            compile_parity_t(supply="cultivated", direct=False),
        ):
            with self.assertRaises(ValueError):
                plan.pack(invalid)
        # The old profile still routes H on arbitrary live inputs.
        self.assertEqual(unpack(Schedule().pack([compile_h(2)]))[1], (compile_h(2),))

    def test_signed_meters_and_reset(self):
        sim = Pipeline(seed=1, p=3e-5)
        sim.execute_sequence(Schedule(fixed_y=True).pack(benchmark()), strikes=(5,))
        circuit = _physical_h(sim)
        self.assertEqual(circuit.num_measurements, 8)
        for flow in (
            "___Z__ -> rec[0]", "____Z_ -> rec[1]",
            "__X___ -> -__Z___ xor rec[2] xor rec[3] xor rec[4] xor rec[5]",
            "__Z___ -> -__X___ xor rec[4] xor rec[5] xor rec[6] xor rec[7]",
            "1 -> ___Z__", "1 -> ____Z__", "X_____ -> X_____", "_Z____ -> _Z____",
        ):
            self.assertTrue(circuit.has_flow(stim.Flow(flow)), flow)
        self.assertEqual(columns(LOCAL_H)[0], (0, 0, 4, 4, 132, 132, 128, 128))
        for meters in product(range(2), repeat=6):
            # Relabel the independently projector-tested H4 by two slots.
            value = hadamard_byproduct(meters) >> 2
            self.assertEqual(local_h_byproduct(meters), value)
            for scratch in product(range(2), repeat=2):
                self.assertEqual(packet(LOCAL_H, (*scratch, *meters), {}, {}), value ^ 132)
        with self.assertRaises(ValueError):
            local_h_byproduct([0]*8)

    def test_all_offsets_one_fixed_origin(self):
        for phase in range(9):
            plan = Schedule(data_phase=phase, fixed_y=True, prefetch=phase % 2 == 1)
            sim = Pipeline(p=0, seed=1)
            r = sim.execute_sequence(plan.pack(benchmark()), strikes=(5,))
            self.assertTrue(r["released"])
            self.assertLess(branch_error(sim, "tht"), 1e-12)
            self.assertEqual(sim.deliveries[-1]["early"], plan.prefetch)
            launches = [s for s in sim.ch.sources if s["kind"] == "Y"]
            slots = [sim.ch.geo.life[o["i"]].slot for o in launches]
            self.assertEqual(slots, ["D3", "V2", "D3"])
            self.assertTrue(sim.ch.readers)
            for shot in launches + sim.ch.readers:
                slot = sim.ch.geo.life[shot["i"]].slot
                self.assertEqual((shot["t"] + 16 * (int(slot[1]) + phase)) % 144, 112)
                self.assertEqual(shot["rounds"], 16)
            for delivery in sim.deliveries:
                basis, = [m for m in sim.decisions if m["kind"] == "BASIS"
                          and delivery["demand"] <= m["t"] < delivery["stop"]]
                self.assertEqual(basis["t"] - delivery["aperture"], 1656)

    def test_noisy_retry_and_fixed_throughput(self):
        for seed in (1, 1023):
            for name, index, end in (("tht", 5, 14224), ("train", 4, 14224),
                                     ("single", 0, 3808), ("pair", 4, 7280)):
                sim = Pipeline(seed=seed, p=3e-5)
                r = sim.execute_sequence(Schedule(fixed_y=True).pack(benchmark(name)), strikes=(index,))
                self.assertTrue(r["released"])
                self.assertEqual((r["terminal_tick"], r["residual"]), (end, 0))
                self.assertLess(branch_error(sim, name), 1e-12)
                self.assertTrue(r["faults"])
                if name == "tht":
                    step, = (s for s in sim.steps if s["right"] == LOCAL_H)
                    self.assertEqual((step["start"], step["stop"]), (3808, 10080))
                    self.assertEqual([a["accepted"] for a in sim.attempts], [True, False, True])
                    self.assertEqual([a["stop"] for a in sim.attempts], [128, 9216, 9344])
                    self.assertEqual(sim.deliveries[1]["held"], 736)

    def test_terminal_and_consecutive_h(self):
        t = benchmark("single")
        h = compile_h(2)
        sim = Pipeline(seed=1, p=3e-5)
        r = sim.execute_sequence(Schedule(fixed_y=True).pack((*t, h, h)))
        self.assertTrue(r["released"])
        self.assertEqual(r["residual"], 0)
        self.assertLess(branch_error(sim, "single"), 1e-12)
        self.assertEqual(len([d for d in sim.decisions if d["kind"] == "H"]), 2)
        self.assertEqual(sim.ch.t - r["terminal_tick"], 657)
        self.assertEqual(set(sim.ch.active), {"D0", "D1", "D2", "D3", "D4"})

    def test_unreported_y_sign_is_not_forgiven(self):
        for leg, mask in enumerate((4, 132, 128)):
            sim = Pipeline(seed=1, p=0)
            source, visits = sim.ch.source, []

            def altered(slot, kind, shot):
                if kind == "Y":
                    if len(visits) == leg:
                        shot = replace(shot, raw_z=shot.raw_z ^ 1)
                    visits.append(slot)
                source(slot, kind, shot)

            sim.ch.source = altered
            r = sim.execute_sequence(Schedule(fixed_y=True).pack((*benchmark("single"), compile_h(2))))
            self.assertTrue(r["released"])
            self.assertEqual(r["residual"], mask)
            self.assertEqual(r["terminal_tick"], 10080)
