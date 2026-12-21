"""§§6.1–6.6. Run the grid with physical Steane blocks and clocked transfers.

There is one active tape port per cell per tick. Bell links are consumed
immediately. Retain each link's two *physical* Pauli masks, but eliminate
its ideal amplitudes with the Bell-channel identity of s6_fast.teleport.
No error mask jumps directly from a source slot to a destination.
"""
from collections import Counter
from random import Random

from .s4_3_gadgets import Gadgets
from .s5_1_encoded import encoded_readout
from .s5_3_transport import TransferSampler
from .s6_1_transport import grid_timeline
from .s6_3_controls import control_schedule
from .s6_fast import correction, teleport


def _frame(g, i):
    return list(map(hex, g.frame(i)))


def group_counts(run, events):
    """A primary gate or fixup includes its own recovery. At exchange,
    both surviving halves enter the two ordinary memory recoveries."""
    counts = Counter(mem=run["ticks"] * run["side"]**2)
    for e in events:
        if e["kind"] == "gate":
            counts["mem"] -= 1
            if e["op"] in ("RESET", "M"):
                counts["read"] += 1
                counts["prepare"] += 1
            else:
                counts[e["op"]] += 1
        elif e["kind"] == "exchange":
            hops = 2 * (len(e["path"])-1)
            counts["bell"] += hops
            counts["measure"] += hops
        elif e["kind"] == "fixup":
            counts["mem"] -= 2
            counts["fix"] += 2
    return counts


def volume(counts, levels, broadcast=True):
    return sum(n * grid_timeline(levels, kind, broadcast).opportunities
               for kind, n in counts.items())


class EncodedGrid:
    def __init__(self, run, *, levels, physical_p, logic_p, swap_p, p,
                 broadcast, faults, trace, max_terms, browser):
        side, slots, seed = run["side"], run["slots"], run["seed"]
        self.side, self.slots = side, slots
        self.ticks, self.size = run["ticks"], side**2 * slots
        self.broadcast = broadcast
        self.trace = trace
        self.bell_rng = Random(f"bell:{seed}")
        self.physical = []
        self.measured = bytearray(self.ticks)
        self.reads = [e["tick"] for e in run["events"] if e.get("op") == "M"]
        self.p, self.seed = p, seed
        # i and o respectively lead inward and outward. Each hop uses
        # a near (a) and a far (b) half, at most 2*(side-1) hops per path.
        self.links = {}
        names = [f"q{i}" for i in range(self.size)]
        for direction, prefix in (("primary", "i"), ("remote", "o")):
            self.links[direction] = []
            for hop in range(2 * (side-1)):
                self.links[direction].append((len(names), len(names)+1))
                names.extend(f"{prefix}{hop}{end}" for end in "ab")
        self.g = Gadgets(names, levels=levels, physical_p=physical_p, logic_p=logic_p,
                         seed=seed, faults=faults, trace=trace, max_terms=max_terms)
        self.home = tuple(names)
        self.g.names = names
        loc = self.g.loc
        self.events, self.pulses, self.errors = control_schedule(run, loc, p, seed, trace=trace)
        self.counts = group_counts(run, self.events.values())
        swaps = volume(self.counts, levels, broadcast)
        if swap_p == "auto":
            swap_p = float(f"{12/swaps:.2g}")
        self.swap_p = swap_p
        self.transport = TransferSampler(loc, seed, swap_p)
        self.stats = self.g.stats
        self.stats.update(bell_pairs=0, report_changes=0, fixup_changes=0)
        if browser:
            _budget(self.counts, levels, loc.p, loc.logic, swaps * (swap_p or 0.))
        self.expected = swaps

    def _h(self, i):
        # The underlying ideal Bell state is contracted separately.
        g = self.g
        g.x[i], g.z[i] = g.z[i], g.x[i]
        g.noise(i, "h")

    def _group(self, kind, indices, cell, label, *, bits=None, **data):
        """One contiguous 1D ribbon. Sample actual transfers before
        contracting the gates, then retain coordinates for replay."""
        t, g = self.t, self.g
        first = indices[0]
        prefix = {"read": "r.", "measure": "m."}.get(kind, "")
        regs = []
        for i in indices:
            g.names[i] = prefix + self.home[i]
            if self.trace:
                regs.append(dict(name=g.names[i], home=self.home[i], input=_frame(g, i)))
        line = grid_timeline(g.code.levels, kind, self.broadcast)
        self.transport.sample_line(t, line, [g.names[i] for i in indices])
        self.stats["quantum_swaps"] += line.opportunities

        for j, i in enumerate(indices):
            if kind in ("bell", "prepare"):
                if kind == "prepare":
                    g.state.reset(i, 1)
                g.x[i], g.z[i] = g._fresh(i, "prepare")
                if self.trace:
                    regs[j]["input"] = ["0x0", "0x0"]
            g.move(i)

        result = []
        if kind == "bell":
            self._h(first)
            g._cx_frame(*indices, "cx")
            self.stats["bell_pairs"] += 1
        if kind == "measure":
            g._cx_frame(*indices, "cx")
            self._h(first)
        if kind in ("measure", "read"):
            for j, i in enumerate(indices):
                ideal = bits[j] if kind == "measure" else g.state.reset(i, 0)
                decoded, meter = g._decode(i, "", ideal, g.x[i])
                if self.trace:
                    meter["coupled"] = _frame(g, i)
                    regs[j]["meter"] = meter
                result.append(decoded)
                if kind == "measure":
                    self.stats["report_changes"] += decoded != ideal
                g.x[i] = g.z[i] = 0
        elif kind == "fix":
            if bits[0]:
                g.state.x(first)
            g.noise(first, "fix.x")
            if bits[1]:
                g.state.z(first)
            g.noise(first, "fix.z")
            data["bits"] = bits
        elif kind == "H":
            g.h(first)
        elif kind == "S":
            g._phase(first, 2)
            g.z[first] ^= g.x[first]
            g.noise(first, "gate")
        elif kind == "T":
            g.t(first)
        elif kind == "CS":
            g.cs(*indices)
        for j, i in enumerate(indices):
            if self.trace:
                reg = regs[j]
                reg["before"] = _frame(g, i)
                if i in g.injections:
                    reg["injections"] = g.injections.pop(i)
            if kind not in ("read", "measure", "bell") and g.code.levels:
                g.recover(i, trace=self.trace)
                if self.trace:
                    reg["recovery"] = g.last_recovery
            if self.trace:
                key = (t, g.names[i])
                reg.update(after=_frame(g, i), faults=g.loc.log.pop(key, []),
                           swaps=self.transport.log.pop(key, []))
        if self.trace:
            self.groups.append(dict(kind=kind, regs=regs, cell=list(cell),
                                    slot=t % self.slots, label=label, **data))
        return result

    def _exchange(self, e, remote):
        """§§6.2, 6.4. One Bell chain per direction, with disjoint halves."""
        path, slot = e["path"], e["slot"]
        paths = (("primary", path[::-1], remote, slot), ("remote", path, slot, remote))
        # Relabel the unframed amplitudes only. A source-frame error
        # can still invert a decoded Bell bit via the physical CX below.
        g = self.g
        g.state.swap(slot, remote)
        for direction, cells, _, _ in paths:
            for hop, (a, b) in enumerate(zip(cells, cells[1:])):
                self._group("bell", self.links[direction][hop], a,
                            f"Bell · {direction} · {hop+1}", dir=direction, hop=hop, dest=b)

        for direction, cells, source, target in paths:
            outcomes = teleport(g.state, target, cells, self.bell_rng)
            reports = []
            left = source
            for hop, m in enumerate(outcomes):
                near, far = self.links[direction][hop]
                xx, zz = self._group("measure", (left, near), m["cell"],
                                     f"Measure · {direction} · {hop+1}",
                                     bits=[m["xx"], m["zz"]], dir=direction, hop=hop)
                reports.append(dict(cell=m["cell"], xx=xx, zz=zz))
                left = far
            e["to_"+direction] = reports
            feedback = {} if self.trace else None
            actual = correction(self.side, e["cell"][1], reports, trace=feedback)
            if self.trace:
                e.setdefault("feedback", {})[direction] = feedback
            ideal = correction(self.side, e["cell"][1], outcomes)
            e[direction+"_fix"] = actual
            e[direction+"_ideal"] = ideal
            self.stats["fixup_changes"] += actual != ideal

        # Copy the surviving physical half only after BOTH source masks
        # have been consumed. Only these two blocks survive the measurement.
        for direction, cells, _, target in paths:
            far = self.links[direction][len(cells)-2][1]
            g.x[target], g.z[target] = g.frame(far)
            self._group("mem", (target,), cells[-1], f"Receive · {direction}", dir=direction)
        self.events[self.t + self.slots].update(
            {k: e[k] for k in ("to_primary", "to_remote", "primary_fix", "remote_fix",
                               "primary_ideal", "remote_ideal")})

    def _tick(self, t):
        self.t = self.g.loc.tick = t
        self.groups = []
        s = t % self.slots
        e = self.events.get(t)
        busy = set()
        if e and e["kind"] in ("exchange", "fixup"):
            x, y = e["cell"]
            remote = self.slots * (y*self.side+x) + s
            busy.update((s, remote))
            if e["kind"] == "exchange":
                self._exchange(e, remote)
            else:
                for direction, i, cell in (("primary", s, (0, 0)), ("remote", remote, (x, y))):
                    self._group("fix", (i,), cell, f"Correct · {direction}",
                                dir=direction, bits=e[direction+"_fix"])
        elif e and e["kind"] == "gate":
            busy.add(s)
            op = e["op"]
            if op in ("RESET", "M"):
                bit, = self._group("read", (s,), (0, 0), f"Read q{s}")
                self.measured[t] = bit
                if op == "M":
                    e["result"] = bit
                self._group("prepare", (s,), (0, 0), f"Reset q{s}")
            else:
                self._group(op, e["slots"], (0, 0), f"Primary · {op}")
        for i in range(s, self.size, self.slots):
            if i not in busy:
                y, x = divmod(i // self.slots, self.side)
                self._group("mem", (i,), (x, y), f"Memory · ({x},{y})")
        if self.trace:
            self.physical.append(self.groups)

    def execute(self, run):
        for t in range(self.ticks):
            self._tick(t)
        if self.stats["quantum_swaps"] != self.expected:
            raise AssertionError("grid transport count disagrees with executed schedule")
        output = encoded_readout(self.measured, self.g.loc.protect, p=self.p,
                                 seed=f"readout:{self.seed}", pulses=self.pulses)
        self.errors["wire_flips"] += output.errors
        self.errors["readout_errors"] = len(output.mismatches)
        self.g.finish(self.size)
        from .experiments import _summary
        run.update(encoded=True, ideal_output=run["output"], stats=self.stats,
                   levels=self.g.code.levels, lanes=self.g.code.n, broadcast=self.broadcast,
                   p=self.p, physical_p=self.g.loc.p, logic_p=self.g.loc.logic,
                   swap_p=self.swap_p, errors=self.errors, reads=self.reads,
                   output="".join(str(output.decoded[t]) for t in self.reads),
                   **_summary(self.g.state, run["n"]))
        events = [self.events[t] for t in sorted(self.events)]
        run.update(setup=sum(e["tick"] < run["setup_ticks"] for e in events),
                   accesses=sum(e["kind"] == "address" for e in events),
                   exchanges=sum(e["kind"] == "exchange" for e in events))
        if self.trace:
            run.update(events=events, physical=self.physical,
                       swap_counts=[volume(self.counts, level, self.broadcast) for level in range(5)])
        else:
            del run["events"]
        return run


def _budget(counts, levels, p, logic, swaps):
    """Bound full replay size and stochastic work in the web worker."""
    groups = sum(counts.values())
    n = 7**levels
    # Encoders have 2n + 39*(n-1)/6 outputs. Include both recovery
    # passes, the CS injections, each readout and every Boolean decoder.
    blocks = groups + counts["CS"] + counts["bell"] + counts["measure"]
    passes = (2*(blocks-2*counts["bell"]-2*counts["measure"]-counts["read"])
              if levels else 0)
    injections = 3*counts["CS"] + counts["T"]
    preparations = 2*counts["bell"] + counts["prepare"] + passes + injections
    words = passes + injections + counts["read"] + 2*counts["measure"]
    gates = (2*n + 39*((n-1)//6))*preparations + n*(
        3*(passes+injections+counts["bell"]+counts["measure"]) + 4*counts["CS"] +
        counts["H"]+counts["S"]+2*counts["fix"])
    expected = p*gates + logic*words*(n+36*((n-1)//6)) + swaps
    size = blocks * (420, 920, 1200, 1900, 4100)[levels] + expected*(140 + n)
    if expected > 150_000 or size > 96*1024**2:
        raise ValueError(f"Estimated {expected:,.0f} faults and {size/1024**2:,.0f} MiB of grid trace. "
                         "Reduce the rates, level, grid size or circuit length.")


def encoded_grid(circuit, *, side=3, slots=None, seed=0, levels=1, broadcast=True,
                 physical_p=0., logic_p=None, swap_p=0., p=0., faults=(), trace=True,
                 max_terms=262144, max_events=None, max_visits=2_000_000, browser=False):
    """Compilation A, protecting the grid's physical data and classical pins."""
    from .experiments import grid_experiment
    if type(levels) is not int or not 0 <= levels <= 4 or type(broadcast) is not bool:
        raise ValueError("Select 0 to 4 levels and local or broadcast wiring.")
    run = grid_experiment(circuit, side=side, slots=slots, seed=seed, trace=True,
                          max_terms=max_terms, max_events=max_events)
    if run["ticks"] * side**2 > max_visits:
        raise ValueError(f"Grid exceeds {max_visits:,} cell visits. Reduce the array or program.")
    if browser:
        _budget(group_counts(run, run["events"]), levels, physical_p,
                physical_p if logic_p is None else logic_p, 0)
    grid = EncodedGrid(run, levels=levels, physical_p=physical_p, logic_p=logic_p,
                       swap_p=swap_p, p=p, broadcast=broadcast, faults=faults,
                       trace=trace, max_terms=max_terms, browser=browser)
    return grid.execute(run)
