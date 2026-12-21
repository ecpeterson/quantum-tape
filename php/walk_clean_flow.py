"""Parallel Pauli representatives of the walking factory's signed flows.

The logical calculation uses no code distance. The independent circuit
check regenerates parities on shifted rows, columns and merge rounds, then
reduces the difference against actual compiled detector rows, including
both open ports. No fault sampling or matching is used.
"""
import argparse
from collections import defaultdict
from dataclasses import dataclass
import json
from itertools import product

from .walk_circuit import checks, step
from .walk_dual import forward
from .walk_faults import _effects, slab
from .walk_frame_trace import _key_for
from .walk_lap import compile_lap
from .walk_port_rank import JOINS
from .walk_program import SLOTS, DOCK, DATA, split_action, windows
from .walk_route import _narrow, _narrow_correction
from .walk_syndrome import _plan, _record_order
from .walk_tip_audit import physical


def require(ok, *info):
    if not ok:
        raise ValueError(info)


def bit(i, b):
    # Flow of logical X gives the Z correction and conversely.
    return 1 << (i + 5*(b == "X"))


def project(name, m):
    """Use the actual S byproduct and the X-eigenstate input redundancy."""
    if name == "NARROW":
        # Only the first route is bare NARROW.
        return m & ~31
    if name in ("S", "S+NARROW") and m & 1024:
        return m ^ 1024 ^ bit(4 if name == "S" else 3, "X")
    return m


def route_weights():
    """Transpose the output corrections onto individual parity and read bits."""
    tags = {c: {c} for c in "abcdefghijklmnopqr"}
    weights = defaultdict(int)
    for (i, axis), letters in _narrow_correction(tags).items():
        for c in letters:
            weights[c] ^= 1 << (i + 5*(axis == "Z"))
    require(weights.keys() == tags.keys(), weights)
    return weights


@dataclass
class Block:
    joins: dict      # pair -> (basis, coefficient of the measured parity)
    births: dict     # slot -> reset basis
    reads: dict      # slot -> (basis, coefficient of destructive read)
    end: dict        # surviving slots and retiring slots, after parity moves


def route_slot(i):
    return i % 5 + SLOTS*(i//5)


def flows(name):
    """Back-propagate the complete packet, all fourteen bit lanes at once."""
    op, _, _ = _key_for(name)
    dock, route = split_action(op)
    transitions = []
    if op == "INIT":
        transitions.append(({}, dict.fromkeys(DATA, "X"), {}))
    if op == "CHECK":
        transitions.append(({}, {}, {i: ("X", 1 << (9+i)) for i in range(1, 5)}))
    if op == "T":
        transitions.append(({}, {DOCK: "T"}, {}))
    if route:
        weights = route_weights()
        for joins, prep, read in _narrow():
            transitions.append((
                {(route_slot(i), route_slot(j)): ("X" if j == i+5 else "Z", weights[c])
                 for i, j, c in joins},
                {route_slot(i): b for i, b in prep.items()},
                {route_slot(i): (b, weights[c]) for i, (b, c) in read.items()}))
    if dock or op == "T":
        if not route:
            transitions.append(({}, {}, {}))
        joins, _, reads = transitions[0 if route else -1]
        if dock != "DUMP":
            joins[4, DOCK] = ("Z", 1024)
        reads[DOCK] = ("X", 0 if dock == "DUMP" else bit(3 if route else 4, "X"))
    if name != "PARK":
        actual = list(windows(7, op))[:-1]
        require(len(actual) == len(transitions), name)
        for spec, (joins, prep, read) in zip(actual, transitions, strict=True):
            expected = dict(spec.prep)
            if spec.park is not None:
                expected[spec.park] = "T"
            require(set(spec.joins) == set(joins) and expected == prep and
                    spec.read == {i: b for i, (b, _) in read.items()}, name, spec)
    transitions.append(({}, {}, {}))  # trailing memory or PARK
    output = (0,) if name in ("CHECK", "WAIT_OUT", "ACCEPT", "PARK") else DATA
    current = {(i, b): bit(i, b) if name != "INIT" or b == "X" else 0
               for i in output for b in "XZ"}
    blocks = []
    for joins, prep, read in reversed(transitions):
        for i, (b, w) in read.items():
            require((i, b) not in current, name, i)
            for a in "XZ":
                current[i, a] = w if a == b else 0
        blocks.append(Block(joins, prep, read, current.copy()))
        for (i, j), (b, w) in joins.items():
            other = "Z" if b == "X" else "X"
            require(current[i, other] == current[j, other], name, i, j, other)
            current[i, b] ^= w
            current[j, b] ^= w
        for i, b in prep.items():
            if b == "T":
                require(current[i, "X"] == 512 and current[i, "Z"] == 1024, name)
            else:
                require(current[i, "Z" if b == "X" else "X"] == 0, name, i, b)
            del current[i, "X"], current[i, "Z"]
    for (i, b), w in current.items():
        if i == DOCK:
            expected = 0 if dock == "DUMP" else (1024 if b == "Z" else bit(3 if route else 4, "X"))
        else:
            expected = forward(bit(i, b), op)
        require(w == expected, name, i, b, w, expected)
    return current, blocks[::-1]


def logical_certificate():
    summary = {}
    for name in JOINS:
        incoming, blocks = flows(name)
        summary[name] = dict(windows=len(blocks), joins=sum(len(w.joins) for w in blocks),
                             incoming={b+str(i): m for (i,b),m in sorted(incoming.items())})
    pairs = []
    for old, nexts in JOINS.items():
        for new in nexts:
            incoming, _ = flows(new)
            for (i, b), mask in incoming.items():
                prev = (8192 if i == DOCK else
                        0 if old == "INIT" and b == "Z" else bit(i, b))
                carried = forward(prev, _key_for(new)[0])
                require(project(new, mask ^ carried) == 0, old, new, i, b)
            pairs.append([old, new])
    return dict(blocks=summary, pairs=pairs)


def strips(d, slot, b, k, width):
    """Square port checks between offset 0 and k in basis b."""
    p = 2*d+2
    for (x,y), (a, _) in checks(d).items():
        if a == b and 0 < (y if b == "X" else x) <= 2*k:
            yield ((x + p*(slot % SLOTS)) % width, y + p*(slot//SLOTS))


def shifted(d, name, row, col, when, raw, terms):
    """Assemble measured parity on the chosen representatives in each block."""
    op = _key_for(name)[0]
    width, pitch = SLOTS*(2*d+2), 2*d+2
    incoming, blocks = flows(name)
    offsets = dict(X=row, Z=col)
    t = 0
    for block, spec in zip(blocks, windows(d, op), strict=True):
        duration = spec.rounds or d
        k = when % duration
        paired = {i for ij in block.joins for i in ij}
        parts = list(block.joins) + [(i, None) for i,b in block.end if b == "X" and i not in paired]
        for u in range(duration):
            for i, j in parts:
                park = spec.park == i
                a = d+1 if park else t
                vertical = j == i+SLOTS
                h = 2*d+1 if vertical else d
                w = 2*d+1 if j is not None and not vertical else d
                g = step(h, 0 if park else t%2, width=w, stationary=park)
                dx, dy = a-a%2+(i%SLOTS)*pitch, (i//SLOTS)*pitch
                def add(q, value):
                    if value:
                        pos = (q[0]+dx) % width, q[1]+dy
                        terms[raw[t, pos]] ^= value
                def carry(basis, line, mask):
                    for q in g.measure:
                        if g.measure[q] == basis and q[0] % 2 != a % 2:
                            if (q[1]-a%2 if basis == "X" else q[0]-a%2) == 2*line+1:
                                add(q, mask)
                def jump(basis, lo, hi, mask):
                    for q, sites in g.contract.items():
                        x, y = (q[0]-a%2)//2, (q[1]-a%2)//2
                        if (x+y)%2 == (basis == "X") and lo < (y if basis == "X" else x) <= hi:
                            for site in sites:
                                add(site, mask)
                if j is not None:
                    b, mask = block.joins[i, j]
                    other = "Z" if vertical else "X"
                    index = offsets[b]
                    if u == k:
                        jump(b, index, index+d+1, mask)
                    for z, slot in enumerate((i, j)):
                        carry(b, index+z*(d+1), block.end[slot,b] ^ (mask if u < k else 0))
                    carry(other, offsets[other], block.end[i, other])
                    if u == duration-1:
                        # Output sites use the motion from local phase t%2.
                        x, y = (col, d) if vertical else (d, row)
                        add((2*x+1+t%2+1, 2*y+1+(t+1)%2), block.end[i, other])
                else:
                    for b in "XZ":
                        if park and u == k:
                            jump(b, 0, offsets[b], block.end[i,b])
                        carry(b, offsets[b] if not park or u >= k else 0, block.end[i,b])
            if u == duration-1:
                for i, (b, mask) in block.reads.items():
                    for l in range(d):
                        x,y = (l,row) if b == "X" else (col,l)
                        q = ((pitch*(i%SLOTS)+2*x+1+t+1)%width,
                             pitch*(i//SLOTS)+2*y+1+(t+1)%2)
                        terms[raw[t,q]] ^= mask
            t += 1
    require(t == width, t)
    return incoming, blocks[-1].end


def detector_basis(c):
    """Echelon basis of the actual record parities, including all probe bits."""
    basis = {}
    n = 0
    for op in c:
        n += op.num_measurements
        if op.name == "DETECTOR":
            row = set()
            for t in op.targets_copy():
                row.symmetric_difference_update([n+t.value])
            while row and max(row) in basis:
                row ^= basis[max(row)]
            if row:
                basis[max(row)] = row
    return basis


def reduce_records(terms, basis, count):
    """Simultaneous reduction of all signed parities, stored in bit planes."""
    changed = 0
    for p in range(count-1, -1, -1):
        m = terms.get(p, 0)
        if m:
            if p not in basis:
                raise ValueError(("independent record", p, m))
            for u in basis[p]:
                terms[u] = terms.get(u, 0) ^ m
            changed += 1
    require(not any(terms.values()), "unreduced")
    return changed


def audit(d, name, choices):
    """Compare new representatives with the compiler at open input/output cuts.

    T+Y checks the walking data and parked T. The simultaneous mixed Y launch
    has its own certificate. Leave its output line and its record terms fixed.
    """
    require(name in JOINS and name != "PARK", name)
    key = _key_for(name)
    op, launch, _ = key
    code = compile_lap(d, *key)
    plan = _plan(d, *key)
    c = physical(d, launch, "inclusive") if op == "T" else slab(d, key)
    modes = detector_basis(c)
    a = len(plan.incoming)
    raw = {q: a+i for q,i in _record_order(code, d, launch)[0].items()}
    old = defaultdict(int)
    for k, _, terms, _ in _effects(op, code.signs, launch):
        if k != 13 or not launch:
            for t in terms:
                old[a+t] ^= 1 << k
    ports = ({q: j for j,q in enumerate(plan.incoming)},
             {q: j+a+code.circuit.num_measurements for j,q in enumerate(plan.outgoing)})
    moves = []
    for r, x, k in choices:
        require(0 <= r < d and 0 <= x < d and k >= 0, r, x, k)
        delta = old.copy()
        ends = shifted(d, name, r, x, k, raw, delta)
        for table, masks in zip(ports, ends, strict=True):
            for (i, b), mask in masks.items():
                for q in strips(d, i, b, r if b == "X" else x, SLOTS*(2*d+2)):
                    delta[table[q]] ^= mask
        n = reduce_records(delta, modes, c.num_measurements)
        moves.append(n)
    return dict(d=d, template=name, detector_rank=len(modes), representatives=len(moves),
                max_pivots=max(moves), min_pivots=min(moves))


def certificate(ds=(3, 5, 7)):
    result = logical_certificate()
    cases = []
    for d in ds:
        # Every line and parity time at d=3, adversarial boundary choices above.
        choices = list(product(range(d), repeat=3)) if d == 3 else [
            (0,0,0), (0,d-1,d-1), (d-1,0,1), (d-1,d-1,d-1),
            (d//2,d//2,d//2), (1,d-2,d)]
        for name in JOINS:
            if name != "PARK":
                cases.append(audit(d,name,choices))
    result["circuit_checks"] = cases
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--distances", nargs="+", type=int, default=[3,5,7])
    print(json.dumps(certificate(p.parse_args().distances), indent=2))
