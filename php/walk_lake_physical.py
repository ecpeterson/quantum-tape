"""Record the walking gate faults that generated the protected replays.

Each entry [t, i, layer, op, sites, pauli] is one sampled or injected fault
before comparison selection, even if the physical effects cancel. At the
incoming tick t, i is the lifetime of the single patch or the first (left
or upper) patch in a joint. Sites use doubled coordinates from that origin.
Layer 0 resets, 1–4 perform CX and 5 measures. The Pauli product is in
gate operand order, applied before measurement and after other gates.

This is simulator information. The device sees the comparison pins only.
The separate Stim launch and read circuits do not expose sampled locations
here. Deliberate seed strikes remain in the source records. Decoder-only
examples without a walking gate stream have no physical overlay.
"""

import argparse
import base64
import gzip
import hashlib
import json
import struct
from concurrent.futures import ProcessPoolExecutor

from .walk_lake_view import ROOT, serialize

SAVED = ROOT / "docs" / "walk-lake-physical.json"


def _pins(run):
    return gzip.decompress(base64.b64decode(run["station"]["inputs"]["events"]))


def _identity(run):
    # A newly sampled circuit can have the same fault count. Bind the
    # overlay to the complete two-sheet stimulus, geometry and program.
    fields = (
        "id",
        "d",
        "p",
        "seed",
        "phase",
        "input_label",
        "seed_strikes",
        "wire",
        "burst",
        "stress",
        "faults",
        "ticks",
        "life",
        "contacts",
    )
    h = hashlib.sha256(_pins(run))
    h.update(serialize([run.get(k) for k in fields]).encode())
    return h.hexdigest()


def attach(runs):
    """Add per-gate locations to archived processor shots without a simulator."""
    saved = json.loads(SAVED.read_text()) if SAVED.exists() else {}
    for run in runs:
        item = saved.get(run["id"])
        if item is None:
            continue
        data = json.loads(gzip.decompress(base64.b64decode(item["rows"])))
        if item["identity"] != _identity(run) or len(data) != run["faults"]:
            raise ValueError(f"stale physical replay for {run['id']}")
        run["physical"] = data


def _record(run):
    from .walk_lake_pair import Run
    from .walk_lake_pins import PinStream

    name = run["id"]
    if name == "busy":
        from .walk_lake_busy import make_run

        sim = make_run()
    elif name == "burst":
        from .walk_lake_showcase import make_run

        sim = make_run()
    else:
        sim = Run(
            d=run["d"],
            seed=run["seed"],
            p=run["p"],
            phase=run["phase"],
            input_label=run.get("input_label", 0),
            strike=name == "retry",
        )
    pins = PinStream(sim.ch)
    rows = []

    def observe(t, i, contact, f):
        rows.append((t, i, f.layer, f.op, f.sites, f.pauli))

    sim.ch.fault_tap = observe
    if "wire" in run:
        result = sim.execute_sequence(
            bytes.fromhex(run["wire"]), strikes=run["seed_strikes"]
        )
    else:
        result = sim.execute()
    electrical = b"".join(
        struct.pack("<IH", t, pin)
        for t, group in sorted(pins.rows.items())
        for pin in sorted(group)
    )
    replay = sim.record()
    if (
        any(result[k] != run[k] for k in ("faults", "ticks", "hits", "released"))
        or len(rows) != run["faults"]
        or electrical != _pins(run)
        or any(
            json.loads(serialize(replay[k])) != run[k]
            for k in ("life", "contacts", "sources")
        )
        or any(
            a["packets"] != b["packets"]
            for a, b in zip(sim.steps, run["steps"], strict=True)
        )
        or any(
            any(b[k] != v for k, v in a.items())
            for a, b in zip(
                json.loads(serialize(sim.decisions)), run["decisions"], strict=True
            )
        )
    ):
        raise ValueError(f"gate replay differs from protected shot {name}")
    # Within one tick the channel enumerates slots before layers. Keep
    # the two operands of each CX together, including identity factors.
    rows.sort(key=lambda row: (row[0], row[2], row[1]))
    data = gzip.compress(serialize(rows).encode(), mtime=0)
    print(name, len(rows), "gate faults", len(electrical) // 6, "pins", flush=True)
    return name, {"identity": _identity(run), "rows": base64.b64encode(data).decode()}


def record(ids=(), jobs=2):
    from .walk_lake_view import recordings

    runs = {
        run["id"]: run
        for run in recordings(physical=False)["runs"]
        if run["kind"] == "processor"
    }
    if unknown := set(ids) - runs.keys():
        raise ValueError(f"unknown processor shots {sorted(unknown)}")
    saved = json.loads(SAVED.read_text()) if ids and SAVED.exists() else {}
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        saved.update(pool.map(_record, (runs[name] for name in ids or runs)))
    SAVED.write_text(serialize(saved) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="*", help="shot IDs, default all processors")
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    record(args.ids, args.jobs)
