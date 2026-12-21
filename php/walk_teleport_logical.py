"""Logical oracle for a Bell pair sent to the T dock and back.

The scalar scorers need only the corrected logical discrepancies. They never
choose a recovery or a control bit. Running this module checks the reduction
independently by contracting every logical preparation and measurement on the
path. The audit uses NumPy and no physical circuit generator.
"""

from math import isfinite, sqrt


_H = sqrt(0.5)
T_STATE = (_H, (1 + 1j) / 2)


def _pair(coherence, xr, zr, xd, zd, magic):
    """Pauli conjugation on a state supported on |00>, |11> before the errors."""
    if any(b not in (0, 1) for b in (xr, zr, xd, zd)):
        raise ValueError("expected four Pauli bits")
    if zr != zd:
        coherence = -coherence
    xx = coherence.real
    xy = -coherence.imag if xd else coherence.imag
    yx = -coherence.imag if xr else coherence.imag
    zz = 1 if xr == xd else -1
    yy = -zz * xx
    # Trace against either |Phi_T><Phi_T| or |Phi+><Phi+|.
    equator = (xx - yy + xy + yx) * _H if magic else xx - yy
    fidelity = min(1.0, max(0.0, (1 + zz + equator) / 4))
    return dict(fidelity=fidelity, zz=zz, xx=xx, xy=xy, yx=yx, yy=yy)


def score(r, a, j, xr=0, zr=0, xd=0, zd=0):
    """Conditional Choi fidelity and correlators, in reference/data order.

    r is the pure resource in the entering logical frame, a is the true ZZ
    outcome in that frame (including the actual data frame), and j indicates
    whether the S correction was physically installed. The four final bits
    are residual Pauli errors *after* removing the byproducts of that branch.

    The input data half is maximally mixed. Each pair of ZZ and X outcomes
    has probability 1/4 even for unequal resource amplitudes. With the X
    readout byproduct removed, the conditional state is proportional to
    r[a]|00> + i**j r[1-a]|11>. Allow an overall scale on the accepted state.
    """
    if a not in (0, 1) or j not in (0, 1):
        raise ValueError("expected a parity bit and a branch bit")
    u, v = map(complex, r)
    if a:
        u, v = v, u
    if j:
        v *= 1j
    norm = abs(u) ** 2 + abs(v) ** 2
    if not norm or not isfinite(norm):
        raise ValueError("expected a nonzero finite accepted resource")
    return _pair(2 * u.conjugate() * v / norm, xr, zr, xd, zd, True)


def score_identity(xr=0, zr=0, xd=0, zd=0):
    """Score the same round trip without the two injection heads."""
    return _pair(1 + 0j, xr, zr, xd, zd, False)


def _check_branch(actual, expected):
    """Check branch mass as well as the linear map, up to global phase."""
    import numpy as np

    overlap = np.sum(expected.conj() * actual, axis=(-2, -1), keepdims=True)
    phase = overlap / np.sum(abs(expected) ** 2, axis=(-2, -1), keepdims=True)
    if not (
        np.allclose(abs(phase), 1, atol=1e-12, rtol=0)
        and np.allclose(actual, phase * expected, atol=1e-12, rtol=0)
    ):
        raise ValueError("incorrect conditional logical map or branch weight")


def _transfer(path, paulis):
    """Every raw branch of a path directed from input to output.

    Write the read bras as 2x2 tensors on the even-odd bonds and the
    preparation kets on the odd-even bonds. A matrix product contracts the
    endpoint of each with the start of the next. Indexing the result by
    output then input requires a final transpose.
    """
    from itertools import product
    import numpy as np

    ident, x, z, _ = paulis
    had = (x + z) * _H

    def bond(axis, parity, left=0, right=0):
        basis, q = (had, z) if axis == "H" else (ident, x)
        # Project on ZZ or XX. On a preparation, the incoming state is
        # |++> or |00>. On a read the individual destructive outcomes
        # specify the row of the complementary measurement basis.
        projector = (np.eye(4) + (-1) ** parity * np.kron(q, q)) / 2
        ket = np.kron(basis[:, left], basis[:, right])
        tensor = (projector @ ket).reshape(2, 2)
        # The signed Bell label is packed in the order ZZ, XX.
        s, t = (parity, left ^ right) if axis == "H" else (left ^ right, parity)
        return tensor, s + 2 * t

    m = len(path) // 2
    records = np.arange(16**m)
    matrices, labels = ident, 0
    for i in range(m):
        blocks, signs = [], []
        for a, b, c, f in product((0, 1), repeat=4):
            read, s = bond(path[2 * i], a, b, c)
            prep, t = bond(path[2 * i + 1], f)
            blocks.append(read.conj() @ prep)
            signs.append(s ^ t)
        select = (records >> (4 * i)) & 15
        matrices = matrices @ np.asarray(blocks)[select]
        labels = labels ^ np.asarray(signs)[select]
    # Four reported bits per link including the preparation parity.
    gates = matrices.transpose(0, 2, 1) * 4**m
    _check_branch(gates, paulis[labels])
    return gates, labels


def _dock(outbound, inbound, paulis, resource):
    """Contract both heads for every entering frame, record and S choice."""
    import numpy as np

    def head(right, parity, read):
        n = len(right)
        matrix = np.zeros((n, 2, 2), dtype=complex)
        matrix[:, 0, 0] = right[np.arange(n), parity]
        matrix[:, 1, 1] = (1 - 2 * read) * right[np.arange(n), 1 - parity]
        return matrix * _H

    # Each one-way map was checked on all records. Representatives for
    # the four Pauli labels suffice here since global phases factor out.
    def representatives(data):
        gates, labels = data
        return gates[[np.flatnonzero(labels == k)[0] for k in range(4)]]

    bits = np.arange(1 << 14)
    x, z, u, v, A, B, h, k, y, c, e, j, rx, rz = ((bits >> i) & 1 for i in range(14))
    forward = representatives(outbound)[x + 2 * z]
    back = representatives(inbound)[rx + 2 * rz]
    first = head(paulis[u + 2 * v] @ resource, A, B)
    y_state = paulis[2 * y] @ np.array([_H, 1j * _H])
    second = head(y_state, c, e)
    # When discarding, trace out the unused source (unit total weight).
    second[j == 0] = np.eye(2)
    matrix = back @ second @ paulis[h + 2 * k] @ first @ forward

    a = A ^ x ^ u
    xf = x ^ h
    zf = z ^ B ^ v ^ k ^ (j & (xf ^ y ^ c ^ e))
    frame = paulis[(xf ^ rx) + 2 * (zf ^ rz)]
    corrected = frame.transpose(0, 2, 1) @ matrix
    # Acting on a Bell half, each recorded head has probability 1/4.
    actual = corrected * (2 ** (1 + j) * _H)[:, None, None]
    expected = np.zeros_like(actual)
    expected[:, 0, 0] = resource[a]
    expected[:, 1, 1] = (1j**j) * resource[1 - a]
    _check_branch(actual, expected)
    return len(bits)


def audit():
    """Finite checks for one through three links and the complete dock path."""
    import numpy as np

    x, z = np.array([[0, 1], [1, 0]]), np.diag([1, -1])
    paulis = np.array([np.eye(2), x, z, x @ z])
    transfers = {}
    for path in ("HV", "HHHV", "HHHHHV"):
        for direction in (path, path[::-1]):
            transfers[direction] = _transfer(direction, paulis)

    forward, back = transfers["HHHV"], transfers["VHHH"]
    maps = back[0][:, None] @ forward[0]
    labels = back[1][:, None] ^ forward[1]
    _check_branch(maps, paulis[labels])
    resources = (T_STATE, np.conjugate(T_STATE), (1, 0), (0, 1), (2 + 1j, -3 - 4j))
    checked = 0
    for r in resources:
        checked += _dock(forward, back, paulis, np.asarray(r) / np.linalg.norm(r))
    return dict(
        transfer_branches={k: len(v[0]) for k, v in transfers.items()},
        round_trip_branches=int(labels.size),
        resources=len(resources),
        dock_branches=checked,
    )


if __name__ == "__main__":
    import json

    print(json.dumps(audit(), indent=2))
