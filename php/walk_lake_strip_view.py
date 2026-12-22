"""Record and check the sparse-bridge gallery. Replay uses the stdlib only."""
import argparse
import json

from .walk_lake_view import ROOT, Tape, processor, serialize
from .walk_lake_gallery import compile_examples
from .walk_lake_labels import labels
from .walk_lake_strips import BANKS, Motion, Strips

# Program, seed, gate fault probability. Two handoffs, one wire image.
CASES = {
    "stripPass": ("handoff", 4, 2e-6),
    "stripRetry": ("handoff", 7, 1e-6),
    "stripRaw": ("direct-raw", 29, 2e-6),
    "stripFactory": ("direct-factory", 1, 2e-6),
    "stripAuto": ("conditional", 4, 2e-6),
    "stripReuse": ("reuse", 3, 2e-6),
}
ARCHIVE = ROOT / "docs" / "walk-lake-strips.json"
BUILD = ROOT / "build"


def collect(name):
    from .walk_lake_rtl import RTLRun, compile_rtl
    from .walk_lake_auto_view import _Capture, _pack
    from .walk_lake_auto_t import experiment, _experiment
    from .walk_lake_parity_view import _pack as direct
    from .walk_lake_program import compile_parity_t

    program, seed, p = CASES[name]
    rows = []
    layout = Strips()
    exe = compile_rtl(protected=True, strips=layout, build=BUILD/name)
    log = BUILD / (name + ".log")

    class Replay(_Capture, RTLRun):
        pass

    def make(tape, **options):
        cls = RTLRun if program == "handoff" else Replay
        sim = cls(trace=tape, strips=layout, protected=True, gate_log=log,
                  executable=exe, **options)
        def observe(t, i, contact, fault):
            rows.append((t, i, fault.layer, fault.op, fault.sites, fault.pauli))
        sim.ch.fault_tap = observe
        return sim

    if program == "handoff":
        retry = name == "stripRetry"
        def handoff(tape, *, run_cls):
            return make(tape, seed=seed, p=p, strike=retry)
        r = processor(retry, make=handoff)
        r["title"] = "reject and retry" if retry else "Bell handoff"
    else:
        tape = Tape()
        def capture(**kw):
            return make(tape, **kw)
        if program.startswith("direct"):
            raw = program == "direct-raw"
            report, sim = _experiment(compile_parity_t(raw=raw, direct=True), seed=seed,
                p=p, echo=False, strikes=() if raw else (0,), run_cls=capture, meter_bits=4)
            report.update(circuit="parity", raw=raw, direct=True, inverse=False)
            r = direct(tape, sim, report)
        else:
            report, sim = experiment(seed=seed, p=p, echo=program == "reuse", run_cls=capture)
            r = _pack(tape, sim, report)
    r.update(labels(r))
    r.update(id=name, example=program, title="Strips · "+r["title"],
             binary=compile_examples()[program].hex(),
             physical=sorted(rows, key=lambda a:(a[0], a[2], a[1])))
    (BUILD / (name+".json")).write_text(serialize(r))
    print(name, r["ticks"], r["hits"], r["rtl"]["pins"], flush=True)


def validate(r):
    """Check the saved strip chronology without a simulator or an RTL build."""
    name, d = r["id"], r["d"]
    program, seed, p = CASES[name]
    wire = compile_examples()[program].hex()
    rec = r["strips"]
    if (r["example"], r["seed"], r["p"], r["binary"], r.get("wire", wire)) != (
            program, seed, p, wire, wire):
        raise ValueError(f"stale strip program {name}")
    if (r.get("residual", 0) != 0 or r.get("score", {}).get("max_entry_error", 0) > 1e-10
            or ("readout" in r and r["readout"]["value"] != r["expected"])
            or [a["syndrome"] for a in r["attempts"]] != {
                "stripPass": [0], "stripRetry": [3, 0], "stripRaw": [],
                "stripFactory": [3, 0], "stripAuto": [0], "stripReuse": [0, 0],
            }[name]):
        raise ValueError(f"unexpected logical result for {name}")
    if (not r["released"] or r["rtl"]["pins"]["checked_hits"] != r["hits"]
            or len(r["physical"]) != r["faults"] or r["terminal"] != r["audit"]["rows"]
            or len(r["contacts"]) != r["audit"]["joins"]
            or rec["banks"] != list(map(list, BANKS))):
        raise ValueError(f"incomplete evidence for {name}")

    # Derive all travel, waits and releases again from the observed joints.
    m = Motion(Strips(tuple(rec["lengths"])), d)
    groups = {}
    life = r["life"]
    for c in r["contacts"]:
        if c["axis"]:
            if c["stop"] - c["start"] != 328:
                raise ValueError("wrong join duration")
            groups.setdefault(c["start"], []).append(
                ("join", "X", life[c["a"]]["slot"], life[c["b"]]["slot"]))
    for tick, ops in sorted(groups.items()):
        n = tick - m.reserve - m.t
        if n:
            m.advance(m.t, n, 15)
        for duration, mask in m.plan(ops):
            m.advance(m.t, duration, mask)
        m.advance(m.t, 328, m.enter(ops))
    m.advance(m.t, r["terminal"] - m.t, 15)
    if json.loads(serialize(m.record())) != rec:
        raise ValueError(f"inconsistent strip motion in {name}")


def archive():
    from .walk_lake_strip_grid import verify

    runs = []
    for name in CASES:
        r = json.loads((BUILD / (name+".json")).read_text())
        r["audit"] = verify(BUILD / (name+".log"), r)
        validate(r)
        runs.append(r)
    ARCHIVE.write_text(serialize(runs) + "\n")


def recordings():
    runs = json.loads(ARCHIVE.read_text())
    if [r["id"] for r in runs] != list(CASES):
        raise ValueError("missing strip case")
    for r in runs:
        validate(r)
    return runs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--archive", action="store_true", help="check existing logs and save all six shots")
    options = parser.parse_args()
    if not options.archive:
        for name in options.ids or CASES:
            collect(name)
    if options.archive or not options.ids:
        archive()
