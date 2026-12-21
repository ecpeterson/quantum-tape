"""Layer-resolved physical gate library for the integrated factory replay.

A site is y * width + ((x_lab - round) % width), including stationary
sources and receiver. Translate the column back by +round for lab view.
Each read tuple is (layer, site, basis). Entry j refers to the little-endian
bit at offset lookup[template][round]["start"] + j in that lap's packed tape.

Each face is (center, basis, clockwise data corners) for the stabilizer
contracted by this round. A nominal center has a freshly prepared data site
on its support, so the drawing describes the check to be measured. No CSS
faces are inferred in the separate mixed-basis Y source.

The mixed-basis source is adapted from Craig Gidney's CC BY 4.0 archive,
https://doi.org/10.5281/zenodo.7487893. See walk_source for the adaptation.
"""

import argparse
import json
from functools import lru_cache
from pathlib import Path

from .walk_circuit import checks, data_sites, step
from .walk_drive import Drive
from .walk_lap import compile_lap
from .walk_meter_rtl import _key
from .walk_program import BODY, DOCK, SLOTS, split_action, start_slots, windows
from .walk_source import source

TEMPLATES = ("INIT", *BODY, "WAIT+Y", "S", "DUMP", "CHECK", "WAIT_OUT", "ACCEPT", "REJECT", "PARK")
ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "build" / "scope" / "chip.json"


@lru_cache(maxsize=12)
def _shape(d, role):
    """One rectangle per join, including the bridge data and seam checks."""
    h = 2 * d + 1 if role == "S" else d
    w = 2 * d + 1 if role == "E" else d
    shape = []
    for (x, y), (basis, support) in checks(h, width=w).items():
        order = ((x - 1, y - 1), (x + 1, y - 1), (x + 1, y + 1), (x - 1, y + 1))
        shape.append(((x, y), basis, [q for q in order if q in support]))
    return shape


def _faces(d, roles, t, site, resets):
    pitch = 2 * d + 2
    width = pitch * SLOTS
    faces, nominal = [], []
    for i, role in enumerate(roles):
        if role in ".WN":  # E or S emits the full rectangle for both slots.
            continue
        row, col = divmod(i, SLOTS)
        # A P at slot 5 is the stationary T growing half a pitch ahead.
        # The parked receiver at slot 0 is stationary at the lab origin.
        phase = (d + 1 if i == DOCK else 0) if role == "P" else t
        x0, y0 = col * pitch + phase, row * pitch + phase % 2

        def lab(q):
            x, y = q
            return (x0 + x) % width, y0 + y

        for q, basis, neighbors in _shape(d, role):
            center = site(lab(q))
            corners = [lab(v) for v in neighbors]
            faces.append([center, basis, list(map(site, corners))])
            if any(v in resets for v in corners):
                nominal.append(center)
    return faces, nominal


def _receiver(d):
    """Only the noisy stationary comparisons. The scoring probe is private."""
    g = step(d, stationary=True)
    ports = sorted(checks(d))
    width = (2 * d + 2) * SLOTS
    for t in range(d):

        def site(q):
            return q[1] * width + (q[0] - t) % width

        layers = [{} for _ in range(6)]
        for q, b in sorted(g.reset.items()):
            layers[0].setdefault("RX" if b == "X" else "R", []).append(site(q))
        for k, pairs in enumerate(g.cx, 1):
            layers[k]["CX"] = [site(q) for pair in pairs for q in pair]
        # The receiver packs the measured signs in port order, not the
        # grouped M / MX gate order of the lap compiler.
        read = []
        for q in ports:
            b = g.measure[q]
            layers[5].setdefault("MX" if b == "X" else "M", []).append(site(q))
            read.append([5, site(q), b])
        role = "P" + "." * (2 * SLOTS - 1)
        faces, nominal = _faces(d, role, t, site, g.reset)
        yield dict(
            role=role,
            faces=faces,
            nominal=nominal,
            prep={},
            retire={},
            source=[],
            sourceLayers=[[] for _ in range(6)],
            active=sorted(map(site, data_sites(d) | set(g.reset))),
            live=sorted(map(site, data_sites(d))),
            layers=layers,
            read=read,
        )


def _layers(lines, site):
    """Keep the circuit's measurement order even across interleaved Y gates."""
    layers = []
    read = []
    for line in lines:
        if line == "TICK":
            layers.append({})
            continue
        op, *wires = line.split()
        sites = [site(int(q)) for q in wires]
        layers[-1].setdefault(op, []).extend(sites)
        if op in ("M", "MX"):
            read.extend([len(layers) - 1, v, "X" if op == "MX" else "Z"] for v in sites)
    if len(layers) != 6:
        raise ValueError("expected six elementary layers")
    return layers, read


def _station(live, schedule, t, width, pitch, site):
    """Apply the fixed station resets and reads inside this comparison."""
    occupied = []
    for k in range(6):
        if schedule is None or t < width - pitch:
            occupied.append([])
            continue
        layer = schedule[6 * (t - width + pitch) + k]
        for op, (x, y), *_ in layer:
            if op == "R":
                live.add((DOCK * pitch + x, y))
        occupied.append(sorted(map(site, live)))
        for op, (x, y), *_ in layer:
            if op == "M":
                live.remove((DOCK * pitch + x, y))
    return occupied


def _physical(d, template):
    if template == "PARK":
        yield from _receiver(d)
        return
    route = split_action(template)[1]
    key = (template, False, "") if route else _key(template)
    action, launch, wait_for = key
    code = compile_lap(d, *key)
    drive = Drive(d, SLOTS, live=start_slots(action, wait_for))
    width, pitch = drive.width, drive.pitch
    positions = {wire: pos for pos, wire in drive.ids.items()}
    schedule = source(d).layers if launch else None
    # Parse the actual emitted RT, not the shadow circuit's RX.
    lines = code.exact.splitlines()
    starts = [j for j, line in enumerate(lines) if line == "TICK"][::6] + [len(lines)]
    if len(starts) != width + 1:
        raise ValueError("bad physical lap length")

    source_live = set()
    count = 0
    for window in windows(d, action):
        length = window.rounds or d
        prep = {window.park: "T"} if window.park is not None else window.prep
        for j, frame in enumerate(drive.run(window)):
            t = frame.t

            def site(q):
                return q[1] * width + (q[0] - t) % width

            layers, read = _layers(lines[starts[t] : starts[t + 1]], lambda i: site(positions[i]))
            count += len(read)
            station = _station(source_live, schedule, t, width, pitch, site)
            fixed_sites = sorted({v for row in station for v in row})
            active = sorted(map(site, frame.active))
            if set(fixed_sites).intersection(active):
                raise ValueError("Y station overlaps walking gates")
            faces, nominal = _faces(d, frame.roles, t, site, frame.step.reset)
            yield dict(
                role=frame.roles,
                faces=faces,
                nominal=nominal,
                prep=prep if not j else {},
                retire=window.read if j + 1 == length else {},
                active=sorted(active + fixed_sites),
                live=sorted(map(site, frame.live | source_live)),
                layers=layers,
                read=read,
                source=fixed_sites,
                sourceLayers=station,
            )
    if count != code.circuit.num_measurements or drive.physical | source_live != code.output:
        raise ValueError("physical lap mismatch")


def build(d=7, templates=TEMPLATES):
    pitch = 2 * d + 2
    lookup, kernels, indices = {}, [], {}
    for name in templates:
        rounds = []
        start = 0
        for k in _physical(d, name):
            packed = json.dumps(k, separators=(",", ":"))
            if packed not in indices:
                indices[packed] = len(kernels)
                kernels.append(k)
            n = len(k["read"])
            rounds.append(dict(k=indices[packed], start=start, n=n))
            start += n
        lookup[name] = rounds
    return dict(
        d=d, width=SLOTS * pitch, height=2 * pitch, pitch=pitch, lookup=lookup, kernels=kernels
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-d", type=int, default=7, choices=[3, 5, 7])
    parser.add_argument("--out", type=Path, default=DEST)
    args = parser.parse_args()
    library = build(args.d)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(library, separators=(",", ":")))
    print(args.out, len(library["kernels"]), "kernels", args.out.stat().st_size, "bytes")
