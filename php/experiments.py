"""Reproducible experiments and JSON traces shared by the CLI and the viewer."""
from dataclasses import asdict
from pathlib import Path

from .circuit import Circuit
from .s2_1_tapes import Figure1, slot_at
from .s4_4_transport import timeline
from .s5_2_operations import compile_circuit
from .s5_3_processor import ideal, run
from .s5_3_system import run as run_system
from .s5_3_transport import count_swaps
from .s6_fast import FastProcessor
from .state import StateLimitError


EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
VIEW_GATE_P = 2e-5
VIEW_LOGIC_P = 2e-7
VIEW_SWAP_TARGET = 12


def two_tapes(*, route=True):
    """Fig. 1. Track the label of each input through both simultaneous switches."""
    chip = Figure1(12)
    chip.state.h(0)
    labels = list(range(2 * chip.w))
    events = []
    for t in range(2 * chip.w + 1):
        c = int(route and t % chip.w in (1, 3))
        d = int(route and t % chip.w in (7, 9))
        # Eq. (1) acts on the auxiliary payloads before the switch layer.
        acted = [labels[chip.w + slot_at(s, t, chip.w)] for s in (chip.a, chip.b)]
        switches = chip.tick(c, d) if t else []
        for i in switches:
            labels[i], labels[chip.w+i] = labels[chip.w+i], labels[i]
        events.append(dict(c=c, d=d, labels=labels.copy(), switches=switches,
                           acted=acted if t else [], bloch=chip.state.bloch(labels.index(0))))
    return dict(width=chip.w, a=chip.a, b=chip.b, events=events)


def _summary(state, n):
    # Avoid an exponential request just to print a short report.
    try:
        histogram = {}
        for key, probability in state.probabilities(limit=64).items():
            histogram[key[:n]] = histogram.get(key[:n], 0.) + probability
    except StateLimitError:
        histogram = None
    return dict(probabilities=histogram, peak_terms=state.peak_terms, width=state.n)


def system_experiment(circuit, *, trace=False, full=False, seed=0, p=0., physical_p=0., logic_p=None,
                      swap_p=None, broadcast=False,
                      levels=1, faults=(), max_terms=262144, max_ticks=1_000_000,
                      max_ops=1_000_000, max_visits=2_000_000):
    program = compile_circuit(circuit, max_ticks=max_ticks, max_ops=max_ops)
    if full:
        # A wiring comparison reruns the same experiment. Keep deliberate
        # injections separate from the random hits sampled on this layout.
        faults = [f if isinstance(f, str) else f"{f.tick}:{f.block}:{f.site}:{f.lane}:{f.pauli}"
                  for f in faults]
    r = run_system(program, trace=trace, full=full, seed=seed, p=p, physical_p=physical_p,
                   logic_p=logic_p, swap_p=swap_p, levels=levels, faults=faults, max_terms=max_terms,
                   max_visits=max_visits, broadcast=broadcast)
    info = dict(device="system", seed=seed, p=p, physical_p=physical_p, swap_p=swap_p,
                logic_p=physical_p if logic_p is None else logic_p, levels=levels, broadcast=broadcast,
                lanes=7**levels, n=circuit.n, pins=17 if program.extension else 13,
                layers=program.layers, ticks=program.ticks, elapsed=r.elapsed,
                output=r.output, errors=r.errors, stats=r.stats, **_summary(r.state, circuit.n))
    if trace or full:
        info.update(tracks=r.tracks, classical=r.classical, reads=program.reads,
                    issue_sources=program.source_indices,
                    circuit=list(map(str, circuit.gates)), codes=list(r.codes),
                    intended=list(program.codes), inbound=asdict(r.inbound),
                    outbound=asdict(r.outbound), extra=asdict(r.extension) if r.extension else None)
    if full:
        # Both layouts have the same ring visits. The shorter waits inside
        # each visit change the depth and the number of noisy transports.
        costs = {}
        for fast, key in ((False, "local"), (True, "broadcast")):
            costs[key] = dict(swaps=[count_swaps(program, k, fast) for k in range(5)],
                              memory=[timeline(k, "mem", fast).width for k in range(5)])
        info.update(full=True, forced_faults=faults,
                    signals=r.signals, routing=r.routing, protection=r.protection,
                    layouts=costs, swap_counts=costs["broadcast" if broadcast else "local"]["swaps"])
    return info


def tape_experiment(circuit, *, trace=False, seed=0, p=0., max_terms=262144,
                    memory_p=0., levels=1, max_ticks=1_000_000, max_ops=1_000_000):
    dense = trace or p or memory_p
    program = compile_circuit(circuit, max_ticks=max_ticks if dense else None, max_ops=max_ops)
    info = dict(device="tape", seed=seed, p=p, n=circuit.n,
                pins=17 if program.extension else 13, layers=program.layers,
                ticks=program.ticks)
    if not dense and program.ticks > 100_000:
        state, bits, elapsed = ideal(program, seed=seed, max_terms=max_terms)
        return dict(**info, output=bits, elapsed=elapsed, links="ideal (contracted)",
                    **_summary(state, circuit.n))
    r = run(program, trace=trace, seed=seed, p=p, max_terms=max_terms,
            memory_p=memory_p, levels=levels)
    info.update(output=r.output, elapsed=r.elapsed, errors=r.errors, **_summary(r.state, circuit.n))
    if r.noise:
        info.update(memory_p=memory_p, levels=levels, residual_channel=r.noise.channel)
    if trace:
        requested = set(program.reads)
        for e in r.events:
            t = e["issue"]
            if e["op"] in ("X", "Y", "Z"):
                e["source"] = "Memory fault"
            else:
                e["source"] = "Initialize" if t < program.width else program.labels.get(t, "Idle")
            e["requested"] = t in requested
        info.update(events=r.events, reads=program.reads,
                    circuit=list(map(str, circuit.gates)),
                    codes=list(r.codes), intended=list(program.codes),
                    inbound=asdict(r.inbound), outbound=asdict(r.outbound),
                    extra=asdict(r.extension) if r.extension else None)
    return info


def grid_experiment(circuit, *, trace=False, side=3, slots=None, seed=0, max_terms=262144,
                    max_events=None):
    if side <= 0:
        raise ValueError("side must be positive")
    if slots is None:
        slots = max(2, 2 * (side - 1).bit_length(), -(-circuit.n // side**2))
    if slots * side**2 < circuit.n:
        raise ValueError("circuit does not fit in the requested grid")
    chip = FastProcessor(side, slots, seed=seed, trace=trace, max_terms=max_terms)

    def check_size():
        if max_events is not None and len(chip.trace) > max_events:
            raise ValueError(f"Grid trace exceeds {max_events:,} events. "
                             "Try fewer slots per cell or use the CLI.")

    chip.initialize(circuit.n)
    check_size()
    setup = len(chip.trace)
    setup_ticks = chip.tick
    output = []
    for g in circuit.gates:
        result = chip.apply(g.op, *g.targets)
        check_size()
        if result is not None:
            output.append(str(result))
    info = dict(device="grid", seed=seed, n=circuit.n, ticks=chip.tick,
                output="".join(output), side=side, slots=slots,
                **_summary(chip.state, circuit.n))
    if trace:
        from .s6_demo import tape_timing
        info.update(events=chip.trace, source_windows=chip.source_windows, source_steps=chip.source_steps,
                    grid_routing_swaps=sum(step["kind"] in ("align", "undo")
                                           for group in chip.source_steps for step in group),
                    setup=setup, setup_ticks=setup_ticks,
                    accesses=sum(e["kind"] == "address" for e in chip.trace),
                    exchanges=sum(e["kind"] == "exchange" for e in chip.trace),
                    circuit=list(map(str, circuit.gates)), **tape_timing(circuit))
    return info


def matched_replays(seed=7):
    """Replay one nonlocal interference circuit on two 16-slot devices.

    Both devices see the same per-location probabilities. In particular,
    calibrating SWAP p independently to a fixed number of hits would hide
    the difference in transport volume.
    """
    from .s5_3_processor import STATIONS
    from .s6_5_encoded import encoded_grid

    circuit = Circuit.parse((EXAMPLES / "remote-interference.phpq").read_text())
    options = dict(seed=seed, levels=1, broadcast=True, p=.001,
                   physical_p=2e-6, logic_p=2e-8, swap_p=1e-8)
    tape = system_experiment(circuit, full=True, **options)
    grid = encoded_grid(circuit, side=2, slots=4, **options)
    # This circuit has a single nonlocal gate. Each route layer moves
    # one pair. Locate the actual arrival of its first primitive so a
    # click lands on a live operation, including the station delay.
    program = compile_circuit(circuit)
    cs = next(t for t, i in program.source_indices.items() if circuit.gates[i].op == "CS")
    pos = cs % program.width
    steps = []
    for first, a, b in sorted((*program.routes, (cs, pos, pos+1))):
        start = first - first % program.width
        steps.append(dict(kind="apply" if first == cs else "route", slots=[a, b],
                          start=start, pulse=first + STATIONS[program.pulses[first]][1],
                          slot=first % program.width))
    for step, following in zip(steps, steps[1:]):
        step["end"] = following["start"]
    post = next(t for t in program.source_indices if t > cs)
    steps[-1]["end"] = post - post % program.width
    tape["comparison_steps"] = steps
    return dict(name="Remote interference", tape=tape, grid=grid)


def gallery(custom=None, *, seed=7, p=.012, max_terms=262144,
            levels=1, max_ticks=100_000, max_ops=1_000_000,
            physical_p=None, logic_p=None, swap_p=None, broadcast=False, faults=(),
            max_visits=100_000, samples=None):
    """All views are local recordings of executions, including the noisy links."""
    systems, grids = {}, {}

    # The gallery records complete independent trajectories. Never plant
    # a fault, condition on a hit, or choose positions in the viewer.
    automatic = physical_p is None and logic_p is None and swap_p is None and not faults
    if automatic:
        physical_p, logic_p = VIEW_GATE_P, VIEW_LOGIC_P
    if samples is None:
        samples = 3 if automatic and not custom and levels == 1 else 1
    if samples < 1:
        raise ValueError("use at least one sample")
    circuit = Circuit.parse((custom or EXAMPLES / "interference.phpq").read_text())
    if automatic and 0 <= levels <= 4:
        program = compile_circuit(circuit, max_ticks=max_ticks, max_ops=max_ops)
        # Choose the rate before sampling. Keep the expected count modest
        # even when the routed space-time volume grows by orders of magnitude.
        swap_p = float(f"{VIEW_SWAP_TARGET / count_swaps(program, levels, broadcast):.2g}")
    title = custom.stem if custom else "Interference"
    for offset in range(samples):
        shot = seed + offset
        systems[f"{title} · Seed {shot}"] = system_experiment(
            circuit, seed=shot, p=p, full=True, levels=levels, faults=faults, swap_p=swap_p,
            broadcast=broadcast,
            physical_p=physical_p if physical_p is not None else 0., logic_p=logic_p,
            max_terms=max_terms, max_ticks=max_ticks, max_ops=max_ops, max_visits=max_visits)
    # Both device choices open directly on physical circuits. A custom
    # ring program can also be compiled for the grid in the browser.
    from .s6_5_encoded import encoded_grid

    def grid(source, **limits):
        return encoded_grid(source, seed=seed, levels=1, physical_p=VIEW_GATE_P,
                            logic_p=VIEW_LOGIC_P, swap_p="auto", p=p, trace=True,
                            max_events=25_000, browser=True, **limits)

    if custom is not None:
        try:
            grids[custom.stem] = grid(circuit, max_visits=max_visits, max_terms=max_terms)
        except (ValueError, StateLimitError):
            # A valid ring can exceed the grid worker's replay budget.
            # Keep the source accessible through the grid's Input menu.
            pass
    for name, title in (("broadcast", "Distant pair · q0 and q35"), ("remote", "Remote pair")):
        if title not in grids:
            grids[title] = grid(Circuit.parse((EXAMPLES / f"{name}.phpq").read_text()))
    data = dict(systems=systems, grids=grids)
    if custom is None and automatic and levels == 1:
        data["match"] = matched_replays(seed)
    return data
