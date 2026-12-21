"""Probe the continuous decoder on ordinary walking, without any surgery.

    python -m php.walk_dual_witness > docs/walk-dual-witness.json

For counts, draw one CSS projection of the noisy D0 lap with Stim. Standalone
faults below are additionally injected in the full physical five-slot circuit.
Only detector hits enter decoding. A sampled projected edge is not an
identification of the physical gate that failed.
"""

import argparse
import json
from collections import Counter

import numpy as np
import pymatching
import stim

from .walk_dual import Join, Rolling, _unpack
from .walk_faults import slab
from .walk_gate_audit import stretch
from .walk_noisy import Machine

WAIT = ("WAIT", False, "")
P = 0.001

# Tick (first reset tick=1), physical gate, sites. X on the first listed
# site, immediately after the indicated gate. These are distinct channels
# within each example. Found using walk_surgery_distance._edges.
EXAMPLES = {
    "two_exits": (
        (298, "CX", (363, 306)),
        (298, "CX", (476, 419)),
        (298, "CX", (589, 532)),
    ),
    "ignored_hint": (
        (278, "CX", (533, 477)),
        (283, "R", (420,)),
        (296, "CX", (140, 195)),
    ),
    "six_hits": (
        (435, "CX", (430, 375)),
        (439, "R", (320,)),
        (441, "CX", (654, 711)),
    ),
}


def _injected(c, ticks, path):
    out = stim.Circuit()
    previous = 0
    for tick, gate, sites in path:
        start, end = ticks[tick - 1] + 1, ticks[tick]
        found = False
        for op in c[start:end]:
            if op.name == gate:
                qs = tuple(q.value for q in op.targets_copy())
                if any(qs[i : i + len(sites)] == sites for i in range(0, len(qs), len(sites))):
                    found = True
                    break
        if not found or end < previous:
            raise ValueError("witness does not correspond to these gates")
        out += c[previous:end]
        previous = end
        out.append("X_ERROR", [sites[0]], 1.0)
    out += c[previous:]
    det, obs = out.compile_detector_sampler(seed=17).sample(1, separate_observables=True)
    m = sum(1 << j for j in np.flatnonzero(obs[0]).tolist())
    # The Z preparation suppresses the first X interface rows.
    return [i + 5 * (7 * 7 - 1) // 2 for i in np.flatnonzero(det[0]).tolist()], m


def examples():
    """Compare the real decoder and its matching reference on physical triples."""
    c = stretch(7, "Z", ("WAIT",))
    ticks = [i for i, op in enumerate(c) if op.name == "TICK"]
    g = Join(7, WAIT, WAIT)
    reference = Machine(7, P, P / 10, 17)
    result = {}
    for name, path in EXAMPLES.items():
        faults = []
        hits = set()
        truth = 0
        for fault in path:
            part, mask = _injected(c, ticks, [fault])
            hits.symmetric_difference_update(part)
            truth ^= mask
            faults.append(
                dict(fault=fault, hits=part, positions=[g.pos[v] for v in part], mask=mask)
            )
        actual, mask = _injected(c, ticks, path)
        if actual != sorted(hits) or truth != mask:
            raise ValueError("injection failed to superpose")
        record = np.zeros((1, g.end), dtype=np.uint8)
        record[0, actual] = 1
        matching = reference.decode(WAIT, WAIT, record, len(g.a.outgoing))[0]
        matched = sum(1 << j for j in np.flatnonzero(matching).tolist())
        f = Rolling(g, Counter())
        trace = []
        first = min(g.pos[v][0] for v in hits)
        for t in range(g.a.nt + g.d):
            f.push({v: 1 for v in actual if g.pos[v][0] == t})
            if first <= t <= max(g.pos[v][0] for v in hits) + g.d:
                trace.append(
                    dict(
                        round=t,
                        pending=sorted(f.q),
                        hints={v: sorted(h) for v, h in f.hints.items()},
                        promoted=sorted(f.up),
                        x0=f.pred[0],
                    )
                )
        predicted = sum(b << i for i, b in enumerate(f.pred))
        if matched != truth or predicted == truth or f.up or f.q:
            raise ValueError("standalone witness did not reproduce")
        result[name] = dict(
            faults=faults,
            hits=actual,
            actual=truth,
            rolling=predicted,
            matching=matched,
            trace=trace,
        )
    return result


def _projection(g, bit):
    """Keep D0 and a single CSS projection. Turn off noise in both guards."""
    d = g.d
    c = slab(d, WAIT, P, P / 10)
    out = stim.Circuit()
    tick = v = 0
    ids = []
    for op in c:
        if op.name == "TICK":
            tick += 1
        if op.name == "DETECTOR":
            _, x, y = g.pos[v]
            v += 1
            if x > d or (x + y) % 2 != int(bit == 5):
                continue
            ids.append(v - 1)
        elif op.name == "OBSERVABLE_INCLUDE":
            if op.gate_args_copy() == [bit]:
                out.append("OBSERVABLE_INCLUDE", op.targets_copy(), 0)
            continue
        elif not d <= (tick - 1) // 6 < g.a.nt - d:
            if op.name in ("X_ERROR", "Z_ERROR", "DEPOLARIZE1", "DEPOLARIZE2"):
                continue
            if op.name in ("M", "MX"):
                out.append(op.name, op.targets_copy())
                continue
        out.append(op)
    dem = out.detector_error_model()
    signatures = []
    for er in dem:
        if er.type != "error":
            continue
        vs = tuple(ids[x.val] for x in er.targets_copy() if x.is_relative_detector_id())
        mask = int(any(x.is_logical_observable_id() for x in er.targets_copy()))
        if len(vs) not in (1, 2) or any(not d <= g.pos[u][0] <= g.a.nt - d for u in vs):
            raise ValueError("not an isolated projected edge")
        known = g.bound[vs[0]] if len(vs) == 1 else g.near[vs[0]][vs[1]]
        if mask << bit != known:
            raise ValueError("inconsistent physical sign")
        signatures.append((vs, mask))
    return dem, ids, signatures


class _Observe(Rolling):
    """Collect a second copy of every promotion without changing any choices."""

    def __init__(self, g, bit):
        super().__init__(g, Counter())
        self.bit = bit
        self.front = 0
        self.pool = {}

    def _front(self, r):
        before = self.pred[self.bit]
        super()._front(r)
        self.front ^= before ^ self.pred[self.bit]
        for v, b in self.up.items():
            if self.g.pos[v][0] == r:
                self.pool[v] = b


def _replay(g, bit, parts):
    hits = set()
    mask = 0
    for vs, m in parts:
        hits.symmetric_difference_update(vs)
        mask ^= m
    if not hits:
        return mask, 0, 0
    start = min(g.pos[v][0] for v in hits)
    last = max(g.pos[v][0] for v in hits)
    rows = {}
    for v in hits:
        rows.setdefault(g.pos[v][0], {})[v] = 1
    f = Rolling(g, Counter())
    f.t = start
    for t in range(start, last + g.d + 1):
        f.push(rows.get(t, {}))
        if t >= last and not f.q and not f.up:
            break
    return mask ^ f.pred[bit], len(hits), f.stats["promotions"]


def _reduce(g, bit, parts):
    """Greedy deletion in DEM order. Certify single-deletion minimality only."""
    while True:
        for j in range(len(parts)):
            smaller = parts[:j] + parts[j + 1 :]
            if _replay(g, bit, smaller)[0]:
                parts = smaller
                break
        else:
            break
    wrong, n, p = _replay(g, bit, parts)
    if not wrong:
        raise ValueError("failure did not survive replay")
    return len(parts), n, p


def trial(d, bit, shots):
    if d not in (5, 7) or bit not in (0, 5) or shots < 1:
        raise ValueError("use d=5 or 7, D0 bit 0 or 5 and positive shots")
    g = Join(d, WAIT, WAIT)
    dem, ids, sigs = _projection(g, bit)
    matcher = pymatching.Matching.from_detector_error_model(dem)
    seed = 10000 * d + bit
    sampler = dem.compile_sampler(seed=seed)
    failures = Counter()
    by_size = Counter()
    triple_hits = Counter()
    triple_promotions = Counter()
    taken = 0
    while taken < shots:
        count = min(10000, shots - taken)
        ds, obs, edges = sampler.sample(count, return_errors=True, bit_packed=True)
        actual = obs[:, 0]
        all_hit = matcher.decode_batch(ds, bit_packed_shots=True)[:, 0]
        plane = np.unpackbits(ds, axis=1, count=len(ids), bitorder="little")
        packed = np.packbits(plane.T, axis=1, bitorder="little")
        hits = {v: int.from_bytes(r, "little") for v, r in zip(ids, packed, strict=True) if r.any()}
        line = _Observe(g, bit)
        line.advance(hits)
        if (
            line.up
            or line.q
            or sum(b.bit_count() for b in line.pool.values()) != line.stats["promotions"]
        ):
            raise ValueError("promotion ledger failed")
        raw, front = _unpack([line.pred[bit], line.front], count).T
        # Counterfactual: retain every front decision and match all
        # its leftovers jointly, even across arbitrarily many rounds.
        index = {v: i for i, v in enumerate(ids)}
        residual = np.zeros_like(plane)
        for v, b in line.pool.items():
            residual[:, index[v]] = _unpack([b], count)[:, 0]
        pooled = front ^ matcher.decode_batch(residual)[:, 0]
        rolling_wrong = raw != actual
        matched_wrong = all_hit != actual
        pool_wrong = pooled != actual
        counts = {
            "detectors": int(plane.sum()),
            "promotions": line.stats["promotions"],
            "promoted_shots": int(residual.any(axis=1).sum()),
            "rolling_wrong": int(rolling_wrong.sum()),
            "matching_wrong": int(matched_wrong.sum()),
            "pooled_wrong": int(pool_wrong.sum()),
            "rolling_wrong_without_promotions": int((rolling_wrong & ~residual.any(axis=1)).sum()),
            "pooled_rescues": int((rolling_wrong & ~pool_wrong).sum()),
            "pooled_new_errors": int((pool_wrong & ~rolling_wrong).sum()),
            "matching_rescues": int((rolling_wrong & ~matched_wrong).sum()),
            "matching_new_errors": int((matched_wrong & ~rolling_wrong).sum()),
        }
        failures.update(counts)
        for i in np.flatnonzero(rolling_wrong):
            active = np.flatnonzero(np.unpackbits(edges[i], bitorder="little"))
            parts = [sigs[j] for j in active]
            # Verify the hidden edge stream's exact projection on each
            # failed shot before using it to identify a smaller witness.
            syndrome = {ids[j] for j in np.flatnonzero(plane[i])}
            expected = int(actual[i])
            for vs, m in parts:
                syndrome.symmetric_difference_update(vs)
                expected ^= m
            if syndrome or expected:
                raise ValueError("sampled edge stream and observed syndrome disagree")
            size, n, p = _reduce(g, bit, parts)
            by_size[size] += 1
            if size == 3:
                triple_hits[n] += 1
                triple_promotions[p] += 1
        taken += count
    return dict(
        d=d,
        bit=bit,
        readout="X" if bit == 5 else "Z",
        seed=seed,
        shots=shots,
        noisy_rounds=g.a.nt - 2 * d,
        **failures,
        reduced_edges=dict(sorted(by_size.items())),
        triple_hits=dict(sorted(triple_hits.items())),
        triple_promotions=dict(sorted(triple_promotions.items())),
    )


def report(shots):
    return dict(
        examples_scope="d=7, five-slot physical WAIT with Z preparation/readout. Fault = [tick, gate, wires], X after gate on first wire. Hit IDs count both axes at input. Positions are co-moving [round, x, y]. Compare the factory rolling decoder and full-window matching. Both receive quiet continuation.",
        examples=examples(),
        sample_scope="Individual D0 CSS projections in a WAIT lap. First and last d rounds are noiseless. Gate probability .001, occupied idle probability .0001. Identical hits per trial. Pooled replaces only the upper rule with offline matching over all promotions. Matching sees all hits. Sectors sampled independently.",
        reduction="After scoring, greedily delete sampled Stim projected edges in DEM order while retaining the wrong sign. Stop only when every single deletion repairs the failure. This gives no guarantee of global minimality or physical gate attribution. Histograms for size three describe the reduced input.",
        trials=[trial(d, bit, shots) for d in (5, 7) for bit in (0, 5)],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shots", type=int, default=25000)
    args = parser.parse_args()
    print(json.dumps(report(args.shots), indent=2))
