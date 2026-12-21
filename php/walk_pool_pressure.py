"""Per-bank peak slot demand and ROM requests for the distance-11 holdout.

Run after python -m php.walk_distance -d 11 --outer. Reads the original
detector records and archived unbanked outcomes. The ten-way XOR groups
are additional synthetic workloads, never used as noise-rate estimates.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess

from .walk_pool import PLACEMENTS, SLOTS, bank_layout

ROOT = Path(__file__).resolve().parents[1]


def stages(counts):
    dims = dict(bank_counts=counts,banks=6,period=84,levels=4)
    return tuple((j,n,h) for j,(n,h) in enumerate(zip(*bank_layout(dims),strict=True)))


# Each distinct stage can be replayed once because the merged survivor
# stream is independent of placement. The C++ driver checks this property.
STAGES = sorted({s for counts in PLACEMENTS.values() for s in stages(counts)})


def stress(shots, out, group=10):
    """XOR non-overlapping groups of the second rate, ignoring an incomplete tail."""
    hits,mask = set(),[0]*36
    batches = 0
    for line in shots:
        if not line.startswith("1 "):
            continue
        _,i,n,*data = map(int,line.split())
        if n!=len(data)-36:
            raise ValueError("malformed hit list")
        hits.symmetric_difference_update(data[36:])
        for j,w in enumerate(data[:36]):
            mask[j] ^= w
        if (i+1)%group==0:
            print(2,batches,len(hits),*mask,*sorted(hits),file=out)
            batches+=1
            hits,mask = set(),[0]*36
    return batches


def challenge(layout, out):
    case = json.loads((ROOT/"docs/walk-outer-witness.json").read_text())
    base = layout["descriptors"]["None -> INIT"]["size"]
    hits = [base+u for u in case["joint_hits"]]
    mask = [0]*36
    mask[1] = case["joint_mask"]
    print(3,0,len(hits),*mask,*hits,file=out)


def measure(root, build):
    """Re-decode intact jobs. Emit one triplet per bank in STAGES order."""
    layout = json.loads((root/"layout.json").read_text())
    dims = layout["dimensions"]
    meta = json.loads((root/"holdout/samples.json").read_text())
    if ([dims[k] for k in ("d","levels","period","fan")]!=[11,4,84,48]
            or meta["distance"]!=11 or meta["rates"]!=[3e-5,1e-4]
            or meta["names"][:2]!=["INIT","NARROW"]):
        raise ValueError("expected the distance-11 four-stage holdout")
    build.mkdir(parents=True,exist_ok=True)
    extra = build/"extra.txt"
    with (root/"holdout/shots.txt").open() as shots,extra.open("w") as out:
        groups = stress(shots,out)
        challenge(layout,out)
    if groups!=meta["n"]//10:
        raise ValueError("unexpected number of groups")
    program = build/"pressure"
    subprocess.run(["c++","-std=c++17","-Wall","-O3",Path(__file__).with_suffix(".cpp"),
                    "-o",program],check=True)
    with (build/"pressure.txt").open("w") as f:
        subprocess.run([program,root,extra,*(str(x) for stage in STAGES for x in stage)],
                       stdout=f,check=True)
    return meta


def read_records(root, build, n):
    """Check forwarding counts and all 36 packet differences before sizing."""
    expected = {}
    with (root/"holdout/outcomes.txt").open() as f:
        for line in f:
            k,j,mode,*data = map(int,line.split())
            if mode==1:
                if (k,j) in expected:
                    raise ValueError("duplicate intact outcome")
                expected[k,j] = data
    batches = [[],[],[],[]]
    with (build/"pressure.txt").open() as f:
        for line in f:
            k,j,*row = map(int,line.split())
            if not 0<=k<4 or j!=len(batches[k]) or len(row)!=41+3*sum(b for _,b,_ in STAGES):
                raise ValueError("unexpected measurement")
            if k<2 and row[:41]!=expected.pop((k,j),None):
                raise ValueError(("archived outcome mismatch",k,j))
            if k==3 and any(row[5:41]):
                raise ValueError("six-fault sample changed the packet")
            levels = {}
            offset = 41
            for stage in STAGES:
                end = offset+3*stage[1]
                levels[stage] = {name:row[offset+i:end:3] for i,name in enumerate(("copies","reads","peak"))}
                offset = end
            batches[k].append((row[:5],levels))
    if expected or list(map(len,batches))!=[n,n,n//10,1]:
        raise ValueError("wrong batch sizes")
    counts,levels = batches[3][0]
    rtl = json.loads((root/"buffered/report.json").read_text())
    if counts!=[rtl["hits"],*(x["survivors"] for x in rtl["levels"])]:
        raise ValueError("different six-fault survivors")
    for stage,ref in zip(stages(PLACEMENTS["uniform"]),rtl["levels"],strict=True):
        if any(ref[name]!=v for name,v in levels[stage].items()):
            raise ValueError(("bank counters differ from six-fault RTL",stage))
    return batches


def summarize(records):
    """Aggregate counts, preserving the peak per job across all banks."""
    counts = [sum(v) for v in zip(*(r[0] for r in records),strict=True)]
    levels,peaks,reads = [],{},{}
    for stage in STAGES:
        j,b,h = stage
        jobs = [r[1][stage] for r in records]
        peaks[stage] = [max(job["peak"]) for job in jobs]
        totals = {}
        for metric,reduce in (("copies",sum),("reads",sum),("peak",max)):
            totals[metric] = [reduce(v) for v in zip(*(job[metric] for job in jobs),strict=True)]
        reads[stage] = sum(totals["reads"])
        hist = Counter(peaks[stage])
        levels.append(dict(level=j,banks=b,halo=h,**totals,
                           job_peak_histogram=dict(sorted(hist.items()))))
    layouts = {}
    for name,placement in PLACEMENTS.items():
        stack = stages(placement)
        over = [{i for i,p in enumerate(peaks[s]) if p>SLOTS[s[0]]} for s in stack]
        accesses = [reads[s] for s in stack]
        layouts[name] = dict(peak=[max(peaks[s]) for s in stack],
                             over_capacity=[len(o) for o in over],any_over_capacity=len(set.union(*over)),
                             reads=accesses,box_reads=sum(accesses[1:]),total_reads=sum(accesses))
    physical = peaks[stages(PLACEMENTS["uniform"])[0]]
    over = {cap:sum(p>cap for p in physical) for cap in (24,28,32)}
    return dict(jobs=len(records),hits_and_survivors=counts,physical_over_capacity=over,
                first_above_24=[i for i,p in enumerate(physical) if p>24][:5],
                placements=layouts,levels=levels)


def report(root, build, meta):
    batches = read_records(root,build,meta["n"])
    return dict(distance=11,seed=meta["seed"],stim=meta["stim"],mode="intact",
        stages=["physical","radius 2","radius 4","radius 8"],banks=PLACEMENTS,slots=SLOTS,
        method="Unlimited-slot replay on the prescribed continuation. Each bank arbitrates its own halo. "
               "The job peak is the maximum simultaneous live count in any one bank of a stage. "
               "Over-capacity counts are jobs. Copies and ROM requests are summed over jobs. "
               "Upper demand assumes no losses at preceding stages.",
        checked="Each bank's home survivors match the unpartitioned solver. Each original job matches "
                "the archived counts and 36 packet words. Uniform six-fault counters match RTL.",
        holdout=[dict(p=p,**summarize(batch)) for p,batch in zip(meta["rates"],batches[:2],strict=True)],
        xor_stress=dict(method="XOR successive disjoint groups of ten p=0.0001 holdout records. "
                               "Discard the incomplete last group. Synthetic workload only.",
                        **summarize(batches[2])),
        six_faults=summarize(batches[3]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,default=ROOT/"build/walk-rtl/distance/d11w")
    parser.add_argument("--build",type=Path,default=ROOT/"build/walk-rtl/pool/pressure")
    parser.add_argument("--out",type=Path,default=ROOT/"docs/walk-pool-pressure.json")
    args = parser.parse_args()
    meta = measure(args.source,args.build)
    args.out.write_text(json.dumps(report(args.source,args.build,meta),indent=2)+"\n")


if __name__=="__main__":
    main()
