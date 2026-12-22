"""Map the ordinary walking Bell port onto two one-panel loops.

This is a circuit layout experiment. It has no parked steps and does not
change the label, time or measurement basis of a single comparison.
"""

from collections import defaultdict
from dataclasses import dataclass


def address(d, length, start, t, x, y):
    """Local coordinates of one half -> (main, physical x, physical y).

    A length-panel main strip presents a vacant panel 0 at start. Divert
    one walking pitch out of the loop into main panel 1. Coordinate 0 on
    the loop is at the same phase as 0 on the main strip. During the
    crossing the front and rear of the patch are on different circuits.
    """
    pitch = 2 * (d + 1)
    if start % pitch:
        raise ValueError("turnout must start at a pitch boundary")
    u = t - start + x
    if t >= start and u >= pitch:
        return 1, u % (length * pitch), y + t % 2
    return 0, u % pitch, y + t % 2


def panel(slot, lengths):
    """The spare factory work panels go between W4 and W5."""
    row = "FWDV".index(slot[0])
    j = int(slot[1:])
    if not 0 <= j < 7 or len(slot) != 2:
        raise ValueError("unknown logical panel")
    if row == 1 and j >= 5:
        j += lengths[0] - 7
    return row, j


def local_join(a, b, axis, lengths):
    """All non-port contacts use the regular two-lane fabric of one module."""
    r, x = panel(a, lengths)
    s, y = panel(b, lengths)
    if axis == 1:
        return r % 2 == 0 and s == r + 1 and x == y
    return axis == 0 and r == s and (x + 1) % lengths[r // 2] == y


@dataclass(frozen=True)
class Port:
    """The two halves are W5 and D5 in that order. Times are physical rounds."""

    d: int
    lengths: tuple[int, int]
    birth: int
    join: int
    split: int

    def __post_init__(self):
        if type(self.d) is not int or self.d < 3 or self.d % 2 != 1:
            raise ValueError("expected odd distance >= 3")
        if len(self.lengths) != 2 or any(type(n) is not int or n < 7 for n in self.lengths):
            raise ValueError("expected a factory and a computer of >= 7 panels each")
        if not 0 <= self.birth < self.join < self.split or (self.birth | self.join | self.split) & 1:
            raise ValueError("expected ordered even cuts")

    @property
    def pitch(self):
        return 2 * (self.d + 1)

    @property
    def starts(self):
        """The first free incoming panel 0 on each side after the split."""
        p = self.pitch
        return tuple(
            self.split + (-panel(q, self.lengths)[1] * p - self.split) % (n * p)
            for q, n in zip(("W5", "D5"), self.lengths)
        )

    @property
    def ready(self):
        return max(self.starts) + self.pitch

    @property
    def guard_end(self):
        return self.split + (self.split - self.join)


def schedule(run, lengths=(8, 9)):
    """Place continuous ROM contacts without modifying a single timestamp."""
    if "strips" in run:
        raise ValueError("expected the original uninterrupted walking trace")
    life = run["life"]
    contacts = run["contacts"]
    ports = []
    for c in contacts:
        pair = c["a"], c["b"]
        a, b = (life[i] for i in pair)
        if local_join(a["slot"], b["slot"], c["axis"], lengths):
            continue
        if (a["slot"], b["slot"], c["axis"]) != ("W5", "D5", 1):
            raise ValueError("unsupported nonlocal contact")
        port = Port(run["d"], lengths, a["birth"], c["start"], c["stop"])
        guard_end = port.guard_end
        if port.ready > guard_end:
            raise ValueError(f"extend walking guard by {port.ready - guard_end} rounds")
        for i in pair:
            q = life[i]
            if (q["birth"], q["prep"]) != (port.birth, "Z"):
                raise ValueError("need two fresh Bell halves")
            if (q["end"] or run["terminal"]) < guard_end:
                raise ValueError("read during delivery")
            for k, other in enumerate(life):
                if (k != i and other["slot"] == q["slot"] and
                        other["birth"] < guard_end and (other["end"] or run["terminal"]) > port.birth):
                    raise ValueError("occupied receiving panel")
            for other in contacts:
                if (other is not c and i in (other["a"], other["b"])
                        and other["start"] < guard_end and other["stop"] > port.birth):
                    raise ValueError("join during delivery")
        ports.append((port, pair))
    return ports


def turnout_records(run):
    """Small placement records for the continuous replay, keyed by lifetime."""
    return [
        dict(
            birth=port.birth, join=port.join, split=port.split,
            ready=port.ready, guard=port.guard_end,
            starts=list(port.starts), ids=list(pair), lengths=list(port.lengths),
            columns=[
                [panel(row + str(j), port.lengths)[1] for j in range(7)]
                for row in "FWDV"
            ],
        )
        for port, pair in schedule(run)
    ]


def _edge(a, b, p, lengths):
    """Recognize a fixed physical edge or fail. Return its use, if special."""
    (i, m, x, y), (j, n, u, v) = sorted((a, b))
    if i != j:
        if m == n == 0 and y == p - 1 and v == 0 and (x-u) % p in (1, p-1):
            return "bridge"
    elif abs(y-v) == 1:
        if m != n and x == p - 1 and u == p:
            return "exit"
        width = p * (lengths[i] if m else 1)
        if m == n and (x-u) % width in (1, width-1):
            return "local"
    raise ValueError(f"uninstalled CX {a} {b}")


def _frame(port, t):
    """Yield the ordinary rectangle gates on their new physical endpoints.

    A joined template counts y from the upper loop. After split each half
    has its own template. Always add the vertical gait before choosing the
    loop, since the seam itself also moves.
    """
    from .walk_lake_rect import _plan

    p, starts = port.pitch, port.starts
    joined = port.join <= t < port.split
    plan = _plan(port.d, "vertical" if joined else "single", t % 2,
                 "Z" if t == port.birth else None, None,
                 t == port.join, t + 1 == port.split)
    for head in range(1 if joined else 2):
        physical = {}
        for k, op, sites in plan.locations:
            for x, y in sites:
                if (x, y) not in physical:
                    side = head + (y + t % 2) // p
                    physical[x, y] = side, *address(
                        port.d, port.lengths[side], starts[side], t, x, y + (head - side) * p
                    )
            yield (head, k, op, sites), tuple(physical[q] for q in sites)


def verify(port, faults=()):
    """Audit birth through delivery, including the first all-main round.

    Compare surviving wires by individual data coordinate, including the
    split edge. Idles in the reset and measurement layers are exactly the
    entering and leaving data wires, except for explicit births and reads.
    """
    p, starts = port.pitch, port.starts
    links = {"bridge": set(), "exit": set()}
    errors = defaultdict(list)
    for t, side, layer, op, sites in faults:
        errors[t].append((side, layer, op, tuple(map(tuple, sites))))
    previous = {}
    count = mapped = 0
    for t in range(port.birth, port.ready + 1):
        used, incoming, outgoing = set(), {}, {}
        expected = set(errors.pop(t, ()))
        for key, sites in _frame(port, t):
            head, k, op, raw = key
            for side, m, x, y in sites:
                addr = side, m, x, y
                if (k, addr) in used or (x - y) % 2 or not 0 <= y < p:
                    raise ValueError("colliding or off-grid command")
                used.add((k, addr))
                if m and (x - (t - starts[side])) % (p * port.lengths[side]) >= p - 1:
                    raise ValueError("outside reserved main panel")
            if op == "CX":
                kind = _edge(*sites, p, port.lengths)
                if kind != "local":
                    links[kind].add(tuple(sorted(sites)))
                    if kind == "bridge" and not port.join <= t < port.split:
                        raise ValueError("late inter-module CX")
            if op == "I" and k in (0, 5):
                ((x, y),) = raw
                if k == 5:
                    x -= 1
                    y -= 1 if t % 2 == 0 else -1
                (incoming if k == 0 else outgoing)[x, y + head * p] = sites[0]
            if key in expected:
                mapped += 1
                expected.remove(key)
            count += len(sites)
        if expected:
            raise ValueError("fault has no physical gate")
        if previous != incoming:
            raise ValueError(f"broken data wire at round {t}")
        previous = outgoing
    if errors or len(previous) != 2 * port.d ** 2 or not all(q[1] for q in previous.values()):
        raise ValueError("incomplete port delivery")
    return dict(
        bridge=len(links["bridge"]), exits=len(links["exit"]), commands=count, mapped=mapped
    )


def audit(lengths=(8, 9)):
    """Replay the original continuous gallery, including its negative control."""
    from .walk_lake_gallery import REFERENCE
    from .walk_lake_view import recordings

    runs = {r["id"]: r for r in recordings()["runs"]}
    for name, _, _ in REFERENCE:
        run = runs[name]
        for port, pair in schedule(run, lengths):
            faults = [
                (t, pair.index(i), layer, op, sites)
                for t, i, layer, op, sites, _ in run["physical"]
                if i in pair and port.birth <= t <= port.ready
            ]
            yield dict(run=name, split=port.split, starts=port.starts,
                       delivered=port.ready, **verify(port, faults))


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lengths", type=int, nargs=2, default=(8, 9))
    for result in audit(tuple(parser.parse_args().lengths)):
        print(json.dumps(result))
