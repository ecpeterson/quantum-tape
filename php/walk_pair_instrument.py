"""Signed logical instrument of the two-ring consumer on arbitrary data.

Fix the realized factory branches J and the installed S bit j throughout.
Pauli differences and reported parity differences are binary. A Kraus
matrix includes the probability of factory acceptance and of selecting j,
conditional on J. There is no fair-parity assumption on the data.

Run python -m php.walk_pair_instrument to check the initial-X quotient and
the action of one or two marked factory inputs on this instrument.
"""

from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations, product
import json
from math import sqrt
from pathlib import Path
from random import Random

import numpy as np

from .walk_factory_theory import MASKS, Signature, accept_amplitudes, signature
from .walk_pair import cx


@dataclass(frozen=True)
class Joined:
    rotations: int  # 15 discrepancies in the directions of the T rotations
    checks: int  # four factory X readout flips
    selector: int  # installed j XOR ideal-frame first ZZ parity a
    output: int  # X0..X4, Z0..Z4 after the return CNOT

    def word(self):
        """The low eleven bits use the same convention as walk_pair_audit."""
        return self.output | self.selector << 10 | self.checks << 11 | self.rotations << 15

    @staticmethod
    def unpack(word):
        return Joined(word >> 15, word >> 11 & 15, word >> 10 & 1, word & 1023)


def joined(factory, data, port, fix, j):
    """Compose a factory Signature, arriving data, Bell transfer and FIX.

    The incoming factory's final known X has already converted T† to T.
    Its extra X shifts the ZZ parity. Its extra Z can pass through the
    injection to Z4, then becomes Z0 Z4 through the return CNOT.
    """
    if j not in (0, 1):
        raise ValueError("expected discard or S")
    x4 = (data >> 4) & 1
    selector = factory.x0 ^ (port & 1) ^ x4 ^ (fix >> 10 & 1)
    z4 = (factory.z & 1) ^ (port >> 1 & 1) ^ (j & x4)
    return Joined(factory.selector, factory.z >> 1, selector, cx(data ^ z4 << 9) ^ (fix & 1023))


@lru_cache(maxsize=512)
def initial_basis(branches, j):
    """Image of the five initial X stabilizers on this realized branch."""
    basis = {}
    for i in range(5):
        factory = signature([0, 1 << i] + [0] * 33, branches)
        w = joined(factory, 0, 0, 0, j).word()
        while w:
            p = w.bit_length() - 1
            if p not in basis:
                basis[p] = w
                break
            w ^= basis[p]
    return tuple(sorted(basis.items(), reverse=True))


def canonical(sig, branches, j):
    """Changing the representative can relabel a. Keep j fixed."""
    word = sig.word()
    for p, mask in initial_basis(branches, j):
        if word >> p & 1:
            word ^= mask
    return Joined.unpack(word)


def consume(resource, selector, output, j):
    """Conditional Kraus matrix for one reported branch on five data wires.

    Resource amplitudes exclude the final X and Z *discrepancies*, which
    have already been absorbed into selector and output. Column k carries
    parity b = D0 XOR D4 on D4 between the two CNOTs. Measuring ZZ leaves
    the corresponding amplitude r[a XOR b]. The X readout byproduct is
    folded into the frame, so its two raw outcomes are combined here.
    """
    a = j ^ selector
    diagonal = resource[a], (1j**j) * resource[1 - a]
    op = np.zeros((32, 32), dtype=complex)
    for k in range(32):
        b = (k ^ (k >> 4)) & 1
        op[k ^ (output & 31), k] = (-1) ** ((k & (output >> 5)).bit_count()) * diagonal[b]
    return op


def kraus(sig, branches, j):
    """Acceptance and consumption jointly, including zero-mass outcomes."""
    s = Signature(sig.rotations, sig.checks << 1, 0)
    a, b = accept_amplitudes(s, branches)
    # The nominal state has relative phase exp(-i pi/4) before the known X.
    r = (b * (1 - 1j) / 32, a / sqrt(512))
    return consume(r, sig.selector, sig.output, j)


def _phase_error(actual, reference):
    """Largest element discrepancy after aligning a common scalar phase."""
    overlap = np.vdot(reference, actual)
    phase = overlap / abs(overlap) if overlap else 1
    return float(np.max(np.abs(actual - phase * reference)))


def _marked():
    """Every nonempty combination of mark generators on up to two tips."""
    for n in (0, 1, 2):
        for group in combinations(range(15), n):
            for choices in product((1, 2, 3), repeat=n):
                directions = z = 0
                for i, choice in zip(group, choices):
                    if choice & 1:
                        directions ^= 1 << i
                    if choice & 2:
                        z ^= MASKS[i]
                # Outside these sites J never enters the amplitude sum.
                for bits in product((0, 1), repeat=n):
                    branches = sum(bit << i for i, bit in zip(group, bits))
                    yield n, branches, Signature(directions, z, 0)


def _prefix(piece, lap, n):
    """Extract the actual first lap and absolute indices of relevant reports."""
    import stim

    prefix, selector, checks = [], [], []
    tick = cursor = 0
    first_end = lap_end = None
    for op in stim.Circuit(piece.text):
        if op.name == "TICK":
            tick += 1
            if tick == 7:
                first_end = cursor
            if tick == 6 * lap + 1:
                lap_end = cursor
        if op.name == "OBSERVABLE_INCLUDE":
            if op.gate_args_copy() == [10]:
                for t in op.targets_copy():
                    if t.is_measurement_record_target:
                        v = cursor + t.value
                        if not 0 <= v < first_end:
                            raise ValueError("late selector report")
                        selector.append(v)
                    else:
                        selector.append(str(t))
        elif op.name == "DETECTOR":
            if len(checks) < n:
                terms = tuple(cursor + t.value for t in op.targets_copy())
                if not terms or not 0 <= min(terms) <= max(terms) < lap_end:
                    raise ValueError("detector depends on the second lap")
                checks.append(terms)
        elif tick <= 6 * lap:
            prefix.append(op)
        cursor += op.num_measurements
    if not any(isinstance(t, int) for t in selector) or len(checks) != n:
        raise ValueError("incomplete common prefix")
    return prefix, selector, checks


def common_prefix(d):
    """Audit both the gate circuit and the decoder's prefix geometry.

    Equality includes ordered dictionary ties. The ten other packet bits
    depend on the later S choice and never vote on the prefix.
    """
    from .walk_pair_graph import Tape
    from .walk_pair_parts import part

    a, b = (part(d, f"FIX{j}") for j in (0, 1))
    lap = 14 * (d + 1)
    n = next(i for i, p in enumerate(a.pos) if p[0] >= lap)
    if a.pos[:n] != b.pos[:n] or b.pos[n][0] < lap:
        raise ValueError("different first-lap geometry")
    if _prefix(a, lap, n) != _prefix(b, lap, n):
        raise ValueError("different first-lap gates or measurement terms")
    if a.pages.offsets[: n + 1] != b.pages.offsets[: n + 1]:
        raise ValueError("different first-lap physical lookup offsets")

    def filtered(piece):
        book = piece.pages
        rows = np.frombuffer(book.data, dtype="<u2").reshape(-1, 4)
        limit = book.offsets[n] // book.entry.size
        selected = np.flatnonzero(rows[:, 3] & 1024)
        ends = np.searchsorted(book.offsets, selected * book.entry.size, side="right") - 1
        physical_end = max(piece.pos[v][0] for v in ends)
        edges = [(e.detectors, e.label & 1024) for e in piece.edges if max(e.detectors) < n]
        elementary_end = max(
            piece.pos[v][0] for e in piece.edges if e.label & 1024 for v in e.detectors
        )
        # Include every ordered incidence row, even when the hit sets coincide.
        pages = rows[:limit].copy()
        pages[:, 3] &= 1024
        return (len(ends), physical_end, elementary_end), edges, pages

    timing, edges, rows = filtered(a)
    other, alt, pages = filtered(b)
    if timing != other or edges != alt or not np.array_equal(rows, pages):
        raise ValueError("different first-lap votes or selector labels")
    count, physical_end, elementary_end = timing
    ready = max(physical_end, elementary_end) + Tape(d, policy="pairs").delays[-1]
    # The pair filter's inverse incidence can consult nearby geometry even
    # when a candidate is later rejected for exceeding the data cutoff.
    if physical_end > elementary_end or ready + 2 >= lap:
        raise ValueError("selector deadline lacks a common neighborhood")
    return dict(
        d=d,
        common_detectors=n,
        common_elementary_edges=len(edges),
        common_physical_signatures=len(rows),
        selector_physical_signatures=count,
        last_physical_endpoint=physical_end,
        last_elementary_endpoint=elementary_end,
        pairs_through=ready,
        deadline=lap,
    )


def audit():
    """Check equality of full operators up to phase, including their norms."""
    from .walk_factory_theory import mass

    w = (1 + 1j) / sqrt(2)
    target = np.diag([w if (k ^ (k >> 4)) & 1 else 1 for k in range(32)])
    counts = [0, 0, 0]
    zero = [0, 0, 0]
    worst = 0
    for n, branches, s in _marked():
        probability, _ = mass(s, branches)
        for j in (0, 1):
            sig = canonical(joined(s, 0, 0, 0, j), branches, j)
            ref = target * sqrt(float(probability) / 2)
            worst = max(worst, _phase_error(kraus(sig, branches, j), ref))
            counts[n] += 1
            zero[n] += int(not probability)

    rng = Random(613)
    runs = 0
    changed = 0
    for _ in range(32):
        branches = rng.getrandbits(15)
        for j in (0, 1):
            basis = initial_basis(branches, j)
            if len(basis) != 5:
                raise ValueError("wrong quotient rank")
            sig = Joined.unpack(rng.getrandbits(30))
            ref = kraus(sig, branches, j)
            for mask in range(32):
                word = sig.word()
                for i, (_, row) in enumerate(basis):
                    if mask >> i & 1:
                        word ^= row
                alt = Joined.unpack(word)
                if canonical(alt, branches, j) != canonical(sig, branches, j):
                    raise ValueError("different quotient representatives")
                worst = max(worst, _phase_error(kraus(alt, branches, j), ref))
                runs += 1
                changed += int(alt.selector != sig.selector)
    if worst > 1e-12:
        raise ValueError("instrument discrepancy")
    return dict(
        raw_bits=30,
        quotient_bits=25,
        operators_by_mark_count=counts,
        zero_mass_by_mark_count=zero,
        quotient_trials=runs,
        changed_selector_labels=changed,
        max_entry_error=worst,
    )


if __name__ == "__main__":
    result = audit()
    result["prefix"] = [common_prefix(d) for d in (3, 5, 7)]
    path = Path(__file__).resolve().parents[1] / "docs" / "walk-pair-instrument.json"
    path.write_text(json.dumps(result, indent=2) + "\n")
    print(result)
