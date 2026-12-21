"""Check archived detector, pin and controller traces for clock agreement."""

from hashlib import sha256


def checked(summary, shot, ca, wire, chip):
    """Reject incompatible clocks, hit ordering and packet transitions."""
    w = wire["width"]
    laps = 35 if shot.get("early_y") else 50 if shot.get("overlap") else 124
    if not (
        w == ca["width"] == chip["width"] == 112
        and ca["seed"] == wire["seed"] == summary["seed"] == shot["seed"]
        and summary["reply"] == wire["reply"]
        and wire["clocks"] == summary["clocks"]
        and len(ca["hits"]) == summary["events"]
        and len(wire["laps"]) == laps == summary.get("laps", laps)
        and len(ca["rows"]) == laps * w + 7
        and len(wire["detectors"]) == summary["slices"]
    ):
        raise ValueError("incompatible raw tape and monitor clocks")
    first = shot["first"]
    digest = sha256(b"".join(bytes.fromhex(row["packed"]) for row in first["trace"]))
    if digest.hexdigest() != summary["reports_sha256"]:
        raise ValueError("report bytes differ from the RTL recording")
    if len(first["trace"]) != laps + int(bool(wire["receiver"])) or any(
        "faces" not in k or "nominal" not in k for k in chip["kernels"]
    ):
        raise ValueError("incompatible layout")
    for row in first["trace"]:
        n = sum(a["n"] for a in chip["lookup"][row["template"]])
        if len(row["packed"]) != 2 * ((n + 7) // 8):
            raise ValueError("readout layout does not fit tape")
    prefix = 0
    for t, fired in enumerate(wire["detectors"]):
        a, b = ca["rows"][t][:2]
        if t % w == 0:
            prefix = 0
        if b - a != len(fired):
            raise ValueError("different detector rows")
        for hit, (j, _, _) in zip(ca["hits"][a:b], fired, strict=True):
            if hit[0] != t or hit[5] != prefix + j:
                raise ValueError(f"wrong hit order at {t}")
        if t % w != w - 1:
            prefix += chip["counts"][first["trace"][t // w]["template"]][t % w]
    for f in wire["laps"]:
        idx = f["lap"]
        entry = first["trace"][idx - 1]
        if entry["template"] != f["op"] or f["decoded"] != sum(
            bit << j for j, bit in enumerate(entry["decoded"])
        ):
            raise ValueError(f"control and physical records diverge at lap {idx}")
        row = ca["rows"][f["retire"] - w - 1]
        if (row[4], row[5], f["partial"][-1]) != (idx, f["correction"], f["raw"]):
            raise ValueError(f"bank change at {idx}")
        if f["op"] == "T+Y":
            # Compare the correction just before capture and through the
            # subsequent bank rotation. Never export a stale early choice.
            decision = f["decision"]
            for row in ca["rows"][decision["capture"] - w - 1 : f["retire"] - w]:
                if row[4] != idx or (row[5] >> 10 & 1) != decision["correction"]:
                    raise ValueError(f"T decision changed after capture at lap {idx}")
    if ca["hits"] and not all(0 <= h[1] < w and 0 <= h[2] < chip["height"] for h in ca["hits"]):
        raise ValueError("off-chip detector")


def _check_launches(wires, dock):
    """Match every multicast to the T that sent it and the seam that consumed it."""
    triggers = [f for f in wires["laps"] if f["op"] == "T+Y"]
    if len(triggers) != 15 or len(dock["launches"]) != 15:
        raise ValueError("expected fifteen J launches")
    for f, launch in zip(triggers, dock["launches"], strict=True):
        decision = f["decision"]
        j = decision["incoming"] ^ decision["raw"] ^ decision["correction"]
        expected = dict(
            lap=f["lap"], clock=decision["dispatch"], source=7 * j, j=j,
            correction=decision["correction"],
        )
        consumer = wires["laps"][f["lap"]]
        if (
            any(launch[k] != v for k, v in expected.items())
            or launch["clock"] != consumer["dispatch"]
            or decision["action"] != consumer["op"]
            or decision["j"] != j
            or any(join != (j if r < wires["d"] else 0)
                   for r, (_, _, join) in enumerate(consumer["controls"]))
        ):
            raise ValueError(f"dock launch and decision differ at T lap {f['lap']}")
