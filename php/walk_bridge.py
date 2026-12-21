"""One rotated patch in the detector coordinates of our walking-memory tests.

    exp = bridge(7, 7, .001, walking=True, noise="circuit")
    events, truth = exp.sampler(502)(128)
    predicted = exp.graph.decode_batch(events.reshape(128, -1))[:, 0]

The initial data state is |0> and the final destructive Z readout is ideal.
Only the Z checks are retained. Each X-sector fault is scored against the
transported logical Z. Reflecting x puts that logical's support on the right
in decoder coordinates. The quantum circuit itself is unchanged by that
coordinate convention.
"""

from dataclasses import dataclass
from functools import cached_property

import pymatching
import stim

from .walk_circuit import checks, data_sites, emit_round, logical_sites, step
from .walk_faults import _noisy, _recs, _wire
from .walk_program import SLOTS


@dataclass(frozen=True)
class Bridge:
    circuit: stim.Circuit
    shape: tuple[int, int, int]

    @cached_property
    def graph(self):
        # A single sector of this CSS memory is graphlike before decomposition.
        return pymatching.Matching.from_detector_error_model(self.circuit.detector_error_model())

    def sampler(self, seed):
        """Return a callable taking a shot count. Successive calls advance its RNG."""
        stream = self.circuit.compile_detector_sampler(seed=seed)

        def sample(shots):
            events, obs = stream.sample(shots, separate_observables=True)
            return events.reshape(shots, *self.shape), obs[:, 0]

        return sample


def bridge(d, rounds, p, *, walking=True, noise="circuit", idle=None, final_data=True):
    """Build a single-patch memory with a common detector and scoring interface.

    'phenom' puts independent X errors of rate p on the d² data sites before
    each round and before the final readout. Each of the first 'rounds' check
    values has an independent reported-bit error of rate p. All gates are ideal.
    Set final_data=False to omit only the last layer of X errors.

    'circuit' uses the factory's six-layer noise on each of 'rounds' rounds,
    with p/10 per occupied idle layer unless overridden. No extra faults are
    applied before the final readout. Set idle=0 to turn off the idle channel.

    Three intermediate settings isolate the noise changes. 'readout' uses
    physical meter errors instead of check-bit errors and keeps the data X
    layer before each round. 'resets' adds imperfect ancilla preparations.
    'ancillas' then drops the explicit data X layer. These three settings
    have neither an extra closing data fault nor depolarizing gate faults.

    Output coordinates are (t, x - 1, y). Here (i, j) are the doubled-grid
    check coordinates after undoing the walk and dividing by two. x = d - i
    and y = j // 2. Each column contains only every other j.
    """
    if rounds < 1 or d < 3 or d % 2 == 0:
        raise ValueError("need at least one round and an odd distance of at least three")
    if noise not in ("phenom", "readout", "resets", "ancillas", "circuit"):
        raise ValueError("unknown noise model")
    if noise != "circuit" and idle not in (None, 0):
        raise ValueError("idle noise applies to the circuit model only")
    idle = (p / 10 if noise == "circuit" else 0) if idle is None else idle
    if not 0 <= p < 0.5 or not 0 <= idle < 0.5:
        raise ValueError("noise probabilities must be in [0, 1/2)")

    width = SLOTS * (2 * d + 2)
    height = (d + 1) // 2
    # Coordinates in the patch before displacement. Each column is staggered.
    centers = [(2 * i, 2 * j) for i in range(d - 1, 0, -1) for j in range(i % 2, d + 1, 2)]
    previous = [[] for _ in centers]
    lines = []
    total = 0

    def gate(op, sites):
        lines.append(op + " " + " ".join(str(_wire(d, q)) for q in sites))

    for t in range(rounds + 1):
        moved = t if walking else 0
        current = [((x + moved) % width, y + moved % 2) for x, y in centers]
        data = sorted(data_sites(d, moved, circumference=width))
        if t == 0:
            gate("R", data)
        if (noise == "phenom" and (t < rounds or final_data)) or (
            noise in ("readout", "resets") and t < rounds
        ):
            gate(f"X_ERROR({p})", data)

        if t == rounds:
            gate("M", data)
            rec = {q: total + k for k, q in enumerate(data)}
            total += len(data)
            contract = {
                q: sites
                for q, (b, sites) in checks(d, moved, circumference=width).items()
                if b == "Z"
            }
            frame = logical_sites(d, "Z", moved, circumference=width)
        else:
            layer = step(d, moved, stationary=not walking, circumference=width)
            ids = {q: _wire(d, q) for q in [*data, *layer.reset]}
            bare = stim.Circuit()
            rec = {q: total + k for q, k in emit_round(bare, ids, layer).items()}
            total += bare.num_measurements
            ops = str(bare).splitlines()
            if noise != "phenom":
                ops, _ = _noisy(ops, p, idle, (ids[q] for q in data), None, ())
                if noise != "circuit":
                    remove = ("DEPOLARIZE2(",)
                    if noise == "readout":
                        remove += ("X_ERROR(", "Z_ERROR(")
                    ops = [op for op in ops if not op.startswith(remove)]
            lines.extend(ops)
            contract, frame = layer.contract, layer.observable["Z"]

        if frame:
            lines.append("OBSERVABLE_INCLUDE(0) " + _recs(sorted(rec[q] for q in frame), total))

        # A reported check error contributes to both differences even if the
        # walking circuit contracts and expands the check on different qubits.
        report = noise == "phenom" and t < rounds
        if report:
            lines.append(f"MPAD({p})" + " 0" * len(centers))
            total += len(centers)
        for k, q in enumerate(current):
            row = previous[k] + sorted(rec[v] for v in contract[q])
            if report:
                row.append(total - len(centers) + k)
            x, y = divmod(k, height)
            lines.append(f"DETECTOR({x + 1},{y},{t}) " + _recs(row, total))
            if t < rounds:
                after = ((q[0] + 1) % width, q[1] + 1 - 2 * (t % 2)) if walking else q
                previous[k] = sorted(rec[v] for v in layer.expand[after])
                if report:
                    previous[k].append(total - len(centers) + k)

    return Bridge(stim.Circuit("\n".join(lines)), (rounds + 1, d - 1, height))
