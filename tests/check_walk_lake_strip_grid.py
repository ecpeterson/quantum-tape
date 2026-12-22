"""Replay the observed site instructions with the standalone strip grid.

Run python -m php.walk_lake_strip_view first to produce acquisition logs.
Then run python -m tests.check_walk_lake_strip_grid --archive from the checkout root.

Each row's packed commands depend on its own position, gait, seven operand
masks, controls at the boundary to the row above, opening and split, and
any active instrument on that strip. Keep an entire real frame whenever
any of these local inputs is new. Cross-strip alignment is checked on every
descriptor before selecting frames. This covers each distinct strip input
without claiming to replay every combination of simultaneous grid inputs.
"""

import argparse
import base64
import gzip
import json
import struct
import subprocess
from array import array
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from php.walk_lake_station_gates import write_rom
from php.walk_lake_strip_grid import encode, verify
from php.walk_lake_strip_view import CASES, recordings
from php.walk_lake_strip_gates import SAVED, check_faults, identity, unpack
from tests.test_walk_lake_strip_grid import BANKS, LENGTH, ROOT, format_frame, frame


def logical(mask, bank):
    """Undo the virtual seven-place rotation independently on each strip."""
    result = 0
    for shift in range(0, 28, 7):
        x = (mask >> shift) & 127
        result |= (((x >> bank) | (x << (7 - bank))) & 127) << shift
    return result


def collect(build, d, rows, traces):
    counts = Counter()
    table = []
    pitch = 2 * (d + 1)
    for name in sorted(CASES):
        log = build / f"{name}.log"
        run = json.loads((build / f"{name}.json").read_text())
        if run["d"] != d or tuple(run["strips"]["lengths"]) != LENGTH:
            raise ValueError(f"unexpected geometry in {name}")
        counts.update(verify(log, run, d))
        trace = traces[name] = array("H")
        with log.open() as stream:
            for line in stream:
                fields = line.split()
                t, n = map(int, fields[:2])
                bank = t // pitch % 7
                masks = tuple(logical(int(f, 16), bank) for f in fields[2:9])
                opening, split = map(int, fields[9:11])
                start = int(fields[15], 16)
                walk = int(fields[16], 16)
                station = None
                if int(fields[11]):
                    station = (
                        int(fields[11]) - 1, int(fields[17]),
                        int(fields[18]), int(fields[14]),
                    )
                # The southern endpoints have XX heads one row above them.
                controls = [
                    (
                        walk >> r & 1,
                        tuple((m >> (7 * r)) & 127 for m in (*masks, masks[2] << 7)),
                        opening, split, station if station and station[1] == r else None,
                    )
                    for r in range(4)
                ]
                for offset in range(n):
                    pos = tuple(
                        (((start >> (16 * r)) & 65535) + offset * (walk >> r & 1))
                        % (size * pitch)
                        for r, size in enumerate(LENGTH)
                    )
                    retain = False
                    for r, seen in enumerate(rows):
                        key = pos[r], controls[r]
                        if key not in seen:
                            seen[key] = 4 * len(seen) + r
                            retain = True
                        trace.append(seen[key])
                    if retain:
                        inputs = frame(pos, walk, *masks, opening, split, station=station)
                        table.append((inputs, tuple(trace[-4:])))
    return counts, table


def split_bus(stream, table, d):
    """Keep only bits actually read from the six RTL layer buses."""
    pattern = {}
    width = 5 * 2 * (d + 1) ** 2
    mask = (1 << width) - 1
    for j, ((inputs, keys), line) in enumerate(zip(table, stream, strict=True)):
        conflict, hex_gates = line.split()
        gates = int(hex_gates, 16)
        if conflict != "0" or gates != encode(d, LENGTH, BANKS, *inputs):
            raise ValueError(f"gate mismatch in representative frame {j} {inputs}")
        for r, key in enumerate(keys):
            # Preserve one whole strip, including the inactive sites.
            frame_words = tuple(
                (gates >> (width * (k * sum(LENGTH) + sum(LENGTH[:r]) + col))) & mask
                for k in range(6) for col in range(LENGTH[r])
            )
            if pattern.setdefault(key, frame_words) != frame_words:
                raise ValueError(f"other strips changed strip {r} at frame {j}")
    return pattern


def pack(run, trace, pattern):
    panels = {0: 0}
    frames = {}
    refs = {}
    index = []
    for key in set(trace):
        words = pattern[key]
        if words not in frames:
            frames[words] = len(frames)
            size = LENGTH[key % 4]
            for k in range(6):
                for code in words[k * size : (k + 1) * size]:
                    index.append(panels.setdefault(code, len(panels)))
                index.extend([0] * (max(LENGTH) - size))
        refs[key] = frames[words]
    n = 2 * (run["d"] + 1) ** 2

    def compress(data):
        return base64.b64encode(gzip.compress(data, compresslevel=6, mtime=0)).decode()

    def words(seq):
        return compress(struct.pack(f"<{len(seq)}H", *seq))

    data = {
        "distinct": len(frames),
        # Strip-major order keeps each independent lap periodic in the file.
        "rows": words([refs[key] for r in range(4) for key in trace[r::4]]),
        "index": words(index),
        "panels": compress(bytes((code >> (5 * i)) & 31 for code in panels for i in range(n))),
    }
    # Check each archived index against the losslessly separated RTL word,
    # and then verify the time and physical strip addressing independently.
    row_ids, blocks, raw = unpack(data)
    restored = [
        sum(code << (5 * j) for j, code in enumerate(raw[i:i+n]))
        for i in range(0, len(raw), n)
    ]
    for key, frame_id in refs.items():
        recovered = tuple(
            restored[blocks[(frame_id * 6 + k) * max(LENGTH) + i]]
            for k in range(6) for i in range(LENGTH[key % 4])
        )
        if recovered != pattern[key]:
            raise ValueError("inexact frame packing")
    for r in range(4):
        seq = row_ids[r * run["terminal"] : (r + 1) * run["terminal"]]
        for actual, key in zip(seq, trace[r::4], strict=True):
            if key % 4 != r or actual != refs[key]:
                raise ValueError("incorrect strip or comparison index")
    check_faults(run, data)
    data["identity"] = identity(run, data)
    return data


def check_time_index(run, rows, trace):
    """Check every key against the independent shot reconstruction.

    The recorder reads the virtual masks and speeds from the RTL log.
    Here the unrotated input masks come from lifetimes and contacts, and
    the lab position comes from the piecewise travel log. Compare each
    reconstructed local input with the selected RTL frame's key.
    """
    pitch = 2 * (run["d"] + 1)

    def check(t, n, pos, walk, masks, edges, station):
        for r, length in enumerate(LENGTH):
            moving = (walk >> r) & 1
            upper = (masks[2] >> (7 * (r - 1))) & 127 if r else 0
            local = tuple((m >> (7 * r)) & 127 for m in masks) + (upper,)
            instrument = station if station and station[1] == r else None
            controls = (moving, local, *edges, instrument)
            x = pos[r]
            for tick in range(t, t + n):
                if trace[4 * tick + r] != rows[r].get((x, controls)):
                    raise ValueError(f"wrong strip {r} lookup at comparison {tick}")
                x = (x + moving) % (length * pitch)

    verify(ROOT / "build" / (run["id"] + ".log"), run, run["d"], on_span=check)


def save_archive(traces, pattern, rows):
    archive = {}
    for run in recordings():
        name = run["id"]
        # The regenerated logs and the packed viewer records must refer
        # to the same job, including the shot and all measured decisions.
        check_time_index(run, rows, traces[name])
        fresh = json.loads((ROOT / "build" / f"{name}.json").read_text())
        if identity(dict(fresh, audit=run["audit"]), {}) != identity(run, {}):
            raise ValueError(f"rebuild the strip recording for {name}")
        data = archive[name] = pack(run, traces[name], pattern)
        print(name, data["distinct"], "distinct strip frames")
    SAVED.write_text(json.dumps(archive, separators=(",", ":")) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", action="store_true", help="replace the viewer gate archive")
    args = parser.parse_args()
    d = 7
    rows = [{} for _ in LENGTH]
    traces = {}
    counts, table = collect(ROOT / "build", d, rows, traces)
    print("Acquisition rounds", counts["rows"])
    print("Distinct F, W, D, V patterns", [len(seen) for seen in rows])
    print("Representative frames", len(table), flush=True)
    with TemporaryDirectory() as folder:
        path = Path(folder)
        write_rom(path / "station.hex", d)
        (path / "frames").write_text("".join(format_frame(item) for item, _ in table))
        subprocess.run(
            [
                "iverilog", "-g2012", "-Wall", "-s", "walk_lake_strip_grid_tb",
                "-o", "grid", ROOT / "rtl/walk_lake_station_gates.sv",
                ROOT / "rtl/walk_lake_strip_grid.sv",
                ROOT / "tests/walk_lake_strip_grid_tb.sv",
            ],
            cwd=path, check=True,
        )
        with subprocess.Popen(
            ["vvp", "grid"], stdout=subprocess.PIPE, text=True, cwd=path,
        ) as proc:
            pattern = split_bus(proc.stdout, table, d)
            if proc.wait():
                raise ValueError("standalone strip grid replay failed")
    print("Checked site words", len(table) * 6 * sum(LENGTH) * 2 * (d + 1) ** 2)
    if args.archive:
        save_archive(traces, pattern, rows)


if __name__ == "__main__":
    main()
