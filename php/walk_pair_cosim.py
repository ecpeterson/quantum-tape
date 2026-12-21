"""RTL transport for the coupled two-ring decoder.

The integrated path reads fixed geometry ROM from RTL. Separate bus helpers
remain for unit tests. The software solver is a comparison oracle.
"""

from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess

from .walk_pair_graph import Tape


ROOT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=4)
def build(top, *modules):
    name = f"walk_pair_{top}"
    inputs = [
        *(ROOT / f"rtl/{mod}.sv" for mod in modules),
        ROOT / f"rtl/{name}.sv",
        ROOT / f"tests/{name}_tb.sv",
    ]
    key = sha256(b"\0".join(p.read_bytes() for p in inputs)).hexdigest()[:16]
    out = ROOT / f"build/pair/{top}-{key}.vvp"
    out.parent.mkdir(parents=True, exist_ok=True)
    if not out.exists():
        with TemporaryDirectory(dir=out.parent) as tmp:
            exe = Path(tmp) / out.name
            subprocess.run(
                ["iverilog", "-g2012", "-s", name + "_tb", "-o", exe, *inputs], check=True
            )
            exe.replace(out)
    return out


def simulate(exe, stimulus):
    p = subprocess.run(["vvp", exe], input=stimulus, capture_output=True, text=True)
    if p.returncode or p.stderr:
        raise ValueError(f"Icarus failure {exe.name} {p.stderr} {p.stdout[-500:]}")
    return p.stdout.splitlines()


def ingress(tape, through=None):
    # Both sides of a shared check arrive separately with the same address.
    samples = []
    for i, block in enumerate(tape.blocks):
        if through is not None and block.start > through:
            continue
        for local in block.hits:
            v = tape.address(i, local)
            if through is None or tape.raw(v)[0] <= through:
                if v[0] >= 256 or not 0 <= v[1] < 1 << 24:
                    raise ValueError("detector address overflow")
                samples.append(v[0] << 24 | v[1])
    rows = simulate(
        build("bus"), f"0 {len(samples)}\n" + "".join(f"{v:x}\n" for v in sorted(samples))
    )
    out = []
    for line in rows:
        key, value = line.split()
        if key != "h":
            raise ValueError("bad ingress reply")
        out.append(divmod(int(value, 16), 1 << 24))
    if out != sorted(v for v in tape.hits if through is None or tape.raw(v)[0] <= through):
        raise ValueError("incorrect shared check parity")
    return set(out), len(samples)


def fragments(mask):
    if mask < 0 or mask.bit_length() > 256 * 14:
        raise ValueError("correction exceeds owner bank")
    while mask:
        owner = ((mask & -mask).bit_length() - 1) // 14
        value = (mask >> (14 * owner)) & 16383
        mask ^= value << (14 * owner)
        yield owner, value


def accumulate(corrections):
    packets = [f"{i:x} {value:x}\n" for m in corrections for i, value in fragments(m)]
    out = simulate(build("bus"), f"1 {len(packets)}\n" + "".join(packets))
    word = 0
    for line in out:
        tag, k, m = line.split()
        if tag != "p":
            raise ValueError("bad packet reply")
        word |= int(m, 16) << (14 * int(k, 16))
    return word, len(packets)


def trace(tape, hits, physical, boxes, selector, coords):
    ordered = sorted(hits, key=lambda v: (coords[v], v))
    ids = {v: i for i, v in enumerate(ordered)}
    events = []
    claimed = set()

    def commit(group, mask, center, r):
        group = tuple(group)
        if not group or claimed.intersection(group) or len(set(group)) != len(group):
            raise ValueError("empty or duplicate RTL claim")
        claimed.update(group)
        times = [coords[v][0] for v in group]
        at = min(times) + tape.delays[1 + tape.scales.index(r) if r else 0]
        if at < max(times):
            raise ValueError("early claim")
        t, x, y = center
        events.append(
            dict(
                t=t,
                x=2 * x,
                y=2 * y,
                r=r,
                at=at,
                hits=sorted(ids[v] for v in group),
                selector=selector(mask) if selector else 0,
                packets=list(fragments(mask)),
            )
        )

    for group in physical.wins:
        commit(group, physical.masks[group], coords[group[0]], 0)
        if group in physical.overrides:
            # Keep both physical supports, including detectors canceled in
            # their XOR. Two different IDs can have identical coordinates.
            cover = physical.overrides[group]
            hidden = sorted({v for support, _ in cover for v in support if v not in group})
            events[-1].update(
                cover=[
                    dict(
                        hits=sorted(ids[v] for v in support if v in group),
                        packets=list(fragments(label)),
                    )
                    for support, label in cover
                ],
                hidden=[[t, 2 * x, 2 * y] for t, x, y in map(tape.raw, hidden)],
            )
    if hits - claimed != set(physical.remaining):
        raise ValueError("incorrect filter remainder")
    for (r, (t, x, y), m), group in zip(boxes.commits, boxes.groups, strict=True):
        commit(group, m, (t, x * tape.width // tape.period, y), r)
    if not boxes.pending and claimed != hits:
        raise ValueError("unaccounted detection")
    return dict(
        hits=[[t, 2 * x, 2 * y] for t, x, y in map(coords.__getitem__, ordered)],
        boxes=sorted(events, key=lambda e: e["at"]),
        delays=tape.delays,
    )


def canonical(history):
    return sorted(
        (e["at"], e["t"], e["x"], e["y"], e["r"], tuple(sorted(e["hits"])), e["selector"])
        for e in history["boxes"]
    )


class HardwareTape(Tape):
    def __init__(self, d, *, policy):
        super().__init__(d, policy=policy, fast=True)
        self.log = []
        self.final = None

    def solve(self, through=None, record=False, selector=None):
        from .walk_pair_grid import solve

        actual, stats = solve(self, through, record, selector)
        history = actual.history
        # On the final recording also compare every commit and selector sign.
        expected = super().solve(through=through, record=record, selector=selector)
        for key in ("word", "pending", "hits", "filters", "stages", "forwarded", "replacements"):
            if getattr(actual, key) != getattr(expected, key):
                raise ValueError(
                    ("RTL disagreement", through, key, getattr(actual, key), getattr(expected, key))
                )
        if record and (
            expected.history["hits"] != history["hits"]
            or canonical(expected.history) != canonical(history)
        ):
            raise ValueError("incorrect per-group RTL trace")
        self.log.append(stats)
        if through is None:
            self.final = actual
        return actual
