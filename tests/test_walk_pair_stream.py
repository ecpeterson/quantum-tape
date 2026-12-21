"""Coverage of autonomous on-device sensor scanning and streaming output."""

from importlib.util import find_spec
import json
from pathlib import Path
from shutil import which
import unittest

ROOT = Path(__file__).resolve().parents[1]
WALK = find_spec("stim") and find_spec("numpy")


def archive():
    return json.loads((ROOT / "docs/walk-pair-rtl.json").read_text())["runs"]


class StreamArchiveTests(unittest.TestCase):
    def test_local_logical_results(self):
        for row in archive():
            hw = row["rtl"]
            logical = hw["stream"]["logical"]
            self.assertEqual(logical["gauge"] ^ hw["frame"], logical["physicalFrame"])
            for event, meter in zip(hw["events"], logical["meters"], strict=True):
                self.assertEqual(meter["bare"] ^ meter["carry"], event["raw"])
                self.assertEqual(meter["raw"], event["raw"])
                self.assertGreater(meter["heldClocks"], 0)
                self.assertLess(meter["acquired"], event["t"])
                self.assertEqual(meter["use"], (event["t"] // 112 + 1) * 112)
                if event["kind"] == "check":
                    self.assertEqual(event["t"] - meter["acquired"], 217)
                    self.assertEqual(meter["dispatchClocks"], 4)
                else:
                    self.assertGreater(meter["dispatchClocks"], 56)

    def test_physical_inputs_and_gate_counts(self):
        for r in archive():
            stream = r["rtl"]["stream"]
            issue = stream["issue"]
            self.assertEqual(len(issue["rounds"]), r["laps"] * 112)
            self.assertEqual(stream["raw"], len(r["hits"]))
            self.assertEqual(issue["gates"], sum(a + c for a, b, c, d, t in issue["rounds"]))
            self.assertEqual(issue["readouts"], sum(b + d for a, b, c, d, t in issue["rounds"]))
            self.assertEqual(issue["clocks"], sum(t for a, b, c, d, t in issue["rounds"]))
            self.assertLess(issue["clocks"], stream["cycles"])
            for hit, terms in zip(r["hits"], stream["terms"], strict=True):
                self.assertEqual(sum(v[-1] for v in terms) % 2, 1)
                for at, layer, basis, x, y, bit in terms:
                    self.assertIn(bit, (0, 1))
                    self.assertTrue(0 <= hit[0] - at <= 2)
                    if basis == "probe":
                        self.assertEqual(at, r["laps"] * 112)
                    elif basis == "sign":
                        self.assertEqual(bit, 1)
                    else:
                        self.assertIn(basis, ("X", "Z"))
                        self.assertIn(layer, range(1, 7))
                        self.assertIn(x, range(112))
                        self.assertIn(y, range(64))

    def test_every_commit_and_retirement_frontier(self):
        for r in archive():
            hw = r["rtl"]
            s = hw["stream"]
            self.assertEqual(s["source"], hw["machine"]["inputSha256"])
            self.assertEqual(s["frame"], hw["frame"])
            self.assertLessEqual(s["peak"], 128)
            self.assertLessEqual(s["upperPeak"], 64)
            end = r["laps"] * 112
            self.assertEqual(len(s["resident"]), end + 1)
            self.assertEqual(s["resident"][-1], [0] * 5)
            cuts = sorted(set(range(15, end, 16)) | {e["t"] for e in hw["events"]} | {end})
            self.assertEqual(cuts, [e[0] for e in s["sweeps"]])
            self.assertEqual(len(s["commits"]), len(r["boxes"]))
            for b, at in zip(r["boxes"], s["commits"]):
                first = min(r["hits"][i][0] for i in b["hits"])
                lag = r["delays"][-1 if b["r"] else 0]
                self.assertEqual(at, next(c for c in cuts if c >= min(end, first + lag)))
            self.assertEqual(
                sorted(h for b in r["boxes"] if b["r"] for h in b["hits"]),
                [h for h, _ in s["forwarded"]],
            )
            for h, at in s["forwarded"]:
                self.assertEqual(
                    at, next(c for c in cuts if c >= min(end, r["hits"][h][0] + r["delays"][0]))
                )


@unittest.skipUnless(WALK, "walking dependencies")
class CommonArmTests(unittest.TestCase):
    def test_prefix_mapping(self):
        import numpy as np
        from php.walk_pair_grid_image import image, NAMES

        # Compare every anchored signature, inverse signature and directed
        # arc through offset 80, covering the decision plus graph padding.
        mem = np.memmap(image(7), mode="r", dtype="<u8").reshape(-1, 2)

        def pages(name, kind):
            base = int(mem[NAMES.index(name) + 1, 0]) & 0xFFFFFFFF
            records = mem[base : base + 3 * 27000 : 3]
            n = int(((records[:, 0] & 65535) <= 80).sum())
            ptr = int(mem[base + 1, kind // 2]) >> (32 * (kind % 2)) & 0xFFFFFFFF
            count = (mem[base + 2 : base + 2 + 3 * n : 3, 0] >> (kind * 16)) & 65535
            return count, mem[ptr : ptr + int(count.sum())]

        for kind in (0, 1, 3):
            count, a = pages("FIX0", kind)
            other, b = pages("FIX1", kind)
            np.testing.assert_array_equal(count, other)
            lane, offset = (0, 20) if kind == 3 else (1, 16)
            mask = a[:, lane] >> offset
            change = ((mask ^ (mask >> 4)) & 1) * (544 << offset)
            self.assertTrue(change.any())
            np.testing.assert_array_equal(a[:, 1 - lane], b[:, 1 - lane])
            np.testing.assert_array_equal(a[:, lane] ^ b[:, lane], change)


@unittest.skipUnless(WALK and which("verilator"), "stream simulation with Verilator")
class SensorMachineTests(unittest.TestCase):
    def compare_projections(self, raw):
        """Switch the first T projection while keeping every detector fixed."""
        from php.walk_pair_cover import NAMES
        from php.walk_pair_parities import counts
        from php.walk_pair_readouts import _translation
        from php.walk_pair_stream import execute

        # Supply just three laps, with no meter words and no continuation.
        # Branch choice and the template already mapped for lap 3 are local.
        rows = raw.splitlines()[: 1 + 3 * 112]

        def run():
            trace = execute("\n".join(rows) + "\n", "+FIRST_ARM", sim="verilator", shared=True)
            hits = [line for line in trace if line.startswith("H ")]
            events = [int(line.split()[-1]) for line in trace if line.startswith("J ")]
            arms = [NAMES[int(line.split()[-1]) - 1] for line in trace if line.startswith("ARM ")]
            self.assertEqual(len(events), 1)
            self.assertEqual(arms, ["S+NARROW" if events[0] else "DUMP+NARROW"])
            return hits, events[0]

        original, branch = run()
        delta = _translation("T+Y", 0)
        offset = 0
        for t, count in enumerate(counts(NAMES.index("T+Y") + 1)[:-1], 1 + 2 * 112):
            mask = sum(1 << int(i - offset) for i in delta if offset <= i < offset + count)
            values = rows[t].split()
            values[2] = f"{int(values[2], 16) ^ mask:0256x}"
            rows[t] = " ".join(values)
            offset += count
        changed, other = run()
        self.assertEqual(original, changed)
        self.assertNotEqual(branch, other)

    def test_shared_backpressure(self):
        from php.walk_pair_stream import command, execute, validate
        from php.walk_pair_readouts import stimulus
        from php.walk_pair_terms import terms

        # Exercise the cross-ring YY fault under intermittent gate stalls.
        row = next(r for r in archive() if r["id"] == "seam")
        args = command("-", "verilator", shared=True)
        self.assertTrue(any(a.startswith("+MICRO=") for a in args))
        self.assertFalse(any(a.startswith(("+GRID_ROM=", "+WIRES=")) for a in args))
        # The replay must also work with the archived meter list removed.
        source = dict(row, rtl=dict(row["rtl"]))
        del source["rtl"]["events"]
        raw = stimulus(source)
        self.assertEqual(len(raw.splitlines()), row["laps"] * 112 + 2)
        self.compare_projections(raw)
        lines = execute(raw, "+GAP=11", sim="verilator", shared=True)
        stream = validate(row, lines)
        expected = row["rtl"]["stream"]
        for field in ("commits", "resident", "sweeps", "forwarded", "frame"):
            self.assertEqual(stream[field], expected[field])
        self.assertEqual(terms(row, raw, lines), expected["terms"])
        self.assertGreater(stream["cycles"], expected["cycles"])
        for field in ("gates", "readouts"):
            self.assertEqual(stream["issue"][field], expected["issue"][field])
        for tag in ("O ", "U ", "Y ", "A ", "K "):
            damaged = list(lines)
            damaged.pop(next(i for i, line in enumerate(lines) if line.startswith(tag)))
            with self.assertRaises(ValueError):
                validate(row, damaged)
        # Removing a single issued bundle summary must fail validation.
        damaged = list(lines)
        damaged.pop(next(i for i, line in enumerate(lines) if line.startswith("G ")))
        with self.assertRaisesRegex(ValueError, "missing physical gate"):
            validate(row, damaged)

    def test_program_load_and_crc(self):
        from php.walk_pair_host import bench_header
        from php.walk_pair_program import EARLY
        from php.walk_pair_stream import execute

        header = bench_header(EARLY, 1, "pairs")
        corrupted = header[:-1] + str(int(header[-1]) ^ 1)
        with self.assertRaisesRegex(ValueError, "invalid program|machine error"):
            execute(corrupted + "\n", sim="verilator", shared=True)

    def test_online_exhaustion(self):
        from php.walk_pair_online import Coupled

        # The first attempt in this live draw rejects. With limit one
        # only the terminal probes follow. No FIX or second job exists.
        device = Coupled(7, 2e-4, 4024, limit=1)
        result = device.run()
        self.assertTrue(result["exhausted"])
        self.assertEqual(device.next_row, 3921)
        self.assertIn("X 3920", device.trace)
        issues = device.verified["computer"]["issues"]
        self.assertEqual(len(issues), 35)
        self.assertEqual(issues[-1][1:3], [34, 1])
        self.assertEqual(len(device.verified["issue"]["rounds"]), 3920)
        self.assertFalse(any(line.startswith("F ") for line in device.trace))

    def test_no_outward_gate_on_exhaustion(self):
        from php.walk_pair_online import Coupled
        from php.walk_pair_program import JUST_IN_TIME

        device = Coupled(7, 2e-4, 4024, limit=1, program=JUST_IN_TIME)
        result = device.run(record=False)
        self.assertTrue(result["exhausted"])
        self.assertEqual(result["cx_count"], 0)
        self.assertEqual(device.verified["computer"]["issues"][-1][4:], [0, 0, 0])
        self.assertNotIn("CX", result["rtl"]["machine"]["templates"])

    def test_fail_closed(self):
        from php.walk_pair_stream import execute
        from php.walk_address import compile_gate

        header = f"{compile_gate('CX', 0, 4).hex()} 1 1\n0\n"
        for source, args in [
            (header, ["+FLIP_HEADER"]),
            ("f" + header[1:], []),
            (header + "1 " + "0 " * 15, []),  # previous output at t=0
            (header + "0 " * 8 + "8" + "0" * 63 + " " + "0 " * 7, []),  # padding
        ]:
            with self.assertRaisesRegex(ValueError, "machine error"):
                execute(source, *args, sim="verilator")

    def test_cut_cancellation_and_conditional_frame(self):
        from php.walk_pair_stream import execute
        from php.walk_pair_wiring import stimulus

        r = next(r for r in archive() if r["id"] == "repair")
        # One shared INIT/NARROW report twice (cancels), plus the FIX
        # singleton with X4 before the S decision, tripping the frame mux.
        reports = [26761, (2 << 20) + 1, (72 << 20) + 1964]
        inputs = (
            f"{r['rtl']['program']} 1 1 3\n"
            + "".join(f"{v:x}\n" for v in reports)
            + "0\n" * 16
            + "1\n"
        )
        lines = execute(stimulus(r, inputs), "+GAP=17", sim="verilator")
        self.assertEqual(len([line for line in lines if line.startswith("H ")]), 1)
        self.assertIn("J 3984 1", lines)
        self.assertIn("B 4144 35 560 0 0 0", lines)
        self.assertIn("F 230", lines)
