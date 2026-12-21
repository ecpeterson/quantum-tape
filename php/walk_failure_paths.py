"""Localize matching/rolling disagreements on the *same* factory trajectory.

Count completely contained disagreement components, keeping all other
paths fixed. The resulting frame difference is a diagnostic toggle, never
an instruction used to resample a different branch from the same record.
"""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from .walk_dual import DualMachine, Rolling
from .walk_failure import blocks, words
from .walk_logical import _permutations
from .walk_noisy import Machine
from .walk_program import PAIRS


class Logged(DualMachine):
    def rolling(self, g, stats):
        self.paths = defaultdict(list)
        line = Rolling(g, stats)

        def log(kind, a, b, m, word):
            while word:
                bit = word & -word
                self.paths[bit.bit_length() - 1].append((a, b, m, kind))
                word ^= bit

        line.trace = log
        return line


def components(paths, edges, labels, lo, hi, details):
    # Each path has its own exit. Treating the boundary as one vertex
    # would merge unrelated regions on opposite sides of the device.
    parent = {}

    def root(v):
        while parent[v] != v:
            parent[v] = parent[parent[v]]
            v = parent[v]
        return v

    touched = []
    for a, b, m, kind in paths:
        if lo <= a < hi or lo <= b < hi:
            touched.append((a, b, m, kind))
    mask = 0
    for a, b in edges:
        tag = labels.get((a, b), 0)
        mask ^= tag
        if lo <= a < hi or lo <= b < hi:
            touched.append((a, b, tag, None))
    for a, b, m, k in touched:
        parent.setdefault(a, a)
        if b >= 0:
            parent.setdefault(b, b)
            parent[root(b)] = root(a)

    delta = defaultdict(int)
    skip = set()
    for a, b, m, k in touched:
        v = root(a)
        if a < lo or a >= hi or (b >= 0 and not lo <= b < hi):
            skip.add(v)
        delta[v] ^= m
    change = 0
    for v, m in delta.items():
        if v in skip or not (m & 31):
            continue
        group = [(a, b, k) for a, b, _, k in touched if root(a) == v]
        if m & ~31:
            raise ValueError("mixed frame in ordinary walking")
        # Check closure of the occupied endpoints before swapping paths.
        degree = Counter(u for a, b, _ in group for u in (a, b) if u >= 0)
        if any(n % 2 for n in degree.values()):
            raise ValueError("unclosed component")
        types = Counter(k for _, _, k in group if k)
        details["components"] += 1
        if types["double"]:
            details["with_double"] += 1
        if types["wave"] + types["wide_exit"]:
            details["with_promotion"] += 1
        if types["hint"]:
            details["with_hint"] += 1
        if types["exit"] == 2 and sum(types.values()) == 2:
            details["two_exits_only"] += 1
        change ^= m
    return mask, change


def audit(directory):
    report = json.loads((directory / "report.json").read_text())
    d, shots = report["d"], report["shots"]
    with np.load(directory / "reference.npz") as ref:
        ends, packets = ref["ends"], ref["packets"]
    dual = Logged(d, 0.001, 0.0001, 0)
    matcher = Machine(d, 0.001, 0.0001, 0)
    edge_masks = {}
    history = Counter()
    gamma = Counter()
    carry = np.zeros((shots, 0), np.uint8)
    delta = np.zeros(shots, np.uint8)
    earlier = np.zeros(shots, bool)
    per_lap = []
    for lap in range(1, 120):
        live = (ends == 0) | (ends >= lap)
        if not live.any():
            break
        change = np.zeros(shots, np.uint8)
        next_carry = None
        with np.load(directory / f"{lap}.npz") as data:
            op = str(data["op"])
            if op in PAIRS:
                delta = _permutations(op)[0][delta]
            if op == "T":
                flipped = (delta >> 4).astype(bool)
                same = live & (ends != lap)
                here = live & (ends == lap)
                history["diverged"] += int(here.sum())
                history["toggled_at_divergence"] += int((here & flipped).sum())
                history["toggled_here_no_earlier"] += int((here & flipped & ~earlier).sum())
                history["toggled_earlier"] += int((here & earlier).sum())
                earlier |= flipped & same
            # X changes after the last T cannot be causal for its request.
            if lap == 119:
                break
            for key, nxt, out, ids, events in blocks(data):
                select = live[ids]
                if not select.any():
                    continue
                ids = ids[select]
                events = events[select]
                answers = dual.decode_rows(key, nxt, events, out, ids)
                np.testing.assert_array_equal(words(answers[:, :14]), data["pred"][ids])
                events[:, : carry.shape[1]] ^= carry[ids]
                other = matcher.decode(key, nxt, events, out)
                np.testing.assert_array_equal(words(other[:, :14]), packets[lap - 1, ids])
                if next_carry is None:
                    next_carry = np.zeros((shots, out), np.uint8)
                next_carry[ids] = other[:, 14:][:, ::-1]
                g = dual.make_decoder(key, nxt)
                graph = matcher.make_decoder(key, nxt)
                if (key, nxt) not in edge_masks:
                    labels = {}
                    for a, b, e in graph.edges():
                        m = sum(1 << i for i in e["fault_ids"] if i < 14)
                        if m:
                            if b is None:
                                b = -1
                            labels[a, b] = labels[b, a] = m
                    edge_masks[key, nxt] = labels
                labels = edge_masks[key, nxt]
                lo, hi = g.cuts[4 * d], g.cuts[g.a.nt - (2 * d + 2)]
                history["compared_laps"] += len(ids)
                for lane, i in enumerate(ids):
                    edges = graph.decode_to_edges_array(events[lane]).tolist()
                    mask, change[i] = components(dual.paths[lane], edges, labels, lo, hi, gamma)
                    if mask != packets[lap - 1, i]:
                        raise ValueError((lap, i, mask, packets[lap - 1, i]))
            delta ^= change
            carry = next_carry
            per_lap.append((lap, op, int(np.count_nonzero(change))))
    return dict(
        d=d,
        region=[4 * d, (7 - 1) * (2 * d + 2) - 1],
        shots=shots,
        prefix=dict(history),
        walking=dict(gamma),
        laps=per_lap,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    print(json.dumps(audit(p.parse_args().directory), indent=2))
