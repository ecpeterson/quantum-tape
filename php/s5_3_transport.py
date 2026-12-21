"""§§4.4 and 5.3. Compile the active ring registers into independent ribbons.

A station visit can occupy several ribbons. Conversely a CS ribbon joins
two visits. Count each once, even when a switch is off or one arm is a
fresh edge block. The grouping matches web/compiled.js at every tick.
"""

from collections import Counter, defaultdict
from random import Random

from .s3_locations import hits
from .s4_4_transport import timeline
from .s5_2_operations import CS, H, MR, T, NAMES
from .s5_3_processor import STATIONS


def _station(s, extension):
    """Yield (template, register prefixes) for one occupied ring station."""
    if s == STATIONS[MR][1]:
        yield "mr", ("q", "meter")
        return
    for op in (H, T, CS):
        if op == T and not extension:
            continue
        enter, gate, leave = STATIONS[op]
        if not enter <= s <= leave:
            continue
        path = NAMES[op]
        if s in (enter, leave):
            kind = ("enter." if s == enter else "exit.") + path
            yield kind, ("CS.a", "q", "CS.b") if op == CS else ("q", path)
            return
        if op == CS:
            # The two active arms are issued together in _joint, below.
            if s != gate:
                yield "mem", ("CS.a",)
            if s != gate - 1:
                yield "mem", ("CS.b",)
        else:
            yield path, (path,)
    yield "mem", ("q",)


def _joint(program, t):
    issue = t - STATIONS[CS][1]
    if -1 <= issue < program.ticks:
        a = "CS.a" + str(issue % program.width) if issue >= 0 else "edge"
        b = "CS.b" + str((issue+1) % program.width) if issue+1 < program.ticks else "edge"
        yield "edge.a" if a == "edge" else "edge.b" if b == "edge" else "CS", (a, b)


def count_swaps(program, levels, broadcast=False):
    """Live quantum outputs on both layers of every intra-ribbon link.

    Each station has one visit per issue. The cold-start lap replaces
    its s=0 memory visits by preparations. Two more preparations fill
    the ends of the CS stream. No program bits enter this calculation.
    """
    counts = Counter({"CS": program.ticks-1, "edge.a": 1, "edge.b": 1,
                      "prepare": program.width, "mem": -program.width})
    for s in range(program.width):
        for kind, _ in _station(s, program.extension):
            counts[kind] += program.ticks
    return sum(number * timeline(levels, kind, broadcast).opportunities
               for kind, number in counts.items())


class TransferSampler:
    """Sample over the compiled geometry before the ring executes the visit.

    The transport permutation gives a bijection from physical sites to
    comoving addresses at each layer. A Pauli on a live forward output
    commutes through the intervening transfers to a gate on the same
    wire. Project there for the simulator, retaining its true address for
    playback. Counterpropagating outputs never couple back into the ring.
    """

    def __init__(self, loc, seed, p):
        if p is not None and not 0 <= p <= 1:
            raise ValueError("SWAP probability must be between 0 and 1")
        self.loc = loc
        self.rng = Random(f"transport:{seed}")
        self.p = p or 0.
        self.log = defaultdict(list)
        loc.compiled = p is not None
        loc.stats.update(quantum_swaps=0, swap_faults=0)
        self.scheduled = defaultdict(list)
        for t, name, site in loc.plan:
            if site.startswith("swap."):
                self.scheduled[t, name].append(site)

    def _hit(self, t, line, registers, address, op):
        x, phase, block, leaf, rail = address
        name = registers[block]
        projected = line.project(*address)
        if projected is None:
            raise ValueError(f"no live quantum SWAP at tick {t}, {name}, "
                             f"station {x}, phase {phase}, leaf {leaf}, rail {rail}")
        site, lane = projected
        loc = self.loc
        loc.plan[t, name, site].append((lane, op))
        loc.stats["swap_faults"] += 1
        if loc.trace:
            raw = f"{name}:{site}:{lane}:{op}"
            self.log[t, name].append(dict(raw=raw, x=x, phase=phase, leaf=leaf, rail=rail))

    def sample_line(self, t, line, registers):
        if not self.p and not self.scheduled:
            return
        # Accept the exact address printed in the viewer for isolating
        # one fault. A missing register leaves an unmatched plan entry.
        if self.scheduled:
            for block, name in enumerate(registers):
                for site in self.scheduled.pop((t, name), ()):
                    try:
                        _, column, layer, wire = site.split(".")
                        x, phase, rail = int(column), int(layer), {"d": 0, "a": 2}[wire]
                    except (ValueError, KeyError):
                        raise ValueError(f"expected swap.station.phase.d or .a, got {site}") from None
                    for leaf, op in self.loc.plan.pop((t, name, site)):
                        self._hit(t, line, registers, (x, phase, block, leaf, rail), op)
        for i in hits(self.rng, self.p, line.opportunities):
            self._hit(t, line, registers, line.locate(i), self.rng.choice("XYZ"))


class Transport(TransferSampler):
    """The occupied groups and geometry of one §5.3 tick."""

    def __init__(self, program, loc, seed, p, broadcast=False):
        super().__init__(loc, seed, p)
        self.program = program
        self.broadcast = broadcast
        self.by_station = [tuple(_station(s, program.extension)) for s in range(program.width)]
        loc.stats["quantum_swaps"] = count_swaps(program, loc.code.levels, broadcast)

    def groups(self, t, live):
        for q, s, issue in live:
            for kind, paths in self.by_station[s]:
                if s == 0 and issue < self.program.width:
                    kind = "prepare"
                yield kind, tuple(path if path == "meter" else f"{path}{q}" for path in paths)
        yield from _joint(self.program, t)

    def sample(self, t, live):
        if not self.p and not self.scheduled:
            return
        for kind, registers in self.groups(t, live):
            self.sample_line(t, timeline(self.loc.code.levels, kind, self.broadcast), registers)
