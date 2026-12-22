"""Re-expand selected switch descriptors and compare all six lab gate layers.

Render every exit tick and a full pitch of the joined Bell pair per delivery.
Derive the expected rectangles from lifetimes and contacts, independent of the
recorded moving masks. Include all recorded physical fault locations on W5
and D5 until both are delivered. Reuse a combinational RTL expansion only when its entire
active input is identical. No uncompressed full-device trace is required.
"""

import subprocess
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from .walk_lake_strip_grid import _packed, _virtual
from .walk_lake_turnout import Port, _frame, panel, schedule

ROOT = Path(__file__).resolve().parents[1]
ALL = (1 << 28) - 1


def bits(*indices):
    return sum(1 << i for i in indices)


@dataclass(frozen=True)
class Request:
    t: int
    live: int = ALL
    zz: int = 0
    xx: int = 0
    px: int = 0
    pz: int = 0
    mx: int = 0
    mz: int = 0
    opening: bool = False
    split: bool = False
    port: Port | None = None
    # Kind, logical slot, time of stationary cut, tick.
    appliance: tuple | None = None
    faults: tuple = ()

    def descriptor(self, p, lengths):
        position = sum((self.t % (n * p)) << (16 * i) for i, n in enumerate(lengths))
        bank = self.t // p % 7
        on_loop = exiting = 0
        if self.port:
            for i, at in enumerate(self.port.starts):
                if self.t < at + p:
                    on_loop |= 1 << i
                    if self.t >= at:
                        exiting |= 1 << i
        st = (0, 0, 0, 0, 0)
        if self.appliance:
            kind, slot, cut, tick = self.appliance
            i = _virtual(1 << slot, cut // p % 7).bit_length() - 1
            st = (1, kind, i, cut % p, tick)
        masks = self.live, self.zz, self.xx, self.px, self.pz, self.mx, self.mz
        return (position, bank, self.t % p, on_loop, exiting,
                *(_virtual(m, bank) for m in masks), self.opening, self.split, *st)


def expected(d, lengths, req):
    """Place rectangle commands from scratch using each gate's local coordinates."""
    p = 2 * (d + 1)
    nf, nd = lengths
    size = (nf, nf, 1, 1, nd, nd)
    row = (0, 1, 4, 5)
    result = hidden = 0
    if req.port:
        # On an odd XX half-round the bridge spills into the lower loop.
        # During exit use the individual operands, including across the cut.
        hidden = bits(12, 19)
        faults = set(req.faults)
        for (head, k, op, sites), physical in _frame(req.port, req.t):
            faults.discard((head, k, op, sites))
            for j, (side, main, x, y) in enumerate(physical):
                r = (1, 4)[side] if main else 2 + side
                q = ((sum(size) * k + sum(size[:r]) + x // p) * p + y) * (d + 1) + x % p // 2
                if op == "CX":
                    (u, v), (a, b) = sites[j], sites[1 - j]
                    code = 6 + 4 * j + (a > u) + 2 * (b > v)
                else:
                    code = {"I": 1, "R": 2, "RX": 3, "M": 4, "MX": 5}[op]
                result |= code << (5 * q)
        if faults:
            raise ValueError(f"unmapped Bell fault at {req.t}")

    def locate(slot, at):
        r, j = panel("FWDV"[slot // 7] + str(slot % 7), lengths)
        return row[r], (at + p * j) % (p * lengths[r // 2])

    for i in range(28):
        if req.zz >> i & 1:
            hidden |= 1 << (i // 7 * 7 + (i + 1) % 7)
        if req.xx >> i & 1:
            hidden |= 1 << (i + 7)
    for i in range(28):
        bit = 1 << i
        if not (bit & req.live & ~hidden):
            continue
        shape = "horizontal" if req.zz & bit else "vertical" if req.xx & bit else "single"
        result |= _packed(
            d, size, *locate(i, req.t), shape, req.t % 2,
            "X" if req.px & bit else "Z" if req.pz & bit else None,
            "X" if req.mx & bit else "Z" if req.mz & bit else None,
            req.opening and shape != "single", req.split and shape != "single",
        )
    if req.appliance:
        from php.walk_lake_station_gates import station

        kind, slot, cut, tick = req.appliance
        r, origin = locate(slot, cut)
        word = station(d, ("T", "Y", "MY")[kind]).gates[tick]
        for i in range(6 * p * (d + 1)):
            if code := word & 31:
                line, col = divmod(i, d + 1)
                layer, y = divmod(line, p)
                x = (origin + 2 * col + y % 2) % (size[r] * p)
                index = sum(size) * layer + sum(size[:r]) + x // p
                q = (index * p + y) * (d + 1) + x % p // 2
                if (result >> (5 * q)) & 31:
                    raise ValueError("station overlaps a moving patch")
                result |= code << (5 * q)
            word >>= 5
    return result


def link_counts(d, lengths, req, gates):
    """Count active physical CX links by layer, reading each pair once.

    Bridge endpoints lie on the bottom row of W' and the top row of D'.
    During exit, the eastern neighbours of the loop's last column are
    in panel 1 on the long lane. Confirm both the control and target.
    """
    nf, nd = lengths
    p = 2 * (d + 1)
    port = req.port
    join = port.join <= req.t < port.join + p
    exits = tuple(start <= req.t < start + p for start in port.starts)
    if not join and not any(exits):
        return None

    def code(k, panel, x, y):
        q = ((k * (2 * nf + 2 * nd + 2) + panel) * p + y) * (d + 1) + x // 2
        return (gates >> (5 * q)) & 31

    def counts(loop, panel, bridge):
        totals = [0] * 4
        for k in range(1, 5):
            for i in range(1, p, 2):
                x, y = (i, p - 1) if bridge else (p - 1, i)
                op = code(k, loop, x, y)
                if not 6 <= op <= 13:
                    continue
                dx = 1 if op % 2 else -1
                dy = 1 if (op - 6) & 2 else -1
                if (dy if bridge else dx) != 1:
                    continue
                if not bridge and not 0 <= y + dy < p:
                    raise ValueError("CX leaves its loop at a corner during exit")
                if code(k, panel, (x + dx) % p, (y + dy) % p) != 19 - op:
                    raise ValueError(f"unpaired switch CX at {req.t} layer {k}")
                totals[k - 1] += 1
        return totals

    w, d_loop = 2 * nf, 2 * nf + 1
    return [req.t, counts(w, d_loop, True) if join else [0] * 4,
            counts(w, nf + 1, False) if exits[0] else [0] * 4,
            counts(d_loop, 2 * nf + 3, False) if exits[1] else [0] * 4]


def check(d, lengths, samples, *, links=None):
    """Drive the RTL combinational gates and compare every site, including zeros."""
    from .walk_lake_station_gates import write_rom

    # The output is purely combinational. Compare each observed occurrence
    # separately with the circuit, even when the descriptor has been seen.
    groups = {}
    for fields, req in samples:
        groups.setdefault(fields, []).append(req)
    if not groups:
        raise ValueError("no gate samples")

    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        write_rom(folder / "station.hex", d)
        (folder / "frames").write_text("".join(
            " ".join(f"{v:x}" for v in row) + "\n" for row in groups
        ))
        top = "walk_lake_turnout_grid_tb"
        params = dict(zip(("D", "NF", "ND"), (d, *lengths)))
        subprocess.run([
            "iverilog", "-g2012", "-Wall", "-s", top,
            *(f"-P{top}.{k}={v}" for k, v in params.items()), "-o", "grid",
            *(ROOT / f"rtl/walk_lake_{name}.sv" for name in
              ("gate_grid", "station_gates", "emitter", "turnout_grid")),
            ROOT / f"tests/{top}.sv",
        ], check=True, cwd=folder)
        result = subprocess.run(["vvp", "grid"], cwd=folder, capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(result.stdout[-200:] + result.stderr)
        for requests, line in zip(groups.values(), result.stdout.splitlines(), strict=True):
            got = int(line, 16)
            for req in requests:
                want = expected(d, lengths, req)
                if diff := got ^ want:
                    q = ((diff & -diff).bit_length() - 1) // 5
                    panel_id, site = divmod(q, 2 * (d + 1) ** 2)
                    k, col = divmod(panel_id, 2 * sum(lengths) + 2)
                    y, x = divmod(site, d + 1)
                    raise ValueError(
                        f"{req}, layer={k}, panel={col}, x={2*x+y%2}, y={y}, "
                        f"got={(got >> (5*q)) & 31}, want={(want >> (5*q)) & 31}"
                    )
                if links is not None and req.port:
                    if counts := link_counts(d, lengths, req, got):
                        links[req] = counts
    return len(groups)


def select(run, lengths):
    """Build expected input edges from the original continuous recording."""
    p = 2 * (run["d"] + 1)
    lives = run["life"]
    slots = [7 * "FWDV".index(q["slot"][0]) + int(q["slot"][1]) for q in lives]
    at = set()
    ports = schedule(run, lengths)
    faults = {}
    for port, (w, d) in ports:
        # Include the last and first samples at each change. Also inspect
        # the next layer of simultaneous joins and both destructive reads.
        at.update((port.birth - 1, port.birth, port.join - 1, port.split - 1, port.split,
                   port.guard_end - 1, port.guard_end, port.guard_end + 1))
        at.update(range(port.join, port.join + p))
        for start in port.starts:
            at.update(range(start - 1, start + p + 1))
        for i in (w, d):
            if lives[i]["end"] is not None:
                at.add(lives[i]["end"] - 1)

        for t, i, k, op, sites, _ in run["physical"]:
            if i in (w, d) and port.birth <= t <= port.ready:
                at.add(t)
                faults.setdefault(t, []).append((int(i == d), k, op, tuple(map(tuple, sites))))

    appliances = {}
    seen = set()
    for name in ("sources", "readers"):
        for visit in run.get(name, ()):
            kind = 2 if name == "readers" else ("T", "Y").index(visit["kind"])
            slot, cut, n = slots[visit["i"]], visit["t"], visit["rounds"]
            for tick in range(n):
                t = cut + tick - (0 if kind == 2 else n)
                appliances[t] = (kind, slot, cut, tick)
                if (kind, slot) not in seen:
                    at.add(t)
            seen.add((kind, slot))

    requests = {}
    for t in sorted(at):
        masks = [0] * 7
        for i, q in enumerate(lives):
            if q["birth"] > t or (q["end"] is not None and q["end"] <= t):
                continue
            bit = 1 << slots[i]
            masks[0] |= bit
            if t == q["birth"] and q["prep"] in ("X", "Z"):
                masks[3 + (q["prep"] == "Z")] |= bit
            if t + 1 == q["end"] and q["read"] in ("X", "Z"):
                masks[5 + (q["read"] == "Z")] |= bit
        opening = split = False
        for join in run["contacts"]:
            if join["start"] <= t < join["stop"]:
                masks[1 + join["axis"]] |= 1 << slots[join["a"]]
                opening |= t == join["start"]
                split |= t + 1 == join["stop"]
        active = next((q for q, _ in ports if q.birth <= t <= q.ready), None)
        requests[t] = Request(t, *masks, opening, split, active, appliances.get(t),
                              tuple(faults.get(t, ())))
    return requests, 2 * len(ports)


def read_selected(path, requests, p, lengths, terminal):
    """Extract frames from compressed acquisition descriptors in chronological order."""
    todo = iter(sorted(requests))
    t = next(todo, None)
    stop = 0
    with Path(path).open() as stream:
        for row in stream:
            values = row.split()
            start, n = map(int, values[:2])
            if len(values) != 18 or start != stop or not 1 <= n <= p - start % p:
                raise ValueError(f"bad gate span at {stop} in {path}")
            stop += n
            while t is not None and t < stop:
                position, loops, exits = (int(v, 16) for v in values[15:18])
                # The compressed clock never traverses a pitch boundary.
                # Both displacements advance exactly one site per round.
                position += (t - start) * 0x10001
                code, addr, offset, tick = map(int, values[11:15])
                st = (1, code - 1, addr, offset, tick) if code else (0,) * 5
                observed = (position, t // p % 7, t % p, loops, exits,
                            *(int(v, 16) for v in values[2:11]), *st)
                req = requests[t]
                if observed != req.descriptor(p, lengths):
                    raise ValueError(f"gate descriptor mismatch at {t} in {path}")
                yield observed, req
                t = next(todo, None)
    if t is not None or stop != terminal:
        raise ValueError(f"incomplete or overlong gate log {path} at {stop}")


def audit(folder, runs=None):
    """Re-expand the selected switched recordings, returning a compact coverage summary."""
    from .walk_lake_gallery import GALLERY

    if runs is None:
        from .walk_lake_view import recordings

        from .walk_lake_turnout_view import carry_recording

        runs = [*recordings()["runs"], carry_recording()]
    by_id = {r["id"]: r for r in runs}
    lengths = (8, 9)
    d = 7
    p = 2 * (d + 1)
    summary, samples, selected = {}, [], {}
    for key, _, _ in GALLERY:
        run = by_id[key]
        if run["d"] != d:
            raise ValueError("expected distance seven gallery")
        requests, exits = select(run, lengths)
        selected[key] = requests
        path = Path(folder) / f"{key}.log"
        samples.extend(read_selected(path, requests, p, lengths, run["terminal"]))
        summary[key] = dict(frames=len(requests), exits=exits,
                            mapped=sum(len(q.faults) for q in requests.values()),
                            station=sum(q.appliance is not None for q in requests.values()))
    links = {}
    expanded = check(d, lengths, samples, links=links)
    for key, requests in selected.items():
        summary[key]["links"] = [links[r] for r in requests.values() if r in links]
    return dict(runs=summary, frames=len(samples), expanded=expanded,
                words=len(samples) * 6 * (2 * sum(lengths) + 2) * p * (d + 1),
                mapped=sum(v["mapped"] for v in summary.values()),
                exits=sum(v["exits"] for v in summary.values()))


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--logs", type=Path, default=Path("build/turnout"))
    print(json.dumps(audit(parser.parse_args().logs), indent=2))
