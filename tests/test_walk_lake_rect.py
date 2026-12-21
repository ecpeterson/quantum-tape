"""Check sparse samples against the six-layer walker and signed flows."""

import unittest
from importlib.util import find_spec
from itertools import product

from php.walk_circuit import _template, checks, data_sites, logical_sites
from php.walk_lake_rect import Sampler, _plan

HAVE = all(find_spec(pkg) for pkg in ("numpy", "pymatching", "stim"))


def _forward(d, shape, phase):
    """Directly conjugate an inserted Pauli through the remaining CX layers."""
    from php.walk_tile import _lower_x

    h = 2 * d + 1 if shape == "vertical" else d
    w = 2 * d + 1 if shape == "horizontal" else d
    dy = 1 - 2 * phase
    g = _template(h, w, dy)
    old = checks(h, width=w)
    rows = []
    for (x, y), (basis, support) in old.items():
        out = {(i + 1, j + dy) for i, j in support}
        rows.append(
            ((x // 2, y // 2), basis, g.contract[x, y], g.expand[x + 1, y + dy] ^ out)
        )
    lines = []
    for name, reads in g.observable.items():
        out = {(x + 1, y + dy) for x, y in logical_sites(h, name, width=w)}
        lines.append((name[0], reads ^ out))
    if shape == "vertical":
        reads = {(x - phase, y - phase) for x, y in _lower_x(d, phase)}
        out = {(x + 1, y + dy + 2 * d + 2) for x, y in logical_sites(d, "X")}
        lines.append(("X", reads ^ out))

    def effects(f):
        x = {q for q, p in zip(f.sites, f.pauli) if p in "XY"}
        z = {q for q, p in zip(f.sites, f.pauli) if p in "YZ"}
        for layer in g.cx[f.layer :]:
            x ^= {t for c, t in layer if c in x}
            z ^= {c for c, t in layer if t in z}
        anti = {"X": z, "Z": x}
        u = tuple(q for q, b, a, _ in rows if len(anti[b] & a) % 2)
        v = tuple(q for q, b, _, a in rows if len(anti[b] & a) % 2)
        signs = [len(anti[b] & support) % 2 for b, support in lines]
        return (u, v, *signs, *([0] if shape == "single" else []))

    return effects


class RectangleTests(unittest.TestCase):
    @unittest.skipUnless(find_spec("stim"), "Stim")
    def test_every_physical_pauli(self):
        for shape, phase in product(("single", "horizontal", "vertical"), (0, 1)):
            expected = _forward(3, shape, phase)
            double = shape != "single"
            for edge in (False, True):
                prep = (None, "X") if double else "Z"
                read = ("Z", None) if double else "X"
                plan = _plan(
                    3,
                    shape,
                    phase,
                    prep if edge else None,
                    read if edge else None,
                    double and edge,
                    double and edge,
                )
                for loc in plan.locations:
                    for labels in product("IXYZ", repeat=len(loc[2])):
                        if set(labels) == {"I"}:
                            continue
                        f = plan.fault(loc, "".join(labels))
                        self.assertEqual((f.u, f.v, f.x, f.z, f.b), expected(f), f)

    @unittest.skipUnless(HAVE, "walking dependencies")
    def test_channels_match_compiled_swap(self):
        """Compare every site and channel, including simultaneous cut changes."""
        from php.walk_faults import _noisy
        from php.walk_tile import tile

        d = 3
        pitch = 2 * d + 2
        for phase in (0, 1):
            c = tile(d, "SWAP", phase=phase, before=0, after=0).circuit
            ids = {tuple(q): k for k, q in c.get_final_qubit_coordinates().items()}
            live = {
                ids[q] for i in (0, 1) for q in data_sites(d, phase, offset=i * pitch)
            }
            gates = [
                l
                for l in str(c).splitlines()
                if not l.startswith(("QUBIT_COORDS", "DETECTOR"))
            ]
            noise, _ = _noisy(gates, 0.001, 0.0001, live, None, ())
            tick = -1
            expected = []
            for line in noise:
                op, *targets = line.split()
                if op == "TICK":
                    tick += 1
                if "(" not in op:
                    continue
                width = 2 if op.startswith("DEPOLARIZE2") else 1
                for i in range(0, len(targets), width):
                    wires = tuple(map(int, targets[i : i + width]))
                    expected.append((tick, op.partition("(")[0], wires))

            source = Sampler(d, 1, seed=18, idle=1)
            actual = []
            channels = {
                "R": "X_ERROR",
                "RX": "Z_ERROR",
                "I": "DEPOLARIZE1",
                "CX": "DEPOLARIZE2",
            }

            for k, slot, shape, prep, read in (
                (0, 0, "vertical", (None, "Z"), ("Z", None)),
                (0, 1, "single", None, None),
                (1, 0, "horizontal", ("X", None), (None, "X")),
                (1, 2, "horizontal", (None, "X"), ("X", None)),
                (2, 0, "single", None, None),
                (2, 1, "vertical", ("Z", None), (None, "Z")),
            ):
                joint = shape != "single"
                batch = source.batch(
                    phase + d * k,
                    d,
                    shape,
                    join=joint,
                    split=joint,
                    prep=prep,
                    read=read,
                )
                for t, f in batch:
                    x0, y0 = t + slot % 2 * pitch, t % 2 + slot // 2 * pitch
                    wires = tuple(ids[x0 + x, y0 + y] for x, y in f.sites)
                    actual.append(
                        (6 * (t - phase) + f.layer, channels.get(f.op, f.op), wires)
                    )
                    if f.op in ("R", "RX", "M", "MX"):
                        self.assertEqual(f.pauli, "Z" if f.op.endswith("X") else "X")

            self.assertCountEqual(actual, expected)

    def test_batch_agrees_with_individual_steps(self):
        for p, idle in ((0.01, None), (0, 0.03), (0.05, 0), (1, 1)):
            a, b = (Sampler(3, p, seed=71, idle=idle) for _ in range(2))
            for shape, n in product(
                ("single", "vertical", "horizontal"), (0, 1, 2, 7, 8)
            ):
                double = shape != "single"
                prep = ("X", None) if double else "X"
                read = (None, "Z") if double else "Z"
                out = list(
                    a.batch(
                        1, n, shape, prep=prep, read=read, join=double, split=double
                    )
                )
                direct = []
                for t in range(1, n + 1):
                    fs = b.sample(
                        t,
                        shape,
                        prep=prep if t == 1 else None,
                        read=read if t == n else None,
                        join=double and t == 1,
                        split=double and t == n,
                    )
                    direct.extend((t, f) for f in fs)
                self.assertEqual(out, direct)
                if p == 0 or idle == 0:
                    self.assertTrue(all((f.op == "I") == (p == 0) for _, f in out))

    def test_sparse_large_interval(self):
        self.assertEqual(list(Sampler(7, 0, seed=3).batch(1, 10**9)), [])
        a, b = (Sampler(7, 2e-6, seed=4) for _ in range(2))
        full = list(a.batch(0, 3_000_000))
        self.assertEqual(full, [*b.batch(0, 999_999), *b.batch(999_999, 2_000_001)])
        self.assertTrue(1400 < len(full) < 2100)
        self.assertEqual(
            {f.pauli for _, f in full if f.op == "CX"},
            {a + b for a, b in product("IXYZ", repeat=2) if a + b != "II"},
        )
