"""Icarus bridge for the two-ring register and control datapath.

The testbench supplies folded observation taps, voted decoder correction
packets and, in programmed mode, the local computer instruction at retirement.
The simulator can synthesize taps for a sampled branch-conditioned history
with observations(). For a differential check, supply those taps unchanged
to both controllers.
"""

from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
SIGNALS = (
    "ready disagree fault done exhausted head_valid branch check_valid send_port retry "
    "start_cx select_valid install return_cx checks fx fz port_frame data_frame out_frame"
).split()


@lru_cache(maxsize=2)
def _build(programmed=False):
    src = [ROOT / "rtl/walk_pair_control.sv", ROOT / "tests/walk_pair_control_tb.sv"]
    suffix = sha256(b"\0".join(p.read_bytes() for p in src)).hexdigest()[:16]
    folder = ROOT / "build/pair"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"control-{int(programmed)}-{suffix}.vvp"
    if not path.exists():
        with TemporaryDirectory(dir=folder) as folder:
            temp = Path(folder) / path.name
            subprocess.run(
                [
                    "iverilog",
                    "-g2012",
                    "-s",
                    "walk_pair_control_tb",
                    f"-Pwalk_pair_control_tb.PROGRAMMED={int(programmed)}",
                    "-o",
                    temp,
                    *src,
                ],
                check=True,
            )
            temp.replace(path)
    return path


def _trip(value, bits):
    if not 0 <= value < (1 << bits):
        raise ValueError("packet overflow")
    return value | value << bits | value << (2 * bits)


@dataclass(frozen=True)
class Beat:
    """One retired decoder packet and the available raw meter taps."""

    index: int
    packet: int = 0
    compute: int = 0
    raw: int = 0
    zz: int = 0
    valid: bool = True
    flip: int = 0

    def encode(self):
        if not 0 <= self.index < 64 or not 0 <= self.raw < 16 or not 0 <= self.flip < 8:
            raise ValueError("tag, meter or injection outside its field")
        return (
            f"{int(self.valid):x} {self.index:x} {_trip(self.packet, 14):x} "
            f"{_trip(self.compute, 10):x} {self.raw:x} {_trip(self.zz, 1):x} {self.flip:x}\n"
        )


def simulate(beats, limit=3, *, schedule=None, invert_s=False):
    """Execute valid and stalled edges. Optional schedule bit 0 retires first."""
    if not 1 <= limit <= 255:
        raise ValueError("attempt limit must be in 1..255")
    stimulus = "".join(b.encode() for b in beats)
    args = []
    if schedule is not None:
        if not 0 <= schedule < 1 << (35 * limit):
            raise ValueError("schedule exceeds the attempt limit")
        args = [f"+schedule={schedule:x}", f"+invert={int(bool(invert_s))}"]
    result = subprocess.run(
        ["vvp", _build(schedule is not None), f"+limit={limit}", *args],
        input=stimulus,
        capture_output=True,
        text=True,
        check=True,
    )
    rows = [
        dict(zip(SIGNALS, (int(v, 16) for v in line.split()), strict=True))
        for line in result.stdout.splitlines()
    ]
    if len(rows) != stimulus.count("\n"):
        raise ValueError("missing controller sample")
    return rows


def _packet(word, i):
    return (word >> (14 * i)) & 0x3FFF


def observations(run, word):
    """Generate raw taps for the existing branch-conditioned sampling convention.

    The reference simulator first fixes the 15 installed equiprobable choices.
    Undo the reference frame to obtain their raw head measurements. The
    physical CHECK read is sampled with the attempt coin in the corrected
    basis, then the reference Z signs are undone. Partial head records use
    a zero-padded suffix which cannot affect the earlier head taps. These
    operations take place in the stimulus generator, outside the RTL.
    """
    from .walk_factory_theory import signature
    from .walk_pair import read_check

    records = []
    for job in run.attempts:
        indices = job.indices
        if len(indices) > 34:
            raise ValueError("expected at most 34 source packets")

        def packets(value):
            return [_packet(value, k) for k in indices] + [0] * (35 - len(indices))

        corr = signature(packets(word), job.branches)
        heads = job.branches ^ corr.selector
        check = 0
        if len(indices) == 34:
            measured = read_check(packets(word ^ run.tape.faults), job.branches, job.coin)
            check = measured ^ (corr.z >> 1)
        records.append((heads, check))
    return records


def transactions(run, word, *, raw=None, upstream=None, stage="final"):
    """Present a chronological prefix without exposing future packet bits.

    At head i only fields through lap 2i+1 and bit 10 of lap 2i+2
    (zero-based) have reached the interface. CHECK needs through lap 32.
    Selection needs data through lap 34 and bit 10 of FIX. The other
    consumer signs are unavailable until the final scoring cut.
    """
    if not run.attempts or word < 0:
        raise ValueError("need an attempt and a correction word")
    if upstream is None:
        upstream = observations(run, word)
    if type(stage) is int and 0 <= stage < 15:
        last = 2 * stage + 1
    elif stage == "check":
        last = 32
    elif stage == "select" and raw in (0, 1):
        last = 34
    elif stage == "final" and raw in (0, 1, None):
        last = 34 if raw is None else 35
    else:
        raise ValueError("expect head 0..14, check, select or final with appropriate raw tap")
    beats = []
    for a, (attempt, (heads, checks)) in enumerate(zip(run.attempts, upstream, strict=True)):
        current = a == len(run.attempts) - 1
        end = last if current else 34
        required = min(34, end + 2)
        if len(attempt.indices) < required or len(run.segments) < a * 35 + min(35, end + 2):
            raise ValueError("missing source or data packets")
        if not 0 <= heads < 32768 or not 0 <= checks < 16:
            raise ValueError("invalid source parity taps")
        for k in range(end + 1):
            compute = 0
            if k < 35:
                i, _ = run.segments[a * 35 + k]
                compute = _packet(word, i)
            tap = zz = packet = 0
            if k < 34:
                packet = _packet(word, attempt.indices[k])
                if k < 30 and k % 2:
                    tap = (heads >> (k // 2)) & 1
                    zz = (_packet(word, attempt.indices[k + 1]) >> 10) & 1
                elif k == 32:
                    tap = checks
            elif k == 34 and current and raw is not None:
                packet = _packet(word, run.port)
                tap = raw
                zz = (_packet(word, run.tail) >> 10) & 1
            elif k == 35:
                packet = _packet(word, run.tail)
            beats.append(Beat(k, packet, compute, tap, zz))
    return beats


def drive(run, word, *, raw=None, limit=3, upstream=None, stage="final"):
    """Clock the controller through the requested decision cut or final frame.

    run is a possibly partial walk_pair.Run. word packs decoder corrections
    by Tape index. upstream is a sequence of (raw_head_word, raw_check_nibble)
    pairs, one per attempt. raw is the first consumer parity in the same
    convention as Run.execute. Omit raw on an exhausted final attempt.
    """
    beats = transactions(run, word, raw=raw, upstream=upstream, stage=stage)
    schedule = None
    if getattr(run, "program", None) is not None:
        # Each attempt contributes 35 consecutive computer packets. Do
        # not expose a later instruction when simulating an early cut.
        retired = sum(b.index < 35 for b in beats)
        schedule = sum((gate == "CX") << i for i, (_, gate) in enumerate(run.segments[:retired]))
    invert_s = raw is not None and getattr(run, "invert_s", False)
    rows = simulate(beats, limit, schedule=schedule, invert_s=invert_s)
    attempts = []
    decision = data = port = factory = frame = None
    cx_count = 0 if schedule is None else schedule.bit_count()
    trace = []
    for cycle, (b, r) in enumerate(zip(beats, rows, strict=True), 1):
        if r["fault"]:
            raise ValueError(f"controller fault at cycle {cycle}, packet {b.index}")
        if b.index == 0:
            attempts.append(
                dict(
                    branches=0,
                    heads=[],
                    syndrome=None,
                    accepted=None,
                    retry=False,
                    cx=False,
                    exhausted=False,
                )
            )
        job = attempts[-1]
        if r["head_valid"]:
            job["branches"] |= r["branch"] << len(job["heads"])
            job["heads"].append(r["branch"])
        if r["check_valid"]:
            job.update(
                syndrome=r["checks"],
                accepted=bool(r["send_port"]),
                retry=bool(r["retry"]),
                cx=bool(r["start_cx"]),
                exhausted=not (r["send_port"] or r["retry"]),
            )
        if schedule is not None and b.index == 34:
            job["cx"] = bool(schedule >> (cycle - 1) & 1)
        if r["select_valid"]:
            decision = r["install"]
            data = r["data_frame"]
            port = r["port_frame"]
            factory = r["fx"] | r["fz"] << 1
        cx_count += r["start_cx"] + r["return_cx"]
        if r["done"] and not r["exhausted"]:
            frame = r["out_frame"]
        trace.append(dict(index=b.index, fx=r["fx"], fz=r["fz"], data=r["data_frame"]))
    if stage == "final" and not rows[-1]["done"]:
        raise ValueError("controller needs another packet or attempt")
    return dict(
        attempts=attempts,
        decision=decision,
        data=data,
        port=port,
        factory=factory,
        frame=frame,
        cx_count=cx_count,
        exhausted=bool(rows[-1]["exhausted"]),
        cycles=len(rows),
        trace=trace,
    )
