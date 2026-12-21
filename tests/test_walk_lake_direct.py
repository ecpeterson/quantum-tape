"""Software checks for the destructive Y station and helper-free T injection."""

import unittest
from importlib.util import find_spec
from itertools import product
from math import sqrt
from random import Random

from php.walk_lake_program import (
    Clifford,
    Measure,
    Parity,
    Readout,
    When,
    compile_parity_t,
    compile_y_read,
    crc8,
    pack_sequence,
    unpack_sequence,
)

HAVE = all(find_spec(k) for k in ("stim", "numpy", "pymatching"))
if HAVE:
    import numpy as np

    from php.walk_lake_evolution import Evolution
    from php.walk_lake_machine import packet
    from php.walk_lake_pair import Run
    from php.walk_lake_parity import project_direct
    from tests.test_walk_lake_parity import H, I, T, Z, kron, pauli, projector

    # Rows are the bras of Y+ and Y- in that order.
    MY = np.array([[1, -1j], [1, 1j]]) / sqrt(2)


def encode(job):
    return pack_sequence(im.to_bytes() for im in job)


class DirectEncodingTests(unittest.TestCase):
    def test_reader_route_and_predicates(self):
        for wire, reset, dest in product(range(5), "XZ", range(4)):
            job = compile_y_read(wire, reset=reset, dest=dest, when=dest)
            self.assertEqual(job[len(job) // 2], Measure(0, "Y", reset, dest, dest))
            with self.assertRaisesRegex(ValueError, "unwritten"):
                encode(job)
            valid = (Measure(1, dest=dest), *job)
            self.assertEqual(unpack_sequence(encode(valid)), valid)
        for raw, direct, inverse in product((False, True), repeat=3):
            job = compile_parity_t(raw=raw, direct=direct, inverse=inverse)
            self.assertEqual(job[-2], Parity(inverse, direct))
            self.assertEqual(unpack_sequence(encode(job)), job)

    def test_invalid_y_requests(self):
        for wire in range(1, 5):
            with self.assertRaises(ValueError):
                Measure(wire, "Y")
        for body in (b"\xc8\x80", b"\xc1\x80", b"\xc0\x81"):
            with self.assertRaises(ValueError):
                Measure.from_bytes(body + bytes([crc8(body)]))
        for wire in (-1, 5, True):
            with self.assertRaises(ValueError):
                compile_y_read(wire)
        with self.assertRaises(ValueError):
            compile_parity_t(direct=1)


def direct_map(e, f, j, r, d):
    """Full five-qubit instrument, with arbitrary states on both scratch inputs."""
    data = np.eye(8)
    mx = np.outer(I[0], H[r])
    last = np.outer(I[0], (MY if j else H)[d])
    zz23 = projector(kron(I, Z, Z), e)
    zz34 = projector(kron(Z, Z, I), f)
    return kron(last, mx, data) @ kron(zz34 @ zz23, np.eye(4))


@unittest.skipUnless(HAVE, "walking dependencies")
class DirectInstrumentTests(unittest.TestCase):
    def compare(self, actual, expected):
        # One common phase for the entire instrument. Norms, coherences with
        # spectators and any leakage into a dirty scratch output all matter.
        z = np.vdot(expected, actual)
        self.assertGreater(abs(z), 1e-12)
        np.testing.assert_allclose(actual, (z / abs(z)) * expected, rtol=0, atol=1e-12)

    def test_moving_to_d0_and_back_preserves_spectators(self):
        for wire, reset, seed in product(range(5), "XZ", (1, 2)):
            sim = Run(p=0, seed=seed)
            out = sim.execute_sequence(encode(compile_y_read(wire, reset=reset)))
            self.assertAlmostEqual(out["branch_probability"], 0.5)
            initial = H[0] if reset == "X" else I[0]
            m = np.outer(initial, MY[out["mid"]])
            target = kron(np.eye(1 << (4 - wire)), m, np.eye(1 << wire))
            self.compare(sim.evolution.corrected_operator(), target)
            (station,) = sim.ch.readers
            self.assertEqual(sim.ch.geo.life[station["i"]].slot, "D0")

    def test_y_probability_on_entangled_input(self):
        rng = np.random.default_rng(372)
        ev = Evolution()
        ev._promote()
        # A biased branch entangling the measured wire with the other four.
        state = rng.normal(size=32) + 1j * rng.normal(size=32)
        state /= 3 * np.linalg.norm(state)
        ev._actual[:, 0] = state
        for wire in range(5):
            m = kron(np.eye(1 << (4 - wire)), MY[1], np.eye(1 << wire))
            expected = np.linalg.norm(m @ state) ** 2 / np.linalg.norm(state) ** 2
            self.assertAlmostEqual(ev.projection_probability(0, wire, "Y"), expected)

    def test_held_signed_y_to_memory_and_feedback(self):
        # Select Y+ or Y- by a real m3 write followed by a virtual Z4.
        # D0 holds the state while D1 and D2 execute an unrelated CNOT.
        job = (
            Measure(4, reset="Y", dest=3),
            When(4, "Z", 3),
            Clifford((("SWAP", 0, 4), ("CX", 1, 2))),
            Measure(0, "Y", dest=1),
            When(1, "X", 1),
            Readout(0),
        )
        for minus in (0, 1):
            start = None
            for fault in "IXYZ":
                sim = Run(p=0, input_label=minus << 4)
                if fault != "I":
                    sim.ch.add_idle_fault(start + sim.ch.h - 1, "D0", (2, 0), fault)
                out = sim.execute_sequence(encode(job))
                start = sim.requests[3]["start"]
                read, act = sim.decisions[-3:-1]
                flip = int(fault in "XZ")
                self.assertEqual(read["raw"], flip)
                self.assertEqual(read["correction"], flip ^ minus)
                self.assertEqual(read["value"], minus)
                self.assertEqual(sim.steps[-3]["packets"][1], [flip << 10] * 2)
                self.assertEqual(act["before"], (minus << 3) | (minus << 1))
                self.assertEqual(out["readout"]["value"], minus << 1)

    def test_guard_reads_old_register_before_overwrite(self):
        job = (
            Measure(4, dest=2),
            Measure(0, reset="X"),
            Measure(0, "Y", dest=2, when=2),
            When(1, "X", 2),
            Readout(0),
        )
        for old in (0, 1):
            sim = Run(p=0, input_label=old << 4)
            out = sim.execute_sequence(encode(job))
            read = sim.decisions[2]
            self.assertEqual(read["basis"], "YX"[old])
            self.assertEqual(len(sim.ch.readers), 1 - old)
            self.assertEqual(read["before"], old << 2)
            if old:
                self.assertEqual(read["value"], 0)  # X read of |+>
            self.assertEqual(out["readout"]["value"], read["value"] << 1)

    def test_all_direct_branches_and_frames(self):
        # Leave D3 and D4 open. The full 32-column map also checks the action
        # on arbitrary entangled inputs and on an incorrectly installed j.
        rng = Random(18)
        for e, f, j, r, d, a, b, u, v in product(range(2), repeat=9):
            ev = Evolution()
            ev.known = rng.randrange(1024)
            ev.frames[:] = [rng.randrange(1024), rng.randrange(1024)]
            frame = ev.known ^ ev.frames[0]
            x2, x3, x4, z3, z4 = ((frame >> k) & 1 for k in (2, 3, 4, 8, 9))
            # Compute the actual branch by applying the physical frame
            # *before* both ZZ projections, followed by the destructive reads.
            h, k = e ^ x2 ^ x3, f ^ x3 ^ x4
            s, t = r ^ z3, d ^ z4 ^ (j & x4)
            branch = direct_map(h, k, j, s, t) @ pauli(frame)
            # All local report flips. Only output errors act on the new
            # patches. Sign corrections carried in the packet cancel the
            # read flips once when the raw byproduct enters m1.
            local = packet(f"DIR{j}", (a, b, u, v), {}, {})
            self.assertEqual(local, ((a ^ b) << 10) | ((u ^ v) << 7))
            error = rng.randrange(1024)
            physical = pauli(error) @ branch
            lanes = (error ^ local, rng.randrange(2048))
            project_direct(ev, e, f, j, r, d, lanes, s ^ u ^ t ^ v)
            self.compare(pauli(ev.known ^ ev.frames[0]) @ ev._realized(), physical)
            self.compare(
                ev.corrected_operator(), pauli(ev.known ^ ev.frames[1]).T @ physical
            )

    def test_incoming_signs_on_each_direct_meter(self):
        # Keep the RNG stream fixed while varying only the incoming frame.
        # The physical suffix parity can change while the logical gate stays T.
        program = encode((Parity(direct=True), When(2, "Z", 1)))
        for seed, j in ((1, 0), (3, 1)):
            for x2, x3, x4, z3, z4 in product(range(2), repeat=5):
                sim = Run(p=0, seed=seed)
                ev = sim.evolution
                ev.project(3, "Z", 0, "X", (0, 0))
                ev.project(4, "Z", 0, "T", (0, 0))
                ev.known = (x4 << 4) | (z3 << 8)
                ev.frames[:] = [(x2 << 2) | (x3 << 3) | (z4 << 9)] * 2
                sim.execute_sequence(program)
                basis, parity, action = sim.decisions
                if not any((x2, x3, x4, z3, z4)):
                    e, f = basis["meters"]
                    r, d = parity["meters"]
                self.assertEqual(basis["value"], j)
                self.assertEqual(basis["meters"], [e ^ x2 ^ x3, f ^ x3 ^ x4])
                self.assertEqual(parity["meters"], [r ^ z3, d ^ z4 ^ (j & x4)])
                self.assertEqual(action["value"], r ^ d ^ z3 ^ z4 ^ (j & x4))
                self.compare(
                    ev.corrected_operator()[:, :8],
                    kron(I[:, :1], I[:, :1], T, np.eye(4)) / 4,
                )

    def test_raw_t_both_directions_with_and_without_seed_fault(self):
        for inverse, strike in product((False, True), repeat=2):
            job = compile_parity_t(raw=True, direct=True, inverse=inverse)
            seen = set()
            for seed in (1, 2, 3, 4, 16):
                sim = Run(p=0, seed=seed)
                out = sim.execute_sequence(encode(job), strikes=(0,) if strike else ())
                self.assertTrue(out["released"])
                self.assertEqual(out["residual"], int(strike) << 7)
                self.assertAlmostEqual(out["branch_probability"], 1 / 16)
                basis, parity, action = sim.decisions[-3:]
                r, d = parity["meters"]
                j = basis["value"]
                seen.add((j, action["value"]))
                self.assertEqual(action["value"], r ^ d)
                self.assertEqual(out["mid"], j | ((r ^ d) << 1))
                self.assertEqual(len(sim.ch.readers), j)
                self.assertEqual([s["kind"] for s in sim.ch.sources], ["T"])
                target = T.conj() if inverse else T
                if strike:
                    target = Z @ target
                expected = np.zeros((32, 32), complex)
                expected[:8, :8] = kron(target, np.eye(4)) / 4
                self.compare(sim.evolution.corrected_operator(), expected)
            self.assertEqual(seen, set(product((0, 1), repeat=2)))
