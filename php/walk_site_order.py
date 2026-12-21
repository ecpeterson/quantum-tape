"""Number detector wires to reuse the same parity on the same output.

Only detector labels change. The decoder can attach its existing row metadata
in this order. In particular, no switch is needed to restore the old numbering
in the meter. All lap interfaces and the stationary receiver keep their order.
"""
from collections import defaultdict
from functools import lru_cache


@lru_cache(maxsize=1)
def _orders():
    from .walk_site_meter import WORDS, _site_wiring

    # A form is the full ordered tuple of (constant, XOR taps) for one row.
    # Repeated forms share one permutation. Fix the interfaces before placing
    # short rows, which have the least choice of output wires.
    forms = defaultdict(list)
    fixed = set()
    table = {}
    for name in WORDS:
        table[name] = []
        for t, (row, _) in enumerate(_site_wiring(7, name)):
            forms[row].append((name, t))
            table[name].append(None)
            if t in (0, 111) or name == "PARK":
                fixed.add(row)

    choices = [set() for _ in range(max(map(len, forms)))]
    used = defaultdict(set)
    for row in sorted(forms, key=lambda r: (r not in fixed, len(r))):
        identity = row in fixed
        free = set(range(len(row)))
        new_to_old = [None] * len(row)

        def assign(old, new):
            new_to_old[new] = old
            free.remove(new)
            choices[new].add(row[old])
            used[row[old]].add(new)

        # First preserve any existing direct connections. Then prefer other
        # wires already able to emit this parity. Finally distribute new mux
        # inputs across the least loaded remaining wires.
        for i, parity in enumerate(row):
            if identity or i in used[parity]:
                assign(i, i)
        pending = []
        for i in sorted(free):
            reuse = free & used[row[i]]
            if reuse:
                assign(i, min(reuse, key=lambda j: (abs(i-j), j)))
            else:
                pending.append(i)
        for i in pending:
            assign(i, min(free, key=lambda j: (len(choices[j]), abs(i-j), j)))

        permutation = tuple(new_to_old)
        if sorted(permutation) != list(range(len(row))):
            raise ValueError("detector assignment is not bijective")
        for name, t in forms[row]:
            table[name][t] = permutation
    return {name: tuple(rows) for name, rows in table.items()}


def order(name):
    """At each step return the original detector index for every new wire."""
    return _orders()[name]
