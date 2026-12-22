"""Accepted PORT layer order, wait cuts, packet signs and meter clears."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

from tests.test_walk_lake_layers_rtl import HAVE, SLOTS, layers

if HAVE:
    from php.walk_lake_aperture import PAIR, rendezvous
    from php.walk_lake_flow_check import parallel_pairs
    from php.walk_lake_program import CX04, ROUTES, Clifford, Image, pack_sequence
    from php.walk_lake_rom import write_rom
    from php.walk_lake_rtl import layer_ops

ROOT = Path(__file__).resolve().parents[1]


def _groups(right):
    """Keep the companion together with the ordinary local contact."""
    for _, ops, masks in layers("PORT", right):
        if PAIR in ops:
            pair_bit = 3 * SLOTS.index("W5") + 2
            pair = masks.pop(pair_bit)
            yield [op for op in ops if op != PAIR], masks
            yield [PAIR], {pair_bit: pair}
        else:
            yield ops, masks


@unittest.skipUnless(HAVE and which("iverilog") and which("vvp"), "walk extras and Icarus")
class FlybyControlTests(unittest.TestCase):
    def test_default_forward_cli(self):
        from php.walk_lake_gallery import compile_examples

        with TemporaryDirectory() as tmp:
            request = Path(tmp, "direct-raw.lake")
            request.write_bytes(compile_examples()["direct-raw"])
            command = [sys.executable, "-B", "-m", "php.walk_lake_pair", request]
            rejected = subprocess.run([*command, "--timing", "fast"], cwd=ROOT,
                                      capture_output=True, text=True)
            self.assertEqual(rejected.returncode, 2)
            self.assertIn("--flyby", rejected.stderr)
            data = subprocess.check_output(
                [*command, "--flyby", "--seed", "29"], cwd=ROOT, text=True,
            )
            summary = json.loads(data)
        self.assertEqual(summary["timing"], "fast")
        self.assertEqual(summary["terminal_tick"], 4032)
        self.assertTrue(summary["released"])

    def test_flyby_program_cli(self):
        # Delay the factory with a legal Clifford prefix. At the next
        # handoff the two modules have just missed the port and the
        # alignment wait is too long for one ten-bit row command.
        prefix = Clifford((("SWAP", 1, 4), ("SWAP", 1, 4), ("SWAP", 2, 3)))
        wire = pack_sequence(op.to_bytes() for op in (prefix, Image.bind(limit=3)))
        with TemporaryDirectory() as tmp:
            request = Path(tmp, "program.lake")
            trace = Path(tmp, "trace.json")
            request.write_bytes(wire)
            command = [sys.executable, "-B", "-m", "php.walk_lake_pair", request, "--flyby"]
            clash = subprocess.run([*command, "--continuous"], cwd=ROOT,
                                   capture_output=True, text=True)
            self.assertEqual(clash.returncode, 2)
            self.assertIn("--flyby", clash.stderr)
            data = subprocess.check_output(
                [*command, "--timing", "standard", "--p", "0", "--seed", "4", "--trace", trace],
                cwd=ROOT, text=True,
            )
            summary = json.loads(data)
            trace_data = json.loads(trace.read_text())
        self.assertEqual(trace_data["summary"], summary)
        self.assertEqual(summary["timing"], "standard")
        self.assertIn("control", summary["rtl"])
        self.assertTrue(summary["released"])
        self.assertEqual(summary["residual"], 0)
        self.assertEqual(summary["flyby"]["lengths"], [8, 8, 9, 9])
        port, = summary["flyby"]["apertures"]
        self.assertEqual((port["wait"], port["join"]), (1032, 233632))
        self.assertEqual((port["split"], port["guard"]), (233648, 233976))
        slots = [trace_data["life"][i]["slot"] for i in port["ids"]]
        self.assertEqual(slots, ["W5", "D5"])

    def test_all_port_routes_and_alignment_phases(self):
        companions = [r for l, r in parallel_pairs() if l == "PORT"]
        self.assertEqual(len(companions), 32)
        with TemporaryDirectory() as tmp:
            write_rom(Path(tmp, "walk_lake_layers.hex"))
            for d in (7, 9, 17):
                pitch = 2 * (d + 1)
                # Each PORT begins with one preparation and one full
                # join with guard. Hit and just miss the rendezvous.
                cases = [
                    (right, (58 * pitch - 3 * 328 + late) % (72 * pitch))
                    for right in companions for late in (0, 2)
                ]
                # Every legal even cut at d7, including multi-command waits.
                if d == 7:
                    cases.extend(("WAIT", t) for t in range(0, 72 * pitch, 2))
                stimuli = []
                for i, (right, start) in enumerate(cases):
                    route = {"WAIT": None, "CX": CX04}.get(right, right)
                    stimuli.append(f"{ROUTES.index(route)} {start} {317+i}\n")
                Path(tmp, "cases.txt").write_text("".join(stimuli))
                top = "walk_lake_flyby_control_tb"
                subprocess.run(
                    ["iverilog", "-g2012", "-DWALK_LAKE_FLYBY",
                     "-s", top, f"-P{top}.D={d}", "-o", "sim",
                     *(ROOT / f"rtl/walk_lake_{file}.sv"
                       for file in ("system", "layers", "program", "frames")),
                     ROOT / f"tests/{top}.sv"],
                    cwd=tmp, check=True,
                )
                rows = subprocess.check_output(["vvp", "sim"], cwd=tmp, text=True)
                stream = iter(rows.splitlines())
                for right, start in cases:
                    self._check(stream, right, start, pitch)
                self.assertIsNone(next(stream, None))

    def _check(self, stream, right, now, pitch):
        packet = [0, 0]
        for ops, masks in _groups(right):
            if ops == [PAIR]:
                join = rendezvous(now, pitch)
                while now < join:
                    tag, t, n = next(stream).split()
                    self.assertEqual((tag, int(t)), ("A", now))
                    self.assertTrue(0 < int(n) <= 1023 and int(n) % 2 == 0)
                    now += int(n)
                self.assertEqual(now, join)
            if ops:
                tag, t, *fields = next(stream).split()
                self.assertEqual((tag, int(t)), ("L", now))
                kind, count, word = (int(v, 16) for v in fields)
                self.assertEqual(list(layer_ops(kind, count, word)), ops)
                now += 328 + (0 if not kind else pitch if ops == [PAIR] else 328)
            else:
                now += -now % (7 * pitch)
            tag, t, *fields = next(stream).split()
            self.assertEqual((tag, int(t)), ("F", now))
            word, f, d, clear = (int(v, 16) for v in fields)
            self.assertEqual(clear, sum(1 << k for k in masks))
            delta = [0, 0]
            for bit, (side, contribution) in masks.items():
                if word >> bit & 1:
                    delta[side] ^= contribution
            self.assertEqual([f, d], delta)
            packet[0] ^= f
            packet[1] ^= d
        tag, t, f, d = next(stream).split()
        self.assertEqual((tag, int(t), int(f, 16), int(d, 16)), ("P", now, *packet))
