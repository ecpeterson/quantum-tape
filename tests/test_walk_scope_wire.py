"""Scope tap identities and event timing, including cross-lap comparisons."""

import json
import unittest
from importlib.util import find_spec
from pathlib import Path

HAVE = all(find_spec(lib) for lib in ("stim", "pymatching", "numpy"))
BUILD = Path(__file__).resolve().parents[1] / "build"

if HAVE:
    import numpy as np

    from php.walk_blind import _packet
    from php.walk_meter_rtl import _key
    from php.walk_scope_wire import (
        STRIDE,
        _code,
        _meter,
        _relay,
        _verify_hit,
        _word,
        wire,
    )
    from php.walk_syndrome import SyndromeStream


@unittest.skipUnless(HAVE, "requires walking dependencies")
class TestScopeWire(unittest.TestCase):
    def test_broadcast(self):
        sites, parent = _relay(7)
        self.assertEqual(sites[0], [80, 0, 0])
        self.assertEqual(parent[0], -1)
        self.assertEqual(len(sites), 1792)
        self.assertEqual(_code(7, "T"), "001101")
        for i, (x, y, h) in enumerate(sites[1:], 1):
            px, py, k = sites[parent[i]]
            self.assertEqual(k + 1, h)
            self.assertEqual(abs(py - y), 1)
            self.assertIn((px - x) % 112, (1, 111))
            self.assertLessEqual(50 + h + 6, 112)
        self.assertEqual(max(h for _, _, h in sites), 56)

    def test_random_readouts(self):
        # Deliberately unphysical random readouts isolate indexing mistakes.
        rng = np.random.default_rng(42)
        stream = SyndromeStream(3)
        trace = []
        expected = []
        total = 0
        for op in ("INIT", "CX0", "T", "CHECK", "WAIT_OUT", "REJECT"):
            key = _key(op)
            rows = stream.begin(*key)
            rec = rng.integers(0, 2, size=sum(rows), dtype=np.uint8)
            cursor = 0
            for n in rows:
                fired = len(stream.push(rec[cursor : cursor + n]))
                expected.append(fired)
                total += fired
                cursor += n
            trace.append(
                dict(
                    template=op,
                    packed=np.packbits(rec, bitorder="little").tobytes().hex(),
                    raw=_packet(3, key, rec),
                    events=total,
                )
            )
        packets, detectors, count = _meter(3, trace)
        self.assertEqual(count, stream.summary()["detectors"])
        self.assertEqual([p[-1] for p in packets], [_word(r["raw"]) for r in trace])
        self.assertEqual(list(map(len, detectors)), expected)
        self.assertTrue(any(m >= STRIDE for _, _, ms in detectors[56] for m in ms))
        self.assertEqual(packets[2][4] & 1024, packets[2][-1] & 1024)
        with self.assertRaises(ValueError):
            _verify_hit([[1]], 0, [STRIDE])
        with self.assertRaises(ValueError):
            _verify_hit([[1]], 1, [0])

    @unittest.skipUnless(
        (BUILD / "walk-rtl/atlas-7-41271/trace.json").exists()
        and (BUILD / "atlas-7-41271.json").exists(),
        "generate physical traces with walk_hierarchy_demo",
    )
    def test_checked_recording(self):
        report = json.loads((BUILD / "atlas-7-41271.json").read_text())
        data = wire(report, BUILD / "walk-rtl/atlas-7-41271")
        self.assertEqual(
            (data["done"], data["frameDone"], data["replyAt"], data["reply"]),
            (14000, 14049, 14112, "1000"),
        )
        self.assertEqual(len(data["detectors"]), 13888)
        self.assertEqual(sum(map(len, data["detectors"])), 48339)
        for i, r in enumerate(data["laps"]):
            self.assertEqual(r["start"], 112 * (i + 1))
            self.assertEqual(r["correction"], r["raw"] ^ r["decoded"])
            self.assertEqual(r["capture"] - r["retire"], 41)
            if r["decision"]:
                self.assertEqual(r["decision"]["action"], data["laps"][i + 2]["op"])
                self.assertEqual(r["decision"]["dispatch"], r["commit"] + 1)
        self.assertEqual(data["laps"][6]["decision"]["spare"], 67)

    @unittest.skipUnless(
        (BUILD / "scope/chip.json").exists() and any((BUILD / "scope").glob("wire-*.json")),
        "generate the scope caches for the end-to-end check",
    )
    def test_chip_decoder_alignment(self):
        # Use only the recorded addresses here. No decoder-graph or meter
        # index tables can silently compensate for a shifted readout row.
        scope = BUILD / "scope"
        chip = json.loads((scope / "chip.json").read_text())
        checked = 0
        for path in scope.glob("wire-*.json"):
            w = json.loads(path.read_text())
            d, seed = w["d"], w["seed"]
            report_file = BUILD / f"atlas-{d}-{seed}.json"
            ca_file = scope / f"ca-{seed}.json"
            if not (chip["d"] == d and ca_file.exists() and report_file.exists()):
                continue
            ca = json.loads(ca_file.read_text())
            history = []
            for lap in json.loads(report_file.read_text())["first"]["trace"]:
                template = lap["template"]
                packed = np.unpackbits(
                    np.frombuffer(bytes.fromhex(lap["packed"]), dtype=np.uint8), bitorder="little"
                )
                raw = 0
                for step, row in enumerate(chip["lookup"][template]):
                    read = chip["kernels"][row["k"]]["read"]
                    sample = packed[row["start"] : row["start"] + len(read)].tolist()
                    history.append(sample)
                    taps = w["taps"][template][step]
                    raw ^= _word(sum(sample[m] for m in ms) & 1 for ms in taps)
                    if template != "PARK":
                        self.assertEqual(raw, w["laps"][lap["lap"] - 1]["partial"][step])
            self.assertEqual(len(history), len(w["detectors"]))
            for t, hits in enumerate(w["detectors"]):
                start, stop = ca["rows"][t][:2]
                self.assertEqual(len(hits), stop - start)
                offsets = set()
                for j, (index, const, terms) in enumerate(hits):
                    hit = ca["hits"][start + j]
                    self.assertEqual(hit[0], t)
                    offsets.add(hit[5] - index)
                    parity = sum(history[t - v // STRIDE][v % STRIDE] for v in terms) & 1
                    self.assertEqual(parity ^ const, 1)
                self.assertLessEqual(len(offsets), 1)
            checked += 1
        if not checked:
            self.skipTest("need at least one matching chip, wire and decoder capture")


if __name__ == "__main__":
    unittest.main()
