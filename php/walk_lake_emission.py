"""Audit gate instructions produced by protected RTL against the circuit sampler.

The reference is reconstructed solely from physical lifetimes, contacts
and stationary visits. Neither the expected gates nor the mask schedule
are fed into the device. The compact check validates the inputs to the
combinational gate arrays. --full also compares every site on every row.
"""

import argparse
import json
from collections import Counter, defaultdict
from functools import lru_cache, partial
from pathlib import Path
from tempfile import TemporaryDirectory

from .walk_lake_rect import _plan
from .walk_lake_rtl import INDEX, compile_rtl
from .walk_lake_station_gates import station


def place(a, t, p):
    return 7 * (a // 7) + (a % 7 + t // p) % 7


def index(d, a, phase, x, y):
    p = 2 * d + 2
    x += phase
    y += phase % 2
    if (x - y) % 2:
        raise ValueError("off-lattice instruction")
    panel = place(a, x, p) + 7 * (y // p)
    return (panel * p + y % p) * (d + 1) + (x % p) // 2


@lru_cache(maxsize=1200)
def rectangle(d, addr, phase, shape, prep, read, opening, split):
    # Use the actual sampler locations including noninteracting idles.
    p = 2 * d + 2
    count = 28 * p * (d + 1)
    word = 0
    for k, op, sites in _plan(
        d, shape, phase % 2, prep, read, opening, split
    ).locations:
        for j, (x, y) in enumerate(sites):
            if op == "CX":
                u, v = sites[1 - j]
                code = 6 + 4 * j + 2 * (v > y) + (u > x)
            else:
                code = {"I": 1, "R": 2, "RX": 3, "M": 4, "MX": 5}[op]
            bit = 5 * (k * count + index(d, addr, phase, x, y))
            if (word >> bit) & 31:
                raise ValueError("multiple gates on one site")
            word |= code << bit
    return word


def parked(d, a, offset, kind, tick):
    row = station(d, kind).gates[tick]
    n = 2 * (d + 1) ** 2
    word = 0
    for q in range(n * 6):
        code = row >> (5 * q) & 31
        if code:
            y, x = divmod(q % n, d + 1)
            word |= code << (
                5 * (q // n * 28 * n + index(d, a, offset, 2 * x + y % 2, y))
            )
    return word


def verify(path, run, d, stop, *, full, expanded=None):
    """Sweep physical events once. A compressed descriptor must not
    cross a change in topology, phase wrap, reset or report edge."""
    p = 2 * d + 2
    lives = run["life"]
    births = defaultdict(list)
    ends = defaultdict(list)
    joins = defaultdict(list)
    splits = defaultdict(list)
    cuts = {stop}

    def boundary(t):
        cuts.update((t - 1, t, t + 1))

    for i, l in enumerate(lives):
        births[l["birth"]].append(i)
        boundary(l["birth"])
        if l["end"] is not None:
            ends[l["end"]].append(i)
            boundary(l["end"])
    for link in run["contacts"]:
        joins[link["start"]].append(link)
        splits[link["stop"]].append(link)
        boundary(link["start"])
        boundary(link["stop"])
    visits = {}
    for is_read, shots in enumerate((run["sources"], run.get("readers", ()))):
        for shot in shots:
            t = shot["t"]
            a = place(INDEX[lives[shot["i"]]["slot"]], t, p)
            kind = "MY" if is_read else shot["kind"]
            start = t if is_read else t - shot["rounds"]
            for j in range(shot["rounds"]):
                if start + j in visits:
                    raise ValueError("overlapping instruments")
                visits[start + j] = (kind, a, t % p, j)
                cuts.update((start + j, start + j + 1))
    seen = set()
    if expanded is not None:
        trace, lines = expanded
        with lines.open() as fd:
            grids = [int(line, 16) for line in fd]
        if len(trace) != stop or set(trace) != set(range(len(grids))):
            raise ValueError("incomplete gate dictionary")
    live = set()
    links = {}
    stats = Counter()
    next_t = 0
    with Path(path).open() as stream:
        for line in stream:
            t, k, *fields = line.split()
            t, k = int(t), int(k)
            if t != next_t or not 1 <= k <= p - t % p:
                raise ValueError(f"bad acquisition at {t}, expected {next_t}")
            if k > 1 and (
                t in visits
                or t in joins
                or t + 1 in splits
                or t + 1 in ends
                or any(lives[i]["prep"] for i in births.get(t, ()))
            ):
                raise ValueError(f"extended a pulse at {t}")
            if any(s in cuts for s in range(t + 1, t + k)):
                # t-1 before a birth or t+1 after a read is not
                # necessarily itself an event. Check exact rows below.
                for s in range(t + 1, t + k):
                    if (
                        s in births
                        or s in ends
                        or s + 1 in ends
                        or s in joins
                        or s in splits
                        or s + 1 in splits
                        or s in visits
                    ):
                        raise ValueError(f"missed boundary at {s} inside {t}+{k}")
            next_t = t + k
            for i in ends.get(t, ()):
                live.remove(i)
            live.update(births.get(t, ()))
            for c in splits.get(t, ()):
                del links[c["a"]]
            for c in joins.get(t, ()):
                links[c["a"]] = c
            occupied = zz = xx = ix = iz = rx = rz = 0
            opening = int(t in joins)
            split = int(t + 1 in splits)
            hidden = {v["b"] for v in links.values()}
            tiles = []
            for i in live:
                l = lives[i]
                a = place(INDEX[l["slot"]], t, p)
                if occupied >> a & 1:
                    raise ValueError("two lifetimes on one panel")
                occupied |= 1 << a
                if i in hidden:
                    continue
                prep = l["prep"] if t == l["birth"] else None
                read = l["read"] if t + 1 == l["end"] else None
                if prep == "X":
                    ix |= 1 << a
                if prep == "Z":
                    iz |= 1 << a
                if read == "X":
                    rx |= 1 << a
                if read == "Z":
                    rz |= 1 << a
                if i in links:
                    if links[i]["axis"]:
                        shape = "vertical"
                        xx |= 1 << a
                    else:
                        shape = "horizontal"
                        zz |= 1 << a
                else:
                    shape = "single"
                tiles.append(
                    (
                        a,
                        shape,
                        prep or None,
                        None if read == "Y" else read,
                        bool(opening and i in links),
                        bool(split and i in links),
                    )
                )
            expected = [occupied, zz, xx, ix, iz, rx, rz, opening, split, 0]
            actual = [int(s, 16) for s in fields[:7]] + list(map(int, fields[7:10]))
            if t in visits:
                kind, a, offset, j = visits[t]
                expected[-1] = 1 + ("T", "Y", "MY").index(kind)
                expected.extend((a, offset, j))
                actual.extend(map(int, fields[10:13]))
                stats[kind] += 1

            if actual != expected:
                raise ValueError(f"descriptor at {t} {actual} != {expected}")
            for at in range(t, next_t) if full or expanded is not None else ():
                if full:
                    if k != 1 or len(fields) != 14:
                        raise ValueError("missing full gate record")
                    received = int(fields[-1], 16)
                else:
                    received = grids[trace[at]]
                    if len(fields) == 14 and received != int(fields[-1], 16):
                        raise ValueError("live and replayed arrays differ")
                stats["words"] += 6 * 28 * p * (d + 1)
                if expanded is not None:
                    key = (trace[at], at % p, tuple(tiles), visits.get(at))
                    if key in seen:
                        continue
                    seen.add(key)
                word = 0
                for addr, *args in tiles:
                    word |= rectangle(d, addr, at % p, *args)
                if at in visits:
                    kind, a, offset, j = visits[at]
                    word |= parked(d, a, offset, kind, j)
                if diff := received ^ word:
                    i = ((diff & -diff).bit_length() - 1) // 5
                    layer, site = divmod(i, 28 * p * (d + 1))
                    panel, loc = divmod(site, p * (d + 1))
                    raise ValueError(
                        f"gate at {at} layer {layer} panel {panel} site {loc} "
                        f"got {received >> (5 * i) & 31}, wanted {word >> (5 * i) & 31}"
                    )
            stats["rows"] += k
            stats["descriptors"] += 1
            stats["joins"] += len(joins.get(t, ()))
    if next_t != stop:
        raise ValueError(f"truncated gate stream {next_t} != {stop}")
    return dict(stats)


def replay(name, seed, *, full, build):
    from .walk_lake_buffer_bound import _check, _simulator, bounded_matching, certify
    from .walk_lake_parity_view import experiment

    design = certify(7)["design"]
    path = Path(build) / "gates.hex"
    exe = compile_rtl(
        protected=True, gates=full, reader_depth=design["depth"], build=build
    )
    with bounded_matching():
        result, sim = experiment(
            name=name,
            seed=seed,
            p=2e-6,
            echo=False,
            run_cls=partial(_simulator(exe, design), gate_log=path),
        )
    _check(sim, design)
    if not result["released"] or result["residual"]:
        raise ValueError("incorrect output")
    checked = verify(path, sim.record(), 7, result["terminal_tick"], full=full)
    return {
        "name": name,
        "seed": seed,
        "full": full,
        "emission": checked,
        **{
            key: result[key]
            for key in ("wire", "laps", "checks", "mid", "residual", "score", "rtl")
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--retry", action="store_true")
    parser.add_argument(
        "--keep",
        type=Path,
        help="keep the executable, ROMs and gate log in this directory",
    )
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        r = replay(
            "distilled_direct" if args.retry else "raw_direct",
            1 if args.retry else 29,
            full=args.full,
            build=args.keep or tmp,
        )
    print(json.dumps(r, indent=2))


if __name__ == "__main__":
    main()
