"""Branch evolution for two ZZ joins, an XX join and three destructive reads.

The controller works entirely on signs. This oracle uses the simulator's
five-wire Kraus operators so that even an entangled D3,D4 input, a bad
resource or a wrong basis choice gives its actual conditional channel.
"""

from math import sqrt

import numpy as np


def parity(b, r, c, d, j):
    """Z byproduct from XX, X3, Z4 and V4, with j=1 for a Z read of V4."""
    return r ^ b ^ d ^ (j & (1 ^ c))


def _rows(e, f, x):
    # D2=x, D3=x XOR e, D4=x XOR e XOR f. D0,D1 are spectators.
    i = (x << 2) | ((x ^ e) << 3) | ((x ^ e ^ f) << 4)
    return slice(i, i + 4)


def _weight(state, e, f):
    total = 0.0
    for x in range(2):
        v = state[_rows(e, f, x)]
        total += float(np.vdot(v, v).real)
    return total


def sample_prefix(ev, label, rng):
    """Sample unframed e=ZZ23 and f=ZZ34 from the realized input column."""
    state = ev._realized()[:, label]
    pairs = [(0, 0), (0, 1), (1, 0), (1, 1)]
    weights = [_weight(state, *pair) for pair in pairs]
    if not sum(weights):
        raise ValueError("zero input branch")
    return rng.choices(pairs, weights=weights, k=1)[0]


def sample_suffix(ev, label, rng, e, f, j, *, direct=False):
    """Return unframed b,r,c,d or just r,d conditional on the selected ZZ pair.

    Each surviving computational basis row has exactly one relay value
    and one D4 value. Each suffix amplitude below has modulus 1/4 and
    distinct rows retain orthogonal spectator/data labels. Consequently
    all 16 suffixes are equiprobable, even on a biased or entangled input
    and for either installed basis. The direct X/Y read has four
    equiprobable suffixes by the same reasoning with modulus 1/2.
    """
    if j not in (0, 1) or not _weight(ev._realized()[:, label], e, f):
        raise ValueError("invalid branch or impossible ZZ outcomes")
    return tuple(rng.getrandbits(1) for _ in range(2 if direct else 4))


def _transport(frame, j):
    # X3 cancels between the two selector meters. Z3 affects X3 readout,
    # Z4 affects XX and X4 affects Z4 readout on the j=1 branch.
    shift = ((frame >> 8) ^ (frame >> 9) ^ (j & (frame >> 4))) & 1
    return (frame & ~(24 | (24 << 5))) ^ (shift << 7)


def project(ev, e, f, j, b, r, c, d, packet, raw_q):
    """Retain a measured branch, replacing D3,D4 by zero.

    Inputs e,f,b,r,c,d are unframed, j is the actual installed basis,
    raw_q is the parity from the physical suffix meters. The later When
    instruction consumes raw_q separately. The known and estimated
    Pauli frames already carry their own correction to that parity.
    """
    if any(v not in (0, 1) for v in (e, f, j, b, r, c, d, raw_q)):
        raise ValueError("expected binary outcomes")
    ev._promote()
    # Reexpress the projected branch in the raw-meter convention. Without
    # this factor the incoming signs and the local read signs are counted
    # twice. This changes no physical state in combination with the frames.
    change = raw_q ^ parity(b, r, c, d, j)
    for op in (ev._ideal, ev._actual):
        before = op.copy()
        op.fill(0)
        for x in range(2):
            relay = x ^ e
            # In (I + (-1)^b X4 XV4)/2 only the term flipping D4 by
            # u can survive c. Apply the same flip to the Y+ helper.
            u = c ^ relay ^ f
            sign = (b & u) ^ (r & relay) ^ (x & change)
            if j:
                phase = 1j ** (d ^ u)
            else:
                phase = (-1) ** (u & d) * (1 + (-1) ** d * 1j) / sqrt(2)
            amp = (-1) ** sign * phase / 4
            op[4 * x : 4 * x + 4] = amp * before[_rows(e, f, x)]
    ev._projected = True
    ev.known = _transport(ev.known, j)
    for lane in range(2):
        ev.frames[lane] = _transport(ev.frames[lane], j) ^ (packet[lane] & 1023)


def project_direct(ev, e, f, j, r, d, packet, raw_q):
    """Project MX3 and MX4 or MY4 directly after the two ZZ joins."""
    if any(v not in (0, 1) for v in (e, f, j, r, d, raw_q)):
        raise ValueError("expected binary outcomes")
    ev._promote()
    change = raw_q ^ r ^ d
    for op in (ev._ideal, ev._actual):
        before = op.copy()
        op.fill(0)
        for x in range(2):
            relay = x ^ e
            magic = relay ^ f
            sign = (r & relay) ^ (d & magic) ^ (x & change)
            amp = (-1) ** sign * (-1j) ** (j & magic) / 2
            op[4 * x : 4 * x + 4] = amp * before[_rows(e, f, x)]
    ev._projected = True
    ev.known = _transport(ev.known, j)
    for lane in range(2):
        ev.frames[lane] = _transport(ev.frames[lane], j) ^ (packet[lane] & 1023)


def main():
    """Write the complete four-request job, ready for the serial loader."""
    import argparse
    from pathlib import Path

    from .walk_lake_program import compile_parity_t, pack_sequence

    parser = argparse.ArgumentParser(
        description="Compile a T on D2 using D3 and D4 as scratch."
    )
    parser.add_argument("--inverse", action="store_true", help="apply T dagger")
    parser.add_argument(
        "--direct",
        action="store_true",
        help="use the X/Y reader on D4 without a helper",
    )
    supply = parser.add_mutually_exclusive_group()
    supply.add_argument(
        "--raw", action="store_true", help="bypass distillation and its seed check"
    )
    supply.add_argument(
        "--limit",
        type=int,
        choices=(1, 2, 3),
        default=3,
        help="maximum factory attempts",
    )
    parser.add_argument(
        "-o", "--output", type=Path, help="write a checked .lake program"
    )
    args = parser.parse_args()
    job = compile_parity_t(
        raw=args.raw, inverse=args.inverse, limit=args.limit, direct=args.direct
    )
    wire = pack_sequence(request.to_bytes() for request in job)
    for request in job:
        print(request.to_bytes().hex(" "), *request.listing())
    print(f"{len(wire)} bytes  {wire.hex(' ')}")
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(wire)


if __name__ == "__main__":
    main()
