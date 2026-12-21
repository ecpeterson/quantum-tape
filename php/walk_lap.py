"""Physical lap assembler and signed measurement interface for the factory.

One template is reused every time the corresponding action fires. The
actual gate alphabet contains RT (one local preparation of T|+>). The
Clifford shadow uses RX at that address. See walk_factory for the exact
phase calculation that accompanies it.
"""
import json
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

import stim

from .walk_circuit import logical_sites, step
from .walk_drive import Drive
from .walk_inject import injection, parked
from .walk_program import DATA, DOCK, PAIRS, SLOTS, split_action, start_slots, windows
from .walk_route import block as route_block
from .walk_source import source
from .walk_tile import tile


@dataclass
class Code:
    action: str
    circuit: stim.Circuit
    signs: dict
    counts: dict
    schedule: list
    exact: str
    peak: int
    output: frozenset

    def bits(self, record):
        if len(record) != self.circuit.num_measurements:
            raise ValueError("bad lap record length")
        return {key: sum(record[i] for i in terms) % 2 for key, terms in self.signs.items()}


def name(action, launch=False, wait_for=""):
    return action + ("+Y" if launch else "") + ("_OUT" if wait_for == "CHECK" else "")


@lru_cache(maxsize=8)
def _memory(d, i):
    pitch = 2*d+2
    return [step(d, t, offset=i*pitch, circumference=SLOTS*pitch).observable
            for t in range(SLOTS*pitch)]


@lru_cache(maxsize=4)
def _dock_memory(d):
    """Reports of D4's first d memory rounds, displaced by a parallel S."""
    pitch = 2*d+2
    return frozenset((t, q) for t in range(d)
                     for q in step(d, t, offset=4*pitch, circumference=SLOTS*pitch).measure)


@lru_cache(maxsize=48)
def compile_lap(d, action, launch=False, wait_for=""):
    """Expand site masks on a fixed cylinder. Absolute physical IDs repeat."""
    if launch and action not in ("WAIT", "T"):
        raise ValueError("need a free dock on the last pitch")
    drive = Drive(d, SLOTS, live=start_slots(action, wait_for))
    pitch, width, ids = drive.pitch, drive.width, drive.ids
    lines, schedule, source_record = [], [], []
    counts = Counter()
    records = {}
    inputs = drive.live
    n = peak = 0
    # A plain memory lap also works beyond the available Y-source distances.
    station = source(d) if launch else None
    source_live = set()

    def emit(op, targets):
        if targets:
            lines.append(op + ' ' + ' '.join(map(str, targets)))
            counts[op] += len(targets)//(2 if op in ("CX", "CZ") else 1)

    def basis(op, sites):
        nonlocal n
        for b in "XZT":
            locs = sorted(q for q, value in sites.items() if value == b)
            emit(op + ("" if b == "Z" else b), [ids[q] for q in locs])
            if op == "M":
                for q in locs:
                    records[frame.t, q] = n
                    n += 1

    for window in windows(d, action):
        for frame in drive.run(window):
            frame.check(width, drive.height)
            if frame.load and frame.load != drive.data(DOCK, frame.t):
                raise ValueError("source handoff misses the dock")
            a = frame.step
            for k in range(6):
                lines.append("TICK")
                if k == 0:
                    basis("R", a.reset)
                elif k == 5:
                    basis("M", a.measure)
                else:
                    emit("CX", [ids[q] for pair in a.cx[k-1] for q in pair])
                if launch and frame.t >= width-pitch:
                    # The source is *stationary* in the lab frame.
                    layer = station.layers[6*(frame.t-width+pitch)+k]
                    for op, *local in layer:
                        qs = [(x+DOCK*pitch, y) for x, y in local]
                        if not frame.active.isdisjoint(qs):
                            raise ValueError("station hit a moving slot")
                        emit(op, [ids[q] for q in qs])
                        if op == 'R':
                            source_live.update(qs)
                        if op == "M":
                            source_record.append(n)
                            n += 1
                            source_live.difference_update(qs)
                if not frame.active.isdisjoint(source_live):
                    raise ValueError("walk hit stored source data")
                peak = max(peak, len(frame.active)+len(source_live))
            schedule.append(frame.roles)
    if launch and source_live != drive.data(DOCK):
        raise ValueError("bad Y handoff geometry")
    if drive.t != width or (counts['RT'] != int(action == 'T')):
        raise ValueError("bad lap length or T source count")
    signs = {}
    if launch:
        signs['source'] = [source_record[j] for j in station.sign]
    # Each idle step transports both logical representatives. The two
    # byproduct masks are opposite to the basis of the sign being tracked.
    skip = {}
    dock, route = split_action(action)
    if route:
        macro = route_block(d, width, route)
        # S replaces the opening D4 walk. Its three byproducts stay
        # separate so the controller can apply them before the permutation.
        displaced = _dock_memory(d) if dock == "S" else ()
        for key, terms in macro.byproducts.items():
            signs[key.lower()] = [records[macro.measurements[j]] for j in terms
                                  if macro.measurements[j] not in displaced]
        skip = dict.fromkeys(DATA, macro.rounds)
    if action in PAIRS:
        left = int(action[-1])
        block = tile(d, action[:-1], before=0, after=0, offset=left*pitch, circumference=width)
        for key, terms in {**block.byproducts, **block.records}.items():
            signs[key] = [records[block.measurements[j]] for j in terms]
        skip = {left: 3*d, left+1: 3*d}
    if action == "T" or dock == "S":
        args = dict(offset=4*pitch, circumference=width)
        _, m = parked(d, **args) if action == "T" else injection(d, raw=False, **args)
        for key in ("a", "b", "x"):
            signs[key] = [records[m['measurements'][j]] for j in m[key]]
        if not route:
            skip[4] = 2*d+1 if action == "T" else d
    for i in DATA:
        if i not in inputs and action != "INIT":
            continue
        end = width if i in drive.live else d
        for label, b in (("x", "Z"), ("z", "X")):
            signs.setdefault(label+str(i), []).extend(
                records[t, q] for t in range(skip.get(i, 0), end)
                for q in _memory(d, i)[t][b])
        if (action == "CHECK" and i) or action == "REJECT":
            # Compare the raw transversal X readout to the transported frame.
            for b in ("X", "Z"):
                support = logical_sites(d, b, d, offset=i*pitch, circumference=width)
                signs["read"+b+str(i)] = [records[d-1, q] for q in sorted(support)]

    exact = '\n'.join(lines) + '\n'
    shadow = stim.Circuit(exact.replace("RT ", "RX "))
    if n != shadow.num_measurements:
        raise ValueError("wrong measurement order")
    return Code(action, shadow, signs, dict(counts), schedule, exact, peak, drive.physical | source_live)


def write_rom(path, d):
    """Write every native action, including both adaptive branches.

    Each TICK starts a parallel layer. RT is the only non-Stim instruction.
    This file is a diagnostic expansion of the moving masks.
    """
    import gzip
    keys = [('INIT', False, ''), ('WAIT', False, ''), ('WAIT', True, ''),
            ('WAIT', False, 'CHECK'), ('T', True, ''), ('T', False, ''),
            ('S', False, ''), ('DUMP', False, ''), ('CHECK', False, ''),
            ('ACCEPT', False, ''), ('REJECT', False, '')]
    keys += [(action, False, '') for action in PAIRS]
    with gzip.open(path, 'wt') as f:
        for key in keys:
            code = compile_lap(d, *key)
            print(json.dumps(dict(name=name(*key), distance=d,
                                  gates=code.exact, parities=code.signs)), file=f)
