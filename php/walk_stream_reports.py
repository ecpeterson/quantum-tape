"""Independent readout errors on an existing d=7 raw factory trajectory."""

from copy import deepcopy
from random import Random

import numpy as np
import stim

from .walk_box_job import D
from .walk_frame_trace import _key_for
from .walk_stream_inputs import _circuit, _mask
from .walk_syndrome import _plan


def _readout_only(name, p):
    # Keep both ideal MPP cut probes. Only the real M and MX reports
    # supplied to the controller have a readout channel.
    body = stim.Circuit()
    for op in _circuit(D, name, 0):
        if op.name in ("M", "MX"):
            body.append(op.name, op.targets_copy(), p)
        else:
            body.append(op)
    return body


def readout(clean, p=1e-4, seed=42):
    """Return (perturbed laps, sorted global detector IDs) for a clean job.

    Each physical report before PARK flips independently with probability
    p. Quantum operations remain ideal, so no data error crosses a lap cut.
    A Stim flip simulation computes changes to the packed reports, detector
    comparisons and raw packet simultaneously. Corrected signs and frames
    are expectations from the clean branch. Later laps remain meaningful
    only if the live controller takes that branch.
    """
    if not 0 <= p <= 1:
        raise ValueError("expected a readout probability in [0,1]")
    if (not clean or clean[-1]["name"] != "PARK"
            or any(l["raw"] != l["corrected"] for l in clean)):
        raise ValueError("expected a clean trajectory ending in PARK")
    laps = deepcopy(clean)
    rng = Random(seed)
    templates = {}
    hits = set()
    base = 0
    for lap in laps[:-1]:
        name = lap["name"]
        if name not in templates:
            templates[name] = _readout_only(name, p)
        plan = _plan(D, *_key_for(name))
        sim = stim.FlipSimulator(batch_size=1, seed=rng.getrandbits(63),
                                 disable_stabilizer_randomization=True)
        sim.do(templates[name])
        flips = sim.get_measurement_flips(instance_index=0)
        first, last = len(plan.incoming), len(plan.outgoing)
        if len(flips) != first + plan.rounds[-1].stop + last:
            raise ValueError("measurement stream disagrees with record layout")
        lap["rows"] = [
            row ^ _mask(flips[first + group.start:first + group.stop])
            for row, group in zip(lap["rows"], plan.rounds, strict=True)
        ]
        lap["raw"] ^= _mask(sim.get_observable_flips(instance_index=0))
        dets = sim.get_detector_flips(instance_index=0)
        hits.symmetric_difference_update(base + int(i) for i in np.flatnonzero(dets))
        # The last comparison of this slab and the first of the next
        # share the same port. PARK contributes no errors of its own.
        base += len(dets) - last
    return laps, tuple(sorted(hits))
