"""Make an encoded GHZ state by measuring AB, BC, AB on three plus states.

The actual outcomes are random. A choice of input Z frame fixes how we
name the branches. Only the repeated sign and the two relative terminal Zs
are deterministic in the Z-readout trial. XXX is measured on separate shots.
"""

import json
from copy import copy

from .walk_carry import Carry, CarryGeometry, replay
from .walk_carry_meter import CarryMeter
from .walk_inline import pack
from .walk_sequence import single_station
from .walk_surgery import noisy


def geometry(d):
    """Use the X-input detectors, with a frame for the individual Z signs.

    Lift the three deterministic consistency masks to the six raw signs.
    At the unknown initial Z-time surface choose zero on new free ends.
    The projection check is independent of the choice on those ends.
    """
    options = {"gap": single_station(d), "after": 3 * (2 * d + 2)}
    xz = CarryGeometry(d, "XZ", **options)
    z = CarryGeometry(d, "ZZ", **options)
    g = copy(xz)
    g.trial = "ZZ"
    g.n = 6
    # The physical reports have identical ordering. First-round Z checks
    # are random here, so they must never be passed to the decoder.
    g.circuit = xz.circuit[:-3] + z.circuit[-6:]
    if g.circuit.num_observables != 6 or g.circuit.num_measurements != z.circuit.num_measurements:
        raise ValueError("wrong meter taps")
    lookup = {pos: v for v, pos in z.pos.items()}
    g.gauge = {v: z.gauge[lookup[pos]] for v, pos in g.pos.items()}
    g.bound = {v: z.bound.get(lookup[g.pos[v]], 0) for v in xz.bound}
    g.exit = g.bound.copy()
    for v in xz.exit:
        if v not in g.exit:
            g.exit[v] = min(g.bound[u] for u in g.adj[v] if u in g.bound)

    def project(mask):
        return sum(
            (((mask >> j) ^ (mask >> (3 + p)) ^ (mask >> (4 + p))) & 1) << j
            for j, p in enumerate(g.ring.pairs)
        )

    for field in ("gauge", "bound", "exit"):
        if {v: project(m) for v, m in getattr(g, field).items()} != getattr(xz, field):
            raise ValueError("wrong signed lift")
    # The noisy model and distances must refer to the deterministic products.
    g.physical = xz.circuit
    return g


def run(d, shots, seed):
    g = geometry(d)
    xx = CarryGeometry(d, "XX", gap=g.ring.gap, after=g.ring.after)
    dec = Carry(g)
    when = list(dec.deadline)
    if when[0] >= g.ring.starts[2] or max(when) >= g.ring.steps:
        raise ValueError("not enough time to use the results")
    rows = []
    for k, p in enumerate((0, 0.0001, 0.001)):
        c = noisy(g.physical, p) if p else g.physical
        rec = c.compile_sampler(seed=seed + 2 * k).sample(shots)
        dev = CarryMeter(g)
        xa = xc = repeat = None
        for ids in dev.plan.ids:
            event = dev.clock(pack(rec[:, ids]))
            if event is not None:
                j, b = event
                # X on A fixes AB. X on C fixes BC. Neither changes XXX.
                # Carry these as a Pauli frame, including into the repeat.
                if j == 0:
                    xa = b
                elif j == 1:
                    xc = b
                else:
                    repeat = b ^ xa
        if xa is None or xc is None or repeat is None:
            raise ValueError("missing decision")
        while not dev.closed:
            dev.clock()
        (a, b, c), pending = dev.outputs()
        left = a ^ xa ^ b
        right = b ^ c ^ xc
        # Independent readout of the complementary stabilizer.
        cx = noisy(xx.circuit, p) if p else xx.circuit
        events, actual = cx.compile_detector_sampler(seed=seed + 2 * k + 1).sample(
            shots, separate_observables=True
        )
        (guess,), wait, _ = replay(xx, pack(events))
        err = guess ^ pack(actual)[0]
        rows.append(
            {
                "p": p,
                "branches": [
                    (
                        ((xa if i & 1 else ~xa) & (xc if i & 2 else ~xc)) & ((1 << shots) - 1)
                    ).bit_count()
                    for i in range(4)
                ],
                "repeat_disagrees": repeat.bit_count(),
                "wrong_ab_completed": (left & ~pending).bit_count(),
                "wrong_bc_completed": (right & ~pending).bit_count(),
                "z_pending": pending.bit_count(),
                "failed_z_or_repeat": (left | right | repeat | pending).bit_count(),
                "failed_xxx": (err | wait).bit_count(),
                "x_pending": wait.bit_count(),
            }
        )
    return {
        "d": d,
        "shots_per_basis": shots,
        "seed": seed,
        "starts": g.ring.starts,
        "commits": when,
        "terminal": g.ring.steps,
        "rows": rows,
    }


if __name__ == "__main__":
    print(json.dumps([run(d, 5000, 8100 + d * 10) for d in (5, 7)], indent=2))
