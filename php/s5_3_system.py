"""Construction 5.5. The encoded processor at the clock resolution of Fig. 12.

Each row travels one complete lap per issued instruction, idle or active.
Every live memory and operation block goes through both transport layers
and a two-plane recovery. The control and readout networks run in batches
because their classical dependencies are strictly feed-forward.
"""

from dataclasses import dataclass

from .circuit import Circuit
from .s2_1_tapes import slot_at
from .s4_3_gadgets import Gadgets
from .s5_1_encoded import BATCH, encoded_control, encoded_extra_control, encoded_readout
from .s5_1_interfaces import LOOKAHEAD, N, Transmission
from .s5_2_operations import CS, H, MIN_WIDTH, MR, NAMES, T, Program, compile_circuit
from .s5_3_processor import STATIONS
from .s5_3_transport import Transport
from .state import State


@dataclass
class SystemRun:
    program: Program
    state: State
    inbound: Transmission
    extension: Transmission | None
    outbound: Transmission
    codes: bytes
    elapsed: int
    stats: dict
    tracks: list
    classical: list
    routing: dict | None = None
    signals: dict | None = None
    protection: list | None = None

    @property
    def full(self):
        return self.routing is not None

    @property
    def output(self):
        return "".join(str(self.outbound.decoded[t]) for t in self.program.reads)

    @property
    def errors(self):
        return dict(wire_flips=self.inbound.errors + self.outbound.errors +
                    (self.extension.errors if self.extension else 0),
                    frame_errors=len(self.inbound.framing_errors),
                    control_errors=sum(a != b for a, b in zip(self.program.codes, self.codes)),
                    stream_errors=len(self.outbound.mismatches),
                    readout_errors=sum(self.outbound.decoded[i] != self.outbound.expected[i]
                                       for i in self.program.reads))


class _Signals:
    """Record the outputs of protected §5.1 layers, indexed by wire then tick.

    The interface circuits pack one chronological batch per wire, with
    the earliest tick in the low bit. Observe the result of protection
    exactly once, including faults, before the next layer consumes it.
    """

    def __init__(self, loc, ticks):
        self.loc = loc
        self.padded = ticks + (-ticks % N)
        self.parts = {}

    def protect(self, stage, start, value, width):
        output = self.loc.protect(stage, start, value, width)
        length = self.padded + (LOOKAHEAD if stage == "clock.inject" else 0)
        size = min(BATCH, length - start)
        if start == 0:
            self.parts[stage] = [[] for _ in range(width // size)]
        bits = format(output, f"0{width}b")[::-1]
        for i, wire in enumerate(self.parts[stage]):
            wire.append(bits[i*size:(i+1)*size])
        return output

    def streams(self):
        return {stage: ["".join(wire) for wire in wires]
                for stage, wires in self.parts.items()}

    def protection(self):
        """A flip at position i affects wire i // size at tick base + i % size."""
        batches = []
        for stage, tick, width, planes in self.loc.protection:
            # Travelling switch controls pack one wire per batch. The
            # interface packs all wires, including in the short final batch.
            wires = 1 if stage.startswith("route.") else len(self.parts[stage])
            batches.append(dict(stage=stage, tick=tick, width=width, size=width // wires,
                                planes=planes))
        return batches


def _routing(codes, extension, loc, routing=None):
    """Construction 5.5. Protected one-hot conversion and travelling controls.

    Retain a copy at each switch. The second CS flank uses the same pulse
    one tick later. Errors after an entrance can prevent the return swap.
    """
    lines = {}
    for op in ([MR, H, CS, T] if extension else [MR, H, CS]):
        enter, _, leave = STATIONS[op]
        taps = {enter, leave}
        if op == CS:
            taps.update((enter + 1, leave + 1))
        delays = range(max(taps) + 1)
        if routing is not None:
            stages = [[] for _ in delays]
        for s in taps:
            lines[op, s] = bytearray(len(codes))
        for start in range(0, len(codes), BATCH):
            chunk = codes[start:start+BATCH]
            bits = sum((c == op) << k for k, c in enumerate(chunk))
            for delay in delays:
                bits = loc.protect(f"route.{NAMES[op]}.{delay}", start, bits, len(chunk))
                if routing is not None:
                    stages[delay].append(format(bits, f"0{len(chunk)}b")[::-1])
                if delay in taps:
                    lines[op, delay][start:start+len(chunk)] = bytes(
                        bits >> k & 1 for k in range(len(chunk)))
        if routing is not None:
            routing[NAMES[op]] = ["".join(parts) for parts in stages]
    return lines


def _masks(frame):
    return [hex(x) for x in frame]


class Ring:
    """§4.5 memory, §5.2 operation tiles and the intervening control streams."""

    def __init__(self, program, *, trace=False, full=False, swap_p=None, broadcast=False, **kwargs):
        w = program.width
        if w < MIN_WIDTH or program.ticks < w or program.ticks % w:
            raise ValueError("expected complete laps of at least 16 stations")
        self.program = program
        self.w = w
        self.full = full
        self.trace = trace or full
        self.routing = {} if full else None
        self.tracks = [[] for _ in range(w)] if self.trace else []
        self.measured = bytearray(program.ticks)
        # Each path has its own travelling registers. A row index q is
        # reused after one lap. No operation branch lasts a full lap.
        self.paths = {"mem": 0, "H": w, "CS.a": 2*w, "CS.b": 3*w}
        if program.extension:
            self.paths["T"] = 4*w
        names = [f"{'q' if path == 'mem' else path}{q}"
                 for path in self.paths for q in range(w)]
        self.meter, self.edge = len(names), len(names)+1
        self.g = Gadgets(names + ["meter", "edge"], trace=self.trace, **kwargs)
        self.transport = None
        if swap_p is not None or any(site.startswith("swap.") for _, _, site in self.g.loc.plan):
            self.transport = Transport(program, self.g.loc, kwargs.get("seed", 0), swap_p, broadcast)
        self.payload = ["mem"] * w
        self.routes = {}
        self.recovery_paths = {}
        self.taps = {}
        for s in range(w):
            self.routes[s] = []
            for path, op in (("H", H), ("T", T), ("CS.a", CS), ("CS.b", CS)):
                enter, _, leave = STATIONS[op]
                if path in self.paths and enter <= s <= leave:
                    self.routes[s].append((path, self.paths[path], op))
            # Always recover memory first. Branches have already been
            # discarded at their exit switch, but can still have faults there.
            self.recovery_paths[s] = [("mem", 0, MR)] + [
                route for route in self.routes[s] if s < STATIONS[route[2]][2]
            ]

    def _pulse(self, op, s, issue, second=False):
        source = issue - second
        if source < 0:
            return False
        value = self.lines[op, s + second][source]
        expected = self.codes[source] == op
        self.g.stats["switch_changes"] += value != expected
        if self.trace:
            self.taps.setdefault(issue, []).append(dict(line=NAMES[op], source=source,
                                                        active=bool(value), expected=expected))
        return bool(value)

    def _travellers(self, q, s):
        """Memory and every auxiliary register, including both switch flanks."""
        yield q
        for _, offset, _ in self.routes[s]:
            yield offset + q

    def _move(self, q, s, issue):
        g = self.g
        if issue < self.w and s == 0:
            g.prepare(q)
        g.move(q)
        for path, offset, op in self.routes[s]:
            reg = offset + q
            if s == STATIONS[op][0]:
                g.prepare(reg)
            g.move(reg)

    def _switches(self, q, s, issue):
        """Route the actual registers, independently of the debug labels."""
        g = self.g
        for path, offset, op in self.routes[s]:
            enter, _, leave = STATIONS[op]
            if s not in (enter, leave):
                continue
            on = self._pulse(op, s, issue, path == "CS.b")
            site = ("enter." if s == enter else "exit.") + path
            g.switch(q, offset + q, on, site)
            if on:
                if self.payload[q] == "mem":
                    self.payload[q] = path
                elif self.payload[q] == path:
                    self.payload[q] = "mem"
        lost = False
        for path, offset, op in self.routes[s]:
            if s == STATIONS[op][2]:
                if self.payload[q] == path:
                    g.stats["lost_blocks"] += 1
                    self.payload[q] = "mem"
                    lost = True
                g.discard(offset + q)
        return lost

    def _operate(self, t):
        """All hardwired gates fire even if the path contains only padding."""
        g, n = self.g, self.program.ticks
        issue = t - STATIONS[MR][1]
        read = None
        if 0 <= issue < n:
            g.prepare(self.meter, 1)
            on = self._pulse(MR, 1, issue)
            g.switch(issue % self.w, self.meter, on, "mr")
            self.measured[issue] = g.measure(self.meter)
            if on:
                read = self.measured[issue]
        for op, name, gate in ((H, "H", g.h), (T, "T", g.t)):
            issue = t - STATIONS[op][1]
            if name in self.paths and 0 <= issue < n:
                gate(self.paths[name] + issue % self.w)
        # ADV. Slot b is one station behind at the same physical tick.
        issue = t - STATIONS[CS][1]
        if -1 <= issue < n:
            a = self.paths["CS.a"] + issue % self.w if issue >= 0 else self.edge
            b = self.paths["CS.b"] + (issue+1) % self.w if issue+1 < n else self.edge
            if self.edge in (a, b):
                g.prepare(self.edge)
            g.cs(a, b)
            if self.edge in (a, b):
                g.discard(self.edge)
        return read

    def _recover(self, t, q, s, issue, read, lost, inputs):
        g = self.g
        if not self.trace:
            for _, offset, _ in self.recovery_paths[s]:
                g.recover(offset + q)
            return

        # A fault can first occur inside recovery. Capture each live block
        # in execution order. Sparse mode omits unaffected spare branches.
        path = self.payload[q]
        parallel = {}
        for branch, offset, op in self.recovery_paths[s]:
            reg = offset + q
            name = g.names[reg]
            before = g.frame(reg)
            correction, checks = g.recover(reg, trace=True)
            after = g.frame(reg)
            own_faults = g.loc.log.get((t, name), [])
            if not self.full and branch != path and not (own_faults or any(before) or any(after)):
                continue
            active = s == STATIONS[op][1] - (branch == "CS.b")
            if op == MR:
                active = active and read is not None
            residual = g.residual(reg)
            stabilizer = (residual == "I" and any(after) and
                          not any(g.code.recover(plane) for plane in after))
            event = dict(tick=t, station=s, issue=issue, path=branch,
                         op=NAMES[op] if active else "I", register=name,
                         before=_masks(before), correction=_masks(correction),
                         after=_masks(after), checks=checks, residual=residual,
                         stabilizer=stabilizer, recovery=g.last_recovery,
                         injections=g.injections.get(reg, []), faults=own_faults)
            if branch == path:
                visit = event
                visit["bloch"] = g.bloch(reg)
            else:
                parallel[name] = event

        source = issue - (path == "CS.b")
        label = "Initialize" if source < self.w else self.program.labels.get(source, "Idle")
        # Keep one authoritative station-wide list, including outputs that
        # are measured or discarded before recovery. At the two boundaries
        # of the CS stream the spare register pairs with the only live arm.
        names = [g.names[i] for i in self._travellers(q, s)]
        if self.full:
            visit["inputs"] = inputs
        if s == STATIONS[MR][1]:
            names.append(g.names[self.meter])
        if (issue, s) in ((0, STATIONS[CS][1]-1), (self.program.ticks-1, STATIONS[CS][1])):
            names.append(g.names[self.edge])
            if self.full:
                visit["edge"] = dict(register=g.names[self.edge],
                                     injections=g.injections[self.edge])
        faults = [f for name in names for f in g.loc.log.get((t, name), ())]
        if self.transport:
            swaps = [f for name in names for f in self.transport.log.pop((t, name), ())]
            if swaps:
                visit["swaps"] = swaps
        switches = self.taps.get(issue, [])
        if s == 0 and self.codes[issue] != self.program.codes[issue]:
            faults.append(f"Control {NAMES[self.program.codes[issue]]} → {NAMES[self.codes[issue]]}")
        for tap in switches:
            if tap["active"] != tap["expected"]:
                faults.append(f"{tap['line']} switch {'on' if tap['active'] else 'off'}")
        visit.update(source=label, result=read if visit["op"] == "MR" else None,
                     faults=faults, lost=lost, switches=switches,
                     meter=g.last_measurement if s == STATIONS[MR][1] else None)
        if parallel:
            visit["parallel"] = parallel
        self.tracks[q].append(visit)

    def execute(self, codes):
        self.codes = codes
        self.lines = _routing(codes, self.program.extension, self.g.loc, self.routing)
        # A cold-start slot begins at its first issue. Drain the final full
        # lap, including all recovery stations after the operation bank.
        elapsed = len(codes) + self.w - 1
        for t in range(elapsed):
            self.g.loc.tick = t
            self.g.injections.clear()
            self.taps.clear()
            live = [(slot_at(s, t, self.w), s, t-s)
                    for s in range(max(0, t-len(codes)+1), min(self.w, t+1))]
            if self.transport:
                self.transport.sample(t, live)
            lost = {}
            inputs = {} if self.full else None
            for q, s, issue in live:
                if self.full:
                    # Snapshot before fresh preparation or transport. The
                    # later "before" field is already downstream of gates.
                    inputs[q] = {self.g.names[i]: _masks(self.g.frame(i))
                                 for i in self._travellers(q, s)}
                self._move(q, s, issue)
                lost[q] = self._switches(q, s, issue)
            read = self._operate(t)
            for q, s, issue in live:
                self._recover(t, q, s, issue, read, lost[q], inputs[q] if self.full else None)
        return elapsed


def run(circuit: Circuit | Program, *, seed=0, levels=1, p=0., physical_p=0., logic_p=None, swap_p=None,
        broadcast=False,
        faults=(), trace=False, full=False, max_terms=262144, control_flips=(), extension_flips=(),
        readout_flips=(), max_visits=2_000_000) -> SystemRun:
    """Execute one trajectory. p is the external bit-flip rate on the pins.

    A numeric swap_p samples all compiled SWAPs carrying live qubits,
    replacing both original transport draws. None retains the original
    two draws per travelling qubit at physical_p.
    broadcast=True uses direct classical wires inside the physical gadgets.
    All quantum interactions and logical ring delays remain unchanged.

    full=True implies tracing and retains each travelling register's input
    frame before transport, every spare-path recovery, protected interface
    and switch-control signal, and the net physical and decoder flips
    inside each protected Boolean layer.
    """
    program = compile_circuit(circuit) if isinstance(circuit, Circuit) else circuit
    if max_visits is not None and program.width * program.ticks > max_visits:
        raise ValueError(f"system needs {program.width * program.ticks} station visits "
                         f"(limit {max_visits}, raise max_visits)")
    ring = Ring(program, levels=levels, seed=seed, physical_p=physical_p, logic_p=logic_p,
                faults=faults, trace=trace, full=full, max_terms=max_terms, swap_p=swap_p,
                broadcast=broadcast)
    loc = ring.g.loc
    if full:
        loc.protection = []
    signals = _Signals(loc, program.ticks) if full else None
    protect = signals.protect if full else loc.protect
    inbound = encoded_control((op & 3 for op in program.codes), protect,
                              p=p, seed=f"input:{seed}", flips=control_flips)
    codes = bytes(inbound.decoded)
    extension = None
    if program.extension:
        extension = encoded_extra_control((op >> 2 for op in program.codes), protect,
                                          p=p, seed=f"extra:{seed}", pulses=inbound.pulses,
                                          flips=extension_flips)
        codes = bytes(T if high else low for low, high in zip(codes, extension.decoded))
    elif extension_flips:
        raise ValueError("T wires absent on this device")
    elapsed = ring.execute(codes)
    outbound = encoded_readout(ring.measured, protect, p=p, seed=f"output:{seed}",
                               pulses=inbound.pulses, flips=readout_flips)
    state = ring.g.finish(program.width)
    return SystemRun(program, state, inbound, extension, outbound, codes, elapsed,
                     loc.stats, ring.tracks, loc.layers, ring.routing,
                     signals.streams() if full else None,
                     signals.protection() if full else None)
