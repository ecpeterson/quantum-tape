"""Logical checks for the retimed two-ring meters and packet conventions."""

import unittest
from importlib.util import find_spec
from itertools import product


def _carry(name, data, extra=0):
    """Inject a Pauli at entry and commute it across each meter separately."""
    from php.walk_lake_machine import inputs, packet, steps

    x, z = {}, {}
    for i, q in enumerate(inputs(name)):
        if i == 5:
            x[q], z[q] = extra & 1, extra >> 1
        else:
            x[q], z[q] = data >> i & 1, data >> (5 + i) & 1
    m = []
    for layer in steps(name):
        for op, b, *qs in layer:
            if op == "prep":
                x[qs[0]] = z[qs[0]] = 0
                continue
            flips = x if b == "Z" else z
            m.append(sum(flips[q] for q in qs) & 1)
            if op == "read":
                del x[qs[0]], z[qs[0]]
    return packet(name, m, x, z)


@unittest.skipUnless(find_spec("stim") and find_spec("numpy"), "walking dependencies")
class MachineTests(unittest.TestCase):
    def test_live_slots_across_both_attempts_and_consumer(self):
        from php.walk_lake_machine import columns, inputs, outputs, steps
        from php.walk_teleport_factory import _schedule

        names = set()
        computer = set(inputs("WAIT"))
        factory = set()
        for branches, last, memory in ((0, "REJECT", "CX"), (32767, "PORT", "WAIT")):
            for name in (*list(_schedule(branches))[:-1], last):
                other = memory if name == last else "WAIT"
                names.update((name, other))
                self.assertEqual(set(inputs(name)), factory)
                self.assertEqual(set(inputs(other)), computer)
                self.assertFalse(factory & computer)
                factory, computer = set(outputs(name)), set(outputs(other))
            self.assertEqual(factory, set() if last == "REJECT" else {"D5"})
        for name in ("FIX0", "FIX1"):
            names.add(name)
            self.assertEqual(set(inputs(name)), factory | computer)
            self.assertEqual(set(outputs(name)), computer)
        for name in names:
            n = 0
            for layer in steps(name):
                busy = set()
                for op, b, *qs in layer:
                    self.assertFalse(busy.intersection(qs))
                    busy.update(qs)
                    n += op != "prep"
                    if op == "join":
                        a, c = qs
                        if b == "Z":
                            self.assertEqual(c, a[0] + str((int(a[1]) + 1) % 7))
                        else:
                            self.assertEqual(b, "X")
                            self.assertEqual(
                                c, {"F": "W", "W": "D", "D": "V"}[a[0]] + a[1]
                            )
            self.assertEqual(len(columns(name)[0]), n)

    def test_all_incoming_paulis_through_narrow_swaps_and_remote_cx(self):
        from php.walk_pair import cx
        from php.walk_route import frame

        for data in range(1024):
            expected = frame(data & 31, "X") | (frame(data >> 5, "Z") << 5)
            self.assertEqual(_carry("NARROW", data), expected)
            self.assertEqual(_carry("CX", data), cx(data))
            direct = data
            for name in ("CX0", "XC1", "SWAP1", "SWAP2", "SWAP3"):
                direct = _carry(name, direct)
            self.assertEqual(direct, expected)

    def test_addressed_signed_flows(self):
        """Check each surgery's signed meters against a direct logical gate."""
        import stim

        from php.walk_address import gates
        from php.walk_lake_machine import carry_gate, columns, inputs, outputs, steps

        slots = [f"{row}{i}" for row in "DV" for i in range(5)]
        self.assertEqual(columns(("CX", 0, 4)), columns("CX"))
        self.assertEqual(steps(("CX", 0, 4)), steps("CX"))
        self.assertEqual(len(set(gates())), 30)
        for gate in gates():
            with self.subTest(gate=gate):
                self.assertEqual(inputs(gate), tuple(slots[:5]))
                self.assertEqual(outputs(gate), inputs(gate))
                direct = stim.Circuit()
                direct.append(gate[0], gate[1:])
                surgery = stim.Circuit()
                for layer in steps(gate):
                    for op, b, *qs in layer:
                        # This also rules out touching the port or factory.
                        ids = [slots.index(q) for q in qs]
                        inst = {"prep": "R" + b, "join": "M" + b + b, "read": "M" + b}
                        surgery.append(inst[op], ids)
                masks = columns(gate)[0]
                self.assertEqual(len(masks), surgery.num_measurements)
                for bit, axis in enumerate("ZZZZZXXXXX"):
                    after = stim.PauliString(10)
                    after[bit % 5] = axis
                    indices = [j for j, m in enumerate(masks) if m & (1 << bit)]
                    flow = stim.Flow(
                        input=after.before(direct), output=after, measurements=indices
                    )
                    self.assertTrue(surgery.has_flow(flow), flow)
                    self.assertEqual(_carry(gate, 1 << bit), carry_gate(gate, 1 << bit))

    def test_addressed_frame_transport(self):
        import stim

        from php.walk_address import gates
        from php.walk_lake_machine import carry_gate

        for gate in gates():
            direct = stim.Circuit()
            direct.append(gate[0], gate[1:])
            for frame in range(1024):
                pauli = stim.PauliString(5)
                for i in range(5):
                    pauli[i] = "_XZY"[(frame >> i & 1) + 2 * (frame >> (5 + i) & 1)]
                # Ignore the global Pauli phase, which is absent from the frame.
                x, z = pauli.after(direct).to_numpy(bit_packed=True)
                expected = int(x[0]) | (int(z[0]) << 5)
                self.assertEqual(carry_gate(gate, frame), expected, (gate, frame))

    def test_addressed_validation_and_factory_hold(self):
        from php.walk_lake_machine import carry_gate, columns, inputs, outputs, steps

        self.assertEqual(inputs("HOLD"), tuple(f"F{i}" for i in range(5)))
        self.assertEqual(outputs("HOLD"), inputs("HOLD"))
        self.assertEqual(steps("HOLD"), [])
        for bit in range(10):
            self.assertEqual(_carry("HOLD", 1 << bit), 1 << bit)
        gate = ("CX", 0, 4)
        columns(gate)  # A cache hit must still validate register types.
        for bad in (
            ("CX", False, 4),
            ("CX", 0, 4.0),
            ("SWAP", 4, 4),
            ("SWAP", 0, 5),
            ("CX", -1, 2),
            ("CZ", 2, 3),
            ("CX", 0),
            ["CX", 0, 4],
        ):
            for fn in (inputs, outputs, steps, columns):
                with self.assertRaises(ValueError):
                    fn(bad)
            with self.assertRaises(ValueError):
                carry_gate(bad, 0)
        for frame in (-1, 1024, True, 0.0):
            with self.assertRaises(ValueError):
                carry_gate(gate, frame)

    def test_each_surgery_sign_against_original_route_and_tile(self):
        from php.walk_lake_machine import packet
        from php.walk_route import _narrow, _narrow_correction
        from php.walk_tile import _correction, _windows

        for name, windows, correction, start in (
            ("NARROW", _narrow(), _narrow_correction, 0),
            ("SWAP2", _windows("SWAP"), lambda m: _correction("SWAP", m), 2),
        ):
            labels = []
            for pairs, _, reads in windows:
                labels.extend(k for _, _, k in pairs)
                labels.extend(k for _, k in reads.values())
            for label in labels:
                m = {key: {key} for key in labels}
                expected = sum(
                    1 << (start + i + 5 * (axis == "Z"))
                    for (i, axis), terms in correction(m).items()
                    if label in terms
                )
                self.assertEqual(
                    packet(name, [k == label for k in labels], {}, {}), expected
                )

    def test_bell_transport_through_wrap_and_both_rows(self):
        from php.walk_lake_machine import packet, steps

        self.assertEqual(
            steps("PORT")[1], [("join", "Z", "W6", "W0"), ("join", "X", "W5", "D5")]
        )
        for m in product(range(2), repeat=8):
            # ZZ signs on both links, Z reads at the first Bell
            # measurement. The complementary four meters control Z.
            x = m[0] ^ m[3] ^ m[4] ^ m[5]
            z = m[1] ^ m[2] ^ m[6] ^ m[7]
            self.assertEqual(packet("PORT", m, {}, {}), x | z << 1)
        for data in (0, 1, 32, 33):
            self.assertEqual(_carry("PORT", data), (data & 1) | (data >> 4 & 2))

    def test_seed_dock_and_check_signs(self):
        from php.walk_factory_theory import MASKS, signature
        from php.walk_lake_machine import columns, packet
        from php.walk_pair import read_check

        self.assertEqual(columns("T+Y")[0], (1024, 512))
        narrow = columns("NARROW")[0]
        self.assertEqual(columns("S+NARROW")[0], (narrow[0], 1024, 256, *narrow[1:]))
        self.assertEqual(columns("DUMP+NARROW")[0], (narrow[0], 0, *narrow[1:]))
        for i in range(15):
            p = [0] * 35
            p[2 + 2 * i] = packet("T+Y", (0, 0), {"F5": 1}, {})
            self.assertEqual(p[2 + 2 * i], 1 << 13)
            self.assertEqual(signature(p, 0).word(), 0)
            self.assertEqual(signature(p, 1 << i).z, MASKS[i])
            p[2 + 2 * i] = packet("T+Y", (1, 0), {"F5": 1}, {"F5": 1})
            self.assertEqual(signature(p, 1 << i).word(), 1 << i)
        for check in range(16):
            p = [0] * 35
            p[32] = packet("CHECK", [check >> j & 1 for j in range(4)], {}, {})
            self.assertEqual(read_check(p, 137, 0.23), check)

    def test_consumer_prefix_all_paulis_and_both_branches(self):
        from php.walk_lake_machine import columns, steps
        from php.walk_pair import cx

        self.assertEqual(steps("FIX0")[:4], steps("FIX1")[:4])
        self.assertEqual(steps("FIX1")[0], [("join", "Z", "D4", "D5")])
        for j in (0, 1):
            name = f"FIX{j}"
            meters = columns(name)[0]
            self.assertEqual(meters[:2], (1024, 544))
            self.assertFalse(any(mask & 1024 for mask in meters[1:]))
            ordinary = []
            for op, mask in zip(
                (op for layer in steps(name) for op in layer if op[0] != "prep"),
                meters,
                strict=True,
            ):
                if "D5" not in op:
                    ordinary.append(mask)
            self.assertEqual(tuple(ordinary), columns("CX")[0])
            for data in (0, *(1 << i for i in range(10)), 1023):
                for resource in range(4):
                    x = data >> 4 & 1
                    selector = x ^ (resource & 1)
                    expected = cx(data ^ ((resource >> 1 ^ j * x) << 9))
                    self.assertEqual(
                        _carry(name, data, resource), expected | selector << 10
                    )
