"""Two-fault counterexamples to locally committing a physical mechanism.

Run python -m php.walk_filter_witness > docs/walk-filter-witness.json.
Target the first NARROW lap (lap 2) of the 35-lap distance-seven job.
All other gates, including the resource states, are ideal. Ticks count
completed TICK instructions in the physical slab.
"""
import json

import numpy as np
import stim

from .walk_box_decoder import Boxes
from .walk_incidence import incidence
from .walk_stream_channels import book, select
from .walk_stream_inputs import _circuit, _mask, _schedule
from .walk_stream_signature import signature


# (tick, original noisy instruction, its wires, chosen error on each).
# F flips a reported bit. I denotes the identity within a two-qubit error.
A = (87, "DEPOLARIZE2", (569,513), "IZ")
B = (96, "MX", (681,), "F")
C = (92, "DEPOLARIZE2", (623,568), "IY")
D = (93, "DEPOLARIZE2", (623,680), "IZ")
E = (92, "DEPOLARIZE2", (736,681), "IY")
CASES = ((A,B), (C,D), (A,E))


def _force(circuit, faults):
    """Keep the reference physical operations and force only the listed faults."""
    forced = stim.Circuit()
    tick = 0
    applied = []
    for op in circuit:
        tick += op.name == "TICK"
        if op.name in ("DEPOLARIZE1","DEPOLARIZE2","Z_ERROR","X_ERROR","M","MX"):
            wires = [q.value for q in op.targets_copy()]
            size = 2 if op.name == "DEPOLARIZE2" else 1
            for f in faults:
                when, name, targets, errors = f
                if when!=tick or op.name!=name:
                    continue
                if not any(tuple(wires[j:j+size])==targets for j in range(0,len(wires),size)):
                    continue
                for q,p in zip(targets,errors,strict=True):
                    if p=="F":
                        # A deterministic anticommuting Pauli flips the MX
                        # result. This measured site is no longer live.
                        if name!="MX":
                            raise ValueError("expected X measurement")
                        p = "Z"
                    if p!="I":
                        forced.append(p+"_ERROR",[q],1)
                applied.append(f)
            if op.name in ("M","MX"):
                forced.append(op.name,wires)
        else:
            forced.append(op)
    if applied!=list(faults) or forced.without_noise()!=circuit.without_noise():
        raise ValueError("physical location missing or ideal circuit changed")
    sim = stim.FlipSimulator(batch_size=1,disable_stabilizer_randomization=True)
    sim.do(forced)
    hits = tuple(map(int,np.flatnonzero(sim.get_detector_flips(instance_index=0))))
    return hits,_mask(sim.get_observable_flips(instance_index=0))


def _decode(boxes, hits, initial, prefer):
    label, pending, steps = boxes.decode(hits,(2,4),prefer_count=prefer)
    if pending:
        raise ValueError("incomplete box decode")
    return dict(winners=[s["winners"] for s in steps],box_mask=label,packet=label^initial)


def witnesses():
    name = "NARROW"
    circuit = _circuit(7,name,0.001)
    pages = book(7,name)
    n = 0
    for i in range(len(pages)):
        groups = pages[i]
        # Every nonempty single-fault detector set has exactly one
        # label on this slab. The full group beats all proper subsets.
        if len(groups)!=len({g for g,_ in groups}):
            raise ValueError("ambiguous one-fault signature")
        n += len(groups)
    pos,edges,_ = incidence(7,name)
    boxes = Boxes(pos,edges,period=56,trace=True)
    actual = {}
    for f in dict.fromkeys(f for case in CASES for f in case):
        hits,label = _force(circuit,[f])
        if (hits,label) not in pages[hits[-1]]:
            raise ValueError("forced fault is not in the physical dictionary")
        actual[f] = dict(tick=f[0],gate=f[1],wires=f[2],error=f[3],hits=hits,mask=label)
    examples = []
    for arity,(a,b) in enumerate(CASES,1):
        hits,mask = _force(circuit,[a,b])
        if (set(hits)!=set(actual[a]["hits"])^set(actual[b]["hits"]) or
                mask!=actual[a]["mask"]^actual[b]["mask"]):
            raise ValueError("two-fault propagation disagrees with XOR")
        delta,remaining,groups = select(hits,pages)
        if len(groups)!=1 or len(groups[0])!=arity:
            raise ValueError("unexpected physical claim")
        off = _decode(boxes,hits,0,True)
        on = _decode(boxes,remaining,delta,True)
        if (off["packet"]!=mask or on["packet"]!=mask^32 or
                off!=_decode(boxes,hits,0,False) or on!=_decode(boxes,remaining,delta,False)):
            raise ValueError("unexpected lift or arbitration dependence")
        examples.append(dict(faults=[actual[a],actual[b]],hits=hits,physical=mask,
                             filter_claim=groups[0],filter_mask=delta,remaining=remaining,
                             unfiltered=off,filtered=on))
    sig = signature(tuple(_schedule()),32<<14)
    if sig["selector_disagreements"] or sig["acceptance"]!="1" or sig["conditional_infidelity"]!="1":
        raise ValueError("expected a silent output Z")
    return dict(distance=7,lap=2,template=name,distinct_single_fault_sets=n,
                examples=examples,common_filtered_discrepancy=sig)


if __name__=="__main__":
    print(json.dumps(witnesses(),indent=2))

