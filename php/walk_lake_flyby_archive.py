"""Record and replay the direct programs' forward-only physical gate bus.

Generate after collecting the RTL gallery with
python -m php.walk_lake_flyby_archive --build build/forward.
Only recording needs simulation tools. Browser tables use the same layout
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
DIRECT = ("dirRaw", "dirRetry")
WIDTH = tuple(n for n in LENGTHS for _ in range(2))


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
        or len(panels) % sites or max(panels) > 23
        or max(rows) >= data["distinct"] or max(index) >= len(panels) // sites
        or len(run["physical"]) != run["faults"]
    ):
        raise ValueError(f"invalid forward gate tables for {run['id']}")

    def command(t, layer, r, x, y):
        col, x = divmod(x % (WIDTH[r] * pitch), pitch)
        frame = rows[r * terminal + t]
        block = index[(6 * frame + layer) * max(WIDTH) + col]
        return panels[block * sites + y * (pitch // 2) + x // 2]

    def word(t, i, layer, x, y):
        r, home = panel(run["life"][i]["slot"], LENGTHS)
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


def attach(runs, path=SAVED):
    """Attach only the checked direct recordings. No simulator imports."""
    selected = [r for r in runs if r["id"] in DIRECT]
    if not selected:
        return
    saved = json.loads(path.read_text())
    for run in selected:
        data = saved[run["id"]]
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
                req = Request(k, *masks, *edges, station)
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
    sites = pitch * pitch // 2
    size = 5 * sites // 8
    checked = verify(log, run, d, terminal, full=False)
    table, trace = _collect(log, run, pitch)
    print(run["id"], len(table), "RTL inputs", flush=True)
    captured = {}

    def save(req, word):
        captured[req.t] = word.to_bytes(6 * sum(WIDTH) * size, "little")

    checked["representatives"] = check(d, LENGTHS, table, capture=save)
    # Preserve the emitted bytes. Only complete panels change address.
    # Check every distinct physical arrangement with the circuit sampler.
    refs = {}
    frames = {}
    blocks = {bytes(size): 0}
    rows = [[] for _ in WIDTH]
    index = []
    for t, key in enumerate(trace):
        req = table[key][1]
        advance = (t - req.t) // pitch
        state = (key, *(advance % w for w in LENGTHS))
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


def record_all(build, output=SAVED):
    """Generate both direct archives after the main RTL recorder finishes."""
    archive = {}
    for key in DIRECT:
        run = json.loads((build / f"{key}.json").read_text())
        archive[key] = record(run, build / f"{key}.log")
        print(key, archive[key]["checked"], flush=True)
    output.write_text(json.dumps(archive, separators=(",", ":")) + "\n")
    return archive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, default=ROOT / "build" / "forward")
    parser.add_argument("--output", type=Path, default=SAVED)
    args = parser.parse_args()
    record_all(args.build, args.output)


if __name__ == "__main__":
    main()
