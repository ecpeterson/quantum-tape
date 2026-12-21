"""Run and replay the moving two-tape 15-to-1 factory."""
import argparse
import json
from pathlib import Path

from .walk_bus import verify_record, waveform
from .walk_distill import outcome, probabilities, verify
from .walk_factory import run
from .walk_lap import write_rom
from .walk_program import pin_words, tour
from .walk_readout import trial
from .walk_route import MACROS
from .walk_syndrome import audit


def fault_mask(value):
    if value == "none":
        return 0
    if value == "triple":
        # Three masks whose XOR is the omitted column.
        return sum(1 << tour().index(mask) for mask in (14, 21, 26))
    indices = [int(x)-1 for x in value.split(',')]
    if any(i not in range(15) for i in indices) or len(set(indices)) != len(indices):
        raise ValueError("use distinct fault numbers 1 through 15")
    return sum(1 << i for i in indices)


def check(shot):
    verify_record(shot)
    report = audit(shot)
    if report["events"]:
        raise ValueError(f"unexpected detector events {report['events'][:3]}")
    syndrome, bad = outcome(shot["faults"], shot["masks"])
    if (shot['syndrome'] != syndrome or shot['accepted'] != (syndrome == 0)
            or shot['phase'] != (None if syndrome else 1+4*bad)):
        raise ValueError("logical reference disagreement")
    print(json.dumps(dict(distance=shot["d"], rounds=shot["rounds"],
                          sites=shot['sites'], measurements=shot['measurements'],
                          detectors=report['detectors'], S_used=shot['corrections'],
                          accepted=shot['accepted'], syndrome=syndrome, frame=shot['frame'],
                          output=None if syndrome else ('Z|T>' if bad else '|T>'))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    job = sub.add_parser("run", help="sample all physical records and audit one job")
    job.add_argument("-d", type=int, choices=(3, 5, 7), default=3)
    mode = job.add_mutually_exclusive_group()
    mode.add_argument("--serial", action="store_true")
    mode.add_argument("--macro", choices=MACROS, help="autonomous one-lap route")
    job.add_argument("--overlap", action="store_true",
                     help="run each intermediate dock correction alongside the next route (default NARROW)")
    job.add_argument("--slack", type=int, default=1)
    job.add_argument("--seed", type=int, default=42)
    job.add_argument("--faults", type=fault_mask, default=0,
                     help="comma-separated one-based injection numbers, or triple")
    job.add_argument("--save", type=Path)
    job.add_argument("--vcd", type=Path)
    play = sub.add_parser("audit", help="replay the saved controller and syndrome records")
    play.add_argument("record", type=Path)
    play.add_argument("--vcd", type=Path)
    read = sub.add_parser("readout", help="run causal readout-noise trials")
    read.add_argument("record", type=Path)
    read.add_argument("--shots", type=int, default=100)
    read.add_argument("--seed", type=int, default=420)
    read.add_argument("--p", type=float, default=.001)
    read.add_argument("--lookahead", type=int)
    read.add_argument("--receiver", choices=("open", "moving", "parked"), default="open",
                      help="supply the first lookahead rounds of downstream memory")
    rom = sub.add_parser("rom", help="expand every native lap to parallel physical layers")
    rom.add_argument("-d", type=int, choices=(3, 5, 7), default=3)
    rom.add_argument("path", type=Path)
    stats = sub.add_parser("verify", help="exhaustively check the phase polynomial")
    stats.add_argument("--p", type=float, default=.001)
    args = parser.parse_args()
    if args.mode == "rom":
        args.path.parent.mkdir(parents=True, exist_ok=True)
        write_rom(args.path, args.d)
        print(args.path)
    elif args.mode == "verify":
        print(json.dumps(dict(masks=tour(), patterns=verify(tour()), **probabilities(args.p))))
    elif args.mode == "readout":
        report = trial(json.loads(args.record.read_text()), shots=args.shots, p=args.p,
                       seed=args.seed, lookahead=args.lookahead, receiver=args.receiver)
        print(json.dumps(report))
    else:
        if args.mode == "run":
            if args.overlap and args.serial:
                parser.error("--overlap requires the autonomous sequencer")
            macro = args.macro or ("NARROW" if args.overlap else None)
            shot = run(args.d, seed=args.seed, slack=args.slack, faults=args.faults,
                       pin=pin_words(not args.serial), save_records=True, verify=True,
                       macro=macro, overlap=args.overlap)
            if args.save:
                args.save.parent.mkdir(parents=True, exist_ok=True)
                args.save.write_text(json.dumps(shot))
        else:
            shot = json.loads(args.record.read_text())
        check(shot)
        if args.vcd:
            args.vcd.parent.mkdir(parents=True, exist_ok=True)
            waveform(shot, args.vcd)
