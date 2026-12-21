"""Cross-check the protected branch survey and the two controller traces."""

import json
import unittest

from php.walk_lake_parity_view import (
    CASES,
    DIRECT_CASES,
    DIRECT_REFERENCE,
    REFERENCE,
    direct_recordings,
    recordings,
)
from php.walk_lake_program import (
    Measure,
    compile_auto_t,
    compile_parity_t,
    unpack_sequence,
)
from tests.test_walk_lake_view import tick


class ParityReplayTests(unittest.TestCase):
    def test_source_and_circuit_comparison(self):
        reports = json.loads(REFERENCE.read_text())
        self.assertEqual(set(reports), set(CASES))
        direct = json.loads(DIRECT_REFERENCE.read_text())
        self.assertEqual(set(direct), set(DIRECT_CASES))
        reports.update(direct)
        for name, group in reports.items():
            raw, cx = name.startswith("raw"), name.endswith("_cx")
            is_direct = name in direct
            expected = (
                compile_auto_t() if cx else compile_parity_t(raw=raw, direct=is_direct)
            )
            if raw and cx:
                expected = (Measure(4, reset="T", dest=3), *expected[1:])
            cases = DIRECT_CASES if is_direct else CASES
            self.assertEqual([r["seed"] for r in group], list(cases[name]))
            self.assertEqual({r["mid"] & 3 for r in group}, set(range(4)))
            for r in group:
                self.assertEqual(unpack_sequence(bytes.fromhex(r["wire"])), expected)
                self.assertTrue(r["released"])
                self.assertEqual(
                    r["checks"], [] if raw else [3, 0] if r["seed"] == 1 else [0]
                )
                self.assertEqual(r["rtl"]["pins"]["checked_hits"], r["hits"])
                self.assertEqual(r["rtl"]["spatial"]["wraps"], r["laps"])
                self.assertEqual(r["laps"] * 112, r["terminal_tick"])
                self.assertEqual(
                    r["tail_laps"],
                    (233 if r["mid"] & 1 else 230) if cx else 27 if is_direct else 42,
                )
                if is_direct:
                    metrics = r["rtl"]["spatial"]
                    self.assertEqual(metrics["stall_clocks"], 0)
                    self.assertEqual(
                        metrics.get("upstream_rows", 0), (r["mid"] & 1) * 16
                    )
                self.assertEqual(
                    r["tail_laps"] * 112, r["terminal_tick"] - r["requests"][0]["stop"]
                )
                self.assertLess(r["score"]["max_entry_error"], 1e-12)
                for k in ("min_probability", "max_probability"):
                    self.assertAlmostEqual(
                        r["score"][k], 1 / (4 if cx else 16 if is_direct else 64)
                    )

    def test_direct_y_sample_and_retirement(self):
        raw, retry = direct_recordings()
        for run, cut in ((raw, 3992), (retry, 418728)):
            basis, parity, action = run["decisions"][-3:]
            (reader,) = run["readers"]
            self.assertEqual(reader["t"], cut)
            self.assertEqual(basis["value"], 1)
            self.assertEqual(parity["samples"], [cut, cut + 16])
            self.assertEqual(parity["latches"], [cut + 16 + 328] * 2)
            for slot in ("D3", "D4"):
                fresh = next(
                    p for p in run["life"] if p["slot"] == slot and p["end"] is None
                )
                self.assertEqual(fresh["birth"], cut + 16)
                self.assertEqual(fresh["prep"], "Z")
            self.assertEqual(parity["t"], action["t"])
            self.assertEqual(parity["t"], run["steps"][-2]["stop"])
            self.assertEqual(action["value"], parity["meters"][0] ^ parity["meters"][1])
            self.assertEqual(run["life"][reader["i"]]["slot"], "D4")
            self.assertEqual(run["steps"][-2]["right"], "DIR1")
            self.assertEqual(run["terminal"], action["t"])

    def test_committed_x_sign_to_v4_read_and_output_frame(self):
        raw, retry = recordings()
        self.assertEqual([s["kind"] for s in raw["sources"]], ["T", "Y"])
        self.assertEqual([raw["id"], retry["id"]], ["parRaw", "parRetry"])
        for run, exit_at, slot in ((raw, 2590, "D4"), (retry, 391675, "D2")):
            edge = next(e for e in tick(run, exit_at)[0] if e[2] == "low")
            self.assertEqual(edge[-1], "X·" + slot)
            self.assertEqual(run["life"][edge[3] >> 16]["slot"], slot)
            step, when = run["steps"][-2:]
            basis, parity, action = run["decisions"][-3:]
            self.assertEqual(step["block"], 46)
            self.assertEqual(step["layers"][3]["start"], basis["t"])
            self.assertEqual(step["stop"], parity["t"])
            self.assertEqual(step["stop"], when["start"])
            self.assertEqual(parity["after"], when["mid"])
            self.assertEqual(when["stop"], action["t"])
            self.assertEqual(when["stop"], run["terminal"])
            layers = [step["layers"][i] for i in (0, 1, 3, 4, 4, 4)]
            self.assertEqual(
                basis["samples"] + parity["samples"],
                [(layer["start"] + layer["stop"]) // 2 for layer in layers],
            )
            self.assertEqual(
                basis["latches"] + parity["latches"], [x["stop"] for x in layers]
            )
            e, f = basis["meters"]
            u, v = basis["signs"]
            incoming = step["known"] ^ step["frame"]
            fix = u ^ v ^ ((incoming >> 2 ^ incoming >> 4) & 1)
            self.assertEqual(fix, 1)
            j = e ^ f ^ fix
            self.assertEqual(basis["value"], j)
            self.assertEqual(step["right"], f"PAR{j}")
            self.assertEqual(
                step["layers"][4]["ops"],
                [
                    ["read", "X", "D3", "Z"],
                    ["read", "Z", "D4"],
                    ["read", "XZ"[j], "V4"],
                ],
            )
            b, r, c, d = parity["meters"]
            q = b ^ r ^ d ^ (j & (1 ^ c))
            self.assertEqual(parity["value"], j | (q << 1))
            self.assertEqual(action["value"], q)
            self.assertEqual(step["outKnown"] ^ when["outKnown"], q << 7)
