"""FIFO demand and retirement times for the d=11 prescribed path."""
from collections import Counter
import json
from pathlib import Path
import subprocess

from .walk_pool import PLACEMENTS, DEPTH, INTERVAL, bank_layout


def command(source, pool, *, depth=DEPTH):
    args = [pool/"timing",source,str(INTERVAL),str(depth),"13"]
    for counts in PLACEMENTS.values():
        stages = bank_layout(dict(banks=6,levels=4,period=84,bank_counts=counts))
        args.extend(str(value) for pair in zip(*stages) for value in pair)
    return args


def measure(source, pool):
    """Scan all unmodified holdout records. Slots are sized separately."""
    subprocess.run(["c++","-std=c++17","-Wall","-O3",Path(__file__).with_suffix(".cpp"),
                    "-o",pool/"timing"],check=True)
    with (source/"holdout/shots.txt").open() as jobs,(pool/"timing.txt").open("w") as output:
        subprocess.run(command(source,pool),stdin=jobs,stdout=output,check=True)


def parse(line):
    k, i, *row = map(int,line.split())
    if len(row)!=5*len(PLACEMENTS):
        raise ValueError("missing placement measurements")
    result = {}
    for j,tag in enumerate(PLACEMENTS):
        depth, stalls, last, selector, packet = row[5*j:5*j+5]
        result[tag] = dict(depth=depth,stalls=stalls,last=last,selector=selector,packet=packet)
    return k,i,result


def summarize(source, pool):
    meta = json.loads((source/"holdout/samples.json").read_text())
    if meta["distance"]!=11 or meta["rates"]!=[3e-5,1e-4] or meta["n"]!=2048:
        raise ValueError("expected the original d=11 holdout")
    batches = [[],[]]
    for line in (pool/"timing.txt").read_text().splitlines():
        k,i,result = parse(line)
        if k not in (0,1) or i!=len(batches[k]):
            raise ValueError("unexpected job index")
        batches[k].append(result)
    report = []
    for p,batch in zip(meta["rates"],batches,strict=True):
        if len(batch)!=meta["n"]:
            raise ValueError("unexpected holdout size")
        placements = {}
        for tag in PLACEMENTS:
            entries = [r[tag] for r in batch]
            if any((a["depth"]>DEPTH)!=(a["stalls"]>0) for a in entries):
                raise ValueError("FIFO demand inconsistent with stalls")
            hist = Counter(a["depth"] for a in entries)
            placements[tag] = dict(
                required_depth_histogram=dict(sorted(hist.items())),
                stalls_at_12={i:a["stalls"] for i,a in enumerate(entries) if a["stalls"]},
                max_depth=max(hist),
                depth_differs_from_uniform=sum(r[tag]["depth"]!=r["uniform"]["depth"] for r in batch),
                uninterrupted_min_selector=min(a["selector"] for a in entries),
                uninterrupted_min_packet=min(a["packet"] for a in entries))
        report.append(dict(p=p,jobs=len(batch),placements=placements))
    return report


def vector(directory, report, width):
    """Read back bench inputs, including all hits across shared lap boundaries."""
    hits = []
    for line in (directory/"rows.hex").read_text().splitlines():
        row = int(line,16)
        base, bits = divmod(row,1<<width)
        while bits:
            bit = bits & -bits
            bits ^= bit
            hits.append(base+bit.bit_length()-1)
    masks = [x["physical"] for x in report["packets"]]
    if len(hits)!=report["hits"] or len(masks)!=36:
        raise ValueError("unexpected RTL inputs")
    return " ".join(map(str,[0,0,len(hits),*masks,*hits]))+"\n"


def crosscheck(source, pool, cases):
    """Test the fast event model against complete simulated RTL jobs."""
    width = json.loads((source/"layout.json").read_text())["dimensions"]["row"]
    by_depth = {}
    for name,tags in cases.items():
        first = next(v for v in tags.values() if "last" in v)
        sample = None
        for tag,report in tags.items():
            if "last" in report:
                if report["selector_last"]!={"physical":13,"graph":13} or report["depth"]!=first["depth"]:
                    raise ValueError("unexpected clock configuration")
                row = vector(pool/tag/name,report,width)
                if sample is not None and row!=sample:
                    raise ValueError("placements received different jobs")
                sample = row
        by_depth.setdefault(first["depth"],[]).append((name,sample))
    results = {}
    for depth,samples in by_depth.items():
        output = subprocess.run(command(source,pool,depth=depth),input="".join(x[1] for x in samples),
                                text=True,capture_output=True,check=True).stdout
        for (name,_),line in zip(samples,output.splitlines(),strict=True):
            _,_,times = parse(line)
            results[name] = {}
            for tag,report in cases[name].items():
                if "overflow_level" in report:
                    continue
                t = times[tag]
                for field in ("stalls","last"):
                    if report[field]!=t[field]:
                        raise ValueError((name,tag,field,t[field],report[field]))
                if not t["stalls"]:
                    for kind in ("selector","packet"):
                        if t[kind]!=report["deadlines"][kind]["min_spare_clocks"]:
                            raise ValueError((name,tag,kind,t[kind],report["deadlines"]))
                results[name][tag] = t["depth"]
    return results
