"""A finite-state controller for the sliding memory and flying ZZ head.

Assumptions: noiseless synchronized classical registers, initialized with a
spatial pattern. One reliable command bit reaches five entrance columns
either by broadcast or by the local delay lines below. Only a correctly
timed pulse (when a gap arrives) starts surgery. The pulse travels with
that gap. Static exit contacts end it d-1 steps downstream, so the local
cells need no round counter.

This synthesizes the repeating six-layer quantum drive. Initial preparation,
final destructive readout, tracking detector records and offline decoding
belong to the experiment around it. No Stim dependency or program-length
schedule is used inside the controller.
"""

from collections import defaultdict
from dataclasses import dataclass

from .walk_circuit import data_sites, step


# A port addresses its own site and optionally a diagonal neighbor. Each CX
# is driven once at its control. The target is implicit in the direction.
Port = tuple[int, str, int, int]


@dataclass(frozen=True)
class _Drive:
    separate: tuple[Port, ...]
    joined: tuple[Port, ...]
    prepare: bool
    retire: bool


@dataclass(frozen=True)
class _Label:
    """A fixed-size packet handed to the next diagonal neighbor."""
    lane: int | None
    now: _Drive
    next: _Drive
    dy: int = 1
    active: bool = False


def _ports(*parts):
    table = defaultdict(list)
    for part in parts:
        for q, b in part.reset.items():
            table[q].append((0, "RX" if b == "X" else "R", 0, 0))
        for layer, pairs in enumerate(part.cx, 1):
            for (x, y), (u, v) in pairs:
                table[x, y].append((layer, "CX", u-x, v-y))
        for q, b in part.measure.items():
            table[q].append((5, "MX" if b == "X" else "M", 0, 0))
    return table


def _templates(d):
    """Compare two copies of the MBG patch with a single wider patch.

    Emit one repeating period of the labels, including the five columns
    straddling the gap. The same physical label must know how to drive both
    the southeast and the northeast steps.
    """
    pitch = 2*d + 2
    gap = pitch - 1
    phases = []

    def bridge(k):
        sites = data_sites(d, k, width=2*d+1)
        return sites - data_sites(d, k) - data_sites(d, k, offset=pitch)

    for k in (0, 1):
        separate = _ports(step(d, k), step(d, k, offset=pitch))
        joined = _ports(step(d, k, width=2*d+1))
        opening, closing = bridge(k), bridge(k+1)
        for q in separate.keys() | joined.keys() | opening | closing:
            if abs(q[0] - k - gap) > 2 and separate[q] != joined[q]:
                raise ValueError("The seam affects a site outside the head")
        phases.append((separate, joined, opening, closing))

    for x in range(2, 2 + pitch):
        lane = x-gap if abs(x-gap) <= 2 else None
        for y in range(x % 2, 2*d+1, 2):
            drives = []
            for k, (separate, joined, opening, closing) in enumerate(phases):
                q = x + k, y + k
                drives.append(_Drive(tuple(separate[q]), tuple(joined[q]), q in opening, q in closing))
            yield (x % pitch, y), _Label(lane, *drives)


class Fanout:
    """A pipelined tree from one pin to the five-column entrance.

    One register per node, one tick per edge. Edges are diagonal nearest
    neighbors or on-site. A vertical zigzag spine taps each row. An out-
    and-back delay on the left uses two adjacent rows, so at any physical
    site only two such paths can overlap, each at most twice. Each tap
    also has at most three two-edge paths to its local contacts.
    """
    def __init__(self, distance):
        gap = 2*(2*distance + 2) - 1
        self.lead = 2*distance + 2
        self.sites = [(gap - 1, 0)]  # node zero is the sole input pin
        self.parents = [None]
        self.contacts = {}

        def link(src, dx=0, dy=0):
            x, y = self.sites[src]
            self.sites.append((x + dx, y + dy))
            self.parents.append(src)
            return len(self.sites) - 1

        spine = 0
        # A gap can meet the entrance only on a southeast step. Its labels
        # then occupy y=0..2d, with no label on the spare row below.
        for y in range(2*distance + 1):
            if y:
                spine = link(spine, 1 if y % 2 else -1, 1)
            # y spine edges + (2d - y) delay edges + 2 fanout edges.
            tap = spine
            reach, hold = divmod(2*distance - y, 2)
            for k in range(reach):
                tap = link(tap, -1, 1 if k % 2 == 0 else -1)
            for k in reversed(range(reach)):
                tap = link(tap, 1, -1 if k % 2 == 0 else 1)
            if hold:
                tap = link(tap)
            for dx in ((-1, 0, 1) if y % 2 else (0, 1)):
                corner = link(tap, dx, abs(dx))
                end = link(corner, dx, -abs(dx))
                self.contacts[self.sites[end]] = end
        self._bits = [False] * len(self.sites)

    def tick(self, pulse):
        """Return the driven contacts and clock in a new pin value."""
        high = {q for q, i in self.contacts.items() if self._bits[i]}
        self._bits[0] = bool(pulse)
        self._bits = [False] + [self._bits[i] for i in self.parents[1:]]
        return high


class Controller:
    """Issue one hardware round per tick, circulating local masks indefinitely.

    Width and absolute coordinates specify the wiring. Each site's fixed
    hardware compares its moving lane symbol to its wired contact, routes
    up to six local gates, then copies a constant-size label one edge away.
    """
    def __init__(self, distance, slots=4, *, local=False):
        if slots < 3:
            raise ValueError("Use at least three slots")
        pitch = 2*distance + 2
        self.width = slots*pitch
        # Bays 1 and 2. A lane touches its own fixed entrance and exit.
        gap = 2*pitch - 1
        self.entrance = {gap+i: i for i in range(-2, 3)}
        self.exit = {gap+i+distance-1: i for i in range(-2, 3)}
        self.labels = {(x + slot*pitch, y): label
                       for (x, y), label in _templates(distance)
                       for slot in range(slots)}
        self.fanout = Fanout(distance) if local else None
        self.lead = self.fanout.lead if local else 0

    def tick(self, zz=False):
        """Issue zz one self.lead interval ahead. Return six sets of physical gates."""
        layers = tuple(set() for _ in range(6))
        following = {}
        high = self.fanout.tick(zz) if self.fanout else None
        for (x, y), cell in self.labels.items():
            pulse = zz if high is None else (x, y) in high
            opening = pulse and cell.lane is not None and self.entrance.get(x) == cell.lane
            active = cell.active or opening
            closing = active and self.exit.get(x) == cell.lane
            drive = cell.now
            for layer, gate, dx, dy in drive.joined if active else drive.separate:
                address = (gate, (x, y))
                if gate == "CX":
                    address += (((x + dx) % self.width, y + dy),)
                layers[layer].add(address)
            if opening and drive.prepare:
                layers[0].add(("RX", (x, y)))
            if closing and drive.retire:
                layers[5].add(("MX", (x, y)))
            dest = ((x + 1) % self.width, y + cell.dy)
            following[dest] = _Label(cell.lane, cell.next, drive, -cell.dy, active and not closing)
        self.labels = following
        return layers


def verify_drive(ring, circuit, *, local=False):
    """Compare every physical gate between initialization and final readout.

    The controller issues unordered parallel operations. Stim's gate packing,
    logical annotations and choice of ordering within a layer are immaterial.
    """
    if ring.command not in ("I", "FLY"):
        raise ValueError("The circulating masks cover uninterrupted walking only")
    controller = Controller(ring.distance, ring.slots, local=local)
    issue = ring.before - controller.lead if ring.command == "FLY" else None
    if local:
        # An immediate arrival can be requested before data preparation.
        for r in range(-controller.lead, 0):
            controller.fanout.tick(r == issue)
    initial = controller.labels
    coords = {i: tuple(xy) for i, xy in circuit.get_final_qubit_coordinates().items()}
    expected = set()
    t = 0
    for op in circuit:
        if op.name == "TICK":
            if expected:
                raise ValueError(f"Incomplete layer at tick {t}")
            t += 1
            if t <= 6*ring.steps:
                r, k = divmod(t-1, 6)
                if k == 0:
                    layers = controller.tick(zz=r == issue)
                expected = layers[k]
        elif (0 < t <= 6*ring.steps and op.name not in
              ("QUBIT_COORDS", "DETECTOR", "OBSERVABLE_INCLUDE")):
            targets = [coords[q.value] for q in op.targets_copy()]
            arity = 2 if op.name == "CX" else 1
            for j in range(0, len(targets), arity):
                gate = (op.name, *targets[j:j+arity])
                if gate not in expected:
                    raise ValueError(f"Unexpected {gate} at tick {t}")
                expected.remove(gate)
    if t != 6*ring.steps + 1 or initial != controller.labels:
        raise ValueError("Controller did not complete the requested laps")
