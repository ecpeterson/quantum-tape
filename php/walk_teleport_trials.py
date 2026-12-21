"""Paired circuit-level measurements. Runs do not use the selected example shots.

python -m php.walk_teleport_trials main
python -m php.walk_teleport_trials controls
python -m php.walk_teleport_trials paths
python -m php.walk_teleport_trials factory
python -m php.walk_teleport_trials prefixes
"""

import argparse
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
from random import Random

import stim

from .walk_teleport import Experiment
from .walk_teleport_factory import batch_prefixes, factory_prefix, handoff_pair

ROOT = Path(__file__).resolve().parents[1]


def draws(e, p, seed, n):
    """Keep each pair of suffixes within a single physical sampling batch."""
    a = e.base.circuit.annotated(p)
    b = None if e.identity else e.other.circuit.annotated(p)
    from .walk_stream_inputs import _samples

    rng = Random(seed)
    for start in range(0, n, 64):
        size = min(n - start, 64)
        physical_seed = rng.getrandbits(62)
        primary = _samples(a, physical_seed, size)
        if b is None:
            yield from (((row,), None) for row in primary)
            continue
        alternative = _samples(b, physical_seed, size)
        cut = len(e.early.pos)
        for pa, pb in zip(primary, alternative, strict=True):
            if (pa[1] ^ pb[1]) & 1 or (
                [u for u in pa[0] if u < cut] != [u for u in pb[0] if u < cut]
            ):
                raise ValueError("branch coupling failed")
            yield (pa, pb), rng.getrandbits(1)


def accumulate(counts, res):
    counts["shots"] += 1
    counts["hits"] += res["hit_count"]
    counts["physical_winners"] += res["filtered"]
    for r, k in enumerate(res["stages"]):
        counts[f"radius_{2 << r}"] += k
    if res["decision"] is not None:
        counts["S"] += int(res["decision"])
        counts["selector_changes"] += int(res["raw"] != res["decision"])
        counts["selector_disagreements"] += int(res["truth"] != res["decision"])
    if res["pending"]:
        counts["pending"] += 1
    elif res["factory"] and not res["factory"]["accepted"]:
        counts["rejected"] += 1
    else:
        counts["scored"] += 1
        counts["wrong"] += int(res["fidelity"] < 1 - 1e-9)
        counts["loss"] += 1 - res["fidelity"]
        for key in ("xx", "xy", "zz"):
            counts[key + "_sum"] += res[key]


def measure(e, p, seed, n, pairs=0, factory=False, batch=False):
    counts, plain = Counter(), Counter()
    other = replace(e, filtered=False)
    prefixes = batch_prefixes(e.d, p, seed + 1, n) if batch else None
    for i, (samples, coin) in enumerate(draws(e, p, seed, n)):
        prefix = (
            (next(prefixes) if batch else factory_prefix(e.d, p, seed + 1 + i)) if factory else None
        )
        result = e.run(samples, coin, factory=prefix)
        accumulate(counts, result)
        if factory and result["factory"]["accepted"]:
            counts["accepted_bad_resource"] += int(result["factory"]["fidelity"] < 1 - 1e-9)
            counts["lost_after_good_resource"] += int(
                result["factory"]["fidelity"] >= 1 - 1e-9 and result.get("fidelity", 0) < 1 - 1e-9
            )
        if i < pairs:
            baseline = other.run(samples, coin, factory=prefix)
            accumulate(plain, baseline)

            def failed(s):
                return s.get("fidelity", 0) < 1 - 1e-9

            if failed(baseline) != failed(result):
                plain["helped" if failed(baseline) else "hurt"] += 1
    m = e.base
    return dict(
        distance=e.d,
        links=e.links,
        reference=e.reference,
        identity=e.identity,
        factory=factory,
        factory_filter=e.filtered if factory else None,
        batched=batch,
        p=p,
        seed=seed,
        comparisons=len(m.circuit.frames),
        detectors=len(m.pos),
        scales=m.scales,
        ready=None if e.identity else e.ready,
        deadline=None if e.identity else 12 * m.circuit.pitch,
        decoder="filter + boxes" if e.filtered else "boxes",
        results=counts,
        paired_unfiltered=plain,
    )


def forced(d):
    e = Experiment(d)
    plain = replace(e, filtered=False)
    f = factory_prefix(d, 0, 123)
    f0, r0 = handoff_pair(f, e.base.circuit)
    _, r1 = handoff_pair(f, e.other.circuit)
    return dict(
        distance=d,
        accept_hits=f0.slabs[-1].hits,
        accept_mask=f0.slabs[-1].mask,
        draws=(r0, r1),
        branches=[e.run((r0, r1), coin, factory=f0) for coin in (0, 1)],
        boxes_only=[plain.run((r0, r1), coin, factory=f0) for coin in (0, 1)],
    )


def suite(name):
    if name == "main":
        for d in (3, 5, 7):
            e = Experiment(d)
            for p in (3e-5, 1e-4):
                yield measure(e, p, 20261219, 256, 32)
            yield forced(d)
            if d == 7:
                yield measure(replace(e, filtered=False), 1e-5, 120, 6, factory=True)
    if name == "factory":
        e = Experiment()
        yield measure(e, 1e-5, 120, 6, factory=True)
        for p in (1e-5, 3e-5, 1e-4):
            yield measure(e, p, 83197, 32, factory=True, batch=True)
    if name == "prefixes":
        # Keep the batch sizes and seeds of the full sweep, even though
        # we only need the first member for this slower independent check.
        e = Experiment()
        for p in (1e-4, 3e-5, 1e-5):
            f = next(batch_prefixes(7, p, 83198, 32))
            samples, coin = next(draws(e, p, 83197, 32))
            yield dict(p=p, result=e.run(samples, coin, factory=f, verify=True))
    if name == "paths":
        for length in (1, 3):
            yield measure(Experiment(7, links=length), 1e-4, 20261219, 256)
    if name == "controls":
        for e in (
            Experiment(5, identity=True),
            Experiment(5, reference="ideal"),
            Experiment(7, identity=True),
            Experiment(7, reference="ideal"),
        ):
            yield measure(e, 1e-4, 20261219, 128)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=("main", "paths", "controls", "factory", "prefixes"))
    args = parser.parse_args()
    result = dict(stim=stim.__version__, rate="gate p, readout p, occupied idle p/10", rows=[])
    for row in suite(args.suite):
        print(json.dumps(row), flush=True)
        result["rows"].append(row)
    (ROOT / "docs" / f"walk-teleport-{args.suite}.json").write_text(
        json.dumps(result, indent=2) + "\n"
    )
