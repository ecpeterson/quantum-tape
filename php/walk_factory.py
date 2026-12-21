"""One complete shot of the moving factory at physical record resolution.

The logical amplitudes all have the same magnitude up to the final
readouts. Keep their 32 phases exactly in units of pi/4. Sample the
other degrees of freedom with a stabilizer shadow at physical resolution.
This simulation assumes perfect Clifford operations, measurement and
classical processing. A raw T can have a Z fault at its seed.
"""
from collections import Counter
from dataclasses import dataclass
from math import cos, pi
from random import Random

import stim

from .walk_circuit import logical_sites
from .walk_distill import MASKS
from .walk_lap import compile_lap, name
from .walk_program import (
    BODY,
    DATA,
    PAIRS,
    SLOTS,
    commands,
    pin_samples,
    route,
    sequence,
    split_action,
    tour,
    wiring,
)
from .walk_route import MACROS, frame


def _mask(bits, key):
    return sum(bits.get(key+str(i), 0) << i for i in DATA)


def _dock_signs(dock, bits):
    # The outer route accounts for all ten transport signs, exactly once.
    return {k: bits[k] for k in ("a", "b", "x")} if dock == "S" else {}


def _byproducts(op, bits):
    j = int(op[-1])
    return tuple((bits[b+'A'] | bits[b+'B'] << 1) << j for b in 'XZ')


class Phases:
    """Conditional, uncorrected logical state in physical representative axes."""
    def __init__(self):
        self.e = [0]*32

    def pauli(self, x, z):
        self.e = [(self.e[i ^ x] + 4*(i & z).bit_count()) % 8 for i in range(32)]

    def act(self, op, bits, resource=0):
        dock, macro = split_action(op)
        if dock and macro:
            self.act(dock, _dock_signs(dock, bits), resource)
            op = macro
        if op in MACROS:
            # Use the original logical gates as an independent specification.
            for gate in BODY[:-1]:
                self.act(gate, dict(XA=0, XB=0, ZA=0, ZB=0))
        if op in PAIRS:
            a = 1 << int(op[-1])
            b = a << 1
            def perm(k):
                if op.startswith('SWAP'):
                    return k ^ (a | b) if bool(k & a) != bool(k & b) else k
                c, t = (a, b) if op.startswith('CX') else (b, a)
                return k ^ t if k & c else k
            self.e = [self.e[perm(i)] for i in range(32)]
            self.pauli(*_byproducts(op, bits))
        if op in ('T', 'S'):
            # K_ab|i> = (-1)^(b*i) omega^(resource*(i xor a)) |i xor x>.
            self.e = [(v + resource*((i >> 4) ^ bits['a']) + 4*bits['b']*(i >> 4)) % 8
                      for i, v in enumerate(self.e)]
            self.pauli(bits['x'] << 4, 0)
        self.pauli(_mask(bits, 'x'), _mask(bits, 'z'))

    def x_read(self, i):
        delta = {(self.e[k | 1 << i] - v) % 8
                 for k, v in enumerate(self.e) if not (k >> i) & 1}
        if delta not in ({0}, {4}):
            raise ValueError("expected a definite X output on each check wire")
        return delta.pop() // 4

    def verify_shadow(self, sim, d):
        """Check all five logical stabilizers directly against the physical tableau."""
        p = 2*d+2
        def line(i, b):
            q = stim.PauliString(sim.num_qubits)
            for x, y in logical_sites(d, b, offset=p*i):
                q[y*(SLOTS*p//2)+x//2] = b
            return q
        for i in DATA:
            a = self.e[1 << i] - self.e[0]
            observable = (1j**(a//2))*line(i, 'X')
            for j in DATA:
                g = self.e[(1 << i) ^ (1 << j)] - self.e[1 << j]
                if (g-a) % 8 == 4:
                    observable *= line(j, 'Z')
            if sim.peek_observable_expectation(observable) != 1:
                raise ValueError(f"physical tableau and extracted signs disagree on wire {i}")


@dataclass
class Controller:
    """Only this machine chooses the adaptive gates. Inputs are measurement parities."""
    x: int = 0
    z: int = 0
    need_s: int | None = None
    y: int | None = None
    checks: int | None = None

    def choose(self, command):
        dock, macro = split_action(command)
        if dock == 'FIX':
            if self.need_s is None:
                raise ValueError("missing branch bit")
            branch = 'S' if self.need_s else 'DUMP'
            return branch + "+" + macro if macro else branch
        if command == 'EXIT':
            if self.checks is None:
                raise ValueError("missing check bits")
            return 'REJECT' if self.checks else 'ACCEPT'
        return command

    def latch(self, op, bits):
        dock, macro = split_action(op)
        if dock and macro:
            # S acts on the old D4. Its signs follow that state to D3.
            self.latch(dock, _dock_signs(dock, bits))
            op = macro
        if op in MACROS:
            self.x, self.z = frame(self.x, "X"), frame(self.z, "Z")
        if op in PAIRS:
            a = 1 << int(op[-1])
            b = 2*a
            if op.startswith('SWAP'):
                if bool(self.x & a) != bool(self.x & b):
                    self.x ^= a | b
                if bool(self.z & a) != bool(self.z & b):
                    self.z ^= a | b
            else:
                c, t = (a, b) if op.startswith('CX') else (b, a)
                if self.x & c:
                    self.x ^= t
                if self.z & t:
                    self.z ^= c
            x, z = _byproducts(op, bits)
            self.x ^= x
            self.z ^= z
        if op in ('S', 'T'):
            branch = bits['a'] ^ (self.x >> 4)
            self.x ^= bits['x'] << 4
            self.z ^= bits['b'] << 4
            if op == 'T':
                self.need_s = branch
            else:
                if self.y is None:
                    raise ValueError("missing Y sign at consumption")
                self.z ^= (branch ^ self.y) << 4
        if op in ('S', 'DUMP'):
            self.need_s = self.y = None
        if 'source' in bits:
            self.y = bits['source']
        self.x ^= _mask(bits, 'x')
        self.z ^= _mask(bits, 'z')
        # All five patches are X eigenstates at this boundary. Fix this
        # free representative instead of depending on invisible readouts.
        if op == 'INIT':
            self.x = 0
        if op == 'CHECK':
            self.checks = (_mask(bits, 'readX') ^ self.z) >> 1
            # The ideal phase-polynomial circuit gives T dagger.
            self.x = (self.x & 1) ^ 1
            self.z &= 1
        if op == 'REJECT':
            self.x = self.z = 0


def _sample(sim, code, seed):
    # Drop the previous measurement record. Stim retains all historic bits
    # in current_measurement_record(), so copy only the live tableau.
    child = stim.TableauSimulator(seed=seed)
    if sim is not None:
        child.set_inverse_tableau(sim.current_inverse_tableau())
    child.do(code.circuit)
    return child, list(map(int, child.current_measurement_record()))


def _readout(state, code, record, rng):
    # For the final X readout, the Clifford shadow and the true state
    # may have different logical X sectors. A logical Z bijects the
    # transversal bit strings in those sectors while preserving every
    # stabilizer sign. Leave all contractions and syndrome bits unchanged.
    bits = code.bits(record)
    for i in (range(1, 5) if code.action == "CHECK" else [0]):
        if i == 0:
            # A rejected T is also destructively read in X. Its Born
            # distribution is biased even though the result is discarded.
            angle = (state.e[1] - state.e[0])*pi/4
            value = int(rng.random() < (1-cos(angle))/2)
        else:
            value = state.x_read(i)
        desired = value ^ bits['z'+str(i)]
        if bits['readX'+str(i)] != desired:
            for j in code.signs['readZ'+str(i)]:
                record[j] ^= 1


def run(d=3, *, pin="1", seed=42, faults=0, slack=1, verify=False, save_records=False,
        macro=None, overlap=False):
    """Simulate a single compiled attempt. k-th T fault is bit k, in time order.

    With pin="1", macro selects NARROW (7 windows), ROUTE (5 windows),
    or the original five-lap routing program (None). With overlap, the
    first window runs concurrently with the previous T correction.
    """
    masks = tour(commands(pin, macro=macro))
    if sorted(masks) != sorted(MASKS):
        raise ValueError("a factory attempt must implement all fifteen distinct rotations")
    if not 0 <= faults < 1 << len(masks):
        raise ValueError("fault outside the supplied T sequence")
    p = 2*d+2
    width = SLOTS*p
    _, depth = wiring(d)
    specs = list(sequence(pin, slack, macro=macro, overlap=overlap))
    inputs = pin_samples(pin, slack, width, macro=macro, overlap=overlap)
    rng = Random(seed)
    data, shadow, ctl = Phases(), Phases(), Controller()
    rows = (1, 2, 4, 8, 16)
    sim = None
    trace, totals = [], Counter()
    labels = 0
    peak = n = corrections = 0
    survival = None
    for lap, request in enumerate(specs, 1):
        action = ctl.choose(request.name)
        key = (action, request.source, request.wait_for)
        code = compile_lap(d, *key)
        sim, record = _sample(sim, code, rng.getrandbits(64))
        if action in ('CHECK', 'REJECT'):
            _readout(data, code, record, rng)
        bits = code.bits(record)
        resource = 0
        if action == 'T':
            resource = 1 + 4*((faults >> n) & 1)
            if rows[4] != masks[n]:
                raise ValueError("wrong parity at the injection site")
            n += 1
        dock, routing = split_action(action)
        if dock == 'S':
            resource = 2 + 4*ctl.y
            corrections += 1
        if action in PAIRS or routing:
            rows = route(rows, action)
        incoming = [ctl.x, ctl.z]
        data.act(action, bits, resource)
        ctl.latch(action, bits)
        if verify and ctl.checks is None:
            shadow.act(action, bits, 0 if action == 'T' else resource)
            shadow.verify_shadow(sim, d)
        totals.update(code.counts)
        peak = max(peak, code.peak)
        info = dict(lap=lap, start=lap*width, op=action, template=name(*key),
                    instruction=request.instruction, source=request.source,
                    wait_for=request.wait_for, inputs=incoming,
                    frame=[ctl.x, ctl.z], rows=rows, t_count=n, branch=ctl.need_s,
                    syndrome=ctl.checks, records=len(record), signs=bits,
                    tag=labels)
        if save_records:
            import numpy as np
            info['packed'] = np.packbits(record, bitorder='little').tobytes().hex()
        trace.append(info)
        labels += len(record)
        survival = code.output
    if ctl.checks is None or bool(survival) != (ctl.checks == 0):
        raise ValueError("bad output occupancy")
    phase = None
    if survival:
        # Diagnostics obtained from the output state only after the decision.
        data.pauli(ctl.x, ctl.z)
        phase = (data.e[1]-data.e[0]) % 8
    return dict(d=d, pitch=p, slots=SLOTS, width=width, sites=len(depth),
                seed=seed, faults=faults, slack=slack, pin=pin, samples=inputs,
                macro=macro, overlap=overlap,
                max_hops=max(depth.values()), rounds=(len(specs)+1)*width,
                masks=masks, trace=trace, counts=dict(totals), measurements=labels,
                peak=peak, corrections=corrections, accepted=ctl.checks == 0,
                syndrome=ctl.checks, frame=[ctl.x, ctl.z], phase=phase)


if __name__ == '__main__':
    from .walk_factory_cli import main
    main()
