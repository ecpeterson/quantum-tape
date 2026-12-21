"""A stallable one-pin resident master and an ordered window service model.

    python -m php.walk_pressure --synth --save docs/walk-pressure.json

Times are rising edges in surface-code rounds. Input service is the positive
integer duration from launch of a complete decoding window to receipt of its
corrected packet and endpoint carry. Include all transport and reduction costs.
Each queued tag requires a corresponding physical record buffer, external to
the control RTL. No physical record or noise is sampled by this timing model.
"""

import argparse
import json
from collections import Counter
from collections.abc import Mapping
from operator import index
from pathlib import Path

from .walk_program import SLOTS, Lap, program, wiring


def _cost(service, lap, first, second):
    if callable(service):
        n = service(lap, first, second)
    elif isinstance(service, Mapping):
        n = service[first] if first in service else service["*"]
    else:
        n = service
    n = index(n)
    if n < 1:
        raise ValueError("window service must take at least one clock")
    return n


def schedule(d, service, *, capacity=8, high_water=3, branches=None, max_laps=512):
    """Schedule one adaptive job, including the windows created by waiting.

    service may be an integer, a template-to-duration mapping ('*' as default)
    or f(lap_number, template, following). The following tag gives only the
    prefix available at window launch. WAIT and WAIT+Y have identical prefixes.
    branches are 15 S bits and an acceptance bit, default alternating S/DUMP
    and acceptance. They become available only after the corresponding commit.

    A slot stays occupied through retirement, including time in service.
    The next window sees the registered carry on the following edge.
    In addition to capacity slots, allow a rolling W+d round acquisition
    buffer. The stationary receiver must continue running after handoff.
    """
    d, capacity, high_water, max_laps = map(index, (d, capacity, high_water, max_laps))
    if d not in (3, 5, 7) or not 1 <= high_water <= capacity or max_laps < 1:
        raise ValueError("need d in 3,5,7, 1 <= high_water <= capacity and positive max_laps")
    if branches is None:
        branches = [int(not (j % 2)) for j in range(15)] + [1]
    branches = tuple(branches)
    if len(branches) != 16 or not set(branches) <= {0, 1}:
        raise ValueError("need 15 S bits and one acceptance bit")
    bits = iter(branches)
    width = SLOTS * (2 * d + 2)
    issue_offset = width // 2 - 6
    instructions = iter(program())
    trace = []
    target = None
    peak = finished = n = 0
    previous_commit = -1
    fault = None
    while True:
        # During physical lap n the previous window arrives at offset d.
        # The current template is still the provisional broadcast.
        final = bool(trace) and trace[-1]["template"] in ("ACCEPT", "REJECT")
        draining = n > len(trace)
        issue = n * width + issue_offset
        if n >= 2:
            row = trace[n - 2]
            following = (
                ("PARK" if row["template"] == "ACCEPT" else None)
                if draining
                else trace[n - 1]["broadcast"]
            )
            ready = n * width + d
            # A retirement on the enqueue edge frees its slot for immediate reuse.
            while finished < n - 2 and trace[finished]["commit"] <= ready:
                finished += 1
            size = n - 1 - finished
            if size > capacity:
                fault = dict(kind="overflow", edge=ready)
                break
            peak = max(peak, size)
            start = max(ready, previous_commit + 1)
            duration = _cost(service, n - 1, row["template"], following)
            previous_commit = start + duration
            row.update(
                following=following,
                ready=ready,
                start=start,
                service=duration,
                commit=previous_commit,
                occupancy=size,
            )
        if draining:
            break
        if final:
            n += 1
            continue
        if n >= max_laps:
            fault = dict(kind="timeout", edge=issue)
            break
        # All decisions sample the state BEFORE this rising edge.
        while finished < n - 1 and trace[finished]["commit"] < issue:
            finished += 1
        pending = max(0, n - 1 - finished)
        if target is not None:
            request = trace[target - 1]["template"]
            if finished < target:
                op = "WAIT" if request == "T" else "WAIT_OUT"
                reason = "minimum" if target == n else "feedback"
            else:
                if request == "T":
                    # The current provisional WAIT acquires a Y source only
                    # when the next command is known to be S or DUMP.
                    assert trace[n - 1]["template"] == "WAIT"
                    trace[n - 1]["template"] = "WAIT+Y"
                    op = "S" if next(bits) else "DUMP"
                else:
                    op = "ACCEPT" if next(bits) else "REJECT"
                reason = "branch"
                target = None
        elif pending >= high_water:
            op, reason = "WAIT", "pressure"
        else:
            op, reason = next(instructions), "program"
            if op in ("T", "CHECK"):
                target = n + 1
        n += 1
        trace.append(
            dict(lap=n, broadcast=op, template=op, issue=issue, pending=pending, reason=reason)
        )

    counts = Counter(row["reason"] for row in trace)
    rounds = (len(trace) + 1) * width if not fault else fault["edge"]
    last = None if fault else previous_commit
    return dict(
        d=d,
        width=width,
        capacity=capacity,
        high_water=high_water,
        max_laps=max_laps,
        ok=fault is None,
        fault=fault,
        laps=len(trace),
        extra_waits=counts["feedback"] + counts["pressure"],
        feedback_waits=counts["feedback"],
        pressure_waits=counts["pressure"],
        peak=peak,
        rounds=rounds,
        commit=last,
        response=None if fault else last + 1,
        receiver_rounds=(last + 5 - rounds) if not fault and branches[-1] else 0,
        trace=trace,
    )


def requests(d, service, **kwargs):
    """Return the physical program when service is independent of branch bits.

    This permits batch noise simulation with different S and acceptance bits
    on individual trajectories. Check all possible local branch contexts,
    including lookahead, before sharing a schedule. Service callbacks must
    be deterministic functions of their three arguments.
    """
    report = schedule(d, service, **kwargs)
    if not report["ok"]:
        raise ValueError(f"unusable service schedule {report['fault']}")
    result = []
    instruction = -1
    flip = {"S": "DUMP", "DUMP": "S", "ACCEPT": "REJECT", "REJECT": "ACCEPT"}
    for row in report["trace"]:
        first, second = row["template"], row["following"]
        if first in flip or second in flip:
            a = flip.get(first, first)
            b = flip.get(second, second)
            if a in ("ACCEPT", "REJECT"):
                b = "PARK" if a == "ACCEPT" else None
            if _cost(service, row["lap"], a, b) != row["service"]:
                raise ValueError("branch-dependent service needs per-trajectory scheduling")
        if row["reason"] == "program":
            instruction += 1
            request = Lap(first, instruction)
        elif row["reason"] == "branch":
            request = Lap("FIX" if first in ("S", "DUMP") else "EXIT", instruction)
        else:
            request = Lap(
                "WAIT", instruction, first == "WAIT+Y", "CHECK" if first == "WAIT_OUT" else "T"
            )
        result.append(request)
    return result


def verify_source(d):
    """Check that late enabling of the Y station cannot affect earlier data."""
    from .walk_lap import compile_lap
    from .walk_meter_rtl import _wiring
    from .walk_source import source

    pitch = 2 * d + 2
    width = SLOTS * pitch
    start = width - pitch
    issue = width // 2 - 6
    plain, enabled = (compile_lap(d, "WAIT", launch, "T") for launch in (False, True))
    if (
        plain.exact.split("TICK\n")[: 1 + 6 * start]
        != enabled.exact.split("TICK\n")[: 1 + 6 * start]
    ):
        raise ValueError("source changes a gate before the last pitch")
    if list(_wiring(d, "WAIT"))[:start] != list(_wiring(d, "WAIT+Y"))[:start]:
        raise ValueError("source changes a parity before the last pitch")
    _, depth = wiring(d)
    # Reuse the same six-bit command, which also reaches the station
    # through ordinary nearest-neighbor relays. S or DUMP means launch.
    farthest = max(depth[5 * pitch + x, y] for x, y in source(d).footprint)
    delivered = issue + 6 + farthest
    if delivered > start:
        raise ValueError("command cannot reach the source by launch")
    return dict(
        d=d,
        width=width,
        issue=issue,
        prefix_rounds=start,
        station_depth=farthest,
        delivered=delivered,
        margin=start - delivered,
    )


def examples(d):
    """Illustrative costs in rounds. These are not measured decoder latencies."""
    w = SLOTS * (2 * d + 2)
    same_lap = w // 2 - 7 - d
    return {
        "last_on_time": {"*": same_lap},
        "one_late": {"*": same_lap, "T": same_lap + 1, "CHECK": same_lap + 1},
        "half_lap": {"*": w // 2, "T": w + w // 2},
        "burst": {"*": w // 2, "CX0": 3 * w, "T": w + w // 2},
        "overload": {"*": 2 * w},
    }


def buffer_bits(d, capacity=8):
    """Storage in the slice banks, excluding selectors and controller state."""
    width = SLOTS * (2 * d + 2)
    k = 12 * (d * d - 1)
    return dict(
        banks=capacity + 2,
        detector_width=k,
        count_width=k.bit_length(),
        bits=(capacity + 2) * (width * (k + k.bit_length()) + 14),
    )


def synth(d, executable):
    """Generic LUT estimates for the controller alone, excluding detector buffers."""
    import subprocess
    from hashlib import sha256

    from .walk_automaton_synth import statistics

    root = Path(__file__).resolve().parents[1]
    source = Path("rtl/walk_pressure.sv")
    read = f"read_verilog -sv {source}; "
    if d != 5:
        read += f"chparam -set D {d} walk_pressure; "
    script = read + (
        "synth -top walk_pressure -flatten -noabc; abc -lut 6; "
        "clean; check -assert; stat -json; ltp -noff"
    )
    result = subprocess.run(
        [executable, "-p", script],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    return dict(
        source_sha256=sha256((root / source).read_bytes()).hexdigest(), **statistics(result.stdout)
    )


def main():
    from shutil import which

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--save", type=Path)
    p.add_argument("--synth", action="store_true", help="also map the control RTL to LUT6")
    args = p.parse_args()
    yosys = which("yosys") or which("yowasp-yosys")
    if args.synth and not yosys:
        p.error("need Yosys with ABC")
    out = []
    for d in (3, 5, 7):
        item = dict(source=verify_source(d), buffer=buffer_bits(d), runs={})
        if args.synth:
            item["controller_only"] = synth(d, yosys)
        for name, costs in examples(d).items():
            r = schedule(d, costs)
            del r["trace"]
            item["runs"][name] = dict(service=costs, **r)
            print(d, name, r["laps"], r["peak"], r["fault"])
        out.append(item)
    if args.save:
        args.save.write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main()
