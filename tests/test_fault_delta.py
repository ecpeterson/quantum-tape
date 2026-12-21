"""Trace one selected fault through a compiled group, then remove only it."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

from php.circuit import Circuit
from php.experiments import EXAMPLES, system_experiment
from php.s4_3_steane import encoder
from php.s6_5_encoded import encoded_grid


@unittest.skipUnless(shutil.which("node"), "Node.js is optional for visualization tests")
class FaultDeltaTests(unittest.TestCase):
    def test_conditional_replay(self):
        program = Circuit.parse((EXAMPLES / "broadcast.phpq").read_text())
        cases = []
        for level, fast in ((1, True), (1, False), (2, True), (0, True)):
            opts = dict(levels=level, broadcast=fast, seed=7)
            clean = encoded_grid(program, **opts)["physical"]
            # These simultaneous locations live in independent groups.
            # Re-evaluate each affected group against the no-fault shot.
            probes = [(3, "q13:x.prepare:1:Z"), (1, "q5:z.correct:0:X"),
                      (2, "q9:x.measure:0:X"), (4, "q17:x.logic:35:X"),
                      (5, "q21:move1:0:Y")] if level else []
            faults = ["265:" + raw for _, raw in probes]
            if level == 1 and fast:
                faults.append("511:i1b:swap.727.2.d:0:X")
            actual = encoded_grid(program, faults=faults, **opts)["physical"]
            cases.append(dict(**opts, lanes=7**level,
                              pairs=[[raw, actual[265][i], clean[265][i]]
                                     for i, raw in probes],
                              bell=actual[511][1], cleanBell=clean[511][1],
                              measure=actual[511][10], cleanMeasure=clean[511][10],
                              fix=actual[515][0], memory=clean[265][3]))

        def ring(faults):
            r = system_experiment(Circuit.parse((EXAMPLES / "interference.phpq").read_text()),
                                  levels=1, seed=7, full=True, faults=faults,
                                  physical_p=0, logic_p=0, p=0)
            ticks = {18, 38, 58, 81}
            tracks = [[e if e["tick"] in ticks else None for e in track] for track in r["tracks"]]
            return dict(tracks=tracks, **{k: r[k] for k in (
                "width", "ticks", "levels", "lanes", "broadcast", "pins")})

        selected = ["18:q0:move1:2:Y", "38:T0:logic:35:X",
                    "58:CS.a0:cx1:3:Y", "81:meter:measure:4:X"]
        # A changed phase branch can alter later logical measurements.
        # Keep the same branch when comparing the destructive meter.
        data = dict(encoder=encoder(), cases=cases, selected=selected,
                    ring=ring(selected), reference=ring([]), meter=ring(selected[:-1]))
        subprocess.run(["node", Path(__file__).with_name("fault_delta.cjs")],
                       input=json.dumps(data), text=True, timeout=30, check=True)

    def test_grid_trail(self):
        program = Circuit.parse((EXAMPLES / "broadcast.phpq").read_text())

        def grid(levels, faults, ticks):
            r = encoded_grid(program, seed=7, levels=levels, faults=faults)
            return dict(events=[e for e in r["events"] if e["tick"] in ticks],
                        physical={t: r["physical"][t] for t in ticks},
                        **{k: r[k] for k in ("levels", "lanes", "broadcast", "side", "slots")})

        run = grid(1, ["265:q13:z.correct:0:X", "357:q1:t.logic:35:X",
                       "475:o3b:cx:2:Y", "495:i1b:swap.727.2.d:0:X",
                       "511:m.o2b:logic:35:X"],
                   {265, 269, 357, 475, 479, 495, 499, 503, 511, 515})
        # Without concatenation a single X before the Bell CNOT flips
        # both outgoing ZZ reports. They cancel at the final XOR.
        bare = grid(0, ["495:i1a:h:0:X"], {495, 499})
        subprocess.run(["node", Path(__file__).with_name("grid_trail.cjs")],
                       input=json.dumps(dict(encoder=encoder(), run=run, bare=bare)),
                       text=True, timeout=30, check=True)
