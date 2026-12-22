"""Adversarial transverse split and optional unbounded integer checks.

python -m unittest tests.test_walk_lake_erosion_review
python -m tests.test_walk_lake_erosion_review --symbolic   # requires z3
"""

import subprocess
import sys
import unittest
from importlib.util import find_spec
from unittest.mock import patch

HAVE = all(find_spec(pkg) for pkg in ("numpy", "pymatching", "stim"))
if HAVE:
    from php.walk_lake_channel import Channel, Stage, wire
    from php.walk_lake_machine import inputs
    from php.walk_lake_pair import Run
    from php.walk_lake_rect import _plan


class _SplitString:
    """An open chain in the final layer of one horizontal split."""

    def __init__(self, d, depth):
        self.d, self.depth = d, depth

    def batch(self, start, n, shape, **opts):
        if shape == "single":
            return
        if shape != "horizontal" or not opts["split"] or (start + n) % 2:
            raise ValueError("expected a horizontal split with downward final step")
        d, r = self.d, self.depth
        plan = _plan(d, "horizontal", 1, None, None, False, True)
        locations = set(plan.locations)
        k = d // 2
        if r is None:
            # The center bridge qubit, with checks at rows k and k+1.
            x, y = d, k + k % 2
            steps = [-1 if k % 2 else 1]
        else:
            # Each diagonal step joins consecutive X checks. Stay close to
            # the divider, ending with three steps from u=k-1 to u=k+2.
            y = k - 1
            x = d - 2 * r - y % 2
            steps = [1, -1] * (2 * r + y % 2 - 1) + [1] * 3
        for step in steps:
            site = 2 * x + 2, 2 * y + step - 1
            loc = 5, "MX" if x == d else "I", (site,)
            if loc not in locations:
                raise ValueError(f"missing physical location {loc}")
            f = plan.fault(loc, "Z")
            if set(f.v) != {(x, y), (x + 1, y + step)} or f.u or f.x or f.z or f.b:
                raise ValueError(f"unexpected physical response {f}")
            yield start + n - 1, f
            x, y = x + 1, y + step


def _grace(cap):
    class CappedStage(Stage):
        def __init__(self, geom, t, delay, grace, multiplier):
            super().__init__(geom, t, delay, min(grace, cap), multiplier)

    return patch("php.walk_lake_channel.Stage", Stage if cap is None else CappedStage)


def _bridge(d, phase, cap=None):
    ch = Channel(d, phase=phase, sampler=_SplitString(d, None))
    ch.prep("A")
    ch.prep("B")
    with _grace(cap):
        ch.join([("join", "Z", "A", "B")])
    return ch


def _narrow(d, phase, depth, cap=None):
    # Exercise the first ZZ join of the real route, then finish the gate.
    sim = Run(d=d, p=0, phase=phase)
    ch = sim.ch

    class FirstJoin(_SplitString):
        def batch(self, start, n, shape, **opts):
            if start == 3 * ch.h and shape == "horizontal":
                yield from super().batch(start, n, shape, **opts)

    for slot in inputs("NARROW"):
        ch.prep(slot)
    ch.sampler = FirstJoin(d, depth)
    with _grace(cap):
        packet, _ = sim.block("NARROW", "WAIT", finish=True)
    return ch, packet


@unittest.skipUnless(HAVE, "walking dependencies")
class ErosionReview(unittest.TestCase):
    def test_zero_grace_one_bridge_readout(self):
        for d in (7, 9, 19):
            for phase in range(3):
                with self.subTest(d=d, phase=phase):
                    ch = _bridge(d, phase)
                    self.assertEqual(ch.faults, 1)
                    self.assertEqual(ch.truth, 0)
                    self.assertFalse(ch.ca.word or ch.ca.rejected)
                    bad = _bridge(d, phase, cap=0)
                    self.assertEqual(bad.hits, ch.hits)
                    self.assertEqual(bad.ca.word, wire(0, 1))
                    # If the first L1 expiry coincides with drift, the
                    # singleton on the right escapes its central copy.
                    escapes = (ch.h + 7 + 12 + phase - 1) % 3 == 0
                    self.assertEqual(bad.ca.rejected, int(not escapes))

    def test_bounded_grace_wrong_signed_product(self):
        # Every capped plane closes before the message reaches the seam.
        # At d=33 the regular hierarchy has enough time to recover.
        for depth in (3, 5):
            for phase in range(3):
                with self.subTest(depth=depth, phase=phase):
                    ch, packet = _narrow(33, phase, depth)
                    self.assertEqual(ch.faults, 4 * depth + 3)
                    self.assertEqual(
                        ch.hits,
                        [(4 * ch.h, 5, 1, 15, 16 - depth), (4 * ch.h, 6, 1, 18, depth)],
                    )
                    self.assertEqual(ch.truth, 0)
                    self.assertFalse(ch.ca.word or ch.ca.rejected)
                    self.assertEqual(packet, [0, 0])
                    bad, packet = _narrow(33, phase, depth, cap=depth)
                    self.assertEqual(bad.hits, ch.hits)
                    # A wrong Z on F0 survives all the remaining surgeries.
                    self.assertEqual(packet, [0, 32])
                    self.assertFalse(bad.ca.rejected)
                    self.assertEqual(bad.ca.residual(), (0, 0))

    def test_finite_distance_control(self):
        # Same 15 faults as depth 3 at d=33, closer to the physical lips.
        ch, packet = _narrow(17, 0, 3)
        self.assertEqual(ch.faults, 15)
        self.assertEqual(ch.truth, 0)
        self.assertEqual(packet, [0, 32])
        self.assertFalse(ch.ca.rejected)


def _obligations():
    """Integer implications used in the unbounded two-history argument.

    Each hypothesis group must itself be feasible. The extra conclusion
    must hold across all feasible assignments, with no distance cutoff.
    """
    # A drift stretches an edge crossing 0|1. The inverse map folds
    # both copies into their pre-drift site. It is 1-Lipschitz, and is
    # an actual predecessor on every post-drift column.
    yield (
        "drift copies",
        "true",
        """(and (= (pre (drift x)) x)
                (or (= (drift (pre y)) y)
                    (and (or (= y 0) (= y 1)) (= (pre y) y)))
                (<= (pre x) (pre (+ x 1)) (+ (pre x) 1)))""",
    )

    # r(n) counts available reach including the west/south neighbor.
    # D denotes the idle endpoint's separation and n a suffix length.
    start = """(>= h y 0) (>= x 0) (= d (+ x y)) (> d 0)
               (>= base 0) (>= n 1)"""
    short = (
        start
        + """ (< n (* 96 d))
                (> n (* 3 (+ base (* 256 (+ h 1)))))"""
    )
    yield (
        "short suffix, earlier site still west",
        short,
        "(and (> x 0) (>= (reach n) (+ base h)))",
    )
    yield (
        "short suffix, last one-column gap",
        short + " (>= k x)",
        "(and (> x 0) (>= (reach k) (+ h 1)))",
    )
    light = start + " (>= n (* 96 d)) (>= v 0) (< (* 32 v) d)"
    narrow = light + " (< (* 16 y) d) (>= k x)"
    yield (
        "long suffix with small vertical gap",
        narrow,
        """(and (> x 0) (>= (reach (* 96 d)) (+ d v))
                (>= (reach k) (+ 1 y v)))""",
    )
    # a,b are p's horizontal moves over 96D and 24D. q bounds the
    # other history's moves over 96D. m counts both over 36D.
    wide = (
        light
        + """ (>= (* 16 y) d)
             (> (+ d a) (reach (* 96 d))) (> (+ d b) (reach (* 24 d)))
             (>= q 0) (>= m b)
             (< (* 30 (+ a q)) (* 11 96 d)) (< (* 30 m) (* 11 36 d))
             (< (* 24 d) k) (<= k (* 36 d))"""
    )
    yield (
        "large vertical gap forces every step from 36D back to 24D",
        wide,
        """(and (> y v) (> (- b x q) 0)
                (<= (+ d m q) (+ 1 (div (- (* 96 d) k) 3)))
                (> (+ b (* 12 d)) m))""",
    )
    yield (
        "payment for removed moving, heavy or vertical suffix",
        start + " (>= m 0) (>= v 0)",
        """(and (=> (or (and (= n 1) (> m 0)) (>= (* 30 m) (* 11 n)))
                    (<= (* 11 n) (* 30 m)))
                (=> (and (= n (* 96 d)) (>= (* 32 v) d))
                    (<= n (* 3 1024 v))))""",
    )

    # T is a multiple of twelve. Dwell begins at the final entry.
    # x is the horizontal pair separation, r the radius from the divider.
    timer = """(>= w 0) (= u (+ w 1)) (>= t (* 50000 u)) (= (mod t 12) 0)
               (= j (- t w 2)) (= r (+ (div t 6) (* 2 u)))"""
    yield (
        "loading radius",
        timer,
        "(>= r (+ 1 w (ceil3 (+ (- (div t 2) 6) w))))",
    )
    # Bound (1) from above by less than J by maximizing the possible
    # initial horizontal separation and voluntary moves spent.
    same = timer + " (>= v 0) (<= v (* 2 w)) (>= x 0) (>= m 0)"
    too_little = "(< (+ (* 11 x) (* 11 256 u) (* 10 m) (* 11 1024 v)) (* 11 j))"
    yield (
        "same half near divider",
        same + " (<= x r) (<= m (+ (- (* 2 r) x) (* 2 (ceil3 j)) (* 2 w)))",
        too_little,
    )
    yield (
        "translating box",
        same + " (<= x (* 2 u)) (<= m (* 6 u))",
        too_little,
    )
    yield (
        "mixed halves, reach and forced motion",
        timer + " (= m (+ (div t 4) (* 8 u)))",
        """(and (>= m (+ r 1 (ceil3 m) w))
                (> (* 3 (- j (* 2 m))) (+ r (ceil3 j) w)))""",
    )

    # The physical switch s is within [a,b], and this contains every
    # original entry time before applying the promotion delay.
    window = """(<= a s b) (<= (- b a) w) (>= w 0) (> t (+ (* 2 w) 2))
                (= (* 2 delay) (+ 2 t))"""
    yield (
        "transverse link spanning protected comparison interval",
        window + " (>= y a) (<= x b)",
        """(and (<= (+ x delay) (+ b delay))
                (<= (+ b delay) (+ a delay t -2))
                (< (+ a delay t -2) (+ y delay t)))""",
    )
    # The squeeze must have finished before promotion. Check the old
    # condensing seam catches even the latest possible entry at join,
    # and the split wall beats expiry even for the earliest entry.
    yield (
        "squeeze, join, split and temporal walls",
        window
        + """ (>= r 0) (>= (- delay 7) (+ (* 3 r) w))
                     (> h (+ delay w)) (<= 0 k delay)""",
        """(and (>= (+ a delay) (+ b 7 (* 3 r)))
                (< (+ b delay) (+ s (* 2 delay)))
                (< (+ (- s h) (* 2 k)) (+ a k))
                (< (+ s delay) (+ a delay t)))""",
    )

    # One-pitch joint [0,h). The first skipped level has delay n. Its
    # predecessor has delay k and timer t. A same-site hit at source
    # offset j can only promote if j >= k and j+t < h.
    yield (
        "first skipped delay and last seeing plane",
        """(>= d 7) (= h (+ (* 2 d) 2)) (>= k 7) (< k h)
           (= t (- (* 2 k) 2)) (= n (+ k t)) (>= n h)
           (>= j 0) (< j h) (>= base (* 6 d))""",
        """(and (>= (+ 1 (div base 2)) h) (< n (- (* 3 h) 2))
                (>= (* 3 k) (+ h 2)) (or (< j k) (>= (+ j t) h)))""",
    )
    # Pre-motion age a at L1 closure x. The virtual isolated charge
    # expires at y. The old and new L2 epochs differ at h+19.
    yield (
        "L1 resident age, deadline and large-distance identity",
        """(>= d 7) (= h (+ (* 2 d) 2)) (= x (+ h 7)) (<= 0 a 11)
           (= j (- x 1 a)) (= y (+ j 12))""",
        """(and (= (< j 16) (>= a (- h 9)))
                (= (< j 16) (< y 28))
                (=> (< y 28) (and (<= x y) (< y (+ h 19)) (< y 38)))
                (=> (>= d 11) (>= y 28)))""",
    )
    # The small group's touched ticks are in [a,b]. Its observations
    # lag by at most 2r, since all timers through the cut sum to <= r.
    # When a-2r <= 0 match the join. Otherwise match the split. Test
    # the individual Boolean predicates for every queried time x.
    yield (
        "one-pitch local equivalence to a longer contact",
        """(> h 0) (>= base h) (>= r 0) (<= a b)
           (< (+ (- b a) (* 2 r)) h) (<= (- a (* 2 r)) x b)
           (= u (ite (<= a (* 2 r)) 0 (- h base))) (= v (+ u base))""",
        """(and (= (<= 0 x) (<= u x)) (= (< x h) (< x v))
                (= (= x 0) (= x u)) (= (= x h) (= x v)))""",
    )
    # Bracket z=(h+2)/3 above and below by consecutive upper delays
    # k,n. The minimum cutoff is min(n,h-t) at those two planes.
    yield (
        "one-site temporal prefix and suffix",
        """(>= h 20) (>= k 7) (= t (- (* 2 k) 2)) (= n (+ k t))
           (<= (* 3 k) (+ h 2)) (< (+ h 2) (* 3 n))
           (= m (ite (<= n (- h t)) n (- h t)))""",
        """(and (>= (* 3 m) (+ h 2)) (<= (* 5 m) (+ (* 3 h) 2))
                (>= (* 3 (+ (- h m) 1)) (+ h 2)))""",
    )


def symbolic():
    cases = list(_obligations())
    program = ["(set-logic QF_LIA)"]
    program.extend(
        f"(declare-const {name} Int)"
        for name in (*"abdhjkmnqrstuvwxy", "base", "delay")
    )
    program.append("""
        (define-fun drift ((z Int)) Int (ite (<= z 0) (- z 1) (+ z 1)))
        (define-fun pre ((z Int)) Int (ite (< z 0) (+ z 1) (ite (> z 1) (- z 1) z)))
        (define-fun ceil3 ((z Int)) Int (div (+ z 2) 3))
        (define-fun reach ((z Int)) Int (+ 1 (div (- z 1) 3)))
    """)
    for _, given, claim in cases:
        program.append(f"(push) (assert (and {given})) (check-sat)")
        program.append(f"(assert (not {claim})) (check-sat) (pop)")
    out = subprocess.run(
        ["z3", "-in"],
        input="\n".join(program),
        text=True,
        capture_output=True,
        check=True,
        timeout=30,
    )
    replies = out.stdout.splitlines()
    if len(replies) != 2 * len(cases):
        raise AssertionError(out.stdout)
    for i, (case, _, _) in enumerate(cases):
        result = replies[2 * i : 2 * i + 2]
        if result != ["sat", "unsat"]:
            raise AssertionError((case, result))
        print("passed", case)


if __name__ == "__main__":
    if sys.argv[1:] == ["--symbolic"]:
        symbolic()
    else:
        unittest.main()
