"""Package two FIFO depths and three physical d=7 tapes for standalone Icarus replay."""

import argparse
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from .walk_frame_trace import RTL

README = """# Walking decoder and 15-to-1 factory

Extract into a fresh directory. Run `sh verify.sh` for all three recordings
with the eight-row queue or `sh verify.sh 64` for the two high-noise
recordings with 64 waiting slots. Both give the decoder 250 fast edges
per comparison period. You need Icarus Verilog, vvp and standard Unix tools.

The hardware reads ROMs, the raw measurement file and one DIN pulse. The
measurement tape follows the physical choices of this processor. The
controller selects the next template, commits the frame and reports
completion, accept, X0 and Z0. Only the offline check reads expected-8.txt or expected-64.txt.
The service columns are clocks, vertex count, graph gather, message and
vote, exchange, group clocks, and number of exact solves. The summary
columns are clocks per period, periods held, peak FIFO and peak vertices.
Each pause gives the postponed slow edge and number of extra periods.
The bench skips idle fast edges. Add +full_clocks to vvp to retain them.

Changing the clock ratio or FIFO depth can move service lines relative to
the controller even when the logical reply stays the same. Holds stretch
the same tape. A live device may accumulate additional faults while it waits.
This replay measures clock counts, with no physical clock rate guarantee.
The stationary receiver supplies seven noisy comparisons on release.

bounded7 and reject7 use gate noise 0.001. quiet7 uses 0.0001. The occupied
idle probability is one tenth of that rate. The T seed Z probability is
0.001. The Y source is adapted from Craig Gidney, Inplace Access to the
Surface Code Y Basis, https://doi.org/10.5281/zenodo.7487893 (CC BY 4.0).
"""

VERIFY = """#!/bin/sh
set -eu
depth=${1:-8}
case "$depth" in
   8) tapes="quiet7 bounded7 reject7" ;;
   64) tapes="bounded7 reject7" ;;
   *) echo "choose 8 or 64"; exit 1 ;;
esac
iverilog -g2012 -s reconsider_bench -DDISTANCE=7 -DWAITING="$depth" -DCAPACITY=64 -o replay ./*.sv
for name in $tapes
do
    (
        cd "$name"
        vvp ../replay +budget=250 > simulation.log
        grep -E '^(issue|commit|pause|service|reply|summary) ' simulation.log > observed.txt
        diff -u "expected-$depth.txt" observed.txt
        echo "$name"
        tail -n 2 observed.txt
    )
done
"""


def bundle(target, output):
    with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr("README.md", README)
        z.writestr("verify.sh", VERIFY)
        for key in ["factory", "frame", "frame_trace", "reconsider_processor", "six"]:
            z.write(RTL / f"walk_{key}.sv", f"walk_{key}.sv")
        for name in ["routes.hex", "sites.hex", "rows.hex", "rom.json", "meter.sv"]:
            z.write(target / name, name)
        z.write(target / "bounded7" / "lengths.hex", "lengths.hex")
        bench = (RTL / "walk_reconsider_bench.sv").read_text()
        z.writestr("bench.sv", bench.replace('"lengths.hex"', '"../lengths.hex"'))
        code = (target / "decoder.sv").read_text()
        z.writestr("decoder.sv", code.replace('$readmemh("', '$readmemh("../'))
        for name in ["bounded7", "reject7", "quiet7"]:
            z.write(target / name / "physical.hex", f"{name}/physical.hex")
            for depth in [8, 64] if name != "quiet7" else [8]:
                folder = target / (name if depth == 8 else f"{name}-64-250")
                if (folder / "physical.hex").read_bytes() != (
                    target / name / "physical.hex"
                ).read_bytes():
                    raise ValueError("measurement mismatch")
                stats = json.loads((folder / "results.json").read_text())
                if stats["measured"]["capacity"] != depth or stats["measured"]["budget"] != 250:
                    raise ValueError("incompatible replay")
                checks = ("issue ", "commit ", "service ", "reply ", "pause ", "summary ")
                lines = (folder / "simulation.log").read_text().splitlines(keepends=True)
                z.writestr(
                    f"{name}/expected-{depth}.txt",
                    "".join(l for l in lines if l.startswith(checks)),
                )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--target", type=Path, default=Path("build/walk-rtl/reconsider7"))
    p.add_argument("--out", type=Path, default=Path("build/reconsider-rtl.zip"))
    args = p.parse_args()
    bundle(args.target, args.out)
