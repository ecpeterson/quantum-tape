"""Selected physical MY faults that distinguish the two station solvers.

These are upper bounds on the number of faults needed for a wrong sign.
If the bounded solver improves, update the recorded outcomes and analysis
in docs/walking-lake-reader-witness.md together with these tests.
"""

import unittest
from contextlib import nullcontext
from importlib.util import find_spec
from shutil import which
from tempfile import TemporaryDirectory
from unittest.mock import patch

HAVE = all(find_spec(name) for name in ("numpy", "stim", "pymatching"))
if HAVE:
    import stim

    from php.walk_lake_bounded_join import bounded_matching
    from php.walk_lake_y_read import YRead, readout


# One X on each named CZ endpoint, followed by a readout flip. Ticks
# count TICK instructions from the start of the inverse station circuit.
# Key = d. Columns = ticks 3d+7 and 3d+11. The final flip is at 3d+16.
CZ_ENDPOINTS = {
    7: ((75,), (41,)),
    9: ((133,), (54, 107)),
    11: ((), (67, 132, 196)),
    13: ((297,), (80, 157, 233)),
    15: ((403,), (93, 182, 270, 359)),
    17: ((), (106, 207, 307, 408, 508)),
}
P = 2e-6  # Calibrate both station graphs identically. No random noise here.


def inject(reader):
    d = reader.d
    early, late = CZ_ENDPOINTS[d]
    cz = {3 * d + 7: early, 3 * d + 11: late}
    report = 3 * (d - 1) // 2
    sim = stim.FlipSimulator(batch_size=1, disable_stabilizer_randomization=True)
    found = []
    tick = 0
    for gate in reader.body:
        tick += gate.name == "TICK"
        if tick == 3 * d + 16 and gate.name == "M":
            if report in [q.value for q in gate.targets_copy()]:
                sim.do(stim.Circuit(f"X_ERROR(1) {report}"))
                found.append((tick, (report,)))
        sim.do(gate)
        if tick in cz and gate.name == "CZ":
            targets = [q.value for q in gate.targets_copy()]
            for q in cz[tick]:
                if q in targets:
                    i = targets.index(q) & ~1
                    found.append((tick, tuple(targets[i : i + 2])))
                    sim.do(stim.Circuit(f"X_ERROR(1) {q}"))
    if len(set(found)) != len(found) or len(found) != 1 + len(early) + len(late):
        raise ValueError(f"Expected faults at distinct physical locations for d={d}")
    return sim.get_measurement_flips(instance_index=0)


@unittest.skipUnless(HAVE, "walking dependencies")
class ReaderWitnesses(unittest.TestCase):
    def test_distance_seven_corrections(self):
        import numpy as np

        from php.walk_lake_bounded_join import station
        from php.walk_lake_source_certificate import BOUNDARY, checked_chain
        from php.walk_lake_sources import _matching

        graph = _matching(7, "Y", P, P / 10)
        hits = {174, 190, 198, 214}
        syndrome = np.zeros(graph.num_detectors, dtype=np.uint8)
        syndrome[list(hits)] = 1
        weighted, _ = checked_chain(graph, syndrome)
        self.assertEqual(weighted, {(BOUNDARY, 174), (190, 198), (BOUNDARY, 214)})
        installed, _ = station(graph)
        self.assertEqual(
            installed.solve(hits),
            {(174, 182), (182, 190), (198, 206), (206, 214)},
        )

    def test_two_solvers_on_identical_physical_records(self):
        for d in CZ_ENDPOINTS:
            with self.subTest(d=d):
                reader = readout(d)
                flips = inject(reader)
                weighted = reader._shot(flips, P, P / 10, relative=True)
                with bounded_matching():
                    bounded = reader._shot(flips, P, P / 10, relative=True)
                self.assertEqual(weighted.internal, bounded.internal)
                if d == 7:
                    self.assertEqual(weighted.internal, (174, 190, 198, 214))
                for shot in (weighted, bounded):
                    self.assertEqual(shot.raw_z, 1)
                    self.assertEqual(shot.checks, ())
                self.assertEqual((weighted.z, bounded.z), (0, 1))


@unittest.skipUnless(
    HAVE and which("iverilog") and which("vvp"), "walking dependencies and Icarus"
)
class ProtectedReaderWitness(unittest.TestCase):
    def test_released_direct_t_has_undetected_z(self):
        from php.walk_lake_auto_t import _experiment
        from php.walk_lake_buffer_bound import _check, _simulator, certify
        from php.walk_lake_program import compile_parity_t
        from php.walk_lake_rtl import compile_rtl

        reader = readout(7)
        flips = inject(reader)
        plan = certify(7)["design"]
        job = compile_parity_t(raw=True, direct=True)
        with TemporaryDirectory() as tmp:
            exe = compile_rtl(build=tmp, protected=True, reader_depth=plan["depth"])
            for solver, residual in ((nullcontext, 0), (bounded_matching, 1 << 7)):
                # Feed the same physical record into the selected solver.
                # All other physical locations are clean, including the T seed.
                with (
                    self.subTest(solver=solver.__name__),
                    solver(),
                    patch.object(
                        YRead,
                        "sample",
                        side_effect=lambda *args: reader._shot(
                            flips, P, P / 10, relative=True
                        ),
                    ) as sampled,
                ):
                    report, sim = _experiment(
                        job,
                        seed=29,
                        p=0,
                        echo=False,
                        strikes=(),
                        run_cls=_simulator(exe, plan),
                        meter_bits=4,
                    )
                    sampled.assert_called_once()
                    _check(sim, plan)
                    self.assertTrue(report["released"])
                    self.assertEqual(
                        (report["terminal_tick"], report["mid"]), (4368, 3)
                    )
                    self.assertEqual(sim.rtl["outframe"], residual)
                    self.assertEqual(report["residual"], residual)
                    # Score all eight clean-input columns with a common phase.
                    err = report["score"]["max_entry_error"]
                    if residual:
                        self.assertGreater(err, 0.1)
                    else:
                        self.assertLess(err, 1e-12)
