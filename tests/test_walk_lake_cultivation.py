"""The station cut and physical layout, without importing the optional generator."""

from importlib.util import find_spec
import unittest


HAVE = all(find_spec(m) for m in ("numpy", "stim", "pymatching"))
if HAVE:
    import stim

    from php.walk_circuit import checks, data_sites, emit_basis, emit_round, logical_sites, step
    from php.walk_lake_cultivation import D, PITCH, depart, footprint, open_face, screen


def reference(b):
    """Make a small deterministic ±X or ±Z source ending like the reference.

    Use an independent random bit to select the sign of the logical
    preparation. Its parity with the terminal probe is deterministic.
    """
    sites = sorted(data_sites(D) | set(checks(D)))
    ids = {q: i for i, q in enumerate(sites)}
    coords = {i: (y, x + PITCH) for (x, y), i in ids.items()}
    coin = len(sites)
    c = stim.Circuit(f"RX {coin}\nM {coin}")
    emit_basis(c, ids, dict.fromkeys(data_sites(D), b), "R")
    other = "Z" if b == "X" else "X"
    for q in logical_sites(D, other):
        c.append("C" + other, [stim.target_rec(-1), ids[q]])
    for _ in range(3):
        emit_round(c, ids, step(D, stationary=True))
    c.append("TICK")
    c += stim.Circuit("MPP " + "*".join(b + str(ids[q]) for q in sorted(logical_sites(D, b))))
    c.append("OBSERVABLE_INCLUDE", [stim.target_rec(-1), stim.target_rec(-c.num_measurements)], 0)
    return c, coords


@unittest.skipUnless(HAVE, "walking dependencies")
class CultivationBoundary(unittest.TestCase):
    def test_actual_walk_and_sensitive_controls(self):
        for b in "XZ":
            circuit, coords = reference(b)
            _, face, signs = open_face(circuit, coords)
            self.assertEqual((len(face), signs), (48, [0]))
            result = screen(depart(circuit, coords, b, p=0.001))
            self.assertEqual(result["detectors"], 48 * (PITCH + 1))
            self.assertGreater(result["signatures"], 0)
            self.assertFalse(result["silent_single"] or result["conflicting_patterns"])
            for omit, problem in (("face", "detectors"), ("logical", "observables")):
                with self.assertRaisesRegex(ValueError, "non-deterministic " + problem):
                    depart(circuit, coords, b, omit=omit).detector_error_model()

    def test_site_checks_and_reverse_direction(self):
        circuit = stim.Circuit("CX 0 1\nTICK")
        coords = {0: (0, 14), 1: (1, 15)}
        report = footprint(circuit, coords)
        self.assertEqual(report["reversed_edges"], [((126, 0), (127, 1))])
        with self.assertRaisesRegex(ValueError, "simultaneous"):
            footprint(stim.Circuit("CX 0 1 1 0"), coords)
        for q in ((3, 15), (1, 35), (17, 15)):
            with self.assertRaises(ValueError):
                footprint(circuit, {0: coords[0], 1: q})

    def test_detects_single_and_paired_failures(self):
        bad = screen(stim.Circuit("R 0\nX_ERROR(0.01) 0\nM 0\nOBSERVABLE_INCLUDE(0) rec[-1]"))
        self.assertTrue(bad["silent_single"])
        pair = screen(stim.Circuit("""
            R 0 1
            X_ERROR(0.01) 0 1
            M 0 1
            DETECTOR rec[-1] rec[-2]
            OBSERVABLE_INCLUDE(0) rec[-1]
        """))
        self.assertFalse(pair["silent_single"])
        self.assertEqual(pair["conflicting_patterns"], 1)
