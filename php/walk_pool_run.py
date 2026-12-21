"""Compare decoder placements on identical distance-eleven geometry and jobs."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
import re
import subprocess

from . import walk_distance as distance, walk_resident_check as check
from . import walk_resident_geometry as geometry, walk_resident_shards as shards
from .walk_pool import DEPTH, INTERVAL, PLACEMENTS, SLOTS, bank_layout
from .walk_resident import memory
from .walk_stream_check import reference, simulate

BUFFERED = dict(slots=(28,12,12,4),depth=24)
WIDE_SHARED = dict(slots=(28,20,12,4),depth=34)
OVERFLOWS = {("overload","shared"):1, ("combo","shared"):1, ("combo","tapered"):2}


def prepare(source, root, counts):
    """Repack a compiled image, leaving its circuit and joins unchanged."""
    layout = json.loads((source/"layout.json").read_text())
    dims = layout["dimensions"]
    if (dims["d"], dims.get("levels",3), dims["banks"]) != (11,4,6):
        raise ValueError("expected the d=11 radius-eight image")
    dims["bank_counts"] = list(counts)
    bank_layout(dims)
    if counts[0] != dims["banks"] or root.resolve() == source.resolve():
        raise ValueError("keep physical placement and use a separate build directory")
    root.mkdir(parents=True, exist_ok=True)
    for name in ("physical","boxes","xy.hex"):
        dest = root/name
        if not dest.exists():
            dest.symlink_to((source/name).resolve(strict=True))
        elif not dest.samefile(source/name):
            raise ValueError(f"unexpected geometry at {dest}")
    (root/"layout.json").write_text(json.dumps(layout,indent=2)+"\n")
    return shards.build(root)


def config(root):
    return replace(distance.config(geometry.sizes(root),SLOTS),depth=DEPTH)


def holdout_job(source, slabs, index):
    """Restore a joined draw. Place each shared detector on the incoming side."""
    from bisect import bisect_left
    with (source/"holdout/shots.txt").open() as f:
        line = next(line for line in f if line.startswith(f"1 {index} "))
    _, _, n, *values = map(int,line.split())
    hits = values[len(slabs):]
    if len(hits)!=n or hits!=sorted(set(hits)):
        raise ValueError("invalid holdout IDs")
    start = base = 0
    result = []
    for slab,mask in zip(slabs,values[:len(slabs)],strict=True):
        limit = base + len(slab.pos) - (0 if slab.name=="PARK" else slab.outgoing)
        end = bisect_left(hits,limit,start)
        result.append(replace(slab,mask=mask,hits=tuple(u-base for u in hits[start:end])))
        base,start = limit,end
    if start!=n:
        raise ValueError("holdout outside image")
    return result


def replay(source, pool, name, slabs, *, workers=1, tags=None, depth=DEPTH, slots=SLOTS):
    """Share the batch oracle between placements but check each RTL independently."""
    from concurrent.futures import ThreadPoolExecutor
    c = replace(config(source),depth=depth,slots=slots)
    s, bounds = distance.inputs(11,slabs,8)
    ref = reference(c,s)
    packets = [dict(name=x.name,physical=x.mask,decoded=(ref["word"]>>(14*i))&16383)
               for i,x in enumerate(slabs)]

    def run(tag):
        root = pool/tag
        out = root/name
        counts, _ = bank_layout(geometry.sizes(root))
        if counts != PLACEMENTS[tag]:
            raise ValueError("wrong installed placement")
        check.build(out,c,s,root)
        expected = OVERFLOWS.get((name,tag))
        try:
            log = simulate(out,INTERVAL)
        except subprocess.CalledProcessError:
            if expected is None:
                raise
            # Only the expected isolated failure is a passing negative test.
            message = (out/"trace.log").read_text()
            match = re.search(r"control error t=\s*(\d+) cycle=\s*(\d+) map=0 slots=1 stages=(\d+)\b",message)
            if not match or match[3]!=f"{1<<expected:04b}":
                raise
            return dict(overflow_level=expected, rows_accepted=int(match[1]), cycle=int(match[2]))
        if expected is not None:
            raise ValueError(f"expected a level {expected} slot overflow")
        return log

    reports = {}
    with ThreadPoolExecutor(max_workers=workers) as executor:
        tasks = {tag:executor.submit(run,tag) for tag in (tags or reversed(PLACEMENTS))}
        for tag, task in tasks.items():
            outcome = task.result()
            if isinstance(outcome,dict):
                result = outcome
            else:
                result = check.verify(c,s,ref,outcome,INTERVAL,banks=PLACEMENTS[tag],
                                      selector_tail=max(bounds.values()))
                result.update(depth=c.depth,selector_last=bounds,detectors=len(s.pos),
                              rows=s.pos[-1][0]+1,packets=packets)
                result["matched_packets"] = distance.validate(source,result,slabs)
            (pool/tag/name/"report.json").write_text(json.dumps(result,indent=2)+"\n")
            reports[tag] = result
    return reports


def resources(root):
    m = memory(root)
    banks = m["banks"]
    levels = [sum(b["stored_bits"] for b in level) for level in banks["levels"]]
    if sum(levels)+m["xy"]!=m["all_payload_bits"]:
        raise ValueError("inconsistent memory total")
    counts,halos = bank_layout(geometry.sizes(root))
    return dict(banks=counts,halos=halos,engines=sum(counts),bits_by_level=levels,
                coordinate_bits=m["xy"],translation_bits_in_levels=banks["translation_bits"],
                total_bits=m["all_payload_bits"])


def map_logic(pool, *, read_saved=False):
    """Map the ring and directory separately. Reuse identical address functions."""
    from .walk_resident import map_directory
    from .walk_stream_ring import synthesize

    def saved(path, build):
        if read_saved:
            return json.loads(path.read_text())
        stats = build()
        path.write_text(json.dumps(stats,indent=2)+"\n")
        return stats

    # All of these ROMs have independent inputs. A separate copy of the
    # logic is charged per reader even if the truth table is identical.
    cache, results = {}, {}
    for tag in ("tapered","paired","uniform","shared"):
        root = pool/tag
        c = config(root)
        counts,halos = bank_layout(geometry.sizes(root))
        mapped = {}
        designs = {"ring":c}
        if tag in ("shared","tapered"):
            designs["buffered_map"] = replace(c,**(BUFFERED if tag=="tapered" else WIDE_SHARED))
        for kind,design in designs.items():
            mapped[kind] = saved(root/kind/"map.json",
                                lambda:synthesize(root/kind,design,halos,counts))
        mapped["directory"] = saved(root/"directory/map.json",lambda:map_directory(root))
        levels = memory(root)["banks"]["levels"]
        paths, costs = [], []
        for j,level in enumerate(levels):
            total = 0
            for b,reader in enumerate(level):
                if not reader["translation_width"]:
                    continue
                directory = root/"shards"/str(j)/str(b)
                key = (reader["shift"],reader["translation_width"],
                       (directory/"translation.hex").read_bytes())
                if key not in cache:
                    cache[key] = saved(directory/"translate.json",
                                       lambda:shards.synthesize(root,unit=(j,b)))
                total += cache[key]["luts"]
                paths.append(cache[key]["longest_lut_path"])
            costs.append(total)
        mapped["translation"] = dict(luts=sum(costs),by_level=costs,longest_lut_path=max(paths))
        results[tag] = mapped
    return results


def compact(reports, depths):
    """Keep per-bank occupancy, traffic and the quantities used at dispatch."""
    result = {}
    for tag, trace in reports.items():
        if "overflow_level" in trace:
            result[tag] = trace
            continue
        stages = trace["levels"]
        stats = dict(hits=trace["hits"],survivors=[v["survivors"] for v in stages],
                     winners=[v["winners"] for v in stages],peak=[v["peak"] for v in stages],
                     reads=[sum(v["reads"]) for v in stages],slots=[v["slots"] for v in stages],
                     depth=trace["depth"],stalls=trace["stalls"],last=trace["last"],
                     model_required_depth=depths[tag],oracle_packets=trace["matched_packets"],
                     packet_differences=[dict(lap=i,mask=r["physical"]^r["decoded"])
                                         for i,r in enumerate(trace["packets"],1)
                                         if r["physical"]!=r["decoded"]])
        if "signature" in trace:
            sig = trace["signature"]
            stats["logical"] = {key:sig[key] for key in ("canonical_word","selector_disagreements",
                                                         "acceptance","accepted_infidelity_mass")}
        if not trace["stalls"]:
            for kind in ("selector","packet"):
                stats[kind+"_spare"]=trace["deadlines"][kind]["min_spare_clocks"]
        result[tag] = stats
    return result


def cases(source, slabs):
    from .walk_pool_burst import burst
    from .walk_pool_combo import combo
    yield "noise",slabs,{}
    yield "burst",distance.challenge(slabs),{}
    yield "spread",burst(slabs),{}
    yield "overload",burst(slabs,extra=True),{}
    yield "combo",combo(slabs),{}
    yield "buffered",combo(slabs),dict(tags=["tapered"],**BUFFERED)
    yield "wide_shared",combo(slabs),dict(tags=["shared"],**WIDE_SHARED)
    for index,depth in ((1908,12),(1908,14),(869,14)):
        yield f"job{index}_{depth}",holdout_job(source,slabs,index),dict(tags=["tapered"],depth=depth)
    for name,job in buffered_cases(source,slabs):
        yield name,job,dict(tags=["tapered"],**BUFFERED)


def buffered_cases(source, slabs):
    from .walk_pool_burst import burst
    yield "buffered_noise",slabs
    yield "buffered_burst",distance.challenge(slabs)
    yield "buffered_spread",burst(slabs)
    yield "buffered_overload",burst(slabs,extra=True)
    for index in (1908,869):
        yield f"buffered_job{index}",holdout_job(source,slabs,index)


def compare(source, pool, jobs, *, audit=False, synth=False, read_saved=False):
    from . import walk_pool_timing as timing
    from .walk_pool_burst import certificate

    meta = json.loads((source/"holdout/samples.json").read_text())
    result = dict(distance=11,clocks_per_row=INTERVAL,slots=SLOTS,depth=DEPTH,
                  fixed_continuation=True,holdout_seed=meta["seed"],stim=meta["stim"],
                  buffered=BUFFERED,wide_shared=WIDE_SHARED,noise=dict(seed=42,p=1e-4),
                  spread=certificate(extra=True),layouts={})
    for tag in PLACEMENTS:
        root = pool/tag
        r = resources(root)
        if audit:
            from tests.test_walk_resident_shards import audit as check_banks
            if not read_saved:
                (root/"audit.json").write_text(json.dumps(check_banks(root),indent=2)+"\n")
            r["audit"] = json.loads((root/"audit.json").read_text())
        result["layouts"][tag] = r
    if not read_saved:
        timing.measure(source,pool)
    result["holdout"] = timing.summarize(source,pool)
    depths = timing.crosscheck(source,pool,jobs)
    result["rtl"] = {name:compact(reports,depths[name]) for name,reports in jobs.items()}
    if synth:
        result["logic"] = map_logic(pool,read_saved=read_saved)
    return result


def main():
    from .walk_stream_inputs import local_inputs

    parser = argparse.ArgumentParser(description=__doc__)
    path = geometry.RESIDENT.parent
    parser.add_argument("--source",type=Path,default=path/"distance/d11w")
    parser.add_argument("--build",type=Path,default=path/"pool")
    parser.add_argument("--out",type=Path,default=Path("docs/walk-pool.json"))
    parser.add_argument("--workers",type=int,default=1,choices=range(1,5))
    parser.add_argument("--audit",action="store_true",help="check every reachable address in RTL")
    parser.add_argument("--synth",action="store_true",help="also map logic with Yosys and ABC")
    args = parser.parse_args()
    for tag,counts in PLACEMENTS.items():
        prepare(args.source,args.build/tag,counts)
    templates = dict(geometry.templates(11))
    slabs = [replace(templates[r["name"]],hits=tuple(r["hits"]),mask=r["physical"])
             for r in local_inputs(11,1e-4,42)]
    jobs = {name:replay(args.source,args.build,name,job,workers=args.workers,**options)
            for name,job,options in cases(args.source,slabs)}
    result = compare(args.source,args.build,jobs,audit=args.audit,synth=args.synth)
    args.out.write_text(json.dumps(result,indent=2)+"\n")


if __name__=="__main__":
    main()
