"""Pin-level regression for the fixed-Y B processor.

Python samples the quantum experiment and the two bounded Y instruments.
The DUT receives a serial program, physical samples and raw local meters.
Every descriptor, cultivation verdict, detector comparison, basis choice
and retirement is checked independently of the stimulus delivery.
"""

from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .walk_lake_cultivator_rtl import pin_rows, write_roms
from .walk_lake_flyby_gates import PORT, expected, select
from .walk_lake_pins import PipelinePins
from .walk_lake_pipeline import LENGTHS, Pipeline, unpack
from .walk_lake_program import Clifford, TakeT, When
from .walk_lake_station_gates import write_rom

ROOT = Path(__file__).resolve().parents[1]


def build(folder, *, data_phase=5, expand=False):
    folder = Path(folder).resolve()
    program = write_roms(folder)
    write_rom(folder / "walk_lake_station.hex", 7)
    top = "walk_lake_pipeline_tb"
    subprocess.run([
        "iverilog", "-g2012", "-Wall", "-I", ROOT / "rtl", "-I", ROOT / "tests",
        "-DWALK_LAKE_PIPELINE", "-DWALK_LAKE_FLYBY", "-s", top,
        f"-P{top}.DATA_PHASE={data_phase}", f"-P{top}.EXPAND={int(expand)}",
        "-o", "run", *sorted((ROOT / "rtl").glob("walk_lake*.sv")),
        ROOT / "tests" / f"{top}.sv",
    ], cwd=folder, check=True)
    return program


def _stimulus(folder, program, wire, sim, pins):
    (folder / "program.hex").write_text("".join(f"{b:02x}\n" for b in wire))
    # The station rail derives the verdict, frame and open face internally.
    pins.remove_cultivation()
    reports, meters, ys = [], [], []
    read_meter = []
    for event in sim.decisions:
        kind = event["kind"]
        if kind == "CULTIVATE":
            reports.append(pin_rows(int(event["reports"], 16), program.taps))
        elif kind == "MR":
            meters.append(event["raw"])
        elif kind == "BASIS":
            meters.extend(event["meters"])
        elif kind == "PARITY":
            if event["value"] & 1:
                read_meter.append(event["meters"][1])
                meters.append(event["meters"][0])
            else:
                meters.append(event["raw"])
        elif kind == "H":
            meters.extend(event["raw"])
    if sim.ch.ca.rejected:
        # The software sampler stops at a span boundary. The hardware
        # stops immediately on the offending comparison. A trial can
        # still be in flight, without a herald, at the software boundary.
        job = sim.ch.job
        if job and job.event is not None and job.trial:
            reports.append(pin_rows(job.trial.reports, program.taps))
        # The aborted block has no branch record. Its unobserved meters
        # have zero weight on all previously committed decisions.
        meters.extend([0] * 6)
        read_meter.append(0)
    (folder / "station").write_text("\n".join(reports) + "\n")
    (folder / "meters").write_text("".join(f"{v:x}\n" for v in meters))
    # The inverse circuit produces its measured face after the pitch.
    # Strip off *both* halves of the local instrument result here. Only
    # the contiguous 8x8 patch face can cross the result interface.
    shots = [(shot, 0) for shot in sim.ch.sources if shot["kind"] == "Y"]
    shots += [(shot, read_meter[i]) for i, shot in enumerate(sim.ch.readers)]
    for shot, m in sorted(shots, key=lambda item: item[0]["t"]):
        slot = sim.ch.geo.life[shot["i"]].slot
        origin = 64 * ((25 if slot == "V2" else 16) + 7)
        _, *addresses = pins.detach_reader(shot)
        if any(not origin <= address < origin + 64 for address in addresses):
            raise AssertionError(f"Y face outside fixed panel at {shot['t']}")
        face = sum(1 << (address - origin) for address in addresses)
        frame = shot["correct_x"] | (shot["correct_z"] << 1)
        ys.append((m << 66) | (frame << 64) | face)
    (folder / "instruments").write_text("".join(f"{v:x}\n" for v in ys))
    _, samples = pins.take()
    (folder / "physical").write_text(" ".join(map(str, [*samples, -1])) + "\n")


class _Check:
    @staticmethod
    def check(label, got, want):
        if got != want:
            raise AssertionError(f"{label} got {got}, expected {want}")


def _events(sim):
    # Keep timestamps inside the scoreboard. In particular they do not
    # select the Y site or tell the processor when a retry succeeded.
    verdicts, bases, retired, faces = [], [], [], []
    for a in sim.attempts:
        verdicts.append((a["stop"], a["request"], int(a["accepted"]), a["syndrome"]))
    for shot in sim.ch.sources:
        if shot["kind"] == "Y":
            faces.append((shot["t"], 0))
    for shot in sim.ch.readers:
        faces.append((shot["t"] + shot["rounds"], 1))
    # The basis can already have been issued if the same block aborts
    # during the destructive suffix. There will be no retirement record.
    takes = (i for i, op in enumerate(sim.images) if isinstance(op, TakeT))
    for event in sim.decisions:
        if event["kind"] == "BASIS":
            bases.append((event["t"], next(takes), event["value"]))
    mid = 0
    for rec in sim.requests:
        if rec["status"] != "done":
            continue
        i = rec["index"]
        if isinstance(sim.images[i], (When, Clifford)):
            mid = rec.get("mid", mid)
            start = i - 3 if isinstance(sim.images[i], When) else i
            stop = min(rec["stop"], sim.ch.terminal_tick or sim.ch.t)
            retired.append((stop, start, mid, rec["data"][1], rec["known"]))
    return dict(C=verdicts, Y=sorted(faces), B=bases, R=retired)


def _check(folder, sim, pins, result, *, expand):
    rows, released, exhausted, aborted, mid, data, known, accepted, clocks, gap = result
    _Check.check("decoder abort", aborted, int(bool(sim.ch.ca.rejected)))
    if aborted:
        if released or not 0 < rows <= sim.ch.t or not 0 < accepted <= sim.ch.t:
            raise AssertionError("invalid abort boundary")
    else:
        _Check.check("terminal", (rows, released, exhausted, mid, data, known, accepted), (
            sim.ch.terminal_tick, int(sim.known_frame is not None),
            int(sim.requests[-1]["status"] == "exhausted"),
            sim.mid, sim.data[1], sim.evolution.known, sim.ch.t,
        ))
    events = dict(C=[], Y=[], B=[], R=[])
    for line in (folder / "events").read_text().splitlines():
        kind, *values = line.split()
        events[kind].append(tuple(int(v, 16 if kind == "C" and i == 3 else 10)
                                  for i, v in enumerate(values)))
    for key, records in _events(sim).items():
        _Check.check(key, events[key], [r for r in records if r[0] <= rows] if aborted else records)
    with (folder / "comparisons").open() as monitor:
        stats = pins.verify(_Check, monitor, stop=accepted)
    record = sim.record()
    if record["terminal"] is None:
        record["terminal"] = sim.ch.t
    requests, _ = select(record, LENGTHS, full=True)
    with (folder / "descriptors").open() as stream:
        for t, line in zip(range(rows), stream, strict=True):
            _Check.check(f"walking commands at {t}", tuple(int(v, 16) for v in line.split()),
                         requests[t].descriptor(16, LENGTHS))
    observed = set()
    with (folder / "expanded").open() as stream:
        for line in stream:
            stamp, word = line.split()
            t = int(stamp)
            if int(word, 16) != expected(7, LENGTHS, requests[t]):
                raise AssertionError(f"physical gate mismatch at round {t}")
            if t in observed or t >= rows:
                raise AssertionError(f"unexpected expansion at {t}")
            observed.add(t)
    bell = {t for t in range(rows) if requests[t].xx & PORT}
    contacts = sum(requests[t].opening for t in bell)
    required = bell | {t for t in range(rows) if requests[t].appliance}
    if not required <= observed or (expand and rows and not observed):
        raise AssertionError("missing Y or Bell gate rows")
    return dict(rows=rows, contacts=contacts, expanded=len(observed), attempts=len(events["C"]),
                continuous_gates=expand,
                y_cuts=[(at - 16 * read, read) for at, read in events["Y"]],
                y_results=events["Y"], bases=events["B"], retirements=events["R"],
                aborted=bool(aborted), clocks=clocks, max_row_gap=gap, **stats)


def replay(folder, program, wire, sim, pins, *, expand=False, stall=False, upset=False,
           record=False):
    folder = Path(folder)
    _stimulus(folder, program, wire, sim, pins)
    argv = ["vvp", "run"]
    if record:
        argv.append("+record")
    if stall:
        argv.append("+stall")
    if upset:
        argv.append("+upset")
    run = subprocess.run(argv, cwd=folder, capture_output=True, text=True,
                         timeout=2400 if expand else 600)
    if run.returncode or not run.stdout.startswith("END "):
        raise RuntimeError(run.stdout[-1200:] + run.stderr[-1200:])
    result = list(map(int, run.stdout.splitlines()[0].split()[1:]))
    return _check(folder, sim, pins, result, expand=expand)


def execute(wire, *, seed=1, p=2e-6, strikes=(), expand=False, stall=False, upset=False):
    plan, _ = unpack(wire)
    if not plan.fixed_y:
        raise ValueError("the hardware B profile requires fixed_y=True")
    sim = Pipeline(seed=seed, p=p)
    pins = PipelinePins(sim.ch, data_phase=plan.data_phase)
    result = sim.execute_sequence(wire, strikes=strikes)
    result["station_rtl"] = True
    with TemporaryDirectory() as tmp:
        program = build(tmp, data_phase=plan.data_phase, expand=expand)
        result["rtl"] = replay(tmp, program, wire, sim, pins, expand=expand, stall=stall, upset=upset)
    return sim, result
