"""Independent response support, shifted Y identities and an open-face attack."""

import unittest
from importlib.util import find_spec
from itertools import product
from unittest.mock import patch

HAVE = all(find_spec(k) for k in ("stim", "numpy", "pymatching"))
if HAVE:
    import stim

    from php.walk_circuit import checks, data_sites, step
    from php.walk_faults import _wire
    from php.walk_lake_pair import Run
    from php.walk_lake_program import Image
    from php.walk_lake_source_response import physical_responses as _physical
    from php.walk_lake_source_response import projected_responses
    from php.walk_lake_sources import (
        SourceShot,
        _circuit,
        _memory,
        _support,
        rounds,
    )
    from php.walk_source import source


def _y_rows(d, ports, common_time=False):
    """One bit per r of the dual family on the closed Y source."""
    src = source(d)
    old = [q for op, q in src.layers[-14]]
    full = (1 << d) - 1
    out = []
    for _, terms in src.detectors:
        if len(terms) == 1:
            out.append(0)
            continue
        t, site = divmod(terms[0], len(old))
        a, b = (x // 2 for x in old[site])
        if (a + b) % 2:  # old Z, southwest
            mask = (1 << min(b, d - a)) - 1
        else:  # old X, northeast
            mask = full ^ ((1 << max(b, d - a)) - 1)
        # Carry that product from old extraction floor(r/2) up through P.
        if common_time:
            out.append(mask if t == d // 2 else 0)
        else:
            out.append(mask & ((1 << (2 * t + 2)) - 1))

    # Carry Q into the first CSS comparison, then through the entire
    # suffix and the departure checks. Shift X to r and Z to d-1-r.
    ordinary = list(step(d, stationary=True).expand)
    for x, y in [*src.checks, *(ordinary * (d // 2)), *ports]:
        a, b = x // 2, y // 2
        if (a + b) % 2:
            out.append(full ^ ((1 << b) - 1))
        else:
            out.append((1 << (d - a)) - 1)
    return [*out, 0, full]


def _short_y(d, ids, length):
    """Vary only the stationary suffix, keeping the launch pitch."""
    src = source(d)
    lines = []
    for layer in src.layers[6 * length :]:
        lines.append("TICK")
        for op, *sites in layer:
            lines.append(" ".join([op, *(str(ids[s]) for s in sites)]))
    tail, comparisons, previous, signs = _memory(
        d, ids, length, src.checks, src.num_measurements
    )
    signs[1] ^= set(src.sign)
    return (
        lines + tail,
        [terms for _, terms in src.detectors] + comparisons,
        previous,
        signs,
    )


def _attack(d, length):
    """Inject a real pair of report errors down the Y handoff and one data Z."""
    if length == (d + 1) // 2:
        c, ports = _circuit(d, "Y", 0, 0, 0)
    else:
        with patch(
            "php.walk_lake_sources._launch", lambda d, ids: _short_y(d, ids, length)
        ):
            c, ports = _circuit.__wrapped__(d, "Y", 0, 0, 0)
    m = d // 2
    pair = {_wire(d, (2 * m, 2 * y)) for y in (m + 1, m + 2)}
    # Leave earlier old reports untouched. Target transition and CSS records.
    start = (m + 1) * (d * d - 1)
    bad = stim.Circuit()
    count = 0
    injected = False
    for op in c:
        if op.name in ("M", "MX") and bad.num_measurements >= start:
            for target in op.targets_copy():
                hit = int(target.value in pair)
                bad.append(op.name, [target.value], hit)
                count += hit
            continue
        if not injected and op.name == "DETECTOR":
            bad.append("Z_ERROR", [_wire(d, (d, d))], 1)
            injected = True
            count += 1
        bad.append(op)
    detectors, labels = bad.compile_detector_sampler(seed=2).sample(
        1, separate_observables=True
    )
    n = c.num_detectors - len(ports)
    affected = tuple(q for q, hit in zip(ports, detectors[0, n:], strict=True) if hit)
    internal = tuple(i for i, hit in enumerate(detectors[0, :n]) if hit)
    x, z = map(int, labels[0])
    # With an empty internal syndrome any positive-cost graph chooses no edges.
    return count, SourceShot(rounds(d, "Y"), internal, x, z, affected, 0, 0, ())


@unittest.skipUnless(HAVE, "walking dependencies")
class LaunchReviewTests(unittest.TestCase):
    def test_intact_support_from_the_gates(self):
        for d, kind in product((3, 7, 9), "TY"):
            with self.subTest(d=d, kind=kind):
                c, ports = _support(d, kind)
                n = c.num_detectors
                direct = set(_physical(c, [1 << j for j in range(n + 2)]))
                direct.discard(0)
                actual = set()
                for term in c.detector_error_model(decompose_errors=False):
                    if term.type != "error":
                        continue
                    key = 0
                    for t in term.targets_copy():
                        self.assertTrue(
                            t.is_relative_detector_id() or t.is_logical_observable_id()
                        )
                        key ^= 1 << (t.val + (n if t.is_logical_observable_id() else 0))
                    actual.add(key)
                # The compiler uses sparse sets and opens the departing face.
                # Invert that relabeling independently of the dense bit masks.
                internal = n - len(ports)
                lifted = {
                    sum(1 << i for i in hits)
                    + sum(1 << (n + i if i < 2 else internal + i - 2) for i in labels)
                    for hits, labels in projected_responses(c, internal)
                }
                self.assertEqual(len(direct ^ lifted), 0)
                self.assertEqual(len(actual - direct), 0)
                self.assertEqual(len(direct - actual), 0)

    def test_y_representatives(self):
        for d in (3, 7, 9, 13, 17):
            with self.subTest(d=d):
                c, ports = _support(d, "Y")
                weights = _y_rows(d, ports)
                self.assertEqual(len(weights), c.num_detectors + 2)
                score = max(x.bit_count() for x in _physical(c, weights))
                self.assertLessEqual(score, 5)
                if d == 17:
                    common = _y_rows(d, ports, True)
                    self.assertGreaterEqual(
                        max(x.bit_count() for x in _physical(c, common)), d - 1
                    )

    def test_short_suffix(self):
        for d in (7, 9, 17, 19):
            m = d // 2
            for length in (0, 1, m + 1):
                with self.subTest(d=d, length=length):
                    count, shot = _attack(d, length)
                    self.assertEqual(count, 2 * length + 3)
                    self.assertFalse(shot.internal)
                    self.assertEqual((shot.x, shot.z), (0, 1))
                    self.assertEqual(
                        set(shot.checks), {(2 * m + 2, 2 * m), (2 * m, 2 * m + 4)}
                    )

    def test_open_suffix_has_local_data_lift(self):
        """For arbitrary suffix faults the final Pauli accounts for all labels."""
        for d, kind in product((7, 9, 13), "TY"):
            c, ports = _support(d, kind)
            ticks = [k for k, op in enumerate(c) if op.name == "TICK"]
            length = d if kind == "T" else (d + 1) // 2
            cut = ticks[-6 * length]
            # Telescope each ordinary check from the clean baseline through
            # the probe. For Y the first incoming comparison uses Q.
            names = {q: 1 << j for j, q in enumerate(ports)}
            n = len(names)
            ordinary = list(step(d, stationary=True).expand)
            first = ordinary if kind == "T" else list(source(d).checks)
            weights = [0] * (c.num_detectors - (length + 1) * n)
            weights.extend(
                names[q] for q in [*first, *(ordinary * (length - 1)), *ports]
            )
            weights.extend((1 << n, 2 << n))

            # Independently probe the true output data Pauli and map it to
            # the expected checks and frame signs. Separate tags count its
            # weight without cancellation between distinct data sites.
            terminal = {}
            width = n + 2
            for i, (x, y) in enumerate(sorted(data_sites(d))):
                tag = 1 << (width + 2 * i)
                u = tag ^ ((1 if kind == "T" else 2) << n if x == 1 else 0)
                v = (tag << 1) ^ (2 << n if y == 1 else 0)
                terminal[_wire(d, (x, y))] = [u, v]
            for q, (basis, support) in checks(d).items():
                for site in support:
                    terminal[_wire(d, site)]["ZX".index(basis)] ^= names[q]
            union = largest = 0
            one_per_site = (4 ** (d * d) - 1) // 3
            for delta in _physical(c, weights, terminal=terminal, cut=cut):
                union |= delta
                tags = delta >> width
                largest = max(
                    largest,
                    ((tags | (tags >> 1)) & one_per_site).bit_count(),
                )
            self.assertEqual(union & ((1 << width) - 1), 0)
            self.assertGreater(largest, 0)
            self.assertLessEqual(largest, 4)

    def test_wrong_y_reaches_consumer(self):
        for d in (7, 9):
            _, shot = _attack(d, 0)
            for phase in range(3):
                with self.subTest(d=d, phase=phase):
                    sim = Run(d=d, p=0, phase=phase)
                    normal = sim.ch.source

                    def insert(slot, kind, actual, normal=normal, shot=shot):
                        if slot == "D5":
                            self.assertEqual(kind, "Y")
                            return normal(slot, kind, shot)
                        return normal(slot, kind, actual)

                    sim.ch.source = insert
                    result = sim.execute_sequence([Image.bind().to_bytes()], coins=[1])
                    self.assertTrue(result["released"])
                    self.assertEqual(result["residual"], 544)
                    self.assertLess(result["fidelity"], 1e-15)
