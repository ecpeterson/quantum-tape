"""Construction 5.5. Fixed routing, driven *only* by the decoded pin streams.

Times below are at logical tile resolution. Identity gadgets and common
interface delays are contracted. Positions within a lap are one concrete
choice, since the paper does not specify numerical station offsets.
"""

from dataclasses import dataclass
from heapq import merge
from random import Random

from .circuit import Circuit
from .s2_1_tapes import slot_at
from .s4_5_blocks import logical_channel
from .s5_1_interfaces import Transmission, control, extra_control, readout
from .s5_2_operations import CS, H, MIN_WIDTH, MR, NAMES, T, Program, compile_circuit
from .state import State


# Each triple is the station for diversion, the operation and rejoining.
# The second CS operand arrives a tick later, uses an ADV en route to CS,
# and returns one tick after the first. MR swaps in |1> while ejecting q.
STATIONS = {MR: (1, 1, 1), H: (2, 3, 4), T: (5, 6, 7), CS: (8, 10, 12)}
RECOVERY = 14


class BlockNoise:
    """One ideal Shor recovery at station 14 after the operation bank."""

    def __init__(self, p, levels, seed):
        self.rng = Random(f"memory:{seed}")
        self.channel = logical_channel(p, levels)
        self.residuals = 0

    def sample(self):
        u = self.rng.random()
        for op in "XYZ":
            u -= self.channel[op]
            if u < 0:
                self.residuals += 1
                return op
        return "I"


def _arrivals(issues, noise, ticks):
    """Time-ordered merge of the travelling streams at the fixed tiles."""
    def at_station(op, delay):
        for t, code in issues():
            if code == op:
                yield t + delay, delay, code

    clocks = [at_station(op, gate) for op, (_, gate, _) in STATIONS.items()]
    if noise:
        clocks.append(((t + RECOVERY, RECOVERY, None) for t in range(ticks)))
    return merge(*clocks)


def _execute(state, arrivals, output, *, trace, noise, ticks):
    """Eq. (7). The qubit index follows the slot even on its auxiliary path.

    Routing moves a label, not a vector. Unoccupied H/T/CS paths have fresh
    independent inputs and are discarded (Fig. 12). The fixed H acting on an
    empty path cannot affect the reduced data state. See s5_2_reference for
    the expanded implementation.
    """
    w = state.n
    if w < MIN_WIDTH:
        raise ValueError("tape is shorter than the operation bank")
    events = []
    elapsed = ticks  # include the drain of the last active path
    # A malformed program may request two overlapping CSs. The first diversion
    # takes both inputs, so the second switch has no memory payload to take.
    busy = -1
    for tick, gate, op in arrivals:
        issue = tick - gate
        q = slot_at(gate, tick, w)
        targets = [q]
        result = None
        changed = targets
        if gate == RECOVERY:
            elapsed = max(elapsed, tick+1)
            name = noise.sample()
            if name == "I":
                continue
            enter = leave = RECOVERY
            if name in ("X", "Y"):
                state.x(q)
            if name in ("Y", "Z"):
                state.z(q)
        else:
            name = NAMES[op]
            enter, _, leave = STATIONS[op]
            if op == MR:
                # Conditioning can change even a distant spectator's marginal.
                if trace:
                    changed = state.component(q)
                result = output[issue] = state.reset(q, 1)
            elif op == H:
                state.h(q)
            elif op == T:
                state.t(q)
            elif op == CS:
                if busy == issue:
                    continue
                busy = issue + 1
                targets.append(slot_at(gate - 1, tick, w))
                state.cs(*targets)
        elapsed = max(elapsed, issue + leave + len(targets))
        if trace:
            events.append(dict(tick=tick, issue=issue, enter=issue+enter,
                               leave=issue+leave, op=name, targets=targets,
                               result=result, bloch={i: state.bloch(i) for i in changed},
                               terms=state.term_count))
    return events, elapsed


def drive(state, codes, *, trace=False):
    """Run decoded symbols directly. Unselected MR paths eject |1>."""
    output = bytearray([1]) * len(codes)
    arrivals = _arrivals(lambda: enumerate(codes), None, len(codes))
    events, _ = _execute(state, arrivals, output, trace=trace, noise=None, ticks=len(codes))
    return output, events


def ideal(program, *, seed=0, max_terms=262144):
    """Sparse evaluation for long, noiseless runs without wire observations.

    D(E(frame)) = frame on both links. Skip idle symbols and the dummy
    readouts, retaining exactly the same issue times and arrival ordering.
    """
    state = State(program.width, seed=seed, max_terms=max_terms)
    output = {}
    arrivals = _arrivals(program.issues, None, program.ticks)
    _, elapsed = _execute(state, arrivals, output, trace=False, noise=None, ticks=program.ticks)
    return state, "".join(str(output[i]) for i in program.reads), elapsed


@dataclass
class Run:
    program: Program
    state: State
    inbound: Transmission
    extension: Transmission | None
    outbound: Transmission
    codes: bytes
    events: list[dict]
    elapsed: int
    noise: BlockNoise | None

    @property
    def output(self) -> str:
        """The host keeps only requested readouts, in source order (§5.3)."""
        return "".join(str(self.outbound.decoded[i]) for i in self.program.reads)

    @property
    def errors(self):
        return dict(
            wire_flips=self.inbound.errors + self.outbound.errors +
                       (self.extension.errors if self.extension else 0),
            frame_errors=len(self.inbound.framing_errors),
            control_errors=sum(x != y for x, y in zip(self.program.codes, self.codes)),
            stream_errors=len(self.outbound.mismatches),
            readout_errors=sum(self.outbound.decoded[i] != self.outbound.expected[i]
                               for i in self.program.reads),
            memory_residuals=self.noise.residuals if self.noise else 0,
        )


def run(circuit: Circuit | Program, *, seed=0, p=0., max_terms=262144, trace=False,
        control_flips=(), readout_flips=(), extension_flips=(), memory_p=0., levels=1) -> Run:
    """Execute from a cold |0> state. The reset lap is sent over the noisy link too."""
    program = compile_circuit(circuit) if isinstance(circuit, Circuit) else circuit
    inbound = control((op & 3 for op in program.codes), seed=f"input:{seed}", p=p,
                      flips=control_flips)
    codes = bytes(inbound.decoded)
    extension = None
    if program.extension:
        extension = extra_control((op >> 2 for op in program.codes), seed=f"extra:{seed}",
                                  p=p, pulses=inbound.pulses, flips=extension_flips)
        # Extension bit has priority in the event of a corrupted symbol.
        codes = bytes(T if extra else op for op, extra in zip(codes, extension.decoded))
    elif extension_flips:
        raise ValueError("T wires absent on this device")
    state = State(program.width, seed=seed, max_terms=max_terms)
    noise = BlockNoise(memory_p, levels, seed) if memory_p else None
    measured = bytearray([1]) * len(codes)
    arrivals = _arrivals(lambda: enumerate(codes), noise, len(codes))
    events, elapsed = _execute(state, arrivals, measured, trace=trace, noise=noise, ticks=len(codes))
    outbound = readout(measured, seed=f"output:{seed}", p=p, flips=readout_flips,
                       pulses=inbound.pulses)
    return Run(program, state, inbound, extension, outbound, codes, events, elapsed, noise)
