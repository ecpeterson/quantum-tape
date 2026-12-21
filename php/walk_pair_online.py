"""Sample the two-ring circuit against one persistent streaming RTL process.

The sampler supplies physical M/MX results up to each decision.
Later pieces are drawn after reading the answer.
"""

from queue import Queue, Empty
import subprocess
from threading import Thread

from .walk_pair_host import bench_header, packet
from .walk_pair_program import DEFAULT, EARLY, JUST_IN_TIME, NEGATIVE, Program, branch_target
from .walk_pair_readouts import capture, samples
from .walk_pair_graph import Tape
from .walk_pair_stream import command, validate
from .walk_pair_rtl import Experiment, require


class ReferenceTape(Tape):
    """Check decisions in software without needing the expanded geometry file."""

    def __init__(self, d, *, policy):
        super().__init__(d, policy=policy, fast=True)
        self.record_packets = True
        self.log = []
        self.final = None

    def solve(self, through=None, record=False, selector=None):
        result = super().solve(through, record, selector)
        self.log.append({})
        if through is None:
            self.final = result
        return result


class Coupled(Experiment):
    """The stream supplies every branch. The existing passes check each answer."""

    def __init__(self, *args, full_audit=False, program=DEFAULT, **kwargs):
        if full_audit and program != DEFAULT:
            raise ValueError("the older full-history RTL audit covers only the original schedule")
        super().__init__(
            *args, program=program, reference_tape=None if full_audit else ReferenceTape, **kwargs
        )

    def _read(self):
        try:
            for line in self.process.stdout:
                line = line.strip()
                self.trace.append(line)
                if line.startswith(("J ", "C ", "F ", "X ")):
                    self.answers.put(line)
        finally:
            self.answers.put(None)

    def control(self, result, stage, through, raw=None):
        heads, checks = self.upstream[-1]
        final = stage == "final"
        if final:
            through = max(b.start + b.piece.rows for b in self.tape.blocks)
        else:
            # The simulated instrument samples a projection. The only data
            # sent to the device are the corresponding M/MX results.
            tap = raw if stage == "select" else checks if stage == "check" else (heads >> stage) & 1
            self.meters.append(tap)
        message = samples(self.tape.blocks, self.next_row, through, meters=self.meters)
        if self.records is not None:
            self.records.append(message)
        self.process.stdin.write(message)
        self.process.stdin.flush()
        self.next_row = through + 1
        try:
            answer = self.answers.get(timeout=180)
        except Empty as err:
            raise RuntimeError(("unanswered sensor row", through, self.trace[-3:])) from err
        require(answer is not None, "stream stopped", through, self.trace[-4:])
        kind, *values = answer.split()
        # The independent decoder and controller do not feed the serial
        # link. Compare their interpretation only after the device replies.
        out = super().control(result, stage, None if final else through, raw)
        attempt = out["attempts"][-1]
        if final:
            require(kind == ("X" if out["exhausted"] else "F"), "wrong final event", answer)
            if kind == "F":
                frame = int(values[0], 16)
                require(out["frame"] == frame, "stream frame", answer)
                out["frame"] = frame
        else:
            at, value = map(int, values)
            require(
                at == through and kind == ("C" if stage == "check" else "J"),
                "unexpected reply",
                answer,
            )
            if stage == "check":
                require(attempt["syndrome"] == value, "stream CHECK", answer)
                attempt.update(syndrome=value, accepted=value == 0)
            elif stage == "select":
                require(out["decision"] == value, "stream S", answer)
                out["decision"] = value
            else:
                branches = self.attempts[-1].branches | (value << stage)
                require(attempt["branches"] == branches, "stream T", answer)
                attempt["branches"] = branches
        if self.verbose:
            print("t", through, answer, flush=True)
        return out

    def run(self, *, record=True, verbose=False, retain_inputs=False):
        if self.d != 7 or not self.rtl or self.fixture is not None:
            raise ValueError("coupled sampling uses fresh distance-seven shots")
        self.verbose = verbose
        self.next_row = 0
        self.records = [] if retain_inputs else None
        self.verified = None
        self.meters = []
        self.answers = Queue()
        self.trace = []
        with subprocess.Popen(
            [*command("-", shared=True), "+ONLINE"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        ) as process:
            self.process = process
            thread = Thread(target=self._read, daemon=True)
            thread.start()
            try:
                header = bench_header(self.program, self.limit, self.tape.policy)
                if self.records is not None:
                    self.records.append(header + "\n")
                process.stdin.write(header + "\n")
                with capture():
                    result = super().run(record=record)
                process.stdin.close()
                status = process.wait(timeout=60)
                thread.join()
                require(
                    status == 0 and self.answers.get_nowait() is None,
                    "stream termination",
                    self.trace[-5:],
                )
                result["rtl"]["script"] = self.program.to_bytes().hex()
                result["rtl"]["streamFeedback"] = True
                result["rtl"].update(mode="live", filter=self.tape.policy)
                self.verified = verify_fresh(
                    result, self.trace, [b.piece.name for b in self.tape.blocks]
                )
                return result
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
                thread.join()


def verify_fresh(result, lines, templates):
    """Check a new program before consulting any archived results."""
    from .walk_address import compile_gate

    hw = result["rtl"]
    hw.update(program=compile_gate("CX", 0, 4).hex(), machine=dict(templates=templates))
    if result["exhausted"] or "hits" not in result:
        # No consumer cut on exhaustion. With record=False the reference
        # also omits the per-hit oracle. Still check all issues and gates.
        from .walk_pair_host import verify_program
        from .walk_pair_stream import NAMES, gate_lane, verify_gates

        actual = [NAMES[int(s.split()[1]) - 1] for s in lines if s.startswith("I ")]
        require(actual == templates, "wrong geometry prefix")
        code = [list(map(int, s.split()[1:])) for s in lines if s.startswith("K ")]
        lanes = [gate_lane(s.split()[1:]) for s in lines if s.startswith("G ")]
        return dict(
            computer=verify_program(result, code),
            issue=verify_gates(templates, lanes, 112 * result["laps"]),
        )
    report = validate(dict(result, id=result.get("id", "live")), lines, fresh=True)
    hw.update(
        pins=report["pins"],
        laps=[int(s.split()[2]) for s in lines if s.startswith("L ")],
        frame=report["frame"],
    )
    return report


def main():
    import argparse
    import json

    from .walk_pair_stream import ARCHIVE

    examples = {"original": DEFAULT, "early": EARLY, "on-pass": JUST_IN_TIME, "inverse": NEGATIVE}
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--program", choices=examples, default="original")
    group.add_argument("--hex", help="compiled program bytes including length and CRC, in hex")
    parser.add_argument("--limit", type=int, choices=(1, 2, 3), default=3, help="maximum attempts")
    parser.add_argument("--emit", action="store_true", help="show the request without simulation")
    args = parser.parse_args()
    try:
        program = (
            Program.from_bytes(bytes.fromhex(args.hex))
            if args.hex is not None
            else examples[args.program]
        )
    except ValueError as error:
        parser.error(str(error))
    print(*program.listing(), sep="\n")
    wire = packet(program, limit=args.limit)
    print(f"{len(wire) * 8} serial bits   {wire.hex()}")
    accepted, exhausted = program.targets(args.limit)
    targets = set().union(*accepted)
    print("Possible successful targets  " + " or ".join(sorted(targets)))
    print("Ideal prefix on exhaustion  " + " or ".join(sorted(exhausted)))
    if len(targets) > 1:
        print("Warning: feedback can change the logical operation. Fidelity is branch-specific.")
    if args.emit:
        return
    trial = Coupled(7, 2e-4, 4024, limit=args.limit, program=program)
    result = trial.run(verbose=True)
    if result["exhausted"]:
        prefix = "CX04" if result["cx_count"] % 2 else "identity"
        require(prefix in exhausted, "impossible exhausted prefix", prefix)
        print(f"Exhausted after {result['laps']} laps. The ideal prefix is {prefix}.")
        return
    stream = trial.verified
    if program == DEFAULT and args.limit == 3:
        saved = next(r for r in json.loads(ARCHIVE.read_text())["runs"] if r["id"] == "live")
        require(
            result["hits"] == saved["hits"] and result["fidelity"] == saved["fidelity"],
            "fresh shot diverged",
        )
        for key in (
            "cycles",
            "resident",
            "commits",
            "forwarded",
            "sweeps",
            "issue",
            "logical",
            "computer",
        ):
            require(stream[key] == saved["rtl"]["stream"][key], "different live trace", key)
    cx = [
        t // 112 for t, lap, _, _, _, take, _ in stream["computer"]["issues"] if take and lap < 35
    ]
    target = branch_target(len(cx) % 2, stream["computer"]["inverse"])
    require(target in accepted[len(result["attempts"]) - 1], "impossible branch target", target)
    print(f"Outward CX laps {cx}. Branch target is {target}.")
    print(
        f"Verified {result['laps']} laps, {len(stream['commits'])} claims, "
        f"{len(stream['logical']['meters'])} local decisions, "
        f"correction {stream['frame']:#05x}, physical frame {stream['logical']['physicalFrame']:#05x}"
    )


if __name__ == "__main__":
    main()
