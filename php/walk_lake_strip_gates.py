"""Load the checked RTL strip gate archive without simulator dependencies.

In the browser, rows[r*terminal+t] selects the six-layer frame on physical strip r.
Each frame has one panel index per layer and column, padded to the longest
strip. Both indices use little-endian uint16. A panel holds one byte per
physical site. See tests.check_walk_lake_strip_grid for the recorder.
"""

import base64
import gzip
import hashlib
import json
import sys
from array import array
from bisect import bisect_right
from pathlib import Path

SAVED = Path(__file__).resolve().parents[1] / "docs" / "walk-lake-strip-gates.json"
TABLES = ("rows", "index", "panels")


def identity(run, bus):
    """Bind the exact stimulus, geometry, execution and packed gate tables."""
    keys = (
        "id", "d", "p", "seed", "seed_strikes", "phase", "input_label", "binary",
        "wire", "steps", "decisions", "sources", "readers", "life", "contacts",
        "strips", "terminal", "faults", "physical", "rtl", "audit", "residual",
    )
    payload = [
        {k: run.get(k) for k in keys},
        {k: v for k, v in bus.items() if k != "identity"},
    ]
    encoded = json.dumps(payload, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


def unpack(bus):
    def blob(key):
        return gzip.decompress(base64.b64decode(bus[key], validate=True))

    def words(key):
        values = array("H")
        values.frombytes(blob(key))
        if sys.byteorder != "little":
            values.byteswap()
        return values

    return words("rows"), words("index"), blob("panels")


def check_faults(run, bus):
    """Recompute lab coordinates from the motion trace and inspect both CX ends."""
    rows, index, panels = unpack(bus)
    strips = run["strips"]
    lengths, segments = strips["lengths"], strips["segments"]
    size = max(lengths)
    p = 2 * (run["d"] + 1)
    n = p * p // 2
    if (
        len(rows) != 4 * run["terminal"]
        or len(index) != 6 * size * bus["distinct"]
        or len(panels) % n
        or max(rows) >= bus["distinct"]
        or max(index) >= len(panels) // n
        or max(panels) > 23
    ):
        raise ValueError(f"invalid strip gate tables for {run['id']}")
    if len(run["physical"]) != run["faults"]:
        raise ValueError(f"missing gate faults for {run['id']}")

    def word(t, i, layer, x, y):
        slot = run["life"][i]["slot"]
        r, col = "FWDV".index(slot[0]), int(slot[1])
        if slot == "W0":
            col = 7  # the occupied W interval runs from W1 through W0
        a, b, start, walk = segments[bisect_right(segments, t, key=lambda s: s[0]) - 1]
        if not a <= t < b:
            raise ValueError(f"missing strip position at {t}")
        move = start[r] + (t - a) * (walk >> r & 1)
        origin = (move + col * p) % (lengths[r] * p)
        # On a vertical rectangle both halves use the fixed laboratory
        # bank of the upper lifetime. Their circumferences can differ.
        dy, y = divmod(y + move % 2, p)
        r += dy
        col, x = divmod((origin + x) % (lengths[r] * p), p)
        frame = rows[r * run["terminal"] + t]
        block = index[(6 * frame + layer) * size + col]
        return panels[n * block + y * (p // 2) + x // 2]

    for t, i, layer, op, sites, _ in run["physical"]:
        actual = [word(t, i, layer, x, y) for x, y in sites]
        if op == "CX":
            expected = [
                6 + 4 * j + 2 * (sites[1 - j][1] > y) + (sites[1 - j][0] > x)
                for j, (x, y) in enumerate(sites)
            ]
        else:
            expected = [{"I": 1, "R": 2, "RX": 3, "M": 4, "MX": 5}[op]]
        if actual != expected:
            raise ValueError(
                f"{run['id']} fault at tick {t} layer {layer} expected {op} "
                f"{expected}, found {actual}"
            )


def attach(runs):
    if not any("strips" in r for r in runs):
        return
    saved = json.loads(SAVED.read_text())
    for run in runs:
        if "strips" not in run:
            continue
        data = saved[run["id"]]
        if identity(run, data) != data.get("identity"):
            raise ValueError(f"stale strip gate stream for {run['id']}")
        check_faults(run, data)
        run["gateBus"] = {"format": "strips", **{k: data[k] for k in TABLES}}
