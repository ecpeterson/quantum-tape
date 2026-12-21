"""Separate frame bookkeeping from the actual decision edges of the resident tour.

    python -m php.walk_dependencies --save docs/walk-dependencies.json

The old cost records are an audit of an existing experiment. This script
does not run a new decoder or assume a fixed lifetime for live charges.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np

from .walk_hierarchy import deadline, levels
from .walk_program import PAIRS, SLOTS, sequence

ROOT = Path(__file__).resolve().parents[1]


def _fields(mask):
    """Iterate set variables in a parity. Bit zero represents constant one."""
    mask >>= 1
    while mask:
        v = mask & -mask
        i, j = divmod(v.bit_length() - 1, 14)
        yield i + 1, j
        mask -= v


def _value(expr, record):
    return sum(((q & record).bit_count() & 1) << i for i, q in enumerate(expr))


def follow(rows):
    """Propagate exact GF(2) expressions on a fixed adaptive prefix.

    The meter has folded pair, injection, and readout byproducts into
    their destination slots. Need-S is sampled before the T updates X.
    A later measurement or an earlier branch change invalidates a prefix.
    """
    x, z = [0] * 5, [0] * 5
    y = need = 0
    checks = [0] * 4
    record = 1
    branch = []
    for i, (request, row) in enumerate(zip(sequence(), rows, strict=True), 1):
        op = row["template"]
        selected = request.name
        if selected == "FIX":
            selected = "S" if _value([need], record) else "DUMP"
        elif selected == "EXIT":
            selected = "REJECT" if _value(checks, record) else "ACCEPT"
        elif selected == "WAIT":
            selected = "WAIT_OUT" if request.wait_for == "CHECK" else "WAIT+Y"
        if op != selected or row["lap"] != i:
            raise ValueError(f"invalid decision at lap {i}")
        reg = [1 << (1 + 14 * (i - 1) + j) for j in range(14)]
        if len(row["decoded"]) != 14:
            raise ValueError("expected 14 folded packet bits")
        record |= sum(q * b for q, b in zip(reg, row["decoded"], strict=True))
        if op in PAIRS:
            c = int(op[-1])
            t = c + 1
            if op.startswith("SWAP"):
                x[c], x[t] = x[t], x[c]
                z[c], z[t] = z[t], z[c]
            else:
                if op.startswith("XC"):
                    c, t = t, c
                x[t] ^= x[c]
                z[c] ^= z[t]
        if op == "T":
            need = x[4] ^ reg[10]
            branch.append((i, "FIX", [need]))
        if op == "WAIT+Y":
            y = reg[13]
        if op == "S":
            z[4] ^= x[4] ^ reg[10] ^ y
        if op in ("S", "DUMP"):
            need = y = 0
        for j in range(5):
            if op != "INIT" and (op not in ("WAIT_OUT", "CHECK", "ACCEPT") or not j):
                x[j] ^= reg[j]
            if op not in ("WAIT_OUT", "CHECK", "ACCEPT") or not j:
                z[j] ^= reg[5 + j]
        if op == "CHECK":
            checks = [z[j] ^ reg[9 + j] for j in range(1, 5)]
            branch.append((i, "EXIT", checks))
            x = [x[0] ^ 1, 0, 0, 0, 0]
            z = [z[0], 0, 0, 0, 0]
        if op == "REJECT":
            x = z = [0] * 5
        actual = (
            _value(x, record),
            _value(z, record),
            _value(checks, record),
            _value([need], record),
        )
        expected = tuple(row[k] for k in ("x", "z", "checks", "need_s"))
        if actual != expected:
            raise ValueError(f"{i} {op} expected {expected} got {actual}")
    branch.append((len(rows), "REPLY", [x[0], z[0]]))
    return branch, record


def masks(rows):
    """List XOR support per decision, grouped into 14-bit lap masks."""
    decisions, record = follow(rows)
    out = []
    for lap, consumer, terms in decisions:
        lists = []
        for expr in terms:
            by_lap = {}
            for source, bit in _fields(expr):
                by_lap[source] = by_lap.get(source, 0) | (1 << bit)
            lists.append(dict(one=expr & 1, packets=by_lap))
        out.append(
            dict(producer=lap, consumer=consumer, value=_value(terms, record), support=lists)
        )
    return out


def raw_taps(d):
    """Audit the last measurement contributing to each raw decision bit."""
    from .walk_meter_rtl import _wiring

    out = {}
    for name, fields in (("T", [10]), ("CHECK", range(10, 14)), ("WAIT+Y", [13]), ("SWAP3", [4])):
        out[name] = {}
        for r, (_, packet) in enumerate(_wiring(d, name)):
            for j in fields:
                if packet[j]:
                    out[name][j] = r
        if len(out[name]) != len(fields):
            raise ValueError("missing packet support")
    return out


def station(d, delay):
    """Fixed-delay sensitivity budget. All times are comparison edge indices.

    delay includes further comparisons, logic, routing, reduction and any
    queueing after the specified end edge. A FIX or EXIT must receive every
    dependency by capture. No guarantee of such a decoder is assumed.
    """
    if delay < 0 or d < 5 or not d % 2:
        raise ValueError("expected nonnegative delay and odd d>=5")
    pitch = 2 * d + 2
    w = SLOTS * pitch
    guard = w // 2 + 8
    out = {}
    for label, last in (("T", 2 * d), ("CHECK", d - 1), ("full_packet", w - 1)):
        gap = last + delay + guard
        waits = max(1, (gap + w - 1) // w - 1)
        out[label] = dict(
            last=last,
            available=2 * w - guard - last,
            minimum_start_gap=gap,
            pitch_count=(gap + pitch - 1) // pitch,
            wait_laps=waits,
        )
    # On ACCEPT the receiver must protect D0 until a downstream consumer
    # can use its tagged frame. The DOUT latch is two edges before reply.
    return dict(
        d=d,
        pitch=pitch,
        width=w,
        guard=guard,
        delay=delay,
        items=out,
        reply_margin=w - 1 - delay,
        split_laps=124 + 15 * (out["T"]["wait_laps"] - 1) + out["CHECK"]["wait_laps"] - 1,
        whole_laps=124 + 16 * (out["full_packet"]["wait_laps"] - 1),
    )


def closed_proxy(d):
    """Use the closed-memory bound as a *hypothetical* latency input."""
    layout = levels(d)
    period = 10 * layout[-1].stride
    worst = max(deadline(layout, i) - i for i in range(period))
    # Reserve one period for the last update and one for registration.
    return dict(top_stride=layout[-1].stride, closed_worst=worst, model=station(d, worst + 2))


def timing(ticks, d, budget, capacity):
    """Replay only the old variable-cost measurements. No clock stretching.

    Relative to the first row, packet j (one-based) finishes at row jW+d−1.
    Capture at the first slow edge on or after this completion, at most once
    per slow edge. Apply the packet one edge later. This needs a retimed
    frame tracker with a small FIFO of raw signs and tags.
    """
    ticks = np.asarray(ticks)
    w = 14 * (d + 1)
    names = [x.name for x in sequence()]
    n = len(names)
    if (
        ticks.ndim != 2
        or ticks.shape[1] != n * w + d
        or np.min(ticks) <= 0
        or budget < 1
        or capacity < 0
    ):
        raise ValueError("expected positive clocks per row on a complete batch")
    cum = ticks.cumsum(axis=1, dtype=np.int64)
    t = np.arange(ticks.shape[1])
    end = cum + np.maximum.accumulate(t * budget - (cum - ticks), axis=1)
    rows = (end + budget - 1) // budget
    # Row i must have completed by the arrival of row i+Q+1, if it exists.
    q = np.maximum(0, np.minimum(rows, len(t)) - t - 1).max(axis=1)
    lap = np.arange(1, n + 1)
    at = rows[:, lap * w + d - 1]
    capture = np.maximum.accumulate(at - lap, axis=1) + lap
    due = lap * w + w // 2 - 8
    late = at > due
    retimed = capture > due
    fix = retimed[:, np.array(names) == "T"].any(axis=1)
    exit_ = retimed[:, np.array(names) == "CHECK"].any(axis=1)
    # Keep the reply fixed. Capturing the final signed packet two edges
    # before the start of DOUT leaves one register edge for the frame.
    reply = capture[:, -1] > (n + 1) * w - 2
    fifo = q > capacity
    # A separate tag and raw sign vector is produced once per lap at
    # lap*W, retained through capture. Count coincident transfers conservatively.
    retained = np.maximum(0, np.minimum(capture // w, n) - lap + 1)
    missed = Counter(names[j] for j in np.where(late)[1])
    result = dict(
        jobs=len(ticks),
        budget=budget,
        capacity=capacity,
        current=int((late.any(axis=1) | fifo).sum()),
        late_packet_instances=dict(missed),
        retimed=int((fix | exit_ | reply | fifo).sum()),
        fix=int(fix.sum()),
        exit=int(exit_.sum()),
        reply=int(reply.sum()),
        fifo=int(fifo.sum()),
        peak_waiting=int(q.max()),
        max_tags=int(retained.max()),
    )
    if len(ticks) == 1:
        result["late"] = [
            dict(
                lap=int(j + 1),
                request=names[j],
                ticks_late=int(end[0, (j + 1) * w + d - 1] - budget * due[j]),
            )
            for j in np.flatnonzero(late[0])
        ]
        result["tightest_decision_margin"] = int(
            (due - capture[0])[np.isin(names, ["T", "CHECK"])].min()
        )
    return result


def report(root=ROOT):
    rtl = root / "build/walk-rtl/reconsider7"
    tapes = []
    for name, rate in (("bounded7", 230), ("reject7", 236), ("quiet7", 14)):
        rec = json.loads((root / f"build/failure/{name}.json").read_text())
        rows = rec["first"]["trace"][:124]
        schedule = masks(rows)
        tape = json.loads((rtl / name / "ticks.json").read_text())
        first = timing([tape], 7, rate, 64)
        for packet in first["late"]:
            packet["template"] = rows[packet["lap"] - 1]["template"]
        tapes.append(dict(seed=rec["seed"], choices=[s["value"] for s in schedule], replay=first))
        if name == "reject7":
            tapes[-1]["slower"] = timing([tape], 7, 220, 128)
        if name == "bounded7":
            example = schedule
    stats = []
    for file, cases in [("high", [(250, 64), (250, 81), (300, 64)]), ("low", [(150, 8)])]:
        with np.load(rtl / f"{file}.npz") as z:
            run = json.loads(str(z["report"]))
            service = z["service"]
        if service[:, :, 1].max() > 64:
            raise ValueError("working set overflow")
        for budget, cap in cases:
            stats.append(
                dict(seed=run["seed"], p=run["p"], **timing(service[:, :, 0], 7, budget, cap))
            )
    return dict(
        scope="Recorded packet algebra and prior variable clock costs. Closed-memory delays are illustrative inputs, not surgery guarantees.",
        raw={d: raw_taps(d) for d in (3, 5, 7)},
        recordings=tapes,
        batch=stats,
        illustration=[closed_proxy(d) for d in (5, 7, 9, 13, 17, 19, 25, 33)],
        support_seed_41271=example,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    s = json.dumps(report(), indent=2)
    if args.save:
        args.save.write_text(s + "\n")
    else:
        print(s)
