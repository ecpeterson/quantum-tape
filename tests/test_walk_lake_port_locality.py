"""Bell peer placement in the RTL archive and a hypothetical later exit."""

import base64
import gzip
import json
import unittest
from collections import Counter

from php import walk_lake_view as view
from php.walk_lake_auto_view import recordings
from php.walk_lake_parity_view import direct_recordings
from php.walk_lake_turnout import panel, schedule
from php.walk_lake_turnout_view import LENGTHS, SAVED, carry_recording


class PortLocalityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Read just the logical schedules, without indexing every CA snapshot.
        runs = json.loads(view.SAVED.read_text())["runs"] + recordings() + direct_recordings()
        cls.traces = {r["id"]: r for r in runs + [carry_recording()]}
        for path in (view.BURST, view.BUSY):
            patch = json.loads(path.read_text())
            cls.traces[patch["id"]] = {**cls.traces["pass"], **patch}
            # Like the browser, inherit unchanged chunks from the base shot.
            cls.traces[patch["id"]]["chunks"] = {
                **cls.traces["pass"]["chunks"], **patch["chunks"],
            }
        cls.archive = json.loads(SAVED.read_text())["runs"]

    def test_other_peers_walk_in_lockstep(self):
        counts = Counter()
        for name in self.archive:
            run = self.traces[name]
            for c in run["contacts"]:
                a, b = (run["life"][c[k]]["slot"] for k in ("a", "b"))
                i, x = panel(a, LENGTHS)
                j, y = panel(b, LENGTHS)
                # Common motion cancels modulo the length of this module.
                if i == j:
                    self.assertEqual((c["axis"], (y - x) % LENGTHS[i // 2]), (0, 1))
                    counts["adjacent"] += 1
                elif i // 2 == j // 2:
                    self.assertEqual((c["axis"], i % 2, x), (1, 0, y))
                    counts["aligned"] += 1
                else:
                    self.assertEqual((a, b, c["axis"]), ("W5", "D5", 1))
                    counts["port"] += 1
        self.assertEqual(counts, dict(adjacent=1946, aligned=735, port=9))

    def test_peer_window_and_later_vacancies(self):
        separated, current, delayed = [], [], []
        for name, data in self.archive.items():
            run = self.traces[name]
            for (p, _), log in zip(schedule(run, LENGTHS), data["ports"], strict=True):
                # The last transverse link expires at the receiver delay.
                # A bank remains in its loop until the exit pitch completes.
                stop = p.split + sum(run["timers"])
                self.assertEqual(stop - p.split, 163)
                self.assertEqual(log["starts"], list(p.starts))
                first = min(t for t, _, src, dst, *_ in log["hops"] if src != dst)
                self.assertEqual(first, min(p.starts) + p.pitch)
                # After the first transfer even an aligned main-to-main
                # bus misses the peer until the last possible interaction.
                hops = {(t, side): dst for t, side, _, dst, *_ in log["hops"]}
                for t in range(first, stop, p.pitch):
                    w, d = hops[t, 0], hops[t, 1]
                    self.assertNotEqual((w, d), (16, 17))
                    if w != 16 and d != 17:  # W′ and D′ are banks 16 and 17
                        self.assertNotEqual(w - 8, d - 18)
                separated.append(stop - first)
                current.append(p.guard_end - p.ready)

                # Let each half circle until the first vacancy after unlink.
                # This checks scheduling only. The recorded RTL exits earlier.
                exits = []
                for slot, n, start in zip(("W5", "D5"), LENGTHS, p.starts):
                    period = n * p.pitch
                    exit_at = start
                    while exit_at < stop:
                        exit_at += period
                    j = panel(slot, LENGTHS)[1]
                    self.assertEqual((exit_at + j * p.pitch) % period, 0)
                    exits.append(exit_at)
                delayed.append(p.guard_end - max(exits) - p.pitch)
                if name == "carry":
                    self.assertEqual((hops[201008, 0], hops[201008, 1]), (9, 22))
                    self.assertEqual(exits, [201120, 201088])
                    self.assertEqual((separated[-1], current[-1], delayed[-1]), (115, 232, 104))
        self.assertEqual((min(separated), max(separated)), (35, 147))
        self.assertEqual((min(current), max(current)), (184, 264))
        self.assertEqual((min(delayed), max(delayed)), (24, 136))

    def _rows(self, name, start, stop):
        run = self.traces[name]
        for chunk in range(start // view.CHUNK, (stop - 1) // view.CHUNK + 1):
            data = run["chunks"].get(str(chunk))
            if data:
                for row in json.loads(gzip.decompress(base64.b64decode(data))):
                    if start <= row[0] < stop:
                        yield row

    def test_no_observed_charge_crossing_while_separated(self):
        # This is about recorded trajectories. It cannot rule out a
        # message dependency or a crossing in a different noise sample.
        levels = set()
        for name, data in self.archive.items():
            for port in data["ports"]:
                first = min(t for t, _, a, b, *_ in port["hops"] if a != b)
                pair = set(port["ids"])
                for t, edges, states, _ in self._rows(name, first, port["guard"]):
                    for _, _, _, src, dst, *_ in edges:
                        self.assertNotEqual({src >> 16, dst >> 16}, pair, (name, t))
                    if t < port["split"] + 163:
                        for level, _, cells in states:
                            if any(site >> 16 in pair for site in cells[::3]):
                                levels.add(level)
        self.assertEqual(levels, {0, 1})

    def test_carry_frame_writes_cancel(self):
        port, = self.archive["carry"]["ports"]
        writes = []
        for t, edges, _, taps in self._rows("carry", port["split"], port["guard"]):
            writes.extend((t, op, src >> 16, mask) for op, src, mask in taps)
            writes.extend((t, op, src >> 16, mask)
                          for _, _, op, src, _, _, mask in edges if mask)
        w5, _ = port["ids"]
        self.assertEqual(writes, [(201005, "tap", w5, "Z·D5"), (201016, "high", w5, "Z·D5")])
