"""Simultaneous bursts on rows 23 and 24 of the distance-11 NARROW lap.

Each pair of disjoint four-detector mechanisms leaves four detectors
after physical arbitration. The first box level resolves them. The
three pairs occupy different 28-column banks. A fourth pair in the
first bank overloads a single shared 12-slot box engine.
"""
from dataclasses import replace

from . import walk_stream_channels as channels


# Local page anchor, page offset and detector signature. All masks vanish.
BURST = (
    (17490, 5, (16756, 16757, 16768, 17490)),
    (17512, 12, (16779, 17489, 17499, 17512)),
    (17880, 4, (17147, 17160, 17170, 17880)),
    (17879, 2, (17136, 17146, 17869, 17879)),
    (18135, 4, (17392, 18112, 18125, 18135)),
    (18149, 7, (17416, 18136, 18148, 18149)),
)
EXTRA = (
    (17542, 15, (16809, 17528, 17529, 17542)),
    (17540, 13, (16807, 16817, 17539, 17540)),
)

# Tick, wires, and Pauli on each DEPOLARIZE2 location in BURST + EXTRA.
LOCATIONS = (
    (141, (265,350), "YZ"),
    (142, (351,266), "YZ"),
    (141, (1719,1803), "XY"),
    (141, (1550,1634), "YI"),
    (142, (568,483), "XY"),
    (142, (906,821), "IY"),
    (142, (1613,1529), "YZ"),
    (141, (1277,1362), "ZX"),
)


def certificate(*, extra=False):
    """Return the distinct physical faults and their local detector IDs."""
    entries = BURST + (EXTRA if extra else ())
    return [dict(anchor=v,index=i,hits=g,mask=0,tick=t,gate="DEPOLARIZE2",wires=q,error=p)
            for (v,i,g),(t,q,p) in zip(entries,LOCATIONS[:len(entries)],strict=True)]


def witness():
    """Reapply each Pauli to the Stim circuit and check both combined bursts."""
    from .walk_filter_witness import _force
    from .walk_stream_inputs import _circuit

    circuit = _circuit(11,"NARROW",0.001)
    wires, hits, faults = set(), set(), []
    records = certificate(extra=True)
    for f in records:
        if not wires.isdisjoint(f["wires"]) or not hits.isdisjoint(f["hits"]):
            raise ValueError("bursts must use disjoint wires and detector sets")
        wires.update(f["wires"])
        hits.update(f["hits"])
        fault = f["tick"],f["gate"],f["wires"],f["error"]
        if _force(circuit,[fault]) != (f["hits"],0):
            raise ValueError("individual injection mismatch")
        faults.append(fault)
        if len(faults) in (len(BURST),len(records)):
            if _force(circuit,sorted(faults)) != (tuple(sorted(hits)),0):
                raise ValueError("joint injection mismatch")
    return records


def burst(slabs, *, extra=False):
    """Place a three- or four-pair burst on an otherwise clean path."""
    clean = [replace(s,hits=(),mask=0) for s in slabs]
    book = channels.book(11,"NARROW")
    if clean[1].name != "NARROW" or len(clean[1].pos) != len(book):
        raise ValueError("expected d=11 NARROW on lap 2")
    hits = set()
    for anchor,index,group in BURST + (EXTRA if extra else ()):
        if book[anchor][index] != (group,0) or not hits.isdisjoint(group):
            raise ValueError("changed or overlapping physical mechanism")
        hits.update(group)
    clean[1] = replace(clean[1],hits=tuple(sorted(hits)))
    return clean


if __name__ == "__main__":
    import json
    print(json.dumps(witness(),indent=2))
