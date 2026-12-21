"""Verify the spatial, streaming RTL and export its sweep and occupancy traces."""

import argparse
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .walk_pair_grid import SOURCES, backend, compile_bench
from .walk_pair_grid_image import BUILD, NAMES, ROOT, image
from .walk_pair_issue import verify_pins
from .walk_pair_wiring import DOCS, wiring
from .walk_pair_readouts import stimulus

ARCHIVE = DOCS / "walk-pair-rtl.json"


@lru_cache(maxsize=4)
def simulator(sim, shared=False):
    modules = (
        "pair_window_filter",
        "pair_window_boxes",
        "address_replay",
        "route_controls",
        "dock_tree",
        "pair_control",
        "pair_issue",
        "pair_program",
        "pair_stream",
    )
    files = [f for f in SOURCES if f.stem != "walk_pair_decoder"]
    files.extend(ROOT / "rtl" / f"walk_{m}.sv" for m in modules)
    files.extend(
        ROOT / "rtl" / f"walk_pair_{m}.sv"
        for m in ("stencil", "gates", "compare", "logical", "byproducts", "front")
    )
    files.append(ROOT / "tests/walk_pair_stream_tb.sv")
    return compile_bench(sim, 7, "walk_pair_stream_tb", files, ["SHARED=1"] if shared else [])


def command(path, sim=None, *, shared=False):
    if shared:
        from .walk_pair_micro import image as microcode

        return [*simulator(sim or backend(), True), f"+MICRO={microcode()}", f"+INPUT={path}"]
    return [
        *simulator(sim or backend()),
        f"+GRID_ROM={image(7)}",
        f"+WIRES={wiring()}",
        f"+INPUT={path}",
    ]


def execute(text, *extra, sim=None, shared=False):
    BUILD.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=BUILD) as folder:
        path = Path(folder) / "sensors"
        path.write_text(text)
        result = subprocess.run(
            [*command(path, sim, shared=shared), *extra], capture_output=True, text=True
        )
        if result.returncode:
            raise ValueError(f"stream failed {result.stdout[-460:]} {result.stderr[-400:]}")
        return result.stdout.splitlines()


def fields(value, width, n):
    return [(value >> (width * i)) & ((1 << width) - 1) for i in range(n)]


def gate_lane(values):
    return [*map(int, values[:5]), int(values[5], 16), int(values[6])]


def verify_gates(templates, lanes, end):
    """Verify every round in acquisition order against the physical gate compiler."""
    from .walk_pair_micro import image as microcode

    image = json.loads((microcode() / "manifest.json").read_text())
    programs = image["gates"]["rounds"]
    # A delivered job ends with a double-length computer piece. Exhaustion
    # instead leaves ordinary factory/computer pairs all the way to the end.
    delivered = templates[-1] in ("FIX0", "FIX1")
    tail = len(templates) - (3 if delivered else 0)
    owners = [(i, i + 1) for i in range(0, tail, 2)]
    if delivered:
        owners.extend([(tail, tail + 2), (tail + 1, tail + 2)])
    if len(lanes) != 2 * end or len(owners) * 112 != end:
        raise ValueError("missing physical gate round")
    activity = []
    for t in range(end):
        lap, dt = divmod(t, 112)
        stats = []
        for lane, owner in enumerate(owners[lap]):
            at, port, bundles, gates, reads, fingerprint, clocks = lanes[2 * t + lane]
            code = NAMES.index(templates[owner]) + 1
            offset = dt + 112 * int(delivered and lane == 1 and lap + 1 == len(owners))
            expected = programs[f"{code}/{offset}"]
            fields = [expected[k] for k in ("bundles", "gates", "reads", "fingerprint")]
            if [at, port, bundles, gates, reads, fingerprint] != [t, lane, *fields]:
                raise ValueError(("gate pins disagree", t, lane, templates[owner], offset, fields))
            if clocks < bundles or (lane and clocks != lanes[2 * t][-1]):
                raise ValueError(("gate barrier failed", t))
            stats.extend([gates, reads])
        activity.append([*stats, clocks])
    return dict(
        rounds=activity,
        bytes=image["bytes"],
        stencils=image["stencils"]["stencils"],
        gates=sum(a + c for a, b, c, d, ticks in activity),
        readouts=sum(b + d for a, b, c, d, ticks in activity),
        clocks=sum(ticks for a, b, c, d, ticks in activity),
    )


def verify_logical(row, packets, meters, uses, returned, frame, inverse):
    """Compose the observed flows independently and check each register read."""
    from .walk_factory_theory import signature
    from .walk_pair import cx
    from .walk_pair_instrument import joined

    hw = row["rtl"]
    names = hw["machine"]["templates"]
    if len(packets) != row["laps"] or len(meters) != len(hw["events"]):
        raise ValueError("missing logical readout")
    data = 0
    expected = []
    for lap, (t, factory, computer) in enumerate(packets):
        if t != (lap + 1) * 112 - 1:
            raise ValueError("wrong measurement lap")
        if lap >= row["laps"] - 2:
            continue
        if names[2 * lap + 1] == "CX":
            data = cx(data)
        data ^= computer & 1023
        if lap % 35 != 34:
            continue
        start = lap - 34
        branches = sum(
            int(names[2 * (start + 3 + 2 * k)] in ("S", "S+NARROW")) << k for k in range(15)
        )
        local = [p[1] for p in packets[start:lap]]
        factory_signs = signature(local + [0], branches)
        for k in range(15):
            j = 2 * (k + 1)
            expected.append(
                ((start + j) * 112 + 8, local[j] >> 10 & 1, factory_signs.selector >> k & 1)
            )
        expected.append(((start + 32) * 112 + 6, local[32] >> 10, factory_signs.z >> 1))
    fix = packets[-1][2]
    port = packets[-3][1]
    result = joined(factory_signs, data, port, fix, row["decision"])
    expected.append(((row["laps"] - 2) * 112, fix >> 10 & 1, result.selector ^ 1))
    nominal = 544 if inverse and row["decision"] else 0
    if returned != [[result.output, result.output ^ frame ^ nominal]]:
        raise ValueError(("wrong physical return frame", result.output, returned))
    records = []
    for evt, record, use, ref in zip(hw["events"], meters, uses, expected, strict=True):
        acquired, decided, bare, prior, raw, clocks = record
        if (
            (acquired, bare, raw) != ref
            or bare ^ prior != raw
            or clocks <= 0
            or raw != evt["raw"]
            or decided != evt["t"]
            or acquired >= decided
        ):
            raise ValueError(("logical measurement mismatch", evt["t"], record, ref))
        at, used, owner, dispatch = use
        target = 112 * (decided // 112 + 1)
        if at != decided or used != target or owner != 2 * (target // 112) or dispatch <= 0:
            raise ValueError(("wrong local decision consumer", use))
        records.append(
            dict(
                acquired=acquired,
                bare=bare,
                carry=prior,
                raw=raw,
                heldClocks=clocks,
                use=used,
                dispatchClocks=dispatch,
            )
        )
    return dict(
        meters=records,
        gauge=result.output,
        nominal=nominal,
        physicalFrame=result.output ^ frame ^ nominal,
    )


def validate(row, lines, *, fresh=False):
    """Compare each irreversible output with the independent full-history run."""
    from .walk_pair_host import verify_program

    hw = row["rtl"]
    code_trace = []
    end = row["laps"] * 112
    fix = len(hw["machine"]["templates"]) - 1
    taps = row["ready"]
    observed, forward, winners = {}, {}, []
    pins, beats, templates, sweeps, occupancy = [], [], [], [], []
    lanes, packets, meters, uses, returned = [], [], [], [], []
    final = None

    def word(t, owner, mask):
        if t <= taps and owner == fix and row["decision"] and ((mask ^ (mask >> 4)) & 1):
            mask ^= 544
        return mask << (14 * owner)

    for line in lines:
        if not line or line.startswith("-") or "$finish" in line:
            continue
        tag, *values = line.split()
        if tag == "G":
            lanes.append(gate_lane(values))
        elif tag == "K":
            code_trace.append(list(map(int, values)))
        elif tag == "A":
            packets.append(list(map(int, values)))
        elif tag == "O":
            meters.append(list(map(int, values)))
        elif tag == "U":
            uses.append(list(map(int, values)))
        elif tag == "Y":
            returned.append(list(map(int, values)))
        elif tag == "B":
            beats.append(list(map(int, values)))
        elif tag == "I":
            templates.append(NAMES[int(values[0]) - 1])
        elif tag == "R":
            t, *counts = map(int, values)
            if t != len(occupancy):
                raise ValueError(("missing occupancy", t))
            occupancy.append(counts)
        elif tag == "Q":
            sweeps.append(list(map(int, values)))
        elif tag == "D":
            final = list(map(int, values))
        elif tag == "H":
            t, sector = map(int, values[:2])
            v, packed = [int(x, 16) for x in values[2:]]
            y, x, at = fields(packed, 16, 3)
            if v in observed or at > t or sector != x // 14:
                raise ValueError(("incorrect sector, time or duplicate", line))
            observed[v] = (at, 2 * x, 2 * y)
        elif tag == "E":
            t, sector, kind = map(int, values[:3])
            packed, a, b = [int(x, 16) for x in values[3:]]
            group = tuple(filter(None, fields(packed, 28, 8)))
            if kind == 3:
                (v,) = group
                if v in forward:
                    raise ValueError(("duplicate forwarding", v))
                forward[v] = t
            else:
                bits = word(t, a >> 126, (a >> 112) & 16383) ^ word(t, b >> 126, (b >> 112) & 16383)
                winners.append((group, t, sector, 0, bits, kind, None))
        elif tag == "W":
            t, r = map(int, values[:2])
            key, packed, owners, masks = [int(x, 16) for x in values[2:]]
            y, x, at = fields(key, 16, 3)
            center = (at - r // 2, 2 * x, 2 * (y - r // 2))
            bits = 0
            for owner, m in zip(fields(owners, 8, 4), fields(masks, 14, 4)):
                bits ^= word(t, owner, m)
            group = tuple(filter(None, fields(packed, 28, 8)))
            winners.append((group, t, 4, r, bits, 0, center))
        else:
            pins.append(line)
    expected_reports = len(row["hits"]) if lanes else hw["machine"]["rawReports"]
    if not final or final[:2] != [end, row["pending"]] or final[3] != expected_reports:
        raise ValueError(("incomplete stream", final))
    if len(occupancy) != end + 1 or any(occupancy[-1]) or templates != hw["machine"]["templates"]:
        raise ValueError("incomplete drain or wrong geometry")
    expected = [
        [p["through"] if p["through"] is not None else end, *b]
        for p in hw["passes"]
        for b in p["beats"]
    ]
    if beats != expected:
        raise ValueError(
            ("changed beat", next(((a, b) for a, b in zip(beats, expected) if a != b), None))
        )
    script = verify_program(row, code_trace) if lanes else None
    # A new program has no historical pin transcript. Compare its
    # complete station output directly with the compiled physical windows.
    events = hw["events"] if fresh else deepcopy(hw["events"])
    receipt = verify_pins(row, events, bytes.fromhex(hw["program"]), pins)
    if not fresh and receipt["pins"] != hw["pins"]:
        raise ValueError("station pins disagree")
    ordered = sorted(observed, key=lambda v: (observed[v], v))
    indices = {v: i for i, v in enumerate(ordered)}
    if [list(observed[v]) for v in ordered] != row["hits"]:
        raise ValueError("stream hit coordinates differ")
    ref = {tuple(sorted(e["hits"])): i for i, e in enumerate(row["boxes"])}
    commits = [None] * len(ref)
    upper = set()
    for group, t, sector, r, bits, kind, center in winners:
        key = tuple(sorted(indices[v] for v in group))
        index = ref.pop(key)
        e = row["boxes"][index]
        mask = sum(m << (14 * k) for k, m in e["packets"])
        first = min(observed[v] for v in group)
        if r:
            upper.update(group)
            if center != (e["t"], e["x"], e["y"]):
                raise ValueError(("wrong box center", center, e))
        elif sector != first[1] // 28 or (kind == 2) != ("cover" in e):
            raise ValueError(("wrong group owner", sector, e))
        if r != e["r"] or bits != mask or max(observed[v][0] for v in group) > t:
            raise ValueError(("wrong committed label or time", e, t, hex(bits ^ mask)))
        commits[index] = t
    if ref or upper != set(forward):
        raise ValueError(("missing claims", len(ref)))
    return dict(
        id=row["id"],
        source=hw["machine"].get("inputSha256"),
        cycles=final[2],
        raw=final[3],
        copies=final[4],
        peak=final[5],
        upperPeak=final[6],
        sweeps=sweeps,
        resident=occupancy,
        commits=commits,
        forwarded=sorted([indices[v], t] for v, t in forward.items()),
        frame=receipt["frame"],
        pins=receipt["pins"],
        computer=script,
        issue=verify_gates(templates, lanes, end) if lanes else None,
        logical=verify_logical(
            row, packets, meters, uses, returned, receipt["frame"], script["inverse"]
        )
        if lanes
        else None,
    )


def attach(row, online=None):
    from .walk_pair_terms import terms
    from .walk_pair_host import program_for

    row["rtl"]["script"] = program_for(row).to_bytes().hex()
    stim = stimulus(row)
    lines = execute(stim, shared=True)
    trace = validate(row, lines)
    if online is not None and validate(row, online) != trace:
        raise ValueError("fresh adaptive run and raw readout replay disagree")
    trace.update(
        simulator=backend(),
        sensorSha256=sha256(stim.encode()).hexdigest(),
        terms=terms(row, stim, lines),
    )
    row["rtl"]["pins"] = trace.pop("pins")
    row["rtl"]["stream"] = trace
    print(
        row["id"], trace["cycles"], "clocks, peaks", trace["peak"], trace["upperPeak"], flush=True
    )


def main():
    from .walk_pair_rtl import save

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", nargs="?", help="Check just this recording")
    parser.add_argument("--publish", action="store_true", help="Refresh all six streaming traces")
    parser.add_argument(
        "--command",
        action="store_true",
        help="Write a measurement fixture and print the standalone RTL invocation",
    )
    args = parser.parse_args()
    data = json.loads(ARCHIVE.read_text())
    cases = {row["id"]: row for row in data["runs"]}
    if args.publish:
        if args.case or args.command:
            parser.error("--publish requires all cases")
        for row in cases.values():
            attach(row)
        save(ARCHIVE, data)
        print(ARCHIVE)
        return
    from .walk_pair_variants import ARCHIVE as alternate

    if args.case and args.case not in cases:
        cases.update({row["id"]: row for row in json.loads(alternate.read_text())["runs"]})
    if (args.case or "live") in cases:
        row = cases[args.case or "live"]
        if args.command:
            import shlex

            BUILD.mkdir(exist_ok=True, parents=True)
            path = BUILD / (row["id"] + "-sensor.txt")
            path.write_text(stimulus(row))
            print(shlex.join(command(path, shared=True)))
        else:
            attach(row)
    else:
        parser.error("unknown recording")


if __name__ == "__main__":
    main()
