"""Check both physical fault projections across factory routing handoffs.

    python -m php.walk_dual_audit > docs/walk-dual-audit.json

Run against the continuous six-lap physical circuit, with one WAIT so the
first CX also has a predecessor. Physical signatures and exact final signs
come from backwards Pauli propagation, independently of the decoder graph.
"""

import json
from collections import Counter, defaultdict
from dataclasses import dataclass

from .walk_dual import MASK, WIDTH, Join, Rolling, forward
from .walk_gate_audit import ROUTE, stretch
from .walk_program import SLOTS
from .walk_surgery import flip
from .walk_surgery_distance import _edges
from .walk_syndrome import _plan

OPS = ("WAIT", *ROUTE)


def _key(op):
    return op, False, ""


@dataclass
class Reference:
    starts: list
    clocks: list
    rows: dict


def projected(d, basis, ops=OPS):
    """Map scored circuit detectors back to the real open-stream row numbers."""
    c = stretch(d, basis, ops)
    starts, clocks, numbered = [], [], []
    width = SLOTS * (2 * d + 2)
    for lap, op in enumerate(ops):
        starts.append(len(clocks))
        for t, group in enumerate(_plan(d, *_key(op)).rounds):
            for kind, axis, _ in group.labels:
                if lap or kind != "interface" or axis == basis:
                    numbered.append(len(clocks))
                clocks.append(lap * width + t)
    if len(numbered) + 5 * (d * d - 1) // 2 != c.num_detectors:
        raise ValueError("lost detector at a floating input or scored output")

    rows = defaultdict(dict)
    for i, j, mask in _edges(c, basis)[0]:
        if i < 0:
            raise ValueError("silent physical fault")
        if i >= len(numbered):
            continue  # scoring comparisons
        vs = (numbered[i],) if j < 0 else (numbered[j], numbered[i])
        t = min(clocks[v] for v in vs)
        if max(clocks[v] for v in vs) > t + 1:
            raise ValueError("physical edge spans more than one clock")
        tag = mask << (5 if basis == "X" else 0)
        if rows[t].setdefault(vs, tag) != tag:
            raise ValueError("parallel physical signatures disagree")
    return Reference(starts, clocks, rows)


def _expand(w, n, cols, upper):
    """Simultaneously replay the upper triangle of all first/partner lane XORs."""
    row_word = w & ((1 << n) - 1)
    rows = 0
    while row_word:
        i = (row_word & -row_word).bit_length() - 1
        rows |= 1 << (8 * cols * i)
        row_word &= row_word - 1
    repeat = int.from_bytes(w.to_bytes(cols, "little") * n, "little")
    return (((rows << (8 * cols)) - rows) ^ repeat) & upper


def _lanes(first, partners):
    """Lanes for every single or pair, including repeated signatures."""
    signatures = first if partners is None else partners
    words, truth = {}, [0] * 10
    for i, (vs, mask) in enumerate(signatures):
        for v in vs:
            words[v] = words.get(v, 0) | (1 << i)
        flip(truth, mask, 1 << i)
    n = len(first)
    if partners is None:
        return n, words, truth
    cols = (len(signatures) + 7) // 8
    limit = (1 << len(signatures)) - 1
    upper = int.from_bytes(
        b"".join(((limit >> i) << i).to_bytes(cols, "little") for i in range(n)), "little"
    )
    words = {v: _expand(w, n, cols, upper) for v, w in words.items()}
    truth = [_expand(w, n, cols, upper) for w in truth]
    return upper.bit_count(), words, truth


def _finish(mask, following):
    """Read both banks in final physical slot order after remaining gates."""
    value = mask & MASK
    tail = mask >> WIDTH
    for op in following:
        value = forward(value, op) ^ tail
        tail = 0
    if tail or value >> 10:
        raise ValueError("non-frame packet in Clifford section")
    return value


def _local(ref, g, lap, t, ops):
    """Check physical labels at one clock and renumber the hits for Join."""
    offset = ref.starts[lap]
    width = g.a.nt
    first = []
    for raw, expected in ref.rows[t].items():
        vs = tuple(v - offset for v in raw)
        for v in vs:
            if g.pos[v][0] != ref.clocks[offset + v] - width * lap:
                raise ValueError("row alignment disagrees")
        if len(vs) == 1:
            packet = g.bound.get(vs[0])
        else:
            packet = g.near[vs[0]].get(vs[1])
        if packet is None or _finish(packet, ops[lap + 1 :]) != expected:
            raise ValueError((g.key, g.following, t, vs, packet, expected))
        first.append((vs, expected))
    return first


def _handoff(old, g):
    """Bit-sliced equivalent of the per-shot state kept by DualMachine."""
    n = old.g.n
    if any(v < n for v in old.q.keys() | old.up.keys()):
        raise ValueError("nonempty old bank at handoff")
    line = Rolling(g, old.stats)
    line.t = g.d
    line.pred[:WIDTH] = old.pred[WIDTH:]
    line.q = {v - n: word for v, word in old.q.items()}
    line.up = {v - n: word for v, word in old.up.items()}
    for v, hints in old.hints.items():
        for mask, word in hints.items():
            line._hint(v - n, _finish(mask, (g.key[0],)), word & old.q[v])
    for name, words in (("live_hits", line.q.values()), ("live_frames", line.pred)):
        lanes = 0
        for word in words:
            lanes |= word
        old.stats[name] += lanes.bit_count()
    return line


def replay(g, start, following, first, partners=None, successor=None):
    """Send packed physical hits, without giving their signs to the decoder."""
    count, words, truth = _lanes(first, partners)
    rows = defaultdict(dict)
    for v, word in words.items():
        rows[g.pos[v][0]][v] = word
    stats = Counter()
    decoder = Rolling(g, stats)
    decoder.t = start

    def score(packet):
        for i, word in enumerate(packet):
            if word:
                flip(truth, _finish(1 << i, following), word)

    shift = 0
    for t in range(start, start + 4 + g.d):
        if t == g.a.nt + g.d:
            score(decoder.pred[:WIDTH])
            decoder = _handoff(decoder, successor)
            following = following[1:]
            shift = g.n
        decoder.push({v - shift: word for v, word in rows[t].items()})
        if partners is None and t == start + 2 and (decoder.q or decoder.up or decoder.hints):
            raise ValueError("single survives the front")
    if decoder.q or decoder.up or decoder.hints:
        raise ValueError("unresolved state after clearance interval")
    score(decoder.pred)
    wrong = 0
    for word in truth:
        wrong |= word
    return Counter(
        trials=count,
        wrong=wrong.bit_count(),
        promotions=stats["promotions"],
        straddling_pairs=stats["straddling_pairs"],
        live_hits=stats["live_hits"],
        live_frames=stats["live_frames"],
    )


def window(d, ref, index, ops=OPS, margin=3):
    """Inspect a launch with preceding and succeeding rounds of ordinary walking."""
    width = SLOTS * (2 * d + 2)
    results = [Counter(), Counter()]
    previous = Join(d, _key(ops[index - 1]), _key(ops[index]))
    current = Join(d, _key(ops[index]), _key(ops[index + 1] if index + 1 < len(ops) else "WAIT"))
    for lap, g, period in (
        (index - 1, previous, range(-margin, d)),
        (index, current, range(d, 3 * d + margin)),
    ):
        following = ops[lap + 1 :]
        firsts = {
            u: _local(ref, g, lap, index * width + u, ops)
            for u in range(period.start, period.stop + 2)
        }
        for u in period:
            first = firsts[u]
            partners = first + firsts[u + 1] + firsts[u + 2]
            t = (index - lap) * width + u
            for total, b in zip(results, (None, partners)):
                total.update(replay(g, t, following, first, b, current))
    return dict(op=ops[index], singles=dict(results[0]), near_pairs=dict(results[1]))


def report(d=5):
    result = dict(d=d, ops=OPS)
    for basis in "ZX":
        ref = projected(d, basis)
        result[basis] = [window(d, ref, i) for i in range(1, len(OPS))]
    result["totals"] = {
        group: dict(
            sum((Counter(row[group]) for basis in "ZX" for row in result[basis]), Counter())
        )
        for group in ("singles", "near_pairs")
    }
    for group in result["totals"]:
        for field in ("wrong", "promotions"):
            result["totals"][group].setdefault(field, 0)
    return result


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "scope": "All five data slots. First detection from 3 rounds before each launch through 3 rounds after the 3d surgery, inclusive of those six extra rounds. Partner starts 0, 1 or 2 rounds later. Include repeats.",
                "source": "Both readout settings of the six-lap physical circuit. WAIT supplies an ordinary walking predecessor to CX0. Reverse gate propagation gives sign changes at the very end of the route.",
                "unit": "Projected signatures per sector. A trial is wrong if any of the ten output frame bits differs. Counts include independent spectator memory signatures.",
                "straddling_pairs": "Number of detector pairings that connect hits on different laps.",
                "live_hits": "Trials with a pending hit at the shift of packet banks d rounds into the new lap.",
                "live_frames": "Trials with a nonzero next-lap correction at that shift.",
                "run": report(),
            },
            indent=2,
        )
    )
