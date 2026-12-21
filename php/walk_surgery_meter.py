"""Raw measurement interface and a blinded input trial for a moving ZZ head."""

import json

import stim

from .walk_ca import parity
from .walk_circuit import logical_sites
from .walk_inline import pack
from .walk_surgery import Decoder, Geometry, decode, noisy
from .walk_surgery_trials import verify_cut


class MeasurementPlan:
    """Compile measurement indices to per-round detector and parity taps."""

    def __init__(self, g):
        self.ids = [[] for _ in g.slices]
        self.checks = {}
        self.taps = {}
        tick = m = v = 0
        for op in g.circuit:
            if op.name == "TICK":
                tick += 1
            elif op.name in ("M", "MX"):
                n = len(op.targets_copy())
                self.ids[(tick - 1) // 6].extend(range(m, m + n))
                m += n
            elif op.name == "DETECTOR":
                if v in g.pos:
                    self.checks[v] = [m + t.value for t in op.targets_copy()]
                v += 1
            elif op.name == "OBSERVABLE_INCLUDE":
                bit = int(op.gate_args_copy()[0])
                for t in op.targets_copy():
                    self.taps.setdefault(m + t.value, []).append(bit)


class Meter(MeasurementPlan):
    def __init__(self, g):
        super().__init__(g)
        self.decoder = Decoder(g)
        self.raw = [0] * g.n
        self.previous = {}

    def push(self, bits):
        g = self.decoder.g
        k = self.decoder.t
        if k >= g.nt:
            raise ValueError("past cut")
        current = dict(zip(self.ids[k], map(int, bits), strict=True))
        for m, b in current.items():
            for i in self.taps.get(m, ()):
                self.raw[i] ^= b
        pair = self.previous | current
        self.decoder.push({v: parity(pair[m] for m in self.checks[v]) for v in g.slices[k].sites})
        self.previous = current

    def finish(self):
        correction, pending = self.decoder.finish()
        return [a ^ b for a, b in zip(self.raw, correction, strict=True)], pending


def hidden_inputs(g, p):
    """Test fixture. Only external reference bits know the chosen Z inputs."""
    if g.trial != "ZZ":
        raise ValueError("expected Z inputs")
    c = noisy(g.circuit, p) if p else g.circuit
    start = next(i for i, op in enumerate(c) if op.name == "TICK")
    ids = {tuple(xy): q for q, xy in g.circuit.get_final_qubit_coordinates().items()}
    refs = [c.num_qubits + i for i in range(getattr(g, "active_slots", 2))]
    sample = c[:start]
    sample.append("R", refs)
    for i, ref in enumerate(refs):
        line = logical_sites(g.ring.distance, "X", offset=i * g.ring.pitch)
        sample.append(
            "CORRELATED_ERROR",
            [stim.target_x(q) for q in [ref] + [ids[s] for s in sorted(line)]],
            0.5,
        )
    sample += c[start:]
    sample.append("M", refs)
    return sample


def run(d, p, shots, seed):
    live, full = Geometry(d, "live"), Geometry(d, "ZZ")
    verify_cut(live, full)
    records = hidden_inputs(full, p).compile_sampler(seed=seed).sample(shots)
    # No input labels, raw sign errors, future reports or detector stream
    # enter the two meters. The early instance stops after d merged rounds.
    a, b = Meter(live), Meter(full)
    early = None
    for t, ids in enumerate(b.ids):
        row = pack(records[:, ids])
        if t < live.nt:
            a.push(row)
            if t == live.nt - 1:
                (early,), _ = a.finish()
        b.push(row)
    (late, left, right), pending = b.finish()
    l, r = pack(records[:, -2:])
    # Independently verify the raw parity wiring with Stim's m2d converter.
    for g, got, flags in [(live, [early], 0), (full, [late, left, right], pending)]:
        rec = records[:, : g.circuit.num_measurements].copy()
        events, obs = g.circuit.compile_m2d_converter().convert(
            measurements=rec, separate_observables=True
        )
        pred, unresolved, _ = decode(g, pack(events))
        if flags != unresolved or [a ^ b for a, b in zip(pred, pack(obs), strict=True)] != got:
            raise ValueError("raw meter mismatch")
    zz = l ^ r
    return {
        "d": d,
        "p": p,
        "seed": seed,
        "shots": shots,
        "odd": zz.bit_count(),
        "early_wrong": (early ^ zz).bit_count(),
        "pending": pending.bit_count(),
        "failed_live_or_output": ((early ^ zz) | (left ^ l) | (right ^ r) | pending).bit_count(),
        "live_reports": live.circuit.num_measurements,
        "full_reports": full.circuit.num_measurements,
    }


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "description": "Random logical Z signs labeled by hidden reference bits. No reference readout enters either meter.",
                "trials": [run(7, p, 10000, 1044 + i) for i, p in enumerate((0, 0.0001, 0.001))],
            },
            indent=2,
        )
    )
