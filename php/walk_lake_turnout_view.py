"""Record six-row RTL and check it against the continuous circuit gallery.

Only recording uses Icarus and the simulation dependencies. The gallery
uses the checked archive and the original sparse decoder event streams.
"""

import argparse
import base64
import gzip
import hashlib
import json
import struct
from concurrent.futures import ProcessPoolExecutor
from functools import partial

from .walk_lake_gallery import GALLERY
from .walk_lake_physical import _identity, _pins
from .walk_lake_turnout import turnout_records
from .walk_lake_view import ROOT, index_decoder, recordings, serialize

F, D = LENGTHS = (8, 9)
P = 16
BUILD = ROOT / "build" / "turnout"
SAVED = ROOT / "docs" / "walk-lake-turnout.json"
NAMES = [name for name, _, _ in GALLERY]


def collect(name, *, executable):
    """Only physical pins, local source results, meters and program bytes enter RTL."""
    from .walk_lake_auto_t import experiment as auto
    from .walk_lake_parity_view import experiment as direct
    from .walk_lake_rtl import RTLRun
    from .walk_lake_rtl_check import run

    options = dict(protected=True, turnout=LENGTHS, upset=name == "retry",
                   service_log=BUILD / f"{name}.service", gate_log=BUILD / f"{name}.log")
    if name == "carry":
        _collect_carry(executable, options)
        return
    if name in ("burst", "busy", "pass", "retry"):
        result = run({"id": name}, executable, **options)
    else:
        args = dict(p=2e-6, echo=name == "reuse",
                    run_cls=partial(RTLRun, executable=executable, **options))
        if name in ("dirRaw", "dirRetry"):
            raw = name == "dirRaw"
            r, sim = direct(name="raw_direct" if raw else "distilled_direct",
                            seed=29 if raw else 1, **args)
        else:
            r, sim = auto(seed=1, **args)
        result = dict(id=name, ticks=r["ticks"], hits=r["hits"], checks=r["checks"],
                      released=r["released"], residual=r.get("residual"), **sim.rtl)
    (BUILD / f"{name}.json").write_text(serialize(result))
    print(name, result["ticks"], result["hits"], result["residual"], flush=True)


def inject(sim, length=2, sides="WD"):
    """Final-layer idle strings with a visible endpoint at each exit."""
    for t, q, pauli in ((200956, "D5", "X"), (201004, "W5", "Z")):
        if q[0] in sides:
            for i in range(16-2*length, 16, 2):
                site = (i, 6) if pauli == "X" else (6, i)
                sim.ch.add_idle_fault(t, q, site, pauli)


def _collect_carry(executable, options):
    from .walk_lake_rtl import RTLRun, compile_rtl
    from .walk_lake_view import processor

    for tag in ("serial", "sw"):
        switches = tag == "sw"
        exe = executable if switches else compile_rtl(build=BUILD/"serial")
        kw = options if switches else dict(service_log=BUILD/"carry.shared")
        faults = []

        def make(tape, *, run_cls):
            sim = RTLRun(p=2e-6, seed=4, trace=tape, executable=exe, **kw)
            inject(sim)

            def observe(t, i, c, f):
                faults.append((t, i, f.layer, f.op, f.sites, f.pauli))

            sim.ch.fault_tap = observe
            return sim

        r = processor(False, make=make)
        r.update(id="carry", focus=200954,
                 physical=sorted(faults, key=lambda a: (a[0], a[2], a[1])))
        (BUILD / f"carry-{tag}.json").write_text(serialize(r))
        if switches:
            result = dict(id="carry", ticks=r["ticks"], hits=r["hits"], checks=[0],
                          released=r["released"], residual=r["residual"], **r["rtl"])
            (BUILD / "carry.json").write_text(serialize(result))


def _carry():
    from .walk_lake_labels import labels
    from .walk_lake_pair import Run
    from .walk_lake_pins import PinStream
    from .walk_lake_stations import costs

    old, new = (json.loads((BUILD / f"carry-{key}.json").read_text()) for key in ("serial", "sw"))
    for key in ("chunks", "ticks", "life", "contacts", "physical", "decisions", "residual"):
        if new[key] != old[key]:
            raise ValueError(f"changed {key} on directed transfer")
    sim = Run(seed=4, p=2e-6)
    inject(sim)
    pins = PinStream(sim.ch)
    r = sim.execute()
    if r["hits"] != old["hits"] or r["residual"] != 0 or old["residual"] != 0:
        raise ValueError("incorrect live transfer")
    events = [(t, pin) for t, group in sorted(pins.rows.items()) for pin in sorted(group)]
    width = 28*64
    counts = [sum(pin//width == half for t, pin in events) for half in (0, 1)]
    shared = costs(BUILD/"carry.shared", dict(old["rtl"], ticks=old["ticks"]), False)
    physical = costs(BUILD/"carry.service", dict(new["rtl"], ticks=new["ticks"]), True)

    def pack(form, values):
        data = b"".join(struct.pack(form, *v) for v in values)
        return base64.b64encode(gzip.compress(data, mtime=0)).decode()

    if max(shared) >= 512 or max(physical) >= 128:
        raise ValueError("service time overflow")
    old.update(labels(old))
    old["note"] = ("Two X faults on D5 and two Z faults on W5 leave live charges "
                   "at both exits. Follow their decoder banks onto panel 1.")
    index_decoder(old, old["chunks"])
    old["directed"] = [[200956, "D5", "X", [[12, 6], [14, 6]]],
                       [201004, "W5", "Z", [[6, 12], [6, 14]]]]
    old["station"] = dict(
        summary=dict(spatial=new["rtl"]["spatial"], checks=[0]),
        peak=physical.index(max(physical)),
        costs=pack("<H", ((a + (b << 9),) for a, b in zip(shared, physical, strict=True))),
        inputs=dict(counts=counts, ticks=r["ticks"], hits=r["hits"],
                    peak=max(sorted(pins.rows), key=lambda t: len(pins.rows[t])),
                    events=pack("<IH", events)),
    )
    return old


def carry_recording():
    return json.loads(SAVED.with_name("walk-lake-carry.json").read_text())


def _bits(value):
    while value:
        bit = value & -value
        yield bit.bit_length() - 1
        value ^= bit


def _physical(t, pin, port):
    """Inverse of the aperture on occupied checks, from archived virtual pins."""
    p = P // 2
    half, a = divmod(pin, 28*p*p)
    r, xy = divmod(a, 7*p*p)
    col, y = divmod(xy, p)
    j, x = divmod((col - (t + half)//2) % (7*p), p)
    start = port["starts"][r-1] if port and r in (1, 2) and j == 5 else None
    if start is not None and (t < start or (t+half-start)//2 + x < p):
        base = 2*F + r-1
        u = col % p
    else:
        base = (0, F, 2*F+2, 2*F+2+D)[r]
        index = j + (F-7 if r == 1 and j >= 5 else 0)
        u = (index*p + (t+half)//2 + x) % (LENGTHS[r//2]*p)
    return half*(2*F+2*D+2)*p*p + (base*p+u)*p + y, start is not None


def _switch(p, t):
    active = sum((p["birth"] <= t < a+P) << i for i, a in enumerate(p["starts"]))
    divert = sum((a <= t < a+P) << i for i, a in enumerate(p["starts"]))
    return [t, active, divert, t % (P*F), t % (P*D), t//P % 7, t % P]


def _edges(p):
    return sorted({p["birth"], p["join"], p["split"], *p["starts"],
                   *(t+P for t in p["starts"]), p["guard"]})


def _panel(p, i, t):
    if t < p["starts"][i]+P:
        return 2*F + i
    return (F, 2*F+2)[i] + ((F-2, 5)[i] + t//P) % LENGTHS[i]


def _check_port(p, expected):
    if any(p[k] != v for k, v in expected.items()):
        raise ValueError("incorrect Bell lifetime or placement")
    if p["switches"] != [_switch(p, t) for t in _edges(p)]:
        raise ValueError("incorrect turnout state")
    hops = [[t, i, _panel(p, i, t-1), _panel(p, i, t)]
            for t in range((p["birth"]//P+1)*P, p["guard"]+1, P) for i in (0, 1)]
    if [h[:4] for h in p["hops"]] != hops:
        raise ValueError("incorrect decoder bank transfer")
    for *_, mask, beats in p["hops"]:
        if not 0 <= mask <= 3 or beats not in (1, 7) or (mask and beats != 7):
            raise ValueError("incorrect decoder transfer duration")
    for t, pin, virtual in p["pins"]:
        if not p["birth"] <= t < p["guard"] or _physical(t, virtual, p) != (pin, True):
            raise ValueError("incorrect aperture address")


def _capture(run):
    """Check each descriptor, remapped parity row and service cost before reuse."""
    from .walk_lake_emission import verify
    from .walk_lake_stations import costs

    name = run["id"]
    service, gates = (BUILD / f"{name}.{ext}" for ext in ("service", "log"))
    result = json.loads((BUILD / f"{name}.json").read_text())
    audit = verify(gates, run, run["d"], run["terminal"], full=False)
    ticks = gzip.decompress(base64.b64decode(run["station"]["costs"]))
    if costs(service, result, True) != [q >> 9 for q, in struct.iter_unpack("<H", ticks)]:
        raise ValueError(f"service times changed for {name}")
    ports = [dict(p, switches=[], hops=[], pins=[]) for p in turnout_records(run)]
    edges = {t: p for p in ports for t in _edges(p)}
    with gates.open() as lines:
        for line in lines:
            fields = line.split()
            t = int(fields[0])
            pos, on, switch = (int(v, 16) for v in fields[15:])
            obs = [t, on, switch, pos & 65535, pos >> 16, t//P % 7, t % P]
            p = next((p for p in ports if p["birth"] <= t < p["guard"]), None)
            if obs != (_switch(p, t) if p else [t, 0, 0, t % (P*F), t % (P*D), t//P % 7, t % P]):
                raise ValueError(f"switch mismatch at {name} {t}")
            if t in edges:
                edges[t]["switches"].append(obs)

    # The meter solver supplies the missing MY face separately. Compare
    # ordinary rows here, then all comparisons (including MY) in RTLRun.
    electrical = {}
    for t, k in struct.iter_unpack("<IH", _pins(run)):
        if t < run["terminal"]:
            electrical[t] = electrical.get(t, 0) ^ (1 << k)
    for shot in run.get("readers", ()):
        t = shot["t"]
        q = run["life"][shot["i"]]["slot"]
        for key in ("raw_checks", "correct_checks"):
            for x, y in shot[key]:
                col = (int(q[1])*8+t//2+x//2) % 56
                k = ("FWDV".index(q[0])*56+col)*8+y//2
                electrical[t] = electrical.get(t, 0) ^ (1 << k)
    with service.open() as lines:
        for line in lines:
            if not line.startswith(("pins ", "hop ")):
                continue
            tag, stamp, *fields = line.split()
            t = int(stamp)
            if tag == "hop":
                p = next(p for p in ports if p["birth"] < t <= p["guard"])
                p["hops"].append([t, *map(int, fields)])
                continue
            physical, virtual = (int(value, 16) for value in fields)
            p = next((p for p in ports if p["birth"] <= t < p["guard"]), None)
            if virtual != electrical.pop(t, 0):
                raise ValueError(f"changed virtual parity row at {name} {t}")
            for v in _bits(virtual):
                a, bell = _physical(t, v, p)
                physical ^= 1 << a
                if bell:
                    p["pins"].append([t, a, v])
            if physical:
                raise ValueError(f"incorrect physical parity row at {name} {t}")
    if any(electrical.values()):
        raise ValueError(f"missing physical parity rows for {name}")
    return dict(ports=ports, rtl=result, descriptors=audit)


def _fingerprint(run, capture):
    # Bind the actual replay to the original stimulus, time series and
    # control flow. The two stress variants inherit their unchanged chunks.
    data = [_identity(run), run["station"]["costs"], run["physical"], run["steps"],
            run["decisions"], run["chunks"], capture]
    return hashlib.sha256(serialize(data).encode()).hexdigest()


def validate(run, capture):
    r = capture["rtl"]
    checks = [a["syndrome"] for a in run["attempts"]]
    if (any(r[k] != run[k] for k in ("id", "ticks", "hits", "released")) or
            r["checks"] != checks or r["residual"] != run.get("residual") or
            r["pins"]["checked_hits"] != run["hits"] or
            any(r[k] != run["rtl"][k] for k in ("snapshots", "layers", "outframe", "levels")) or
            r.get("read_bits") != run["rtl"].get("read_bits") or
            r["control"]["isolated"] != (2 if run["id"] == "retry" else 0) or
            r["control"]["lost"] or capture["descriptors"]["rows"] != run["terminal"]):
        raise ValueError(f"changed RTL outcome for {run['id']}")
    for p, expected in zip(capture["ports"], turnout_records(run), strict=True):
        _check_port(p, expected)


def archive():
    from .walk_lake_turnout_gates import audit

    runs = {r["id"]: r for r in recordings()["runs"]}
    runs["carry"] = _carry()
    evidence = {}
    for name in NAMES:
        run = runs[name]
        data = _capture(run)
        validate(run, data)
        evidence[name] = data
        print(name, data["descriptors"]["rows"], "rows checked", flush=True)
    coverage = audit(BUILD, list(runs.values()))
    for name, data in evidence.items():
        data["gates"] = coverage["runs"][name]
        data["identity"] = _fingerprint(runs[name], data)
    coverage.pop("runs")
    SAVED.with_name("walk-lake-carry.json").write_text(serialize(runs["carry"]) + "\n")
    SAVED.write_text(serialize(dict(runs=evidence, coverage=coverage)) + "\n")


def attach(runs):
    """Bind the six-row replays to already validated program gallery entries."""
    evidence = json.loads(SAVED.read_text())["runs"]
    for run in runs:
        data = evidence[run["id"]]
        identity = data.pop("identity")
        validate(run, data)
        if identity != _fingerprint(run, data):
            raise ValueError(f"stale switch archive for {run['id']}")
        run["rtl"] = data["rtl"]
        run["station"]["summary"]["spatial"] = data["rtl"]["spatial"]
        run["turnout"] = dict(lengths=list(LENGTHS), gates=data["gates"],
                              descriptors=data["descriptors"])
        if data["ports"]:
            run["turnouts"] = data["ports"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--archive", action="store_true", help="verify and save existing logs")
    args = parser.parse_args()
    if not args.archive:
        from .walk_lake_rtl import compile_rtl

        exe = compile_rtl(protected=True, turnout=LENGTHS, build=BUILD)
        with ProcessPoolExecutor(args.jobs) as pool:
            list(pool.map(partial(collect, executable=exe), NAMES))
    archive()
