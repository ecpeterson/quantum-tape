"""Per-level placement of the physical and dyadic decoder engines."""

from math import gcd


PLACEMENTS = {"uniform": (6,6,6,6), "paired": (6,3,3,1),
              "tapered": (6,3,1,1), "shared": (6,1,1,1)}
SLOTS = (28,12,8,4)
DEPTH = 12
INTERVAL = 64


def bank_counts(bank_count, levels):
    """Allow both uniform placement and an explicit count for each level."""
    if not isinstance(bank_count, (int,tuple,list)) or levels<1:
        raise ValueError("expected a bank count or a list of counts")
    counts = (bank_count,) * levels if isinstance(bank_count, int) else tuple(bank_count)
    if len(counts) != levels or any(type(n) is not int or n < 1 for n in counts):
        raise ValueError("expected one positive bank count per level")
    return counts


def bank_layout(dims):
    """Return bank counts and halo widths in fine detector columns."""
    placement = dims["bank_counts"] if "bank_counts" in dims else dims["banks"]
    counts = bank_counts(placement,dims.get("levels",3))
    period = dims["period"]
    halos = []
    for j, count in enumerate(counts):
        width, remainder = divmod(period, count)
        if remainder or width < 1:
            raise ValueError("each bank count must divide the ring period")
        if count == 1:
            halos.append(0)
        elif j == 0:
            halos.append(4)
        else:
            # Include the partial coarse cell where a bank cuts a cell boundary.
            b = 1 << (j - 1)
            halos.append(6 * b + b - gcd(width, b))
    return counts, tuple(halos)
