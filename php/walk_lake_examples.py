"""Recorded detector inputs for the timed walking decoder replay.

Each hit is [comparison, x, y] before folding to decoder sites. Coincident
detectors remain separate. The two full shots share exactly the same input,
so changes between them come only from the phase of the drift.

Run python -m php.walk_lake_examples --write to regenerate the records on
the original Stim platform. Reading them never requires seeded resampling.
"""

import argparse
import json
from pathlib import Path

import stim

from .walk_lake_overlap import batch
from .walk_lake_patient import Calendar
from .walk_lake_patient_causes import combine, vertices
from .walk_lake_patient_seam import address
from .walk_lake_patient_witness import PATCH, STRIKE, _position, certify_row
from .walk_lake_repeat import compile_walk
from .walk_program import SLOTS

DOCS = Path(__file__).resolve().parents[1] / "docs"
DATA = DOCS / "walk-lake-examples.json"


def examples():
    """Use the portable detector lists, including the original shot order."""
    return json.loads(DATA.read_text())


def _coordinates(geo, q):
    y, x = divmod(q - geo.cuts[geo.time[q]], SLOTS * (geo.d + 1))
    point = [geo.time[q], x, y]
    if geo.vertex(*point) != q:
        raise ValueError("invalid comparison address")
    return point


def _record(
    s,
    key,
    kind,
    title,
    note,
    phase,
    hits,
    truth,
    focus,
    *,
    start=None,
    stop=None,
    **source,
):
    geo = s.geom
    wrong, ca = batch(s, [(hits, truth)], phase)
    output = sum((bit << k) for k, bit in enumerate(ca.output))
    if bool(wrong) != (truth != output) or any(ca.residual()):
        raise AssertionError("unfinished or inconsistent decoder result")
    drain = ca.t - 1
    if start is None:
        start = min(geo.time[q] for q in hits) - 3
    if stop is None:
        stop = drain + 3
    if kind == "circuit":
        stop = max(geo.times - 1, drain)
    if not 0 <= start <= focus <= stop or drain > stop:
        raise ValueError("incomplete replay interval")
    return dict(
        id=key,
        title=title,
        note=note,
        kind=kind,
        d=geo.d,
        phase=phase,
        start=start,
        stop=stop,
        focus=focus,
        drain=drain,
        truth=truth,
        output=output,
        rejected=bool(ca.rejected),
        hits=[_coordinates(geo, q) for q in hits],
        **source,
    )


def _memory(s, *, pinned=False):
    d = s.geom.d
    u = 8 if pinned else d // 2 - 2
    # As in patient_witness, certify the physical X idles on a Z memory
    # sheet and move those same endpoints to the initial F2 walk.
    certified = certify_row(d, 0)
    hits = []
    for column in (u, u + 2, u + 3, u + 5):
        x, y = _position(d, 0, column)
        q = s.geom.vertex(STRIKE, PATCH * (d + 1) + x, y)
        if s.geom.site[q] != (PATCH, 0, column, d // 4):
            raise ValueError("wrong F2 idle position")
        hits.append(q)
    return _record(
        s,
        "pin" if pinned else "pair",
        "memory",
        "Pinned at the divider" if pinned else "A pair across the divider",
        (
            "Four X idles in F2, shifted toward the right edge. One charge exits. "
            "The other follows a copied message back to the divider until timeout."
            if pinned
            else "Four X idles in F2. The inner pair cancels first. The outer two "
            "drift apart until the left message reaches the right charge."
        ),
        int(pinned),
        hits,
        0,
        65 if pinned else 23,
        memory_wires=[certified["sites"][i] for i in (u, u + 1, u + 3, u + 4)],
    )


def _seam(s, run, *, split):
    g = s.geom
    c = g.contacts[3 if split else 0]
    x, y, _ = address(g, c)
    t = c.stop - 26 if split else c.start + 100
    if run.rows[t].count((x, y)) != 1:
        raise ValueError("missing seam comparison")
    q = g.vertex(t, x, y)
    # A single prescribed endpoint tests the choice of temporal boundary.
    # Its expected mask is a timing prediction, not a sampled observable.
    lip = g.lip(c.a, c.axis, 1, c.stop if split else c.start)
    return _record(
        s,
        "split" if split else "wall",
        "probe",
        "After a parallel split" if split else "The terminal receiver",
        (
            "Synthetic Z hit on F1–F2. The physical seam closes at 4980. "
            "The 36-tick plane closes at 4999 and pays the predicted new label."
            if split
            else "Synthetic X hit on F1–W1. The last promotion reaches a receiver "
            "that still sees the old lip. Its expected mask follows from the timing."
        ),
        0,
        [q],
        g.phi[q] ^ lip,
        c.stop if split else t + s.delta[-1] - 1,
    )


def _grace(s):
    c = s.geom.contacts[0]
    t = c.stop + 1
    hits = vertices(s.geom, [[t, c.a, 0, 9, 2], [t, c.b, 0, 9, 5]])
    return _record(
        s,
        "grace",
        "probe",
        "Crossing after the split",
        "Two synthetic Z hits just after the XX split. The upper link still "
        "connects F1 and W1. The prediction is cancellation with zero mask.",
        0,
        hits,
        0,
        t + 29,
        start=c.stop - 4,
        stop=t + 58,
    )


def _triple(row):
    s = Calendar.scaled(11).schedule()
    taps, truth = combine(row["faults"])
    if (taps, truth) != (row["hits"], row["truth"]):
        raise ValueError("physical replay changed")
    return _record(
        s,
        "triple",
        "replay",
        "A wrong accepted sign",
        "Three isolated faults from shot 25. Two CNOT faults and a readout "
        "error in F0 leave a wrong X frame bit without a rejection.",
        0,
        vertices(s.geom, taps),
        truth,
        7963,
        shot=row["shot"],
    )


def generate():
    """Derive each record from a documented experiment, then run the decoder."""
    source = json.loads((DOCS / "walk-lake-patient-causes.json").read_text())
    cases = {(r["d"], r["shot"]): r for r in source["cases"]}
    c = Calendar.scaled(7)
    s = c.schedule()
    run = compile_walk(7, c.windows(), p=source["p"], idle=source["idle"])
    experiment = {k: source[k] for k in ("shots", "seed", "p", "idle")}
    # Stim can use a different random sequence for a smaller sample batch.
    shot = 11
    samples = list(run.sample(s.geom, experiment["shots"], experiment["seed"]))
    hits, truth = samples[shot]
    expected = cases[7, shot]
    if (len(hits), truth) != (expected["sample_hits"], expected["sample_truth"]):
        raise ValueError(
            "Stim random stream changed. Use the recorded inputs on this platform."
        )

    def circuit(phase):
        return _record(
            s,
            "reject" if phase else "walk",
            "circuit",
            "Same shot, shifted drift" if phase else "Full noisy NARROW",
            "Shot 11 of 64, with gate error rate 0.0001 and idle rate 0.00001. "
            + (
                "Drift phase 1 leaves a survivor that triggers rejection."
                if phase
                else "Drift phase 0 clears the F0 group and recovers all ten signs."
            ),
            phase,
            hits,
            truth,
            6127,
            start=0,
            shot=shot,
            stim=stim.__version__,
            **experiment,
        )

    large = Calendar.scaled(17).schedule()
    return [
        _memory(large),
        circuit(0),
        _seam(s, run, split=True),
        _grace(large),
        _seam(s, run, split=False),
        _memory(Calendar.scaled(15).schedule(), pinned=True),
        circuit(1),
        _triple(cases[11, 25]),
    ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="refresh the saved hits")
    args = parser.parse_args()
    data = generate()
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if args.write:
        DATA.write_text(raw + "\n")
    else:
        print(raw)
