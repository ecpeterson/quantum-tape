"""Run the full circuit with Stim."""
import argparse
import json
from pathlib import Path

def packet(ring, p=0.001, seed=7, shots=1000):
    """Independent graph components let a trace reuse one translating memory."""
    from .walk_decode import Decoder
    from .walk_head import head_records
    from .walk_ring import _layers
    from .walk_control import Fanout, verify_drive

    circuit = ring.compile()
    if ring.command != "ZZ":
        verify_drive(ring, circuit, local=True)
    # Demand deterministic parity declarations on the re-indexed ring too.
    circuit.detector_error_model()
    models = {}
    for name, part in ring.components.items():
        decoder = Decoder(part, p)
        info = decoder.manifest()
        coords = part.get_final_qubit_coordinates()
        info.update(
            coords=[coords.get(i) for i in range(part.num_qubits)],
            layers=[[[op.name, *[t.value for t in op.targets_copy()]] for op in layer
                     if op.name not in ("DETECTOR", "OBSERVABLE_INCLUDE")] for layer in _layers(part)],
            sample=decoder.baseline(seed),
            stats=decoder.stats(shots, seed) if shots else None,
            distance=len(decoder.noisy.shortest_graphlike_error()) if p else None,
        )
        if name == "pair":
            info["head"] = head_records(ring.distance, ring.basis, **ring.head_args)
            if ring.basis == "X":
                # Both sector signs are possible on |++>. Keep one actual
                # noiseless trajectory of each sign for paired fault replays.
                import numpy as np
                terms = info["head"]["zz"]
                sign = sum(info["sample"][i] for i in terms) % 2
                sampler = part.compile_sampler(seed=seed)
                batch = sampler.sample(64)
                opposite = np.flatnonzero(np.logical_xor.reduce(batch[:, terms], axis=1) != sign)
                if len(opposite):
                    info["alternate"] = batch[opposite[0]].astype(int).tolist()
        models[name] = info
    wires = None
    if ring.command == "FLY":
        tree = Fanout(ring.distance)
        wires = dict(sites=tree.sites, parents=tree.parents, contacts=list(tree.contacts.values()))
    return dict(d=ring.distance, n=ring.slots, width=ring.width, pitch=ring.pitch, wires=wires,
                basis=ring.basis, command=ring.command, before=ring.before,
                hold=ring.hold, steps=ring.steps, groups=list(ring.groups),
                seed=seed, p=p, models=models, sites=circuit.num_qubits,
                cx=sum(len(g.targets_copy()) // 2 for g in circuit if g.name == "CX"))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    run = commands.add_parser("run", help="simulate one program on the physical ring")
    run.add_argument("--p", type=float, default=.001, help="error probability per active gate")
    run.add_argument("--seed", type=int, default=7)
    run.add_argument("--shots", type=int, default=1000, help="Monte Carlo count (0 skips)")
    run.add_argument("-d", "--distance", type=int, default=5)
    run.add_argument("--basis", choices=["X", "Z"], default="Z")
    run.add_argument("--command", choices=["I", "ZZ", "FLY"], default="FLY")
    run.add_argument("--slots", type=int, default=4)
    run.add_argument("--laps", type=int, default=1)
    run.add_argument("--arrival", type=int, default=1, help="pulse the head after this many slot advances")
    run.add_argument("--stim", type=Path, help="save noisy whole-ring Stim circuit")
    run.add_argument("--trace", type=Path, help="save one shot with physical faults and matching")
    args = cli.parse_args()
    try:
        from .walk_ring import Ring
        from .walk_decode import Decoder
    except ImportError as exc:
        cli.error(f"{exc}. Install the optional packages in requirements-walk.txt")
    if args.shots < 0 or not 0 <= args.p <= .1 or not 0 <= args.seed < 2**64:
        cli.error("choose nonnegative shots, p in [0, 0.1] and a 64-bit unsigned seed")
    try:
        ring = Ring(args.distance, args.slots, args.basis, args.command, args.arrival, args.laps)
    except ValueError as exc:
        cli.error(str(exc))
    circuit = ring.compile()
    if not ring.hold:
        from .walk_control import verify_drive
        verify_drive(ring, circuit, local=True)
    decoder = Decoder(circuit, args.p)
    summary = dict(distance=ring.distance, slots=ring.slots, basis=ring.basis,
                   command=ring.command, pair=ring.operands, sites=circuit.num_qubits,
                   verified_repeating_drive=not ring.hold,
                   walk_rounds=ring.steps, stationary_rounds=ring.hold, layers=circuit.num_ticks + 1,
                   detectors=circuit.num_detectors, observables=circuit.num_observables,
                   p=args.p, seed=args.seed)
    if args.p:
        summary["graphlike_distance"] = len(decoder.noisy.shortest_graphlike_error())
    if args.shots:
        summary["simulation"] = decoder.stats(args.shots, args.seed)
    if args.stim:
        args.stim.parent.mkdir(parents=True, exist_ok=True)
        decoder.noisy.to_file(args.stim)
    if args.trace:
        args.trace.parent.mkdir(parents=True, exist_ok=True)
        shot = decoder.sample(args.seed)
        raw = decoder.baseline(args.seed)
        for i in shot["flips"]:
            raw[i] ^= 1
        args.trace.write_text(json.dumps(dict(program=summary, shot=shot, raw=raw,
                                              graph=decoder.manifest(),
                                              sites=circuit.get_final_qubit_coordinates())))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
