"""Lossless RTL gate recordings for the direct shots, with random-access indices.

Deduplicate only *identical* combinational inputs. No symmetry assumption:
addresses, phases, pulses, layer and both stationary coordinates are keys.
"""

import argparse
import base64
import gzip
import json
import struct
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from .walk_lake_emission import replay, verify
from .walk_lake_gate_archive import PROFILES, SAVED, check_faults, identity
from .walk_lake_parity_view import direct_recordings
from .walk_lake_physical import attach
from .walk_lake_rtl import ROOT
from .walk_lake_station_gates import write_rom


def descriptors(path, d):
    instructions = {}
    trace = []
    with Path(path).open() as lines:
        for line in lines:
            t, k, *fields = line.split()
            if int(t) != len(trace):
                raise ValueError("missing row")
            kind = int(fields[9])
            station = (
                (1, kind - 1, *map(int, fields[10:13])) if kind else (0, 0, 0, 0, 0)
            )
            for at in range(int(t), int(t) + int(k)):
                key = (at % (2 * d + 2), *fields[:9], *station)
                trace.append(instructions.setdefault(key, len(instructions)))
    return instructions, trace


def expand(build, d, instructions):
    path = Path(build).resolve()
    write_rom(path / "walk_lake_station.hex", d)
    (path / "rows.txt").write_text(
        "".join(" ".join(map(str, k)) + "\n" for k in instructions)
    )
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-s",
            "walk_lake_expand_test",
            f"-Pwalk_lake_expand_test.D={d}",
            "-o",
            "expand.vvp",
            *(
                str(ROOT / "rtl" / f"walk_lake_{k}.sv")
                for k in ("emitter", "gate_grid", "station_gates")
            ),
            str(ROOT / "tests" / "walk_lake_expand.sv"),
        ],
        cwd=path,
        check=True,
    )
    with (path / "expanded.hex").open("w") as f:
        subprocess.run(["vvp", "expand.vvp"], cwd=path, stdout=f, check=True)


def pack(stream, d, trace):
    # Deduplicate panels across both layers and time. Bytes are site
    # opcodes in physical y-major order, then x/2. Both indices are u16.
    panels = {}
    indices = bytearray()
    n = 2 * (d + 1) ** 2
    mask = (1 << (5 * n)) - 1
    with Path(stream).open() as f:
        for line in f:
            v = int(line, 16)
            for _ in range(28 * 6):
                code = v & mask
                indices.extend(struct.pack("<H", panels.setdefault(code, len(panels))))
                v >>= 5 * n
            if v:
                raise ValueError("extra high gate bits")
    payload = bytes((code >> (5 * i)) & 31 for code in panels for i in range(n))

    def compress(data):
        return base64.b64encode(gzip.compress(data, compresslevel=6, mtime=0)).decode()

    return {
        "panels": compress(payload),
        "index": compress(indices),
        "rows": compress(struct.pack(f"<{len(trace)}H", *trace)),
    }


def archive(run, report, build):
    d = run["d"]
    log = build / "gates.hex"
    if (
        report["wire"] != run["wire"]
        or report["seed"] != run["seed"]
        or report["mid"] != run["mid"]
    ):
        raise ValueError("different hardware run")
    instructions, trace = descriptors(log, d)
    if len(trace) != run["terminal"]:
        raise ValueError("duration mismatch")
    stream = build / "expanded.hex"
    if report["full"]:
        # The live simulation already evaluated every row. Retain the
        # first occurrence and compare all later occurrences below.
        with log.open() as fd, stream.open("w") as out:
            count = 0
            for k, line in zip(trace, fd, strict=True):
                if k == count:
                    out.write(line.split()[-1] + "\n")
                    count += 1
    else:
        expand(build, d, instructions)
    checked = verify(log, run, d, len(trace), full=False, expanded=(trace, stream))
    if checked["words"] != len(trace) * 28 * 6 * 2 * (d + 1) ** 2:
        raise ValueError("incomplete bus")
    print(run["id"], len(instructions), "distinct rows", checked, flush=True)
    data = dict(
        profiles=PROFILES,
        report=report,
        checked=checked,
        distinct=len(instructions),
        **pack(stream, d, trace),
    )
    check_faults(run, data)
    data["identity"] = identity(run, data)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=SAVED)
    args = parser.parse_args()
    results = {}
    runs = direct_recordings()
    attach(runs)
    for run in runs:
        with TemporaryDirectory() as temp:
            path = Path(temp)
            report = replay(
                "raw_direct" if run["raw"] else "distilled_direct",
                run["seed"],
                full=run["raw"],
                build=path,
            )
            results[run["id"]] = archive(run, report, path)
    args.output.write_text(json.dumps(results, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
