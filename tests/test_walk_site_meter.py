"""Audit every legal 35-lap meter address, using the bundled Y launch masks."""
from functools import lru_cache
from importlib.util import find_spec
from pathlib import Path
from random import Random
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest

HAVE = all(find_spec(p) for p in ("numpy", "stim", "pymatching"))
if HAVE:
    from php.walk_bus import opcode
    from php.walk_circuit import checks
    from php.walk_lap import compile_lap
    from php.walk_meter_rtl import _key, _wiring, layout, rows
    from php.walk_site_meter import _ordered_wiring, _site_wiring, emit, site_positions
    from php.walk_site_order import order
    from tests.test_walk_meter_rtl import BENCH

D = 7
COLS, HEIGHT = 56, 32
SITES = COLS * HEIGHT
NAMES = ("INIT", "NARROW", "T+Y", "DUMP+NARROW", "S+NARROW", "DUMP", "S",
         "CHECK", "WAIT_OUT", "ACCEPT", "PARK", "REJECT")


@lru_cache(maxsize=None)
def _lab(name):
    """Follow Stim's actual target ordering, including interleaved Y-source M."""
    if name == "PARK":
        # Receiver reads stationary D0 check centers in interface order.
        return (tuple(COLS*y + x//2 for x, y in sorted(checks(D))),) * D
    circuit = compile_lap(D, *_key(name)).circuit
    groups = [[] for _ in range(112)]
    ticks = 0
    for op in circuit:
        if op.name == "TICK":
            ticks += 1
        elif op.name in ("M", "MX"):
            groups[(ticks-1)//6].extend(q.value for q in op.targets_copy())
    if ticks != 112*6 or sum(map(len, groups)) != circuit.num_measurements:
        raise AssertionError(f"incomplete measurement stream for {name}")
    return tuple(map(tuple, groups))


def _aligned(sites, shift):
    """The meter receives complete physical rows after the lab rotator."""
    for site in sites:
        y, col = divmod(site, COLS)
        yield y*COLS + (col-shift) % COLS


def _vectors():
    # Reuse the original packed meter's bench and interface. Compute the
    # reference only in packed addresses, before expanding onto the grid.
    m, k = layout(D)
    rng = Random(817352)
    idle = "x" * (14 + SITES)
    expected = "0" * (k+30)
    yield "10" + idle + expected
    for name in NAMES:
        code = 23 if name == "PARK" else opcode(name)
        plan = list(_wiring(D, name))
        for unknown in (False, True):
            packet = window = 0
            for t, (sites, (detectors, changes)) in enumerate(zip(_lab(name), plan, strict=True)):
                if t % 11 == 0:
                    yield "00" + idle + expected
                raw = rng.getrandbits(len(sites))
                window = ((window << m) | raw) & ((1 << (3*m)) - 1)
                flags = 0
                for j, original in enumerate(order(name)[t]):
                    constant, indices = detectors[original]
                    flags |= ((constant + sum(window >> i for i in indices)) & 1) << j
                for j, indices in enumerate(changes):
                    packet ^= (sum(raw >> i for i in indices) & 1) << j
                expected = f"{flags:0{k}b}{packet:014b}{len(detectors):016b}"

                # A phantom input read must fail even if the sampled padding
                # accidentally matches the correct report in the first pass.
                grid = list("x"*SITES if unknown else f"{rng.getrandbits(SITES):0{SITES}b}")
                shift = 0 if name == "PARK" else t//2
                for j, slot in enumerate(_aligned(sites, shift)):
                    grid[-1-slot] = str((raw >> j) & 1)
                yield f"01{code:06b}{t:08b}" + "".join(grid) + expected


@unittest.skipUnless(HAVE, "requires walking packages")
class SiteMeter(unittest.TestCase):
    def test_every_measurement(self):
        for name in NAMES:
            with self.subTest(name=name):
                sites = _lab(name)
                self.assertEqual(tuple(map(tuple, site_positions(name))), sites)
                self.assertEqual(tuple(map(len, sites)), tuple(n for n, _ in rows(D, name)))
                for t, row in enumerate(sites):
                    self.assertTrue(all(0 <= s < SITES for s in row), t)
                    shift = 0 if name == "PARK" else t//2
                    self.assertEqual(len(set(_aligned(row, shift))), len(row), t)

    def test_all_xor_supports(self):
        # Invert each generated wire address via the original Stim targets.
        # Exact supports catch even permutations masked by the random rows.
        stride, _ = layout(D)
        for name in NAMES:
            order = [{wire: j for j, wire in enumerate(row)} for row in _lab(name)]
            pair = zip(_site_wiring(D, name), _wiring(D, name), strict=True)
            for t, ((det, changes), packed) in enumerate(pair):
                def unpack(i):
                    age, site = divmod(i, SITES)
                    if age > min(2, t):
                        self.fail(f"bad history at {name} step {t} age {age}")
                    row, col = divmod(site, COLS)
                    shift = 0 if name == "PARK" else (t-age)//2
                    wire = row*COLS + (col+shift) % COLS
                    return age*stride + order[t-age][wire]

                def support(indices):
                    return tuple(sorted(map(unpack, indices)))

                actual = (tuple((b, support(idx)) for b, idx in det),
                          tuple(map(support, changes)))
                self.assertEqual(actual, packed, (name, t))

    def test_selector_numbering(self):
        before = [set() for _ in range(layout(D)[1])]
        after = [set() for _ in before]
        for name in NAMES:
            data = zip(order(name), _site_wiring(D, name), _ordered_wiring(D, name), strict=True)
            for t, (perm, (original, packet), (new, changes)) in enumerate(data):
                identity = tuple(range(len(original)))
                self.assertEqual(tuple(sorted(perm)), identity, (name, t))
                if t in (0, 111) or name == "PARK":
                    self.assertEqual(perm, identity, (name, t))
                self.assertEqual(new, tuple(original[i] for i in perm), (name, t))
                self.assertEqual(changes, packet, (name, t))
                for j in identity:
                    before[j].add(original[j])
                    after[j].add(new[j])
        self.assertLess(sum(map(len, after)), sum(map(len, before)))
        self.assertLess(max(map(len, after)), max(map(len, before)))

    @unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus Verilog")
    def test_rtl_all_addresses(self):
        vectors = list(_vectors())
        self.assertEqual(sum(v.startswith("01") for v in vectors), 2*(11*112+7))
        with TemporaryDirectory() as tmp:
            Path(tmp, "meter.sv").write_text(emit())
            Path(tmp, "vectors.txt").write_text("\n".join(vectors) + "\n")
            Path(tmp, "bench.sv").write_text(BENCH)
            for cmd in (["iverilog", "-g2012", "-s", "bench", "-o", "sim",
                         f"-DSAMPLES={len(vectors)}", f"-DINPUTS={SITES}",
                         f"-DOUTPUTS={layout(D)[1]}", "meter.sv", "bench.sv"],
                        ["vvp", "sim"]):
                result = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=240)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn(f"verified {len(vectors)} samples", result.stdout)
