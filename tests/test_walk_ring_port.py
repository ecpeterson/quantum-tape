"""Clock, occupancy and signed channel tests for the shared factory seam."""

from importlib.util import find_spec
import unittest

from php.walk_drive import Drive, Window


class RowTests(unittest.TestCase):
    def test_rows_opt_in(self):
        with self.assertRaises(ValueError):
            Drive(3, rows=1)
        with self.assertRaises(ValueError):
            Drive(3, slots=7, live=[14])
        q = Drive(3, slots=7, live=[14], rows=4)
        self.assertEqual(q.height, 4 * q.pitch)
        self.assertEqual(len(q.ids), q.width * q.height // 2)
        with self.assertRaises(ValueError):
            list(q.run(Window(joins=((0, 14),), prep={0: "Z"})))


@unittest.skipUnless(find_spec("stim"), "requires the walking dependencies")
class PortTests(unittest.TestCase):
    def test_busy_destination_and_work_slot(self):
        from php.walk_ring_port import inputs, schedule

        for occupied in (7, 13, 12, 19):
            q = Drive(3, slots=7, rows=4, live=(*inputs(), occupied))
            with self.assertRaisesRegex(ValueError, "overwrite"):
                list(q.run(next(schedule(3))))

    def test_reserved_seams_and_report_peaks(self):
        from php.walk_ring_port import inputs, path, schedule

        self.assertEqual(path(), (0, 7, 13, 12, 19))
        with self.assertRaises(ValueError):
            path(1)
        for bell, expected in ((True, [440, 337, 770]), (False, [171, 337, 446])):
            commands = list(schedule(7, bell=bell))
            length = sum(w.rounds or 7 for w in commands)
            self.assertEqual(length, 16 if bell else 28)
            q = Drive(7, slots=7, start=112 - length, live=inputs(), rows=4)
            peak = [0, 0, 0]
            for command in commands:
                for fr in q.run(command):
                    fr.check(q.width, q.height)
                    self.assertEqual(fr.roles[14:19], "IIIII")
                    n = len(fr.step.measure)
                    f = sum(y < 2 * q.pitch for x, y in fr.step.measure)
                    peak = list(map(max, zip(peak, (f, n - f, n), strict=True)))
            self.assertEqual(peak, expected)
            self.assertEqual(q.t, 112)
            self.assertEqual(q.live, frozenset(range(14, 20)))

    def test_transfer_and_restart(self):
        from php.walk_ring_port import build_port, check_successor

        for extra in (0, 2):
            for bell in (True, False):
                p = build_port(3, extra, bell=bell)
                self.assertEqual(p.drive.t, 56)
                self.assertEqual(len(p.records), p.circuit.num_measurements)
                self.assertEqual(len(p.flows), 12)
                self.assertEqual(p.report["comparisons"], 8 if bell else 3 * (4 + extra))
                before = p.drive.live
                successor = check_successor(p)
                self.assertEqual(p.drive.live, before)
                self.assertEqual(
                    successor["live"], [*range(5), *range(14 + extra * 7, 19 + extra * 7)]
                )

    def test_signs_use_both_windows(self):
        from php.walk_ring_port import build_port

        p = build_port(3)
        for b in "XZ":
            times = {p.records[m][0] for m in p.signs[19][b]}
            self.assertLess(min(times), 51)
            self.assertGreaterEqual(max(times), 51)
        # Omitting the measurement signs must break both transfer relations.
        import stim

        for f in p.flows[:2]:
            self.assertFalse(
                p.circuit.has_flow(stim.Flow(input=f.input_copy(), output=f.output_copy()))
            )
