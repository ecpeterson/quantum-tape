"""Map the factory T injection to the moving incoming-ZZ decoder.

    python -m php.walk_seed_ca -d 3 5 7 --shots 100000
    python -m php.walk_seed_ca -d 5 --rtl build/walk_seed_filter.sv
    python -m tests.test_walk_seed_ca

The adapter takes the actual T slab through the split, holding incoming
Z ports fixed. It projects onto only the Z detectors in D4 and the dock,
and remaps observable 10 (the ZZ sign a) to observable 0. Earlier and
later frame errors, other bases and raw-state preparation faults are
outside this individual-gate comparison.

The simulation uses the actual gate and occupied-idle noise of
walk_faults.slab for 2d+1 rounds. Each decoder gets identical shots
including silent faults. The CA is the original two-level SeamCA with
default schedule and a zero drain after split. 'filtered' uses only
the radius-four filter and flags any remaining event. 'hybrid' feeds
all residuals to the CA. 'matching' is PyMatching on these same Z-only
prefix detectors, with signed bulk edges and the more probable sign of
each boundary edge. 'wrong' excludes flagged shots. The fallback count
uses prefix matching only where that particular decoder flagged a shot.
The silent probability is the L0-only mechanism in this projected
detector error model. Some of those faults are visible to other checks
in the full lap. See test_silent_idle for a full-lap silent example.
"""

import argparse
import json
from collections import Counter, defaultdict
from math import log
from pathlib import Path
from types import SimpleNamespace

import pymatching
import stim

from .walk_ca import Schedule
from .walk_faults import slab
from .walk_inline import local, metrics, pack
from .walk_lap import compile_lap
from .walk_readout import _rows
from .walk_syndrome import _plan

KEY = ("T", False, "")


class SeedWiring:
    """Wiring, Meter and filter RTL interface in the two local frames."""

    def __init__(self, d, p=0.0001, idle=0.00001):
        before, pitch = d + 1, 2 * d + 2
        self.ring = SimpleNamespace(distance=d, before=before)
        self.hold = d
        n = before + d
        plan = _plan(d, *KEY)
        self.full = slab(d, KEY, p, idle)
        self.nin = ni = len(plan.incoming)
        # Keep the simulator's input probe and the two open Z axes.
        end = [i for i, op in enumerate(self.full) if op.name == "TICK"][6 * n]
        c = stim.Circuit()
        for op in self.full[:end]:
            if op.name != "OBSERVABLE_INCLUDE":
                c.append(op)
            elif op.gate_args_copy() == [10]:
                c.append("OBSERVABLE_INCLUDE", op.targets_copy(), 0)
        if c.num_measurements != ni + plan.rounds[n - 1].stop:
            raise ValueError("misaligned seed cut")

        self.rounds = [[] for _ in range(n)]
        self.records = [[] for _ in range(n)]
        self.loc, self.full_index = {}, []
        checks, index = [], 0
        for t, group in enumerate(plan.rounds[:n]):
            for j, ((_, basis, (x, y)), terms) in enumerate(zip(group.labels, _rows(group))):
                if basis != "Z" or x < 4 * pitch + t:
                    continue
                if not t and j < ni:
                    terms.append(j - ni)
                v = len(checks)
                checks.append([m + ni for m in terms])
                self.full_index.append(index + j)
                self.rounds[t].append(v)
                # The dock is parked d+1 sites ahead until the merge.
                park = t < before and x >= 5 * pitch + before
                self.loc[v] = (
                    (x - 4 * pitch - (before if park else t)) // 2,
                    (y - (0 if park else t % 2)) // 2,
                    t,
                )
                c.append("DETECTOR", [stim.target_rec(m - c.num_measurements) for m in checks[-1]])
            index += len(group.labels)
        a = {ni + m for m in compile_lap(d, *KEY).signs["a"]}
        c.append(
            "OBSERVABLE_INCLUDE", [stim.target_rec(m - c.num_measurements) for m in sorted(a)], 0
        )
        # The contraction on the first merge round still compares against
        # the separate patches. Include it when moving the left Z line.
        self.selected = {v for v, (x, _, t) in self.loc.items() if t <= before and x < d}
        self.raw = a.copy()
        for v in self.selected:
            self.raw ^= set(checks[v])
        used = self.raw.union(*checks)
        for t, group in enumerate(plan.rounds[:n]):
            # At t=0 only the used input Z signs precede the physical bits.
            self.records[t] = sorted(
                used.intersection(range(ni + group.start if t else 0, ni + group.stop))
            )
        self.dec = SimpleNamespace(checks=checks, circuit=c)
        self._build(c.detector_error_model())

    def _build(self, dem):
        signatures = defaultdict(dict)
        for term in dem:
            if term.type != "error":
                continue
            targets = term.targets_copy()
            ids = tuple(x.val for x in targets if x.is_relative_detector_id())
            branch = int(any(x.is_logical_observable_id() for x in targets))
            mark = branch ^ (len(self.selected.intersection(ids)) % 2)
            signatures[ids][mark] = term.args_copy()[0]
        self.neighbors, self.boundary = defaultdict(set), {}
        self.matching = pymatching.Matching()
        self.conflicts = []
        for ids, weights in signatures.items():
            if not ids:
                continue
            # The seed permits two signs for the same boundary hit. Choose
            # the likelier one for both the filter and the matching baseline.
            if len(weights) > 1:
                self.conflicts.append(
                    dict(vertices=[self.loc[v] for v in ids], by_sign=[weights[0], weights[1]])
                )
            bit = max(weights, key=weights.get)
            chance = weights[bit]
            label = bit ^ (len(self.selected.intersection(ids)) % 2)
            options = dict(weight=log((1 - chance) / chance), fault_ids={0} if label else set())
            if len(ids) == 1:
                self.boundary[ids[0]] = bit
                self.matching.add_boundary_edge(*ids, **options)
            else:
                u, v = ids
                x, y, t = self.loc[u]
                a, b, r = self.loc[v]
                if bit or abs(x - a) + abs(y - b) > 2 or abs(t - r) > 1:
                    raise ValueError("nonlocal or marked internal edge")
                self.neighbors[u].add(v)
                self.neighbors[v].add(u)
                self.matching.add_edge(u, v, **options)
        self.near, self.second = {}, {}
        for v, adj in self.neighbors.items():
            self.near[v] = adj.union(*(self.neighbors[u] for u in adj)) - {v}
            ends = {self.boundary[u] for u in adj if u in self.boundary}
            if len(ends) == 1:
                self.second[v] = ends.pop()
        self.silent_p = signatures.get((), {}).get(1, 0)
        self.silent = Counter()
        if self.silent_p:
            (error,) = self.dec.circuit.explain_detector_error_model_errors(
                dem_filter=stim.DetectorErrorModel("error(1) L0")
            )
            for loc in error.circuit_error_locations:
                self.silent[loc.instruction_targets.gate] += 1


def benchmark(d, shots=100000, p=0.0001, idle=0.00001, seed=420):
    w = SeedWiring(d, p, idle)
    sampler = w.dec.circuit.compile_detector_sampler(seed=seed)
    methods = dict(ca=(0, Schedule()), filtered=(4, None), hybrid=(4, Schedule()))
    stats = {k: Counter() for k in (*methods, "matching")}
    for start in range(0, shots, 8192):
        hits, obs = sampler.sample(min(8192, shots - start), separate_observables=True)
        (truth,) = pack(obs)
        inputs = pack(hits)
        (matched,) = pack(w.matching.decode_batch(hits))
        stats["matching"].update(metrics(matched, 0, truth))
        for k, args in methods.items():
            guess, flags = local(w, inputs, *args)
            stats[k].update(metrics(guess, flags, truth))
            stats[k]["with_matching_on_flags"] += ((truth ^ matched) & flags).bit_count() + (
                (truth ^ guess) & ~flags
            ).bit_count()
    return dict(
        d=d,
        shots=shots,
        seed=seed,
        p=p,
        idle=idle,
        detectors=len(w.loc),
        silent_probability=w.silent_p,
        silent_pauli_alternatives=w.silent,
        ambiguous=w.conflicts,
        counts=stats,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-d", type=int, nargs="+", default=[3, 5, 7])
    parser.add_argument("--p", type=float, default=0.0001)
    parser.add_argument("--idle", type=float, default=0.00001)
    parser.add_argument("--shots", type=int, default=100000)
    parser.add_argument("--seed", type=int, default=420)
    parser.add_argument("--save", type=Path)
    parser.add_argument("--rtl", type=Path, help="emit a single T decoder instead of sampling")
    args = parser.parse_args()
    if args.rtl:
        from .walk_filter_rtl import emit

        if len(args.d) != 1:
            parser.error("choose one distance for RTL")
        w = SeedWiring(args.d[0], args.p, args.idle)
        lines = [
            f"// T injection d={args.d[0]}, "
            f"p={args.p}, idle={args.idle}. Pass result XOR incoming X frame to request S.",
            "// Reset before each shot. Hold bypass stable. Send one valid row per",
            "// round while ready, then keep clocking until done. Ignore rejected shots.",
            "// Each following row maps bits[0] upwards to input stabilizer signs",
            "// (s) or physical lap measurement IDs (m), both zero-based.",
        ]
        for t, ms in enumerate(w.records):
            ids = " ".join(f"s{m}" if m < w.nin else f"m{m - w.nin}" for m in ms)
            lines.append(f"// t={t} {ids}")
        args.rtl.parent.mkdir(parents=True, exist_ok=True)
        rtl = emit(w)
        args.rtl.write_text("\n".join(lines) + "\n" + rtl[rtl.index("module walk_filter") :])
        return
    out = []
    for d in args.d:
        r = benchmark(d, args.shots, args.p, args.idle, args.seed)
        print(json.dumps(r), flush=True)
        out.append(r)
    if args.save:
        args.save.write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main()
