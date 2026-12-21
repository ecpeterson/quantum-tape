"""Streaming detector audit of a recorded moving factory job.

Feed audit() a walk_factory.run(..., save_records=True) shot. Physical
measurement bits are the sole source of signs. Neither the Pauli frame,
the shadow simulator nor the distillation syndrome reports enter the
calculation. The audit checks deterministic local parities. A logical
seed error or an undetected error chain can leave every parity satisfied.
"""
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from .walk_circuit import checks, data_sites, step
from .walk_inject import injection, parked
from .walk_lap import _dock_memory, compile_lap
from .walk_program import DATA, DOCK, PAIRS, SLOTS, split_action, start_slots
from .walk_route import block
from .walk_source import source
from .walk_tile import tile


def _record_order(code, d, launch):
    """Index physical records from the actual gate stream, including the
    stationary M gates interspersed with moving measurements.
    """
    p = 2*d+2
    width = SLOTS*p
    moving, fixed, cuts = {}, [], [0]
    ticks, count = 0, 0
    for line in code.exact.splitlines():
        if line == 'TICK':
            if ticks and ticks % 6 == 0:
                cuts.append(count)
            ticks += 1
        elif line.startswith(('M ', 'MX ')):
            for wire in map(int, line.split()[1:]):
                y, col = divmod(wire, width//2)
                x = 2*col + y%2
                t = (ticks-1)//6
                if launch and t >= width-p and DOCK*p <= x < (DOCK+1)*p:
                    fixed.append((ticks-6*(width-p)-1, (x-DOCK*p, y), count))
                else:
                    key = (t, (x, y))
                    if ticks % 6 or key in moving:
                        raise ValueError("unexpected physical measurement")
                    moving[key] = count
                count += 1
    cuts.append(count)
    if ticks != 6*width or count != code.circuit.num_measurements:
        raise ValueError("gate and record clocks disagree")
    return moving, fixed, cuts


@lru_cache(maxsize=24)
def _memory(d, slot):
    """Repeated memory steps with the lap origin at time zero."""
    p = 2*d+2
    width = SLOTS*p
    return tuple(step(d, t, offset=slot*p, circumference=width) for t in range(width))


@dataclass
class _Round:
    start: int
    stop: int
    oldest: int
    terms: np.ndarray
    expected: np.ndarray
    labels: list


@dataclass
class _Plan:
    incoming: tuple
    outgoing: tuple
    rounds: list
    kinds: Counter


def _pack(cuts, incoming, outgoing, rows):
    """Schedule the lap interfaces and compute a bounded retention window.

    The leading rows of round zero consume the preceding lap's surviving
    checks. The trailing rows of the last round construct new check bits.
    Only these bits cross the lap boundary.
    """
    def ports(signs, kind):
        return [((kind, "X" if (x+y)%4 else "Z", (x, y)), signs[x, y], 0)
                for x, y in sorted(signs)]

    rows[0][:0] = ports(incoming, "interface")
    rows[-1].extend(ports(outgoing, "carry"))
    rounds = []
    oldest = cuts[-1]
    counts = Counter()
    for t in reversed(range(len(rows))):
        group = rows[t]
        oldest = min(oldest, cuts[t], *(j for _, indices, _ in group for j in indices))
        span = cuts[t+1]-oldest
        width = max((len(ms) for _, ms, _ in group), default=1)
        # One final zero in the local register file pads shorter XORs.
        terms = np.full((len(group), width), span, dtype=np.int32)
        expected = np.zeros(len(group), dtype=np.uint8)
        labels = []
        for i, (label, indices, bit) in enumerate(group):
            for k, j in enumerate(indices):
                if not oldest <= j < cuts[t+1]:
                    raise ValueError("detector uses a future measurement")
                terms[i, k] = j-oldest
            expected[i] = bit
            if label[0] != "carry":
                counts[label[0]] += 1
                labels.append(label)
        rounds.append(_Round(cuts[t], cuts[t+1], oldest, terms, expected, labels))
    return _Plan(tuple(sorted(incoming)), tuple(sorted(outgoing)), rounds[::-1], counts)


@lru_cache(maxsize=48)
def _plan(d, action, launch, wait_for):
    """Stitch signed subcircuits to memory using their two check interfaces."""
    p = 2*d+2
    width = SLOTS*p
    code = compile_lap(d, action, launch, wait_for)
    records, fixed, cuts = _record_order(code, d, launch)
    rows = [[] for _ in range(width)]
    incoming, outgoing = {}, {}
    # (first memory round, signs supplied by an earlier part of this lap)
    starts = {i: (0, {}) for i in start_slots(action, wait_for)}
    if action == "INIT":
        starts = {i: (0, {}) for i in DATA}
    dock, route = split_action(action)

    def attach(c, measurements, entry, exit, replace=None):
        # A simultaneous S owns the first window on D4. Its outgoing
        # checks replace that window's D4 expansions in the next window.
        displaced = _dock_memory(d) if replace is not None else ()
        lookup = [None if key in displaced else records.pop(key) for key in measurements]
        n = 0
        for op in c:
            n += op.num_measurements
            if op.name == "DETECTOR":
                x, y, r, b = map(int, op.gate_args_copy())
                ids = [n+q.value for q in op.targets_copy()]
                # Terminal measurements of retired slots share the final
                # physical layer of the surgery window.
                t = max(measurements[j][0] for j in ids)
                terms = [lookup[j] for j in ids if lookup[j] is not None]
                if replace and r == d and (x, y) in replace:
                    # Match by port, even when the old expansion was
                    # empty. A retiring bridge can add terms to that port.
                    terms.extend(replace.pop((x, y)))
                    t = d
                elif len(terms) != len(ids):
                    if terms:
                        raise ValueError("unexpected detector across parallel S")
                    continue  # D4 memory detector replaced entirely by S.
                rows[t].append((("surgery", "X" if b else "Z", (x, y)), terms, 0))
        if n != len(lookup):
            raise ValueError("subcircuit measurement count mismatch")
        if replace:
            raise ValueError("unused D4 check after parallel S")
        incoming.update({q: [lookup[j] for j in ms] for q, ms in entry.items()
                         if q not in incoming})
        return {q: [lookup[j] for j in ms] for q, ms in exit.items()}

    dock_split = None
    if action == "T" or dock == "S":
        args = dict(offset=4*p, circumference=width)
        c, m = parked(d, **args) if action == "T" else injection(d, raw=False, **args)
        dock_split = attach(c, m["measurements"], m["incoming"], m["outgoing"])
        starts[4] = (2*d+1 if action == "T" else d, dock_split)
    if route:
        z = block(d, width, route)
        split = attach(z.circuit, z.measurements, z.incoming, z.outgoing, dock_split)
        starts = dict.fromkeys(DATA, (z.rounds, split))
    if action in PAIRS:
        a = int(action[-1])
        z = tile(d, action[:-1], before=0, after=0, offset=a*p, circumference=width)
        split = attach(z.circuit, z.measurements, z.incoming, z.outgoing)
        starts[a] = starts[a+1] = (z.rounds, split)
    if dock == "DUMP":
        starts[DOCK] = (0, {})

    for i, (begin, old) in starts.items():
        retire = (dock == "DUMP" and i == DOCK or
                  action == "CHECK" and i != 0 or action == "REJECT")
        end = d if retire else width
        for t in range(begin, end):
            g = _memory(d, i)[t]
            m = {q: records.pop((t, q)) for q in g.measure}
            for q, support in g.contract.items():
                current = [m[v] for v in support]
                # Slot pitch and circumference are multiples of four.
                basis = "X" if (sum(q)-t-t%2) % 4 else "Z"
                if not t and action != "INIT":
                    incoming[q] = current
                elif t:
                    rows[t].append((("memory", basis, q), old[q]+current, 0))
                elif basis == "X":
                    rows[t].append((("init", basis, q), current, 0))
            old = {q: [m[v] for v in support] for q, support in g.expand.items()}
        if retire:
            # X readout only checks X stabilizers. Its logical sign may
            # legitimately depend on the raw injected states.
            opts = dict(offset=i*p, circumference=width)
            read = {q: records.pop((end-1, q)) for q in data_sites(d, end, **opts)}
            for q, (basis, support) in checks(d, end, **opts).items():
                if basis == "X":
                    rows[end-1].append((("retire", "X", q), old[q]+[read[v] for v in support], 0))
        else:
            outgoing.update(old)
    if records:
        raise ValueError("unassigned moving measurement")
    if launch:
        station = source(d)
        expected = [(k, q) for k, layer in enumerate(station.layers)
                    for op, q, *_ in layer if op == 'M']
        if [(k, q) for k, q, _ in fixed] != expected:
            raise ValueError("misaligned Y source")
        for bit, ms in station.detectors:
            k, (x, y), _ = fixed[max(ms)]
            label = ("source", "mixed", (DOCK*p+x, y))
            rows[width-p+k//6].append((label, [fixed[j][2] for j in ms], bit))
        for (x, y), ms in station.checks.items():
            outgoing[x+DOCK*p, y] = [fixed[j][2] for j in ms]
    return _pack(cuts, incoming, outgoing, rows)


class SyndromeStream:
    """Consume one six-layer round at a time, without retaining old events.

    The live state consists of a slice of previous readouts and the signs
    of the previous lap's surviving checks until the first contraction.
    Compilation tables do not depend on measurement values. peak_bits
    counts input and carried check bits, excluding work space and tables.
    """
    def __init__(self, d):
        self.d = d
        self.previous = ()
        self.carry = self.tail = np.empty(0, dtype=np.uint8)
        self.plan = None
        self.lap = self.t = self.count = self.peak = 0
        self.kinds = Counter()

    def begin(self, action, launch=False, wait_for=""):
        """Accept one command. Return the expected record count per round."""
        if self.plan is not None:
            raise ValueError("previous lap is incomplete")
        plan = _plan(self.d, action, launch, wait_for)
        if self.previous != plan.incoming:
            raise ValueError("broken check interface at lap " + str(self.lap+1))
        self.plan = plan
        self.lap += 1
        self.t = 0
        return tuple(group.stop-group.start for group in plan.rounds)

    def push(self, bits):
        """Return newly available events. Input order follows physical M and MX."""
        if self.plan is None:
            raise ValueError("expected a lap command")
        group = self.plan.rounds[self.t]
        bits = np.asarray(bits)
        if bits.shape != (group.stop-group.start,) or not np.all((bits == 0) | (bits == 1)):
            raise ValueError("expected one round of readout bits")
        buf = np.empty(group.stop-group.oldest+1, dtype=np.uint8)
        buf[:len(self.tail)] = self.tail
        buf[len(self.tail):-1] = bits
        buf[-1] = 0
        self.peak = max(self.peak, len(buf)-1 + (len(self.carry) if not self.t else 0))
        result = np.bitwise_xor.reduce(buf[group.terms], axis=1) ^ group.expected
        if not self.t:
            result[:len(self.carry)] ^= self.carry
            self.carry = np.empty(0, dtype=np.uint8)
        events = []
        for j in np.flatnonzero(result[:len(group.labels)]):
            kind, basis, site = group.labels[j]
            events.append(dict(lap=self.lap, round=self.t, kind=kind, basis=basis, site=list(site)))
        self.count += len(bits)
        self.t += 1
        if self.t < len(self.plan.rounds):
            self.tail = buf[self.plan.rounds[self.t].oldest-group.oldest:-1].copy()
        else:
            self.carry = result[len(group.labels):].copy()
            self.tail = np.empty(0, dtype=np.uint8)
            self.previous = self.plan.outgoing
            self.kinds.update(self.plan.kinds)
            self.plan = None
        return events

    def summary(self):
        if self.plan is not None:
            raise ValueError("lap is incomplete")
        return dict(laps=self.lap, measurements=self.count, detectors=sum(self.kinds.values()),
                    interfaces=self.kinds["interface"], kinds=dict(self.kinds),
                    peak_bits=self.peak, final_checks=len(self.carry))


def audit(shot):
    """Replay the local syndrome as the physical records arrive.

    Round numbers are zero based within a lap. A source event gives the
    site of its final readout. Other events give the check center. The
    final unmeasured output has no artificial closing probe.
    """
    meter = SyndromeStream(shot["d"])
    events = []
    for lap, info in enumerate(shot["trace"], 1):
        if info["lap"] != lap:
            raise ValueError("out of order lap at detector interface")
        counts = meter.begin(info["op"], info["source"], info["wait_for"])
        if "packed" not in info:
            raise ValueError("audit needs run(..., save_records=True)")
        packed = np.frombuffer(bytes.fromhex(info["packed"]), dtype=np.uint8)
        n = sum(counts)
        if len(packed) != (n+7)//8 or info["records"] != n:
            raise ValueError("bad packed record size")
        start = 0
        for size in counts:
            stop = start+size
            chunk = packed[start//8:(stop+7)//8]
            offset = start % 8
            events.extend(meter.push(np.unpackbits(chunk, bitorder="little")[offset:offset+size]))
            start = stop
    if meter.count != shot["measurements"]:
        raise ValueError("incomplete shot")
    return dict(meter.summary(), events=events)
