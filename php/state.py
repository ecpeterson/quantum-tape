"""Quantum state carried by the slots of §§2.1 and 5.2.

Each basis qubit costs a byte. Other qubits live in a product of sparse vectors,
with a diagonal circuit still to be applied. A pending node phase is a power of T,
an edge phase a power of CS. All of these commute, even on overlapping supports.
Thus a graph state with T gates can have full computational-basis support while
requiring just two amplitudes per qubit, plus its edges.

H on a vertex absorbs only its incident phases into the relevant factors. Z
measurement substitutes the measured bit into the phase polynomial. Neither
transport nor diagonal gates force a tensor product. We store amplitudes
exactly up to a common scalar, so we can split apart product states after
uncomputation with no numerical cutoff. General circuits can still require
exponential space, and deep circuits may grow large integer coefficients.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
from itertools import product
from math import gcd, sqrt
from random import Random


class StateLimitError(RuntimeError):
    """A sparse factor or a requested output distribution is too large."""


_DIGITS = bytes.maketrans(b"\0\1", b"01")
_SQRT2 = sqrt(2)


# Projective arithmetic in Z[ω], ω = exp(iπ/4). The tuple (a,b,c,d) means
# a + bω + cω² + dω³. Since ω⁴ = -1, H (omitting 1/√2) and every phase
# in the device require only integer operations, even after postselection.
_Amp = tuple[int, int, int, int]
_ZERO = (0, 0, 0, 0)
_ONE = (1, 0, 0, 0)


def _add(x: _Amp, y: _Amp, sign: int = 1) -> _Amp:
    a, b, c, d = x
    e, f, g, h = y
    return a + sign*e, b + sign*f, c + sign*g, d + sign*h


def _mul(x: _Amp, y: _Amp) -> _Amp:
    if x == _ONE:
        return y
    if y == _ONE:
        return x
    a, b, c, d = x
    e, f, g, h = y
    return (a*e - b*h - c*g - d*f, a*f + b*e - c*h - d*g,
            a*g + b*f + c*e - d*h, a*h + b*g + c*f + d*e)


def _rotate(x: _Amp, power: int) -> _Amp:
    a, b, c, d = x
    if power & 4:
        a, b, c, d = -a, -b, -c, -d
    if power & 2:
        a, b, c, d = -c, -d, a, b
    if power & 1:
        a, b, c, d = -d, a, b, c
    return a, b, c, d


def _conj(x: _Amp) -> _Amp:
    a, b, c, d = x
    return a, -d, -c, -b


def _mass(amps) -> tuple[int, int]:
    """Sum of squared moduli in Z[√2], represented as a pair."""
    u = v = 0
    for a, b, c, d in amps:
        u += a*a + b*b + c*c + d*d
        v += a*(b - d) + c*(b + d)
    return u, v


def _ratio(top: tuple[int, int], norm: tuple[int, int]) -> float:
    """Display (a + b√2)/(c + d√2), with positive norm and bounded result.

    Rationalize any cancellation before converting to floating point. Integer
    ratios also work for coefficients much larger than a double can hold.
    """
    a, b = top
    c, d = norm
    if d < 0:
        a, b, c, d = a*c - 2*b*d, b*c - a*d, c*c - 2*d*d, 0
    if a*b < 0:
        a, b, c, d = a*a - 2*b*b, 0, a*c - 2*b*d, a*d - b*c
    return (a/c + b/c * _SQRT2) / (1 + d/c * _SQRT2)


def _nonnegative(a: int, b: int) -> bool:
    """Is a + b√2 ≥ 0? Square only when the terms have opposite signs."""
    if a >= 0:
        return b >= 0 or a*a >= 2*b*b
    return b > 0 and 2*b*b > a*a


def _sample(top: tuple[int, int], norm: tuple[int, int], rng: Random) -> int:
    """Compare a uniform binary fraction with the exact Born probability.

    Given its first 53 bits k, U = (k + U')/2⁵³ with U' uniform on [0,1).
    Thus U < p iff U' < 2⁵³ p - k. Draw more bits only if this new threshold
    falls strictly between zero and one. Random.random supplies 53-bit blocks.
    """
    a, b = top
    c, d = norm
    while True:
        k = int(rng.random() * (1 << 53))
        a, b = (a << 53) - k*c, (b << 53) - k*d
        if _nonnegative(-a, -b):
            return 0
        if _nonnegative(a - c, b - d):
            return 1


def _reduce(amps: dict[int, _Amp], split: bool) -> None:
    """Discard a common scalar, keeping coefficient sizes small during routing."""
    first = next(iter(amps.values()))
    if split and any(first[1:]):
        # Selecting a row or column of a rank-one matrix duplicates a scalar.
        # Make its leading entry an integer by multiplying by the other three
        # algebraic conjugates, then remove any common integer divisor.
        u, v = _mass((first,))
        multiplier = _mul(_conj(first), (u, -v, 0, v))
        for key in amps:
            amps[key] = _mul(amps[key], multiplier)
    divisor = 0
    for coeffs in amps.values():
        divisor = gcd(divisor, *coeffs)
        if divisor == 1:
            return
    for key, (a, b, c, d) in amps.items():
        amps[key] = a // divisor, b // divisor, c // divisor, d // divisor


@dataclass(eq=False, slots=True)
class _Qubit:
    label: int
    phase: int = 0
    edges: dict[_Qubit, int] = field(default_factory=dict)
    factor: _Factor = field(init=False)
    bit: int = field(init=False)


@dataclass(eq=False)
class _Factor:
    qubits: tuple[_Qubit, ...]  # qubits[k] corresponds to bit k of each key
    amps: dict[int, _Amp]

    @cached_property
    def norm(self):
        # The only in-place change permitted on an existing vector is a
        # permutation of its keys by X, which preserves the norm.
        return _mass(self.amps.values())


def _factorize(qubits: tuple[_Qubit, ...], amps: dict[int, _Amp]):
    """Extract every separable singleton, especially after a decomposed SWAP.

    Regard bit k as the column index of a two-column matrix. A product
    requires both entries of each nonzero row and all rows proportional.
    Test the minors exactly. Iterate high bits first so indices stay valid.
    """
    split = False
    for k in reversed(range(len(qubits))):
        if len(amps) < 4 or len(amps) % 2:
            break
        mask = 1 << k
        first = next(iter(amps)) & ~mask
        if first not in amps or (first | mask) not in amps:
            continue
        low, high = amps[first], amps[first | mask]
        for key, a in amps.items():
            if (key ^ mask) not in amps:
                break
            if not key & mask and _mul(a, high) != _mul(amps[key | mask], low):
                break
        else:
            single = {0: low, 1: high}
            _reduce(single, True)
            yield _Factor((qubits[k],), single)
            split = True
            qubits = qubits[:k] + qubits[k + 1:]
            amps = {
                (key & (mask - 1)) | ((key >> (k + 1)) << k): a
                for key, a in amps.items() if not key & mask
            }
    _reduce(amps, split)
    yield _Factor(qubits, amps)


def _controls(q: _Qubit) -> dict[_Factor, list[int]]:
    """Group the neighbors of q by factor, as masks for CS and CS²."""
    masks = {q.factor: [0, 0]}
    for neighbor, power in q.edges.items():
        pair = masks.setdefault(neighbor.factor, [0, 0])
        if power & 1:
            pair[0] |= 1 << neighbor.bit
        if power & 2:
            pair[1] |= 1 << neighbor.bit
    return masks


def _ones(q: _Qubit) -> tuple[int, int]:
    mask = 1 << q.bit
    return _mass(a for word, a in q.factor.amps.items() if word & mask)


def _exponent(masks: list[int], word: int) -> int:
    """Power of T contributed by neighbors in this branch when q = 1."""
    return 2 * (word & masks[0]).bit_count() + 4 * (word & masks[1]).bit_count()


def _disconnect(q: _Qubit, value: int = 0) -> None:
    for neighbor, power in q.edges.items():
        del neighbor.edges[q]
        if value:
            neighbor.phase = (neighbor.phase + 2 * power) % 8
    q.edges.clear()


class State:
    """Start in |0⟩^n. Indices are zero based. Measurements use a private RNG.

    max_terms bounds each materialized sparse factor, independently of n.
    Amplitudes are exact up to a scalar. Sampling compares random bits
    with exact Born weights. Reported observables use double precision.
    """

    def __init__(self, n: int, seed: int = 0, max_terms: int = 262144):
        if not isinstance(n, int) or n < 0:
            raise ValueError("n must be a nonnegative integer")
        if not isinstance(max_terms, int) or max_terms < 1:
            raise ValueError("max_terms must be a positive integer")
        self.n = n
        self.max_terms = max_terms
        self._rng = Random(seed)
        self._basis = bytearray(n)
        self._active: dict[int, _Qubit] = {}
        self._terms = self.peak_terms = n

    def _get(self, i: int) -> _Qubit | None:
        if not isinstance(i, int) or not 0 <= i < self.n:
            raise IndexError(f"qubit {i} outside [0, {self.n})")
        return self._active.get(i)

    def _factors(self) -> dict[_Factor, None]:
        return dict.fromkeys(q.factor for q in self._active.values())

    @property
    def term_count(self) -> int:
        """Sum of sparse vector lengths, counting each basis bit as one term."""
        return self._terms

    @property
    def largest_factor(self) -> int:
        """Maximum width in qubits of a materialized factor."""
        return max((len(f.qubits) for f in self._factors()), default=int(self.n > 0))

    def component(self, i: int) -> tuple[int, ...]:
        """Connected labels via vectors and phase edges, an upper bound on entanglement."""
        q = self._get(i)
        if q is None:
            return (i,)
        seen = {q.factor}
        stack = [q.factor]
        while stack:
            for vertex in stack.pop().qubits:
                for neighbor in vertex.edges:
                    if neighbor.factor not in seen:
                        seen.add(neighbor.factor)
                        stack.append(neighbor.factor)
        return tuple(sorted(v.label for f in seen for v in f.qubits))

    def _replace(self, qubits: tuple[_Qubit, ...], amps: dict[int, _Amp], old: int) -> None:
        """Peel off constant bits and refactor the remaining support."""
        first = next(iter(amps))
        varying = 0
        for word in amps:
            varying |= first ^ word
        live = []
        for k, q in enumerate(qubits):
            if (varying >> k) & 1:
                live.append(k)
            else:
                value = (first >> k) & 1
                _disconnect(q, value)
                self._basis[q.label] = value
                del self._active[q.label]
                del q.factor
        fixed = len(qubits) - len(live)
        self._terms += fixed - old
        if not live:
            self.peak_terms = max(self.peak_terms, self._terms)
            return
        if fixed:
            # Remove holes in factor keys, so repeated resets do not grow them.
            qubits = tuple(qubits[k] for k in live)
            amps = {
                sum(((word >> k) & 1) << j for j, k in enumerate(live)): a
                for word, a in amps.items()
            }
        for f in _factorize(qubits, amps):
            self._terms += len(f.amps)
            for k, q in enumerate(f.qubits):
                q.factor, q.bit = f, k
                self._active[q.label] = q
        self.peak_terms = max(self.peak_terms, self._terms)

    def _guard(self, size: int) -> None:
        if size > self.max_terms:
            raise StateLimitError(
                f"H would require at least {size:,} terms in one factor "
                f"(max_terms={self.max_terms:,})"
            )

    def h(self, i: int) -> None:
        """Hadamard, evaluating exactly the incident part of the phase circuit."""
        q = self._get(i)
        if q is None:
            self._guard(2)
            sign = -1 if self._basis[i] else 1
            self._replace((_Qubit(i),), {0: _ONE, 1: (sign, 0, 0, 0)}, 1)
            return
        groups = _controls(q)
        # An H can at most halve the support, even with perfect cancellation.
        size = 1
        for f in groups:
            size *= len(f.amps)
            self._guard((size + 1) // 2)
        old = sum(len(f.amps) for f in groups)
        qubits = tuple(v for f in groups for v in f.qubits)
        local = groups.pop(q.factor)
        mask = 1 << q.bit
        source = q.factor.amps
        out = {}
        # Stream the other factors. No dense joint vector is allocated.
        for branch in product(*(f.amps.items() for f in groups)):
            offset = len(q.factor.qubits)
            prefix, scale, phase = 0, _ONE, q.phase
            for (f, masks), (word, a) in zip(groups.items(), branch):
                prefix |= word << offset
                offset += len(f.qubits)
                scale = _mul(scale, a)
                phase += _exponent(masks, word)
            for word in source:
                if word & mask and (word ^ mask) in source:
                    continue  # already handled by the q = 0 member of the pair
                low = word & ~mask
                a = source.get(low, _ZERO)
                b = _rotate(source.get(low | mask, _ZERO), phase + _exponent(local, low))
                plus, minus = _add(a, b), _add(a, b, -1)
                if plus != _ZERO:
                    out[prefix | low] = _mul(plus, scale)
                if minus != _ZERO:
                    out[prefix | low | mask] = _mul(minus, scale)
                self._guard(len(out))
        # Commit only after the entire gate fits in the configured budget.
        q.phase = 0
        _disconnect(q)
        self._replace(qubits, out, old)

    def t(self, i: int) -> None:
        if (q := self._get(i)) is not None:
            q.phase = (q.phase + 1) % 8

    def z(self, i: int) -> None:
        if (q := self._get(i)) is not None:
            q.phase = (q.phase + 4) % 8

    def x(self, i: int) -> None:
        q = self._get(i)
        if q is None:
            self._basis[i] ^= 1
            return
        # Substitute 1-x for x in all pending phases, discarding a global phase.
        q.phase = -q.phase % 8
        for neighbor, k in q.edges.items():
            neighbor.phase = (neighbor.phase + 2 * k) % 8
            neighbor.edges[q] = q.edges[neighbor] = -k % 4
        mask = 1 << q.bit
        q.factor.amps = {word ^ mask: a for word, a in q.factor.amps.items()}

    def _controlled_phase(self, i: int, j: int, power: int) -> None:
        a, b = self._get(i), self._get(j)
        if i == j:
            raise ValueError("controlled phase requires two distinct qubits")
        if a is None or b is None:
            if a is not None and self._basis[j]:
                a.phase = (a.phase + 2 * power) % 8
            if b is not None and self._basis[i]:
                b.phase = (b.phase + 2 * power) % 8
            return
        k = (a.edges.get(b, 0) + power) % 4
        if k:
            a.edges[b] = b.edges[a] = k
        else:
            del a.edges[b], b.edges[a]

    def cs(self, i: int, j: int) -> None:
        self._controlled_phase(i, j, 1)

    def cz(self, i: int, j: int) -> None:
        self._controlled_phase(i, j, 2)

    def swap(self, i: int, j: int) -> None:
        """Relabel two qubits without touching amplitudes or pending edges."""
        a, b = self._get(i), self._get(j)
        self._basis[i], self._basis[j] = self._basis[j], self._basis[i]
        self._active.pop(i, None)
        self._active.pop(j, None)
        if a is not None:
            a.label = j
            self._active[j] = a
        if b is not None:
            b.label = i
            self._active[i] = b

    def probability(self, i: int) -> float:
        """Born probability of 1. All pending phases drop out."""
        q = self._get(i)
        if q is None:
            return float(self._basis[i])
        return _ratio(_ones(q), q.factor.norm)

    def bloch(self, i: int) -> tuple[float, float, float]:
        """Return ⟨X⟩, ⟨Y⟩, ⟨Z⟩, tracing over other factors independently."""
        q = self._get(i)
        z = 1 - 2 * self.probability(i)
        if q is None:
            return 0.0, 0.0, z
        mask = 1 << q.bit
        coherence = 1
        for f, masks in _controls(q).items():
            overlap = _ZERO
            for word, a in f.amps.items():
                if f is q.factor and word & mask:
                    continue
                b = f.amps.get(word | mask, _ZERO) if f is q.factor else a
                term = _rotate(_mul(_conj(a), b), _exponent(masks, word))
                overlap = _add(overlap, term)
            if f is q.factor:
                overlap = _rotate(overlap, q.phase)
            a, b, c, d = overlap
            # 2 Re = 2a + (b-d)√2 and 2 Im = 2c + (b+d)√2.
            coherence *= complex(_ratio((2*a, b - d), f.norm), _ratio((2*c, b + d), f.norm))
            if f is not q.factor:
                coherence /= 2
        return coherence.real, coherence.imag, z

    def measure(self, i: int, *, rng=None) -> int:
        """Sample Z and collapse, preserving correlations with remote qubits."""
        q = self._get(i)
        if q is None:
            return self._basis[i]
        result = _sample(_ones(q), q.factor.norm, self._rng if rng is None else rng)
        mask = 1 << q.bit
        f = q.factor
        amps = {k: a for k, a in f.amps.items() if bool(k & mask) == result}
        self._replace(f.qubits, amps, len(f.amps))
        return result

    def reset(self, i: int, value: int = 1, *, rng=None) -> int:
        """Measure, return the old bit and prepare |1⟩ (§2.1.5) or |0⟩."""
        if value not in (0, 1):
            raise ValueError("reset value must be 0 or 1")
        outcome = self.measure(i, rng=rng)
        self._basis[i] = int(value)
        return outcome

    def release(self, start: int) -> None:
        """Remove a suffix of workspace registers after reset to zero."""
        if not 0 <= start <= self.n:
            raise ValueError("invalid workspace boundary")
        if any(i >= start for i in self._active) or any(self._basis[start:]):
            raise ValueError("reset workspace before release")
        self._terms -= self.n - start
        self.n = start
        del self._basis[start:]

    def probabilities(self, limit: int = 65536) -> dict[str, float]:
        """Enumerate nonzero Z outcomes with q0 leftmost, up to limit rows.

        Even a modest number of rows can be enormous on a wide tape. Guard
        the output bit strings themselves at 64 MiB before allocating them.
        """
        if not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive integer")
        factors = self._factors()
        count = 1
        for f in factors:
            count *= len(f.amps)
            if count > limit:
                raise StateLimitError(f"distribution exceeds {limit:,} rows")
        if self.n * count > 64 * 1024**2:
            raise StateLimitError("distribution bit strings exceed 64 MiB")
        bits = self._basis.copy()
        output = {}
        for branch in product(*(f.amps.items() for f in factors)):
            p = 1.0
            for f, (word, a) in zip(factors, branch):
                p *= _ratio(_mass((a,)), f.norm)
                for v in f.qubits:
                    bits[v.label] = (word >> v.bit) & 1
            output[bits.translate(_DIGITS).decode("ascii")] = p
        return output
