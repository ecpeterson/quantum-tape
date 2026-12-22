"""Check actual station pulses, strict postselection and retry boundaries."""

from dataclasses import replace
from importlib.util import find_spec
from shutil import which
import unittest

HAVE = all(find_spec(m) for m in ("numpy", "stim", "pymatching"))
RTL = which("iverilog") and which("vvp")
if HAVE:
    import stim
    from php.walk_circuit import checks
    from php.walk_lake_cultivation_install import installed
    from php.walk_lake_cultivation_source import Source, decode
    from php.walk_lake_cultivator_rtl import Cultivator, compile_station, pin_rows


def _native(slot):
    """Decode a local address directly into MSC-LS coordinates."""
    panel, cell = divmod(slot, 128)
    x, col = divmod(cell, 8)
    return x, panel * 16 + 2 * col + x % 2


def _commands(word):
    names = {1: "I", 2: "R", 3: "RX", 4: "M", 5: "MX", 24: "T", 25: "T_DAG"}
    row = {}
    for slot in range(256):
        op = (word >> (5 * slot)) & 31
        if op in names:
            row[_native(slot)] = names[op]
        elif 6 <= op <= 13:
            kind, direction = divmod(op - 6, 4)
            x, y = _native(slot)
            dx, dy = ((-1, -1), (-1, 1), (1, -1), (1, 1))[direction]
            row[x, y] = ("target" if kind else "CX", (x + dx, y + dy))
        elif op:
            raise ValueError(f"unknown gate {op}")
    return row


def _reference():
    """Read every gate and report in native coordinates from the .stim fixture."""
    source = installed()
    live, row = set(), {}
    layers, taps = [], []
    for op in source.body:
        if op.name in ("QUBIT_COORDS", "DETECTOR"):
            continue
        if op.name == "TICK":
            if not op.tag:
                row.update((q, "I") for q in live - row.keys())
                layers.append(row)
                row = {}
            elif op.tag == "Check T" and len(layers) == 35:
                live.remove((6, 14))
            continue
        qs = [source.coords[t.value] for t in op.targets_copy()]
        if op.name == "CX":
            for a, b in zip(qs[::2], qs[1::2], strict=True):
                row[a], row[b] = ("CX", b), ("target", a)
            continue
        for q in qs:
            row[q] = {"S_DAG": "T", "S": "T_DAG"}.get(op.name, op.name)
            if op.name in ("R", "RX"):
                live.add(q)
            elif op.name in ("M", "MX"):
                live.remove(q)
                taps.append((len(layers), q))
    return layers, taps


@unittest.skipUnless(HAVE, "walking dependencies")
class StationTests(unittest.TestCase):
    def test_reject_miscompiled_phases_and_pins(self):
        i = installed()
        wrong = stim.Circuit(str(i.body).replace("S_DAG ", "S ", 1))
        with self.assertRaisesRegex(ValueError, "T/T-dagger"):
            compile_station(replace(i, body=wrong))
        program = compile_station(i)
        for record in (-1, 1 << 304, [0] * 303, [0] * 304 + [1], [2] + [0] * 303):
            with self.assertRaises(ValueError):
                pin_rows(record, program.taps)

    @unittest.skipUnless(RTL, "Icarus Verilog")
    def test_every_pulse_and_report(self):
        with Cultivator() as hw:
            hw.start(1)
            hw.attempt([0] * 304)
            layers, taps = _reference()
            self.assertEqual(len(layers), 77)
            self.assertEqual([_commands(g) for g in hw.last_gates], layers)
            self.assertEqual([(t, _native(s)) for t, s in hw.program.taps], taps)

    @unittest.skipUnless(RTL, "Icarus Verilog")
    def test_noise_and_face_alignment(self):
        src = Source(1)
        with Cultivator() as hw:
            for p, strike in [(0, False), (3e-5, True), (3e-5, False)] + [(1e-3, False)] * 5:
                trial = src.sample(p, strike=strike)
                hw.start(1)
                r = hw.attempt(trial.reports)
                expected = decode(trial.reports)
                self.assertEqual(r, dict(accepted=expected.accepted, exhausted=not expected.accepted,
                                         tick=128, isolated=0, frame=expected.frame,
                                         face=expected.face, detectors=expected.detectors))
                self.assertEqual(hw.last_mask, sum(
                    ((expected.face >> j) & 1) << (8 * (x // 2) + y // 2)
                    for j, (x, y) in enumerate(sorted(checks(7)))))

    @unittest.skipUnless(RTL, "Icarus Verilog")
    def test_retry_and_voted_decision(self):
        with Cultivator() as hw:
            for limit in (0, -1, 256, True):
                with self.assertRaises(ValueError):
                    hw.start(limit)
            hw.start(3)
            # A single faulty rail sees acceptance where two see rejection.
            self.assertEqual(hw.attempt(1, upset=True), dict(
                accepted=False, exhausted=False, tick=128, isolated=2, detectors=1, frame=0, face=0))
            # Flip only the very last incoming bit. No extra cycle to sample it.
            r = hw.attempt(1 << 303)
            self.assertEqual(r["detectors"], decode(1 << 303).detectors)
            self.assertFalse(r["accepted"] or r["exhausted"])
            self.assertEqual(hw.attempt(0), dict(
                accepted=True, exhausted=False, tick=384, isolated=2, detectors=0, frame=0, face=0))
            with self.assertRaises(RuntimeError):
                hw.attempt(0)
            hw.start(2)
            self.assertFalse(hw.attempt(1)["exhausted"])
            self.assertTrue(hw.attempt(1)["exhausted"])
            hw.start(1)
            self.assertTrue(hw.attempt(0, upset=True)["accepted"])
            hw.start(1)
            with self.assertRaisesRegex(RuntimeError, "quorum"):
                hw.attempt(0, upset=3)
