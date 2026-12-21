"""A finite live-charge stencil for the bottom slice of the moving decoder.

All paths are on the current geometry. No detector edges, previous-row
buffer, component traversal, or persistent message field on this slice.
Bit i of an integer belongs to independent shot i.
"""

from .walk_ca import _minimum, _put, union


def _axis(plane, q, radius, horizontal):
    yield 0, q
    for step in (-1, 1):
        cell = q
        for n in range(1, radius + 1):
            cell = (
                plane.neighbor(cell, step, 0)
                if horizontal
                else plane.neighbor(cell, 0, step)
            )
            if cell is None:
                break
            yield n * step, cell


def _ports(plane, q, radius):
    """Fixed ports ordered by Chebyshev distance and then signed offset.

    Route u first and then v. For a diagonal step, check both physical
    links of the move as well as the links used to sense its target.
    The optional fifth ring only reaches along the transverse coordinate.
    Keep the four-column cap along the direction of absorbing boundaries.
    """
    cells = {}
    for x, column in _axis(plane, q, min(radius, 4), True):
        for y, site in _axis(plane, column, radius, False):
            cells[x, y] = site
    ports = []
    for (x, y), site in cells.items():
        r = max(abs(x), abs(y))
        if not r:
            continue
        step = (x > 0) - (x < 0), (y > 0) - (y < 0)
        if step not in cells:
            continue
        # Only the lexicographically later of two adjacent charges moves.
        dest = q if r == 1 and step > (0, 0) else cells[step]
        ports.append((r, x, y, site, dest))
    return tuple(sorted(ports))


def stencil(plane, q, radius):
    """Target and one-step destination on each ordered sensing port."""
    return tuple((r, site, dest) for r, _, _, site, dest in _ports(plane, q, radius))


def update_live(
    plane, old, arrivals, limit, radii, *, guard=None, contraction=None, trace=None
):
    """Promote expiries, XOR in new charges, then move simultaneously."""
    up, current = {}, {}
    for q, ages in old.items():
        incoming = arrivals.get(q, 0)
        for age, bits in ages.items():
            if age + 1 >= limit:
                up[q] = bits
                if trace is not None:
                    trace.edge(0, "up", q, q, age + 1)
            else:
                if trace is not None:
                    trace.edge(0, "hold", q, q, age + 1)
                _put(current, q, age + 1, bits & ~incoming)
    for q, bits in arrivals.items():
        # An expiring charge has already left this slice.
        if trace is not None:
            trace.edge(0, "in", None, q, 0)
        prior = union(old[q].values()) if q in old else 0
        _put(current, q, 0, bits & ~(prior ^ up.get(q, 0)))

    for j, radius in enumerate(radii):
        current = _move(
            plane, current, radius, radii[0], guard, contraction, limit, j, trace
        )
        if trace is not None:
            trace.state(j + 1, [current, {}, {}, {}])
    return [current, {}, {}, {}], up


def _ready(plane, current, radius, reach, guard):
    """Compute eligibility at distances one, two and beyond, before motion.

    A newborn within one blocks all motion. At distance two, cells
    normally wait for a neighborhood clear of age zero and one. At
    age three this condition relaxes to the adjacent rule. Longer moves
    in the isolated rule require an empty two-neighborhood apart from
    the charge itself. Each integer packs independent shots.
    """
    near, middle, far = {}, {}, {}
    for q, ages in current.items():
        one = union(ages.values()) & ~ages.get(0, 0)
        if not one:
            continue
        two = one & ~ages.get(1, 0) if radius > 1 else 0
        alone = two
        ports = plane.ports.get(q)
        if ports is None:
            ports = plane.ports[q] = stencil(plane, q, reach)
        if guard:
            for r, site, _ in ports:
                if r > 2 or (r == 2 and not two):
                    break
                if other := current.get(site):
                    if guard == "isolated" and radius > 2:
                        alone &= ~union(other.values())
                    if r == 1:
                        one &= ~other.get(0, 0)
                    two &= ~(other.get(0, 0) | other.get(1, 0))
        if one:
            near[q] = one
            if radius >= 2 and guard in ("early", "settled", "isolated"):
                released = one & ~ages.get(1, 0)
                if guard != "early":
                    released &= ~ages.get(2, 0)
                middle[q] = two | released
        if radius > 2 and guard == "isolated":
            two &= alone
        if two:
            far[q] = two
    if guard in (None, "strict"):
        middle = far
    return near, middle, far


def _directions(active, below, above, far_above):
    """Trim both ends of an interval. A width-one tie goes to the low end."""
    low = active & below & ~above
    high = active & far_above & ~below
    return ((-1, low), (0, active & ~(low | high)), (1, high))


def _contract(plane, q, ages, current, reach, j, limit, mode, moves):
    """One simultaneous step of rectangle contraction, per shot.

    Check maturity and impending expiry on the original full stencil even
    as the radius needed to see the contracted box shrinks. Off a rectangle
    we only take steps supplied by the current geometry.
    """
    deadline = mode == "deadline"
    active = union(ages.values()) & ~ages.get(0, 0)
    if deadline:
        active &= ~ages.get(1, 0)
    if not active:
        return 0
    ports = plane.extrema.get(q)
    if ports is None:
        ports = plane.extrema[q] = _ports(plane, q, reach)
    trigger = ages.get(limit - 1, 0) if deadline else active
    radius = max(1, reach - 2 * j)
    left = right = far_right = down = up = far_up = 0
    for r, x, y, site, _ in ports:
        other = current.get(site)
        if not other:
            continue
        active &= ~other.get(0, 0)
        if deadline:
            active &= ~other.get(1, 0)
            trigger |= other.get(limit - 1, 0)
        if r > radius:
            continue
        bits = union(other.values())
        if x < 0:
            left |= bits
        if x > 0:
            right |= bits
        if x >= 2:
            far_right |= bits
        if y < 0:
            down |= bits
        if y > 0:
            up |= bits
        if y >= 2:
            far_up |= bits
    active &= trigger
    if active:
        xs = dict(_directions(active, left, right, far_right))
        ys = dict(_directions(active, down, up, far_up))
        for r, x, y, dest, _ in ports:
            if r != 1:
                break
            if bits := xs[x] & ys[y]:
                moves[dest] = moves.get(dest, 0) | bits
    # Include lanes whose selected step was zero or blocked.
    return active


def _move(plane, current, radius, reach, guard, contraction, limit, j, trace=None):
    if contraction == "pure":
        near = middle = far = {}
    else:
        near, middle, far = _ready(plane, current, radius, reach, guard)
    candidates, odd = {}, {}
    for q, ages in current.items():
        moves = {}
        remaining = near.get(q, 0)
        if contraction:
            remaining &= ~_contract(
                plane, q, ages, current, reach, j, limit, contraction, moves
            )
        if remaining:
            for r, site, dest in plane.ports[q]:
                if r > radius:
                    break
                # Eligibility is nested, so a blocked lane can stop here.
                ready = near if r == 1 else middle if r == 2 else far
                remaining &= ready.get(q, 0)
                seen = remaining & ready.get(site, 0)
                if seen:
                    if dest != q:
                        moves[dest] = moves.get(dest, 0) | seen
                    remaining &= ~seen
                if not remaining:
                    break
        for age, bits in ages.items():
            for dest, mask in moves.items():
                moving = bits & mask
                if moving:
                    if trace is not None:
                        trace.edge(j + 1, "move", q, dest, age)
                    odd[dest] = odd.get(dest, 0) ^ moving
                    _put(candidates, dest, age, moving)
                    bits ^= moving
            if bits:
                if trace is not None:
                    trace.edge(j + 1, "move", q, q, age)
                odd[q] = odd.get(q, 0) ^ bits
                _put(candidates, q, age, bits)
    return _minimum(candidates, odd)
