"""Physical single faults and reset strings on one NARROW lap.

Only the two surviving detector IDs in chain.hits are decoder input. The
internal vertices, fault locations and logical signs are ground truth for
scoring. For the usual signed decoding graph use

    g = sheet(d, (template, False, ""))

where g.pos[v] is a comparison and comoving site, g.near[u][v] a packet
mask and g.bound[v] the mask of a free endpoint, if present.
"""

from dataclasses import dataclass
from functools import lru_cache, reduce
from operator import xor

import stim

from .walk_atlas_witness import TEMPLATES, coordinates
from .walk_dual import sheet
from .walk_faults import _wire, slab


def single_faults(d):
    """Yield distinct intact (detector IDs, packet mask) signatures for NARROW.

    Both ideal stabilizer probes are present. In particular, hits on the final
    scoring row have IDs starting at sheet(d, ("NARROW", False, "")).n.
    A single depolarizing location contributes each allowed Pauli effect,
    including effects with more than two detectors. Stim coalesces identical
    signatures. Ignore those probabilities entirely and take no products of
    error terms. Retain even a zero-hit signature with a nonzero logical mask.
    """
    c = slab(d, ("NARROW", False, ""), 0.001, 0.0001)
    yield from _single_faults(c)


def _single_faults(c):
    """Stream one pair of detector footprint and packet mask per DEM term."""
    for op in c.detector_error_model(decompose_errors=False).flattened():
        if op.type != "error":
            continue
        hits, mask = [], 0
        for target in op.targets_copy():
            if target.is_relative_detector_id():
                hits.append(target.val)
            elif target.is_logical_observable_id():
                mask ^= 1 << target.val
            else:
                raise ValueError("unexpected separator in an intact fault")
        if hits or mask:
            yield tuple(sorted(hits)), mask


@dataclass(frozen=True)
class ResetChain:
    vertices: tuple[int, ...]
    positions: tuple[tuple[int, int, int], tuple[int, int, int]]
    basis: str
    faults: tuple[tuple[int, int], ...]  # Stim tick, qubit
    masks: tuple[int, ...]

    @property
    def hits(self):
        return self.vertices[0], self.vertices[-1]

    @property
    def actual(self):
        return reduce(xor, self.masks, 0)


def _reset_circuit(d, key):
    """Keep only intact reset channels in the first three surgery windows."""
    c = slab(d, key, 0.001, 0.0001)
    out = stim.Circuit()
    tick = start = 0
    for i, op in enumerate(c):
        if op.name == "TICK":
            tick += 1
            if tick > 6 * 3 * d:
                break
        if op.name in ("X_ERROR", "Z_ERROR"):
            out += c[start:i].without_noise()
            out.append(op)
            start = i + 1
    out += c[start:].without_noise()
    return out


@lru_cache(maxsize=12)
def _temporal_resets(d, template):
    """Index edges certified by Stim, independently of any DEM decomposition."""
    if template not in TEMPLATES:
        raise ValueError("expected a NARROW route")
    key = template, False, ""
    g = sheet(d, key)
    edges = {}
    for error in _reset_circuit(d, key).explain_detector_error_model_errors():
        terms = [e.dem_target for e in error.dem_error_terms]
        pair = [term.val for term in terms if term.is_relative_detector_id()]
        if len(pair) != 2:
            continue
        u, v = pair
        t, x, y = g.pos[u]
        if g.pos[v] != (t + 1, x, y):
            continue
        # Two adjacent patches in the first row, including their seam.
        if not (0 <= x < 2 * (d + 1) and 0 <= y < d + 1):
            continue
        mask = sum(1 << term.val for term in terms if term.is_logical_observable_id())
        if g.near[u].get(v) != mask:
            raise ValueError("reset label disagrees with the signed detector graph")
        for loc in error.circuit_error_locations:
            tick = loc.tick_offset
            (pauli,) = loc.flipped_pauli_product
            qubit = pauli.gate_target.value
            basis = {"X_ERROR": "Z", "Z_ERROR": "X"}[loc.instruction_targets.gate]
            if tick != 6 * t + 1 or qubit != _wire(d, (2 * x + t, 2 * y + t % 2)):
                raise ValueError("reset fault missed the moving check")
            if u in edges:
                raise ValueError("ambiguous moving check")
            edges[u] = (v, basis, (tick, qubit), mask)
    return edges


def reset_chains(d, template="NARROW", span=3, *, cross=False):
    """Yield all straight strings of span consecutive reset faults on one check.

    By default, both endpoints are in the ZZ comparison rows [d, 2d).
    With cross=True, any overlap of the detector path with those rows
    suffices. This includes crossings of either adjacent XX window.
    """
    if d < 3 or d % 2 == 0 or not 1 <= span <= d:
        raise ValueError("need odd d >= 3 and 1 <= span <= d")
    edges = _temporal_resets(d, template)
    g = sheet(d, (template, False, ""))
    for u in sorted(edges):
        t = g.pos[u][0]
        if cross:
            if t + span < d or t >= 2 * d:
                continue
        elif t < d or t + span >= 2 * d:
            continue
        vertices, faults, masks = [u], [], []
        basis = edges[u][1]
        v = u
        for _ in range(span):
            if v not in edges or edges[v][1] != basis:
                break
            v, _, location, mask = edges[v]
            vertices.append(v)
            faults.append(location)
            masks.append(mask)
        else:
            yield ResetChain(
                tuple(vertices),
                (g.pos[u], g.pos[v]),
                basis,
                tuple(faults),
                tuple(masks),
            )


def reset_chain(d, template="NARROW", span=3):
    """Single canonical obstruction from walk_atlas_witness, without decoding."""
    path = coordinates(d, span)
    (chain,) = (
        case
        for case in reset_chains(d, template, span)
        if case.positions == (path[0], path[-1])
    )
    return chain
