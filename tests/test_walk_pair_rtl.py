"""End-to-end checks on the RTL experiments and the offline trace format."""

from hashlib import sha256
from importlib.util import find_spec
import json
from pathlib import Path
from shutil import which
import unittest

ROOT = Path(__file__).resolve().parents[1]
RTL = which("iverilog") and which("vvp")
WALK = find_spec("stim") and find_spec("numpy")


def runs():
    return json.loads((ROOT / "docs/walk-pair-rtl.json").read_text())["runs"]


class ArchiveTests(unittest.TestCase):
    def test_one_hardware_configuration_fits_all_replays(self):
        for row in runs():
            for p in row["rtl"]["passes"]:
                b, f = p["boxes"], p["filter"]
                self.assertLessEqual(p["raw"], 16384)
                self.assertLessEqual(f["hits"], p["raw"])
                self.assertLessEqual(p["forwarded"], 256)
                self.assertLessEqual(b["peak_hits"], 8)
                self.assertLessEqual(b["peak_lanes"], 4)
                self.assertLess(b["peak_vertices"], 1 << 12)
                self.assertLess(b["peak_arcs"], 1 << 15)

    def test_integrated_inputs(self):
        for r in runs():
            hw = r["rtl"]
            m = hw["machine"]
            data = (ROOT / "docs" / "walk-pair-inputs" / (r["id"] + ".txt")).read_bytes()
            self.assertEqual(sha256(data).hexdigest(), m["inputSha256"])
            header, *lines = data.decode().splitlines()
            self.assertEqual(header.split()[0], hw["program"])
            reports = int(header.split()[-1])
            self.assertEqual(reports, m["rawReports"])
            self.assertEqual(
                [int(v, 16) for v in lines[reports:]], [e["raw"] for e in hw["events"]]
            )
            self.assertEqual(len(m["templates"]), 70 * len(r["attempts"]) + 3)
            self.assertEqual(m["templates"][-1], f"FIX{r['decision']}")

    def test_packet_xors_and_retirement(self):
        for r in runs():
            hw = r["rtl"]
            claims = r["boxes"]
            self.assertEqual(sum("cover" in e for e in claims), r["replacements"])
            word = 0
            for e in claims:
                mask = sum(m << (14 * i) for i, m in e["packets"])
                word ^= mask
                if "cover" in e:
                    left = set()
                    for part in e["cover"]:
                        left.symmetric_difference_update(part["hits"])
                        mask ^= sum(m << (14 * i) for i, m in part["packets"])
                    self.assertEqual((left, mask), (set(e["hits"]), 0))
            self.assertEqual(
                sha256(word.to_bytes(448, "little")).hexdigest()[:16], hw["passes"][-1]["digest"]
            )
            self.assertEqual(
                [p["through"] for p in hw["passes"]], [e["t"] for e in hw["events"]] + [None]
            )
            beats = [b for p in hw["passes"] for b in p["beats"]]
            self.assertEqual([b[0] for b in beats], list(range(35)) * len(r["attempts"]) + [35])
            self.assertEqual(hw["frame"], hw["controller"]["frame"])
            self.assertAlmostEqual(r["fidelity"], hw["controller"]["fidelity"])
            self.assertEqual(hw["controller"]["cx_count"], 2)

    def test_existing_cases_and_live_feedback(self):
        fixtures = json.loads((ROOT / "docs/walk-pair-traces.json").read_text())["runs"]
        records = {r["id"]: r for r in runs()}
        for f in fixtures:
            row = records[f["id"]]
            for k in ("attempts", "hits", "decision", "residual", "fidelity", "stages", "raw"):
                self.assertEqual(row[k], f[k])
            self.assertEqual(row["rtl"]["mode"], "matched")
        live = records["live"]
        self.assertEqual(live["rtl"]["mode"], "live")
        self.assertEqual(live["rtl"]["filter"], "pairs")
        checks = [
            (e["raw"], e["value"], e["cx"]) for e in live["rtl"]["events"] if e["kind"] == "check"
        ]
        self.assertEqual(checks, [(12, 4, True), (3, 0, False)])
        self.assertEqual((live["raw"], live["decision"], live["laps"]), (0, 1, 72))
        self.assertEqual(live["pending"], 0)


@unittest.skipUnless(RTL and WALK, "requires Icarus and walking dependencies")
class CosimTests(unittest.TestCase):
    def test_bus_parity_and_boundaries(self):
        from php.walk_pair_cosim import accumulate, build, simulate

        def parity(*ids):
            reply = simulate(build("bus"), f"0 {len(ids)}\n" + "".join(f"{x:x}\n" for x in ids))
            return [int(line.split()[1], 16) for line in reply]

        self.assertEqual(parity(), [])
        self.assertEqual(parity(0, 0, 9, 9, 9, 14, 15, 15, 0xFFFFFFFF), [9, 14, 0xFFFFFFFF])
        with self.assertRaisesRegex(ValueError, "detector order"):
            parity(3, 1)
        m = 0x3FFF << (14 * 255)
        self.assertEqual(accumulate([m + 13, 0, m + 5, 1 << 14]), (8 + (1 << 14), 5))
        with self.assertRaises(ValueError):
            accumulate([1 << (14 * 256)])

    def test_station_outputs_and_relays(self):
        from php.walk_pair_issue import issue
        from php.walk_dock_rtl import layout
        from php.walk_broadcast import transmit

        tree, _ = layout()
        sent = transmit(tree, 1, {})
        expected = [
            sum(1 << i for i, q in enumerate(tree) if sent[q][0] <= tick)
            for tick in range(3, 56, 4)
        ]
        for r in runs():
            hw = r["rtl"]
            for e in hw["events"]:
                if e["kind"] != "check":
                    self.assertEqual([int(v, 16) for v in e["fresh"]], expected)
            got = issue(r, hw["events"])
            for k, v in got.items():
                self.assertEqual(v, hw[k])

    def test_bad_packet_and_missing_decision_stop_stations(self):
        from php.walk_pair_issue import issue

        r = runs()[0]
        hw = r["rtl"]
        packet = bytearray.fromhex(hw["program"])
        packet[0] ^= 1
        with self.assertRaisesRegex(ValueError, "control fault"):
            issue(r, hw["events"], program=packet)
        hw["passes"][0]["beats"].pop()
        with self.assertRaisesRegex(ValueError, "control fault"):
            issue(r, hw["events"])

    def test_fresh_feedback(self):
        from php.walk_pair_rtl import Experiment

        for p, seed in [(0, 7), (0.0002, 43)]:
            expected = Experiment(3, p, seed, rtl=False).run()
            actual = Experiment(3, p, seed).run()
            for k in ("hits", "attempts", "decision", "residual", "fidelity", "pending"):
                self.assertEqual(expected[k], actual[k])
            self.assertEqual(len(actual["rtl"]["events"]), 16 * len(actual["attempts"]) + 1)

    def test_exhaustion_retires_the_rejected_batch(self):
        from php.walk_pair_rtl import Experiment

        # Stim's SIMD width may change which draw rejects.
        for seed in range(40, 80):
            if Experiment(3, 0.0003, seed, rtl=False, limit=1).run(record=False)["exhausted"]:
                break
        else:
            self.fail("missing noisy rejection")
        out = Experiment(3, 0.0003, seed, limit=1).run(record=False)
        self.assertTrue(out["exhausted"])
        self.assertTrue(out["rtl"]["controller"]["exhausted"])
        self.assertEqual(out["rtl"]["controller"]["cycles"], 35)
        self.assertIsNone(out["rtl"]["controller"]["frame"])
