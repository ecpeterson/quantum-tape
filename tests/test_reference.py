"""Compare explicit Figure 12 wiring with the reduced payload-only driver."""

from collections import defaultdict
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from php.circuit import Circuit
from php.s5_1_interfaces import control, extra_control
from php.s5_2_operations import CS, H, IDLE, MR, T, compile_circuit
from php.s5_2_reference import Figure12
from php.s5_3_processor import drive
from php.state import State


def marginal(state, width, axes):
    """Trace out auxiliary ports after rotating the data into local bases."""
    state = deepcopy(state)
    for q, axis in enumerate(axes):
        if axis == "Y":
            state.z(q)
            state.t(q)
            state.t(q)  # S dagger
        if axis != "Z":
            state.h(q)
    data = defaultdict(float)
    for bits, p in state.probabilities().items():
        data[bits[:width]] += p
    return data


class Figure12Tests(TestCase):
    def test_bypass_still_clocks_every_tile(self):
        chip = Figure12(16, extension=True)
        state = chip.state
        state.x(5)
        with (patch.object(state, "h", wraps=state.h) as h,
              patch.object(state, "t", wraps=state.t) as t,
              patch.object(state, "cs", wraps=state.cs) as cs):
            for _ in range(32):
                self.assertEqual(chip.tick(), 1)
            # The other H calls unprepare the output |+> for recycling.
            self.assertEqual(sum(c.args == (chip.h[1],) for c in h.call_args_list), 32)
            self.assertEqual(t.call_count, 32)
            self.assertEqual(cs.call_count, 32)
        self.assertEqual(state.bloch(chip.h[-1]), (1, 0, 0))
        self.assertEqual(state.bloch(5), (0, 0, -1))

    def test_adv_and_return_are_staggered(self):
        chip = Figure12(16)
        state = chip.state
        state.h(0)
        state.x(1)
        chip.tick(CS)
        for _ in range(8):
            chip.tick()
        # At the end of tick 8 only |+> has left memory.
        self.assertEqual(state.bloch(chip.first[1]), (1, 0, 0))
        self.assertEqual(state.probability(0), 0)
        self.assertEqual(state.probability(1), 1)
        chip.tick()
        self.assertEqual(state.probability(1), 0)
        self.assertEqual(state.probability(chip.second[1]), 1)
        chip.tick()  # tick 10, CS with |1> sends |+> to |+i>
        self.assertEqual(state.bloch(chip.first[3]), (0, 1, 0))
        chip.tick()
        chip.tick()  # tick 12
        self.assertEqual(state.bloch(0), (0, 1, 0))
        self.assertEqual(state.probability(1), 0)
        chip.tick()  # tick 13
        self.assertEqual(state.probability(1), 1)

    def test_decoded_stream_with_concurrent_pairs_and_phases(self):
        # Width 17 deliberately causes control frames to straddle rotations.
        w = 17
        source = bytearray()
        for layer in [(MR,)*w, (H, H, H, H), (CS, IDLE, CS), (T, H, T, T),
                      (IDLE, CS), (H, T, IDLE, H), (CS, IDLE, CS)]:
            source.extend(layer)
            source.extend([IDLE] * (w - len(layer)))
        pins = control((q & 3 for q in source), flips=[(0, 34), (1, 33), (8, 0)])
        ext = extra_control((q >> 2 for q in source), pulses=pins.pulses)
        decoded = bytes(T if high else low for low, high in zip(pins.decoded, ext.decoded))
        self.assertEqual(decoded, source)

        chip = Figure12(w, extension=True)
        compact = State(w)
        outputs, _ = drive(compact, decoded)
        self.assertEqual(chip.run(decoded), outputs)
        for axes in ("ZZZZ", "XXXX", "YYYY", "XYZX", "ZYXY"):
            expected = marginal(compact, w, axes)
            actual = marginal(chip.state, w, axes)
            self.assertEqual(actual.keys(), expected.keys())
            for bits, p in expected.items():
                self.assertAlmostEqual(actual[bits], p)

    def test_raw_output_and_entangled_spectator(self):
        circuit = Circuit.parse("QUBITS 3\nCX 0 1\nH 0\nCX 0 1\nH 2\nM 0\nM 2\nM 0")
        program = compile_circuit(circuit)
        codes = control(program.codes).decoded
        results = set()
        for seed in range(12):
            compact = State(program.width, seed=seed)
            chip = Figure12(program.width, seed=seed)
            expected, _ = drive(compact, codes)
            actual = chip.run(codes)
            self.assertEqual(actual, expected)  # includes every idle pin
            a, b, c = (actual[i] for i in program.reads)
            self.assertEqual(chip.state.probability(1), a)
            self.assertEqual(c, 1)
            results.add((a, b))
        self.assertEqual(len(results), 4)

    def test_only_legal_controls(self):
        for codes in ([T], [CS, H], [CS, CS], [IDLE]*15 + [CS]):
            with self.assertRaises(ValueError):
                Figure12(16).run(codes)
