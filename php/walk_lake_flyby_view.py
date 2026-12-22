"""Record the forward two-panel device, with no simulator dependency at replay."""
import argparse
import base64
import gzip
import json
import struct
from functools import partial

from .walk_lake_view import CHUNK, ROOT, Tape, address, index_decoder, processor, serialize
from .walk_lake_gallery import CULTIVATION, FORWARD_GALLERY, compile_examples
from .walk_lake_labels import labels

# Preserve the original gallery clock and use fast for the two station jobs.
RECORDING_TIMING = "standard"
BUILD = ROOT / "build" / "forward"
ARCHIVE = ROOT / "docs" / "walk-lake-flyby.json"
CASES = {name: program for name, program, _ in FORWARD_GALLERY}
CULTIVATED = {name: title for name, _, title in CULTIVATION}
CULTIVATION_ARCHIVE = ARCHIVE.with_name("walk-lake-cultivation-view.json")
SEEDS = dict(dirRaw=29, dirRetry=1, auto01=1, reuse=3, retry=7, cult=1023, cultRetry=1)
BURST = 203593
WINDOW = dict(start=201376, stop=201720, p=6e-4, seed=3)


def stimulus(name, ch):
    if name == "burst":
        from .walk_lake_showcase import SITES
        for site in SITES:
            ch.add_idle_fault(BURST, "W5", site, "X")
    elif name in ("carry", "busy"):
        from .walk_lake_rect import Sampler, _plan
        ordinary = ch.sampler
        extra = Sampler(7, WINDOW["p"], seed=WINDOW["seed"])

        class Window:
            def batch(self, t, n, shape, **opts):
                events = ordinary.batch(t, n, shape, **opts)
                if name == "busy" and t + n > WINDOW["start"] and t < WINDOW["stop"]:
                    if not WINDOW["start"] <= t < t + n <= WINDOW["stop"]:
                        raise ValueError("partial stress interval")
                    # Advance the normal stream to preserve all subsequent draws.
                    for _ in events:
                        pass
                    yield from extra.batch(t, n, shape, **opts)
                    return
                yield from events
                if name == "carry" and opts["join"] and n == 16:
                    for offset in (0, 7):
                        plan = _plan(7, shape, offset % 2, None, None, offset == 0, False)
                        yield t + offset, plan.fault((0, "RX", ((4, 14),)), "Z")
        ch.sampler = Window()


def collect(name, exe):
    from .walk_lake_rtl import RTLRun
    from .walk_lake_auto_view import _Capture, _pack, _station
    from .walk_lake_auto_t import experiment, _experiment
    from .walk_lake_parity_view import _pack as direct
    from .walk_lake_program import compile_parity_t
    from .walk_lake_stations import costs

    program = CASES[name]
    seed = SEEDS.get(name, 4)
    retry = name == "retry"
    timing = "fast" if name in CULTIVATED else RECORDING_TIMING
    service = BUILD / (name + ".service")
    rows = []
    sim = None

    class Replay(_Capture, RTLRun):
        pass

    class Single(Replay):
        block = RTLRun.block

    def make(tape, **options):
        nonlocal sim
        cls = Single if program == "handoff" else Replay
        sim = cls(trace=tape, protected=True, flyby=True, timing=timing, executable=exe,
                  service_log=service, gate_log=BUILD / (name + ".log"),
                  upset=retry, **options)

        def observe(t, i, contact, fault):
            rows.append((t, i, fault.layer, fault.op, fault.sites, fault.pauli))

        sim.ch.fault_tap = observe
        stimulus(name, sim.ch)
        return sim

    if program == "handoff":
        def handoff(tape, *, run_cls):
            return make(tape, seed=seed, p=3e-5, strike=retry)
        r = processor(retry, make=handoff)
    else:
        tape = Tape()
        capture = partial(make, tape)
        if program.startswith("direct"):
            raw = program == "direct-raw"
            supply = "cultivated" if name in CULTIVATED else "raw" if raw else "distilled"
            report, sim = _experiment(compile_parity_t(supply=supply, direct=True), seed=seed,
                p=3e-5 if name == "cult" else 2e-6, echo=False,
                strikes=(0,) if name in ("dirRetry", "cultRetry") else (),
                run_cls=capture, meter_bits=4)
            report.update(circuit="parity", raw=raw, direct=True, inverse=False)
            r = direct(tape, sim, report)
        else:
            report, sim = experiment(seed=seed, p=2e-6, echo=program == "reuse", run_cls=capture)
            r = _pack(tape, sim, report)
    r.update(id=name, example=program, binary=compile_examples()[program].hex(),
             physical=sorted(rows, key=lambda a:(a[0], a[2], a[1])))
    if name in CULTIVATED:
        from .walk_lake_cultivation_view import station_trace
        r.update(supply="cultivated", timing=timing,
                 cultivation=station_trace(sim, strike=name == "cultRetry"))
        # JavaScript cannot represent a 269-bit detector mask exactly.
        # Keep all the bits in hex and use a one-bit reject in CHECK fields.
        r["attempts"] = [dict(a, detectors=f"{a['syndrome']:068x}",
                              syndrome=int(not a["accepted"])) for a in sim.attempts]
        r["checks"] = [a["syndrome"] for a in r["attempts"]]
    path = BUILD / (name + ".json")
    new = costs(service, {**sim.rtl, "ticks":sim.ch.t}, True)
    r["station"] = _station(sim, r, [0]*len(new), new)
    path.write_text(serialize(r))
    print(name, r["ticks"], r["hits"], r["rtl"]["pins"], flush=True)


def _pin_events(r):
    packed = r["station"]["inputs"]["events"]
    return struct.iter_unpack("<IH", gzip.decompress(base64.b64decode(packed, validate=True)))


def _panel(checks):
    # The F0 cut always lands at its home, one or two whole laps from reset.
    return {8*(x//2) + y//2 for x, y in checks}


def _connected(r):
    """The service log is downstream of the measured F0 face correction."""
    pins = _pin_events(r)
    if r["id"] not in CULTIVATED:
        yield from pins
        return
    shot, = r["sources"]
    cut = shot["t"]
    mask = _panel(shot["correct_checks"])
    for t, i in pins:
        if t == cut:
            mask.symmetric_difference_update({i})
        else:
            if t > cut and mask:
                yield from ((cut, bit) for bit in sorted(mask))
                mask.clear()
            yield t, i
    yield from ((cut, bit) for bit in sorted(mask))


def verify_trace(r):
    """Bind the compressed gate and service logs to this particular shot."""
    from .walk_lake_emission import verify
    from .walk_lake_flyby_gates import apertures

    name = r["id"]
    path = BUILD / (name + ".log")
    desc = verify(path, r, 7, r["terminal"], full=False)
    ports = apertures(r)
    for a in ports:
        # Reset and the local join plus its guard precede alignment.
        a["wait"] = a["join"] - (a["birth"] + 3*328)
    with path.open() as log:
        for line in log:
            fields = line.split()
            t, n = map(int, fields[:2])
            pos = (t % 128) | ((t % 144) << 16)
            active = any(a["join"] <= t < a["split"] for a in ports)
            if (len(fields) != 17 or int(fields[15], 16) != pos or
                    int(fields[16]) != active or t % 16 + n > 16):
                raise ValueError(f"invalid lab position at {t}")
    pins = _connected(r)
    hops, residents = [], []
    with (BUILD / (name + ".service")).open() as log:
        for line in log:
            if line.startswith("hop "):
                hops.append(list(map(int, line.split()[1:])))
            elif line.startswith("resident "):
                residents.append(list(map(int, line.split()[1:])))
            elif line.startswith("pins "):
                _, t, raw, mapped = line.split()
                bits = int(raw, 16)
                if bits.bit_count() != int(mapped, 16).bit_count():
                    raise ValueError("lost or aliased input in physical router")
                while bits:
                    i = (bits & -bits).bit_length() - 1
                    if next(pins, None) != (int(t), i):
                        raise ValueError(f"physical stimulus mismatch at {t}")
                    bits &= bits - 1
    if next(pins, None) is not None:
        raise ValueError("truncated physical stimulus")
    return dict(lengths=[8, 8, 9, 9], apertures=ports, descriptors=desc,
                hops=hops, residents=residents)


def validate(r):
    """Reconstruct every physical transfer from the public schedule."""
    name, f = r["id"], r["flyby"]
    wire = compile_examples()[CASES[name]].hex()
    if (r["binary"] != wire or r.get("wire", wire) != wire or
            r["seed"] != SEEDS.get(name, 4) or r["example"] != CASES[name]):
        raise ValueError(f"compiler disagrees with {name}")
    if (r["d"] != 7 or not r["released"] or r["rejected"] or
            r.get("residual", 0) != (144 if name == "busy" else 0) or
            r.get("score", {}).get("max_entry_error", 0) > 1e-10 or
            ("readout" in r and r["readout"]["value"] != r["expected"])):
        raise ValueError(f"unexpected logical outcome for {name}")
    pins, station = r["rtl"]["pins"], r["station"]
    checks = [a["syndrome"] for a in r["attempts"]]
    expected = {"dirRaw": [], "reuse": [0, 0], "dirRetry": [3, 0], "cultRetry": [1, 0],
                "auto01": [3, 0], "retry": [3, 0]}.get(name, [0])
    if (checks != expected or checks != station["summary"]["checks"] or
            r["rtl"]["control"]["isolated"] != (2 if name == "retry" else 0) or
            r["rtl"]["control"]["lost"]):
        raise ValueError(f"wrong controller or factory result for {name}")
    if (r["hits"] != pins["checked_hits"] or
            station["inputs"]["counts"] != [pins["contraction_bits"], pins["expansion_bits"]] or
            station["summary"]["spatial"] != r["rtl"]["spatial"] or
            r["faults"] != len(r["physical"]) or
            f["lengths"] != [8, 8, 9, 9] or f["descriptors"]["rows"] != r["terminal"] or
            f["descriptors"]["joins"] != len(r["contacts"])):
        raise ValueError(f"incomplete replay for {name}")
    steps, links, ports = [], [], f["apertures"]
    actual = [(a["start"], a["stop"], [a["a"], a["b"]]) for a in r["contacts"]
              if [r["life"][a[s]]["slot"] for s in ("a", "b")] == ["W5", "D5"]]
    if len(ports) != checks.count(0) or actual != [(p["join"], p["split"], p["ids"]) for p in ports]:
        raise ValueError("missing Bell contact")
    # The initial homes W[6], D[5] give pitch 58 mod 72. Local
    # preparation, join and guard each consume one full slot.
    pitch, guard = 2*(r["d"]+1), 2*(sum(r["timers"])+1)
    for p in ports:
        j, s = p["join"], p["split"]
        if (j % (72*pitch) != 58*pitch or s != j+pitch or p["guard"] != s+guard or
                p["birth"] + 3*guard + p["wait"] != j or not 0 <= p["wait"] < 72*pitch):
            raise ValueError("wrong aperture timing")
        links.extend(range(j, s))
        for n in range(s, p["guard"], pitch):
            for side, (base, length) in enumerate(((8, 8), (16, 9))):
                col = (n-j)//pitch
                steps.append([n, side, base+(col-1)%length, base+col%length])
    if [a[:4] for a in f["hops"]] != steps:
        raise ValueError("wrong decoder bank transfer")
    gates = f["gates"]["links"]
    if (sorted(a[0] for a in gates) != links or any(
            list(map(len, rows)) != counts or counts != [0, 3+tick%2, 3, 7]
            for tick, counts, rows in gates)):
        raise ValueError("wrong Bell gate trace")
    if ports and len({e for _, _, rows in gates for row in rows for e in row}) != 28:
        raise ValueError("wrong physical link count")
    for n, w, d, v, age in f["residents"]:
        if not (any(n == p["split"]+7 for p in ports)
                and (w, d) == (9, 17) and 0 <= v < 4 and 7 <= age < 12):
            raise ValueError("incorrect resident commit")
    if name == "carry":
        _check_witness(r)
    if name in CULTIVATED:
        from .walk_lake_cultivation_view import validate_station
        if (r["timing"] != "fast" or r["supply"] != "cultivated" or
                r["terminal"] != 9184 or r["checks"] != checks or
                r["seed_strikes"] != ([0] if name == "cultRetry" else []) or
                r["p"] != (3e-5 if name == "cult" else 2e-6)):
            raise ValueError("wrong cultivation shot")
        validate_station(r)
        _check_cut(r)


def _check_cut(r):
    """Tie the accepted station face to the F0 pins and first decoder row."""
    shot, = r["sources"]
    i, cut = shot["i"], shot["t"]
    attempts = r["attempts"]
    issued = [(s["block"], s["start"], s["stop"], s["attempt"])
              for s in r["steps"] if s["left"] == "CULTIVATE"]
    port = r["steps"][len(attempts)]
    if (r["life"][i]["slot"] != "F0" or r["life"][i]["birth"] != cut or
            port["left"] != "PORT" or port["start"] != cut or
            issued != [(47, a["start"], a["stop"], j) for j, a in enumerate(attempts)]):
        raise ValueError("wrong station or F0 issue time")

    physical = {pin for t, pin in _pin_events(r) if t == cut and pin < 64}
    if physical != _panel(shot["raw_checks"]):
        raise ValueError("wrong physical F0 contraction pins")
    # Convert the connected F0 inputs to the two checkerboard sectors
    # independently of the simulation packages.
    expected = []
    for bit in physical ^ _panel(shot["correct_checks"]):
        x, y = divmod(bit, 8)
        sector = (x + y) % 2
        u, v = (y, x) if sector else (x, y)
        expected.append(address((i, sector, u, v // 2)))
    blob = base64.b64decode(r["chunks"][str(cut // CHUNK)], validate=True)
    hits = [e[4] for t, edges, _, _ in json.loads(gzip.decompress(blob))
            if t == cut for e in edges if e[:3] == [0, 0, "in"] and e[4] >> 16 == i]
    if sorted(hits) != sorted(expected):
        raise ValueError("F0 cut differs from decoder input")


def _check_witness(r):
    """Match the L1 observation with the circuit stimulus and dated trace."""
    f = r["flyby"]
    (port,) = f["apertures"]
    j, s, w = port["join"], port["split"], port["ids"][0]
    for t in (j, j+7):
        if [t, w, 0, "RX", [[4, 14]], "Z"] not in r["physical"]:
            raise ValueError("missing directed W5 reset")
    if not (len(f["residents"]) == 1 and f["hops"][0][4] & 2):
        raise ValueError("missing live L1 transfer")
    n, bank, other, v, age = f["residents"][0]
    if [bank, other] != [row[3] for row in f["hops"][:2]]:
        raise ValueError("stale bank on L1 charge")
    # Packed site address for the X-check sector on the facing W5 wall.
    site = (w << 16) | (1 << 15) | (r["d"] << 7) | v
    trace = {}
    for k in range(j // CHUNK, n // CHUNK + 1):
        blob = base64.b64decode(r["chunks"][str(k)], validate=True)
        for tick, edges, _, _ in json.loads(gzip.decompress(blob)):
            if j <= tick <= n:
                trace[tick] = edges
    if not any(e[:4] == [0, 0, "up", site] for e in trace.get(s-1, [])):
        raise ValueError("missing promotion before the split")
    if [1, 0, "exit", site, -1, age, "m·W5 + Z·D5"] not in trace.get(n, []):
        raise ValueError("resident commit does not match the displayed decoder exit")


def decorate(r, f, gates):
    from .walk_lake_view import decoder_example
    name = r["id"]
    r.update(labels(r))
    r["flyby"] = dict(f, gates=gates)
    index_decoder(r, r["chunks"])
    r["station"]["summary"]["checks"] = [a["syndrome"] for a in r["attempts"]]
    if name in CULTIVATED:
        r["title"] = CULTIVATED[name]
    if name == "retry":
        r["station"]["upset"] = r["rtl"]["control"]
    if name == "carry":
        j = f["apertures"][0]["join"]
        r.update(focus=j+7, directed=[[j,"W5","Z"], [j+7,"W5","Z"]],
                 note="Two faulty W5 resets leave a charge on the seam. Follow it into the next bank and watch L1 update the XX sign.")
    elif name == "busy":
        r.update(stress=WINDOW, focus=WINDOW["start"]+161,
                 note="Selected 20× stress interval. The receiver releases with a logical error.")
    elif name == "burst":
        from .walk_lake_showcase import metadata
        r.update(burst=dict(metadata(), t=BURST), focus=BURST+95, note=metadata()["note"])
    elif name == "cult":
        r.update(focus=127, note="The station accepts. Four F0 check changes enter the walking decoder at the cut.")
    elif name == "cultRetry":
        r.update(focus=116, note="The first attempt fails. The station retries one lap later and catches the same Bell window.")
    elif name == "pass":
        r["note"] = "The first batch passes. The two fresh Bell halves meet for one pitch."
    if name in ("dirRaw", "dirRetry", "auto01", "reuse"):
        anchor = {"auto01": (431761, "D4", "Z", 1), "reuse": (250369, "D3", "X", 0)}
        r["path"] = decoder_example(r, anchor=anchor.get(name))
    validate(r)
    return r


def archive(*, cultivation_only=False):
    from .walk_lake_flyby_gates import audit
    runs = [json.loads((BUILD / (name+".json")).read_text())
            for name in CASES if not cultivation_only or name in CULTIVATED]
    traces = [verify_trace(r) for r in runs]
    report = audit(BUILD, runs)
    for r, f in zip(runs, traces, strict=True):
        decorate(r, f, report["runs"][r["id"]])
    if not cultivation_only:
        ARCHIVE.write_text(serialize([r for r in runs if r["id"] not in CULTIVATED]) + "\n")
    CULTIVATION_ARCHIVE.write_text(serialize([r for r in runs if r["id"] in CULTIVATED]) + "\n")
    print({k: v for k, v in report.items() if k != "runs"})


def recordings():
    from .walk_lake_auto_view import restore_take_supply

    shots = {}
    for source, cultivated in ((ARCHIVE, False), (CULTIVATION_ARCHIVE, True)):
        group = json.loads(source.read_text())
        if [r["id"] for r in group] != [n for n in CASES if (n in CULTIVATED) == cultivated]:
            raise ValueError(f"incomplete forward gallery in {source}")
        shots.update({r["id"]: r for r in group})
    runs = [shots[n] for n in CASES]
    for r in runs:
        restore_take_supply(r)
        validate(r)
    return runs


def record(names=(), jobs=2, *, cultivation_only=False):
    from concurrent.futures import ProcessPoolExecutor
    from .walk_lake_rtl import compile_rtl
    BUILD.mkdir(exist_ok=True, parents=True)
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        for timing in (RECORDING_TIMING, "fast"):
            if cultivation_only and timing != "fast":
                continue
            group = [n for n in names or CASES if (n in CULTIVATED) == (timing == "fast")]
            if group:
                exe = compile_rtl(protected=True, flyby=True, timing=timing, build=BUILD)
                list(pool.map(partial(collect, exe=exe), group))
    if not names:
        archive(cultivation_only=cultivation_only)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--archive", action="store_true", help="check logs and save gallery shots")
    parser.add_argument("--cultivation-only", action="store_true", help="only rebuild the cultivation archive")
    args = parser.parse_args()
    if args.archive:
        archive(cultivation_only=args.cultivation_only)
    else:
        record(args.ids, args.jobs, cultivation_only=args.cultivation_only)
