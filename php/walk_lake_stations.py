"""Per-comparison service traces for the four two-ring recordings."""

import argparse
import base64
import gzip
import json
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

from .walk_lake_rtl import ROOT, compile_rtl
from .walk_lake_rtl_check import run

SAVED = ROOT / "docs" / "walk-lake-stations.json"
NAMES = ("busy", "retry", "pass", "burst")


def costs(path, row, spatial):
    clock = []
    pitch = 16
    for line in path.read_text().splitlines():
        tag, *fields = line.split()
        if tag == "physical":
            start, span, cycles, pos, probe = map(int, fields)
            if len(clock) != start:
                raise ValueError("nonconsecutive physical rows")
            stop = start + span
            if pos != (0 if probe else stop // pitch % 7):
                raise ValueError("misplaced decoder state")
            if span == 1:
                clock.append(cycles)
            else:
                # All elided rows have zero inputs and no active tiles.
                hops = [
                    int(not probe and t % pitch == 0)
                    for t in range(start + 1, stop + 1)
                ]
                if cycles != 1 + sum(hops):
                    raise ValueError("wrong empty-row transfer time")
                clock.extend(1 + x for x in hops)
        elif tag == "row":
            start, _, span, service = map(int, fields)
            if len(clock) != start:
                raise ValueError("nonconsecutive shared rows")
            clock.extend([service] * span)
    if len(clock) != row["ticks"] or max(clock) != row["peak_row_cycles"]:
        raise ValueError("row accounting mismatch")
    if spatial and sum(clock) != row["spatial"]["row_cycles"]:
        raise ValueError("unexpected decoder time")
    return clock


def record(name, *, executables, build):
    streams = []
    for spatial, exe in enumerate(executables):
        path = build / f"{name}-{spatial}.txt"
        result = run({"id": name}, exe, spatial=bool(spatial), service_log=path)
        streams.append(costs(path, result, spatial))
    old, new = streams
    # Old costs take 9 bits, both streams fit a little-endian word.
    if max(old) >= 512 or max(new) >= 128:
        raise ValueError("service trace exceeds the packed replay format")
    raw = b"".join(
        (a + (b << 9)).to_bytes(2, "little") for a, b in zip(old, new, strict=True)
    )
    data = base64.b64encode(gzip.compress(raw, mtime=0)).decode()
    return name, {"summary": result, "peak": new.index(max(new)), "costs": data}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        build = Path(tmp)
        exes = [compile_rtl(spatial=use, build=build) for use in (False, True)]
        results = {}
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            for name, run_data in pool.map(
                partial(record, executables=exes, build=build), NAMES
            ):
                print(name, run_data["summary"], flush=True)
                results[name] = run_data
    SAVED.write_text(json.dumps(results, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
