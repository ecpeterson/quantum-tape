"""Checks for the raw hierarchy probe, its replay clock and the overlapping windows."""

import json
import unittest
from collections import Counter

from php.walk_pair_hierarchy import ARCHIVE, check_search, decode, members, recordings


class ProbeTests(unittest.TestCase):
    def test_full_width_packets_and_zero_key(self):
        # Single open vertex at the origin. All 64 candidates are feasible.
        # The lowest key is 0 at offset 4, where the wrapped x returns to 0.
        # Exercise both the most and least significant bits of the 56-bit bus.
        bus = 2**55 + 1
        owners = 0x04030201
        stream = {"sweeps": [[63, 1000]], "forwarded": [[0, 15]]}
        row = {"hits": [[0, 0, 0]], "rtl": {"stream": stream}}
        lines = ["H 15 0 11 000000000000"]

        def emit(tag, *args):
            lines.append(" ".join(map(str, ["Z", tag, 63, len(lines), *args])))

        def visit(second=False, value=0):
            emit("VIS", int(second), 1, 0, 0, 0, 1)
            if not second:
                emit("EXIT", 1, bus)
            emit("END", int(second), 1, 1, 1, 0, value)

        emit("JOB", 2, 59, 0, 9, 1, 1, owners, 1, 17)
        emit("CELL", 1, 0, 0)
        visit()
        visit(True)
        emit("ROOT", 0, 1, 0)
        for k in range(64):
            key = k // 16 << 32 | (k // 4 % 4 - 1) % 56 << 16 | k % 4
            emit("TRY", 0, k, key, 1, 0)
            visit()
            leader = int(k in (0, 4))
            emit("OFFER", 1, leader, leader)
        emit("VOTE", 1, 1, 0)
        visit()
        visit(True, bus)
        emit("WIN", 0, 1, bus)
        emit("REPORT", 2, 0, 1, 0)
        lines.append(f"W 63 2 0 11 {owners:x} {bus:x}")
        (job,) = decode(row, lines)
        self.assertEqual(job["hits"], [0])
        self.assertEqual(job["owners"], [1, 2, 3, 4])
        self.assertEqual(
            job["events"][-2][1:], ["WIN", -1, 0, -2, 1, [[1, 1], [4, 8192]]]
        )
        with self.assertRaisesRegex(ValueError, "W strobes"):
            decode(row, lines[:-1])
        with self.assertRaisesRegex(ValueError, "Q sweep"):
            decode(row, [*lines, "Z REPORT 63 1001 2 0 1 0"])
        # Leave WIN and W intact but corrupt the one-ended edge that
        # supplies the solver's correction. This must fail inside the trace.
        damaged = lines.copy()
        last_exit = max(i for i, line in enumerate(lines) if line.startswith("Z EXIT "))
        damaged[last_exit] = damaged[last_exit].rsplit(" ", 1)[0] + " 0"
        with self.assertRaisesRegex(ValueError, "wrong path XOR"):
            decode(row, damaged)


class HierarchyArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = json.loads(ARCHIVE.read_text())

    def test_every_retirement_including_repeated_windows(self):
        runs = {row["id"]: row for row in recordings()}
        self.assertEqual(runs.keys(), self.archive.keys())
        for name, row in runs.items():
            stream = row["rtl"]["stream"]
            sweeps = {t: cycles for t, cycles, *_ in stream["sweeps"]}
            expected = {
                tuple(sorted(b["hits"])): (
                    at,
                    b["r"],
                    b["t"],
                    b["x"],
                    b["y"],
                    b["packets"],
                )
                for at, b in zip(stream["commits"], row["boxes"], strict=True)
                if b["r"]
            }
            promoted = set()
            for job in self.archive[name]:
                check_search(job)
                t, r = job["t"], job["r"]
                if r > 2:
                    for h in job["hits"]:
                        promoted.remove((t, r, h))
                positions = [row["hits"][h] for h in job["hits"]]
                previous = job["at"]
                winners = {}
                for clock, tag, *args in job["events"]:
                    self.assertTrue(previous < clock <= sweeps[t])
                    previous = clock
                    if tag == "TRY":
                        _, _, ct, cx, cy, mask, _ = args
                        self.assertEqual(
                            mask,
                            sum(
                                1 << i
                                for i, (ht, hx, hy) in enumerate(positions)
                                if ct - r <= ht < ct + r
                                and (hx - cx + 2 * r) % 112 < 4 * r
                                and cy - 2 * r <= hy < cy + 2 * r
                            ),
                        )
                    elif tag == "VIS":
                        self.assertIn(str(args[1]), job["points"])
                    elif tag == "VOTE" and not args[1]:
                        (hit,) = members(args[0], job["hits"])
                        promoted.add((t, 2 * r, hit))
                    elif tag == "WIN":
                        *key, group, delta = args
                        winners[tuple(key)] = (
                            tuple(sorted(members(group, job["hits"]))),
                            delta,
                        )
                    elif tag == "REPORT":
                        *key, owned, older = args
                        ids, delta = winners.pop(tuple(key))
                        if owned and not older:
                            self.assertEqual(expected.pop(ids), (t, r, *key, delta))
                self.assertFalse(winners)
            self.assertFalse(promoted)
            self.assertFalse(expected)

    def test_retry_radius_four(self):
        # The same tentative result appeared in the overlap at 1455. Only
        # the second pass of the retirement frontier may charge the packet.
        retry = self.archive["retry"]
        earlier, higher = (j for j in retry if j["r"] == 4)
        self.assertEqual((earlier["t"], higher["t"]), (1455, 1503))
        self.assertEqual(earlier["events"][-1][-2:], [0, 0])
        self.assertEqual(higher["hits"], [1157])
        lower = next(j for j in retry if j["t"] == 1503 and len(j["hits"]) == 4)
        self.assertEqual(lower["hits"], [1157, 1160, 1163, 1164])
        self.assertEqual(
            [
                [clock, mask]
                for clock, tag, mask, *args in lower["events"]
                if tag == "OFFER" and args[-1]
            ],
            [[32556, 3], [34266, 11], [45628, 14]],
        )
        self.assertEqual(
            [e for e in lower["events"] if e[1] == "VOTE"],
            [[60422, "VOTE", 1, 0, 0, 0, 0], [60423, "VOTE", 2, 14, 1444, 106, 0]],
        )
        self.assertEqual(
            lower["events"][-2], [60665, "WIN", 1444, 106, 0, 14, [[24, 32]]]
        )
        counts = Counter(e[1] for e in higher["events"])
        self.assertEqual(
            (counts["TRY"], counts["OFFER"], counts["VIS"]), (64, 64, 4138)
        )
        self.assertEqual(
            [e[0] for e in higher["events"] if e[1] == "OFFER" and e[-1]],
            [91486, 94064],
        )
        self.assertEqual(higher["points"]["658"], [1444, 0, 2])
        self.assertEqual(
            higher["events"][-2:],
            [
                [120763, "WIN", 1442, 0, -4, 1, [[24, 32]]],
                [120789, "REPORT", 1442, 0, -4, 1, 0],
            ],
        )
