"""Replay the programmed packet path and the revised physical checks."""
from importlib.util import find_spec
import unittest

HAVE = all(find_spec(m) for m in ("numpy", "stim", "pymatching"))
if HAVE:
    import numpy as np
    from php.walk_blind import _events, _packet
    from php.walk_box_job import D, FAULT, job, y_s_fault
    from php.walk_meter_rtl import _key, rows
    from php.walk_port_rank import layout
    from php.walk_syndrome import _plan
    from php.walk_tip_audit import physical


def _first_checks():
    # Replace just the old T preparation comparisons in the streaming
    # meter. Their record references precede the output probe.
    incoming, _, groups = layout(D, "T+Y")
    checks = []
    for op in physical(D, True, "inclusive"):
        if op.name == "DETECTOR":
            checks.append([q.value for q in op.targets_copy()])
            if len(checks) == len(groups[0]):
                break
    return checks[len(incoming):]


@unittest.skipUnless(HAVE, "needs walking packages")
class BoxJobTests(unittest.TestCase):
    def check_stream(self, noisy, hits):
        self.assertEqual(len(noisy), 36)
        self.assertEqual([x["name"] for x in noisy[-4:]], ["CHECK", "WAIT_OUT", "ACCEPT", "PARK"])
        self.assertEqual(noisy[FAULT[0]]["name"], "T+Y")
        checks = _first_checks()
        carry = np.empty(0, dtype=np.uint8)
        for i, item in enumerate(noisy[:-1]):
            template = item["name"]
            key = _key(template)
            sizes = rows(D, template)
            reports = np.fromiter((word >> j & 1
                                   for word, (n, _) in zip(item["rows"], sizes, strict=True)
                                   for j in range(n)), dtype=np.uint8)
            packet = sum(int(b) << j for j, b in enumerate(_packet(D, key, reports)))
            self.assertEqual(item["raw"], packet)
            plan = _plan(D, *key)
            events, carry = _events(plan, reports, carry)
            if template == "T+Y":
                incoming = len(plan.incoming)
                revised = [sum(int(reports[q]) for q in terms) % 2 for terms in checks]
                events = np.concatenate((events[:incoming], revised,
                                         events[len(plan.rounds[0].labels):]))
                branch = ((item["corrected"] >> 10) ^ (noisy[i-1]["x"] >> 4)) & 1
                self.assertEqual(noisy[i+1]["name"].startswith("S"), bool(branch))
            self.assertEqual(np.flatnonzero(events).tolist(), hits.get(i, []), i)
        parked = sum(int(b) << j for j, b in enumerate(carry))
        self.assertEqual(noisy[-1]["rows"], [parked]*D)

    def test_physical_report_flip(self):
        clean, noisy = job(), job(fault=True)
        self.check_stream(noisy, {FAULT[0]: [2289, 2568]})
        lap, row, bit = FAULT
        noisy[lap]["rows"][row] ^= 1 << bit
        noisy[lap]["raw"] ^= 1 << 10
        self.assertEqual(noisy, clean)

    def test_top_reset_z(self):
        clean, noisy = job(), job(fault="top_z")
        self.check_stream(noisy, {FAULT[0]: [243]})
        lap = FAULT[0]
        before = clean[lap].pop("rows")
        after = noisy[lap].pop("rows")
        self.assertEqual(sum((a ^ b).bit_count() for a, b in zip(before, after, strict=True)), 85)
        noisy[lap]["raw"] ^= 1 << 9
        self.assertEqual(noisy, clean)

    def test_join_reports(self):
        clean = job()
        # Stim's sampled final branch can depend on its build and SIMD width.
        if clean[31]["name"] != "S":
            with self.assertRaisesRegex(ValueError, "followed by S"):
                y_s_fault(clean)
            self.skipTest("seed 42 ended in DUMP on this Stim build")
        noisy = y_s_fault(clean)
        self.check_stream(noisy, {30: [27818], 31: [240, 340]})
        noisy[30]["rows"][111] ^= 1 << 24
        noisy[30]["raw"] ^= 1 << 13
        noisy[31]["rows"][0] ^= 1 << 306
        noisy[31]["raw"] ^= 1 << 10
        self.assertEqual(noisy, clean)
