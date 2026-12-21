"""Run from the checkout with python3 -m php."""
import argparse
from collections import Counter
import json
from pathlib import Path
from secrets import randbelow
import sys

from .circuit import Circuit
from .experiments import tape_experiment, grid_experiment, system_experiment
from .s4_5_memory import memory
from .state import StateLimitError
from .viewer import export


def parser():
    top = argparse.ArgumentParser(description="Pattison–Haah–Preskill processor, arXiv:2611.23919")
    commands = top.add_subparsers(dest="cmd", required=True)
    run = commands.add_parser("run", help="compile a circuit and execute it")
    run.add_argument("circuit", help="a .phpq file or - for stdin")
    run.add_argument("--device", choices=["system", "tape", "grid", "grid-1d"], default="tape",
                     help="system and grid-1d run the encoded ring and grid, tape and grid run logical tiles")
    run.add_argument("--local-relays", action="store_true",
                     help="grid-1d only: relay bits locally inside each gadget")
    run.add_argument("--side", type=int, default=3, help="grid side L")
    run.add_argument("--slots", type=int, help="slots per cell R (auto-sized by default)")
    run.add_argument("--shots", type=int, default=1, help="repeat from cold start")
    run.add_argument("--trace", type=Path, help="save full single-shot JSON trace")
    view = commands.add_parser("view", help="export interactive HTML with recorded traces")
    view.add_argument("circuit", nargs="?", type=Path, help="optional custom circuit")
    view.add_argument("-o", "--output", type=Path, default=Path("build/index.html"))
    view.add_argument("--samples", type=int, help="record multiple seeds for the encoded ring")
    mem = commands.add_parser("memory", help="follow a protected Bell pair through the §4 tile")
    mem.add_argument("--physical", action="store_true", help="clock every site of the recovery ribbon")
    mem.add_argument("faults", nargs="*", help="Pauli and lane, e.g. Y4 or X0 X1 (one lap)")
    for sub in (mem, run, view):
        sub.add_argument("--seed", type=int, default=None if sub == view else 7,
                         help="first seed (random for view, 7 for run and memory)")
    run.add_argument("--memory-p", type=float, default=0.,
                     help="per-qubit Pauli probability before ideal tape recovery")
    for sub in (view, run):
        sub.add_argument("--p", type=float, default=.012 if sub == view else 0.,
                         help="independent tape interface bit error probability")
        sub.add_argument("--max-terms", type=int, default=262144,
                         help="abort before exceeding this per-factor support")
        sub.add_argument("--levels", type=int, default=1,
                         help="Steane levels for system (0–4), Shor levels for tape memory")
        sub.add_argument("--physical-p", type=float, default=None if sub == view else 0.,
                         help="system gate output rate (2e-5 in the automatic gallery, 0 for run)")
        sub.add_argument("--logic-p", type=float,
                         help="decoder and measurement rate (2e-7 in gallery, else physical-p)")
        sub.add_argument("--broadcast", action="store_true",
                         help="use direct classical wires for feedback and decoding inside the system")
        sub.add_argument("--swap-p", type=float,
                         help="per live quantum SWAP output in 1D, including incoming moves "
                              "(automatic gallery targets 12 hits, otherwise omit for "
                              "incoming moves only at physical-p)")
        sub.add_argument("--fault", action="append", default=[], metavar="SPEC",
                         help="repeatable system fault, e.g. 38:T0:gate:0:Y")
        sub.add_argument("--max-visits", type=int, default=100_000 if sub == view else 2_000_000,
                         help="system limit on issued ticks × ring width")
        sub.add_argument("--max-ticks", type=int, default=100_000 if sub == view else 1_000_000,
                         help="limit on ticks expanded for a noisy or traced tape")
        sub.add_argument("--max-ops", type=int, default=1_000_000,
                         help="limit on nonidle tape instructions after initialization")
    return top


def execute(args):
    if args.cmd in ("view", "run"):
        if args.levels < 0:
            raise ValueError("levels cannot be negative")
        tape_options = dict(p=args.p, levels=args.levels,
                            max_ticks=args.max_ticks, max_ops=args.max_ops)
        if args.cmd == "run":
            tape_options["memory_p"] = args.memory_p
        system_options = dict(physical_p=args.physical_p, logic_p=args.logic_p, swap_p=args.swap_p,
                              faults=args.fault, max_visits=args.max_visits, broadcast=args.broadcast)
    if args.cmd == "view":
        if args.circuit and args.circuit.resolve() == args.output.resolve():
            raise ValueError("choose a different path for the HTML output")
        seed = randbelow(1_000_000) if args.seed is None else args.seed
        export(args.output, args.circuit, seed=seed, max_terms=args.max_terms,
               samples=args.samples, **tape_options, **system_options)
        print(args.output.resolve())
        return
    if args.cmd == "memory":
        if any(len(f) != 2 or f[1] not in "012345678" for f in args.faults):
            raise ValueError("faults are Pauli and lane, e.g. Y4")
        result = memory([[(int(f[1]), f[0].upper()) for f in args.faults]],
                        seed=args.seed, physical=args.physical)
        del result["events"]
        print(json.dumps(result, indent=2))
        return
    if args.shots < 1 or (args.trace and args.shots != 1):
        raise ValueError("use at least one shot and exactly one with --trace")
    if args.device == "grid" and (args.p or args.memory_p):
        raise ValueError("select grid-1d to model noise on the grid")
    if args.local_relays and args.device != "grid-1d":
        raise ValueError("--local-relays applies to grid-1d only")
    if args.broadcast and args.local_relays:
        raise ValueError("choose one classical wiring layout")
    if args.broadcast and args.device not in ("system", "grid-1d"):
        raise ValueError("--broadcast applies to a physical device only")
    if args.device not in ("system", "grid-1d") and (args.physical_p or args.logic_p is not None or
                                    args.swap_p is not None or args.fault):
        raise ValueError("select --device system or grid-1d for physical faults and decoder noise")
    if args.device in ("system", "grid-1d") and args.memory_p:
        raise ValueError("use --physical-p for system noise, --memory-p is for the Shor tape")
    if args.circuit != "-" and args.trace and args.trace.resolve() == Path(args.circuit).resolve():
        raise ValueError("choose a different path for the trace")
    text = sys.stdin.read() if args.circuit == "-" else Path(args.circuit).read_text()
    circuit = Circuit.parse(text)
    if args.shots > 1 and not any(g.op == "M" for g in circuit.gates):
        raise ValueError("include an M instruction to collect a histogram")
    counts = Counter()
    for i in range(args.shots):
        kwargs = dict(trace=bool(args.trace), seed=args.seed+i, max_terms=args.max_terms)
        if args.device == "grid-1d":
            from .s6_5_encoded import encoded_grid
            system_options["broadcast"] = not args.local_relays
            result = encoded_grid(circuit, side=args.side, slots=args.slots, levels=args.levels,
                                  p=args.p, **system_options, **kwargs)
        elif args.device == "grid":
            result = grid_experiment(circuit, side=args.side, slots=args.slots, **kwargs)
        elif args.device == "system":
            result = system_experiment(circuit, p=args.p, levels=args.levels,
                                       max_ticks=args.max_ticks, max_ops=args.max_ops,
                                       **system_options, **kwargs)
        else:
            result = tape_experiment(circuit, **tape_options, **kwargs)
        counts[result["output"]] += 1
    if args.trace:
        args.trace.parent.mkdir(parents=True, exist_ok=True)
        args.trace.write_text(json.dumps(result, indent=2))
        for key in ("events", "physical", "tracks", "classical", "circuit", "codes", "intended",
                    "inbound", "outbound", "extra", "reads"):
            result.pop(key, None)
    if args.shots > 1:
        result = dict(device=args.device, seed=args.seed, shots=args.shots, counts=counts)
    print(json.dumps(result, indent=2))


def main():
    top = parser()
    try:
        execute(top.parse_args())
    except (ValueError, OSError, StateLimitError) as e:
        top.error(str(e))


if __name__ == "__main__":
    main()
