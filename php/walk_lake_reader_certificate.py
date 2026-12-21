"""Check the open Y reader against the local circuit in the launch proof.

Every reset of the launch is a report in the reversed circuit. Track all
the launch rows back to those resets, then compare *indexed* record terms
with those returned by the inverse compiler. A check on ideal signed flows
alone cannot detect an extra detector multiplied into one of these terms.
"""

import argparse
from collections import Counter

import stim

from .walk_circuit import checks, data_sites, emit_round, logical_sites, step
from .walk_faults import _noisy
from .walk_lake_sources import _launch, rounds
from .walk_source import source

_DUAL = {
    "R": "M",
    "RX": "MX",
    "M": "R",
    "MX": "RX",
    "CZ": "CZ",
    "CX": "CX",
    "H": "H",
    "SQRT_X": "SQRT_X_DAG",
    "C_XYZ": "C_ZYX",
    "C_ZYX": "C_XYZ",
    "I": "I",
}
_CHANNEL = {
    "R": "X_ERROR",
    "RX": "Z_ERROR",
    "CX": "DEPOLARIZE2",
    "CZ": "DEPOLARIZE2",
}
_P, _IDLE = 0.001, 0.0001


def _layers(circuit, initial, final):
    """Check every live wire, gate and noise location, including idles."""
    live = set(initial)
    layers = []
    n = 0
    touched_live, need = set(), {}
    if not circuit or circuit[0].name != "TICK":
        raise ValueError("missing initial tick")
    for op in circuit:
        gate = op.name
        if gate == "TICK":
            if layers and (live != touched_live or need):
                raise ValueError("missing idle or noise channel")
            layer, touched, touched_live, need = {}, set(), set(), {}
            layers.append(layer)
            continue
        args = op.gate_args_copy()
        for group in op.target_groups():
            if any(not q.is_qubit_target or q.is_inverted_result_target for q in group):
                raise ValueError("invalid physical target")
            sites = tuple(q.value for q in group)
            if gate in ("X_ERROR", "Z_ERROR", "DEPOLARIZE1", "DEPOLARIZE2"):
                if gate == "DEPOLARIZE1" and args == [_IDLE]:
                    if not set(sites) <= live or touched.intersection(sites):
                        raise ValueError("misplaced idle")
                    layer[sites] = ("I", None)
                    touched.update(sites)
                    touched_live.update(sites)
                elif need.pop(sites, None) != gate or args != [_P]:
                    raise ValueError("misplaced gate noise")
                continue
            if touched.intersection(sites):
                raise ValueError("multiple gates on a wire in one layer")
            touched.update(sites)
            if gate in ("R", "RX"):
                if live.intersection(sites):
                    raise ValueError("reset on a live wire")
                live.update(sites)
            if not set(sites) <= live:
                raise ValueError("missing reset")
            if gate in ("M", "MX"):
                if args != [_P]:
                    raise ValueError("missing report noise")
                layer[sites] = (gate, n)
                n += 1
                live.difference_update(sites)
            else:
                layer[sites] = (gate, None)
                need[sites] = _CHANNEL.get(gate, "DEPOLARIZE1")
                touched_live.update(sites)
    if (
        live != set(final)
        or live != touched_live
        or need
        or n != circuit.num_measurements
    ):
        raise ValueError("incomplete circuit")
    return layers


def _columns(n, rows):
    """Each record bit carries the set of output labels it toggles."""
    columns = [set() for _ in range(n)]
    for j, row in enumerate(rows):
        for i in row:
            if i < 0 or i >= n:
                raise ValueError("unknown record bit")
            columns[i] ^= {j}
    return [frozenset(col) for col in columns]


def _check_css_prefix(d, ids, incoming, forward, src, detectors, ports, signs):
    """Enforce the stationary guard even if both compilers change together."""
    length = (d + 1) // 2
    g = step(d, stationary=True)
    body = stim.Circuit()
    emit_round(body, ids, g)
    raw, _ = _noisy(str(body).splitlines(), _P, _IDLE, incoming, None, ())
    css = _layers(stim.Circuit("\n".join(raw)), incoming, incoming)
    if len(css) != 6:
        raise ValueError("unexpected stationary round duration")
    expected = [terms for _, terms in src.detectors]
    previous = src.checks
    for i in range(length):
        j = len(forward) - 6 * (length - i)
        block = forward[j : j + 6]
        for layer, template in zip(block, css, strict=True):
            if layer.keys() != template.keys() or any(
                layer[q][0] != template[q][0] for q in template
            ):
                raise ValueError("short or malformed stationary CSS prefix")
        record = {q: block[-1][(ids[q],)][1] for q in g.measure}
        for q, row in previous.items():
            expected.append(set(row) ^ {record[v] for v in g.contract[q]})
        previous = {q: {record[v] for v in vs} for q, vs in g.expand.items()}
    if (
        detectors != expected
        or ports != previous
        or signs[0] ^ signs[1] != set(src.sign)
    ):
        raise ValueError("incorrect stationary CSS comparisons")


def certify(reader, *, noisy=None):
    """Verify adjoint locations and full label transfer for this instance.

    The return counts elementary Pauli alternatives without including
    identity or deduplicating responses. Input Paulis are checked as open
    signs and stabilizers, never as part of the internal matching syndrome.
    """
    d, ids = reader.d, reader.ids
    src = source(d)
    if set(ids) != src.footprint or set(ids.values()) != set(range(len(ids))):
        raise ValueError("incorrect local site map")
    raw, detectors, ports, signs = _launch(d, ids)
    layers, _ = _noisy(raw, _P, _IDLE, (), None, ())
    incoming = {ids[q] for q in data_sites(d)}
    launch = stim.Circuit("\n".join(layers))
    if noisy is None:
        noisy = reader.noisy(_P, _IDLE)
    forward = _layers(launch, (), incoming)
    reverse = _layers(noisy, incoming, ())
    if len(reverse) != 6 * rounds(d, "Y") or len(forward) != len(reverse):
        raise ValueError("incorrect station duration")
    _check_css_prefix(d, ids, incoming, forward, src, detectors, ports, signs)
    dual = tuple(sorted(ports))
    if tuple(reader.checks) != dual or set(dual) != checks(d).keys():
        raise ValueError("incorrect port order")
    expected = tuple(s for s, _ in src.detectors) + (0,) * (
        len(detectors) - len(src.detectors)
    )
    if reader.expected != expected or len(reader.detectors) != len(detectors):
        raise ValueError("incorrect detector offsets")
    f = _columns(
        launch.num_measurements,
        [*detectors, *(ports[q] for q in dual), signs[0] ^ signs[1]],
    )
    r = _columns(
        noisy.num_measurements,
        [*reader.detectors, *reader.checks.values(), reader.sign],
    )
    # X or Z insertion on site q anticommutes with precisely sx[q] or
    # sz[q]. Seed the forward departure with the physical CSS and Y labels.
    empty = frozenset()
    sx, sz = [empty] * len(ids), [empty] * len(ids)
    stabilizers = checks(d)
    for i, center in enumerate(dual, start=len(detectors)):
        basis, support = stabilizers[center]
        for q in support:
            (sx if basis == "Z" else sz)[ids[q]] ^= {i}
    for basis, sensitivity in (("Z", sx), ("X", sz)):
        for q in logical_sites(d, basis):
            sensitivity[ids[q]] ^= {len(detectors) + len(dual)}
    counts = Counter()
    for layer, inv in zip(reversed(forward), reverse, strict=True):
        if layer.keys() != inv.keys():
            raise ValueError("different physical gate locations")
        for sites, (op, j) in layer.items():
            reverse_op, k = inv[sites]
            if _DUAL[op] != reverse_op:
                raise ValueError("incorrect adjoint gate")
            counts[op] += 1
            q = sites[0]
            x, z = sx[q], sz[q]
            if op in ("M", "MX"):
                if x or z:
                    raise ValueError("label on a discarded wire")
                (sx if op == "M" else sz)[q] = f[j]
            elif op in ("R", "RX"):
                allowed, other = (x, z) if op == "R" else (z, x)
                if other or r[k] != allowed:
                    raise ValueError("incorrect dual record column")
                sx[q] = sz[q] = empty
            elif op == "CX":
                sx[q] ^= sx[sites[1]]
                sz[sites[1]] ^= z
            elif op == "CZ":
                sx[q] ^= sz[sites[1]]
                sx[sites[1]] ^= z
            elif op == "H":
                sx[q], sz[q] = z, x
            elif op == "C_XYZ":
                sx[q], sz[q] = x ^ z, x
            elif op == "C_ZYX":
                sx[q], sz[q] = z, x ^ z
            elif op == "SQRT_X":
                sz[q] ^= x
            elif op != "I":
                raise ValueError("unexpected gate")
    if any(sx) or any(sz):
        raise ValueError("unclosed launch")
    alternatives = 0
    for op, n in counts.items():
        k = 1 if op in ("M", "MX", "R", "RX") else 15 if op in ("CX", "CZ") else 3
        alternatives += k * n
    return {
        "d": d,
        "internal": len(detectors),
        "ports": len(dual),
        "locations": sum(counts.values()),
        "idles": counts["I"],
        "alternatives": alternatives,
    }


if __name__ == "__main__":
    from .walk_lake_y_read import readout

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("distances", nargs="+", type=int)
    for distance in parser.parse_args().distances:
        print(certify(readout(distance)))
