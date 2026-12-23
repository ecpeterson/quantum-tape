"""Record and replay the direct programs' forward-only physical gate bus.

Generate after collecting the RTL gallery with
python -m php.walk_lake_flyby_archive --build build/forward.
Pass --cultivation for the two single-request A shots or --pipeline for
the two B jobs. --verify-full replays the cultivated A programs with the
uncompressed combined RTL output.
Only recording and full verification need simulation tools. Browser tables use the same layout
as walk_lake_strip_gates. Each row addresses an entire six-layer strip
frame padded on the right to the longest strip.
"""

import argparse
import base64
import gzip
import json
import struct
from dataclasses import replace
from pathlib import Path

from .walk_lake_aperture import LENGTHS
from .walk_lake_flyby_gates import PORT, Request, apertures, check, expected
from .walk_lake_strip_gates import TABLES, identity, unpack
from .walk_lake_strip_grid import _virtual
from .walk_lake_turnout import panel

ROOT = Path(__file__).resolve().parents[1]
SAVED = ROOT / "docs" / "walk-lake-flyby-gates.json"
CULTIVATION = ROOT / "docs" / "walk-lake-cultivation-gates.json"
DIRECT = ("dirRaw", "dirRetry")
CULTIVATED = ("cult", "cultRetry")
PIPELINE = ROOT / "docs" / "walk-lake-pipeline-gates.json"
WIDTH = tuple(n for n in LENGTHS for _ in range(2))


def _station(run):
    """Decode the local F7,F0 output in RTL site order, one byte per gate."""
    if "cultivation" not in run:
        return ()
    c = run["cultivation"]
    gates = [bytes(int(code, 36) for code in row) for row in c["gates"]]
    if (len(gates) != 77 or any(len(row) != 256 or max(row) > 25 for row in gates)
            or [(a["start"], a["stop"], a["accepted"]) for a in c["attempts"]]
            != [(a["start"], a["stop"], a["accepted"]) for a in run["attempts"]]
            or any(a["start"] % 128 or a["stop"] != a["start"] + 128 for a in c["attempts"])
            or [s["t"] for s in run["sources"] if s["kind"] == "accepted"]
            != [a["stop"] for a in c["attempts"] if a["accepted"]]):
        raise ValueError("invalid cultivation gate trace")
    return gates


def _reserved(run):
    # After a herald, F0 walks with the accepted state. A later reservation
    # starts a new station job, possibly during a read on the other strip.
    return {t for a in run.get("cultivation", {}).get("attempts", ())
            for t in range(a["start"], a["stop"])}


def check_faults(run, data):
    """Recompute absolute gate coordinates for every sampled operand."""
    rows, index, panels = unpack(data)
    pitch = 2 * run["d"] + 2
    sites = pitch * pitch // 2
    terminal = run["terminal"]
    if (
        tuple(data["lengths"]) != WIDTH or data["timers"] != run["timers"]
        or data["checked"]["rows"] != terminal or len(rows) != 4 * terminal
        or len(index) != 6 * max(WIDTH) * data["distinct"]
        or len(panels) % sites or max(panels) > (25 if "cultivation" in run else 23)
        or max(rows) >= data["distinct"] or max(index) >= len(panels) // sites
        or len(run["physical"]) != run["faults"]
    ):
        raise ValueError(f"invalid forward gate tables for {run['id']}")

    if gates := _station(run):
        # Check every site against the independent station trace, including
        # the empty interval of each retry. These panels have fixed addresses.
        blank = bytes(256)
        for t in _reserved(run):
            for k in range(6):
                base = (rows[t]*6 + k)*max(WIDTH)
                a, b = (sites * index[base + panel_id] for panel_id in (7, 0))
                layer = 6*(t % 128) + k - 691
                if panels[a:a+sites] + panels[b:b+sites] != (gates[layer] if layer >= 0 else blank):
                    raise ValueError(f"station command mismatch at {t}, layer {k}")

    def command(t, layer, r, x, y):
        col, x = divmod(x % (WIDTH[r] * pitch), pitch)
        frame = rows[r * terminal + t]
        block = index[(6 * frame + layer) * max(WIDTH) + col]
        return panels[block * sites + y * (pitch // 2) + x // 2]

    def word(t, i, layer, x, y):
        r, home = panel(run["life"][i]["slot"], LENGTHS)
        if r >= 2:
            home += run.get("data_phase", 0)
        # Use the upper patch's lab origin on *both* sides of a joint.
        # At the forward port W5 and D5 coincide for exactly one pitch.
        origin = (home * pitch + t) % (WIDTH[r] * pitch)
        down, y = divmod(y + t % 2, pitch)
        return command(t, layer, r + down, origin + x, y)

    # The independent port audit also records each active wire by layer.
    # Re-read both ends from the browser tables on and around the pass.
    links = []
    for port in apertures(run):
        for t in range(port["join"] - 1, port["split"] + 1):
            active = port["join"] <= t < port["split"]
            layers = []
            for k in range(1, 5):
                edges = []
                for x in range(1, WIDTH[1] * pitch, 2):
                    w = command(t, k, 1, x, pitch - 1)
                    if w not in (8, 9, 12, 13):
                        continue
                    y = x + (1 if w % 2 else -1)
                    if (not active or max(x, y) >= 2 * pitch or
                            command(t, k, 2, y, 0) != 19 - w):
                        raise ValueError(f"bad physical port at {t}")
                    edges.append(min(x, y))
                layers.append(edges)
            if active:
                links.append([t, list(map(len, layers)), layers])
    if "flyby" in run and links != run["flyby"]["gates"]["links"]:
        raise ValueError("physical gate tables disagree with the recorded handoff")

    for t, i, layer, op, coords, _ in run["physical"]:
        actual = [word(t, i, layer, x, y) for x, y in coords]
        if op == "CX":
            want = [6 + 4*j + 2*(coords[1-j][1] > y) + (coords[1-j][0] > x)
                    for j, (x, y) in enumerate(coords)]
        else:
            want = [{"I": 1, "R": 2, "RX": 3, "M": 4, "MX": 5}[op]]
        if actual != want:
            raise ValueError(f"{run['id']} {t=} {layer=} {op=} wanted {want}, got {actual}")


def attach(runs, path=SAVED, *, cultivation=CULTIVATION):
    """Attach only the checked direct recordings. No simulator imports."""
    saved = {}
    for run in runs:
        if run["id"] not in DIRECT + CULTIVATED:
            continue
        source = cultivation if run["id"] in CULTIVATED else path
        if source not in saved:
            saved[source] = json.loads(source.read_text())
        data = saved[source][run["id"]]
        if identity(run, data) != data.get("identity"):
            raise ValueError(f"stale forward gate stream for {run['id']}")
        check_faults(run, data)
        run["gateBus"] = {"format": "flyby", "lengths": data["lengths"],
                          **{key: data[key] for key in TABLES}}


def _collect(path, run, pitch):
    """Keep one actual input for each distinct co-moving descriptor.

    walk_lake_gate_grid translates all seven-slot lanes uniformly. Undoing
    the common bank rotation in walk_lake_flyby_grid leaves a whole-panel
    rotation on each physical strip. The station offset is relative to the
    same moving origin. No phase, operand or stationary tick is elided.
    """
    table, trace, seen = [], [], {}
    visits = {t for q in apertures(run) for t in range(q["join"], q["split"])}
    with path.open() as stream:
        for line in stream:
            fields = line.split()
            t, n = map(int, fields[:2])
            if len(fields) != 17 or t != len(trace) or not 1 <= n <= pitch - t % pitch:
                raise ValueError(f"malformed gate span at {t}")
            position, contact = (int(v, 16) for v in fields[15:17])
            bank = t // pitch % 7
            masks = tuple(_virtual(int(v, 16), (7 - bank) % 7) for v in fields[2:9])
            edges = tuple(map(int, fields[9:11]))
            code, addr, offset, tick = map(int, fields[11:15])
            station = None
            if code:
                cut = t - tick + (pitch // 2 if code == 1 else pitch if code == 2 else 0)
                slot = 7 * (addr // 7) + (addr - cut // pitch) % 7
                station = (code - 1, slot, cut, tick)
            for k in range(t, t + n):
                if contact != (k in visits) or contact != bool(masks[2] & PORT):
                    raise ValueError(f"port strobe mismatch at {k}")
                observed = (position + (k - t) * 0x10001, bank, k % pitch,
                            *(int(v, 16) for v in fields[2:11]),
                            *((1, code - 1, addr, offset, tick) if code else (0,) * 5))
                req = Request(k, *masks, *edges, station, data_phase=run.get("data_phase", 0))
                if observed != req.descriptor(pitch, LENGTHS):
                    raise ValueError(f"physical inputs disagree at {k}")
                key = (k % pitch, masks, edges, station)
                if key not in seen:
                    seen[key] = len(table)
                    table.append((observed, req))
                trace.append(seen[key])
    if len(trace) != run["terminal"]:
        raise ValueError("incomplete acquisition")
    return table, trace


def record(run, log):
    from .walk_lake_emission import verify

    d, terminal = run["d"], run["terminal"]
    pitch = 2 * (d + 1)
    checked = verify(log, run, d, terminal, full=False)
    table, trace = _collect(log, run, pitch)
    return _pack(run, table, trace, checked)


def _pack(run, table, trace, checked):
    d, terminal = run["d"], run["terminal"]
    pitch = 2 * (d + 1)
    sites = pitch * pitch // 2
    size = 5 * sites // 8
    captured = {}

    def save(req, word):
        captured[req.t] = word.to_bytes(6 * sum(WIDTH) * size, "little")

    checked["representatives"] = check(d, LENGTHS, table, capture=save)
    # Preserve the emitted bytes. Only complete panels change address.
    # Check every distinct physical arrangement with the circuit sampler.
    # During a trial F7 and F0 are stationary in the lab. Never rotate
    # these commands with the otherwise equivalent walking descriptor.
    local = _station(run)
    if local:
        from .walk_lake_cultivator_rtl import compile_station, installed

        words = tuple(sum(op << (5*j) for j, op in enumerate(row)) for row in local)
        if words != compile_station(installed()).gates:
            raise ValueError("station replay differs from installed circuit")
        local = tuple(w.to_bytes(2*size, "little") for w in words)
        reserved = _reserved(run)
        checked["station_layers"] = len(local) * len(run["attempts"])
    refs = {}
    frames = {}
    blocks = {bytes(size): 0}
    rows = [[] for _ in WIDTH]
    index = []
    for t, key in enumerate(trace):
        req = table[key][1]
        advance = (t - req.t) // pitch
        state = (key, *(advance % w for w in LENGTHS))
        if local and t in reserved:
            state += (t % 128,)
        if state not in refs:
            image = captured[req.t]
            pieces = [[] for _ in WIDTH]
            result = bytearray()
            start = 0
            for _ in range(6):
                for r, w in enumerate(WIDTH):
                    stop = start + w * size
                    cut = stop - advance % w * size
                    shifted = image[cut:stop] + image[start:cut]
                    pieces[r].append(shifted)
                    result.extend(shifted)
                    start = stop
            if int.from_bytes(result, "little") != expected(d, LENGTHS, replace(req, t=t)):
                raise ValueError(f"gate word mismatch after physical rotation at {t}")
            if local and t in reserved:
                for k, row in enumerate(pieces[0]):
                    if any(row):
                        raise ValueError(f"occupied factory during cultivation at {t}")
                    layer = 6*(t % 128) + k - 691
                    if layer >= 0:
                        command = local[layer]
                        pieces[0][k] = command[size:] + row[size:-size] + command[:size]
            labels = []
            for r, strip in enumerate(pieces):
                label = tuple(strip)
                if label not in frames:
                    frames[label] = len(frames)
                    for layer in strip:
                        for j in range(0, len(layer), size):
                            block = layer[j:j+size]
                            index.append(blocks.setdefault(block, len(blocks)))
                        index.extend([0] * (max(WIDTH) - WIDTH[r]))
                labels.append(frames[label])
            refs[state] = labels
        for row, label in zip(rows, refs[state], strict=True):
            row.append(label)
    checked.update(placements=len(refs), words=terminal * 6 * sum(WIDTH) * sites)

    def compress(data):
        return base64.b64encode(gzip.compress(data, compresslevel=6, mtime=0)).decode()

    codes = [int.from_bytes(b, "little") for b in blocks]
    data = dict(
        lengths=list(WIDTH), timers=run["timers"], checked=checked, distinct=len(frames),
        rows=compress(b"".join(struct.pack(f"<{len(r)}H", *r) for r in rows)),
        index=compress(struct.pack(f"<{len(index)}H", *index)),
        panels=compress(bytes((v >> (5*j)) & 31 for v in codes for j in range(sites))),
    )
    check_faults(run, data)
    data["identity"] = identity(run, data)
    return data


def record_pipeline(runs, output=PIPELINE):
    """Expand the checked B descriptors. Keep each Y visit and Bell row
    absolute. Memory templates are identical under whole-panel rotation.
    """
    from .walk_lake_flyby_gates import select

    buses = {}
    for run in runs:
        requests, _ = select(run, LENGTHS, full=True)
        if len(requests) != run["pipeline"]["rows"]:
            raise ValueError("incomplete B command stream")
        pitch = 2 * (run["d"] + 1)
        keys, table, trace = {}, [], []
        for t in range(run["terminal"]):
            q = requests[t]
            key = t if q.xx & PORT or q.appliance else (
                t % pitch, q.live, q.zz, q.xx, q.px, q.pz, q.mx, q.mz, q.opening, q.split)
            if key not in keys:
                keys[key] = len(table)
                table.append((q.descriptor(pitch, LENGTHS), q))
            trace.append(keys[key])
        buses[run["id"]] = _pack(run, table, trace, dict(rows=len(trace)))
    output.write_text(json.dumps(buses, separators=(",", ":")) + "\n")


def attach_pipeline(runs, path=PIPELINE):
    buses = json.loads(path.read_text())
    for run in runs:
        data = buses[run["id"]]
        if identity(run, data) != data["identity"]:
            raise ValueError(f"stale B gate stream for {run['id']}")
        check_faults(run, data)
        run["gateBus"] = {"format": "flyby", "lengths": data["lengths"],
                          **{key: data[key] for key in TABLES}}


def _record_group(build, cases, output):
    archive = {}
    for key in cases:
        run = json.loads((build / f"{key}.json").read_text())
        archive[key] = record(run, build / f"{key}.log")
        print(key, archive[key]["checked"], flush=True)
    output.write_text(json.dumps(archive, separators=(",", ":")) + "\n")
    return archive


def record_all(build, output=SAVED, *, cultivation=CULTIVATION):
    """Record legacy and fast jobs separately after collecting their traces."""
    archive = _record_group(build, DIRECT, output)
    archive.update(_record_group(build, CULTIVATED, cultivation))
    return archive


def compare_full(path, data):
    """Match every archived site to the uncompressed RTL log, including F7/F0."""
    rows, index, panels = unpack(data)
    terminal = len(rows) // 4
    # This reference uses the d=7 address order of the physical bus.
    blocks = [sum(c << (5*i) for i, c in enumerate(panels[a:a+128])).to_bytes(80, "little")
              for a in range(0, len(panels), 128)]
    with path.open() as stream:
        for t, line in zip(range(terminal), stream, strict=True):
            fields = line.split()
            if len(fields) != 18 or int(fields[0]) != t or int(fields[1]) != 1:
                raise ValueError(f"expected one complete gate word at {t}")
            frame = [rows[r*terminal+t] for r in range(4)]
            stored = b"".join(blocks[index[9*(6*frame[r]+k)+j]]
                              for k in range(6) for r, n in enumerate(WIDTH) for j in range(n))
            if int(fields[-1], 16) != int.from_bytes(stored, "little"):
                raise ValueError(f"combined RTL gate mismatch at {t}")
    return terminal * 6 * sum(WIDTH) * 128


def verify_full(build, archive):
    """Repeat each live fast run. Its 300 MB gate log is discarded after comparison."""
    from tempfile import TemporaryDirectory
    from .walk_lake_flyby_view import recordings
    from .walk_lake_rtl import RTLRun, compile_rtl

    build.mkdir(parents=True, exist_ok=True)
    runs = [r for r in recordings() if r["id"] in CULTIVATED]
    attach(runs, cultivation=archive)
    with TemporaryDirectory(dir=build) as tmp:
        path = Path(tmp) / "combined.log"
        exe = compile_rtl(build=tmp, protected=True, flyby=True, timing="fast", gates=True)
        for r in runs:
            sim = RTLRun(executable=exe, protected=True, flyby=True, timing="fast",
                         gate_log=path, p=r["p"], seed=r["seed"], input_label=r["input_label"])
            result = sim.execute_sequence(bytes.fromhex(r["binary"]), strikes=r["seed_strikes"])
            if any(result[k] != r[k] for k in ("released", "residual", "hits", "terminal_tick")):
                raise ValueError("full RTL replay changed trajectory")
            words = compare_full(path, r["gateBus"])
            print(r["id"], words, "combined RTL site commands verified", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, default=ROOT / "build" / "forward")
    parser.add_argument("--output", type=Path, default=SAVED)
    parser.add_argument("--pipeline", action="store_true", help="rebuild only the fixed Y gate tables")
    parser.add_argument("--cultivation", action="store_true", help="rebuild only the fast cultivated jobs")
    parser.add_argument("--cultivation-output", type=Path, default=CULTIVATION)
    parser.add_argument("--verify-full", action="store_true",
                        help="independently replay both fast jobs and compare every saved gate")
    args = parser.parse_args()
    if args.pipeline:
        from .walk_lake_pipeline_view import recordings
        record_pipeline(recordings())
    elif args.verify_full:
        verify_full(args.build, args.cultivation_output)
    elif args.cultivation:
        _record_group(args.build, CULTIVATED, args.cultivation_output)
    else:
        record_all(args.build, args.output, cultivation=args.cultivation_output)


if __name__ == "__main__":
    main()
