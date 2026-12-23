"""Save real single-shot traces and package them with the offline tape viewer."""

import argparse
import base64
import gzip
import json
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SAVED = ROOT / "docs" / "walk-lake-traces.json"
BURST = ROOT / "docs" / "walk-lake-burst.json"
BUSY = ROOT / "docs" / "walk-lake-busy.json"
OUT = ROOT / "build" / "walking-lake.html"
CHUNK = 1024


def serialize(x):
    return json.dumps(x, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def address(q):
    if q is None:
        return -1
    i, s, u, v = q
    return i << 16 | s << 15 | u << 7 | v


class Tape:
    """A sparse tick, plane, pass recording. No interpolation of CA states."""

    def __init__(self):
        self.rows = defaultdict(lambda: [[], [], []])

    def __call__(self, event, t, k, sub, **e):
        edges, fields, _ = self.rows[t]
        if event == "edge":
            edges.append(
                [
                    k,
                    sub,
                    e["kind"],
                    address(e["src"]),
                    address(e["dst"]),
                    e["age"],
                    e["mask"],
                ]
            )
        else:
            plane = []
            for f, layer in enumerate(e["fields"]):
                for q, ages in layer.items():
                    (age,) = ages
                    plane.extend((address(q), f, age))
            if plane:
                fields.append([k, sub, plane])

    def pack(self, run):
        # Only the current and neighbouring chunks need to be unpacked on
        # a jump. A register name always refers to this lifetime's frame.
        chunks = defaultdict(list)
        nav = defaultdict(list)
        loop = "attempts" in run
        result = 0

        def fmt(mask):
            if not mask:
                return ""
            if not loop:
                return " + ".join(
                    "XZ"[i // 5] + str(i % 5) for i in range(10) if mask >> i & 1
                )
            text = []
            while mask:
                i = (mask & -mask).bit_length() - 1
                text.append("XZm"[i % 3] + "·" + run["life"][i // 3]["slot"])
                mask ^= 1 << i
            return " + ".join(text)

        for t, (edges, states, taps) in sorted(self.rows.items()):
            if not run["start"] <= t <= run["stop"]:
                raise ValueError("event outside program")
            groups = set()
            for e in edges:
                k, _sub, kind = e[:3]
                if kind == "in" and k == 0:
                    groups.add("hit")
                if kind == "up":
                    groups.add("up")
                if kind in ("exit", "low", "high", "reject"):
                    groups.add("out")
                if kind == "reject":
                    groups.add("reject")
                if e[-1]:
                    result ^= e[-1]
                    e[-1] = fmt(e[-1])
                    groups.add("write")
                else:
                    e[-1] = ""
            for tap in taps:
                result ^= tap[2]
                tap[2] = fmt(tap[2])
                groups.add("write")
            for g in groups:
                nav[g].append(t)
            chunks[t // CHUNK].append([t, edges, states, taps])
        if not loop and result != run["output"]:
            raise ValueError("trace lost a sign")
        run.update(
            nav=nav,
            chunks={
                i: base64.b64encode(
                    gzip.compress(serialize(v).encode(), compresslevel=4, mtime=0)
                ).decode()
                for i, v in chunks.items()
            },
        )
        return run


def processor_taps(tape, record, c):
    """Add seam inputs and changes of sign chart to the sparse decoder trace."""
    from .walk_lake_channel import wire

    merges = defaultdict(list)
    for a in c.links:
        merges[a.a, a.axis].append(a)
    for t, i, s, u, v in record.pop("hits"):
        for a in merges[i, s]:
            if a.start <= t < a.stop + c.h:
                tape.rows[t][2].append(["tap", address((i, s, u, v)), wire(a.b, s)])
    for t, i, s, mask in c.changes:
        tape.rows[t][2].append(["chart", address((i, s, 1, 0)), mask])


def processor(retry, *, burst=False, make=None, run_cls=None):
    from .walk_lake_pair import Run

    tape = Tape()
    if make is not None:
        sim = make(tape, run_cls=run_cls)
    elif burst:
        from .walk_lake_showcase import make_run

        sim = make_run(tape, run_cls=run_cls)
    else:
        sim = (run_cls or Run)(p=3e-5, seed=7 if retry else 4, strike=retry, trace=tape)
    out = sim.execute()
    c = sim.ch
    record = sim.record()
    if hasattr(sim, "rtl"):
        record["rtl"] = sim.rtl
    if not out["released"] or len(out["attempts"]) != 1 + int(retry):
        raise ValueError("unexpected experiment result")
    processor_taps(tape, record, c)
    port = next(s["start"] for s in sim.steps if s["left"] == "PORT")
    seam = next(
        a
        for a in c.links
        if a.start >= port and c.geo.life[a.a].slot == "W5" and a.axis == 1
    )
    hits = [t for t, i, s, u, v in c.hits if i == seam.a and s == 1 and u == sim.d]
    focus = next((t for t in hits if seam.start <= t < seam.stop), seam.start)
    print(out, "focus", focus, flush=True)
    return tape.pack(
        dict(
            **out,
            **record,
            title="Two rings · reject and retry"
            if retry
            else "Two rings · direct handoff",
            id="retry" if retry else "pass",
            kind="processor",
            start=0,
            stop=c.t - 1,
            focus=focus,
            timers=c.cal.timers,
            terminal=sim.steps[-1]["stop"],
            note=(
                "A deliberate Z on the first T seed triggers CHECK. Data waits for the second attempt."
                if retry
                else "The first attempt passes. A frame correction changes the dock decision."
            ),
        )
    )


def example(source):
    from .walk_lake_overlap import Decoder
    from .walk_lake_patient import Calendar

    run = source.copy()
    sched = Calendar.scaled(run["d"]).schedule()
    g = sched.geom
    tape = Tape()
    events = defaultdict(dict)
    for raw in run.pop("hits"):
        v = g.vertex(*raw)
        row = events[raw[0]]
        if v in row:
            del row[v]
        else:
            row[v] = 1
    for t, row in events.items():
        for v in row:
            if g.phi[v]:
                tape.rows[t][2].append(["tap", address(g.site[v]), g.phi[v]])
    ca = Decoder(sched, run["phase"], trace=tape)
    ca.run(events)
    if (
        bool(ca.rejected) != run["rejected"]
        or sum(b << i for i, b in enumerate(ca.output)) != run["output"]
    ):
        raise ValueError("mismatch with recorded example")
    life = [dict(asdict(p), slot="FW"[p.slot // 7] + str(p.slot % 7)) for p in g.life]
    run.update(
        life=life,
        contacts=list(map(asdict, g.contacts)),
        timers=sched.timers,
        steps=[],
        decisions=[],
        sources=[],
        hits=sum(map(len, events.values())),
        terminal=g.times - 1,
    )
    return tape.pack(run)


def record():
    from functools import partial

    from .walk_lake_busy import record_busy
    from .walk_lake_examples import examples

    from .walk_lake_rtl import RTLRun, compile_rtl

    simulate = partial(processor, run_cls=partial(RTLRun, executable=compile_rtl()))
    runs = [simulate(True), simulate(False)]
    record_burst(runs[1], simulate)
    record_busy(runs[1], simulate)
    runs.extend(example(x) for x in examples())
    SAVED.write_text(serialize({"chunk": CHUNK, "runs": runs}) + "\n")


def record_burst(base, simulate=processor):
    """Rerun the entire job, storing only chunks changed by the three Xs."""
    from .walk_lake_showcase import metadata

    base = json.loads(serialize(base))
    demo = json.loads(serialize(simulate(False, burst=True)))
    demo.update(
        id="burst",
        title="Bell handoff · three added X faults",
        burst=metadata(),
        focus=203208,
        note="Three X errors were added on W5 during the direct handoff. "
        "Follow the surviving Z check through all four planes. "
        "The physical read occurs at 203208. L3 sees it at 203263.",
    )
    if demo["faults"] != base["faults"] + 3 or demo["hits"] != base["hits"] + 1:
        raise ValueError(
            "expected exactly three additional faults and a single endpoint"
        )
    for key in (
        "life",
        "contacts",
        "steps",
        "decisions",
        "sources",
        "released",
        "residual",
    ):
        if demo[key] != base[key]:
            raise ValueError(f"the selected W5 history changed {key}")
    if base["chunks"].keys() - demo["chunks"].keys():
        raise ValueError("lost a chunk from the reference recording")
    demo["chunks"] = {
        k: v for k, v in demo["chunks"].items() if v != base["chunks"].get(k)
    }
    delta = {key: value for key, value in demo.items() if value != base.get(key)}
    BURST.write_text(serialize(delta) + "\n")


def decoder_example(run, *, anchor=None):
    """Find a documented Fine → L1 → sign path in the actual replay.

    The anchors select individual contributions, not necessarily the net
    correction. In particular some of these signs cancel before the read.
    """
    tick, slot, axis, dest = anchor or {
        "dirRaw": (2944, "D4", "X", 0),
        "dirRetry": (391675, "D2", "X", 0),
        "parRaw": (2590, "D4", "X", 0),
        "parRetry": (391675, "D2", "X", 0),
        "auto00": (221434, "D3", "X", 0),
        "auto01": (424162, "D4", "Z", 1),
        "auto10": (235237, "D4", "X", 1),
        "auto11": (236674, "D3", "X", 0),
        "reuse": (370465, "D2", "X", 0),
    }[run["id"]]
    history = {}
    for key in range((tick - 16) // CHUNK, tick // CHUNK + 1):
        data = run["chunks"][str(key)]
        for t, edges, _, _ in json.loads(gzip.decompress(base64.b64decode(data))):
            if t <= tick:
                history[t] = edges
    (site,) = (
        e[3]
        for e in history[tick]
        if e[:3] == [1, 0, "low"] and e[-1] == f"{axis}·{slot}"
    )
    up = max(
        t
        for t, edges in history.items()
        if any(e[:4] == [0, 0, "up", site] for e in edges)
    )
    hit = up - run["timers"][0]
    if (
        not any(e[:5] == [0, 0, "in", -1, site] for e in history[hit])
        or run["life"][site >> 16]["slot"] != slot
    ):
        raise ValueError(f"missing input for {run['id']} at {hit}")
    return {
        "hit": hit,
        "up": up,
        "exit": tick,
        "slot": slot,
        "site": site,
        "axis": axis,
        "dest": dest,
    }


def index_decoder(run, chunks):
    """Find inter-lifetime moves and upper-plane promotions on the replay."""
    deep, crossing = [], []
    for data in chunks.values():
        for t, edges, _, _ in json.loads(gzip.decompress(base64.b64decode(data))):
            if any(e[2] == "up" and e[0] > 0 for e in edges):
                deep.append(t)
            if any(e[2] == "move" and e[3] >> 16 != e[4] >> 16 for e in edges):
                crossing.append(t)
    run["nav"].update(deep=sorted(deep), crossing=sorted(crossing))


def recordings(*, physical=True):
    from .walk_lake_auto_view import recordings as adaptive
    from .walk_lake_labels import labels

    saved = json.loads(SAVED.read_text())
    timing = SAVED.with_name("walk-lake-stations.json")
    stations = json.loads(timing.read_text()) if timing.exists() else {}
    measured = SAVED.with_name("walk-lake-protected.json")
    if measured.exists() and stations:
        checked = {row["id"]: row for row in json.loads(measured.read_text())}
        inputs = json.loads(SAVED.with_name("walk-lake-inputs.json").read_text())
        for name, station in stations.items():
            row = checked[name]
            metrics = row["pins"]
            stimulus = inputs[name]
            if (
                any(row[k] != v for k, v in station["summary"].items())
                or stimulus["counts"]
                != [metrics["contraction_bits"], metrics["expansion_bits"]]
                or (stimulus["ticks"], stimulus["hits"]) != (row["ticks"], row["hits"])
            ):
                raise ValueError(f"stale protected replay for {name}")
            station["inputs"] = stimulus
        # Replay the independently measured upset only at matching cadence.
        # The stress overload diagnostic runs at 20 clocks and stays separate.
        for trial in json.loads(SAVED.with_name("walk-lake-upsets.json").read_text()):
            name = trial["id"]
            ref = checked[name]
            if trial["spatial"]["period"] == ref["spatial"]["period"]:
                if any(trial[k] != v for k, v in ref.items() if k != "control"):
                    raise ValueError(f"control upset changed {name}")
                stations[name]["upset"] = trial["control"]
    base = next(r for r in saved["runs"] if r["id"] == "pass")
    for path, index in ((BURST, 0), (BUSY, 3)):
        patch = json.loads(path.read_text())
        saved["runs"].insert(index, {**base, **patch})
    from .walk_lake_parity_view import direct_recordings
    from .walk_lake_parity_view import recordings as parity_recordings

    added = adaptive() + parity_recordings() + direct_recordings()
    for run in added:
        run["path"] = decoder_example(run)
    saved["runs"][4:4] = added
    for run in saved["runs"]:
        run.update(labels(run))
        if run["id"] in stations and "rtl" in run:
            station = stations[run["id"]]
            record = station["summary"]
            checks = [d["value"] for d in run["decisions"] if d["kind"] == "CHECK"]
            if (
                any(
                    run[k] != record[k]
                    for k in ("ticks", "hits", "released", "residual")
                )
                or checks != record["checks"]
                or run["rtl"]["snapshots"] != record["snapshots"]
            ):
                raise ValueError(f"stale walking-bank timing for {run['id']}")
            run["station"] = station
        # Index the complete trace, but ship only changed chunks for variants.
        chunks = run["chunks"]
        if run["id"] in ("burst", "busy"):
            chunks = {**base["chunks"], **chunks}
        index_decoder(run, chunks)
    if physical:
        from .walk_lake_gate_archive import attach_gates
        from .walk_lake_physical import attach

        attach(saved["runs"])
        attach_gates(saved["runs"])
    return saved


def render(saved):

    src = Path(__file__).parent
    template = (src / "walk_lake.html").read_text()
    script = (src / "walk_lake.js").read_text()
    template = template.replace("__LAKE_STYLE__", (src / "walk_lake.css").read_text())
    for name in (
        "program", "history", "port_circuit", "port_volume", "port", "wiring",
        "space", "pipeline", "feedback", "parity", "gates", "cultivation",
    ):
        script = script.replace(
            f"/* {name} */", (src / f"walk_lake_{name}.js").read_text()
        )
    template = template.replace("__LAKE_JS__", script)
    notices = "\n".join((ROOT / path).read_text() for path in (
        "LICENSE", "NOTICE.md", "docs/msc-ls-LICENSE.txt",
    ))
    template = template.replace("<!-- LICENSE -->", "<!--\n" + notices + "-->")
    return template.replace("__LAKE_DATA__", serialize(saved).replace("<", "\\u003c"))


def build():
    from .walk_lake_gallery import gallery, write_examples

    saved = gallery()
    write_examples(OUT.parent / "programs")
    OUT.write_text(render(saved))
    return OUT


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    ap.add_argument(
        "--record-rtl",
        action="store_true",
        help="drive the forward gallery recordings from Icarus RTL",
    )
    args = ap.parse_args()
    if args.record_rtl:
        from .walk_lake_flyby_view import record as forward
        from .walk_lake_flyby_archive import record_all, record_pipeline
        from .walk_lake_pipeline_view import record as fixed
        forward()
        record_all(ROOT / "build" / "forward")
        record_pipeline(fixed())
    print(build())
