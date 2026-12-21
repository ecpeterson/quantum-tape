"""Two tests of the finite reach of the local decoder on walking memory.

python -m php.walk_range > docs/walk-range.json
"""

import json

import numpy as np
import pymatching
import stim

from .walk_faults import _wire, slab
from .walk_offers import Offers

KEY = ("WAIT", False, "T")


def graph(c):
    return pymatching.Matching.from_detector_error_model(
        c.detector_error_model(decompose_errors=True)
    )


def witness():
    """A contiguous four-fault chain in the top row of D0, after four steps."""
    from .walk_memory_ca import Memory
    from .walk_slices import variants

    d, t = 9, 4
    c = slab(d, KEY, 0.001, 0.0001)
    sites = [(t + x, 1) for x in range(3, 11, 2)]
    ids = [_wire(d, q) for q in sites]
    cut = [i for i, op in enumerate(c) if op.name == "TICK"][6 * t]
    idle = c[cut - 1]
    if idle.name != "DEPOLARIZE1" or not set(ids) <= {q.value for q in idle.targets_copy()}:
        raise ValueError("expected four occupied idle sites")
    faults = stim.Circuit()
    faults.append("X_ERROR", ids, 1)
    forced = c[:cut].without_noise() + faults + c[cut:].without_noise()
    events, truth = forced.compile_detector_sampler(seed=7).sample(1, separate_observables=True)
    hits = np.flatnonzero(events).tolist()
    g = graph(c)
    # Feed exactly the same detector IDs through the full walking-memory
    # interface. The old singleton rule can remove an endpoint before the
    # automaton sees it. Record the results separately from offers.
    fixture = Memory(d, g)
    words = events[0].astype(int).tolist()
    streaming = {}
    for numerical in (False, True):
        for name, args in variants(numerical):
            signs, residual = fixture.run(words, drain=30 + 30 * d, **args)
            streaming[("numerical_" if numerical else "") + name] = dict(
                logical_flips=np.flatnonzero(np.array(signs) ^ truth[0]).tolist(),
                residual=bool(residual),
            )
    results = {}
    for r in (3, 4):
        local = Offers(g, radius=r, refine=2)
        pred, choices = local.decode_batch(events, trace=True)
        results[str(r)] = dict(
            chosen=choices[0], logical_flips=np.flatnonzero(pred ^ truth).tolist()
        )
        del local
    return dict(
        d=d,
        step=t,
        sites=sites,
        ids=ids,
        hits=hits,
        cells=[(x, y // 2, t) for x, y, t in (fixture.loc[v] for v in hits)],
        streaming=streaming,
        true_signs=np.flatnonzero(truth).tolist(),
        matching_flips=np.flatnonzero(g.decode_batch(events) ^ truth).tolist(),
        local=results,
    )


def compare(d, shots=10000, seed=502):
    """Bit i of the histogram index means that rule i failed on the trial."""
    c = slab(d, KEY, 0.001, 0.0001)
    m = graph(c)
    sampler = c.compile_detector_sampler(seed=seed)
    decoders = [m, *(Offers(m, r, refine=2) for r in (3, 4, 5))]
    counts = np.zeros(16, int)
    for k in range(0, shots, 128):
        events, truth = sampler.sample(min(128, shots - k), separate_observables=True)
        wrong = np.array([(g.decode_batch(events) != truth).any(axis=1) for g in decoders])
        counts += np.bincount((1 << np.arange(4)) @ wrong, minlength=16)
    names = ["matching", "radius3", "radius4", "radius5"]
    return dict(
        d=d,
        p=0.001,
        shots=shots,
        seed=seed,
        order=names,
        histogram=counts.tolist(),
        wrong={
            name: int(counts[(np.arange(16) >> i) & 1 == 1].sum()) for i, name in enumerate(names)
        },
        directed_links=[g.links for g in decoders[1:]],
    )


if __name__ == "__main__":
    print(json.dumps(dict(witness=witness(), memory=[compare(7), compare(5)]), indent=2))
