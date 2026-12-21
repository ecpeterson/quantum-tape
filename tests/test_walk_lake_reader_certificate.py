"""Open MY port, adversarial timing, and a noisy incoming walk."""

import unittest
from dataclasses import replace
from importlib.util import find_spec
from itertools import product
from random import Random
from unittest.mock import patch

HAVE = all(find_spec(k) for k in ("stim", "numpy", "pymatching"))
if HAVE:
    import stim

    from php.walk_circuit import data_sites
    from php.walk_lake_bounded_join import bounded_matching
    from php.walk_lake_channel import Channel, parity, wire
    from php.walk_lake_reader_certificate import certify
    from php.walk_lake_sources import SourceShot, rounds
    from php.walk_lake_y_read import YRead, readout
    from php.walk_y import _operators
    from tests.test_walk_lake_launch_review import _short_y


def _effects(program):
    sim = stim.FlipSimulator(batch_size=1, disable_stabilizer_randomization=True)
    sim.do(program)
    return sim.get_measurement_flips(instance_index=0)


def _cut_effect(reader, injected):
    # The first layer of the physical reader only resets ancillas.
    # A data fault here is on an occupied idle of that layer.
    body = stim.Circuit()
    for i, op in enumerate(reader.body):
        if op.name == "TICK" and i:
            for point, pauli in injected.items():
                body.append(pauli + "_ERROR", [reader.ids[point]], 1)
            body += reader.body[i:]
            return _effects(body)
        body.append(op)
    raise AssertionError("no first layer")


def _attack(d, length):
    """Move the launch attack onto physical reader resets by adjunction."""
    if length == (d + 1) // 2:
        reader = readout(d)
    else:
        with (
            patch(
                "php.walk_lake_y_read._launch", lambda d, ids: _short_y(d, ids, length)
            ),
            patch("php.walk_lake_y_read.certify"),
        ):
            reader = readout.__wrapped__(d)
    m = d // 2
    pair = {reader.ids[2 * m, 2 * y] for y in (m + 1, m + 2)}
    tick = -1
    program = stim.Circuit()
    count = 0
    for op in reader.body:
        program.append(op)
        if op.name == "TICK":
            tick += 1
        if op.name in ("R", "RX") and tick <= 6 * length + 1:
            for q in op.targets_copy():
                if q.value in pair:
                    program.append(
                        "X_ERROR" if op.name == "R" else "Z_ERROR", [q.value], 1
                    )
                    count += 1
    record = _effects(program)
    if length == (d + 1) // 2:
        return count, reader._shot(record, 0.001, None, relative=True)

    def fired(bits):
        return sum(int(record[i]) for i in bits) % 2

    # Use the signed identities directly, including for deliberately
    # malformed schedules. A zero syndrome needs an empty correction.
    shot = SourceShot(
        rounds(d, "Y"),
        tuple(i for i, row in enumerate(reader.detectors) if fired(row)),
        0,
        fired(reader.sign),
        tuple(q for q, row in reader.checks.items() if fired(row)),
        0,
        0,
        (),
    )
    return count, shot


@unittest.skipUnless(HAVE, "walking dependencies")
class ReaderCertificateTests(unittest.TestCase):
    def test_reverse_indexed_rows(self):
        for d in (3, 5, 7, 9):
            audit = certify(readout(d))
            self.assertEqual(audit["ports"], d * d - 1)
            self.assertGreater(audit["idles"], d * d)
            if d == 7:
                self.assertEqual(audit["locations"], 5934)
                self.assertEqual(audit["alternatives"], 34180)

    def test_signed_flows_alone_would_miss_wrong_noise_labels(self):
        reader = readout(7)
        _, y = _operators(reader.d, 0, reader.ids)
        i = reader.expected.index(0)
        bad_sign = tuple(sorted(set(reader.sign) ^ set(reader.detectors[i])))
        self.assertNotEqual(reader.sign, bad_sign)
        self.assertTrue(reader.body.has_flow(stim.Flow(input=y, measurements=bad_sign)))
        with self.assertRaisesRegex(ValueError, "dual record"):
            certify(replace(reader, sign=bad_sign))
        # Preserve the set of detectors but break the matching graph IDs.
        permuted = list(reader.detectors)
        i, j = [k for k, s in enumerate(reader.expected) if s == 0][:2]
        permuted[i], permuted[j] = permuted[j], permuted[i]
        with self.assertRaisesRegex(ValueError, "dual record"):
            certify(replace(reader, detectors=tuple(permuted)))
        with self.assertRaisesRegex(ValueError, "missing idle"):
            certify(reader, noisy=reader.noisy(0.001, idle=0))
        mutated = stim.Circuit(str(reader.noisy(0.001)).replace("SQRT_X_DAG", "H", 1))
        with self.assertRaisesRegex(ValueError, "adjoint gate"):
            certify(reader, noisy=mutated)
        inverted = stim.Circuit(
            str(reader.noisy(0.001)).replace("M(0.001) ", "M(0.001) !", 1)
        )
        with self.assertRaisesRegex(ValueError, "physical target"):
            certify(reader, noisy=inverted)

    def test_production_compilation_rejects_short_css_prefix(self):
        def short(d, ids):
            return _short_y(d, ids, 1)

        with (
            patch("php.walk_lake_y_read._launch", short),
            patch("php.walk_lake_reader_certificate._launch", short),
            self.assertRaisesRegex(ValueError, "stationary CSS"),
        ):
            readout.__wrapped__(7)

    def test_cut_paulis_superpose_on_noisy_histories(self):
        # Inner detectors are independent of *all* data Paulis at the
        # cut, including high-weight ones, even with a noisy reader.
        d, p = 7, 0.0005
        reader = readout(d)
        sites = sorted(data_sites(d))
        rng = Random(19)
        nonempty = set()
        for phase, slot, seed in product(range(3), ("D0", "D4"), (3, 17, 29)):
            inserted = {q: rng.choice("XYZ") for q in rng.sample(sites, 14)}
            original = reader.flips(p, seed)
            modified = original ^ _cut_effect(reader, inserted)
            checked = [
                reader._shot(record, p, None, relative=True)
                for record in (original, modified)
            ]
            with bounded_matching():
                bounded = [
                    reader._shot(record, p, None, relative=True)
                    for record in (original, modified)
                ]

            def run(
                shot,
                add_to_walker,
                *,
                slot=slot,
                seed=seed,
                phase=phase,
                inserted=inserted,
            ):
                c = Channel(d, p=p, seed=seed, phase=phase)
                for i in range(5):
                    c.prep(f"D{i}")
                if slot == "D4":
                    c.join([("join", "Z", "D3", "D4")])
                else:
                    c.join([("join", "Z", "D0", "D1")])
                # Input to the old station already has a nonzero final
                # expansion independent of its own noisy instrument.
                c.add_idle_fault(c.t + c.h - 1, slot, (d + 1, d - 1), "Y")
                if add_to_walker:
                    for (x, y), op in inserted.items():
                        c.add_idle_fault(c.t + c.h - 1, slot, (x + 1, y - 1), op)
                c.span(c.h, read={"D3": "X"} if slot == "D4" else {})
                old = c.active[slot]
                if not add_to_walker and any(q[0] == old for q in c.pending):
                    nonempty.add("expansion")
                if any(
                    q[0] == old
                    for plane in c.ca.fields
                    for field in plane
                    for q in field
                ):
                    nonempty.add("moving")
                with patch.object(YRead, "sample", return_value=shot):
                    mask = c.read_y(slot, seed)
                c.span(c.h)
                # For MY only the XOR of the old lifetime's X,Z signs
                # matters. An arbitrary spectator retains both signs.
                return (
                    c.hits,
                    c.ca.rejected,
                    c.ca.fields,
                    c.ca.word,
                    c.truth & ~mask,
                    parity(c.truth, mask),
                )

            for base, perturbed in (checked, bounded):
                self.assertEqual(base.internal, perturbed.internal)
                self.assertEqual(base.correct_checks, perturbed.correct_checks)
                self.assertEqual(base.correct_z, perturbed.correct_z)
                if base.internal:
                    nonempty.add("matcher")
                self.assertEqual(run(perturbed, False), run(base, True))
        self.assertEqual(nonempty, {"matcher", "moving", "expansion"})

    def test_short_css_prefix_hides_a_wrong_result(self):
        for d in (7, 9):
            for length in (0, 1, (d + 1) // 2):
                resets, shot = _attack(d, length)
                self.assertEqual(resets, 2 * length + 2)
                self.assertEqual(shot.internal, ())
                self.assertEqual(shot.z, 1)
                for phase in range(3):
                    c = Channel(d, phase=phase)
                    i = c.prep("D0")
                    # The station part of the attack and the final walker
                    # error together have total weight 2*length + 3.
                    c.add_idle_fault(c.h - 1, "D0", (d + 1, d - 1), "Z")
                    c.span(c.h)
                    with patch.object(YRead, "sample", return_value=shot):
                        mask = c.read_y("D0", seed=1)
                    self.assertEqual(len(c.pending), 2)
                    self.assertEqual({s for _, s, _, _ in c.pending}, {0, 1})
                    c.span(c.h)
                    self.assertFalse(c.ca.rejected)
                    self.assertFalse(any(map(any, c.ca.fields)))
                    self.assertEqual(c.ca.word & mask, wire(i, 0) | wire(i, 1))
                    self.assertEqual(parity(c.truth ^ c.ca.word, mask), 1)
