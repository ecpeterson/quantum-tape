"""Exercise the B instruction rail independently of decoding and cultivation."""
from pathlib import Path
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest
from zlib import crc32

from php.walk_lake_program import When, compile_h, compile_parity_t


# Stage IDs are also an interface to decoder and acquisition traces.
BELL, MY, RETIRE, H_LAUNCH, H_READ = 6, 14, 17, 21, 25
ROOT = Path(__file__).resolve().parents[1]
T = compile_parity_t(supply="cultivated", direct=True, limit=3)
TDG = compile_parity_t(supply="cultivated", direct=True, limit=2, inverse=True)
H = (compile_h(2),)


def seal(body):
    return body + crc32(body).to_bytes(4, "big")


def program(ops, phase=5, prefetch=True):
    # Build even malformed B envelopes with the ordinary packet encoder.
    header = bytes([0xB0 | (len(ops)-1), 0xB0 | phase | (int(prefetch) << 6)])
    return seal(header + b"".join(op.to_bytes() for op in ops))


def stimulus(wire, attempts=1, bases=0, mode=1, trim=0):
    payload = int.from_bytes(wire, "big") >> trim
    return f"{mode} {8*len(wire)-trim} {payload:x} {attempts:x} {bases:x}\n"


def run(stimuli, phase=5):
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "cases"
        path.write_text("".join(stimuli))
        binary = Path(tmp) / "controller"
        subprocess.run([
            "iverilog", "-g2012", "-DWALK_LAKE_PIPELINE", "-Irtl", "-o", binary,
            "-s", "walk_lake_pipeline_control_tb",
            f"-Pwalk_lake_pipeline_control_tb.DATA_PHASE={phase}",
            "rtl/walk_lake_pipeline_control.sv", "tests/walk_lake_pipeline_control_tb.sv",
        ], cwd=ROOT, check=True)
        lines = subprocess.check_output(["vvp", binary, f"+INPUT={path}"], text=True)
    results, events = [], []
    for line in lines.splitlines():
        kind, *values = line.split()
        event = (kind, *map(int, values))
        if kind == "D":
            results.append((events, event[1:]))
            events = []
        else:
            events.append(event)
    if events or len(results) != len(stimuli):
        raise AssertionError("incomplete testbench transcript")
    return results


@unittest.skipUnless(which("iverilog") and which("vvp"), "Icarus Verilog")
class PipelineControlTests(unittest.TestCase):
    def test_loader_fails_closed(self):
        wire = program(T + H + TDG)
        cases = []
        for bit in range(len(wire)*8):
            bad = bytearray(wire)
            bad[bit//8] ^= 1 << (bit%8)
            cases.append(stimulus(bad, mode=0))
        for index, mask in ((0, 1), (0, 16), (1, 16), (1, 32), (1, 128), (5, 1), (16, 1)):
            bad = bytearray(wire[:-4])
            bad[index] ^= mask
            cases.append(stimulus(seal(bad), mode=0))
        for bad in (program(H + T), program(T[:-1] + (When(1, "Z", 1),)),
                    program(T, phase=4), wire[:-1], wire + b"\x00"):
            cases.append(stimulus(bad, mode=0))
        cases.append(stimulus(wire, mode=0, trim=1))
        self.assertEqual(run(cases), [([], (0, 0, 1, 0, 0))] * len(cases))

    def test_station_edges(self):
        wire = program(T + H + TDG)
        # Request 5 succeeds on its second lap during the last H read.
        compressed = stimulus(wire, 1 | 2<<10, 0x21)
        one_at_a_time = stimulus(wire, 1 | 2<<10, 0x21, mode=2)
        a, b = run([compressed, one_at_a_time])
        self.assertEqual(a, b)
        events, end = a
        self.assertEqual(end, (14224, 1, 0, 0, 0))
        self.assertEqual([e for e in events if e[0] != "A"], [
            ("S", 0, 0, 3), ("V", 0, 128, 1, 0),
            ("S", 5, 9088, 2), ("V", 5, 9216, 0, 0), ("V", 5, 9344, 1, 0),
        ])
        # MY and Y+ always run for one full pitch.
        self.assertEqual([(e[2], e[3], e[4]) for e in events
                          if e[0] == "A" and e[2] in (MY, H_LAUNCH)], [
            (MY, 3424, 16), (H_LAUNCH, 4576, 16), (H_LAUNCH, 6320, 16),
            (H_LAUNCH, 8032, 16), (MY, 13792, 16),
        ])

    def test_all_reset_offsets_and_prefetch(self):
        for phase in range(9):
            cases = [stimulus(program(T + H + H + TDG, phase, early), 3 | 2<<12, 1<<6)
                     for early in (False, True)]
            for early, (events, end) in enumerate(run(cases, phase)):
                self.assertEqual(end[1:], (1, 0, 0, 0))
                spans = [e[1:] for e in events if e[0] == "A"]
                self.assertEqual([(q, inv, last) for q, s, _, _, _, inv, last, _ in spans
                                  if s == RETIRE], [(0, 0, 0), (4, 0, 0), (5, 0, 0), (6, 1, 1)])
                self.assertEqual([q for q, s, *_ in spans if s == MY], [6])
                self.assertEqual([leg for _, s, _, _, leg, *_ in spans if s == H_LAUNCH],
                                 [0, 1, 2] * 2)
                for _, stage, t, n, leg, *_ in spans:
                    if stage == BELL:
                        # Physical W5 occupies panel 6 on the factory strip.
                        self.assertEqual(((t + 16*6) % 128, (t + 16*(4+phase)) % 144), (0, 0))
                    if stage in (MY, H_LAUNCH):
                        cut = t if stage == MY else t+n
                        slot = 4 if stage == MY else 2 if leg == 1 else 3
                        self.assertEqual((cut + 16*(slot+phase)) % 144, 112)
                    if stage == RETIRE:
                        self.assertEqual(t % 112, 0)
                trigger = next(t for q, s, t, _, leg, *_ in spans if q == 5 and
                               (s == H_READ and leg == 2 if early else s == RETIRE))
                self.assertIn(("S", 6, (trigger+127)//128*128, 2), events)

    def test_maximum_length(self):
        t1 = compile_parity_t(supply="cultivated", direct=True, limit=1)
        train, many_h = run([stimulus(program(t1*4), 0x01010101), stimulus(program(T+H*12))])
        for (events, end), retired in ((train, [0, 4, 8, 12]), (many_h, [0, *range(4, 16)])):
            self.assertEqual(end[1:], (1, 0, 0, 0))
            self.assertEqual([e[1] for e in events if e[0] == "A" and e[2] == RETIRE], retired)

    def test_exhaustion_and_faults(self):
        wire = program(T + TDG)
        cold, early, overrun, contradictory, abort = run([
            stimulus(wire, 0), stimulus(wire, 1),
            *(stimulus(wire, mode=mode) for mode in (3, 4, 5)),
        ])
        self.assertEqual(cold[1], (384, 1, 0, 0, 1))
        self.assertEqual(early[1], (3808, 1, 0, 0, 1))
        self.assertEqual({e[1] for e in early[0] if e[0] == "A"}, {0})
        self.assertEqual(overrun[1], (0, 0, 1, 0, 0))
        self.assertEqual(contradictory[1], (128, 0, 1, 0, 0))
        self.assertEqual(abort[1], (128, 1, 0, 1, 0))
