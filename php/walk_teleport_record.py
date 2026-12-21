"""Regenerate the original two-lap teleportation traces."""

from dataclasses import replace
import json
from pathlib import Path

from .walk_teleport import Experiment
from .walk_teleport_factory import factory_prefix, handoff_pair
from .walk_filter_witness import _force

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "walk-teleport-traces.json"


def turn_report(exp):
    """Pick an actual selector report from the change of partners at E."""
    m = exp.base
    c = m.circuit
    t0 = 4 * c.pitch + c.d

    def rank(row):
        t, x, y = row
        return (abs(t - t0), abs(x - (6 * c.pitch + t) % (2 * c.period)) + abs(y - c.pitch), x, y)

    for row in sorted((c.records[i] for i in c.signs[1]), key=rank):
        draw = m.report(*row)
        if not draw[0]:
            continue
        alt = exp.other.report(*row)
        res = exp.run((draw, alt), 1, trace=True)
        if res["raw"] == 0 and res["decision"] == 1 and res.get("fidelity", 0) > 0.999:
            return row, res
    raise ValueError("missing visible selector correction")


def record():
    exp = Experiment()
    m = exp.base
    c = m.circuit
    data = dict(
        d=c.d, pitch=c.pitch, width=2 * c.period, height=2 * c.pitch, scales=[0, *m.scales], runs=[]
    )

    def save(id, title, note, res, focus, *, seed=None, p=None, faults=(), source="Ideal T input"):
        if "fidelity" not in res:
            raise ValueError("incomplete trajectory")
        data["runs"].append(
            dict(
                id=id,
                title=title,
                note=note,
                seed=seed,
                p=p,
                source=source,
                focus=focus,
                faults=faults,
                **res,
            )
        )
        print(id, len(res["hits"]), len(res["boxes"]), res["fidelity"], flush=True)

    row, res = turn_report(exp)
    save(
        "turn",
        "Correction at the turn",
        "One flipped measurement changes the raw selector. Follow its detection events to the correction that restores S.",
        res,
        row[0],
        faults=[[*row, "Flipped readout"]],
    )
    save(
        "clean",
        "Clean round trip",
        "No circuit faults. The two Bell measurements retire four patches. This branch discards Y.",
        exp.run((((), 0), ((), 0)), 0, trace=True),
        64,
        p=0,
    )
    # Same two-target gate, same actual ZZ coin, counterfactual continuations.
    fault = (441, "DEPOLARIZE2", (1061, 1117), "YZ")
    paired = tuple(_force(arm.circuit.annotated(0.001), [fault]) for arm in (m, exp.other))
    for enabled in (False, True):
        r = replace(exp, filtered=enabled).run(paired, 1, trace=True)
        if (r.get("fidelity", 0) > 0.999) != enabled:
            raise ValueError("paired single-gate witness changed")
        r["scales"] = ([0] if enabled else []) + list(m.scales)
        save(
            "guard" if enabled else "bare",
            "One bad CNOT · filter on" if enabled else "One bad CNOT · boxes only",
            "The same Y and Z fault on the reference patch during fetch. "
            + (
                "The intact gate pattern restores S and both output signs."
                if enabled
                else "The boxes clear both hits but miss the S request. Compare the filtered replay."
            ),
            r,
            73,
            faults=[[73, 106, 18, "Y on control"], [73, 107, 19, "Z on target"]],
        )
    prefix = factory_prefix(c.d, 0, 123)
    prefix0, d0 = handoff_pair(prefix, c)
    _, d1 = handoff_pair(prefix, exp.other.circuit)
    res = replace(exp, filtered=False).run((d0, d1), 0, factory=prefix0, trace=True)
    res["scales"] = list(m.scales)
    save(
        "port",
        "Across the factory boundary",
        "Boxes only. Two CNOT faults straddle ACCEPT. One shared check cancels. The highlighted box also repairs two hits in the preceding lap.",
        res,
        1,
        source="35-lap factory",
        faults=[[0, 2, 12, "Second fault · Y and Z after CX"]],
    )
    seed, p = 123, 1e-5
    prefix = factory_prefix(c.d, p, seed)
    draws, coin = next(exp.input_pairs(p, seed + 1, 1))
    full = exp.run(draws, coin, factory=prefix, trace=True, verify=True)
    save(
        "factory",
        "Distilled T under noise",
        "The accepted state enters from 35 noisy factory laps. The view begins at the shared check interface. All 16 earlier decision prefixes were replayed.",
        full,
        full["hits"][0][0] if full["hits"] else 64,
        seed=seed,
        p=p,
        source="35-lap factory",
    )
    print("sampling multiscale traces", flush=True)
    choices = {}
    for p, seed in ((0.0003, 41271), (0.001, 1256)):
        for i, (draws, coin) in enumerate(exp.input_pairs(p, seed, 64)):
            result = exp.run(draws, coin, trace=True)
            if not result.get("pending"):
                rmax = max([0, *(b["r"] for b in result["boxes"])])
                key = "stress" if result["fidelity"] < 0.999 else "hierarchy"
                rank = (rmax, len(result["boxes"]) - result["filtered"])
                if key not in choices or rank > choices[key][0]:
                    choices[key] = rank, result, i, p, seed
            if len(choices) == 2 and min(v[0][0] for v in choices.values()) >= 4:
                break
        if len(choices) == 2 and min(v[0][0] for v in choices.values()) >= 4:
            break
    for key, (_, res, i, p, seed) in choices.items():
        bad = key == "stress"
        note = (
            "Every hit clears, but a wrong logical sign remains."
            if bad
            else "Follow the hits that survive the physical filter and reach the larger boxes."
        )
        save(
            key,
            "A logical failure" if bad else "Through the hierarchy",
            f"{note} Selected shot {i + 1} of 64.",
            res,
            focus_at_fetch(res),
            seed=seed,
            p=p,
        )
    return data


def focus_at_fetch(res):
    """Open on a box committing during the transfer, even if the largest
    scale in this run only commits during final drain."""
    times = [b["at"] for b in res["boxes"] if b["r"] and 64 <= b["at"] <= 86]
    return min(times, key=lambda t: abs(t - 77), default=71)


if __name__ == "__main__":
    DATA.write_text(json.dumps(record(), separators=(",", ":"), allow_nan=False) + "\n")
    print(DATA)
