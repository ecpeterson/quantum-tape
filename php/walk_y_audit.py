"""Independent sign and local parity checks of the extrapolated Y launch.

Use actual record IDs and gate layers. This does not use the verifier's
conjugation routine, the old/new meter formulas or Stim's flow tests.
"""
import argparse
from collections import Counter
import json

from .walk_circuit import checks, data_sites
from .walk_y_scaling import launch


def require(ok, *details):
    if not ok:
        raise ValueError(details)


def signed_transition(d, src):
    """Conjugate the full readout operator backwards in Hermitian Pauli notation."""
    gates = src.layers[-13:]
    # Inverse single-qubit conjugations, in I X Y Z order. Minus means a sign.
    inverse = {"H": (0, 3, -2, 1), "SQRT_X": (0, 1, -3, 2),
               "C_XYZ": (0, 3, 1, 2), "C_ZYX": (0, 2, 3, 1)}
    sites = [q for _, q in gates[-2]]
    start = src.num_measurements - len(sites)
    require(all(i >= start for i in src.sign), "early Y label")
    state = {sites[i-start]: 3 for i in src.sign}
    for i in range(d):
        state[1, 2*i+1] = 3
        state[2*i+1, 1] = 1
    state[1,1] = 2
    negative = set()
    for k in reversed(range(1,13)):
        for op, p, *rest in gates[k]:
            if op == "M":
                continue
            u = state.get(p,0)
            if op == "CZ":
                q, = rest
                v = state.get(q,0)
                if u in (1,2) and v in (1,2) and u != v:
                    negative.add((k, op, p))
                # Multiplying by Z (ignoring phase) exchanges I/Z and X/Y.
                state[p] = u ^ (3 if v in (1,2) else 0)
                state[q] = v ^ (3 if u in (1,2) else 0)
            else:
                value = inverse[op][u]
                if value < 0:
                    negative.add((k, op, p))
                state[p] = abs(value)
    nz = {q for q, x in state.items() if x}
    require(nz <= {p for op,p in gates[0] if op=="R"} and
            all(state[q] == 3 for q in nz), "uncancelled input Pauli", d)
    n = 2*d
    expected = {(12,"H",(1,1)), (10,"H",(1,1)), (9,"CZ",(1,1)),
                (7,"CZ",(1,n-1)), (1,"SQRT_X",(1,n-1))}
    expected.update((5,"CZ",(x,n-x)) for x in range(3,n,2))
    expected.update((6,"H",(1,y)) for y in range(3,n,4))
    expected.update((6,"H",(x,1)) for x in range(5,n-1,4))
    require(negative == expected and len(negative) == 2*d+2,
            "wrong Y sign stencil", d, negative ^ expected)
    return len(negative)


def parity_certificate(d, src):
    """Test a dual certificate on four overlapping regions in doubled coordinates."""
    require(d>=17, "use a large enough square for rounded lines")
    last = [p for _,p in src.layers[-2]]
    old = [p for _,p in src.layers[-14]]
    oldset = set(old)
    first = src.num_measurements-len(last)
    # Use the emitted rows to identify the old basis of each consumed record.
    owners = {}
    for _, row in src.detectors:
        if max(row) < first:
            continue
        prev, = [i for i in row if i < first]
        require(first-len(old) <= prev, "old report outside final old layer")
        for i in row:
            if i >= first:
                require(i not in owners, "record repeated in P", i)
                owners[i] = old[prev+len(old)-first]
    require(len(owners)==len(last), "missing P incidence")
    square = checks(d)
    outgoing = set(data_sites(d))
    incoming = outgoing - {(1,2*d-1)}
    count = Counter()
    # The enlarged boxes have another d/32 of slack in undoubled indices.
    # Coordinates in the measurement stream itself are doubled.
    for name, x0,x1,y0,y1,sector in (
            ("NW", 0,4,0,3,None), ("SW", 0,4,3,8,"Z"),
            ("NE", 4,8,0,5,"X"), ("SE", 4,8,5,8,None)):
        def inside(q):
            x,y=q
            return ((4*x0-1)*d <= 16*x <= (4*x1+1)*d and
                    (4*y0-1)*d <= 16*y <= (4*y1+1)*d)

        def selected(p):
            return sector == ("Z" if sum(p)%4 else "X")

        r = d//4 if name[0]=="S" else 3*d//4
        c = d//4 if name[1]=="E" else 3*d//4
        phi = set(src.sign)
        for (x,y), indices in src.checks.items():
            basis = square[x,y][0]
            if (y <= 2*r if basis == "X" else x <= 2*c):
                phi.symmetric_difference_update(indices)
        for j,p in enumerate(last,first):
            if inside(p):
                require((j in phi) == selected(owners[j]),
                        "Y report discrepancy",d,name,p,owners[j])
                count["reports"] += 1
        for x,y in outgoing:
            if inside((x,y)):
                require(x != 2*c+1 and y != 2*r+1, "line hits data",d,name,x,y)
                count["outgoing_data"] += 1
        for x,y in incoming:
            if inside((x,y)):
                n = sum(q in oldset and selected(q)
                        for q in ((x-1,y-1),(x-1,y+1),(x+1,y-1),(x+1,y+1)))
                require(n == (2 if sector else 0), "old exit", d, name, x,y,n)
                count["incoming_data"] += 1
    return dict(count)


def audit(d):
    src = launch(d)
    return dict(d=d, negative_gates=signed_transition(d,src),
                **(parity_certificate(d,src) if d>=17 else {}))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--distances", nargs="+", type=int,
                     default=[*range(5,42,2), 63,65,81,101])
    print(json.dumps([audit(d) for d in cli.parse_args().distances], indent=2))
