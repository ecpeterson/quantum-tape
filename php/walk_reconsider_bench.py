"""Drive the complete RTL factory with one DIN bit and physical reports."""

import argparse
import json
import subprocess
from pathlib import Path

from .walk_frame_trace import RTL, _bits, _key_for, _verify
from .walk_meter_rtl import TEMPLATES, emit, rows
from .walk_reconsider_pressure import analyze
from .walk_reconsider_rtl import emit as emit_decoder
from .walk_reconsider_rtl import lower


def compile_processor(target, d, waiting, capacity):
    target = Path(target).resolve()
    if not (target / "rom.json").exists():
        lower(target, d)
    rom = emit_decoder(target)
    if d != rom["d"]:
        raise ValueError("ROM distance mismatch")
    (target / "meter.sv").write_text(emit(d))
    circuit = [
        str(RTL / f"walk_{name}.sv")
        for name in (
            "factory",
            "frame",
            "frame_trace",
            "six",
            "reconsider_processor",
            "reconsider_bench",
        )
    ]
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-s",
            "reconsider_bench",
            f"-DDISTANCE={d}",
            f"-DWAITING={waiting}",
            f"-DCAPACITY={capacity}",
            "-o",
            "factory_sim",
            *circuit,
            "meter.sv",
            "decoder.sv",
        ],
        cwd=target,
        check=True,
    )
    return rom


def inputs(target, report):
    d = report["d"]
    lengths = [0] * (24 * 256)
    for code, template in enumerate(TEMPLATES):
        for step, (size, _) in enumerate(rows(d, template)):
            lengths[code * 256 + step] = size
    (target / "lengths.hex").write_text("".join(f"{n:x}\n" for n in lengths))
    packed = [r["packed"] for r in report["first"]["trace"]]
    if len(packed) not in (124, 125):
        raise ValueError("wrong recording length")
    with (target / "physical.hex").open("w") as f:
        for record in packed:
            print(f"{int.from_bytes(bytes.fromhex(record), 'little'):x}", file=f)
        if len(packed) == 124:
            print(0, file=f)


def _parse(log):
    laps, issued, commits, service, holds = [], [], [], [], []
    reply = summary = None
    for line in log.read_text().splitlines():
        cmd, *fields = line.split()
        if cmd == "lap":
            laps.append((_key_for(TEMPLATES[int(fields[0])]), []))
        elif cmd == "issue":
            issued.append(tuple(map(int, fields)))
        elif cmd == "commit":
            commits.append(tuple(map(int, fields)))
        elif cmd == "event":
            length, value = int(fields[0]), int(fields[1], 16)
            if value >> length:
                raise ValueError("exposed outgoing checks")
            laps[-1][1].append(_bits(value, length))
        elif cmd == "service":
            service.append(tuple(map(int, fields)))
        elif cmd == "pause":
            holds.append(tuple(map(int, fields)))
        elif cmd == "summary":
            summary = tuple(map(int, fields))
        elif cmd == "reply":
            reply = fields[0]
        elif "$finish called" not in line:
            raise RuntimeError(line)
    if len(commits) != 124 or summary is None or reply is None:
        raise ValueError("incomplete factory transcript")
    return (laps, issued, commits, reply), service, holds, summary


def pauses(ticks, d, budget, capacity):
    """Reconstruct exact pause positions independently of the HDL."""
    w = 14 * (d + 1)
    end = []
    shifts = 0
    for t in range(124 * w + w // 2 - 7):
        edge = t * budget + shifts
        need = end[t - capacity - 1] if capacity < t < len(ticks) else 0
        if t >= w and t % w == w // 2 - 8:
            need = max(need, end[(t // w) * w + d - 1])
        if need > edge:
            count = (need - edge + budget - 1) // budget
            yield t + w, count
            shifts += count * budget
            edge += count * budget
        if t < len(ticks):
            end.append(max(edge, end[-1] if end else 0) + ticks[t])


def verify(report, directory, waiting=8, capacity=64):
    transcript, service, holds, summary = _parse(directory / "simulation.log")
    entries, result = _verify(report, *transcript)
    ticks, vertices, gather, auction, exchanges, groups, exact = zip(*service, strict=True)
    ticks = list(ticks)
    d = report["d"]
    budget, periods, peak, max_set = summary
    if max_set != max(vertices) or max_set > capacity or peak > waiting:
        raise ValueError("resource counter mismatch")
    if holds != list(pauses(ticks, d, budget, waiting)):
        raise ValueError("RTL holds and independent queue model differ")
    pressure = analyze(
        ticks,
        d,
        capacities=[0, 1, 2, 4, 8, 16, 32, 48, 64, waiting],
        budgets=[50, 100, 150, 200, 225, 250, 300, 350, 400, 500, 1000, budget],
    )
    elastic = next(
        cell
        for row in pressure["runs"]
        if row["budget"] == budget
        for cell in row["elastic"]
        if cell["capacity"] == waiting
    )
    if (periods, len(holds), peak) != (
        elastic["extra_rounds"],
        elastic["paused_edges"],
        elastic["peak_waiting"],
    ):
        raise ValueError((summary, elastic))
    phases = dict(
        gather=sum(gather),
        messages_and_votes=sum(auction),
        exchange=sum(exchanges),
        groups=sum(groups),
    )
    phases["commit"] = sum(ticks) - sum(phases.values())
    result.update(
        decoder_rows=len(ticks),
        ticks_total=sum(ticks),
        ticks_peak=max(ticks),
        ticks_p99=pressure["p99_ticks"],
        capacity=capacity,
        max_vertices=max_set,
        exact_calls=sum(exact),
        phase_ticks=phases,
        measured=dict(budget=budget, **elastic),
        limits=pressure["thresholds"],
        mean_ticks=pressure["mean_ticks"],
    )
    for name, value in [
        ("ticks", ticks),
        ("results", result),
        ("trace", entries),
        ("holds", holds),
        ("pressure", pressure),
        ("service", service),
    ]:
        (directory / f"{name}.json").write_text(json.dumps(value, indent=2) + "\n")
    return result


def run(report, target, directory, budget=250, waiting=8, capacity=64, full_clocks=False):
    options = report.get("resources", {})
    if (
        report["decoder"] != "reconsider"
        or not options.get("six")
        or options.get("weighted") != "bounded"
        or report["slack"] != 1
        or tuple(options[k] for k in ("ports", "steps", "passes", "refine", "radius", "stride"))
        != (8, 8, 3, 2, 3, 1)
    ):
        raise ValueError("expected compressed six-hit resident job with default service settings")
    directory.mkdir(parents=True, exist_ok=True)
    for item in ["sites.hex", "routes.hex", "rows.hex"]:
        dest = directory / item
        if not dest.exists():
            dest.symlink_to(Path("..") / item)
        elif dest.resolve() != (target / item).resolve():
            raise ValueError("stale ROM link")
    inputs(directory, report)
    cmd = ["vvp", str((target / "factory_sim").resolve()), f"+budget={budget}"]
    if full_clocks:
        cmd.append("+full_clocks")
    log = directory / "simulation.log"
    with log.open("w") as f:
        proc = subprocess.run(cmd, cwd=directory, stdout=f, stderr=subprocess.STDOUT, timeout=3600)
    if proc.returncode:
        raise RuntimeError(log.read_text()[-600:])
    return verify(report, directory, waiting, capacity)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("reports", nargs="+", type=Path)
    p.add_argument("--out", type=Path, default=Path("build/walk-rtl/reconsider7"))
    p.add_argument("--budget", type=int, default=250)
    p.add_argument("--waiting", type=int, default=8)
    p.add_argument("--capacity", type=int, default=64)
    p.add_argument("--full-clocks", action="store_true")
    p.add_argument("--suffix", default="")
    p.add_argument("--save", type=Path)
    args = p.parse_args()
    if args.budget < 1 or args.waiting < 0 or not 1 <= args.capacity <= 4096:
        p.error("invalid budget, depth or vertex capacity")
    d = json.loads(args.reports[0].read_text())["d"]
    rom = compile_processor(args.out, d, args.waiting, args.capacity)
    shots = []
    for path in args.reports:
        report = json.loads(path.read_text())
        if report["d"] != d:
            p.error("supply recordings with one distance")
        result = run(
            report,
            args.out,
            args.out / (path.stem + args.suffix),
            args.budget,
            args.waiting,
            args.capacity,
            args.full_clocks,
        )
        shots.append(result)
        print(json.dumps(result), flush=True)
    if args.save:
        args.save.write_text(json.dumps(dict(rom=rom, shots=shots), indent=2) + "\n")
