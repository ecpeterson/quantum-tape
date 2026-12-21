"""Cross-check the conditional parity masks and branch clock model."""

import unittest
from importlib.util import find_spec
from random import Random

HAVE = all(find_spec(p) for p in ("stim", "numpy", "pymatching"))
if HAVE:
    import numpy as np

    from php.walk_blind import _signs
    from php.walk_dependencies import closed_proxy, masks, raw_taps, station, timing
    from php.walk_factory import Controller
    from php.walk_program import PAIRS, sequence
    from php.walk_reconsider_pressure import _free


def trajectory(seed):
    """Generate folded packets, choosing the adaptive templates independently."""
    rng = Random(seed)
    state = Controller()
    rows = []
    for lap, request in enumerate(sequence(), 1):
        op = state.choose(request.name)
        fields = {
            "INIT": range(5, 10),
            "T": range(11),
            "S": range(11),
            "WAIT": [0, 5] if request.wait_for == "CHECK" else [*range(10), 13],
            "CHECK": [0, 5, *range(10, 14)],
            "REJECT": [10],
            "ACCEPT": [0, 5],
        }.get(op, range(10))
        packet = [rng.randrange(2) if i in fields else 0 for i in range(14)]
        state.latch(op, _signs((op, request.source, request.wait_for), packet))
        desc = op
        if op == "WAIT":
            desc = "WAIT+Y" if request.source else "WAIT_OUT"
        rows.append(
            dict(
                lap=lap,
                template=desc,
                decoded=packet,
                x=state.x,
                z=state.z,
                need_s=state.need_s or 0,
                checks=state.checks or 0,
            )
        )
    return rows


@unittest.skipUnless(HAVE, "requires walking dependencies")
class DependenciesTest(unittest.TestCase):
    def test_masks(self):
        branches = set()
        for seed in range(60):
            tape = trajectory(seed)
            branches.add(tape[-1]["template"])
            decisions = masks(tape)  # verifies every frame and decision
            self.assertEqual(len(decisions), 17)
            self.assertEqual(
                decisions[0]["support"][0]["packets"], {2: 6, 3: 2, 4: 4, 5: 8, 6: 16, 7: 1024}
            )
            for decision in decisions[:15]:
                lap = decision["producer"]
                self.assertEqual(tape[lap - 1]["template"], "T")
                terms = decision["support"][0]["packets"]
                self.assertEqual(terms[lap], 1 << 10)
                self.assertTrue(all(not m >> 5 for j, m in terms.items() if j < lap))
                self.assertEqual(terms[lap - 1], 16)
            self.assertEqual(decisions[15]["producer"], 122)
            for k, term in enumerate(decisions[15]["support"]):
                self.assertEqual(term["packets"][122], 1 << (10 + k))
            self.assertEqual(sum(row["template"] in PAIRS for row in tape), 75)
        self.assertEqual(branches, {"REJECT", "ACCEPT"})

    def test_budget(self):
        cells = station(7, 146)
        self.assertEqual(cells["items"]["T"]["minimum_start_gap"], 224)
        self.assertEqual(cells["split_laps"], 124)
        self.assertEqual(station(7, 147)["split_laps"], 139)
        self.assertEqual(station(7, 155)["split_laps"], 140)
        self.assertEqual(station(7, 49)["whole_laps"], 124)
        self.assertEqual(station(7, 50)["whole_laps"], 140)
        self.assertEqual(closed_proxy(7)["model"]["delay"], 83)
        self.assertLess(closed_proxy(19)["model"]["reply_margin"], 0)

    def test_raw_taps(self):
        raw = raw_taps(3)
        self.assertEqual(raw["T"][10], 4)
        self.assertEqual(set(raw["CHECK"].values()), {2})
        self.assertEqual(raw["SWAP3"][4], 55)

    def test_late_routing_vs_branch(self):
        d, w = 7, 112
        ticks = np.ones((2, w * 124 + d), int)
        for a, j in enumerate((6, 7)):
            ticks[a, j * w + d - 1] = 421  # 42 periods available at budget 10
        cases = timing(ticks, d, 10, 64)
        self.assertEqual(cases["current"], 2)
        self.assertEqual(cases["fix"], 1)
        self.assertEqual(cases["retimed"], 1)
        self.assertEqual(cases["fifo"], 0)
        self.assertEqual(timing(ticks, d, 10, 8)["fifo"], 2)

    def test_queue_matches_old_service(self):
        d, w = 7, 112
        due = {j * w + 48: j * w + 6 for j in range(1, 125)}
        ticks = np.random.default_rng(723).integers(1, 21, size=(4, 124 * w + d))
        for i, row in enumerate(ticks):
            old = _free(row, due, 10 + i)
            check = timing(row[None], d, 10 + i, 64)
            self.assertEqual(old["peak_waiting"], check["peak_waiting"])
            self.assertEqual(old["late_packets"], len(check["late"]))


if __name__ == "__main__":
    unittest.main()
