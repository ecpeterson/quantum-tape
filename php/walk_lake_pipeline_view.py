"""Generate and validate the fixed-station two-strip replays.

Only regeneration requires the quantum simulator and Icarus. In particular
the checked-in gallery can be packaged by a plain standard-library Python.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import struct

from .walk_lake_view import ROOT, Tape, processor_taps, index_decoder, serialize

SAVED = ROOT / "docs" / "walk-lake-pipeline-view.json"
CASES = {
    "tht": (1023, 5, "T · local H · T†"),
    "train": (1, 4, "Four T gates · pipeline"),
}


def capture(name, folder, program):
    """Take station fault locations from the exact calls made by this job."""
    from unittest.mock import patch
    from .walk_lake_pipeline import Pipeline, Schedule, benchmark, branch_error, Source
    from .walk_lake_pipeline_rtl import replay, _Check
    from .walk_lake_rtl import SnapshotCheck
    from types import SimpleNamespace
    from .walk_lake_pins import PipelinePins
    from .walk_lake_cultivation_install import installed
    from .walk_lake_cultivation_view import _locations, _fault, _PHASES, _DIGITS

    seed, strike, title = CASES[name]
    tape = Tape()
    sim = Pipeline(p=3e-5, seed=seed, trace=tape)

    # The B controller transfers the spare D3/D4 banks at the end of
    # the block, including any final pad after the 328-round guard.
    class Transfers(dict):
        def __setitem__(self, key, tick):
            super().__setitem__(key, tick + (-tick) % sim.ch.cal.revolution)

    sim.ch.spare_until = Transfers()
    observer = SnapshotCheck(SimpleNamespace(d=sim.d, ch=sim.ch, check=_Check.check))
    sim.ch.ca.trace = observer
    pins = PipelinePins(sim.ch, data_phase=5)
    physical = []

    def observe(t, i, contact, fault):
        physical.append((t, i, fault.layer, fault.op, fault.sites, fault.pauli))

    sim.ch.fault_tap = observe
    rom = installed()
    gates = ["".join(_DIGITS[(word >> (5 * q)) & 31] for q in range(256))
             for word in program.gates]
    locations = _locations(rom, gates)
    trials = []
    sample = Source.sample

    def trace(source, p, **kw):
        faults = []

        def log(group, index, code):
            faults.extend(_fault(gates, locations[group][index], code))

        trial = sample(source, p, fault_tap=log, **kw)
        trials.append((trial, sorted(faults)))
        return trial

    wire = Schedule(fixed_y=True).pack(benchmark(name))
    with patch.object(Source, "sample", trace):
        result = sim.execute_sequence(wire, strikes=(strike,))
    if not result["released"] or result["residual"] or branch_error(sim, name) > 1e-10:
        raise ValueError(f"unexpected logical branch for {name}")
    stats = replay(folder, program, wire, sim, pins, record=True)
    with (folder / "snapshots").open() as stream:
        observer.verify(stream)
    stats["snapshots"] = observer.count
    taps = program.taps
    masks = [[max(taps[j][0] for j in terms), *terms] for terms in rom.detectors]
    attempts = []
    view = dict(gates=gates, taps=list(map(list, taps)), phases=_PHASES,
                detectors=masks, x=list(rom.x), z=list(rom.z), face=list(rom.face),
                attempts=attempts)
    decisions = (d for d in sim.decisions if d["kind"] == "CULTIVATE")
    from .walk_lake_cultivation_source import decode
    for (trial, faults), d in zip(trials, decisions, strict=True):
        if trial.reports != int(d["reports"], 16):
            raise ValueError("cultivation trial out of order")
        read = decode(trial.reports)
        face = (read.face ^ trial.physical_face) if read.accepted else 0
        attempts.append(dict(request=d["request"], attempt=d["attempt"],
                             start=d["t"] - 128, stop=d["t"], accepted=read.accepted,
                             frame=read.frame, reports=f"{trial.reports:0304b}"[::-1],
                             fired=[i for i in range(269) if read.detectors >> i & 1],
                             faults=faults, residual=[i for i in range(48) if face >> i & 1]))
    r = sim.record()
    processor_taps(tape, r, sim.ch)
    r.update(result)
    r.update(id=name, title=title, example=name, kind="processor", start=0,
             stop=sim.ch.t - 1, binary=wire.hex(), wire=wire.hex(), bytes=len(wire),
             seed_strikes=[strike], raw=False, direct=True, circuit="pipeline",
             supply="cultivated", timing="fast", station_rtl=True, pipeline=stats,
             cultivation=view, known=sim.evolution.known, score=dict(max_entry_error=branch_error(sim, name)),
             physical=sorted(physical, key=lambda a: (a[0], a[2], a[1])))
    r["attempts"] = [dict(a, detectors=f"{a['syndrome']:068x}", attempt=b["attempt"],
                          syndrome=int(not a["accepted"]))
                     for a, b in zip(sim.attempts, attempts, strict=True)]
    r["checks"] = [a["syndrome"] for a in r["attempts"]]
    tape.pack(r)
    index_decoder(r, r["chunks"])
    return r


def _service(r, folder):
    """Pack measured RTL row gaps and pin addresses in the shared viewer format."""
    from .walk_lake_auto_view import _compress
    from .walk_lake_flyby_gates import _edges, apertures, select, LENGTHS, PORT
    stats = r["pipeline"]
    stage_file = ROOT / "rtl" / "walk_lake_pipeline_stages.svh"
    names = {int(k): name for name, k in re.findall(
        r"define BP_(\w+)\s+6'd(\d+)", stage_file.read_text())}
    log = defaultdict(list)
    for line in (folder / "service").read_text().splitlines():
        kind, *values = line.split()
        log[kind].append(list(map(int, values)))
    stages = stats["stages"] = []
    rows = log["row"]
    dispatch = log["accept"]
    if (len(rows) != r["terminal"] or len(dispatch) != r["ticks"]
            or any(n != i for i, (n, _) in enumerate(dispatch))):
        raise ValueError("lost RTL rows")
    for i, (t, clock, code, req, leg) in enumerate(rows):
        if i != t:
            raise ValueError("nonsequential physical time")
        if not i or rows[i - 1][2:] != [code, req, leg]:
            stages.append(dict(start=t, stage=names[code], request=req, leg=leg))
        stages[-1]["stop"] = t + 1

    # Charge the clocks before each physical row to that row, including the
    # catch-up after MY. Use dispatch edges for the final ideal probe/drain.
    stamps = [a[1] for a in rows] + [v for _, v in dispatch[len(rows):]]
    costs = [b - a for a, b in zip([0] + stamps[:-1], stamps, strict=True)]
    if max(costs[:len(rows)]) != stats["max_row_gap"]:
        raise ValueError("wrong physical handshake clock")
    stats["decoder_lag"] = [[t, ready - stamp] for (t, ready), (_, stamp, *rest) in
                            zip(dispatch[:len(rows)], rows, strict=True) if ready > stamp]
    if min(costs) <= 0 or max(costs) >= 128:
        raise ValueError("decoder interval outside the viewer format")
    pins = iter(map(int, (folder / "physical").read_text().split()))
    events = bytearray()
    sizes = {}
    while (t := next(pins)) != -1:
        sizes[t] = next(pins)
        for _ in range(sizes[t]):
            events.extend(struct.pack("<IH", t, next(pins)))
    counts = [stats["contraction_bits"], stats["expansion_bits"]]
    if sum(counts) * 6 != len(events):
        raise ValueError("physical stimulus size mismatch")
    spatial = dict(period=100, hops=len(log["shift"]),
                   live_hops=sum(v for _, v in log["shift"]), row_cycles=sum(costs),
                   physical_row_cycles=sum(costs[:r["terminal"]]))
    r["station"] = dict(
        summary=dict(spatial=spatial, checks=r["checks"]), peak=costs.index(max(costs)),
        costs=_compress(b"".join((n << 9).to_bytes(2, "little") for n in costs)),
        inputs=dict(ticks=r["ticks"], hits=r["hits"], counts=counts, peak=max(sizes, key=sizes.get),
                    events=_compress(bytes(events))),
    )
    r["rtl"] = dict(spatial=spatial, snapshots=stats["snapshots"], pins={k: stats[k] for k in
                    ("contraction_bits", "expansion_bits", "checked_hits", "seam_hits")},
                    control=dict(isolated=0, lost=0, upset_tick=None),
                    cycles=stats["clocks"], peak_row_cycles=max(costs), outframe=stats["retirements"][-1][3])
    ports = apertures(r)
    for p, delivery in zip(ports, r["deliveries"], strict=True):
        p.update(wait=delivery["wait"], request=delivery["request"])
    requests, _ = select(r, LENGTHS, full=True)
    links = []
    for line in (folder / "expanded").read_text().splitlines():
        t, word = line.split()
        req = requests[int(t)]
        if req.xx & PORT:
            links.append(_edges(7, LENGTHS, req, int(word, 16)))
    r["flyby"] = dict(lengths=[8, 8, 9, 9], apertures=ports, hops=log["hop"],
                      residents=log["resident"],
                      descriptors=dict(rows=len(rows), descriptors=len(rows), joins=len(r["contacts"])),
                      gates=dict(links=links, expanded=stats["expanded"]))


def _program(r):
    """Relate grouped T spans to their component packets and meter records."""
    from dataclasses import asdict
    from .walk_lake_pipeline import benchmark
    from .walk_lake_labels import labels
    name = r["id"]
    r["focus"] = 6328 if name == "tht" else 3328
    r["example"] = "fixed-y-" + name
    r["note"] = ("D3, V2 and D3 launch at one fixed site. The next T retries during the third read."
                 if name == "tht" else "The second T retries while the first is still being read.")
    steps = r["steps"]
    # All the new jobs start with one uninterrupted cold acquisition.
    first = steps[0]["start"]
    steps.insert(0, dict(start=0, stop=first, request=0, block=47,
                         left="CULTIVATE", right="WAIT", layers=[], mid=0,
                         known=0, frame=0, outKnown=0, outFrame=0))
    r["blocks"] = len(steps)
    life = r["life"]
    requests = r["requests"]
    r["requests"] = []
    mid = frame = known = 0
    offset = 2
    ops = benchmark(name)
    for rec in requests:
        idx, start = rec["index"], rec["start"]
        stop = min(rec["stop"], r["terminal"])
        i = rec["step"] + 1
        out = rec.get("mid", mid)
        through = rec.get("through", idx)
        for j in range(idx, through + 1):
            image = ops[j]
            packet = image.to_bytes()
            kind = type(image).__name__
            listing = ["H2 · local"] if kind == "Clifford" else image.listing()
            r["requests"].append(dict(
                index=j, start=start, stop=stop, step=i, offset=offset,
                hex=packet.hex(), listing=listing, kind=kind, args=asdict(image),
                before=mid, mid=out, known=rec["known"], frame=rec["data"][1],
                group=idx, through=through))
            offset += len(packet)
        base = steps[i]["stop"]
        fused = through != idx
        for k in range(i, i + (2 if fused else 1)):
            step = steps[k]
            step.update(request=idx if k == i else through, layers=[], known=known, frame=frame,
                        outKnown=rec["known"], outFrame=rec["data"][1], mid=mid,
                        block=(34 if k == i else 46) if fused else 36 if start < stop else 45)
            if fused and k == i:
                # The basis latch consumes the two parity signs but the
                # frame registers update only at retirement.
                step.update(outKnown=known, outFrame=frame)
            for c in r["contacts"]:
                if step["start"] <= c["start"] < step["stop"]:
                    a, b = life[c["a"]]["slot"], life[c["b"]]["slot"]
                    step["layers"].append(dict(start=c["start"], stop=c["stop"] + 328,
                        ops=[["join", "ZX"[c["axis"]], a, b]]))
        for d in r["decisions"]:
            kind = d["kind"]
            if kind == "CULTIVATE":
                d["start"] = d["t"] - 128
                continue
            if "request" in d:
                continue
            if kind == "WHEN":
                if start != stop or d["t"] != start:
                    continue
            elif not start < d["t"] <= stop:
                continue
            d["request"] = idx + dict(MR=1, BASIS=2, PARITY=2).get(kind, 0)
            d["start"] = base if kind == "PARITY" else start
            if kind == "MR":
                old, = (n for n, a in enumerate(life)
                        if a["slot"] == "D3" and a["end"] and start < a["end"] <= base)
                d.update(read=life[old]["end"] - 1, latch=base, old=old,
                         after=(mid & ~4) | (d["value"] << 2),
                         known=(known >> 3) & 1, frame=(frame >> 3) & 1)
                steps[i + 1]["mid"] = d["after"]
            elif kind == "WHEN":
                d["after"] = out
        mid, known, frame = out, rec["known"], rec["data"][1]
    # Preserve the nominal patch labels but tag the physical Bell halves
    # and the actual basis change, even though the route was elided.
    r.update(labels(dict(r, steps=steps[:1])))
    for c in r["contacts"]:
        pair = tuple(life[c[key]]["slot"] for key in ("a", "b"))
        label = {("W6", "W0"): "β", ("W5", "D4"): "γ"}.get(pair)
        if label:
            for key in ("a", "b"):
                r["roles"][c[key]].append([c["stop"], label])
        if pair == ("D2", "V2"):
            r["roles"][c["a"]].append([life[c["b"]]["end"], "C′"])
    for port in r["flyby"]["apertures"]:
        r["roles"][port["ids"][1]].append([life[port["ids"][0]]["end"], "T"])
    return r


def _validate_trials(r):
    from .walk_lake_cultivation_view import _center, _digest, _ROM_SHA256
    data = r["cultivation"]
    if _digest(data) != _ROM_SHA256:
        raise ValueError("invalid cultivation schedule")
    heralds = (d for d in r["decisions"] if d["kind"] == "CULTIVATE")
    cuts = {s["t"]: s for s in r["sources"] if s["kind"] == "accepted"}
    for a, trial, d in zip(data["attempts"], r["attempts"], heralds, strict=True):
        mask = int(d["reports"], 16)
        bits = a["reports"]

        def parity(indices):
            return sum(int(bits[i]) for i in indices) & 1

        fired = [i for i, m in enumerate(data["detectors"]) if parity(m[1:])]
        if (a["stop"] != d["t"] or a["start"] % 128 or a["stop"] != a["start"] + 128
                or any(a[k] != trial[k] for k in ("request", "attempt", "start", "stop", "accepted"))
                or any(a[k] != d[k] for k in ("request", "attempt"))
                or bits != f"{mask:0304b}"[::-1] or bool(fired) == a["accepted"]
                or a["accepted"] != bool(d["value"]) or fired != a["fired"]
                or int(trial["detectors"], 16) != sum(1 << j for j in fired)
                or a["frame"] != (parity(data["x"]) | parity(data["z"]) << 1)):
            raise ValueError("cultivation outcome disagrees with the physical record")
        if a["accepted"]:
            shot = cuts.pop(a["stop"])
            centers = [_center(data["taps"][i][1]) for i in data["face"]]
            face = {centers[j] for j, i in enumerate(data["face"]) if bits[i] == "1"}
            diff = face ^ set(map(tuple, shot["raw_checks"]))
            if (face != set(map(tuple, shot["correct_checks"]))
                    or a["frame"] != (shot["correct_x"] | shot["correct_z"] << 1)
                    or sorted(centers.index(q) for q in diff) != a["residual"]):
                raise ValueError("wrong outgoing F0 face")
    if cuts:
        raise ValueError("unexpected F0 birth")


def validate(r):
    """Bind the gallery to the wire, RTL stage clock and actual cut locations."""
    import base64
    import gzip
    from .walk_lake_flyby_gates import apertures
    from .walk_lake_gallery import fixed_programs, pack_fixed

    name = r["id"]
    seed, strike, _ = CASES[name]
    ops = fixed_programs()[name]
    wire = pack_fixed(ops)
    if (r["example"] != "fixed-y-" + name or r["seed"] != seed or r["seed_strikes"] != [strike]
            or r["binary"] != wire.hex() or r["wire"] != wire.hex()
            or r["data_phase"] != 5 or r["receiver"] != "D4" or r["d"] != 7):
        raise ValueError("wrong B program or alignment")
    offset = 2
    for i, (packet, op) in enumerate(zip(r["requests"], ops, strict=True)):
        if (packet["hex"] != op.to_bytes().hex() or packet["index"] != i
                or packet["offset"] != offset or packet["kind"] != type(op).__name__):
            raise ValueError("instruction disagrees with B program")
        offset += len(op.to_bytes())
    p = r["pipeline"]
    bases = [[d["t"], d["request"] - 2, d["value"]]
             for d in r["decisions"] if d["kind"] == "BASIS"]
    retirements = [[c["stop"], c["index"] - (3 if c["kind"] == "When" else 0),
                    c["mid"], c["frame"], c["known"]]
                   for c in r["requests"] if c["kind"] in ("Clifford", "When")]
    if bases != p["bases"] or retirements != p["retirements"]:
        raise ValueError("basis or output frame disagrees with RTL")
    if (r["terminal"] != 14224 or p["rows"] != r["terminal"] or not r["released"]
            or r["rejected"] or r["residual"] or r["exhausted"]
            or r["score"]["max_entry_error"] > 1e-10 or p["aborted"]
            or len(r["physical"]) != r["faults"] or p["attempts"] != len(r["attempts"])):
        raise ValueError("incomplete B recording")
    end = 0
    for s in p["stages"]:
        if s["start"] != end or s["stop"] <= end:
            raise ValueError("discontinuous RTL stage clock")
        end = s["stop"]
    if end != r["terminal"]:
        raise ValueError("missing final stage")

    ports = r["flyby"]["apertures"]
    hops = []
    for observed, actual, delivery in zip(ports, apertures(r), r["deliveries"], strict=True):
        if (any(observed[k] != v for k, v in actual.items())
                or observed["request"] != delivery["request"]
                or observed["wait"] != delivery["wait"]
                or observed["wait"] != actual["join"] - actual["birth"] - 328):
            raise ValueError("incorrect two-strip handoff")
        for n in range(actual["split"], actual["guard"], 16):
            step = (n - actual["join"]) // 16
            for side, (base, length) in enumerate(((8, 8), (16, 9))):
                hops.append([n, side, base + (step - 1) % length, base + step % length])
    if [hop[:4] for hop in r["flyby"]["hops"]] != hops:
        raise ValueError("missing physical bank transfer")
    visits = [(s, 0) for s in r["sources"] if s["kind"] == "Y"]
    visits += [(s, 1) for s in r["readers"]]
    visits.sort(key=lambda pair: pair[0]["t"])
    for (s, read), cut, result in zip(visits, p["y_cuts"], p["y_results"], strict=True):
        slot = r["life"][s["i"]]["slot"]
        if ((s["t"] + 16 * (int(slot[1]) + r["data_phase"])) % 144 != 112
                or cut != [s["t"], read] or result != [s["t"] + 16 * read, read]):
            raise ValueError("Y instrument outside its fixed panel or cut")

    buffered = [n for s in r["readers"] for n in range(s["t"], s["t"] + s["rounds"])]
    if ([n for n, _ in p["decoder_lag"]] != buffered
            or any(lag <= 0 for _, lag in p["decoder_lag"])):
        raise ValueError("wrong MY sample dispatch times")
    hits, snapshots = 0, [0] * 4
    for payload in r["chunks"].values():
        for _, edges, states, _ in json.loads(gzip.decompress(base64.b64decode(payload, validate=True))):
            hits += sum(k == 0 and kind == "in" for k, _, kind, *_ in edges)
            for k, _, plane in states:
                snapshots[k] += len({address >> 15 for address in plane[::3]})
    if (hits != p["checked_hits"] or hits != r["hits"] or snapshots != p["snapshots"]
            or snapshots != r["rtl"]["snapshots"]):
        raise ValueError("sparse decoder trace disagrees with hardware")
    _validate_trials(r)


def recordings(path=SAVED):
    runs = json.loads(Path(path).read_text())
    if [r["id"] for r in runs] != list(CASES):
        raise ValueError("incomplete B profile gallery")
    for r in runs:
        validate(r)
    return runs


def record(output=SAVED):
    """Regenerate both traces with the same hardware build."""
    from tempfile import TemporaryDirectory
    from .walk_lake_pipeline_rtl import build

    runs = []
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        program = build(folder)
        for name in CASES:
            r = capture(name, folder, program)
            _service(r, folder)
            r = json.loads(json.dumps(_program(r), default=int, allow_nan=False))
            validate(r)
            runs.append(r)
    Path(output).write_text(serialize(runs) + "\n")
    return runs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true", help="regenerate the two checked traces")
    args = parser.parse_args()
    for run in record() if args.record else recordings():
        print(run["id"], run["terminal"], run["hits"], run["pipeline"]["snapshots"])
