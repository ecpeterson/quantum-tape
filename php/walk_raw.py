"""Physical record sampling at a factory lap boundary.

Only the stabilizer sector must be propagated between Clifford samples.
Pair surgery and equatorial resource consumption have input-independent
record probabilities. The non-Clifford logical state supplies the final
X sectors separately, using fix_readouts. The auxiliary input encoder
and the two MPP probes are simulator bookkeeping and are excluded from
the returned physical record.
"""

from dataclasses import dataclass
from functools import lru_cache
from random import Random

import numpy as np
import stim

from .walk_circuit import logical_sites
from .walk_faults import _effects, _patches, _wire
from .walk_lap import compile_lap
from .walk_syndrome import _plan


@dataclass
class Result:
    """Rows are shots. Only records and the packet derived from them are raw.

    dets includes both comparisons against auxiliary probes. XOR the two
    adjoining comparisons across each cut before presenting to a decoder.
    errors and outgoing belong exclusively to the physical simulator.
    """

    dets: np.ndarray
    errors: np.ndarray
    packet: np.ndarray
    outgoing: np.ndarray
    records: np.ndarray


@lru_cache(maxsize=12)
def _encoder(d, ports):
    """Conjugate each input Z_k into the k-th incoming patch stabilizer."""
    if not ports:
        return stim.Circuit()
    patch = _patches(d)
    size = 1 + max(_wire(d, site) for q in ports for site in patch[q][1])

    def pauli(b, sites):
        p = stim.PauliString(size)
        for site in sites:
            p[_wire(d, site)] = b
        return p

    generators = [pauli(*patch[q]) for q in ports]
    pitch = 2 * d + 2
    for slot in sorted({x // pitch for x, _ in ports}):
        z = pauli("Z", logical_sites(d, "Z", offset=slot * pitch))
        if slot == 5:
            # The source sign is used by the exact logical engine. Both
            # Y eigenstates give the same record probabilities here.
            x = pauli("X", logical_sites(d, "X", offset=slot * pitch))
            generators.append(1j * x * z)
        else:
            generators.append(z)
    tableau = stim.Tableau.from_stabilizers(generators, allow_underconstrained=True)
    return tableau.to_circuit(method="elimination")


class Sampler:
    """Draw an incoming-sector-conditioned batch from walk_faults.slab."""

    def __init__(self, d, key, circuit, seed):
        self._rng = Random(seed)
        self._circuit = circuit
        op, source, _ = key
        plan = _plan(d, *key)
        code = compile_lap(d, *key)
        self.n_in = len(plan.incoming)
        self.n_out = len(plan.outgoing)
        self._end = self.n_in + code.circuit.num_measurements
        if circuit.num_measurements != self._end + self.n_out:
            raise ValueError("circuit does not have both slab interfaces")
        self._prep = _encoder(d, plan.incoming)
        self._reference = (self._prep + circuit).reference_sample()
        self._terms = {k: ms for k, _, ms, _ in _effects(op, code.signs, source)}
        wires = range(1, 5) if op == "CHECK" else [0] if op == "REJECT" else []
        self._columns = [code.signs["readZ" + str(i)] for i in wires]

    def sample(self, incoming):
        """Propagate an arbitrary true stabilizer sector in each row."""
        if incoming.ndim != 2 or incoming.shape[1] != self.n_in:
            raise ValueError("supply signs in incoming port order")
        shots = len(incoming)
        sim = stim.FlipSimulator(
            batch_size=shots, num_qubits=self._circuit.num_qubits, seed=self._rng.getrandbits(64)
        )
        # An X on the encoder's k-th input flips the k-th stabilizer and
        # commutes with every other stabilizer and the fixed logical axes.
        if self.n_in:
            sim.broadcast_pauli_errors(pauli="X", mask=incoming.T.astype(bool))
            sim.do(self._prep)
        sim.do(self._circuit)
        _, _, ms, dets, obs = sim.to_numpy(
            transpose=True,
            output_measure_flips=True,
            output_detector_flips=True,
            output_observable_flips=True,
        )
        ms ^= self._reference
        if not np.array_equal(ms[:, : self.n_in], incoming):
            raise ValueError("inconsistent starting stabilizer sector")
        records = ms[:, self.n_in : self._end].view(np.uint8)
        errors = np.zeros((shots, 14), dtype=np.uint8)
        errors[:, : obs.shape[1]] = obs
        packet = np.zeros_like(errors)
        for k, ms_ids in self._terms.items():
            packet[:, k] = np.bitwise_xor.reduce(records[:, ms_ids], axis=1)
        return Result(
            dets.view(np.uint8), errors, packet, ms[:, self._end :].view(np.uint8), records
        )

    def fix_readouts(self, result, raw_x):
        """Set folded X reports after the logical engine chooses the sector.

        Each logical Z column toggles exactly one X result. Its even
        overlap with every X stabilizer preserves all detector bits.
        """
        if not self._columns or raw_x.shape != (len(result.records), len(self._columns)):
            raise ValueError("need four CHECK columns or one REJECT column")
        for j, sites in enumerate(self._columns):
            delta = result.packet[:, 10 + j] ^ raw_x[:, j]
            result.records[:, sites] ^= delta[:, None]
            result.packet[:, 10 + j] ^= delta
