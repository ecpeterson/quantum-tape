"""Check physical sign propagation against the full two-ring instruments."""

from importlib.util import find_spec
from pathlib import Path
from random import Random
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]


def experiment(seed):
    from php.walk_factory_theory import signature
    from php.walk_pair import cx
    from php.walk_pair_cover import NAMES
    from php.walk_pair_instrument import joined
    from php.walk_teleport_factory import _schedule

    rng = Random(seed)

    def packet():
        # Include a completely positive run to isolate the nominal X.
        return rng.getrandbits(14) if seed else 0

    def row(lap, f, c, fp, cp, carry, gauge):
        reset = int(attempt == lap == 0)
        fields = reset, lap, NAMES.index(f) + 1, NAMES.index(c) + 1, fp, cp, carry, gauge
        return " ".join(f"{v:x}" for v in fields)

    data = 0
    for attempt in range(seed % 3 + 1):
        gates = rng.getrandbits(15)
        factory = list(_schedule(gates))
        factory[34] = "PORT" if attempt == seed % 3 else "REJECT"
        packets = [packet() for _ in range(35)]
        signed = signature(packets[:34] + [0], gates)
        for lap, (f, fp) in enumerate(zip(factory, packets, strict=True)):
            c = "CX" if lap == 34 and attempt == 0 else "WAIT"
            cp = packet()
            data = (cx(data) if c == "CX" else data) ^ (cp & 1023)
            carry = 0
            if f == "T+Y":
                carry = ((signed.selector >> (lap // 2 - 1)) ^ (fp >> 10)) & 1
            elif f == "CHECK":
                carry = (signed.z >> 1) ^ (fp >> 10)
            yield row(lap, f, c, fp, cp, carry, data)

    # The prefix may use the provisional discard arm. Its partial packet
    # must never be accumulated a second time with the finished FIX packet.
    j = seed % 2
    fix = packet()
    result = joined(signed, data, packets[34], fix, j)
    carry = 1 ^ result.selector ^ ((fix >> 10) & 1)
    yield row(35, "INIT", "FIX0", packet(), packet(), carry, data)
    yield row(36, "NARROW", f"FIX{j}", packet(), fix, 0, result.output)


@unittest.skipUnless(
    find_spec("stim") and find_spec("numpy") and which("iverilog") and which("vvp"),
    "requires walking dependencies and Icarus",
)
class ByproductTests(unittest.TestCase):
    def test_both_arms_and_retries(self):
        rows = [row for seed in range(36) for row in experiment(seed)]
        with TemporaryDirectory() as tmp:
            exe = Path(tmp) / "check"
            subprocess.run(
                [
                    "iverilog",
                    "-g2012",
                    "-o",
                    exe,
                    ROOT / "rtl/walk_pair_byproducts.sv",
                    ROOT / "tests/walk_pair_byproducts_tb.sv",
                ],
                check=True,
            )
            run = subprocess.run(
                ["vvp", exe], input="\n".join(rows) + "\n", capture_output=True, text=True
            )
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn(f"Checked {len(rows)} laps", run.stdout)


if __name__ == "__main__":
    unittest.main()
