"""Circuit-level noise, Pauli-frame replay and offline matching for a walk.

Ticks count TICK instructions starting at zero. A fault is (tick, qubit,
Pauli), inserted just before a measurement or just after any other gate.
One two-qubit channel can thus produce two entries at the same tick.

Stim's decomposed detector error model supplies the edge weights. Standard
PyMatching ignores correlations between components of a decomposed fault.
Only detector bits go to the decoder. Neither a measured logical parity
nor the underlying physical faults are inputs to matching.
"""

from collections import defaultdict
from itertools import product
from random import Random

import numpy as np
import pymatching
import stim


_PAIR_ERRORS = tuple(a + b for a, b in product("IXYZ", repeat=2) if a + b != "II")
# Channel, possible nonidentity errors, before gate. An MR used by Stim's
# stationary reference circuit has one readout location and an ideal reset.
# The walking circuits use separate measurements and resets.
_CHANNELS = {
    "R": ("X_ERROR", ("X",), False),
    "RX": ("Z_ERROR", ("Z",), False),
    "M": ("X_ERROR", ("X",), True),
    "MX": ("Z_ERROR", ("Z",), True),
    "MR": ("X_ERROR", ("X",), True),
    "MRX": ("Z_ERROR", ("Z",), True),
    "H": ("DEPOLARIZE1", ("X", "Y", "Z"), False),
    "CX": ("DEPOLARIZE2", _PAIR_ERRORS, False),
}


def with_noise(circuit, p=.001):
    """Apply p independently per active gate. Idle qubits have no noise.

    Each CX gets a uniform nonidentity two-qubit Pauli with probability p,
    each H a uniform nonidentity one-qubit Pauli, and each preparation or
    readout an anticommuting Pauli. Classical processing is ideal.
    """
    if not 0 <= p <= .1:
        raise ValueError("expected noise probability in [0, 0.1]")
    # Parse in bulk. Passing each target of each noise channel through
    # Circuit.append separately dominates setup time on a long ring.
    lines = []
    for op in circuit.flattened():
        line = str(op)
        if op.name in ("TICK", "QUBIT_COORDS", "OBSERVABLE_INCLUDE", "DETECTOR"):
            lines.append(line)
            continue
        if op.name not in _CHANNELS or op.gate_args_copy():
            raise ValueError(f"expected noiseless walk gates, got {op}")
        if p:
            channel, _, before = _CHANNELS[op.name]
            targets = " ".join(str(t.value) for t in op.targets_copy())
            error = f"{channel}({p}) {targets}"
            lines.extend((error, line) if before else (line, error))
        else:
            lines.append(line)
    return stim.Circuit("\n".join(lines))


class Decoder:
    """One fixed physical schedule and its matching graph, reusable across shots."""

    def __init__(self, circuit, p=.001):
        self.circuit = circuit.flattened()
        self.p = p
        self.noisy = with_noise(self.circuit, p)
        # Keep an explicit prior even in a clean run so manual injection works.
        self.prior = p or .001
        model = self.noisy if p else with_noise(self.circuit, self.prior)
        self.dem = model.detector_error_model(decompose_errors=True)
        self.matching = pymatching.Matching.from_detector_error_model(self.dem)
        self.edges = []
        self._edge_ids = {}
        for u, v, data in self.matching.edges():
            if v is None:
                v = -1
            mask = sum(1 << i for i in data["fault_ids"])
            self._edge_ids[min(u, v), max(u, v)] = len(self.edges)
            self.edges.append([u, v, data["weight"], mask])
        self._index_schedule()

    def _index_schedule(self):
        self.measurements = []
        self.checks = []
        self.observables = [[] for _ in range(self.circuit.num_observables)]
        self._locations = {}
        self._channels = []
        # With stabilizer randomization disabled, Stim's frame simulator
        # clears just the anticommuting component on reset. The other bit
        # is then a harmless stabilizer, but would make a retired qubit
        # appear to change *random* readouts after reuse. Clear both bits
        # in the replay frame by applying a complementary reset first.
        # This affects neither the physical schedule nor the noise model.
        replay = []
        tick = 0
        for op in self.circuit:
            if op.name in ("R", "RX"):
                complement = "R" if op.name == "RX" else "RX"
                replay.append(f"{complement}[clear] " + str(op).partition(" ")[2])
            i = len(replay)
            replay.append(str(op))
            if op.name in ("MR", "MRX"):
                complement = "R" if op.name == "MRX" else "RX"
                replay.append(f"{complement}[clear] " + str(op).partition(" ")[2])
            if op.name == "TICK":
                tick += 1
            elif op.name in ("DETECTOR", "OBSERVABLE_INCLUDE"):
                ids = [len(self.measurements) + t.value for t in op.targets_copy()]
                if op.name == "DETECTOR":
                    self.checks.append(ids)
                else:
                    self.observables[int(op.gate_args_copy()[0])].extend(ids)
            elif op.name in _CHANNELS:
                _, errors, before = _CHANNELS[op.name]
                qs = [t.value for t in op.targets_copy()]
                for q in qs:
                    if (tick, q) in self._locations:
                        raise ValueError(f"multiple gates on qubit {q} during tick {tick}")
                    self._locations[tick, q] = i if before else i + 1
                    if before:
                        self.measurements.append([tick, q, "X" if "X" in op.name else "Z"])
                width = len(errors[0])
                for k in range(0, len(qs), width):
                    self._channels.append((tick, qs[k:k + width], errors))
        self._replay = stim.Circuit("\n".join(replay))
        if len(self._replay) != len(replay):
            raise ValueError("unexpected coalescing of named replay operations")

    def manifest(self, *, responses=False):
        """JSON-ready parity checks and graph in measurement and detector order.

        Edge rows are [u, v, log odds, observable mask], v=-1 for a boundary.
        Optional response rows give the readout indices toggled by an X or a Z
        at each location. Combine them by symmetric difference for a Y.
        """
        coords = self.circuit.get_detector_coordinates()
        data = dict(p=self.p, prior=self.prior, edges=self.edges,
                    detectors=[coords[i] for i in range(len(self.checks))],
                    checks=self.checks, observables=self.observables,
                    measurements=self.measurements)
        if responses:
            data["responses"] = list(self._responses())
        return data

    def _responses(self):
        # One fault per lane. Each lane has an empty frame until its fault,
        # so setting its Pauli there is equivalent to inserting the error.
        locs = list(self._locations)
        for start in range(0, len(locs), 256):
            group = locs[start:start + 256]
            sim = stim.FlipSimulator(batch_size=2 * len(group),
                                     num_qubits=self.circuit.num_qubits,
                                     disable_stabilizer_randomization=True)
            pos = 0
            for j, loc in enumerate(group):
                idx = self._locations[loc]
                if idx > pos:
                    sim.do(self._replay[pos:idx])
                    pos = idx
                sim.set_pauli_flip("X", qubit_index=loc[1], instance_index=2 * j)
                sim.set_pauli_flip("Z", qubit_index=loc[1], instance_index=2 * j + 1)
            sim.do(self._replay[pos:])
            flips = sim.get_measurement_flips().T
            for j, (tick, q) in enumerate(group):
                yield [tick, q, np.flatnonzero(flips[2*j]).tolist(),
                       np.flatnonzero(flips[2*j + 1]).tolist()]

    def baseline(self, seed=None):
        """One ideal measurement record. Toggle shot['flips'] to replay a fault."""
        return self.circuit.compile_sampler(seed=seed).sample(1)[0].astype(int).tolist()

    def inject(self, tick, q, pauli):
        return self.shot([(tick, q, pauli)])

    def sample(self, seed=None):
        """Draw a traceable shot with the same channels used by with_noise."""
        rng = Random(seed)
        faults = []
        for tick, qs, choices in self._channels:
            if rng.random() < self.p:
                for q, pauli in zip(qs, rng.choice(choices)):
                    if pauli != "I":
                        faults.append([tick, q, pauli])
        return self.shot(faults)

    def shot(self, faults=()):
        """Propagate the specified Pauli frame, then decode only its syndrome."""
        faults = [list(f) for f in faults]
        by_position = defaultdict(list)
        for tick, q, pauli in faults:
            if (tick, q) not in self._locations or pauli not in ("X", "Y", "Z"):
                raise ValueError(f"invalid walk fault {(tick, q, pauli)}")
            by_position[self._locations[tick, q]].append((q, pauli))

        # Keep intrinsic measurement randomness fixed between ideal and noisy
        # histories. The detector error model already checked determinism.
        sim = stim.FlipSimulator(batch_size=1, disable_stabilizer_randomization=True)
        pos = 0
        for idx, errors in sorted(by_position.items()):
            sim.do(self._replay[pos:idx])
            for q, pauli in errors:
                sim.do(stim.CircuitInstruction(pauli + "_ERROR", [q], [1]))
            pos = idx
        sim.do(self._replay[pos:])
        syndrome = sim.get_detector_flips()[:, 0]
        matching = []
        predicted = 0
        for u, v in self.matching.decode_to_edges_array(syndrome):
            eid = self._edge_ids[min(u, v), max(u, v)]
            matching.append(eid)
            predicted ^= self.edges[eid][3]
        actual = sum(1 << i for i, flip in enumerate(sim.get_observable_flips()[:, 0]) if flip)
        return dict(faults=faults, flips=np.flatnonzero(sim.get_measurement_flips()).tolist(),
                    events=np.flatnonzero(syndrome).tolist(), matching=matching,
                    actual=actual, predicted=predicted, failed=actual != predicted)

    def stats(self, shots, seed=None):
        """Batch Monte Carlo. A failure means any tracked logical bit is wrong."""
        if shots < 1:
            raise ValueError("shots must be positive")
        sampler = self.noisy.compile_detector_sampler(seed=seed)
        failures = 0
        for start in range(0, shots, 4096):
            dets, actual = sampler.sample(min(shots - start, 4096), separate_observables=True)
            predicted = self.matching.decode_batch(dets)
            failures += int(np.any(predicted != actual, axis=1).sum())
        return dict(p=self.p, shots=shots, failures=failures, rate=failures/shots, seed=seed)
