"""Station replay for the forward gallery.

The local ROM uses five bits per site. One base-36 digit per site keeps
the address order explicit in the browser. Report and detector indices
are zero-based, least significant bit first on the physical interface.
"""
from hashlib import sha256
import json
from random import Random


_PHASES = [
    [0, "Encode T"], [13, "Stabilize"], [23, "Check T · 1"], [28, "Check T · 2"],
    [35, "ZZ surgery · 1"], [41, "ZZ surgery · 2"], [47, "ZZ surgery · 3"],
    [53, "Grow to d=7"], [59, "Surface checks · 1"], [65, "Surface checks · 2"],
    [71, "Surface checks · 3"],
]
_DIGITS = "0123456789abcdefghijklmnopqrstuv"
# Fingerprint of the fixed command table, measurement addresses, phase
# boundaries and parity masks. Playback can verify the table without Stim.
_ROM_SHA256 = "13b719d67994c0a79afa2b1a1cf0e16bd19bf624de5d61f93ae734a263aca5c4"


def _locations(rom, gates):
    """Map the sampler's sparse location indices to RTL command endpoints.

    The prefix draws in circuit order with native coordinate-sorted idles.
    Escape masks are compiled backwards, separating gates from idles. For
    the latter the compiler sorts by qubit ID within each layer.
    """
    from .walk_lake_cultivation import position
    from .walk_lake_cultivator_rtl import _slot

    slots = {q: _slot(position(xy)) for q, xy in rom.coords.items()}
    prefix, escape, idle = [], [], []
    layer = 0
    for op in rom.body:
        if op.name == "TICK":
            if op.tag:
                continue
            occupied = [q for q, site in slots.items() if gates[layer][site] == "1"]
            if layer < 35:
                prefix.extend((layer, slots[q]) for q in sorted(occupied, key=rom.coords.get))
            else:
                idle.extend((layer, slots[q]) for q in sorted(occupied))
            layer += 1
        elif op.name not in ("QUBIT_COORDS", "DETECTOR"):
            sites = [slots[q.value] for q in op.targets_copy()]
            n = 2 if op.name == "CX" else 1
            group = prefix if layer < 35 else escape
            group.extend((layer, *sites[k:k+n]) for k in range(0, len(sites), n))
    return dict(prefix=prefix, escape=escape[::-1], idle=idle[::-1])


def _fault(gates, location, code):
    layer, *sites = location
    op = int(gates[layer][sites[0]], 36)
    # Prefix uses explicit Pauli strings. Escape uses the sampled index of
    # the X, Z, X', Z' response mask. An M/R fault flips the instrument.
    if isinstance(code, int):
        if op in (2, 3, 4, 5):
            code = "Z" if op in (3, 5) else "X"
        else:
            code = "".join("IXZY"[(code >> (2*j)) & 3] for j in range(len(sites)))
    return [[layer, q, p] for q, p in zip(sites, code, strict=True) if p != "I"]


def station_trace(sim, *, strike=False):
    """Reconstruct the fault locations, then replay the captured reports in RTL.

    Require byte-for-byte equality with the original physical reports and
    agreement with the actual F0 cut. No simulation packages at playback.
    """
    from .walk_lake_cultivation_install import installed
    from .walk_lake_cultivation_source import Source, decode
    from .walk_lake_cultivator_rtl import Cultivator

    rng = Random(sim.seed)
    rng.getrandbits(62)  # Channel seed precedes the cold station.
    source = Source(rng.getrandbits(62))
    rom = installed()
    attempts = []
    with Cultivator() as hw:
        hw.start(3)
        taps = hw.program.taps
        gates = ["".join(_DIGITS[(word >> (5*q)) & 31] for q in range(256))
                 for word in hw.program.gates]
        locations = _locations(rom, gates)
        if tuple(map(len, locations.values())) != (
            len(source.prefix.gates), len(source.gates), len(source.idle)
        ):
            raise ValueError("lost a physical station location")
        for d in sim.decisions:
            if d["kind"] != "CULTIVATE":
                continue
            faults = []

            def tap(group, index, code):
                faults.extend(_fault(gates, locations[group][index], code))

            trial = source.sample(sim.p, strike=strike and not attempts, fault_tap=tap)
            reports = int(d["reports"], 16)
            if trial.reports != reports:
                raise ValueError("station fault replay disagrees with the reported measurements")
            result = hw.attempt(reports)  # also checks all 77 gate words
            readout = decode(reports)
            if (result["frame"] != readout.frame or result["face"] != readout.face
                    or result["detectors"] != readout.detectors
                    or result["accepted"] != bool(d["value"]) or result["tick"] != d["t"]):
                raise ValueError("station RTL and processor disagree")
            residual = []
            if result["accepted"]:
                cut = trial.cut(readout)
                shot = sim.ch.sources[0]
                if (set(map(tuple, shot["raw_checks"])) != set(cut.raw_checks)
                        or (shot["raw_x"], shot["raw_z"]) != (cut.raw_x, cut.raw_z)):
                    raise ValueError("outgoing physical probe differs from the walking shot")
                residual = [i for i in range(48) if (result["face"] ^ trial.physical_face) >> i & 1]
            attempts.append(dict(
                start=d["t"] - 128, stop=d["t"], accepted=result["accepted"],
                frame=result["frame"], reports=f"{reports:0304b}"[::-1],
                fired=[i for i in range(269) if result["detectors"] >> i & 1],
                faults=sorted(faults), residual=residual,
            ))
    # The first field is the earliest layer when every input is available.
    # The physical station commits all parities together on the cut edge.
    masks = [[max(taps[j][0] for j in terms), *terms] for terms in rom.detectors]
    return dict(gates=gates, taps=list(map(list, taps)), phases=_PHASES,
                detectors=masks, x=list(rom.x), z=list(rom.z), face=list(rom.face),
                attempts=attempts)


def _digest(view):
    static = {k: v for k, v in view.items() if k != "attempts"}
    return sha256(json.dumps(static, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _center(site):
    y, x = divmod(site - 128, 8)
    return (2*x + (y & 1), y)


def validate_station(r):
    """Check the frozen RTL command table, masks and actual recorded cut."""
    c = r["cultivation"]
    if _digest(c) != _ROM_SHA256:
        raise ValueError("unexpected cultivation gate schedule or check wiring")
    decisions = [d for d in r["decisions"] if d["kind"] == "CULTIVATE"]
    attempts = c["attempts"]
    if not attempts:
        raise ValueError("no cultivation attempts")
    centers = [_center(c["taps"][j][1]) for j in c["face"]]
    for i, (a, d, event) in enumerate(zip(attempts, decisions, r["attempts"], strict=True)):
        bits = a["reports"]
        if (bits != f'{int(d["reports"], 16):0304b}'[::-1]
                or d["t"] != a["stop"] or a["stop"] != (i+1)*128
                or a["start"] != i*128 or a["accepted"] != (i+1 == len(attempts))
                or any(a[k] != event[k] for k in ("start", "stop", "accepted"))):
            raise ValueError("wrong cultivation report or lap")

        def parity(terms):
            return sum(int(bits[j]) for j in terms) & 1

        fired = [j for j, mask in enumerate(c["detectors"]) if parity(mask[1:])]
        if (a["fired"] != fired or a["accepted"] != (not fired)
                or int(event["detectors"], 16) != sum(1 << j for j in fired)
                or bool(d["value"]) != a["accepted"]
                or a["frame"] != parity(c["x"]) | (parity(c["z"]) << 1)):
            raise ValueError("incorrect cultivation detector or frame")
        if not a["accepted"] and a["residual"]:
            raise ValueError("rejected attempt has an outgoing face")
    shot = r["sources"][0]
    accepted = attempts[-1]
    measured = {centers[i] for i, j in enumerate(c["face"]) if accepted["reports"][j] == "1"}
    changed = measured ^ set(map(tuple, shot["raw_checks"]))
    if (shot["kind"] != "accepted" or shot["t"] != accepted["stop"]
            or accepted["frame"] != shot["correct_x"] | (shot["correct_z"] << 1)
            or set(map(tuple, shot["correct_checks"])) != measured
            or sorted(centers.index(q) for q in changed) != accepted["residual"]):
        raise ValueError("cultivation handoff mask differs from the walking input")
    expected = [[[75, 219, "Y"]]] if r["id"] == "cult" else [[[8, 22, "Z"]], []]
    if [a["faults"] for a in attempts] != expected:
        raise ValueError("wrong physical cultivation fault")
