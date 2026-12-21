"""Physical events on paths other than the marked payload of a tape visit."""

from collections import Counter
import unittest

from php.circuit import Circuit
from php.s5_2_operations import compile_circuit
from php.s5_3_system import Ring, run


def visits(ring):
    return (e for track in ring.tracks for e in track)


class ParallelFaultTests(unittest.TestCase):
    def test_memory_placeholder_and_h_path_have_independent_recoveries(self):
        circuit = Circuit.parse("QUBITS 1\nH 0")
        # The H path holds padding on the first lap and the payload on the next.
        faults = ["2:q0:move1:1:Y", "2:H0:x.ancilla:3:X",
                  "19:H0:gate:0:X", "19:q0:x.ancilla:4:X"]
        result = run(circuit, trace=True, faults=faults)
        track = result.tracks[0]
        mem, gate = track[2], track[19]
        self.assertEqual(mem["register"], "q0")
        self.assertEqual(mem["correction"], ["0x2", "0x2"])
        self.assertEqual(mem["recovery"][0]["coupled"][0], "0x2")
        self.assertEqual(mem["faults"], ["q0:move1:1:Y", "H0:x.ancilla:3:X"])
        aux = mem["parallel"]["H0"]
        self.assertEqual(aux["faults"], ["H0:x.ancilla:3:X"])
        self.assertEqual(aux["recovery"][0]["coupled"][0], "0x8")
        self.assertEqual(aux["after"], ["0x8", "0x0"])
        # The next station sees the previous faulty correction, conjugated by H.
        carried = track[3]["parallel"]["H0"]
        self.assertEqual((carried["path"], carried["op"]), ("H", "H"))
        self.assertEqual(carried["faults"], [])
        self.assertEqual(carried["before"], ["0x0", "0x8"])
        self.assertEqual(carried["after"], ["0x0", "0x0"])
        self.assertEqual(gate["register"], "H0")
        self.assertEqual(gate["correction"], ["0x1", "0x0"])
        placeholder = gate["parallel"]["q0"]
        self.assertEqual((placeholder["path"], placeholder["op"]), ("mem", "I"))
        self.assertEqual(placeholder["faults"], ["q0:x.ancilla:4:X"])
        self.assertEqual(placeholder["recovery"][0]["coupled"][0], "0x10")
        self.assertNotIn("parallel", track[1])

    def test_both_cs_arms_and_nonrecovering_registers(self):
        circuit = Circuit.parse("QUBITS 1\nH 0")
        faults = ["1:meter:mr:0:Z", "4:H0:exit.H:0:Y", "9:edge:prepare:4:Z",
                  "9:CS.a0:x.measure:0:X", "9:CS.b0:t.gate:3:Z", "41:edge:prepare:4:Y"]
        result = run(circuit, trace=True, faults=faults)
        track = result.tracks[0]
        self.assertEqual(track[1]["faults"], ["meter:mr:0:Z"])
        self.assertEqual(track[4]["faults"], ["H0:exit.H:0:Y"])
        self.assertNotIn("parallel", track[4])  # H0 has already been discarded
        first = track[9]
        self.assertEqual(set(first["parallel"]), {"CS.a0", "CS.b0"})
        a, b = (first["parallel"][key] for key in ("CS.a0", "CS.b0"))
        self.assertEqual((a["op"], b["op"]), ("I", "CS"))
        self.assertEqual(a["faults"], ["CS.a0:x.measure:0:X"])
        self.assertEqual(a["recovery"][0]["flips"], "0x1")
        self.assertEqual(b["faults"], ["CS.b0:t.gate:3:Z"])
        self.assertEqual(len(b["injections"]), 2)
        self.assertIn("edge:prepare:4:Z", first["faults"])
        last = result.tracks[-1][-6]  # station 10 on the final lap
        self.assertEqual((last["tick"], last["station"]), (41, 10))
        self.assertEqual(last["faults"], ["edge:prepare:4:Y"])
        self.assertEqual(sum(len(e["faults"]) for e in visits(result)), len(faults))

    def test_fault_in_decoder_even_if_frame_unchanged(self):
        # The last parity XOR in a root decoder affects only its unused
        # readout bit. The fault still belongs to this physical register.
        circuit = Circuit.parse("QUBITS 1\nT 0")
        r = run(circuit, trace=True, faults=["6:T0:z.logic:35:X"])
        aux = r.tracks[0][6]["parallel"]["T0"]
        self.assertEqual((aux["path"], aux["op"]), ("T", "T"))
        self.assertEqual(aux["before"], aux["after"])
        self.assertEqual(aux["recovery"][1]["logic"], hex(1 << 35))
        self.assertEqual(len(aux["injections"]), 1)
        bare = run(circuit, trace=True, levels=0, faults=["6:T0:gate:0:X"])
        aux = bare.tracks[0][6]["parallel"]["T0"]
        self.assertEqual(aux["recovery"], [])
        self.assertEqual(aux["residual"], "X")

    def test_random_fault_accounting_and_observer_independence(self):
        circuit = Circuit.parse("QUBITS 2\nH 0\nT 0\nCS 0 1\nM 1")
        program = compile_circuit(circuit)
        opts = dict(seed=35, physical_p=.002, logic_p=.001)
        traced = Ring(program, trace=True, **opts)
        plain = Ring(program, **opts)
        for ring in (traced, plain):
            ring.execute(program.codes)
            ring.g.loc.finish()
        self.assertEqual(plain.tracks, [])
        self.assertEqual(traced.measured, plain.measured)
        self.assertEqual(traced.g.stats, plain.g.stats)
        self.assertEqual(traced.g.rng.getstate(), plain.g.rng.getstate())
        self.assertEqual(traced.g.loc.rng.getstate(), plain.g.loc.rng.getstate())
        self.assertEqual(traced.g.loc.classical.getstate(), plain.g.loc.classical.getstate())
        self.assertEqual(traced.g.x, plain.g.x)
        self.assertEqual(traced.g.z, plain.g.z)
        self.assertEqual(traced.g.state.probabilities(), plain.g.state.probabilities())

        # Every physical fault, including repeated hits, appears exactly once
        # across visit-level fault lists. Parallel details are a filtered view.
        logged = Counter((t, f) for (t, _), events in traced.g.loc.log.items() for f in events)
        recorded = Counter((e["tick"], f) for e in visits(traced) for f in e["faults"] if ":" in f)
        self.assertEqual(logged, recorded)
        stats = traced.g.stats
        self.assertEqual(sum(logged.values()), stats["physical_faults"] - stats["classical_faults"])
        self.assertGreater(stats["corrected_lanes"], 0)
        corrected = 0
        for visit in visits(traced):
            parallel = visit.get("parallel", {})
            self.assertNotIn(visit["register"], parallel)
            for name, peer in parallel.items():
                self.assertEqual(peer["register"], name)
                self.assertEqual(peer["faults"], [f for f in visit["faults"]
                                                  if f.startswith(name + ":")])
                for key in ("tick", "station", "issue"):
                    self.assertEqual(peer[key], visit[key])
            for record in (visit, *parallel.values()):
                x, z = record["recovery"]
                self.assertEqual([x["repair"], z["repair"]], record["correction"])
                self.assertEqual(z["after"], record["after"])
                corrected += (int(x["repair"], 16) | int(z["repair"], 16)).bit_count()
        self.assertEqual(corrected, stats["corrected_lanes"])
