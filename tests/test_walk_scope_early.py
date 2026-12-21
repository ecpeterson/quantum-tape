"""Check the 35-lap scope at the Y handoff and the two distinct T deadlines."""

import json
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

BUILD = Path(__file__).resolve().parents[1] / "build"
HAVE = all(find_spec(name) for name in ("numpy", "stim", "pymatching"))
if HAVE:
    from php.walk_blind import _signs
    from php.walk_bus import enables
    from php.walk_dual_records import packet
    from php.walk_factory import Controller
    from php.walk_lap import name
    from php.walk_program import early_y_program
    from php.walk_scope import _check_launches
    from php.walk_scope_chip import _physical
    from php.walk_scope_wire import _controller, wire


@unittest.skipUnless(HAVE, "requires walking dependencies")
class EarlyScope(unittest.TestCase):
    def test_physical_overlay(self):
        early = list(_physical(7, "T+Y"))
        self.assertEqual(early[:96], list(_physical(7, "T"))[:96])
        self.assertEqual(early[96:], list(_physical(7, "WAIT+Y"))[96:])
        active = [(r, k) for r, g in enumerate(early)
                  for k, sites in enumerate(g["sourceLayers"]) if sites]
        self.assertEqual(active[0], (103, 1))

    def test_two_deadlines(self):
        # Synthetic monitor packets. On the first T a decoded sign changes
        # J before the final Y sign and full packet have arrived.
        trace, partial, commits = [], [], []
        ctl = Controller()
        for lap, req in enumerate(early_y_program(), 1):
            key = ctl.choose(req.name), req.source, req.wait_for
            raw = [0] * 14
            raw[13] = int(lap == 3)
            decoded = raw.copy()
            decoded[10] = int(lap == 3)
            ctl.latch(key[0], _signs(key, decoded))
            row = dict(lap=lap, template=name(*key), raw=raw, decoded=decoded, x=ctl.x, z=ctl.z,
                       checks=ctl.checks or 0, need_s=bool(ctl.need_s), events=0)
            trace.append(row)
            partial.append([0] * 111 + [raw[13] << 13])
            offset = 95 if req.name.startswith("FIX") else 50
            commits.append(dict(row, dispatch=(lap-1)*112 + offset, commit=lap*112 + 161,
                                accept=int(ctl.checks == 0)))
        report = dict(d=7, early_y=True, overlap=True, macro="NARROW", idle=0, p=0,
                      first=dict(trace=trace, accepted=ctl.checks == 0))
        comparison = packet(report)
        self.assertEqual(comparison["fork"]["terms"], [(3, 10, 1)])
        with patch("php.walk_scope_wire._support_times", return_value=dict(ambiguity=14, direct=13)):
            laps = _controller(7, trace, commits, [None]*35, partial, early_y=True)
        triggers = [f for f in laps if f["op"] == "T+Y"]
        self.assertEqual([f["decision"]["spare"] for f in triggers], [32, 16, 0, 24, 8]*3)
        for f in triggers:
            t = f["start"]
            d = f["decision"]
            self.assertEqual((d["capture"], d["dispatch"], d["start"]), (t+93, t+95, t+112))
            self.assertEqual((f["retire"], f["capture"], f["commit"]), (t+119, t+160, t+161))
        self.assertEqual(laps[2]["decision"]["j"], 1)
        self.assertEqual(laps[2]["y"], 1)
        self.assertEqual(laps[32]["decision"]["start"], 35*112)
        for f in laps:
            f["controls"] = [enables(int(f["code"], 2), r, 7) for r in range(112)]
        dock = dict(launches=[dict(lap=i, clock=i*112 + 95, j=int(i == 3),
                                  correction=int(i == 3), source=7*int(i == 3))
                              for i in range(3, 32, 2)])
        wires = dict(laps=laps, d=7)
        _check_launches(wires, dock)
        dock["launches"][0]["source"] = 0
        with self.assertRaisesRegex(ValueError, "T lap 3"):
            _check_launches(wires, dock)

    def test_recorded_launches(self):
        for stem in ("early-low7", "early-noisy7"):
            folder = BUILD / "walk-rtl/early" / stem
            if not (folder / "dock.json").exists():
                self.skipTest("generate the two early RTL recordings")
            shot = json.loads((BUILD / (stem + ".json")).read_text())
            data = wire(shot, folder)
            self.assertEqual(data["clocks"], 4148)
            self.assertEqual(len(data["laps"]), 35)
            for f in data["laps"]:
                f["controls"] = [enables(int(f["code"], 2), r, 7) for r in range(112)]
            _check_launches(data, json.loads((folder / "dock.json").read_text()))
