"""Minimized receiver rejections from the forward timing trials at p=3e-5.

Replay the same physical gate faults. Equal random seeds alone give
different faults as the two factory tapes change their timing.
"""

import unittest
from importlib.util import find_spec
from itertools import combinations, product

HAVE = all(find_spec(k) for k in ("stim", "numpy", "pymatching"))
if HAVE:
    from php.walk_lake_channel import Channel
    from php.walk_lake_flyby import _FlybyRun
    from php.walk_lake_gallery import compile_examples
    from php.walk_lake_rect import _plan


# D0 in handoff(seed=15, timing="short"). Absolute comparison, layer,
# operation, ordered sites in incoming coordinates, and Pauli.
FAULTS = (
    (28926, 2, "CX", ((12, 10), (13, 9)), "XY"),
    (28930, 2, "CX", ((7, 9), (8, 8)), "YI"),
    (28930, 4, "CX", ((12, 12), (11, 11)), "YZ"),
)

# Two earlier seed-7 retry trials. Retain the local ZZ interval and
# incoming coordinates for each. All three faults occur while joined.
# W2/W3 when only the launch reservation was shortened to one pitch.
LAUNCH = (
    (93655, 5, "MX", ((15, 11),), "Z"),
    (93655, 5, "MX", ((17, 13),), "Z"),
    (93659, 0, "I", ((15, 9),), "Y"),
)
# W3/W4 when the data CX04 ran alongside the first factory route.
EARLY_CX = (
    (339944, 3, "CX", ((22, 12), (21, 13)), "IY"),
    (339948, 2, "CX", ((21, 11), (22, 10)), "ZX"),
    (339953, 3, "CX", ((19, 7), (18, 6)), "ZI"),
)


class _FixedFaults:
    def __init__(self, d, faults):
        # Lift relative to the high corner of the first patch in the plan.
        delta = 2 * (d - 7)
        self.d = d
        self.expected = [
            (t, layer, op, tuple((x + delta, y + delta) for x, y in sites), pauli)
            for t, layer, op, sites, pauli in faults
        ]
        self.applied = []
        self.events = []

    def batch(self, start, n, shape, **opts):
        # D0 is sampled first in a full run. The isolated pair has only
        # one rectangle. Check the actual patch again in fault_tap.
        for t, layer, op, sites, pauli in self.expected[len(self.applied):]:
            if start <= t < start + n:
                plan = _plan(self.d, shape, t % 2, None, None, False, False)
                loc = layer, op, sites
                if loc not in plan.locations:
                    raise AssertionError(loc)
                yield t, plan.fault(loc, pauli)

    def bind(self, ch, slot="D0", joined=False):
        def applied(t, i, contact, fault):
            if ch.geo.life[i].slot != slot or bool(contact) != joined:
                raise AssertionError("wrong rectangle for timing witness")
            self.applied.append((t, fault.layer, fault.op, fault.sites, fault.pauli))

        ch.sampler = self
        ch.fault_tap = applied

    def trace(self, event, **data):
        if event == "edge" and data["kind"] in ("up", "reject"):
            self.events.append((data["kind"], data["k"], data["t"], data["src"]))


@unittest.skipUnless(HAVE, "walking dependencies")
class TimingWitnessTests(unittest.TestCase):
    def replay(self, *, faults=FAULTS, d=7, phase=0, timing=None):
        witness = _FixedFaults(d, faults)
        if timing is None:
            ch = Channel(d, phase=phase, trace=witness.trace)
            ch.prep("D0")
            witness.bind(ch)
            ch.span(FAULTS[-1][0] + 2 + ch.h)
        else:
            run = _FlybyRun(
                reverse=False, timing=timing, d=d, seed=15, p=0, phase=phase,
                trace=witness.trace,
            )
            ch = run.ch
            witness.bind(ch)
            result = run.execute_sequence(compile_examples()["handoff"])
            self.assertTrue(result["rejected"])
            self.assertFalse(result["released"])
            self.assertFalse(result["attempts"])  # before CHECK
        self.assertEqual(witness.applied, witness.expected)
        return ch, witness.events

    def test_same_rejection_on_isolated_memory_and_three_program_schedules(self):
        for timing in (None, "standard", "fast", "short"):
            with self.subTest(timing=timing):
                ch, events = self.replay(timing=timing)
                q = ch.active["D0"], 0, 4, 2
                self.assertEqual(events, [
                    ("up", 0, 28938, q), ("up", 1, 28950, q),
                    ("up", 2, 28986, q), ("up", 3, 29094, q),
                    ("reject", 4, 29094, q),
                ])
                self.assertTrue(ch.ca.rejected)

    def test_proper_subsets_drift_phases_and_larger_patches(self):
        for phase in range(3):
            for n in range(len(FAULTS)):
                for faults in combinations(FAULTS, n):
                    with self.subTest(phase=phase, faults=faults):
                        ch, _ = self.replay(phase=phase, faults=faults)
                        self.assertFalse(ch.ca.rejected)
                        self.assertEqual(ch.ca.word, ch.truth)
            for d in range(7, 18, 2):
                with self.subTest(d=d, phase=phase):
                    ch, _ = self.replay(d=d, phase=phase)
                    self.assertEqual(bool(ch.ca.rejected), d == 7 and phase != 1)
                    if not ch.ca.rejected:
                        self.assertEqual(ch.ca.word, ch.truth)

    def test_seed_seven_transverse_triples_on_both_guards(self):
        for faults, start, slots, reject, phases in (
            (LAUNCH, 93376, ("W2", "W3"), (93822, (0, 1, 4, 3)), (0, 2)),
            (EARLY_CX, 339848, ("W3", "W4"), (340112, (1, 1, 4, 0)), (0, 1)),
        ):
            cases = [(7, subset) for n in range(4) for subset in combinations(faults, n)]
            cases.extend((d, faults) for d in range(9, 18, 2))
            for (d, subset), phase, guard in product(cases, range(3), (164, 328)):
                with self.subTest(d=d, phase=phase, guard=guard, faults=subset):
                    witness = _FixedFaults(d, subset)
                    ch = Channel(d, phase=phase, trace=witness.trace)
                    for slot in slots:
                        ch.prep(slot, "X")
                    ch.span(start, prep=dict.fromkeys(slots, "X"))
                    witness.bind(ch, slots[0], joined=True)
                    ch.join([("join", "Z", *slots)], guard=guard)
                    self.assertEqual(witness.applied, witness.expected)
                    if d == 7 and phase in phases and len(subset) == 3:
                        self.assertTrue(ch.ca.rejected)
                        self.assertEqual(witness.events[-1], ("reject", 4, *reject))
                    else:
                        self.assertFalse(ch.ca.rejected)
                        self.assertEqual(ch.ca.word, ch.truth)
