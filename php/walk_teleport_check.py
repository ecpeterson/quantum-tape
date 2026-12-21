"""Independent physical and logical checks of the two-lap instrument.

Run python -m php.walk_teleport_check to refresh the certificate. Enumerate
intact physical signatures only for the standard two-link, tape-reference
job. No search heuristic or independently sampled detector edges.
"""

import json
from pathlib import Path

import stim

from .walk_teleport_circuit import SELECT, compile_receiver
from .walk_teleport_logical import audit


def mechanisms(c):
    """Zero or one gate fault per side of a syndrome collision.

    A collision can combine alternatives of the same gate, so this is a
    conservative exclusion test, not a count of realizable pairs.
    """
    table = {}
    ambiguous = {}
    count = 0
    silent = []
    dem = c.annotated(0.001).detector_error_model(decompose_errors=False)
    for line in str(dem).splitlines():
        if not line.startswith("error("):
            continue
        terms = line.split()[1:]
        if "^" in terms:
            raise ValueError("physical mechanism split")
        hits = tuple(sorted(int(t[1:]) for t in terms if t.startswith("D")))
        word = sum(1 << int(t[1:]) for t in terms if t.startswith("L"))
        count += 1
        if not hits:
            silent.append(word)
        elif table.setdefault(hits, word) != word:
            ambiguous[hits] = ambiguous.get(hits, 0) | (table[hits] ^ word)
    # A selector alone is a change of the intermediate R convention.
    # The two final Z relations and the X/Y relation are invariant.
    return dict(
        signatures=count,
        syndromes=len(table),
        silent=silent,
        selector_only=sum(m == SELECT for m in ambiguous.values()),
        different_final_signs=sum(bool(m & ~SELECT) for m in ambiguous.values()),
    )


def checks():
    for d in (3, 5, 7):
        for j in (0, 1):
            c = compile_receiver(d, j)
            result = c.verify()
            result.update(mechanisms(c))
            yield result
    for ref, j in (("tape", None), ("ideal", 0), ("ideal", 1)):
        yield compile_receiver(5, j, reference=ref).verify()
    for length in (1, 3):
        for j in (0, 1):
            yield compile_receiver(5, j, links=length).verify()


if __name__ == "__main__":
    data = dict(stim=stim.__version__, logical=audit(), circuits=[])
    for row in checks():
        print(row, flush=True)
        data["circuits"].append(row)
    out = Path(__file__).resolve().parents[1] / "docs" / "walk-teleport-check.json"
    out.write_text(json.dumps(data, indent=2) + "\n")
