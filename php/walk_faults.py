"""Open logical channels for one noisy factory lap.

At a join, the outgoing and incoming stabilizer probes represent the same
auxiliary variable. XOR the comparisons to eliminate it. Logical labels
are signed Pauli flows including their input and output representatives.
"""

from functools import lru_cache

import stim

from .walk_circuit import checks, data_sites, emit_round, logical_sites, step
from .walk_lap import compile_lap
from .walk_program import DATA, PAIRS, SLOTS, split_action
from .walk_readout import _rows
from .walk_route import SOURCES
from .walk_syndrome import _plan


def _effects(op, signs, source):
    """Yield packet bit, input Paulis, measurement XOR and output Paulis.

    Group equivalent corrections on a wire into one bit per axis. For
    CHECK fold the Z transport of each retiring wire into its X result.
    """
    a = int(op[-1]) if op in PAIRS else None
    dock, macro = split_action(op)
    inject = op == "T" or dock == "S"
    # The resource touches input D4. That wire ends up on D3 when routing.
    recipient = 3 if macro else 4
    for i in DATA:
        if "x" + str(i) not in signs:
            continue
        if op == "REJECT":
            yield 10, [("X", 0)], signs["z0"] + signs["readX0"], []
            continue
        if op == "CHECK" and i:
            yield 9 + i, [("X", i)], signs["z" + str(i)] + signs["readX" + str(i)], []
            continue
        for b, k, bit in (("Z", "x", i), ("X", "z", i + 5)):
            if op == "INIT" and b == "Z":
                continue
            before = [] if op == "INIT" else [(b, i)]
            terms = list(signs[k + str(i)])
            if macro:
                before = [(b, j) for j in SOURCES[k.upper()][i]]
            if op in PAIRS and i in (a, a + 1):
                terms += signs[k.upper() + ("A" if i == a else "B")]
                if op.startswith("SWAP"):
                    before = [(b, 2 * a + 1 - i)]
                else:
                    control = a if op.startswith("CX") else a + 1
                    if (i == control) == (b == "X"):
                        before.append((b, 2 * a + 1 - i))
            if i == recipient and inject:
                terms += signs["x" if b == "Z" else "b"]
                if b == "X":
                    before.append(("X", 5))
            yield bit, before, terms, [(b, i)]
    if inject:
        yield 10, [("Z", 4), ("Z", 5)], signs["a"], []
    if source:
        yield 13, [], signs["source"], [("Y", 5)]


def _noisy(lines, p, idle, input_ids, seed_id, seed_annotations):
    """One independent channel per active gate plus occupied-site idles."""
    live, touched = set(input_ids), set()
    out = []

    def finish():
        if idle and live - touched:
            out.append(f"DEPOLARIZE1({idle}) " + " ".join(map(str, sorted(live - touched))))
        touched.clear()

    for line in lines:
        if line == "TICK":
            if out:
                finish()
            out.append(line)
            continue
        op, _, targets = line.partition(" ")
        locs = set(map(int, targets.split()))
        touched.update(locs)
        if op == "RT":
            if locs != {seed_id}:
                raise ValueError("wrong seed site")
            # Open the input here. The two representative labels cancel
            # independently in the backward Clifford propagation.
            out.extend(["RX " + targets, *seed_annotations])
            live.update(locs)
            continue
        if op in ("MX", "M"):
            out.append(f"{op}({p}) " + targets)
            live.difference_update(locs)
            continue
        if op in ("RX", "R"):
            channel = "Z_ERROR" if op == "RX" else "X_ERROR"
            live.update(locs)
        elif op in ("H", "C_ZYX", "C_XYZ", "SQRT_X"):
            channel = "DEPOLARIZE1"
        elif op in ("CX", "CZ"):
            channel = "DEPOLARIZE2"
        else:
            raise ValueError(op)
        out.append(line)
        if p:
            out.append(f"{channel}({p}) " + targets)
    finish()
    return out, live


def _wire(d, q):
    x, y = q
    return y * SLOTS * (d + 1) + x // 2


@lru_cache(maxsize=3)
def _patches(d):
    return {
        q: (b, support)
        for i in range(6)
        for q, (b, support) in checks(d, offset=i * (2 * d + 2)).items()
    }


def _probe(d, ports):
    if not ports:
        return []
    patch = _patches(d)
    terms = []
    for q in ports:
        b, sites = patch[q]
        terms.append("*".join(b + str(_wire(d, v)) for v in sorted(sites)))
    return ["MPP " + " ".join(terms)]


def _representative(d, basis, i):
    return [
        basis + str(_wire(d, q)) for q in sorted(logical_sites(d, basis, offset=i * (2 * d + 2)))
    ]


def _recs(ms, end):
    return " ".join(f"rec[{m - end}]" for m in ms)


def slab(d, key, p=0.001, idle=0):
    """First n_in and last n_out detectors are the two cut ports."""
    if not 0 <= p < 0.1 or not 0 <= idle < 0.1:
        raise ValueError("expected gate probabilities in [0,.1)")
    op, source, _ = key
    if op == "PARK":
        return _park(d, p, idle)
    code = compile_lap(d, *key)
    plan = _plan(d, *key)
    n = code.circuit.num_measurements
    seed = _wire(d, (5 * (2 * d + 2) + d + 2, 1))
    initial, final, at_seed = [], [], []
    for bit, before, ms, after in _effects(op, code.signs, source):
        tag = f"OBSERVABLE_INCLUDE({bit}) "
        for b, i in before:
            if op == "T" and i == 5:
                at_seed.append(tag + b + str(seed))
            else:
                initial.append(tag + " ".join(_representative(d, b, i)))
        if ms:
            final.append(tag + _recs(ms, n))
        for b, i in after:
            for label in "XZ" if b == "Y" else b:
                final.append(tag + " ".join(_representative(d, label, i)))
    for g in plan.rounds:
        for j, row in enumerate(_rows(g)[: len(g.labels)]):
            if g is plan.rounds[0] and j < len(plan.incoming):
                row.append(j - len(plan.incoming))
            final.append("DETECTOR " + _recs(row, n))
    last = plan.rounds[-1]
    final += _probe(d, plan.outgoing)
    for j, row in enumerate(_rows(last)[len(last.labels) :]):
        final.append("DETECTOR " + _recs([*row, n + j], n + len(plan.outgoing)))
    sites = {_wire(d, q) for v in plan.incoming for q in _patches(d)[v][1]}
    layers, live = _noisy(code.exact.splitlines(), p, idle, sites, seed, at_seed)
    if live != {_wire(d, q) for q in code.output}:
        raise ValueError("bad output sites")
    return stim.Circuit("\n".join(_probe(d, plan.incoming) + initial + layers + final))


def _park(d, p, idle, rounds=None):
    # At least d noisy cycles of stationary memory followed by a noiseless
    # endpoint only for scoring a fully recovered logical output.
    ports = tuple(sorted(checks(d)))
    n = len(ports)
    ids = {q: _wire(d, q) for q in data_sites(d) | checks(d).keys()}
    c = stim.Circuit()
    g = step(d, stationary=True)
    m = emit_round(c, ids, g)
    body, _ = _noisy(str(c).splitlines(), p, idle, (ids[q] for q in data_sites(d)), None, ())
    lines = _probe(d, ports)
    for bit, b in ((0, "Z"), (5, "X")):
        lines.append(f"OBSERVABLE_INCLUDE({bit}) " + " ".join(_representative(d, b, 0)))
    prev = dict(zip(ports, range(n)))
    for t in range(d if rounds is None else rounds):
        lines.extend(body)
        for q in ports:
            lines.append("DETECTOR " + _recs([prev[q] - n, m[q]], n))
        prev = m
    for bit, b in ((0, "Z"), (5, "X")):
        lines.append(f"OBSERVABLE_INCLUDE({bit}) " + " ".join(_representative(d, b, 0)))
    lines += _probe(d, ports)
    for j, q in enumerate(ports):
        lines.append("DETECTOR " + _recs([prev[q] - n, j], n))
    return stim.Circuit("\n".join(lines))


def augmented(d, key, following, p, idle, lookahead):
    """Create a decoding window, tagging current-lap corrections only.

    Keep the last stabilizer probes private. Each goes into an outgoing
    error label and is eliminated from the next detector. A lookahead
    label at the boundary can therefore affect this lap only via syndrome.
    """
    c = slab(d, key, p, idle)
    if following is None:
        return c
    plan = _plan(d, *key)
    ports = plan.outgoing
    n = len(ports)
    if not n:
        raise ValueError("empty output")
    # Convert closure comparisons into labels, then bring in a prefix
    # with the raw outgoing readouts in place of the next probe.
    body = c[:-n]
    end = plan.rounds[-1]
    carry = _rows(end)[len(end.labels) :]
    size = end.stop + n
    # Reverse the port indices to keep the non-CSS Y-source terms in
    # observables 14..61. Stim's complex decomposition uses 64-bit masks.
    for i, row in enumerate(carry):
        body.append(
            "OBSERVABLE_INCLUDE",
            [stim.target_rec(m - size) for m in row] + [stim.target_rec(i - n)],
            14 + n - 1 - i,
        )
    if following[0] == "PARK":
        ports2 = tuple(sorted(checks(d)))
        after = _park(d, p, idle)
        # Remove detector annotations and recover X,Z record order
        g = step(d, stationary=True)
        order = sorted(g.measure, key=lambda q: (g.measure[q], q))
        loc = [order.index(q) for q in ports2]
        cut = n * lookahead
        rows = [
            [t * n + loc[i]] + ([t * n + loc[i] - n] if t else [])
            for t in range(lookahead)
            for i in range(n)
        ]
        lines = [
            str(op) for op in after if op.name not in ("OBSERVABLE_INCLUDE", "DETECTOR", "MPP")
        ]
        prefix = stim.Circuit("\n".join(lines))
        if lookahead != d:
            ticks = [k for k, instr in enumerate(prefix) if instr.name == "TICK"]
            prefix = prefix[: ticks[lookahead * 6]]
    else:
        future = _plan(d, *following)
        ports2 = future.incoming
        cut = future.rounds[lookahead - 1].stop
        rows = [row for g in future.rounds[:lookahead] for row in _rows(g)[: len(g.labels)]]
        code = compile_lap(d, *following)
        instr = code.exact.split("TICK\n")
        seed = _wire(d, (5 * (2 * d + 2) + d + 2, 1))
        lines = "TICK\n".join(instr[: 6 * lookahead + 1]).splitlines()
        prefix = stim.Circuit(
            "\n".join(
                _noisy(
                    lines, p, idle, (_wire(d, q) for q in compile_lap(d, *key).output), seed, ()
                )[0]
            )
        )
    if ports != ports2 or cut != prefix.num_measurements:
        raise ValueError("lookahead geometry")
    body += prefix
    terms = []
    for j, row in enumerate(rows):
        ids = [m - size for m in carry[j]] if j < n else []
        terms.append("DETECTOR " + _recs(ids + row, cut))
    return body + stim.Circuit("\n".join(terms))
