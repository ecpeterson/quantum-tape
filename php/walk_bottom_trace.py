"""Inspect spatial bottom-layer variants of the closed Lake memory.

    python -m php.walk_bottom_trace > docs/walk-bottom-trace.json

Use the Python reference's rectangular update *unchanged* on a diamond
in lattice-axis coordinates. Clip its messages to the diamond after every
substep. Promotions and outward drift always use the original coordinates.
"""

import json

from .walk_ca import _drift, _step, union


def axes(d):
    """Map physical check sites to a diamond in an auxiliary rectangular grid.

    Incrementing u or v by one changes (x, j) by (1, -1) or (1, 1).
    The translation by d keeps the diamond away from the auxiliary cut.
    """
    return {
        (x, j // 2): (d + (x - j - 1) // 2, (x + j - 1) // 2)
        for x in range(1, d)
        for j in range((d - x) % 2, d + 1, 2)
    }


def _map(field, mapping):
    return {mapping[q]: z for q, z in field.items() if q in mapping}


class Memory:
    """An independent reference with Python integers packing parallel trials."""

    def __init__(self, d, k, bottom):
        if d < 3 or not d % 2 or k < 2 or bottom not in ("lake", "axes", "rotated"):
            raise ValueError("expected odd d >= 3, k >= 2 and a spatial bottom rule")
        self.d = d
        self.bottom = bottom
        self.to_axes = axes(d)
        self.to_cells = {q: xy for xy, q in self.to_axes.items()}
        self.layers = [[{}, {}, {}, {}] for _ in range(k)]
        self.t = self.cut = 0

    def push(self, events, observe=None):
        if self.t % 10 == 1:
            for index, fields in enumerate(self.layers):
                fields, flip = _drift(fields, self.d, False)
                self.cut ^= flip
                if not index and self.bottom == "rotated":
                    # Ordinary drift creates two vacated columns and copies
                    # signals back there. Discard just the copies.
                    for field in fields[1:]:
                        for q in tuple(field):
                            if q[0] in (self.d // 2, self.d // 2 + 1):
                                del field[q]
                self.layers[index] = fields
            if observe:
                observe("drift")

        for sub, name in enumerate(("load", "move1", "move2")):
            incoming = {} if sub else events
            for index, fields in enumerate(self.layers):
                tilted = index == 0 and self.bottom != "lake"
                if tilted:
                    fields = [_map(f, self.to_axes) for f in fields]
                    incoming = _map(incoming, self.to_axes)
                timer = 2 << index if index + 1 < len(self.layers) else None
                fields, incoming, flip = _step(
                    fields,
                    incoming,
                    2 * self.d + 1 if tilted else self.d,
                    False,
                    timer,
                    bool(sub),
                    prefer_young=True,
                )
                if tilted:
                    fields = [_map(f, self.to_cells) for f in fields]
                    incoming = _map(incoming, self.to_cells)
                self.layers[index] = fields
                self.cut ^= flip
            if observe:
                observe(name)
        self.t += 1

    def residual(self):
        return union(
            bits for layer in self.layers for ages in layer[0].values() for bits in ages.values()
        )

    def frame(self, step):
        charges = [
            [k, x, y]
            for k, layer in enumerate(self.layers)
            for (x, y), ages in sorted(layer[0].items())
            if union(ages.values()) & 1
        ]
        messages = sorted(
            {q for m in self.layers[0][1:] for q, ages in m.items() if union(ages.values()) & 1}
        )
        return dict(
            t=self.t, step=step, layer_x_y=charges, bottom_messages=messages, cut=self.cut & 1
        )


def example(sites, d=7, cleanout=240):
    edges, odd = [], set()
    truth = 0
    for u, v in sites:
        edge = []
        for i in (u // 2, u // 2 + 1):
            if 0 < i < d:
                j = v // 2 + (v // 2 + i) % 2
                edge.append((d - i, j // 2))
        edges.append(sorted(edge))
        odd.symmetric_difference_update(edge)
        truth ^= int(u == 1)

    rules = {}
    for bottom in ("lake", "axes", "rotated"):
        ca = Memory(d, 5, bottom)
        frames = []

        def observe(step):
            if ca.t < 2 or step == "move2":
                frame = ca.frame(step)
                if (
                    ca.t < 2
                    or ca.t == d + cleanout
                    or any(frame[k] != frames[-1][k] for k in ("layer_x_y", "cut"))
                ):
                    frames.append(frame)

        for t in range(d + 1 + cleanout):
            ca.push({q: 1 for q in odd} if t == 0 else {}, observe)
            if not ca.residual():
                break  # Both examples have no more nonzero inputs.
        residual = bool(ca.residual())
        rules[bottom] = dict(
            wrong=not residual and truth != ca.cut, residual=residual, cut=ca.cut, frames=frames
        )
    return dict(
        doubled_data_sites=sites, edges=edges, detector_xy=sorted(odd), truth=truth, rules=rules
    )


def run():
    return dict(
        d=7,
        rounds=7,
        cleanout=240,
        cases=[
            dict(name="diagonals", **example([(9, 3), (5, 7)])),
            dict(name="cut", **example([(5, 5), (3, 5)])),
        ],
    )


if __name__ == "__main__":
    print(json.dumps(run(), separators=(",", ":")))
