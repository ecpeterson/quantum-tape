"""Check the signed logical equations against the underlying Clifford gates."""

from importlib.util import find_spec
import unittest


@unittest.skipUnless(find_spec("stim") and find_spec("numpy"), "walking dependencies")
class PhysicalFlowTests(unittest.TestCase):
    def test_signed_open_flows(self):
        import stim

        from php.walk_pair_cover import NAMES
        from php.walk_pair_gates import SEED
        from php.walk_pair_logical import taps
        from php.walk_pair_parities import _source

        for code, name in enumerate(NAMES, 1):
            with self.subTest(template=name):
                circuit = _source(code)[1].without_noise()
                gates = stim.Circuit()
                ports = [
                    [stim.PauliString(circuit.num_qubits) for _ in range(14)] for _ in range(2)
                ]
                tick = prefix = 0
                for op in circuit:
                    if op.name == "TICK":
                        tick += 1
                    elif op.name == "MPP":
                        if not tick:
                            prefix += op.num_measurements
                    elif op.name == "OBSERVABLE_INCLUDE":
                        bit = int(op.gate_args_copy()[0])
                        for q in op.targets_copy():
                            if q.is_measurement_record_target:
                                continue
                            # The seed annotations just after launch act on
                            # the extra input leg. Overlapping X,Z give Y.
                            port = ports[int(tick > 1)][bit]
                            axis = 1 if q.is_x_target else 2 if q.is_y_target else 3
                            port[q.value] ^= axis
                    elif name == "T+Y" and tick == 1 and op.name == "RX":
                        # Leave the injected state arbitrary instead of
                        # preparing its Clifford proxy.
                        gates.append("RX", [q for q in op.targets_copy() if q.value != SEED])
                    elif op.name != "DETECTOR":
                        gates.append(op)
                if name == "FIX1":
                    # Pulling X back through S gives -Y, including the
                    # copy on D0 through the return CX.
                    for bit in (5, 9):
                        ports[0][bit].sign = -1
                flows = [
                    stim.Flow(
                        input=ports[0][bit],
                        output=ports[1][bit],
                        measurements=(indices - prefix).tolist(),
                    )
                    for bit, indices in enumerate(taps(name))
                    if len(indices) or ports[0][bit].weight or ports[1][bit].weight
                ]
                self.assertTrue(gates.has_all_flows(flows, unsigned=False), name)


if __name__ == "__main__":
    unittest.main()
