"""Direct Clifford identities and an independent backward physical cone audit."""
from importlib.util import find_spec
import unittest

from php.walk_surgery_locality import certificate, verify_step, verify_seam

HAVE = all(find_spec(pkg) for pkg in ("numpy", "stim", "pymatching"))


def check_lap(d, op_name):
    """Track the set of sensitive detectors for each Pauli at every gate.

    Parse all detector parities from the emitted Stim instructions, then
    propagate single-site Pauli sensitivities backwards. For a CX channel
    use the union of the four basis faults on the two targets. Compare
    with either endpoint as the anchor, including at the ring wrap.
    """
    from php.walk_circuit import checks
    from php.walk_faults import slab
    from php.walk_program import SLOTS
    from php.walk_syndrome import _plan
    from php.walk_tip_audit import basis, origin, physical

    key = (op_name, False, "")
    plan = _plan(d, *key)
    rows = [[item[2] for item in frame.labels] for frame in plan.rounds]
    if op_name == "T":
        c = physical(d, False, "inclusive")
        a = origin(d)
        rows[0] = list(plan.incoming) + [
            q for q, (b, support) in sorted(checks(d, offset=a).items())
            if all(basis("inclusive", x-a, y) == b for x, y in support)
        ]
    else:
        c = slab(d, key, 0.001, 0.0001)
    labels = [(t, x, y) for t, row in enumerate([*rows, plan.outgoing]) for x, y in row]
    assert len(labels) == c.num_detectors
    width = SLOTS * (2*d+2)
    tick, n, det = c.num_ticks, c.num_measurements, c.num_detectors
    mx = [set() for _ in range(n)]
    # Each entry stores the detector IDs flipped by that component.
    px = [set() for _ in range(c.num_qubits)]
    pz = [set() for _ in range(c.num_qubits)]
    worst = [0, 0]

    def check(wire, hits):
        y, i = divmod(wire, width//2)
        x = 2*i + y % 2
        for j in hits:
            t1, x1, y1 = labels[j]
            dx = (x-x1) % width
            dt = t1 - (tick-1)//6
            dr = max(min(dx, width-dx), abs(y-y1))
            assert 0 <= dt <= 1 and dr <= 8, (op_name, wire, j, dt, dr)
            worst[0] = max(worst[0], dt)
            worst[1] = max(worst[1], dr)

    for op in reversed(list(c)):
        k = op.name
        targets = [q.value for q in op.targets_copy()]
        n -= op.num_measurements
        if k == "TICK":
            if tick % 6 == 0:
                # Just before the terminal measurement layer, including
                # survivors and any bridge or whole-patch retirement.
                assert all(len(hits) <= 2 for plane in (px, pz) for hits in plane)
            tick -= 1
        elif k == "DETECTOR":
            det -= 1
            for q in targets:
                mx[n+q] ^= {det}
        elif k == "MPP":
            for j, group in enumerate(op.target_groups(), n):
                for q in group:
                    (px if q.is_z_target else pz)[q.value] ^= mx[j]
        elif k in ("R", "RX"):
            for q in targets:
                px[q].clear()
                pz[q].clear()
        elif k in ("M", "MX"):
            for j, q in enumerate(targets, n):
                assert len(mx[j]) <= 2
                check(q, mx[j])
                px[q] = mx[j].copy() if k == "M" else set()
                pz[q] = mx[j].copy() if k == "MX" else set()
        elif k == "CX":
            for q, r in zip(targets[0::2], targets[1::2], strict=True):
                px[q] ^= px[r]
                pz[r] ^= pz[q]
        elif k == "DEPOLARIZE2":
            for q, r in zip(targets[0::2], targets[1::2], strict=True):
                hits = px[q] | pz[q] | px[r] | pz[r]
                check(q, hits)
                check(r, hits)
        elif k in ("DEPOLARIZE1", "X_ERROR", "Z_ERROR"):
            for q in targets:
                hits = px[q] if k == "X_ERROR" else pz[q] if k == "Z_ERROR" else px[q] | pz[q]
                check(q, hits)
        elif k != "OBSERVABLE_INCLUDE":
            raise AssertionError(k)
    assert (n, tick, det) == (0, 0, 0)
    return tuple(worst)


class RectangularExtractionTests(unittest.TestCase):
    def test_local_identities(self):
        result = certificate()
        self.assertEqual(result["templates"], 243)
        self.assertEqual(result["dual_check_rows"], 29160)
        self.assertEqual(result["thin_flows"], 5346)
        self.assertEqual(result["strip_identities"], 4860)
        self.assertEqual(result["joins"], 18)

    def test_large_rectangles(self):
        for d in (11, 21, 25):
            for s in (-1, 0, 1):
                for h, w in ((d, 2*d+1), (2*d+1, d)):
                    self.assertEqual(verify_step(h, w, s)["checks"], h*w-1)
            for b in ("X", "Z"):
                self.assertEqual(verify_seam(d, b)["seam_births"], d+1)

    @unittest.skipUnless(HAVE, "requires walking packages")
    def test_lower_x(self):
        from php.walk_circuit import step
        from php.walk_tile import _lower_x
        for d in (3, 5, 7, 11, 21):
            for t in (0, 1):
                g = step(2*d+1, t, width=d)
                self.assertEqual(_lower_x(d, t), {p for p, b in g.measure.items()
                                                   if p[1] == 2*d+3+t and b == "X"
                                                   and (p[0]-t) % 2})

    @unittest.skipUnless(HAVE, "requires walking packages")
    def test_lap_cones(self):
        for name in ("NARROW", "T", "S+NARROW", "DUMP+NARROW", "INIT", "CHECK"):
            with self.subTest(name=name):
                self.assertEqual(check_lap(5, name)[0], 1)
