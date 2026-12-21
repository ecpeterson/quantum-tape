"""Replay three physical faults that exercise the routing decoder's upper rule.

python -m php.walk_dual_wave > docs/walk-dual-wave.json
"""

import json

import numpy as np
import stim

from .walk_dual import WIDTH, DualMachine, forward
from .walk_dual_audit import _key
from .walk_gate_audit import ROUTE, stretch

# Each path has two interior cancellations. These locations came from
# walk_surgery_distance._edges applied to the CX0, XC1 physical prefix.
FAULTS = {
    5: ((511, "RX", (304,), "Z"), (513, "CX", (261, 303), "IZ"), (519, "CX", (301, 260), "IZ")),
    7: ((667, "RX", (518,), "Z"), (673, "RX", (463,), "Z"), (679, "RX", (519,), "Z")),
}


def _inject(c, ticks, path):
    """Inject after a reset or CNOT, checking physical wire identities."""
    out = stim.Circuit()
    previous = 0
    for tick, gate, wires, pauli in path:
        start, stop = ticks[tick - 1] + 1, ticks[tick]
        targets = set()
        for op in c[start:stop]:
            if op.name == gate:
                qs = [q.value for q in op.targets_copy()]
                targets.update(tuple(qs[i : i + len(wires)]) for i in range(0, len(qs), len(wires)))
        if wires not in targets:
            raise ValueError("witness misses physical gate")
        out += c[previous:stop]
        previous = stop
        for q, p in zip(wires, pauli, strict=True):
            if p != "I":
                out.append(p + "_ERROR", [q], 1)
    out += c[previous:]
    hits, flips = out.compile_detector_sampler(seed=61).sample(1, separate_observables=True)
    return np.flatnonzero(hits[0]).tolist(), sum(
        1 << (5 + i) for i in np.flatnonzero(flips[0]).tolist()
    )


def _replay(d, hits):
    """Run actual production deserialization and transfer at the lap boundary."""
    machine = DualMachine(d, 0.001, 0.0001, seed=61)
    # The route starts in a known quiet prefix. The first d rows are empty.
    machine.live[0] = (_key(ROUTE[0]), [], [], [], 0)
    offset = frame = 0
    packets = []
    for op, following in zip(ROUTE[:2], ROUTE[1:3], strict=True):
        key, next_key = _key(op), _key(following)
        g = machine.make_decoder(key, next_key)
        events = np.zeros((1, g.end), np.uint8)
        for v in hits:
            if 0 <= v - offset < g.end:
                events[0, v - offset] = 1
        packet = machine.decode(key, next_key, events, len(g.a.outgoing))[0, :WIDTH]
        value = sum(1 << i for i in np.flatnonzero(packet).tolist())
        frame = forward(frame, op) ^ value
        offset += g.n
        _, charges, hints, up, m = machine.live[0]
        packets.append(
            dict(
                op=op,
                correction=value,
                pending_hits=charges,
                promotions_in_flight=up,
                next_packet=m,
                frame=frame,
            )
        )
    if charges or hints or up or m or max(hits) >= offset:
        raise ValueError("expected a quiet suffix")
    # All three SWAPs have no more hits. Transport the remaining frame.
    for op in ROUTE[2:]:
        frame = forward(frame, op)
        packets.append(dict(op=op, frame=frame))
    return dict(packets=packets, predicted=frame, counts=machine.resources())


def example(d):
    c = stretch(d, "X")
    ticks = [i for i, op in enumerate(c) if op.name == "TICK"]
    path = FAULTS[d]
    witnesses = []
    remainder = set()
    true = 0
    for fault in path:
        hits, mask = _inject(c, ticks, [fault])
        if len(hits) != 2:
            raise ValueError("expected a two-ended edge")
        true ^= mask
        remainder.symmetric_difference_update(hits)
        witnesses.append(dict(fault=fault, hits=hits, frame=mask))
    hits, expected = _inject(c, ticks, path)
    if expected != true or hits != sorted(remainder) or len(hits) != 2:
        raise ValueError("path cancellation failed")
    coords = c.get_detector_coordinates(only=hits)
    # A common X preparation suppresses the initial Z interfaces. Both
    # physical hits occur well after this first comparison row.
    live = [v + 5 * (d * d - 1) // 2 for v in hits]
    decoded = _replay(d, live)
    stats = decoded["counts"]
    if decoded["predicted"] != expected or stats["promotions"] != 2 or stats["wave_pairs"] != 1:
        raise ValueError("incorrect wave pairing")
    return dict(
        d=d,
        witnesses=witnesses,
        hits=hits,
        live_ids=live,
        coords=[list(map(int, coords[v])) for v in hits],
        expected=expected,
        **decoded,
    )


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "route": ROUTE,
                "scope": "Physical Stim replay on all five laps. Rolling decoder on the first two laps, then exact Clifford frame transport over the quiet SWAPs.",
                "keys": "Faults give [tick, gate, wires, Pauli]. Detector indices refer to the scored X circuit. live_ids count both input interfaces. Coordinates are [x, y, round, X].",
                "frames": "X corrections on bits 0..4 and Z corrections on bits 5..9. Compare at the final slot after all SWAPs.",
                "examples": [example(d) for d in (5, 7)],
            },
            indent=2,
        )
    )
