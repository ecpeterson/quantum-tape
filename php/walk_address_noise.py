"""Full-circuit noise for a continuous sequence of wire packets.

Only the two outer surfaces use ideal check probes. In particular no
measurements or decoder resets are inserted at instruction boundaries.
"""

from collections import Counter
import json
from pathlib import Path

import stim

from .walk_address import N, REGISTERS
from .walk_address_circuit import compile_checked
from .walk_box_decoder import Boxes
from .walk_circuit import checks, logical_sites
from .walk_faults import _noisy, _recs
from .walk_incidence import probe_components, ordered_signatures
from .walk_stream_channels import _ordered, Book, select
from .walk_stream_check import Edge
from .walk_stream_inputs import _samples
from .walk_teleport_noise import levels

PROGRAM = (("CX", 0, 4), ("SWAP", 1, 4), ("CX", 1, 0))
ROOT = Path(__file__).resolve().parents[1]


class Job:
    def __init__(self, d, program):
        self.code = code = compile_checked(d, program)
        tile = code.tile
        c = tile.circuit
        pitch = 2 * d + 2
        ids = {tuple(xy): i for i, xy in c.get_final_qubit_coordinates().items()}
        patch = {q: sites for i in REGISTERS for q, sites in checks(d, offset=i * pitch).items()}
        self.live = {ids[s] for b, sites in patch.values() for s in sites}
        ports = sorted(patch)
        probe = []
        for q in ports:
            b, sites = patch[q]
            probe.append("*".join(b + str(ids[s]) for s in sorted(sites)))
        mpp = "MPP " + " ".join(probe)
        self.head = [mpp]
        self.tail = []
        self.pos = []
        n = c.num_measurements

        def line(b, i):
            return " ".join(b + str(ids[q]) for q in sorted(logical_sites(d, b, offset=i * pitch)))

        # The backward image of each output Pauli, plus its signed parity.
        for j, mask in enumerate(code.masks):
            b = "Z" if j < 5 else "X"
            tag = f"OBSERVABLE_INCLUDE({j}) "
            self.head.append(
                tag + " ".join(line(b, i) for i in REGISTERS if mask >> (i + 5 * (j // 5)) & 1)
            )
            ms = tile.byproducts["XZ"[j // 5] + "ABCDE"[j % 5]]
            self.tail.append(tag + line(b, j % 5))
            if ms:
                self.tail.append(tag + _recs(ms, n))

        def detector(t, q, rec):
            self.pos.append((t, int(q[0]) // 2, int(q[1]) // 2))
            self.tail.append("DETECTOR " + _recs(rec, n))

        for j, q in enumerate(ports):
            detector(0, q, [*tile.incoming[q], j - len(ports)])
        self.gates = []
        cursor = 0
        for op in c:
            if op.name == "DETECTOR":
                x, y, t, _ = op.gate_args_copy()
                detector(int(t), (x, y), [cursor + u.value for u in op.targets_copy()])
            elif op.name != "QUBIT_COORDS":
                self.gates.append(str(op))
                if op.name in ("M", "MX"):
                    cursor += len(op.targets_copy())
        if cursor != n:
            raise ValueError("report mismatch")
        self.tail.append(mpp)
        for j, q in enumerate(ports):
            self.pos.append((tile.rounds, q[0] // 2, q[1] // 2))
            self.tail.append("DETECTOR " + _recs([*tile.outgoing[q], n + j], n + len(ports)))
        self.scales = levels(d)
        block = self.scales[-1] // 2
        physical = N * (d + 1)
        self.period = (physical + block - 1) // block * block
        if physical != self.period:
            self.pos = [(t, x * self.period // physical, y) for t, x, y in self.pos]

    def annotated(self, p):
        if not 0 <= p < 0.1:
            raise ValueError("invalid physical error rate")
        body, store = _noisy(self.gates, p, p / 10, self.live, None, ())
        if store != self.live:
            raise ValueError("wrong final physical ports")
        return stim.Circuit("\n".join(self.head + body + self.tail))

    def decoder(self):
        probe, _ = probe_components(
            self.annotated(0).without_noise(), self.live, self.code.d, 6 * self.code.tile.rounds
        )
        edges = []
        for hits, label in ordered_signatures(probe):
            if not hits:
                raise ValueError("silent elementary sign")
            edges.append(Edge(hits, label))
        graph = Boxes(self.pos, edges, period=self.period)
        rows = _ordered(self.annotated(0.001))
        return graph, Book(len(self.pos), rows)


def trial(d=7, program=PROGRAM, shots=128, seed=74071):
    job = Job(d, program)
    print("verified", d, job.code.tile.rounds, "comparisons", flush=True)
    graph, pages = job.decoder()
    print("built decoder", d, len(job.pos), "detectors", flush=True)
    rows = []
    for p in (3e-5, 1e-4):
        counts = Counter(shots=shots, wrong=0, pending=0)
        for hits, truth in _samples(job.annotated(p), seed, shots):
            fix, remaining, won = select(hits, pages, isolate=job.pos, period=job.period)
            word, left, log = graph.decode(remaining, job.scales, prefer_count=True)
            counts["hits"] += len(hits)
            counts["filter"] += len(won)
            for radius, stage in zip(job.scales, log):
                counts[f"r{radius}"] += len(stage["winners"])
            if left:
                counts["pending"] += 1
            elif truth ^ word ^ fix:
                counts["wrong"] += 1
            elif truth:
                counts["repaired_nonzero_frame"] += 1
        rows.append(dict(p=p, **counts))
        print(d, rows[-1], flush=True)
    return dict(
        stim=stim.__version__,
        seed=seed,
        d=d,
        program=program,
        stream=job.code.stream.hex(" "),
        comparisons=job.code.tile.rounds,
        detectors=len(job.pos),
        observables=10,
        rows=rows,
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-d", type=int, choices=(3, 5, 7), required=True)
    result = trial(parser.parse_args().d)
    (ROOT / "docs" / f"walk-address-noise-{result['d']}.json").write_text(
        json.dumps(result, indent=2) + "\n"
    )
