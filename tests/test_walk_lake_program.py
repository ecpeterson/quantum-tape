"""Wire, controller, logical intent and live Lake execution must agree."""

import unittest
from importlib.util import find_spec
from zlib import crc32

from php.walk_address import crc8
from php.walk_lake_program import (
    CX04,
    ROUTE_PACKETS,
    ROUTES,
    Image,
    Measure,
    Mismatch,
    Readout,
    TakeT,
    Target,
    When,
    compile_h,
    compile_phase,
    pack_sequence,
    unpack_sequence,
)
from php.walk_pair_program import (
    EARLY,
    JUST_IN_TIME,
    NEGATIVE,
    Program,
    fix,
    port,
    run,
    store,
)

PARITY = Target(mask=17, power=1)
OUTWARD = Target((1, 2, 4, 8, 17))
SWAP = ("SWAP", 2, 3)
CX14 = ("CX", 1, 4)


def feedback(*, broken=False):
    # A deliberate detour. By the time we undo the SWAP, the next
    # measurement has overwritten head. Use the saved bit instead.
    body = Program.compile(
        run(3),
        run(1, when="head", write=("r2", 1)),
        run(1),
        run(1, when="head" if broken else "r2", write=("r2", 0)),
        run(28),
        port(0, when="check_ok"),
        fix(when=True),
    )
    return Image.bind(body, {1: SWAP, 3: SWAP, 5: CX14}, tail=(CX04, CX14))


class RequestTests(unittest.TestCase):
    def test_measure_reset_and_guarded_pauli(self):
        for wire in range(5):
            for axis in "ZX":
                for reg in range(4):
                    for reset in "ZXYT" if wire == 4 else "ZX":
                        for src in (None, 0, 1, 2, 3):
                            op = Measure(wire, axis, reset, reg, src)
                            self.assertEqual(Measure.from_bytes(op.to_bytes()), op)
                            for mid in range(16):
                                toggle = src is not None and mid & (1 << src)
                                expected = (
                                    ("Z" if axis == "X" else "X") if toggle else axis
                                )
                                self.assertEqual(op.effective(mid), expected)
                    for inv in (False, True):
                        effect = When(wire, axis, reg, inv)
                        self.assertEqual(When.from_bytes(effect.to_bytes()), effect)
                        for mid in range(16):
                            self.assertEqual(
                                effect.enabled(mid), bool(mid & (1 << reg)) != inv
                            )
        self.assertEqual(Measure(4, "X", "Y", 2, 1).to_bytes()[:-1], b"\xcc\x55")
        self.assertEqual(Measure(4, reset="T").to_bytes()[:-1], b"\xc4\x60")
        self.assertEqual(When(3, "Z", 2, True).to_bytes()[:-1], b"\xdb\x06")
        for limit in (1, 2, 3):
            fetch = TakeT(limit)
            self.assertEqual(TakeT.from_bytes(fetch.to_bytes()), fetch)
            self.assertEqual(fetch.to_bytes()[0], 0xDF + limit)
            self.assertEqual(fetch.program.words, (0x22, 0x4000, 0x8000))

    def test_definite_measurement_assignment(self):
        # The second measure reads and then replaces m2. An intervening
        # factory can initialize its own locals without affecting m2.
        seq = (
            Measure(4, dest=2),
            TakeT(),
            Measure(0, when=2, dest=2),
            Image.bind(),
            When(3, "X", 2),
        )
        self.assertEqual(unpack_sequence(pack_sequence(i.to_bytes() for i in seq)), seq)
        for packets in (
            (Measure(3, when=0),),
            (When(4, "Z", 1), Measure(2, dest=1)),
            (Measure(4, dest=2), Measure(2, when=1, dest=1)),
            (Image.bind(), When(3, "X", 0, True)),
            (TakeT(), When(3, "Z", 0)),
        ):
            data = [i.to_bytes() for i in packets]
            with self.assertRaisesRegex(ValueError, "unwritten"):
                pack_sequence(data)
            body = bytes([0xA0 | (len(data) - 1)]) + b"".join(data)
            with self.assertRaisesRegex(ValueError, "unwritten"):
                unpack_sequence(body + crc32(body).to_bytes(4, "big"))

    def test_bad_mid_fields(self):
        for args in (
            (5,),
            (True,),
            (2, "Y"),
            (2, "X", "Y"),
            (3, "Z", "T"),
            (1, "Z", "Z", 4),
            (0, "Z", "X", 0, -1),
        ):
            with self.assertRaises(ValueError):
                Measure(*args)
        for args in ((-1, "Z", 1), (3, "Y", 2), (3, "X", True), (3, "Z", 0, 1)):
            with self.assertRaises(ValueError):
                When(*args)
        for limit in (0, 4, False, 1.0):
            with self.assertRaises(ValueError):
                TakeT(limit)
        for op, bodies in (
            (
                Measure,
                (b"\xc5\x00", b"\xc0\x40", b"\xc3\x60", b"\xc4\x80", b"\xc4\x03"),
            ),
            (When, (b"\xdf\x00", b"\xd4\x08")),
            (TakeT, (b"\xe3", b"\xe7", b"\xe8")),
        ):
            for body in bodies:
                with self.assertRaises(ValueError):
                    op.from_bytes(body + bytes([crc8(body)]))
        for op in (Measure(4), When(4, "X", 0), TakeT()):
            data = op.to_bytes()
            for bad in (data[:-1], data + b"\x00", data[:-1] + bytes([data[-1] ^ 1])):
                with self.assertRaises(ValueError):
                    type(op).from_bytes(bad)

    def test_readout_mask_and_placement(self):
        self.assertEqual(Readout().to_bytes().hex(), "8089")
        self.assertEqual(Readout(31).to_bytes().hex(), "9fd4")
        self.assertEqual(Readout(9).listing(), ["READ XZZXZ"])
        for mask in range(32):
            last = Readout(mask)
            for prefix in ((), (Image.bind(), compile_h(4)), (compile_h(0),) * 15):
                sequence = (*prefix, last)
                wire = pack_sequence(im.to_bytes() for im in sequence)
                self.assertEqual(unpack_sequence(wire), sequence)
        for bad in (True, 1.0, -1, 32):
            with self.assertRaises(ValueError):
                Readout(bad)
        for bad in (b"", b"\x80", b"\x80\x88", b"\x80\x89\x00", b"\x00\x00"):
            with self.assertRaises(ValueError):
                Readout.from_bytes(bad)
        for successor in (Image.bind(), compile_h(4), Readout()):
            pair = (Readout().to_bytes(), successor.to_bytes())
            with self.assertRaises(ValueError):
                pack_sequence(pair)
            # A valid outer CRC must not permit a nonterminal readout.
            body = b"\xa1" + b"".join(pair)
            with self.assertRaises(ValueError):
                unpack_sequence(body + crc32(body).to_bytes(4, "big"))

    def test_image_layout(self):
        self.assertEqual(compile_phase(17), Image.bind())
        self.assertEqual(Image.bind().to_bytes().hex(), "502d00224cc080000904040011")
        self.assertEqual(len(ROUTES), 31)
        self.assertEqual(sum(map(len, ROUTE_PACKETS.values())), 420)
        for gate in ROUTES[1:]:
            image = Image.bind(bindings={1: gate}, tail=[gate], limit=2)
            self.assertEqual(Image.from_bytes(image.to_bytes()), image)
        # Fourteen RUNs followed by PORT and FIX attain the program bound.
        core = Program.compile(*([run(1)] * 13), run(21), port(0), fix())
        wire = Image.bind(core, tail=[CX04] * 6).to_bytes()
        self.assertEqual(len(wire), 58)
        for bit in range(8 * len(wire)):
            data = bytearray(wire)
            data[bit // 8] ^= 1 << (bit % 8)
            with self.assertRaises(ValueError):
                Image.from_bytes(bytes(data))

    def test_malformed_even_if_crc_is_valid(self):
        wire = Image.bind(tail=(SWAP,)).to_bytes()
        for i, value in (
            (0, 1),
            (0, 0x59),
            (0, 0x50),
            (-5, 0),
            (-4, 31),
            (-3, 4),
            (-2, 0),
        ):
            body = bytearray(wire[:-1])
            body[i % len(wire)] = value
            with self.assertRaises(ValueError):
                Image.from_bytes(bytes(body) + bytes([crc8(body)]))
        for bad in (b"", wire[:-1], wire + b"\x00"):
            with self.assertRaises(ValueError):
                Image.from_bytes(bad)
        for opts in (
            {"limit": 0},
            {"limit": 4},
            {"tail": [SWAP] * 7},
            {"bindings": {2: CX04}},
            {"bindings": {True: CX04}},
            {"bindings": {1: ("CX", False, 4)}},
            {"tail": (("SWAP", 3, 2),)},
        ):
            with self.assertRaises(ValueError):
                Image.bind(**opts)
        for mask in (0, 32, -1, True):
            with self.assertRaises(ValueError):
                compile_phase(mask)
        with self.assertRaises(ValueError):
            Target((1, 2, 4, 8, 1))

    def test_different_retry_policies(self):
        Image.bind().verify(PARITY, exhausted=OUTWARD)
        Image.bind(EARLY).verify(PARITY, exhausted=OUTWARD)
        Image.bind(JUST_IN_TIME).verify(PARITY, exhausted=Target())
        Image.bind(NEGATIVE).verify(Target(mask=17, power=-1), exhausted=OUTWARD)
        with self.assertRaises(Mismatch) as err:
            Image.bind().verify(PARITY, exhausted=Target())
        self.assertFalse(err.exception.accepted)
        self.assertEqual(len(err.exception.heads), 3)
        # Runs CX on *each* PORT. Only fails after the first rejection.
        bad = Program.compile(run(34), port(0, when=True), fix())
        with self.assertRaises(Mismatch) as err:
            Image.bind(bad).verify(PARITY)
        self.assertTrue(err.exception.accepted)
        self.assertEqual(len(err.exception.heads), 2)

    def test_measurement_feedback_and_witness(self):
        target = Target(mask=18, power=-1)
        feedback().verify(target, exhausted=Target())
        with self.assertRaises(Mismatch) as err:
            feedback(broken=True).verify(target)
        failure = err.exception
        self.assertEqual(len(failure.heads), 1)
        self.assertNotEqual(failure.heads[0][0], failure.heads[0][1])
        self.assertNotEqual(failure.got, target.apply(failure.x))
        # A corrected measurement can also change the phase sign alone.
        body = Program.compile(
            run(3),
            store(1, when="head", write=("r1", 1)),
            run(30),
            port(0, when="check_ok"),
            fix(when="r1"),
        )
        with self.assertRaises(Mismatch) as err:
            Image.bind(body).verify(PARITY)
        self.assertEqual(err.exception.got[1], -1)


@unittest.skipUnless(
    all(find_spec(k) for k in ("stim", "numpy", "pymatching")), "walking dependencies"
)
class PhysicalRequestTests(unittest.TestCase):
    def test_programmed_retry_and_inverse(self):
        from php.walk_lake_pair import Run

        image = compile_phase(14, inverse=True)
        for coin in (0, 1):
            sim = Run(p=2e-6, seed=1, strike=True)
            out = sim.execute(request=image.to_bytes(), coin=coin)
            self.assertTrue(out["released"])
            self.assertEqual([a["syndrome"] for a in sim.attempts], [3, 0])
            self.assertEqual(sim.target, Target(mask=14, power=-1))
            self.assertEqual(sim.known_frame, (14 << 5) if out["installed"] else 0)
            self.assertEqual(out["installed"], coin ^ 1)
            self.assertEqual(out["residual"], 0)
            self.assertAlmostEqual(out["fidelity"], 1)
            self.assertEqual(
                [i["gate"] for i in sim.issues if i["gate"]], list(image.routes[1:4])
            )
            self.assertEqual([s["right"] for s in sim.steps[71:]], list(image.tail))
            self.assertTrue(all(s["left"] == "HOLD" for s in sim.steps[71:]))
            self.assertEqual(sim.ch.t - sim.steps[-1]["stop"], 1 + 2 * sim.ch.h)
            self.assertFalse(sim.ch.ca.residual()[0])

    def test_causal_feedback_through_two_attempts(self):
        from php.walk_lake_pair import Run

        sim = Run(seed=2, p=2e-6, strike=True)
        out = sim.execute(request=feedback().to_bytes(), coin=0)
        self.assertTrue(out["released"])
        self.assertAlmostEqual(out["fidelity"], 1)
        self.assertEqual(sim.target, Target(mask=18, power=-1))
        self.assertEqual(len(sim.issues), 71)
        for n in range(2):
            log = sim.issues[35 * n :]
            self.assertIsNone(log[0]["head"])
            head = sim.decisions[16 * n]["value"]
            self.assertEqual(log[3]["head"], head)
            self.assertEqual(log[3]["after"], 4 * head)
            self.assertEqual(log[5]["before"], 4 * head)
            self.assertEqual(log[5]["after"], 0)
            self.assertEqual(log[5]["gate"], SWAP if head else None)
            self.assertEqual(log[34]["gate"], CX14 if n else None)
            self.assertEqual(log[34]["checks"], sim.attempts[n]["syndrome"])
        self.assertEqual(
            [i["gate"] for i in sim.issues if i["gate"]], [SWAP, SWAP, CX14]
        )

    def test_exhaustion_and_load_failure(self):
        from php.walk_lake_pair import Run

        sim = Run(p=0, strike=True)
        image = compile_phase(14, limit=1)
        with self.assertRaises(ValueError):
            sim.execute(request=image.to_bytes()[:-1])
        self.assertEqual(sim.ch.t, 0)
        self.assertFalse(sim.issues)
        result = sim.execute(request=image.to_bytes())
        self.assertTrue(result["exhausted"])
        self.assertFalse(result["released"])
        self.assertEqual(sim.target, Target((1, 2, 4, 16, 14)))
        self.assertEqual(len(sim.steps), 35)
        self.assertIsNone(sim.known_frame)
        with self.assertRaises(ValueError):
            sim.execute()
