"""Route slots onto a periodic strip and lower parallel operations onto fixed sites.

Coordinates count half a data pitch. A physical site can be reset and reused
by *different* logical qubits, including across the periodic seam. All TICKs
and all measurement-record references in the combined circuit are global.
"""
from dataclasses import dataclass
from functools import cached_property

import stim

from .walk_circuit import append_gate, walking_memory
from .walk_head import parity_head


@dataclass(frozen=True)
class Ring:
    distance: int = 5
    slots: int = 4
    basis: str = "Z"
    command: str = "FLY"
    # The station straddles hardware bays 1 and 2. Pulse after this many pitches.
    arrival: int = 1
    laps: int = 1

    def __post_init__(self):
        if self.distance < 3 or self.distance % 2 != 1:
            raise ValueError("distance must be odd and at least 3")
        if self.slots < 3 or self.laps < 1:
            raise ValueError("need at least three slots and one lap")
        if self.command not in ("I", "ZZ", "FLY") or self.basis not in ("X", "Z"):
            raise ValueError("choose command I/ZZ/FLY and basis X/Z")
        if not 0 <= self.arrival <= self.slots * self.laps - int(self.command == "FLY"):
            raise ValueError("arrival outside the run")

    @property
    def pitch(self):
        return 2 * (self.distance + 1)

    @property
    def width(self):
        return self.slots * self.pitch

    @property
    def steps(self):
        return self.width * self.laps

    @property
    def before(self):
        return self.arrival * self.pitch

    @property
    def hold(self):
        return self.distance if self.command == "ZZ" else 0

    @property
    def operands(self):
        return tuple((i - self.arrival) % self.slots for i in (1, 2)) if self.command != "I" else ()

    @property
    def groups(self):
        # Each group's circuit starts at zero. Translate to the actual bay at
        # assembly, including a pair which straddles the physical origin.
        if self.operands:
            yield self.operands, "pair"
        for i in range(self.slots):
            if i not in self.operands:
                yield (i,), "single"

    @property
    def head_args(self):
        moving = self.command == "FLY"
        return dict(before=self.before, after=self.steps - self.before - (self.distance if moving else 0),
                    moving=moving, circumference=self.width)

    @cached_property
    def components(self):
        wait = (self.before, self.hold) if self.hold else None
        parts = {"single": walking_memory(self.distance, self.steps, self.basis,
                                          pause=wait, circumference=self.width)}
        if self.operands:
            parts["pair"] = parity_head(self.distance, self.basis, **self.head_args)
        return parts

    def compile(self):
        """Assemble and validate the entire hardware schedule, returning a Stim circuit."""
        streams = {name: _layers(c) for name, c in self.components.items()}
        depth = 2 + 6 * (self.steps + self.hold)
        if any(len(ls) != depth for ls in streams.values()):
            raise ValueError("component clocks disagree")
        by_xy = {}
        lanes = []
        output = stim.Circuit()
        obs = 0
        for slots, name in self.groups:
            dx = slots[0] * self.pitch
            component = self.components[name]
            sites = {}
            for q, (x, y) in component.get_final_qubit_coordinates().items():
                xy = int(x + dx) % self.width, int(y)
                if xy not in by_xy:
                    by_xy[xy] = len(by_xy)
                    append_gate(output, "QUBIT_COORDS", [by_xy[xy]], xy)
                sites[q] = by_xy[xy]
            lanes.append((streams[name], dx, sites, [], obs))
            obs += component.num_observables
        # A held qubit is owned until measured. Two layers may use disjoint
        # gates yet still conflict if one slot resets another slot's idle data.
        owner = {}
        num_m = 0
        for t in range(depth):
            if t:
                append_gate(output, "TICK")
            used = set()
            for lane, (layers, dx, sites, records, obs) in enumerate(lanes):
                for op in layers[t]:
                    key = op.name
                    if key in ("DETECTOR", "OBSERVABLE_INCLUDE"):
                        args = op.gate_args_copy()
                        if key == "DETECTOR":
                            args[0] = (args[0] + dx) % self.width
                        else:
                            args[0] += obs
                        refs = [records[r.value] - num_m for r in op.targets_copy()]
                        append_gate(output, key, refs, args)
                        continue
                    qs = [sites[q.value] for q in op.targets_copy()]
                    for q in qs:
                        if q in used:
                            raise ValueError(f"site {q} addressed twice at layer {t}")
                        used.add(q)
                        if key in ("R", "RX"):
                            if q in owner:
                                raise ValueError(f"reset of live site {q} at layer {t}")
                            owner[q] = lane
                        elif owner.get(q) != lane:
                            raise ValueError(f"unowned site {q} at layer {t}")
                        if key in ("M", "MX"):
                            del owner[q]
                            records.append(num_m)
                            num_m += 1
                    append_gate(output, key, qs)
        if owner:
            raise ValueError("unmeasured sites at end of run")
        return output


def _layers(circuit):
    layers = [[]]
    for op in circuit.flattened():
        if op.name == "TICK":
            layers.append([])
        elif op.name != "QUBIT_COORDS":
            if op.name not in ("CX", "R", "RX", "M", "MX", "DETECTOR", "OBSERVABLE_INCLUDE"):
                raise ValueError(f"unexpected instruction {op.name}")
            layers[-1].append(op)
    return layers
