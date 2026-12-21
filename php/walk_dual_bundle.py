"""Make a standalone Icarus replay kit from verified dual runs."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from .walk_dual_bench import BENCH, RTL

README = """# One-bit factory replay

Unzip the archive, enter its directory and run `sh verify.sh`. This requires
Icarus Verilog with SystemVerilog support, vvp and standard Unix utilities.
No Python, simulator labels, external services or quantum packages are
needed to run the circuit. Both cases execute all 124 laps.

The top is walk_dual_processor. The testbench supplies reset, clock edges,
one DIN pulse and a noisy physical measurement tape. It allows the fast
clock to run to completion before advancing the round clock. The output
log records issuance, detector slices with service costs, raw and corrected
packets, X and Z frames, the four checks and the serial reply. The expected
files are used only after the run. The circuit selects S or DUMP itself.
Both tapes were sampled on the branches selected by this decoder. A design
that changes the branch needs a fresh simulation of the quantum device.

* The d5-821 tape has gate probability 0.0001, idle probability 0.00001,
  and no extra seed faults. Expect 1111, meaning done, accepted, X0 and Z0.
* The d5-822 diagnostic includes one additional raw T seed Z fault.
  Expect 1000, meaning done and rejected with cleared frames.

The processor RTL assumes noiseless classical logic and phase-related
clocks. This serial implementation is a functional model. The benchmark
does not establish achievable frequency, wiring or fault tolerance.
The tapes stop before the ideal final syndrome used for scoring.
The Y source is adapted from Craig Gidney, Inplace Access to the Surface
Code Y Basis, https://doi.org/10.5281/zenodo.7487893 (CC BY 4.0).
"""

VERIFY = """#!/bin/sh
set -eu
iverilog -g2012 -s dual_bench -o replay ./*.sv
for case_name in d5-821 d5-822
do
    (
        cd "$case_name"
        vvp ../replay > simulation.log
        grep -E '^(issue|commit|reply) ' simulation.log > observed.txt
        diff -u expected.txt observed.txt
        printf '%s ' "$case_name"
        tail -n 1 observed.txt
    )
done
"""


def bundle(target, output):
    # Store the ROM once and read it from the parent of the tape folders.
    with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=9) as z:
        z.writestr("README.md", README)
        z.writestr("verify.sh", VERIFY)
        z.writestr("dual_bench.sv", BENCH.replace('"lengths.hex"', '"../lengths.hex"'))
        for stem in ("factory", "frame", "frame_trace", "dual_processor"):
            z.write(RTL / f"walk_{stem}.sv", f"walk_{stem}.sv")
        for f in ("dual.memh", "rom.json", "lengths.hex", "meter.sv"):
            z.write(target / f, f)
        z.writestr(
            "decoder.sv",
            (target / "decoder.sv").read_text().replace('"dual.memh"', '"../dual.memh"'),
        )
        for seed in (821, 822):
            key = f"d5-{seed}"
            result = json.loads((target / key / "results.json").read_text())
            report = json.loads((target.parents[1] / "dual" / f"{key}.json").read_text())
            records = [bytes.fromhex(row["packed"]) for row in report["first"]["trace"]]
            if sha256(b"".join(records)).hexdigest() != result["reports_sha256"]:
                raise ValueError("measurement hash mismatch")
            tape = [f"{int.from_bytes(row, 'little'):x}" for row in records]
            if len(tape) == 124:
                tape.append("0")
            z.writestr(f"{key}/physical.hex", "\n".join(tape) + "\n")
            log = (target / key / "simulation.log").read_text().splitlines()
            z.writestr(
                f"{key}/expected.txt",
                "".join(
                    line + "\n" for line in log if line.startswith(("issue ", "commit ", "reply "))
                ),
            )
            z.write(target / key / "results.json", f"{key}/results.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=Path, default=Path("build/walk-rtl/dual"))
    parser.add_argument("--out", type=Path, default=Path("build/dual-rtl.zip"))
    args = parser.parse_args()
    bundle(args.target, args.out)
