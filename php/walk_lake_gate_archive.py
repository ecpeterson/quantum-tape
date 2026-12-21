"""Bind archived RTL instructions to the direct program shown in the viewer.

Use only the standard library. Recording and replay both check the physical
faults, using the same packed rows and panel dictionary the browser receives.
"""

import base64
import gzip
import hashlib
import json
import struct
from pathlib import Path

from .walk_lake_physical import _identity as physical_identity

SAVED = Path(__file__).resolve().parents[1] / "docs" / "walk-lake-gates.json"
PROFILES = {"gateSolver": "bounded", "replaySolver": "weighted"}
TABLES = ("panels", "index", "rows")


def check_faults(run, data):
    """Check both CX endpoints and all single-site faults at their physical tick."""
    d = run["d"]
    p = 2 * (d + 1)
    n = p * (d + 1)
    panels, index, rows = (
        gzip.decompress(base64.b64decode(data[k], validate=True)) for k in TABLES
    )
    if (
        len(rows) != 2 * run["terminal"]
        or len(index) != 2 * 28 * 6 * data["distinct"]
        or len(panels) % n
    ):
        raise ValueError(f"wrong gate table size for {run['id']}")

    def word(t, i, layer, x, y):
        # Walk one doubled x unit per tick and alternate y parity. The left
        # or upper lifetime is the origin for both halves during a join.
        slot = run["life"][i]["slot"]
        x += t
        y += t % 2
        a = 7 * ("FWDV".index(slot[0]) + y // p) + (int(slot[1]) + x // p) % 7
        frame = struct.unpack_from("<H", rows, 2 * t)[0]
        offset = 2 * ((frame * 6 + layer) * 28 + a)
        block = struct.unpack_from("<H", index, offset)[0]
        return panels[n * block + (d + 1) * (y % p) + (x % p) // 2]

    if "physical" not in run or len(run["physical"]) != run["faults"]:
        raise ValueError(f"missing physical faults for {run['id']}")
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
                f"{expected}, found RTL words {actual}"
            )


def identity(run, data):
    """Checksum both solver profiles, actual stimulus and all three gate tables."""
    report = data["report"]
    if (
        any(
            run[k] != report[k]
            for k in ("wire", "seed", "mid", "laps", "checks", "residual")
        )
        or any(
            run["rtl"][k] != report["rtl"][k] for k in ("layers", "outframe", "pins")
        )
        or data["checked"]["rows"] != run["terminal"]
        or data["profiles"] != PROFILES
    ):
        raise ValueError(f"mismatched RTL gate stream for {run['id']}")
    # The physical identity already covers the pin stream, job, seed, noise
    # and lifetimes. Include exact gate faults and both executions' timing.
    fields = ("physical", "steps", "decisions", "readers", "sources", "rtl", "terminal")
    replay = {k: run.get(k) for k in fields}
    payload = [
        physical_identity(run),
        replay,
        {k: v for k, v in data.items() if k != "identity"},
    ]
    encoded = json.dumps(
        payload, sort_keys=True, allow_nan=False, separators=(",", ":")
    )
    return hashlib.sha256(encoded.encode()).hexdigest()


def attach_gates(runs):
    archive = json.loads(SAVED.read_text())
    for run in runs:
        if run.get("direct"):
            data = archive[run["id"]]
            if identity(run, data) != data.get("identity"):
                raise ValueError(f"stale RTL gate stream for {run['id']}")
            check_faults(run, data)
            run.update(data["profiles"])
            run["gateBus"] = {k: data[k] for k in TABLES}
