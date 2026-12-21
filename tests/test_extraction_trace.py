"""Check physical Steane extraction records against the executed trajectory."""

from copy import deepcopy
import json
import unittest

from php.circuit import Circuit
from php.s4_3_gadgets import Gadgets
from php.s4_3_steane import GATES_PER_NODE
from php.s5_3_system import run


class ExtractionTraceTests(unittest.TestCase):
    def assert_replay(self, code, record, plane, checks):
        """Rebuild the ideal sample and the noisy decoder's exact input."""
        for value in record.values():
            for mask in value if isinstance(value, list) else [value]:
                self.assertEqual(mask, hex(int(mask, 16)))
        word = int(record["word"], 16)
        measured = word ^ int(record.get("flips", "0x0"), 16)
        ideal = measured ^ int(record["coupled"][plane], 16)
        self.assertEqual(code.recover(ideal), 0)
        logic = int(record.get("logic", "0x0"), 16)
        replay = []
        repair = code.recover(word, fault=logic, trace=replay)
        self.assertEqual(record["repair"], hex(repair))
        if code.levels >= 3:
            replay = [c for c in replay if c["syndrome"] or c["correction"]]
        self.assertEqual(checks, replay)

    def test_faults_before_and_after_both_transversal_gates(self):
        # Different sites deliberately affect both planes. In particular,
        # output faults on data are too late to affect the present syndrome.
        faults = [
            "0:q:x.prepare:2:Y", "0:q:x.ancilla:3:Y", "0:q:x.extract:4:Y",
            "0:q:x.measure:5:X", "0:q:x.logic:23:X", "0:q:x.correct:6:Y",
            "0:q:z.prepare:5:Y", "0:q:z.ancilla:4:Y", "0:q:z.extract:3:Y",
            "0:q:z.measure:2:X", "0:q:z.logic:29:X", "0:q:z.correct:1:Y",
        ]
        g = Gadgets(["q"], faults=faults)
        g.x[0], g.z[0] = 1, 2
        correction, checks = g.recover(0, trace=True)
        g.loc.finish()
        x, z = g.last_recovery
        self.assertEqual(correction, (1, 68))
        self.assertEqual(x, dict(prepared=["0x4", "0x4"], coupled=["0xd", "0xc"],
                                 data=["0x11", "0x16"], word=hex(checks[0][0]["input"]),
                                 flips="0x20", logic=hex(1 << 23), repair="0x1",
                                 after=["0x50", "0x56"]))
        self.assertEqual(z, dict(prepared=["0x20", "0x20"], coupled=["0x30", "0x66"],
                                 data=["0x78", "0x5e"], word=hex(checks[1][0]["input"]),
                                 flips="0x4", logic=hex(1 << 29), repair="0x44",
                                 after=["0x7a", "0x18"]))
        self.assertEqual(g.frame(0), (0x7a, 0x18))
        self.assert_replay(g.code, x, 0, checks[0])
        self.assert_replay(g.code, z, 1, checks[1])

    def test_high_leaf_and_high_logic_indices_survive_json(self):
        for level in (2, 3, 4):
            n = 7**level
            root_flip = GATES_PER_NODE * ((n - 1) // 6 - 1) + 23
            inner_parity = GATES_PER_NODE * (n // 7 - 1) + 35
            faults = ["0:q:x.prepare.encode:0:Z", "0:q:z.prepare.encode:0:X",
                      f"0:q:x.measure:{n-1}:X", f"0:q:z.measure:{n-2}:X",
                      f"0:q:x.logic:{root_flip}:X", f"0:q:z.logic:{inner_parity}:X"]
            g = Gadgets(["q"], levels=level, faults=faults)
            correction, checks = g.recover(0, trace=True)
            g.loc.finish()
            x, z = json.loads(json.dumps(g.last_recovery))
            self.assertEqual(x["prepared"], ["0x0", hex(g.code.mask)])
            self.assertEqual(z["prepared"], [hex(g.code.mask), "0x0"])
            self.assertEqual(x["flips"], hex(1 << (n - 1)))
            self.assertEqual(z["flips"], hex(1 << (n - 2)))
            self.assertEqual(x["logic"], hex(1 << root_flip))
            self.assertEqual(z["logic"], hex(1 << inner_parity))
            self.assertEqual([x["repair"], z["repair"]], list(map(hex, correction)))
            self.assert_replay(g.code, x, 0, checks[0])
            self.assert_replay(g.code, z, 1, checks[1])

    def test_only_payload_visit_is_retained(self):
        circuit = Circuit.parse("QUBITS 1\nH 0")
        # The active register at station 2 changes on the second lap.
        faults = ["2:q0:move1:1:Y", "2:H0:x.ancilla:3:X",
                  "19:H0:gate:0:X", "19:q0:x.ancilla:4:X"]
        result = run(circuit, trace=True, faults=faults)
        track = result.tracks[0]
        self.assertEqual((track[2]["register"], track[19]["register"]), ("q0", "H0"))
        self.assertEqual(track[2]["recovery"][0]["coupled"][0], "0x2")
        self.assertEqual(track[19]["recovery"][0]["coupled"][0], "0x1")
        for visits in result.tracks:
            for visit in visits:
                x, z = visit["recovery"]
                self.assertEqual([x["repair"], z["repair"]], visit["correction"])
                self.assertEqual(z["after"], visit["after"])
                self.assertEqual(x["data"], visit["before"])
                self.assertEqual(z["data"], x["after"])
        bare = run(circuit, trace=True, levels=0)
        for visits in bare.tracks:
            for visit in visits:
                self.assertEqual(visit["recovery"], [])

    def test_no_resampling_or_mutation_while_tracing(self):
        kwargs = dict(levels=2, seed=718, physical_p=.01, logic_p=.02)
        traced = Gadgets(["a", "b"], trace=True, **kwargs)
        plain = Gadgets(["a", "b"], **kwargs)
        for tick in range(4):
            for g in (traced, plain):
                g.loc.tick = tick
                g.move(0)
                g.h(1)
                g.cs(1, 0)
            correction, checks = traced.recover(0, trace=True)
            self.assertEqual(correction, plain.recover(0)[0])
            saved = deepcopy(traced.last_recovery)
            for plane, record in enumerate(saved):
                self.assert_replay(traced.code, record, plane, checks[plane])
            self.assertEqual(traced.recover(1), plain.recover(1))
            self.assertEqual(saved, traced.last_recovery)
            self.assertEqual(traced.stats, plain.stats)
            self.assertEqual(traced.rng.getstate(), plain.rng.getstate())
            self.assertEqual(traced.loc.rng.getstate(), plain.loc.rng.getstate())
            self.assertEqual(traced.state.probabilities(), plain.state.probabilities())
            for i in (0, 1):
                self.assertEqual(traced.frame(i), plain.frame(i))
                self.assertEqual(traced.bloch(i), plain.bloch(i))
