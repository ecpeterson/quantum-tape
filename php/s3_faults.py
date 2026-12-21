"""§3.3.1–3.3.3, Eqs. (8)–(16), finite fault paths for small examples.

A path is a frozenset of locations. A family contains the forbidden paths,
not all of their supersets. The enumerator gives a union bound, which can
exceed one. Materializing the full family is useful only for small gadgets.
"""
from itertools import combinations
from math import fsum


class Family(frozenset):
    def __new__(cls, paths=()):
        return super().__new__(cls, map(frozenset, paths))

    def avoided_by(self, faults):
        observed = frozenset(faults)
        return not any(path <= observed for path in self)

    def weight(self, p):
        return fsum(p ** len(path) for path in self)

    def __add__(self, other):
        return Family(self | other)

    def __mul__(self, other):
        return Family(x | y for x in self for y in other)

    def compose(self, inner):
        """Eq. (15), using a distinct copy of the same gadget at each x."""
        result = Family()
        for path in self:
            product = Family([()])
            for x in path:
                product *= Family([(x, y) for y in f] for f in inner)
            result += product
        return result


def two_faults(n):
    """Conservative bad paths for an ideal single-error-correcting boundary."""
    return Family(combinations(range(n), 2))
