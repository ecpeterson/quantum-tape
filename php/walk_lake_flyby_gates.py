"""Compare the forward-only RTL gate bus with independent circuit rectangles.

Exercise every Bell contact row, the adjoining cuts, instrument templates
and the recorded physical faults on the two Bell halves. The RTL issues
command words on four forward-moving strips with a fixed two-panel gap.
"""

import subprocess
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from .walk_lake_aperture import LENGTHS, rendezvous
from .walk_lake_strip_grid import _instrument, _packed, _virtual
from .walk_lake_turnout import local_join, panel

ROOT = Path(__file__).resolve().parents[1]
ALL = (1 << 28) - 1
PORT = 1 << 12  # XX from W5 to D5 in logical order


def apertures(run, lengths=LENGTHS):
    """Return the Bell lifetimes for the lab viewer and gate audit."""
    pitch = 2 * run["d"] + 2
    # Calendar.slot, using the timers in this recording so gallery
    # validation also works without importing simulation dependencies.
    guard = 4 * ((2 * sum(run["timers"]) + 3) // 4)
    contacts = run["contacts"]
    records = []
    for c in contacts:
        ids = [c["a"], c["b"]]
        a, b = (run["life"][i] for i in ids)
        if local_join(a["slot"], b["slot"], c["axis"], lengths):
            continue
        if (a["slot"], b["slot"], c["axis"]) != ("W5", run.get("receiver", "D5"), 1):
            raise ValueError("uninstalled cross-module contact")
        birth, join, split = a["birth"], c["start"], c["stop"]
        at = rendezvous(join, pitch, lengths, data_phase=run.get("data_phase", 0),
                        receiver=b["slot"])
        if split - join != pitch or at != join:
            raise ValueError("Bell walk misses the physical aperture")
        for q in (a, b):
            if q["prep"] != "Z" or q["birth"] != birth or birth + guard > join:
                raise ValueError("need two fresh Bell halves")
            if (q["end"] or run["terminal"]) < split + guard:
                raise ValueError("retired a Bell half during its guard")
        for other in contacts:
            if other is c:
                continue
            other_ids = (other["a"], other["b"])
            if any(i in ids for i in other_ids):
                if other["start"] < split + guard and other["stop"] > birth:
                    raise ValueError("conflicting contact on a Bell half")
            if other["start"] < split and other["stop"] > join:
                raise ValueError("the fixed port must be issued alone")
        records.append(dict(birth=birth, join=join, split=split, guard=split + guard,
                            ids=ids, lengths=list(lengths)))
    return records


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
    # Kind, logical slot, time of stationary cut, tick.
    appliance: tuple | None = None
    faults: tuple = ()
    data_phase: int = 0
    receiver: str = "D5"

    def descriptor(self, p, lengths):
        nf, nd = lengths
        position = self.t % (nf*p) | ((self.t + self.data_phase*p) % (nd*p)) << 16
        bank = self.t // p % 7
        st = (0, 0, 0, 0, 0)
        if self.appliance:
            kind, slot, cut, tick = self.appliance
            i = _virtual(1 << slot, cut // p % 7).bit_length() - 1
            st = (1, kind, i, cut % p, tick)
        masks = self.live, self.zz, self.xx, self.px, self.pz, self.mx, self.mz
        return (position, bank, self.t % p,
                *(_virtual(m, bank) for m in masks), self.opening, self.split, *st)


def expected(d, lengths, req):
    """Place rectangle commands from scratch using each gate's local coordinates."""
    p = 2 * (d + 1)
    nf, nd = lengths
    size = (nf, nf, nd, nd)
    result = hidden = 0
    faults = set(req.faults)

    def locate(slot, at):
        r, j = panel("FWDV"[slot // 7] + str(slot % 7), lengths)
        if r >= 2:
            j += req.data_phase
        return r, (at + p * j) % (p * size[r])

    target = 18 if req.receiver == "D4" else 19
    if req.xx & PORT:
        # Both halves must start each walking round at the same local x.
        if any(locate(i, req.t)[1] != req.t % p for i in (12, target)):
            raise ValueError("Bell command outside the aperture")

    for i in range(28):
        if req.zz >> i & 1:
            hidden |= 1 << (i // 7 * 7 + (i + 1) % 7)
        if req.xx >> i & 1:
            hidden |= 1 << (target if i == 12 else i + 7)
    for i in range(28):
        bit = 1 << i
        if not (bit & req.live & ~hidden):
            continue
        shape = "horizontal" if req.zz & bit else "vertical" if req.xx & bit else "single"
        args = (shape, req.t % 2,
                "X" if req.px & bit else "Z" if req.pz & bit else None,
                "X" if req.mx & bit else "Z" if req.mz & bit else None,
                req.opening and shape != "single", req.split and shape != "single")
        result |= _packed(d, size, *locate(i, req.t), *args)
        if faults and i in (12, target):
            from .walk_lake_rect import _plan
            for k, op, sites in _plan(d, *args).locations:
                faults.discard((i, k, op, sites))
    if faults:
        raise ValueError(f"unmapped Bell fault at {req.t}")
    if req.appliance:
        kind, slot, cut, tick = req.appliance
        result = _instrument(d, size, *locate(slot, cut), kind, tick, result)
    return result


def _edges(d, lengths, req, gates):
    """Decode each diagonal W-D pair from both physical command words."""
    nf, nd = lengths
    p = 2*d + 2

    def code(k, row, x, y):
        index = k * 2 * (nf + nd) + row + x // p
        q = (index * p + y) * (d + 1) + x % p // 2
        return (gates >> (5 * q)) & 31

    layers = []
    for k in range(1, 5):
        edges = []
        for x in range(1, p * nf, 2):
            op = code(k, nf, x, p - 1)
            if 6 <= op <= 13 and (op - 6) & 2:
                y = x + (1 if op % 2 else -1)
                if not req.xx & PORT or max(x, y) >= 2 * p:
                    raise ValueError("unexpected cross-module CX")
                if code(k, 2 * nf, y, 0) != 19 - op:
                    raise ValueError("unpaired bridge CX")
                edges.append(min(x, y))
        layers.append(edges)
    return [req.t, list(map(len, layers)), layers]


def check(d, lengths, samples, *, links=None, capture=None):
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
        top = "walk_lake_flyby_grid_tb"
        params = dict(zip(("D", "NF", "ND"), (d, *lengths)))
        receivers = {req.receiver for group in groups.values() for req in group}
        if len(receivers) != 1 or not receivers <= {"D4", "D5"}:
            raise ValueError("one fixed receiver per grid")
        params["PORT_D4"] = int("D4" in receivers)
        subprocess.run([
            "iverilog", "-g2012", "-Wall", "-s", top,
            *(f"-P{top}.{k}={v}" for k, v in params.items()), "-o", "grid",
            *(ROOT / f"rtl/walk_lake_{name}.sv" for name in
              ("gate_grid", "station_gates", "emitter", "flyby_grid")),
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
                    k, col = divmod(panel_id, 2 * sum(lengths))
                    y, x = divmod(site, d + 1)
                    raise ValueError(
                        f"{req}, layer={k}, panel={col}, x={2*x+y%2}, y={y}, "
                        f"got={(got >> (5*q)) & 31}, want={(want >> (5*q)) & 31}"
                    )
                if capture is not None:
                    capture(req, got)
                if links is not None:
                    edges = _edges(d, lengths, req, got)
                    if req.xx & PORT:
                        links[req] = edges
    return len(groups)


def select(run, lengths, *, full=False):
    """Cover every joined extraction, seal and guard cut, and instruments."""
    p = 2 * (run["d"] + 1)
    lives = run["life"]
    slots = [7 * "FWDV".index(q["slot"][0]) + int(q["slot"][1]) for q in lives]
    at = set(range(run["terminal"])) if full else set()
    ports = apertures(run, lengths)
    faults = {}
    for port in ports:
        birth, join, split, end = (port[k] for k in ("birth", "join", "split", "guard"))
        at.update((birth - 1, birth, end - 1, end, end + 1))
        at.update(range(join - 1, split + 1))
        for i in port["ids"]:
            if lives[i]["end"] is not None:
                at.add(lives[i]["end"] - 1)
        for t, i, k, op, sites, _ in run.get("physical", ()):
            if i in port["ids"] and birth <= t < end:
                at.add(t)
                faults.setdefault(t, []).append((slots[i], k, op, tuple(map(tuple, sites))))
    appliances = {}
    seen = set()
    for name in ("sources", "readers"):
        for visit in run.get(name, ()):
            if visit["kind"] == "accepted" and not visit["rounds"]:
                continue  # F7/F0 has a dedicated gate port, separate from the T/Y station.
            kind = 2 if name == "readers" else ("T", "Y").index(visit["kind"])
            slot, cut, n = slots[visit["i"]], visit["t"], visit["rounds"]
            for tick in range(n):
                t = cut + tick - (0 if kind == 2 else n)
                if t in appliances:
                    raise ValueError("overlapping stationary instruments")
                appliances[t] = (kind, slot, cut, tick)
                if (kind, slot) not in seen:
                    at.add(t)
            seen.add((kind, slot))

    requests = {}
    for t in sorted(t for t in at if 0 <= t < run["terminal"]):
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
        requests[t] = Request(t, *masks, opening, split, appliances.get(t),
                              tuple(faults.get(t, ())), run.get("data_phase", 0),
                              run.get("receiver", "D5"))
    return requests, len(ports)


def audit_schedule(run):
    """Drive the combinational walking grid from a simulated schedule.

    The controller and separate F7/F0 appliance are outside this audit.
    Compare a representative from Icarus
    for each distinct co-moving descriptor, then rotate whole panels to
    check every placement against the absolute-coordinate circuit oracle.
    """
    d, lengths = run["d"], LENGTHS
    p = 2 * (d + 1)
    requests, joints = select(run, lengths, full=True)
    width = 5 * p * (d + 1)

    def rotate(word, panels):
        # Each layer has four independently wrapping physical rows.
        shift = out = 0
        for _ in range(6):
            for n in (lengths[0], lengths[0], lengths[1], lengths[1]):
                bits, step = width*n, width*(panels % n)
                mask = (1 << bits) - 1
                row = word & mask
                out |= (((row << step) & mask) | (row >> (bits-step))) << shift
                word >>= bits
                shift += bits
        return out

    def key(q):
        # All masks are logical slots. The physical aperture and stationary
        # cuts keep their absolute commands and are checked individually.
        if q.xx & PORT or q.appliance:
            return q.t
        return (q.t % p, q.live, q.zz, q.xx, q.px, q.pz, q.mx, q.mz, q.opening, q.split)

    first = {}
    for q in requests.values():
        first.setdefault(key(q), q)
    captured = {}
    samples = [(q.descriptor(p, lengths), q) for q in first.values()]
    expanded = check(d, lengths, samples, capture=captured.__setitem__)
    crossings = set()
    for q in requests.values():
        original = first[key(q)]
        gates = captured[original]
        if original is not q:
            gates = rotate(gates, (q.t-original.t)//p)
            if gates != expected(d, lengths, q):
                raise ValueError(f"wrong physical placement at {q.t}")
        if q.xx & PORT:
            for layer in _edges(d, lengths, q, gates)[2]:
                crossings.update(layer)
    if joints and crossings != set(range(1, 4*d + 1)):
        raise ValueError("wrong inter-module coupler footprint")
    return dict(rounds=len(requests), expanded=expanded, joints=joints,
                couplers=len(crossings),
                appliances=sum(q.appliance is not None for q in requests.values()))


def read_selected(path, requests, p, lengths, terminal):
    """Extract frames from compressed acquisition descriptors in chronological order."""
    todo = iter(sorted(requests))
    t = next(todo, None)
    stop = 0
    with Path(path).open() as stream:
        for row in stream:
            values = row.split()
            start, n = map(int, values[:2])
            if len(values) != 17 or start != stop or not 1 <= n <= p - start % p:
                raise ValueError(f"bad gate span at {stop} in {path}")
            stop += n
            while t is not None and t < stop:
                position, contact = (int(v, 16) for v in values[15:17])
                # The compressed clock never traverses a pitch boundary.
                # Both displacements advance exactly one site per round.
                position += (t - start) * 0x10001
                code, addr, offset, tick = map(int, values[11:15])
                st = (1, code - 1, addr, offset, tick) if code else (0,) * 5
                observed = (position, t // p % 7, t % p,
                            *(int(v, 16) for v in values[2:11]), *st)
                req = requests[t]
                if observed != req.descriptor(p, lengths) or contact != bool(req.xx & PORT):
                    raise ValueError(f"gate descriptor mismatch at {t} in {path}")
                yield observed, req
                t = next(todo, None)
    if t is not None or stop != terminal:
        raise ValueError(f"incomplete or overlong gate log {path} at {stop}")


def audit(folder, runs):
    """Validate actual forward handoff pulses and summarize the gate paths."""
    p, d = 16, 7
    lengths = LENGTHS
    summary, samples, selected = {}, [], {}
    for run in runs:
        key = run["id"]
        if run["d"] != d:
            raise ValueError("expected distance seven gallery")
        requests, joints = select(run, lengths)
        selected[key] = requests
        path = Path(folder) / f"{key}.log"
        samples.extend(read_selected(path, requests, p, lengths, run["terminal"]))
        summary[key] = dict(frames=len(requests), joints=joints,
                            mapped=sum(len(q.faults) for q in requests.values()),
                            station=sum(q.appliance is not None for q in requests.values()))
    links = {}
    expanded = check(d, lengths, samples, links=links)
    for key, requests in selected.items():
        seq = [links[r] for r in requests.values() if r in links]
        if len(seq) != p * summary[key]["joints"]:
            raise ValueError(f"missing port extraction for {key}")
        summary[key]["links"] = seq
    return dict(runs=summary, frames=len(samples), expanded=expanded,
                words=len(samples) * 6 * 2 * sum(lengths) * p * (d + 1),
                mapped=sum(v["mapped"] for v in summary.values()),
                joints=sum(v["joints"] for v in summary.values()))
