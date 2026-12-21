"""Measurement-only Pauli flows of the two-ring Clifford templates.

The circuit's Pauli targets describe its open logical ports. Its record
targets are XORs of real M/MX results. They include the unpredictable
byproducts of noiseless surgery, even when there are no detector events.
"""

from functools import lru_cache

import numpy as np

from .walk_pair_cover import NAMES
from .walk_pair_parities import _source


@lru_cache(maxsize=15)
def _flows(name):
    _, circuit = _source(NAMES.index(name) + 1)
    masks = np.zeros(circuit.num_measurements, dtype=np.uint16)
    tick = at = 0
    first = last = None
    for op in circuit:
        if op.name == "TICK":
            tick += 1
        elif op.name == "OBSERVABLE_INCLUDE":
            bit = int(op.gate_args_copy()[0])
            if not 0 <= bit < 14:
                raise ValueError(("unknown logical flow", name, bit))
            for t in op.targets_copy():
                if t.is_measurement_record_target:
                    if not 0 <= at + t.value < at:
                        raise ValueError("invalid record target")
                    masks[at + t.value] ^= 1 << bit
        elif op.num_measurements:
            if op.name in ("M", "MX"):
                if first is None:
                    first = at
                last = at + op.num_measurements
            elif op.name != "MPP" or tick not in (0, circuit.num_ticks):
                raise ValueError("unexpected measurement")
            at += op.num_measurements
    if first is None or masks[:first].any() or masks[last:].any():
        raise ValueError(("nonphysical measurement in logical flow", name))
    return masks, first, last


@lru_cache(maxsize=15)
def taps(name):
    masks, _, _ = _flows(name)
    return tuple(np.flatnonzero(masks & (1 << bit)) for bit in range(14))


def rec_word(name, raw):
    """Project the physical record onto the 14 local flow bits (no corrections)."""
    return sum(int(np.logical_xor.reduce(raw[ids])) << bit for bit, ids in enumerate(taps(name)))


def _packet(block):
    if block.hits.aligned is None:
        raise ValueError("missing predecessor record")
    if not hasattr(block.hits, "measured_packet"):
        block.hits.measured_packet = rec_word(block.piece.name, block.hits.aligned)
    return block.hits.measured_packet


def local_target(blocks, i, meters):
    """Translate a sampled instrument outcome into the current piece's basis.

    Simulation only. Evaluate completed pieces in the same Pauli coordinates
    as the logical instrument. No future branch or decoder packet is needed.
    """
    from .walk_factory_theory import signature
    from .walk_pair import cx

    name = blocks[i].piece.name
    dock = name in ("FIX0", "FIX1")
    if not dock and name not in ("T+Y", "CHECK"):
        return None
    attempt = (i - 72 if dock else i) // 70
    base = 70 * attempt
    packets = [0] * 35
    branches = 0
    for lap in range(min(35, (i - base) // 2)):
        block = blocks[base + 2 * lap]
        packets[lap] = _packet(block)
        if block.piece.name in ("S", "S+NARROW"):
            branches |= 1 << ((lap - 3) // 2)
    sig = signature(packets, branches)
    if dock:
        data = 0
        for j in range(1, base + 70, 2):
            if blocks[j].piece.name == "CX":
                data = cx(data)
            data ^= _packet(blocks[j])
        # The nominal X on F0 converts the accepted T dagger resource to T.
        return meters[16 * (attempt + 1)] ^ sig.x0 ^ (data >> 4 & 1) ^ 1
    if name == "CHECK":
        return meters[16 * attempt + 15] ^ (sig.z >> 1)
    head = (i - base) // 4 - 1
    return meters[16 * attempt + head] ^ (sig.selector >> head & 1)


@lru_cache(maxsize=15)
def _physical(name):
    masks, first, last = _flows(name)
    result = masks[first:last].copy()
    if name == "FIX0":
        # Keep the change to Z0 Z4 if the common prefix later takes S.
        from .walk_pair_parities import counts

        n = sum(counts(NAMES.index(name) + 1)[:112]) - first
        delta = result[:n] ^ _physical("FIX1")[:n]
        if np.any((delta != 0) & (delta != 544)):
            raise ValueError("unsupported FIX prefix change")
        result[:n] |= (delta != 0).astype(np.uint16) << 14
    return result


class FlowROM:
    """Intern read-bundle masks and complete sequences, co-issued with gates."""

    def __init__(self):
        self.patterns = {}
        self.rows = {}
        self.seen = {}

    def bundle(self, name, dt, start, length):
        if start != self.seen.get(name, 0) or not 1 <= length <= 8:
            raise ValueError("discontinuous measurement bundle")
        self.seen[name] = start + length
        masks = _physical(name)[start : start + length]
        if name in ("T+Y", "CHECK", "FIX0", "FIX1"):
            end = {"T+Y": 8, "CHECK": 6, "FIX0": 0, "FIX1": 0}[name]
            if dt > end and np.any(masks & (15360 if name == "CHECK" else 1024)):
                raise ValueError(("late logical result", name, dt))
        word = sum(int(mask) << (15 * k) for k, mask in enumerate(masks))
        index = self.patterns.setdefault(word, len(self.patterns))
        self.rows.setdefault((NAMES.index(name) + 1) * 256 + dt, []).append(index)

    def write(self, folder):
        from .walk_pair_stencils import _write

        if any(self.seen[name] != len(_physical(name)) for name in NAMES):
            raise ValueError("incomplete flow")
        entries, keys, pointers = [0], {}, [0] * 4096
        for addr, indices in self.rows.items():
            seq = tuple(indices)
            if seq not in keys:
                keys[seq] = len(entries)
                entries.extend(seq)
            pointers[addr] = keys[seq]
        size = _write(folder, "flow_index", 9, entries, 32768)
        size += _write(folder, "flow_vector", 120, list(self.patterns), 512)
        return pointers, dict(bytes=size, entries=len(entries), patterns=len(self.patterns))
