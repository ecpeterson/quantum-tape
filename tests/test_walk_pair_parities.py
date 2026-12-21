"""Drive all comparison addresses with dense readout words, including the Bell cut."""

from importlib.util import find_spec
from pathlib import Path
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]


def rows(code):
    """Use Stim's measurement converter as an independent parity oracle."""
    import numpy as np
    from php.walk_pair_parities import _source, descriptors

    pos, circuit = _source(code)
    n = circuit.num_ticks // 6 + 1
    samples = np.random.default_rng(code).integers(0, 2, (1, circuit.num_measurements), dtype=bool)
    reference = circuit.compile_m2d_converter()
    expected = reference.convert(measurements=samples, append_observables=False)[0]
    counts = [0] * n
    tick = 0
    for op in circuit:
        if op.name == "TICK":
            tick += 1
        elif op.num_measurements:
            dt = tick // 6 if op.name == "MPP" else (tick - 1) // 6
            counts[dt] += op.num_measurements
    checks = [[] for _ in counts]
    for i, ((t, x, y), hit) in enumerate(zip(pos, expected, strict=True), 1):
        checks[t].append((x // 14, i, int(hit)))
    offset = 0
    result = []
    for descriptor, count, outputs in zip(descriptors(code), counts, checks, strict=True):
        bits = np.packbits(samples[0, offset : offset + count], bitorder="little")
        offset += count
        result.append((descriptor, int.from_bytes(bits, "little"), outputs))
    return result


def fixture(planes, selected, *, fold=False, handoff=False):
    desc = raw = expected = 0
    ids = [0] * 4
    f, c = [list(v for _, _, v in planes[p][2]) if fold else [] for p in (0, 1)]
    if handoff:
        f, c = [], c + f
    for p, (word, bits, checks) in planes.items():
        desc |= word << (139 * p)
        raw |= bits << (1024 * p)
        if fold and p < 2:
            continue
        previous = c if p % 2 else f
        slot = [0] * 4
        for j, (sector, local, value) in enumerate(checks):
            bit = value ^ (previous[j] if j < len(previous) else 0)
            expected |= bit << (16 * slot[sector] + sector * 4 + p)
            if p == selected:
                ids[sector] |= local << (16 * slot[sector])
            slot[sector] += 1
    return " ".join(f"{w:x}" for w in [int(fold), selected, desc, raw, expected, *ids])


@unittest.skipUnless(
    find_spec("stim") and find_spec("numpy") and (which("verilator") or which("iverilog")),
    "requires walking dependencies and an RTL simulator",
)
class ComparisonTests(unittest.TestCase):
    def test_parities_and_cuts(self):
        from php.walk_pair_cover import NAMES
        from php.walk_pair_parities import write
        from php.walk_pair_grid import backend, compile_bench

        binary = compile_bench(
            backend(),
            7,
            "walk_pair_compare_tb",
            [ROOT / "rtl/walk_pair_compare.sv", ROOT / "tests/walk_pair_compare_tb.sv"],
            [],
        )
        with TemporaryDirectory() as tmp:
            write(tmp)
            cases = {name: rows(code) for code, name in enumerate(NAMES, 1)}
            vectors = []
            # Check every sector slot and detector address, including the
            # lag-two Y templates. Alternate rings to check history selection.
            for index, series in enumerate(cases.values()):
                for i, row in enumerate(series):
                    p = index % 2 + 2 * int(i != len(series) - 1)
                    vectors.append(fixture({p: row}, p))

            # Simultaneous arrival of both rings at a normal or cross-ring
            # boundary. Every raw sample is independent, even at the cut.
            for handoff in (False, True):
                f = cases["PORT" if handoff else "T+Y"]
                c = cases["WAIT"]
                for a, b in zip(f[:-1], c[:-1], strict=True):
                    vectors.append(fixture({2: a, 3: b}, 2))
                a = cases["INIT" if handoff else "S+NARROW"]
                b = cases["FIX1" if handoff else "CX"]
                blocks = {0: f[-1], 1: c[-1], 2: a[0], 3: b[0]}
                vectors.append(fixture(blocks, 3, fold=True, handoff=handoff))

            path = Path(tmp) / "test.in"
            path.write_text(f"{len(vectors)}\n" + "\n".join(vectors) + "\n")
            result = subprocess.run(
                [*binary, f"+MICRO={tmp}", f"+ROWS={path}"], capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0, result.stdout[-500:] + result.stderr[-500:])
            self.assertIn(f"Checked {len(vectors)} comparison rows", result.stdout)


if __name__ == "__main__":
    unittest.main()
