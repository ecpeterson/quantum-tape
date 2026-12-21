"""Physical sign and distance checks for both axes of the factory routing.

    python -m php.walk_gate_audit > docs/walk-gate-audit.json

The five-lap test uses the factory's actual gate stream, comparison rows and
X/Z correction packets. Only entry preparation and final readout depend on
the scoring basis. There is no auxiliary measurement between laps.
"""

import json
from itertools import product

import stim

from .walk_circuit import checks, data_sites, logical_sites
from .walk_faults import _effects, _wire
from .walk_lap import compile_lap
from .walk_program import BODY, DATA, PAIRS, SLOTS
from .walk_readout import _rows
from .walk_route import MACROS
from .walk_surgery_distance import audit, swap_middle
from .walk_syndrome import _plan
from .walk_tile import tile

ROUTE = BODY[:-1]
KINDS = ("CX", "XC", "SWAP")


def _gate(tableau, kind, left):
    slots = [left, left + 1]
    if kind == "XC":
        slots.reverse()
    gate = "SWAP" if kind == "SWAP" else "CNOT"
    tableau.append(stim.Tableau.from_named_gate(gate), slots)


def _pauli(c, sites, p):
    """Encode i XZ as Y even when the signs involve both measured axes."""
    result = stim.PauliString(c.num_qubits)
    result.sign = p.sign
    for i, code in enumerate(p):
        if code == 2:
            result *= 1j
        for axis in "XZ":
            if code in (2, 1 if axis == "X" else 3):
                line = stim.PauliString(c.num_qubits)
                for q in sites(i, axis):
                    line[q] = axis
                result *= line
    return result


def _verify(c, tableau, corrections, inputs, outputs, words):
    """Check signed *inverse* flows from each requested output Pauli."""
    inverse = tableau.inverse()
    flows = []
    for word in words:
        p = stim.PauliString(word)
        indices = set()
        for i, code in enumerate(p):
            if code in (1, 2):
                indices ^= corrections["Z", i]
            if code in (2, 3):
                indices ^= corrections["X", i]
        flows.append(
            stim.Flow(
                input=_pauli(c, inputs, inverse(p)),
                output=_pauli(c, outputs, p),
                measurements=sorted(indices),
            )
        )
    if not c.has_all_flows(flows):
        raise ValueError("bad signed logical gate or packet")
    return len(flows)


def tile_flows(d, kind, phase):
    """Test all 15 nonidentity logical Paulis on a bare three-window gate."""
    pitch = 2 * d + 2
    opts = dict(offset=(SLOTS - 1) * pitch, circumference=SLOTS * pitch)
    gate = tile(d, kind, phase=phase, before=0, after=0, **opts)
    c = gate.circuit
    ids = {tuple(q): i for i, q in c.get_final_qubit_coordinates().items()}

    def reps(t):
        def sites(i, axis):
            line = logical_sites(
                d, axis, t, offset=opts["offset"] + i * pitch, circumference=opts["circumference"]
            )
            return [ids[q] for q in line]

        return sites

    tableau = stim.Tableau(2)
    _gate(tableau, kind, 0)
    corrections = {(k[0], "AB".index(k[1])): set(v) for k, v in gate.byproducts.items()}
    words = (a + b for a, b in product("_XYZ", repeat=2) if a + b != "__")
    return _verify(c, tableau, corrections, reps(phase), reps(phase + gate.rounds), words)


def _segment(d, basis, ops):
    """Accumulate physical comparison rows and both sign planes, without closing a lap."""
    if basis not in (None, "X", "Z") or not ops or any(op not in (*PAIRS, "WAIT", *MACROS) for op in ops):
        raise ValueError("expected X, Z or open and a nonempty sequence of pair gates, route macros or WAITs")
    pitch = 2 * d + 2
    width = SLOTS * pitch
    sites = sorted(_wire(d, q) for i in DATA for q in data_sites(d, offset=i * pitch))
    checks_in = {q: row for i in DATA for q, row in checks(d, offset=i * pitch).items()}

    def line(i, axis):
        return [_wire(d, q) for q in logical_sites(d, axis, offset=i * pitch)]

    c = stim.Circuit()
    tableau = stim.Tableau(len(DATA))
    tags = {(b, i): set() for i in DATA for b in "XZ"}
    carry = {}
    if basis:
        c.append("RX" if basis == "X" else "R", sites)
    for lap, op in enumerate(ops):
        key = op, False, ""
        block = compile_lap(d, *key)
        plan = _plan(d, *key)
        if set(plan.incoming) != checks_in.keys() or set(plan.outgoing) != checks_in.keys():
            raise ValueError("unmatched check interfaces")
        n = c.num_measurements
        c += block.circuit
        end = c.num_measurements
        # Batch parsing keeps compilation affordable for the >50k detector case.
        detectors = []
        for t, group in enumerate(plan.rounds):
            rows = _rows(group)
            if group.expected.any():
                raise ValueError("unexpected detector inversion")
            for (kind, axis, q), row in zip(group.labels, rows):
                ms = [n + m for m in row]
                if kind == "interface":
                    if lap:
                        ms.extend(carry[q])
                    elif axis != basis:
                        continue
                coords = (*q, lap * width + t, int(axis == "X"))
                detectors.append(f"DETECTOR{coords} " + " ".join(f"rec[{m - end}]" for m in ms))
        c += stim.Circuit("\n".join(detectors))
        carry = {
            q: [n + m for m in row]
            for q, row in zip(plan.outgoing, rows[len(group.labels) :], strict=True)
        }
        # Transport existing corrections by exactly the coefficient rows used
        # for predicting packet errors. The independent tableau checks this.
        next_tags = {}
        for bit, before, ms, after in _effects(op, block.signs, False):
            key = ("XZ"[bit // len(DATA)], bit % len(DATA))
            target = ("ZX"[bit // len(DATA)], bit % len(DATA))
            if after != [target] or any(b != target[0] for b, _ in before):
                raise ValueError("broken CSS packet")
            sign = {n + m for m in ms}
            for _, i in before:
                sign ^= tags[key[0], i]
            next_tags[key] = sign
        tags = next_tags
        for gate in (ROUTE if op in MACROS else (op,)):
            if gate in PAIRS:
                _gate(tableau, gate[:-1], int(gate[-1]))

    if basis is None:
        return c, tableau, line, tags

    c.append("TICK")
    c.append("MX" if basis == "X" else "M", sites)
    final = {q: end + j for j, q in enumerate(sites)}
    count = c.num_measurements

    def records(ms):
        return [stim.target_rec(m - count) for m in sorted(ms)]

    for q, (axis, support) in sorted(checks_in.items()):
        if axis == basis:
            ms = carry[q] + [final[_wire(d, v)] for v in support]
            c.append("DETECTOR", records(ms), [*q, len(ops) * width, int(axis == "X")])
    for i in DATA:
        raw = {final[v] for v in line(i, basis)}
        ms = raw ^ tags["X" if basis == "Z" else "Z", i]
        c.append("OBSERVABLE_INCLUDE", records(ms), i)
    return c, tableau, line, tags


def stretch(d, basis, ops=ROUTE):
    """Continuous five-patch physical circuit, scored in a common X or Z basis.

    Comparisons are in _plan order, with the opposite axis omitted at entry
    and same-axis output checks appended. Time is availability, so an output
    comparison on a retiring patch has coordinates shifted by one walking step.
    """
    return _segment(d, basis, ops)[0]


def stretch_flows(d, ops=ROUTE):
    """Check ten independent generators and five Y products on open inputs."""
    c, tableau, line, tags = _segment(d, None, ops)
    words = ("_" * i + b + "_" * (len(DATA) - 1 - i) for i in DATA for b in "XYZ")
    return _verify(c, tableau, tags, line, line, words)


def _distances(c, basis, *, omit=(), witnesses=False):
    result = audit(c, basis, omit=omit)
    row = {
        "distances": [s["distance"] for s in result["signs"]],
        "signatures": result["projected_signatures"],
        "locations": sum(result["locations"].values()),
    }
    if witnesses:
        row["witnesses"] = result["signs"]
    return row


def gate_trial(d, kind, phase):
    pitch = 2 * d + 2
    report = dict(d=d, kind=kind, launch_phase=phase, flows=tile_flows(d, kind, phase))
    omit = {6 * r + k for r in range(2, 2 + 3 * d) for k in (3, 4)}
    for basis in "ZX":
        c = tile(
            d,
            kind,
            phase=phase,
            before=2,
            after=2,
            basis=basis,
            offset=(SLOTS - 1) * pitch,
            circumference=SLOTS * pitch,
        ).circuit
        altered = swap_middle(c, 2, 3 * d)
        witnesses = d == 5 and phase == 0
        report[basis] = {
            "native": _distances(c, basis, witnesses=witnesses),
            "exchanged": _distances(altered, basis, witnesses=witnesses),
            "protected": _distances(altered, basis, omit=omit),
        }
    return report


def route_trial(d, ops=ROUTE, *, witnesses=None):
    report = dict(d=d, flows=stretch_flows(d, ops))
    for basis in "ZX":
        c = stretch(d, basis, ops)
        if c.count_determined_measurements() != c.num_detectors + c.num_observables:
            raise ValueError("expected one check or sign per determined measurement")
        report[basis] = dict(
            rounds=c.num_ticks // 6,
            detectors=c.num_detectors,
            reports=c.num_measurements,
            **_distances(c, basis, witnesses=d == 5 if witnesses is None else witnesses),
        )
    return report


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "unit": "Minimum physical faults flipping each indicated sign with every detector quiet. Other signs unrestricted. Output slot order.",
                "trials": "Common basis preparation and measurement. Z scores X frame, X scores Z frame. All CX, R/M, occupied idle channels included.",
                "tiles": "Two walking rounds on each side. Left slot wraps around the seven-pitch cylinder. Exchanged swaps middle CX layers during all three windows. Protected omits active faults on just those layers after the exchange.",
                "signed_flows": "Open bare tile checks all 15 nonidentity logical Paulis. Open route checks X,Y,Z on each output using accumulated factory packets and the ideal inverse Clifford.",
                "route": ROUTE,
                "witnesses": "At d=5 retain examples as [tick, gate, physical wires, Pauli]. Little-endian output mask. Every distance includes physical witness replay.",
                "gate_trials": [
                    gate_trial(d, k, p) for d, k, p in product((3, 5, 7, 9), KINDS, range(2))
                ],
                "route_trials": [route_trial(d) for d in (3, 5)],
            },
            indent=2,
        )
    )
