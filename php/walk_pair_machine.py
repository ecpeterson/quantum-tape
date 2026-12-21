"""Verify a full autonomous RTL execution and export its pin and decoder traces."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from .walk_address import compile_gate
from .walk_pair_grid import backend, compile_decoder, execute, parse
from .walk_pair_grid_image import image
from .walk_pair_filter_rtl import POLICIES
from .walk_pair_issue import verify_pins
from .walk_pair_cosim import fragments

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "docs" / "walk-pair-inputs"


def stimulus(row, reports):
    if row["d"] != 7:
        raise ValueError("the station machine is wired for distance seven")
    hw = row["rtl"]
    # Just the serial CX payload, static configuration and raw observations.
    # No lap tags, template codes, through times, claims, or corrected bits.
    program = compile_gate("CX", 0, 4)
    header = f"{program.hex()} {hw['limit']} {POLICIES[hw['filter']]} {len(reports)}\n"
    return (
        header
        + "".join(f"{v:x}\n" for v in reports)
        + "".join(f"{e['raw']:x}\n" for e in hw["events"])
    )


def check_claims(row, geometry):
    codes, positions, masks, overrides, boxes = parse(geometry, 3, terminal=True)
    ordered = sorted(positions, key=lambda v: (positions[v], v))
    indices = {v: k for k, v in enumerate(ordered)}
    hits = [[t, 2 * x, 2 * y] for t, x, y in map(positions.__getitem__, ordered)]
    if hits != row["hits"]:
        raise ValueError("integrated detector coordinates differ")
    row["hits"] = hits
    expected = []
    for j, a in enumerate(row["attempts"]):
        for k, f in enumerate(a["names"]):
            expected.extend([f, "CX" if (j, k) == (0, 34) else "WAIT"])
    expected.extend(["INIT", "NARROW", f"FIX{row['decision']}"])
    if codes != expected:
        raise ValueError(("integrated template sequence", codes))
    reference = {tuple(e["hits"]): e for e in row["boxes"]}

    def verify(group, bits, r, center, cover=None):
        key = tuple(sorted(indices[v] for v in group))
        event = reference.pop(key)
        t, x, y = center
        packets = [list(p) for p in fragments(bits)]
        if (event["r"], event["t"], event["x"], event["y"], event["packets"]) != (
            r,
            t,
            2 * x,
            2 * y,
            packets,
        ):
            raise ValueError(("claim disagreement", key))
        if bool(cover) != bool(event.get("cover")):
            raise ValueError("unexpected replacement")
        if cover:
            for (support, word), claim in zip(cover, event["cover"], strict=True):
                if (
                    sorted(indices[v] for v in support if v in group) != claim["hits"]
                    or list(map(list, fragments(word))) != claim["packets"]
                    or len(support - set(group)) != len(event["hidden"])
                ):
                    raise ValueError("physical cover disagreement")
        event.update(packets=packets, hits=list(key), t=t, x=2 * x, y=2 * y, r=r)

    for group, bits in masks.items():
        verify(group, bits, 0, positions[group[0]], overrides.get(group))
    for (radius, center, bits), group in boxes:
        verify(group, bits, radius, center)
    if reference:
        raise ValueError("missing integrated claims")
    return codes


def validate(row, stim, lines):
    hw = row["rtl"]
    beats = []
    pins = []
    geometry = []
    final = None
    for line in lines:
        if not line or line.startswith("-") or "$finish" in line:
            continue
        tag, *v = line.split()
        if tag == "B":
            beats.append(list(map(int, v)))
        elif tag == "D":
            final = list(map(int, v))
        elif tag in ("H", "I", "W"):
            geometry.append(line)
        elif tag == "E":
            geometry.append("C" + line[1:])
        else:
            pins.append(line)
    end = row["laps"] * 112
    if not final or final[:2] != [end, row["pending"]]:
        raise ValueError(("incomplete integrated request", final))
    saved = [
        [p["through"] if p["through"] is not None else end, *beat]
        for p in hw["passes"]
        for beat in p["beats"]
    ]
    if beats != saved:
        raise ValueError(
            (
                "decoder/controller interface mismatch",
                next(((a, b) for a, b in zip(beats, saved) if a != b), None),
            )
        )
    codes = check_claims(row, geometry)
    receipt = verify_pins(row, hw["events"], compile_gate("CX", 0, 4), pins)
    receipt.update(
        machine=dict(
            simulator=backend(),
            cycles=final[2],
            templates=codes,
            imageBytes=image(7).stat().st_size,
            rawReports=int(stim.splitlines()[0].split()[3]),
            inputSha256=sha256(stim.encode()).hexdigest(),
        )
    )
    return receipt


def integrated(row, reports):
    stim = stimulus(row, reports)
    result = validate(row, stim, execute(7, 56, 3, stim, machine=True))
    INPUT.mkdir(exist_ok=True)
    (INPUT / (row["id"] + ".txt")).write_text(stim)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", nargs="?", default="live")
    parser.add_argument(
        "--command", action="store_true", help="Print the standalone compiled simulator command"
    )
    args = parser.parse_args()
    import shlex

    records = json.loads((ROOT / "docs/walk-pair-rtl.json").read_text())["runs"]
    row = next(r for r in records if r["id"] == args.case)
    path = INPUT / (row["id"] + ".txt")
    if args.command:
        print(
            shlex.join(
                [
                    *compile_decoder(backend(), 7, 56, 3, True),
                    f"+GRID_ROM={image(7)}",
                    f"+INPUT={path}",
                ]
            )
        )
        return
    stim = path.read_text()
    result = validate(row, stim, execute(7, 56, 3, stim, machine=True))
    if result["machine"]["inputSha256"] != row["rtl"]["machine"]["inputSha256"]:
        raise ValueError("input digest changed")
    print(
        f"{args.case} passed {row['laps']} laps, {len(row['boxes'])} claims, frame {result['frame']:#05x}"
    )


if __name__ == "__main__":
    main()
