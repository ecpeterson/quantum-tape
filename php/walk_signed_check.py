"""Replay recorded site detector words against the signed decoder in Icarus.

    python -m php.walk_early_rtl --site  # record both site traces
    python -m php.walk_signed_rtl        # compile the resident ROMs
    python -m php.walk_signed_check
    python -m php.walk_signed_check --extra-hits

The RTL receives only opcode, comparison index and detector frame. The
testbench reads the rest of each vector to check the response and state.
Each .cycles line records global row, opcode, local row, clocks including
admission, and the number of resident charts after that row.
"""
import argparse
from collections import Counter
from dataclasses import dataclass
import json
from random import Random
import subprocess

from .walk_early_rtl import SITE, STEMS
from .walk_frame_trace import _bits, _key_for
from .walk_hierarchy_factory import FactoryHierarchy, T_CAPTURE, occupied
from .walk_signed_rtl import BUILD, CODE, ROOT
from .walk_site_order import order


def _sites(level, tick):
    def lab(q):
        x, y = q
        return (7 + tick - (2*x-1-level.w)*level.stride) % 16, y
    assert len(set(map(lab, level.sites))) == len(level.sites)
    return sorted(level.sites, key=lab)


def pack(ca, tick):
    """Context as presented to walk_chart at tick or after its predecessor."""
    word = 0
    for k, lvl in enumerate(ca.layout):
        sites = _sites(lvl, tick)
        width = lvl.timer.bit_length() or 1
        for i, q in enumerate(sites):
            for j, field in enumerate(ca.fields[k]):
                if q in field:
                    (age,) = field[q]
                    word |= (age+1) << ((0, 384, 512)[k] + (4*i+j)*width)
            if k and ca.inbox[k].get(q, 0):
                word |= 1 << ((0, 520, 528)[k]+i)
            if k < 2:
                for j, pipe in enumerate(ca.pipes[k]):
                    if pipe.get(q, 0):
                        word |= 1 << ((530, 578)[k] + j*len(sites) + i)
    return word


@dataclass
class Row:
    """One transaction, including compact lab-order charts after the row."""
    op: int
    row: int
    frame: int
    tick: int
    partial: int
    early: int
    retire: int
    correction: int
    occupied: int
    charts: dict[int, int]
    packet: int
    hits: tuple[int, ...]

    def vector(self):
        contexts = "".join(f" {m:x} {state:x}" for m, state in self.charts.items())
        hits = "".join(f" {h:x}" for h in self.hits)
        return (f"{self.op} {self.row} {self.frame:0104x} {self.tick} {self.partial:x} "
                f"{self.early} {self.retire} {self.correction:x} {self.occupied} "
                f"{len(self.charts)}{contexts} {self.packet:x} {len(self.hits)}{hits}\n")


def _word(bits):
    return sum(int(b) << j for j, b in enumerate(bits))


def expected(stem, *, extra_hits=False, stats=None):
    """Replay the software hierarchy without feeding it future detector bits.

    The optional stress test keeps the opcodes fixed but flips extra detector
    pins. The resulting rows do not constitute a physical feedback trajectory.
    """
    path = SITE / stem
    rng = Random(2774)
    frames = json.loads((path / "frames.json").read_text())
    trace = json.loads((path / "trace.json").read_text())
    names = [entry["template"] for entry in trace]
    terminal = {"ACCEPT": "PARK", "REJECT": None}[names[-1]]
    if len(frames) != 112*len(names) + (7 if terminal else 0):
        raise ValueError(f"{stem} missing detector rows")
    names.append(terminal)
    corrections = [_word(entry["raw"]) ^ _word(entry["decoded"]) for entry in trace]
    result = json.loads((path / "results.json").read_text())
    engine = FactoryHierarchy(7, result["p"], result["idle"], 0)
    live = engine.stream()
    live.issue(_key_for(names[0]))
    line = live.line
    counts = Counter()

    def record_pair(kind, a, b, mask, bits):
        counts[kind] += 1

    line.trace = record_pair
    for lap, name in enumerate(names):
        for row in range(7 if lap == len(trace) else 112):
            if line.g.following is ... and line.t == live.issue_clock():
                following = names[lap+1]
                live.issue(_key_for(following) if following else None)
            if name is None:
                # retire(REJECT) normally supplies these seven calls internally.
                # Make them explicit so we can also check the drain states.
                frame = 0
                line.push({})
            else:
                frame = int(frames[112*lap+row], 16)
                n, value = divmod(frame, 1 << 400)
                if not 0 <= n <= 400 or value >> n:
                    raise ValueError(f"invalid frame in {stem} lap {lap+1} row {row}")
                if extra_hits and n and rng.randrange(8) == 0:
                    value ^= 1 << rng.randrange(n)
                    frame = (n << 400) | value
                live.push(_bits(value, n), labels=order(name)[row][:n])
            partial = _word(line.pred[:14])
            early = int(name == "T+Y" and row == T_CAPTURE-1)
            retire = int(lap > 0 and row == 6)
            if early and not extra_hits and (partial ^ corrections[lap]) & (1 << 10):
                raise ValueError(f"{stem} T sign changed after capture at lap {lap+1}")
            if retire and not extra_hits and partial != corrections[lap-1]:
                raise ValueError(f"{stem} correction at lap {lap} differs from site trace")
            charts = {m: pack(ca, line.clock) for m, ca in line.charts.items()}
            busy = int(any(map(occupied, line.charts.values())))
            packet = _word(line.pred[14:] if retire else line.pred)
            hits = []
            for v in sorted(line.q):
                t = line.g.pos[v][0]
                age = line.t - 1 - t
                assert 0 <= age <= 1
                # The retiring upper bank holds the whole surviving hint.
                # Compare against the software's own actual shift below.
                hint = min(line.hints.get(v, {0: 1}))
                if retire and hint & 16383:
                    raise ValueError("untransported hint")
                value = hint >> 14 if retire else hint
                hits.append((v-line.g.cuts[t]) | (age << 9) |
                            ((v in line.hints) << 10) | (value << 11))
            yield Row(CODE[name], row, frame, line.clock % 80, partial, early, retire,
                      partial if retire else 0, busy, charts, packet, tuple(hits))
            if retire:
                if name is None:
                    if busy or line.q or line.up or any(line.pred[14:]):
                        raise ValueError("unfinished REJECT drain")
                elif live.retire(_key_for(names[lap-1])) != partial:
                    raise ValueError("packet changed on retirement")
    if stats is not None:
        stats.update(assignments=dict(counts), hierarchy=dict(engine.stats))


def write_vectors(stem, *, extra_hits=False):
    path = BUILD / f"{stem}{'-extra' if extra_hits else ''}.txt"
    stats = {}
    rows = list(expected(stem, extra_hits=extra_hits, stats=stats))
    stats.update(charts=sum(len(r.charts) for r in rows), peak_charts=max(len(r.charts) for r in rows),
                 live_hit_checks=sum(len(r.hits) for r in rows))
    path.with_suffix(".coverage.json").write_text(json.dumps(stats, indent=2) + "\n")
    path.write_text("".join(r.vector() for r in rows))
    print(f"{path.stem} {len(rows)} comparisons, {sum(r.early for r in rows)} early signs, "
          f"{sum(r.retire for r in rows)} packets, {sum(len(r.charts) for r in rows)} "
          f"chart checks, peak {max(len(r.charts) for r in rows)} slots", flush=True)
    return path


def compile_sim():
    sources = [ROOT / f"rtl/walk_{name}.sv"
               for name in ("lake_cell", "chart", "chart_bank", "signed_decoder")]
    subprocess.run(["iverilog", "-g2012", f"-I{BUILD}", "-s", "bench", "-o", "signed-sim",
                    *sources, ROOT / "tests/walk_signed_tb.sv"], cwd=BUILD,
                   check=True, timeout=120)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vectors-only", action="store_true")
    parser.add_argument("--reuse-vectors", action="store_true")
    parser.add_argument("--extra-hits", action="store_true",
                        help="synthetic detector stress at fixed recorded opcodes")
    parser.add_argument("--stem", choices=STEMS)
    args = parser.parse_args()
    BUILD.mkdir(exist_ok=True, parents=True)
    if not args.vectors_only:
        compile_sim()
    for stem in (args.stem,) if args.stem else STEMS:
        name = f"{stem}{'-extra' if args.extra_hits else ''}.txt"
        if not args.reuse_vectors:
            write_vectors(stem, extra_hits=args.extra_hits)
        if not args.vectors_only:
            subprocess.run(["vvp", "signed-sim", f"+vectors={name}"], cwd=BUILD,
                           check=True, timeout=900)


if __name__ == "__main__":
    main()
