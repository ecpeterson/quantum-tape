"""Assemble disjoint experiments onto shared hardware, then check the result."""
from importlib.util import find_spec
import unittest


@unittest.skipUnless(find_spec("stim") and find_spec("pymatching"), "optional walking ring")
class RingIntegration(unittest.TestCase):
    def test_reuse_and_global_records(self):
        from php.walk_decode import Decoder
        from php.walk_ring import Ring

        for mode in ("I", "ZZ", "FLY"):
            for basis in "XZ":
                ring = Ring(3, basis=basis, command=mode, arrival=2)
                circuit = ring.compile()
                self.assertEqual(ring.operands, (3, 0) if mode != "I" else ())
                self.assertEqual(circuit.num_qubits, 4 * 8 * 4)
                self.assertEqual(circuit.num_ticks, 6 * (32 + (3 if mode == "ZZ" else 0)) + 1)
                self.assertEqual(circuit.num_observables + circuit.num_detectors,
                                 circuit.count_determined_measurements())
                self.assertFalse(circuit.compile_detector_sampler().sample(
                    16, append_observables=True).any())
                decoder = Decoder(circuit)
                self.assertEqual(len(decoder.noisy.shortest_graphlike_error()), 3)
                self.assertEqual(circuit.num_measurements, sum(
                    ring.components[key].num_measurements for _, key in ring.groups))

    def test_trace_the_wrapped_pair(self):
        from php.walk_ring import Ring
        from php.walk_head import head_records
        from php.walk_decode import Decoder

        ring = Ring(3, command="FLY", arrival=2)
        circuit = ring.compile()
        local = ring.components['pair'].get_final_qubit_coordinates()
        hardware = {tuple(xy): q for q, xy in circuit.get_final_qubit_coordinates().items()}
        decoder = Decoder(circuit)
        faults = []
        for tick, q, pauli in head_records(3, **ring.head_args)['timelike']:
            x, y = local[q]
            faults.append((tick, hardware[(x - ring.pitch) % ring.width, y], pauli))
        self.assertEqual(len(faults), 3)
        self.assertEqual(decoder.shot(faults)['events'], [])
        self.assertEqual(decoder.shot(faults)['actual'], 1)
        self.assertFalse(decoder.shot(faults[:1])['failed'])

    def test_packet(self):
        from php.walk_ring import Ring
        from php.walk import packet

        for command in ("I", "FLY", "ZZ"):
            p = packet(Ring(3, command=command), p=0, shots=0)
            self.assertEqual(bool(p['wires']), command == 'FLY')
            for model in p['models'].values():
                sample = model['sample']
                self.assertEqual(len(model['layers']), (p['steps'] + p['hold']) * 6 + 2)
                for terms in model['checks'] + model['observables']:
                    self.assertEqual(sum(sample[i] for i in terms) % 2, 0)

    def test_invalid(self):
        from php.walk_ring import Ring
        for opts in (dict(distance=2), dict(slots=2), dict(laps=0), dict(command='CZ'),
                     dict(arrival=-1), dict(arrival=4, command='FLY')):
            with self.assertRaises(ValueError):
                Ring(**opts)
