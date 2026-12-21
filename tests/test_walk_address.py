"""End-to-end checks of the off-board planner and the open physical channel."""

from importlib.util import find_spec
import unittest

from php.walk_address import Op, compile_gate, compile_program, crc8, decode, gates, pack


class CompilerTests(unittest.TestCase):
    def test_wire_fields_and_safety(self):
        self.assertEqual(crc8(b"123456789"), 0xF4)
        self.assertEqual(pack([]), bytes(13) + b"\xff")
        for invalid in (bytes(14), b"", b"\xff" * 14, bytes(13)):
            with self.assertRaises(ValueError):
                decode(invalid)
        for data in ([0x80], [0x01], [Op.RIGHT << 3 | 4]):
            raw = bytes(data) + bytes(12)
            with self.assertRaises(ValueError):
                decode(raw + bytes([crc8(raw) ^ 255]))
        for args in (("SWAP", 1, 1), ("CX", 4, 5), ("CX", False, 3), ("X", 0, 1)):
            with self.assertRaises(ValueError):
                compile_gate(*args)
        for steps in ([(Op.WALK, 0)] * 14, [(Op.DOWN, 1)], [(Op.UP, 1)], [(Op.LEFT, 0)]):
            with self.assertRaises(ValueError):
                pack(steps)

    def test_coverage_and_counts(self):
        packets = set()
        for kind, a, b in gates():
            packet = compile_gate(kind, a, b)
            self.assertEqual(len(packet), 14)
            self.assertEqual(crc8(packet), 0xF3)
            commands = decode(packet)
            self.assertEqual(len(commands), 13)
            k = abs(a - b)
            size = 3 if k == 1 else 2 * k + (5 if kind == "CX" else 2)
            self.assertEqual(sum(bool(w.joins) for w in commands), size)
            packets.add(packet)
            if kind == "SWAP":
                self.assertEqual(packet, compile_gate(kind, b, a))
        self.assertEqual(len(packets), 30)

    def test_frame_composition(self):
        from php.walk_address_circuit import symbolic, expected

        cases = list(gates())
        for first in cases:
            for second in cases:
                program = [first, second]
                _, masks, _ = symbolic(7, compile_program(program))
                self.assertEqual(masks, expected(program))


@unittest.skipUnless(find_spec("stim") and find_spec("numpy"), "walking dependencies")
class PhysicalTests(unittest.TestCase):
    def test_continuous_instrument(self):
        from php.walk_address_noise import Job, PROGRAM
        from php.walk_address_circuit import compile_checked
        from php.walk_gate_audit import _verify
        from php.walk_circuit import logical_sites
        import stim

        job = Job(3, PROGRAM)
        self.assertEqual(job.code.audit()["comparisons"], 168)
        c = job.annotated(0)
        self.assertEqual(c.num_observables, 10)
        self.assertEqual(c.num_detectors, len(job.pos))
        self.assertEqual(sum(op.name == "MPP" for op in c), 2)
        events, logical = c.compile_detector_sampler(seed=423).sample(8, separate_observables=True)
        self.assertFalse(events.any() or logical.any())
        tile = job.code.tile
        tab = stim.Tableau(5)
        for kind, a, b in PROGRAM:
            tab.append(stim.Tableau.from_named_gate(kind), [a, b])
        ids = {tuple(q): i for i, q in tile.circuit.get_final_qubit_coordinates().items()}

        def sites(i, axis):
            return [ids[q] for q in logical_sites(3, axis, offset=8 * i)]

        signs = {(k[0], "ABCDE".index(k[1])): set(v) for k, v in tile.byproducts.items()}
        words = [b.rjust(i + 1, "_").ljust(5, "_") for i in range(5) for b in "XYZ"]
        self.assertEqual(_verify(tile.circuit, tab, signs, sites, sites, words), 15)
        for g in (("CX", 4, 0), ("SWAP", 0, 4)):
            self.assertEqual(compile_checked(3, [g]).audit()["flows"], 10)

    def test_joint_decoder(self):
        from php.walk_address_noise import Job, PROGRAM
        from php.walk_stream_channels import select
        from php.walk_stream_inputs import _samples

        job = Job(3, PROGRAM)
        graph, pages = job.decoder()
        for hits, truth in _samples(job.annotated(0), 42, 1):
            repair, remaining, _ = select(hits, pages, isolate=job.pos, period=job.period)
            word, left, _ = graph.decode(remaining, job.scales, prefer_count=True)
            self.assertFalse(left)
            self.assertEqual(repair ^ word, truth)
        # Replay a physical fault signature spanning an actual lap join.
        # The filter must see both endpoints together.
        edge = next(
            e
            for e in graph.columns
            if len(e.detectors) == 2
            and sorted(job.pos[u][0] for u in e.detectors) == [55, 56]
            and any(h == e.detectors and b == e.label for h, b in pages[max(e.detectors)])
        )
        word, left, wins = select(edge.detectors, pages, isolate=job.pos, period=job.period)
        self.assertFalse(left)
        self.assertEqual(wins, [edge.detectors])
        self.assertEqual(word, edge.label)

    def test_joint_timing_and_channel(self):
        from php.walk_address_parity import check_channel, check_schedule

        self.assertEqual(check_channel(), 2048)
        for j in (0, 1):
            for bell, start in ((True, 96), (False, 84)):
                record = check_schedule(7, j, bell=bell)
                self.assertEqual(record["laps"][0]["port_start"], start)
                self.assertEqual(record["comparisons"], 336)
                self.assertLessEqual(max(max(row["peak_reports"]) for row in record["laps"]), 507)
        self.assertEqual(check_schedule(13, 1)["comparisons"], 3 * 14 * 14)
