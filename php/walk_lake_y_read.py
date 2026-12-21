"""Destructive logical Y read at the end of a walk.

Reverse the *clean* Gidney launch including its stationary CSS suffix,
then attach the physical noise channels. The fixed station takes a pitch
and requires the upstream slot clear while the other patches advance.
The reversed launch's CSS input signs are compared with the last walking
expansions. Its internal matching graph is the launch graph with time
reversed, so we can use the same checked edge solver.

Channel.read_y applies this instrument at the cut. Both CSS sectors
consume the remaining comparisons and drain. XOR their frame signs
into the result before using it. An ordinary X/Z retirement wall
would incorrectly absorb the last inputs.
"""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import stim

from .walk_circuit import Site, data_sites, logical_sites
from .walk_faults import _noisy
from .walk_lake_reader_certificate import certify
from .walk_lake_source_certificate import decode_checked
from .walk_lake_sources import SourceShot, _launch, _matching, rounds
from .walk_source import source
from .walk_y import _operators, _read_pauli


def _rec(row, n):
    return [stim.target_rec(i - n) for i in row]


def _parity(record, row):
    return sum(int(record[i]) for i in row) & 1


@dataclass(frozen=True)
class YRead:
    """Zero-based indices into the read station's own measurement record."""

    d: int
    ids: dict[Site, int]
    body: stim.Circuit
    detectors: tuple[tuple[int, ...], ...]
    expected: tuple[int, ...]
    checks: dict[Site, tuple[int, ...]]
    sign: tuple[int, ...]

    def noisy(self, p, idle=None):
        """Add launch-equivalent noise to the inverse gates, with no probes."""
        if idle is None:
            idle = p / 10
        if not (0 <= p < 0.1 and 0 <= idle < 0.1):
            raise ValueError("invalid read noise rate")
        # _noisy knows the forward kernel only. The inverse square root
        # receives the same single-qubit depolarization as the forward one.
        lines = str(self.body).splitlines()
        if any(line.startswith("SQRT_X ") for line in lines):
            raise ValueError("unexpected forward square root in inverse launch")
        raw = [line.replace("SQRT_X_DAG ", "SQRT_X ") for line in lines]
        data = {self.ids[q] for q in data_sites(self.d)}
        layers, live = _noisy(raw, p, idle, data, None, ())
        if live:
            raise ValueError("incomplete destructive Y read")
        return stim.Circuit("\n".join(layers).replace("SQRT_X ", "SQRT_X_DAG "))

    def flips(self, p, seed, idle=None):
        """Propagate sampled physical faults through the destructive read.

        The walker already carries the incoming logical and CSS signs.
        Only changes relative to the noiseless instrument are needed here.
        All retained parities are signed flows, so the random measurement
        gauge cancels. No input initialization or probe is simulated.
        """
        sim = stim.FlipSimulator(
            batch_size=1, disable_stabilizer_randomization=True, seed=seed
        )
        sim.do(self.noisy(p, idle))
        return sim.get_measurement_flips(instance_index=0)

    def sample(self, p, seed, idle=None):
        """Mirror a SourceShot, with the open port now at the input."""
        return self._shot(self.flips(p, seed, idle), p, idle, relative=True)

    def _shot(self, record, p, idle, *, relative):
        if len(record) != self.body.num_measurements:
            raise ValueError("expected the full read record")
        internal = np.array(
            [
                _parity(record, row) ^ (0 if relative else ref)
                for row, ref in zip(self.detectors, self.expected, strict=True)
            ],
            dtype=np.uint8,
        )
        graph = _matching(self.d, "Y", p, p / 10 if idle is None else idle)
        prediction = decode_checked(graph, [internal])[0]
        return SourceShot(
            rounds(self.d, "Y"),
            tuple(map(int, np.flatnonzero(internal))),
            0,
            _parity(record, self.sign),
            tuple(q for q, row in self.checks.items() if _parity(record, row)),
            0,
            int(prediction[0] ^ prediction[1]),
            tuple(
                q for q, flip in zip(self.checks, prediction[2:], strict=True) if flip
            ),
        )

    def decode(self, record, previous, p, idle=None):
        """Return the local Y sign and the residual CSS comparisons.

        Supply a raw read record and the sign bit for each input check
        from the last walking round. No ideal measurements enter this path.
        """
        if previous.keys() != self.checks.keys():
            raise ValueError("expected the incoming CSS signs")
        shot = self._shot(record, p, idle, relative=False)
        incoming = {q for q, bit in previous.items() if bit}
        return shot.z, tuple(sorted(incoming ^ set(shot.checks)))

    def scoring_circuit(self, p, idle=None):
        """Score inverse noise relative to an ideal input, in launch label order."""
        c = stim.Circuit()
        stabilizers, _ = _operators(self.d, 0, self.ids)
        for q in self.checks:
            _read_pauli(c, stabilizers[q])
        for b in "ZX":
            line = [stim.target_pauli(self.ids[q], b) for q in logical_sites(self.d, b)]
            c.append("OBSERVABLE_INCLUDE", line, 1)
        c += self.noisy(p, idle)
        n = self.body.num_measurements
        for row in self.detectors:
            c.append("DETECTOR", _rec(row, n))
        for i, row in enumerate(self.checks.values()):
            c.append("DETECTOR", _rec([i], c.num_measurements) + _rec(row, n))
        c.append("OBSERVABLE_INCLUDE", _rec(self.sign, n), 1)
        return c


@lru_cache(maxsize=6)
def readout(d):
    """Build the inverse and independently check all signed input flows."""
    ids = {q: i for i, q in enumerate(sorted(source(d).footprint))}
    lines, rows, outgoing, signs = _launch(d, ids)
    launch = stim.Circuit("\n".join(lines))
    stabilizers, y = _operators(d, 0, ids)
    ports = sorted(outgoing)
    operators = [stabilizers[q] for q in ports] + [y]
    terms = [outgoing[q] for q in ports] + [signs[0] ^ signs[1]]
    forward = [
        stim.Flow(output=p, measurements=sorted(row))
        for p, row in zip(operators, terms, strict=True)
    ]
    if not launch.has_all_flows(forward):
        raise ValueError("invalid signed launch")
    # Retain the original label as a coordinate. Stim can reorder
    # detectors in the inverse, and the checked matcher uses launch IDs.
    for i, row in enumerate(rows):
        launch.append("DETECTOR", _rec(row, launch.num_measurements), [i])
    reverse, flows = launch.time_reversed_for_flows(forward)
    body, detectors = stim.Circuit(), {}
    for op in reverse:
        if op.name == "DETECTOR":
            i = int(op.gate_args_copy()[0])
            detectors[i] = tuple(
                body.num_measurements + t.value for t in op.targets_copy()
            )
        else:
            body.append(op)
    if body[-1].name != "TICK" or body.num_ticks != 6 * rounds(d, "Y"):
        raise ValueError("inverse station does not occupy one pitch")
    # Our noise code expects a tick at the start of each gate layer.
    body = stim.Circuit("TICK") + body[:-1]
    n = body.num_measurements
    terms = [
        tuple(i if i >= 0 else n + i for i in flow.measurements_copy())
        for flow in flows
    ]
    # Time reversal does not promise the sign. Test against the requested
    # +iXZ and positive input checks, independent of returned Pauli signs.
    signed = [
        stim.Flow(input=p, measurements=row)
        for p, row in zip(operators, terms, strict=True)
    ]
    if not body.has_all_flows(signed):
        raise ValueError("incorrect signed Y read or input check")
    ordered = tuple(detectors[i] for i in range(len(rows)))
    reference = body.reference_sample()
    expected = tuple(_parity(reference, row) for row in ordered)
    reader = YRead(
        d,
        ids,
        body,
        ordered,
        expected,
        dict(zip(ports, terms[:-1], strict=True)),
        terms[-1],
    )
    # Equal noiseless flows do not guarantee equal fault labels. Check
    # against the launch matcher's indexed rows once per cached reader.
    certify(reader)
    return reader
