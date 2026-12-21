"""Negative control: alias the first X comparisons of a reused patch.

The generated circuit is left unchanged. Only the hypothetical controller
XORs old retirement and fresh preparation checks at the same lab site.
"""
import argparse
import json
from math import exp, expm1, log1p

from .walk_factory_theory import MASKS, Signature, signature

TEMPLATES = ("NARROW", "S+NARROW", "DUMP+NARROW")


def physical_pairs(d, name):
    """Propagate every separate top-row error through the actual signed slab."""
    import numpy as np
    import stim
    from .walk_faults import _wire, slab
    from .walk_frame_trace import _key_for
    from .walk_port_rank import layout
    from .walk_program import SLOTS

    if name not in TEMPLATES:
        raise ValueError("need the narrow route")
    c = slab(d, _key_for(name)).without_noise()
    _, end, rows = layout(d, name)
    pos = [(t,x,y) for t, row in enumerate([*rows,end]) for x,y in row]
    if len(pos) != c.num_detectors:
        raise ValueError("unmatched detector geometry")
    ticks = [i for i, op in enumerate(c) if op.name == "TICK"]
    cut = 4*d
    pitch = 2*(d+1)
    sites = [((2*pitch+cut+1+2*i) % (SLOTS*pitch), 1) for i in range(d)]
    wires = [_wire(d,q) for q in sites]
    ranges = [ticks[6*cut+j] for j in (-1,0,1)]
    for gate, start, stop in zip(("MX", "RX"), ranges[:-1], ranges[1:], strict=True):
        present = {v.value for op in c[start:stop] if op.name == gate for v in op.targets_copy()}
        if not set(wires) <= present:
            raise ValueError("wrong wire or wrong layer", d, gate)

    # The affected qubits are retired then freshly reset. Single Zs just
    # before MX and just after RX test exactly the two claimed locations.
    sim = stim.FlipSimulator(batch_size=2*d, disable_stabilizer_randomization=True)
    sim.do(c[:ranges[0]])
    for j,q in enumerate(wires):
        sim.set_pauli_flip("Z", qubit_index=q, instance_index=j)
    sim.do(c[ranges[0]:ranges[2]])
    for j,q in enumerate(wires):
        sim.set_pauli_flip("Z", qubit_index=q, instance_index=d+j)
    sim.do(c[ranges[2]:])
    hits = sim.get_detector_flips().T
    labels = sim.get_observable_flips().T
    events = []
    for i,site in enumerate(sites):
        a, = np.flatnonzero(hits[i])
        b, = np.flatnonzero(hits[d+i])
        mask_a = sum(1 << int(k) for k in np.flatnonzero(labels[i]))
        mask_b = sum(1 << int(k) for k in np.flatnonzero(labels[d+i]))
        if (a == b or pos[a][0] != cut-1 or pos[b][0] != cut or
                pos[a][1:] != pos[b][1:] or (mask_a, mask_b) != (64,128)):
            raise ValueError("unexpected signed detector pair", d, name, site, a,b,mask_a,mask_b)
        events.append((site,pos[a],pos[b]))
    return dict(d=d, template=name, matched_sites=len(events), distinct_checks=len(set(
        h for _,h,_ in events)), first_pair=events[0], last_pair=events[-1],
        changed_packet=64 ^ 128)


def phase_masks():
    """An odd number of missed pairs changes a route by Z_1 Z_2."""
    phases = []
    for i in range(15):
        packets = [0]*35
        packets[1+2*i] = 192
        phase = signature(packets, 0).z
        for j in (0, 32767, *(1 << k for k in range(15))):
            if signature(packets,j) != Signature(0,phase,0):
                raise ValueError("not a pure branch-independent phase")
        phases.append(phase)
    if set(phases) != {i for i in range(1,32) if i.bit_count() % 2 == 0}:
        raise ValueError("expected all nonzero even words")
    if any(m == 1 or m.bit_count()%2 == 0 for m in MASKS):
        raise ValueError("expected nontrivial odd raw phases")
    return phases


def aliased_law(d, p, eta):
    """All d pairs on each route, plus one independent raw Z with rate eta."""
    log_bias8 = (8*d)*log1p(-2*p*p)
    accept = (1+(15-16*eta)*exp(log_bias8))/16
    bad = -eta*expm1(log_bias8)/16
    return dict(d=d, p=p, eta=eta, accept=accept, joint_bad=bad, conditional_bad=bad/accept)


def audit(ds):
    return dict(physical=[physical_pairs(d, name) for d in ds for name in TEMPLATES],
                phases=phase_masks(), alias_only=[aliased_law(d,0.001,0.001)
                       for d in (7,101,1001,10001,100001,1000001)])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--distances", nargs="+", type=int, default=[5,7,9])
    print(json.dumps(audit(cli.parse_args().distances), indent=2))
