"""Run the resident two-ring decoder. No per-shot geometry on this interface."""

from functools import lru_cache
from hashlib import sha256
import os
from pathlib import Path
from shutil import which
import subprocess
from tempfile import TemporaryDirectory

from .walk_pair_grid_image import BUILD, ROOT, NAMES, image, plugin
from .walk_pair_filter_rtl import POLICIES, FilterResult, _unpack, _vertex
from .walk_pair_boxes import Boxes
from .walk_pair_cosim import fragments, trace
from .walk_pair_graph import Result

SOURCES = [
    ROOT / "rtl" / f"walk_{name}.sv"
    for name in (
        "stream_priority",
        "pair_bus",
        "pair_filter",
        "pair_boxes",
        "pair_grid",
        "pair_grid_filter",
        "pair_grid_boxes",
        "pair_decoder",
    )
]
DPI = ROOT / "tests/walk_pair_grid_dpi.cpp"


def backend():
    sim = os.environ.get("PAIR_SIM") or ("verilator" if which("verilator") else "iverilog")
    if sim not in ("verilator", "iverilog"):
        raise ValueError("expected PAIR_SIM=verilator or iverilog")
    return sim


@lru_cache(maxsize=10)
def compile_decoder(sim, d, period, levels, machine=False):
    top = "walk_pair_grid_tb"
    if machine:
        top = "walk_pair_machine_tb"
    files = [*SOURCES]
    if machine:
        files.extend(
            ROOT / "rtl" / f"walk_{m}.sv"
            for m in (
                "address_replay",
                "route_controls",
                "dock_tree",
                "pair_control",
                "pair_issue",
                "pair_machine",
            )
        )
    files.append(ROOT / "tests" / f"{top}.sv")
    params = [f"D={d}", f"PERIOD={period}", f"LEVELS={levels}"]
    if machine:
        params = []
    return compile_bench(sim, d, top, files, params)


def compile_bench(sim, d, top, files, params):
    files = list(files)
    if sim == "verilator":
        files.append(DPI)
    else:
        lib = plugin()
    digest = sha256(
        repr((params, sim, which(sim), lib.name if sim == "iverilog" else None)).encode()
    )
    for path in [*files, ROOT / "tests/walk_pair_grid_memory.svh"]:
        digest.update(path.read_bytes())
    exe = BUILD / f"{sim}-{d}-{digest.hexdigest()[:16]}"
    BUILD.mkdir(parents=True, exist_ok=True)
    if not exe.exists():
        with TemporaryDirectory(dir=BUILD) as folder:
            dest = Path(folder) / "exec"
            if sim == "verilator":
                cmd = [
                    sim,
                    "--binary",
                    "--timing",
                    "--build-jobs",
                    "4",
                    "-Wno-fatal",
                    "--top-module",
                    top,
                    "--Mdir",
                    folder,
                    *["-G" + p for p in params],
                ]
            else:
                cmd = [
                    "iverilog",
                    "-g2012",
                    "-s",
                    top,
                    "-L",
                    lib.parent,
                    "-m",
                    lib.stem,
                    *["-P" + top + "." + p for p in params],
                ]
            run = subprocess.run(
                [*cmd, "-I" + str(ROOT / "tests"), "-o", dest, *files],
                capture_output=True,
                text=True,
            )
            if run.returncode:
                raise RuntimeError(run.stdout[-500:] + run.stderr[-2000:])
            dest.replace(exe)
    return (str(exe),) if sim == "verilator" else ("vvp", str(exe))


def stimulus(blocks, policy, through):
    """Only role-independent local reports and previously installed choices.

    No coordinates, absolute times of individual blocks, shared-check maps,
    adjacency, sorted canonical addresses, geometry-selected subregions,
    corrections or hints are supplied. The through register gates future hits.
    """
    choices = []
    hits = []
    for b, block in enumerate(blocks):
        choices.append(int(block.piece.name in ("S", "S+NARROW", "PORT", "FIX1")))
        for i in block.hits:
            if not 0 <= i < (1 << 20) - 1:
                raise ValueError("local address overflow")
            hits.append((b << 20) + i + 1)
    header = (
        f"{POLICIES[policy]} {65535 if through is None else through} {len(choices)} {len(hits)}\n"
    )
    return header + "".join(f"{b}\n" for b in choices) + "".join(f"{v:x}\n" for v in hits)


def execute(d, period, levels, stim, sim=None, machine=False):
    command = compile_decoder(sim or backend(), d, period, levels, machine)
    rom = image(d)
    with TemporaryDirectory(dir=BUILD) as folder:
        path = Path(folder) / "reports"
        path.write_text(stim)
        run = subprocess.run(
            [*command, f"+GRID_ROM={rom}", f"+INPUT={path}"], capture_output=True, text=True
        )
        if run.returncode:
            raise ValueError(f"resident decoder failed {run.stdout[-600:]} {run.stderr[-500:]}")
    return run.stdout.splitlines()


def parse(lines, levels, *, terminal=False):
    """Unpack and validate observation strobes. Only P strobes drive the controller."""
    codes = []
    coords = {}
    hits = []
    masks = {}
    overrides = {}
    left = []
    wins = []
    stages = [0]
    commits = []
    groups = []
    metrics = None
    word = 0
    filt_word = 0
    box_word = 0
    for line in lines:
        if not line or line.startswith("-") or "$finish" in line:
            continue
        tag, *fields = line.split()
        if tag == "I":
            codes.append(NAMES[int(fields[0]) - 1])
        elif tag == "H":
            vertex, pos = (int(x, 16) for x in fields)
            v = _vertex(vertex)
            if hits and hits[-1] >= v:
                raise ValueError("out-of-order detector")
            hits.append(v)
            coords[v] = (pos >> 32, pos >> 16 & 65535, pos & 65535)
        elif tag == "C":
            k, packed, a, b = (int(x, 16) for x in fields)
            slots = [packed >> (16 * j) & 65535 for j in range(8)]
            group = tuple(hits[i - 1] for i in slots if i)
            if k == 3:
                (v,) = group
                left.append(v)
                continue
            ca, cb = _unpack(a), _unpack(b)
            if k == 2:
                group = tuple(sorted(group))
                if ca[0] ^ cb[0] != frozenset(group):
                    raise ValueError("resident physical cover mismatch")
                overrides[group] = (ca, cb) if cb[0] else (ca,)
            elif k != 1:
                raise ValueError("invalid physical event")
            wins.append(group)
            masks[group] = ca[1] ^ cb[1]
            filt_word ^= masks[group]
        elif tag == "W":
            r = int(fields[0])
            key, ids, owners, packet = (int(x, 16) for x in fields[1:])
            if r < 2 or r & (r - 1) or r.bit_length() - 1 > levels:
                raise ValueError("unexpected scale")
            while len(stages) < r.bit_length() - 1:
                stages.append(0)
            stages[-1] += 1
            center = ((key >> 32) - r // 2, (key >> 16) & 65535, (key & 65535) - r // 2)
            bits = 0
            for i in range(4):
                bits ^= ((packet >> (14 * i)) & 16383) << (14 * ((owners >> (8 * i)) & 255))
            box_word ^= bits
            commits.append((r, center, bits))
            members = [(ids >> (28 * i)) & 0xFFFFFFF for i in range(8)]
            groups.append(tuple(_vertex(x) for x in members if x))
        elif tag == "P":
            i, m = (int(x, 16) for x in fields)
            word |= m << (14 * i)
        elif tag == "D":
            metrics = list(map(int, fields))
        else:
            raise ValueError(line)
    if terminal:
        # The station port consumes the packets directly. In the top bench
        # the trace port shows claims and emitted descriptors, not a readback.
        return codes, coords, masks, overrides, list(zip(commits, groups, strict=True))
    if not metrics or metrics[1] != len(hits) or word != filt_word ^ box_word:
        raise ValueError(
            ("resident packet reduction", metrics, len(hits), hex(word ^ filt_word ^ box_word))
        )
    pending, seen, cycles, anchors, possible, lookups, search, *peaks = metrics
    if pending:
        stages.extend([0] * (levels - len(stages)))
    if len(left) + sum(map(len, wins)) != seen:
        raise ValueError("resident physical accounting")
    physical = FilterResult(
        filt_word,
        tuple(left),
        wins,
        masks,
        overrides,
        dict(hits=seen, rows=anchors, possible=possible, lookups=lookups, search_rows=search),
    )
    boxes = Boxes(
        box_word,
        pending,
        tuple(stages),
        commits,
        groups,
        dict(zip(("peak_hits", "peak_lanes", "peak_vertices", "peak_arcs"), peaks, strict=True)),
    )
    return codes, coords, word, physical, boxes, cycles


def solve(tape, through, record, selector):
    stim = stimulus(tape.blocks, tape.policy, through)
    levels = len(tape.scales)
    lines = execute(tape.d, tape.period, levels, stim)
    codes, coords, word, phys, boxes, cycles = parse(lines, levels)
    if codes != [b.piece.name for b in tape.blocks]:
        raise ValueError(("resident program diverged", codes))
    # Everything below is verification, statistics and UI annotation. None
    # of the reference graph's functions supply inputs to the hardware.
    hits = set(coords)
    available = {v for v in tape.hits if through is None or tape.raw(v)[0] <= through}
    if hits != available or any(tape.raw(v) != p for v, p in coords.items()):
        raise ValueError(("resident detector mismatch", len(hits), len(available)))
    history = trace(tape, hits, phys, boxes, selector, coords) if record else {}
    actual = Result(
        word,
        boxes.pending,
        len(hits),
        len(phys.wins),
        tuple(boxes.stages),
        history,
        len(phys.remaining),
        len(phys.overrides),
    )
    stats = dict(
        raw=sum(len(b.hits) for b in tape.blocks),
        hits=len(hits),
        forwarded=actual.forwarded,
        packets=sum(
            len(list(fragments(m)))
            for m in [*phys.masks.values(), *(m for _, _, m in boxes.commits)]
        ),
        filter=phys.stats,
        boxes=boxes.stats,
        clocks=cycles,
        pieces=len(codes),
        replacements=actual.replacements,
        stages=actual.stages,
        digest=sha256(word.to_bytes(448, "little")).hexdigest()[:16],
    )
    return actual, stats
