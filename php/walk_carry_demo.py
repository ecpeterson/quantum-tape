"""A physical example with a charge surviving a change of partners."""

import json

from .walk_carry import CarryGeometry
from .walk_carry_meter import CarryMeter
from .walk_surgery_meter import hidden_inputs


def sample(g):
    c = hidden_inputs(g, 0)
    r = g.ring
    ticks = [i for i, op in enumerate(c) if op.name == "TICK"]
    ids = {tuple(xy): q for q, xy in c.get_final_qubit_coordinates().items()}
    faults = []
    # On data idling during the preceding measurement layer. The t label
    # is the first comparison which can see the event.
    for t, p, cols in [(46, 0, [6]), (29, 1, [0, 1, 2]), (10, 1, [6])]:
        j = ticks[6 * t]
        sites = [((t + r.pitch * p + 2 * x + 1) % r.width, 1 + t % 2) for x in cols]
        locs = [ids[q] for q in sites]
        e = c[:j]
        e.append("X_ERROR", locs, 1)
        e += c[j:]
        c = e
        faults.append({"t": t, "label": f"{'ABC'[p]} · {len(locs)} idle X", "sites": sites})
    return c.compile_sampler(seed=372).sample(1)[0], faults[::-1]


def trace():
    g = CarryGeometry(7, after=32)
    r = g.ring
    words, faults = sample(g)
    a, b, c = map(int, words[-3:])
    truth = [a ^ b, b ^ c, a ^ b, a, b, c]
    dev = CarryMeter(g)
    dec = dev.decoder
    hits, obs = g.circuit.compile_m2d_converter().convert(
        measurements=words[None, :-3].copy(), separate_observables=True
    )
    frames = []
    committed = [None] * 6
    raw = [None] * 6
    while not dev.closed:
        t = dec.t
        out = dev.clock(words[dev.plan.ids[t]] if t < g.nt else None)
        if out is not None:
            committed[out[0]] = out[1]
        if t in dec.start:
            j = dec.start[t]
            raw[j] = dev.raw[dec.slot(j)]
        if t == r.steps:
            raw[3:] = dev.raw[dec.offset :]
        if dev.closed:
            committed[3:], pending = dev.outputs()
            if pending or committed != truth or raw != obs[0].astype(int).tolist():
                raise ValueError("incomplete replay")
        result = dec.frame[dec.offset :]
        correction = [
            dec.frame[dec.slot(j)] if t >= start else result[p] ^ result[p + 1]
            for j, (start, p) in enumerate(zip(r.starts, r.pairs))
        ] + result
        frames.append(
            {
                "t": t,
                "hits": [g.pos[v][1:] for v in g.slices[t].sites if hits[0, v]] if t < g.nt else [],
                "front": [g.pos[v] for v in dec.front.q],
                "up": [g.pos[v][1:] for v in dec.up],
                "layers": [sorted(layer[0]) for layer in dec.stack.layers],
                "correction": correction,
                "raw": raw.copy(),
                "committed": committed.copy(),
            }
        )
    return {
        "d": 7,
        "starts": list(r.starts),
        "steps": r.steps,
        "pairs": list(r.pairs),
        "lags": dec.stack.lags,
        "frames": frames,
        "truth": truth,
        "faults": faults,
        "note": "Five X faults on idling data. Three adjacent flips in B leave a charge that survives the switch to B–C and the return to A–B.",
    }


if __name__ == "__main__":
    print(json.dumps(trace(), ensure_ascii=False, separators=(",", ":")))
