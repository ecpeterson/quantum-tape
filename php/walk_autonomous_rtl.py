"""Run the d=7 resident site controller with signed decoding in RTL.

    python -m php.walk_signed_rtl
    python -m php.walk_autonomous_rtl --ratio 18

The simulator receives only the requested raw physical reports. Its own
decoder drives the dock and both frame corrections. The captured trajectory
is checked independently after the run. The high-noise fixture also injects
the aligner, link, branch and serial-pin faults by default.

frames.json contains only physical frames in site order. timing.json contains
all decoder rows, including the seven empty op=63 rows after REJECT. The fast
edge timestamps start at zero. Service occupies [start_fast, end_fast].
"""

import argparse
from bisect import bisect_right
from collections import Counter
import json
from pathlib import Path
import subprocess

from .walk_early_rtl import Monitor, STEMS, capture, dock_records, save
from .walk_frame_trace import _exchange, _verify
from .walk_signed_rtl import BUILD, CODE, ROOT
from .walk_site_meter import emit


FIELDS = ("op", "row", "partial", "early", "correction", "retire",
          "arrival_fast", "start_fast", "end_fast")
TIMING = ("total_fast", "peak_fifo", "queue_wait_fast", "commit_wait_fast", "early_wait_fast")
SOURCES = ("report_ring", "event_link", "early_control", "dock_tree", "early", "serial_vote",
           "lake_cell", "chart", "chart_bank", "signed_decoder", "autonomous")


def simulation(depth, slots, eager=True):
    return BUILD / f"autonomous-{depth}-{slots}-{int(eager)}.vvp"


def build(depth=8, slots=8, eager=True):
    if not (BUILD / "signed_sizes.svh").exists():
        raise FileNotFoundError("compile decoder tables first with python -m php.walk_signed_rtl")
    (BUILD / "site_meter.sv").write_text(emit())
    subprocess.run([
        "iverilog", "-g2012", "-DWALK_SITE", "-I.", "-s", "bench",
        f"-Pbench.DEPTH={depth}", f"-Pbench.SLOTS={slots}", f"-Pbench.EAGER={int(eager)}",
        "-o", simulation(depth, slots, eager),
        "site_meter.sv", *(ROOT / f"rtl/walk_{name}.sv" for name in SOURCES),
        ROOT / "tests/walk_autonomous_tb.sv",
    ], cwd=BUILD, check=True, timeout=240)


class AutonomousMonitor(Monitor):
    def __init__(self, dock, stress):
        super().__init__(dock, stress)
        self.rows = []
        self.timing = None

    def __call__(self, proc, decoder, command, fields):
        if command == "result":
            r = dict(zip(FIELDS, map(int, fields), strict=True))
            self.rows.append(r)
            if r["early"]:
                if self.ready is not None or r["op"] != 22 or not 7 <= r["row"] <= 92:
                    raise ValueError("unexpected early result")
                # The first lap loads INIT. Capture remains at +93.
                self.ready = (112 + len(self.rows) + 92 - r["row"], (r["partial"] >> 10) & 1)
        elif command == "timing":
            self.timing = dict(zip(TIMING, map(int, fields), strict=True))
        else:
            super().__call__(proc, decoder, command, fields)

    def check(self, entries):
        super().check(entries)
        ops = [CODE[e["template"]] for e in entries]
        ops.append(23 if entries[-1]["accept"] else 63)
        if len(self.rows) != 35*112 + 7 or self.timing is None or self.ready is not None:
            raise ValueError("incomplete decoder trace")
        for i, r in enumerate(self.rows):
            lap, row = divmod(i, 112)
            retire = row == 6 and lap > 0
            if (r["op"], r["row"], r["retire"]) != (ops[lap], row, retire):
                raise ValueError(f"incorrect row or response flags at decoder row {i}")
            if retire:
                packet = entries[lap-1]
                bits = zip(packet["raw"], packet["decoded"], strict=True)
                expected = sum((raw ^ sign) << j for j, (raw, sign) in enumerate(bits))
                if expected != r["correction"] or r["partial"] != expected:
                    raise ValueError(f"retirement differs from committed frame at decoder row {i}")


def check_timing(rows, ratio, depth, clocks, timing):
    """Reconstruct the first legal master edge for each transfer and deadline.

    A full FIFO can pop and push on the same fast edge. A done pulse after
    edge k is usable before edge k+1. No other stalls are allowed.
    """
    waits = Counter()
    starts = [r["start_fast"] for r in rows]
    peak, free, sign = 0, 0, None
    for i, r in enumerate(rows):
        clock = (112+i)*16*ratio + sum(waits.values())
        if r["early"]:
            if sign is not None or r["op"] != 22 or not 7 <= r["row"] <= 92:
                raise ValueError("duplicate or misplaced T sign")
            sign = r["end_fast"] + 1
        if r["op"] == 22 and r["row"] == 93:
            if sign is None:
                raise ValueError("missing T sign")
            waits["early_wait_fast"] += max(0, sign - clock)
            sign = None
        if r["row"] == 49 and i >= 112:
            waits["commit_wait_fast"] += max(0, rows[i-43]["end_fast"] + 1 - clock)
        arrival = ((112+i)*16 + 13)*ratio + sum(waits.values())
        if i >= depth:
            waits["queue_wait_fast"] += max(0, starts[i-depth] - arrival)
            arrival = max(arrival, starts[i-depth])
        if (r["arrival_fast"] != arrival or starts[i] != max(free, arrival)
                or starts[i] > r["end_fast"]):
            raise ValueError(f"incorrect admission or service timing at decoder row {i}")
        peak = max(peak, i+1-bisect_right(starts, arrival))
        free = r["end_fast"] + 1
    # PARK and the zero padding end at row 6. The final +49 still commits.
    final_commit = (36*112+49)*16*ratio + sum(waits.values())
    waits["commit_wait_fast"] += max(0, free-final_commit)
    total = clocks*16*ratio + sum(waits.values())
    if (depth < peak or timing != dict(total_fast=total, peak_fifo=peak,
                                        **{k: waits[k] for k in TIMING[2:]})):
        raise ValueError(f"incorrect pressure counters {timing}, expected {total}, {peak}, {waits}")
    service = [r["end_fast"] + 1 - r["start_fast"] for r in rows]
    return dict(timing, service_fast=sum(service), max_service_fast=max(service),
                max_latency_fast=max(r["end_fast"] + 1 - r["arrival_fast"] for r in rows),
                extra_fast=sum(waits.values()))


def run(stem, dock, *, ratio=18, depth=8, slots=8, stress=None, out=BUILD, simulator=None,
        eager=True):
    if stress is None:
        stress = stem == STEMS[1]
    report = json.loads((ROOT / f"build/{stem}.json").read_text())
    monitor = AutonomousMonitor(dock, stress)
    frames = []
    packed = [r["packed"] for r in report["first"]["trace"]]
    sim = simulator or simulation(depth, slots, eager)
    args = ["vvp", sim, f"+ratio={ratio}"]
    if stress:
        args.extend(["+stress", "+pins", "+blind"])
    folder = out / stem
    folder.mkdir(parents=True, exist_ok=True)
    try:
        with subprocess.Popen(args, cwd=sim.parent, text=True, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as proc:
            try:
                transcript = _exchange(proc, None, packed, monitor, site=True, frames=frames)
            finally:
                if proc.poll() is None:
                    proc.kill()
        entries, result = _verify(report, *transcript)
        monitor.check(entries)
        timing = check_timing(monitor.rows, ratio, depth, result["clocks"], monitor.timing)
    except Exception:
        save(folder / "incomplete.json", dict(frames=frames, timing=monitor.rows))
        raise
    result.update(early_y=True, rtl_decoder=True, stress=stress, ratio=ratio, depth=depth,
                  slots=slots, eager=eager, master_edges=16*result["clocks"], launches=len(monitor.launches),
                  detector_words=13*len(frames), decoder_rows=len(monitor.rows),
                  empty_tail=len(monitor.rows)-len(frames), timing=timing)
    save(folder / "frames.json", frames)
    save(folder / "timing.json", monitor.rows)
    save(folder / "trace.json", entries)
    save(folder / "dock.json", dict(dock, launches=monitor.launches))
    save(folder / "results.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stem", choices=STEMS)
    parser.add_argument("--ratio", type=int, default=18, help="fast decoder edges per master edge")
    parser.add_argument("--eager", action=argparse.BooleanOptionalAction, default=True,
                        help="forward settled signs before +92 when possible")
    parser.add_argument("--depth", type=int, default=8, help="FIFO rows beyond the row in service")
    parser.add_argument("--slots", type=int, default=8, help="signed chart capacity")
    parser.add_argument("--out", type=Path, default=BUILD)
    parser.add_argument("--stress", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument("--reuse-sim", action="store_true")
    parser.add_argument("--build-only", action="store_true")
    args = parser.parse_args()
    if args.ratio < 1 or args.depth < 1 or not 1 <= args.slots <= 255:
        parser.error("need ratio and depth >= 1, slots in 1..255")
    if not args.reuse_sim:
        build(args.depth, args.slots, args.eager)
    if args.build_only:
        return
    stems = (args.stem,) if args.stem else STEMS
    if any(not (ROOT / f"build/{s}.json").exists() for s in stems):
        capture()
    dock = dock_records()
    for stem in stems:
        result = run(stem, dock, ratio=args.ratio, depth=args.depth, slots=args.slots,
                     stress=args.stress, out=args.out, eager=args.eager)
        print(stem, result["reply"], result["timing"], flush=True)


if __name__ == "__main__":
    main()
