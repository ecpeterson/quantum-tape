"""Measure the isolated station's strict herald rate under circuit noise."""
import argparse
from collections import Counter
import json
from math import sqrt

from .walk_lake_cultivation_source import Source, decode


def survey(p, trials, seed):
    """Station only. Report unresolved outgoing cuts, never classify them as logical errors."""
    source = Source(seed)
    counts = Counter()
    for _ in range(trials):
        sample = source.sample(p)
        r = decode(sample.reports)
        if not r.accepted:
            counts["rejected"] += 1
        else:
            cut = sample.cut(r)
            counts["accepted"] += 1
            counts["accepted_with_faults"] += int(bool(sample.faults))
            counts["nonempty_cut"] += int(bool(cut.x or cut.z or cut.checks))
    q = counts["accepted"] / trials
    z = 1.96
    den = 1 + z*z/trials
    center = (q + z*z/(2*trials)) / den
    radius = z * sqrt((q*(1-q) + z*z/(4*trials))/trials) / den
    return dict(p=p, idle=p/10, seed=seed, trials=trials,
                accepted=counts["accepted"], rejected=counts["rejected"],
                accepted_with_faults=counts["accepted_with_faults"],
                nonempty_cut=counts["nonempty_cut"], fraction=q,
                wilson95=[max(0, center-radius), min(1, center+radius)],
                iid_delivery_within_three=1-(1-q)**3)


def processor():
    """Compare identical consumers with one station-equipped RTL build."""
    from tempfile import TemporaryDirectory
    from .walk_lake_auto_t import branch_score
    from .walk_lake_program import compile_parity_t, pack_sequence
    from .walk_lake_rtl import RTLRun, compile_rtl

    cases = [
        ("raw", 0, 1, False, 3),
        ("distilled", 0, 1, False, 3),
        ("cultivated", 0, 1, False, 3),
        ("cultivated", 2e-6, 1, True, 3),
        ("cultivated", 3e-5, 1023, False, 3),
        ("cultivated", 2e-6, 1, True, 1),
    ]
    with TemporaryDirectory() as tmp:
        exe = compile_rtl(build=tmp, protected=True, flyby=True, timing="fast")
        for supply, p, seed, strike, limit in cases:
            images = compile_parity_t(direct=True, supply=supply, limit=limit)
            wire = pack_sequence(op.to_bytes() for op in images)
            sim = RTLRun(executable=exe, protected=True, flyby=True,
                         timing="fast", p=p, seed=seed, strike=strike)
            result = sim.execute_sequence(wire)
            score = branch_score(sim, meter_bits=4) if result["released"] else None
            row = dict(supply=supply, p=p, seed=seed, strike=strike, wire=wire.hex(),
                       ticks=result["terminal_tick"], released=result["released"],
                       exhausted=result["exhausted"], rejected=result["rejected"],
                       checks=[hex(a["syndrome"]) for a in sim.attempts],
                       hits=result["hits"], stall_clocks=sim.rtl["spatial"]["stall_clocks"],
                       score=score)
            if supply == "cultivated":
                row["cuts"] = [a["stop"] for a in sim.attempts]
                row["station_faults"] = [a["station_faults"] for a in sim.attempts]
                if sim.ch.sources:
                    shot = sim.ch.sources[0]
                    row["departure_checks"] = sorted(set(shot["raw_checks"]) ^ set(shot["correct_checks"]))
            yield row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processor", action="store_true", help="run the six fixed RTL examples")
    parser.add_argument("--trials", type=int, default=4096)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--p", type=float, nargs="+", default=[2e-6, 3e-5, 1e-4, 1e-3])
    args = parser.parse_args()
    if args.trials < 1:
        parser.error("expected positive trial count")
    if args.processor:
        print(json.dumps(list(processor()), indent=2))
    else:
        print(json.dumps([survey(p, args.trials, args.seed) for p in args.p], indent=2))
