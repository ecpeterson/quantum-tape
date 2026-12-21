"""Exhaust single physical faults at the edges of one padded XX or ZZ join.

Run ``python -m php.walk_lake_channel_audit`` for d=7, decoder phase zero.
Add ``--adjacent`` to include both squares on the step just before joining
and just after splitting. Each trial has open input signs, one full slot
of memory before the contact, the normal joined and separated intervals,
then an ideal end probe and drain. Only the selected tick contains a fault.

Each location and Pauli is enumerated. At fixed time and rectangle, two
faults producing the same raw (u,v,x,z,b) have identical effects on Channel,
so we run one representative per signature. The checks are the joint meter,
the two parallel logical signs, and the product of the two transverse signs.
The transverse representatives separately anticommute with the joint meter.
"""

import argparse
import json
from dataclasses import dataclass

from .walk_lake_channel import Channel, wire
from .walk_lake_rect import _PAULIS, Fault, _plan


@dataclass
class _Insert:
    t: int
    shape: str
    slot: int
    fault: Fault

    def batch(self, start, n, shape="single", **kwargs):
        if start <= self.t < start + n:
            if shape != self.shape:
                raise AssertionError("unexpected rectangle at injection tick")
            # At a separated cut Channel calls batch in sorted slot order.
            if self.slot == 0:
                yield self.t, self.fault
            self.slot -= 1


def _case(d, h, basis, t, slot):
    axis = "ZX".index(basis)
    joined = h <= t < 2 * h
    shape = ("horizontal", "vertical")[axis] if joined else "single"
    plan = _plan(d, shape, t % 2, None, None, t == h, t == 2 * h - 1)
    signatures = {}
    physical = 0
    for loc in plan.locations:
        for pauli in _PAULIS[loc[1]]:
            f = plan.fault(loc, pauli)
            signatures[f.u, f.v, f.x, f.z, f.b] = f
            physical += 1

    for f in signatures.values():
        ch = Channel(d, sampler=_Insert(t, shape, slot, f))
        a, b = ch.prep(0), ch.prep(1)
        ch.span(h)
        (meter,) = ch.join([("join", basis, 0, 1)])
        ch.finish()
        truth, decoded = ch.readings(
            [meter, wire(a, axis), wire(b, axis), wire(a, 1 - axis) ^ wire(b, 1 - axis)]
        )
        if ch.faults != 1 or truth != decoded or ch.ca.rejected:
            raise AssertionError(
                (basis, t, slot, f, ch.hits, ch.faults, truth, decoded, ch.ca.rejected)
            )
    return {
        "basis": basis,
        "tick": t,
        "region": "AB" if joined else "AB"[slot],
        "physical": physical,
        "signatures": len(signatures),
    }


def audit(*, adjacent=False):
    d = 7
    h = Channel(d).h
    targets = [(t, 0) for t in (h, h + 1, 2 * h - 2, 2 * h - 1)]
    if adjacent:
        targets.extend((t, i) for t in (h - 1, 2 * h) for i in (0, 1))
    cases = [_case(d, h, b, t, i) for b in "XZ" for t, i in targets]
    return {
        "d": d,
        "phase": 0,
        "slot": h,
        "cases": cases,
        "physical": sum(c["physical"] for c in cases),
        "passed": sum(c["signatures"] for c in cases),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adjacent", action="store_true")
    print(json.dumps(audit(adjacent=parser.parse_args().adjacent), indent=2))
