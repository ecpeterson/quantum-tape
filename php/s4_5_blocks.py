"""§§2.2.1–2, 4.5. Independent Pauli faults before ideal memory recovery.

Use the Shor tile in s4_5_memory as a concrete finite model. A fixed Pauli
pattern has a deterministic syndrome and induces a Pauli on the recovered
logical state, including when that state is entangled with another slot.
This model excludes faults inside the recovery circuit or other gates.
"""

from functools import lru_cache
from itertools import product
from math import fsum, prod


# Ignore global phases. A Pauli is X^x Z^z, and H exchanges the two bits.
_BITS = {"I": (0, 0), "X": (1, 0), "Y": (1, 1), "Z": (0, 1)}
_PAULI = {bits: op for op, bits in _BITS.items()}
_H = {"I": "I", "X": "Z", "Y": "Y", "Z": "X"}


def _majority(triple):
    """Action of s4_5_memory._majority on an encoded repetition triple."""
    x, z = zip(*(_BITS[op] for op in triple))
    return _PAULI[int(sum(x) >= 2), sum(z) % 2]


def logical_pauli(pattern: str) -> str:
    """Decode one Shor block. The nine I/X/Y/Z characters are in lane order."""
    if len(pattern) != 9 or any(op not in _BITS for op in pattern):
        raise ValueError("expected nine Pauli labels from I, X, Y, Z")
    heads = [_H[_majority(pattern[i:i+3])] for i in (0, 3, 6)]
    return _majority(heads)


# Group the 64 possible input triples by residual Pauli, once.
_TRIPLES = {op: [] for op in _BITS}
for _triple in product(_BITS, repeat=3):
    _TRIPLES[_majority(_triple)].append(_triple)


def _decode_triples(channel):
    """Push the full joint X/Z distribution through ideal majority recovery."""
    weights = {
        op: fsum(prod(channel[letter] for letter in triple) for triple in triples)
        for op, triples in _TRIPLES.items()
    }
    norm = fsum(weights.values())
    return {op: weight / norm for op, weight in weights.items()}


@lru_cache(maxsize=128)
def _weights(p, levels):
    channel = {"I": 1 - p, "X": p / 3, "Y": p / 3, "Z": p / 3}
    for _ in range(levels):
        inner = _decode_triples(channel)
        heads = {op: inner[_H[op]] for op in _BITS}
        recovered = _decode_triples(heads)
        if recovered == channel:
            break
        channel = recovered
    return tuple(channel.items())


def logical_channel(p: float, levels: int) -> dict[str, float]:
    """Return I/X/Y/Z probabilities for a single memory recovery boundary.

    At level zero, each physical qubit independently receives X, Y or Z
    with probability p/3 each. Every further level groups nine independent
    blocks into a Shor block. The result takes two 64-term sums per level
    and is cached across shots. Callers get independent, mutable dictionaries.
    """
    if not 0 <= p <= 1:
        raise ValueError("physical Pauli probability must lie in [0, 1]")
    if type(levels) is not int or levels < 0:
        raise ValueError("levels must be a nonnegative integer")
    return dict(_weights(float(p), levels))
