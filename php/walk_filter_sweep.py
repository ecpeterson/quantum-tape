"""Paired filter ablations on identical noisy factory detector streams."""
from collections import defaultdict
from functools import lru_cache
import json
from pathlib import Path
from shutil import which
import subprocess

from .walk_factory_theory import MASKS, Signature, canonical, mass, signature
from .walk_resident_data import ROOT, RATES, sample
from .walk_resident_geometry import plan, sizes
from .walk_stream_inputs import _schedule, fixed_continuation
from .walk_stream_check import stitch
from .walk_stream_signature import _branches

MODES=("bypass","intact","unambiguous","no_singletons","isolated_singletons",
       "isolated_groups","no_orphan_neighbor")
NAMES=tuple(_schedule())
BRANCHES=_branches(NAMES)
# G_i contains the signatures of a changed selector, a phase on the
# corresponding parity, or both. Membership does not localize the fault.
ONE_INPUT=frozenset(canonical(Signature(x<<i,y*m,0),BRANCHES).word()
                    for i,m in enumerate(MASKS) for x,y in ((1,0),(0,1),(1,1)))-{0}


def compile_sweep(root=ROOT):
    work=root/"noise"
    work.mkdir(parents=True,exist_ok=True)
    subprocess.run([which("c++") or "c++","-std=c++17","-Wall","-O3",
                    Path(__file__).with_suffix(".cpp"),"-o",work/"sweep"],check=True)
    dims=sizes(root)
    table=json.loads((root/"layout.json").read_text())["descriptors"]
    extent=sum(table[f"{a} -> {b}"]["size"] for a,b in zip((None,*NAMES),NAMES))
    with (work/"graph").open("w") as f:
        print(extent,dims["period"],dims["back"],file=f)
        for i,t,x,y,ch,b in plan(NAMES,root):
            print(i,dims["lap"]*i+t,x,y,ch,b,file=f)


def decode(work,root=ROOT,modes=MODES):
    extra=["--outer"] if sizes(root).get("levels")==4 else []
    with (work/"shots.txt").open() as f,(work/"outcomes.txt").open("w") as out:
        mask=sum(1<<MODES.index(m) for m in modes)
        subprocess.run([root/"noise/sweep",root,root/"noise/graph",str(mask),*extra],stdin=f,stdout=out,check=True)


def validate(jobs,root=ROOT):
    """Compare all 36 sign words and every residual count with RTL traces.

    The 35-lap references were separately checked against the batch
    spanning-forest solver, including the unfiltered count-rule control.
    """
    traces=json.loads((Path(__file__).resolve().parents[1]/"docs/walk-stream.json").read_text())
    vectors=[]
    for j,s in enumerate(jobs):
        masks=[(s.physical>>(14*i))&16383 for i in range(36)]
        vectors.append(" ".join(map(str,(0,j,len(s.hits),*masks,*s.hits))))
    rows=subprocess.run([root/"noise/sweep",root,root/"noise/graph"],
                        input="\n".join(vectors)+"\n",text=True,capture_output=True,check=True)
    checked=[]
    for line in rows.stdout.splitlines():
        _,j,i,n,mid,wide,left,*delta=map(int,line.split())
        name={(0,0):"priority",(0,1):"trim_low",(1,1):"trim_high"}.get((j,i))
        if name is None:
            continue
        trace=traces[name]
        expected=[row["physical"]^row["decoded"] for row in trace["slabs"]]
        counts=[n]+[level["forwarded"] for level in trace["levels"]]
        if not i:
            counts.insert(1,n)
        if n!=trace["hits"] or delta!=expected or [n,mid,wide,left]!=counts:
            raise ValueError(("sweep differs from seed-42 replay",name))
        checked.append(name)
    if len(checked)!=3:
        raise ValueError("missing control")
    return checked


@lru_cache(maxsize=65536)
def score(discrepancy):
    packets=list(discrepancy)
    if len(packets)!=36 or packets[-1]&~33:
        raise ValueError("unexpected terminal packet")
    park=packets.pop()
    packets[-1]^=park
    raw=signature(packets,BRANCHES)
    reduced=canonical(raw,BRANCHES)
    a,b=mass(reduced,BRANCHES)
    return dict(nonzero=int(bool(reduced.word())),selector=int(bool(raw.selector)),
                one_input=int(reduced.word() in ONE_INPUT),
                accept=float(a),accepted_loss=float(b),positive_loss=int(b>0))


def classify(row):
    n,m,w,*rest=row
    left,*packets=rest[-37:]
    if len(rest) not in (37,38):
        raise ValueError("wrong number of packet words")
    extra=dict(after_second_box=rest[0]) if len(rest)==38 else {}
    return dict(hits=n,after_physical=m,after_first_box=w,left=left,**extra,
                unresolved=int(left>0),**({} if left else score(tuple(packets))))


def totals(arm,by_resource=False):
    result={key:sum(a.get(key,0) for a in arm) for key in
            ("hits","after_physical","after_first_box","left","unresolved","nonzero",
             "selector","accept","accepted_loss","positive_loss")}
    if "after_second_box" in arm[0]:
        result["after_second_box"]=sum(a["after_second_box"] for a in arm)
    if by_resource:
        compatible=[a for a in arm if a.get("one_input")]
        result["one_input_compatible"]=len(compatible)
        result["outside_one_input"]=result["nonzero"]-len(compatible)
        result["one_input_positive_loss"]=sum(a["positive_loss"] for a in compatible)
    result["complete"]=len(arm)-result["unresolved"]
    result["loss_given_accept"]=(result["accepted_loss"]/result["accept"]
                                 if result["accept"] else None)
    return result


def paired(a,b):
    """Partition completion outcomes first. Compare signs only on common support."""
    pairs=list(zip(a,b,strict=True))
    done=[(x,y) for x,y in pairs if not (x["left"] or y["left"])]
    result=dict(both_complete=len(done),
                first_only=sum(not x["left"] and y["left"]>0 for x,y in pairs),
                second_only=sum(x["left"]>0 and not y["left"] for x,y in pairs),
                neither=sum(x["left"]>0 and y["left"]>0 for x,y in pairs))
    for k in ("nonzero","selector","positive_loss"):
        result[k]=dict(introduced=sum(x[k]<y[k] for x,y in done),
                       rescued=sum(x[k]>y[k] for x,y in done),
                       both=sum(x[k] and y[k] for x,y in done))
    return result


def summarize(work,modes=MODES,*,by_resource=False):
    meta=json.loads((work/"samples.json").read_text())
    if tuple(meta["names"])!=NAMES:
        raise ValueError("wrong branch schedule")
    records=defaultdict(list)
    with (work/"outcomes.txt").open() as f:
        for line in f:
            k,j,i,*row=map(int,line.split())
            arm=records[k,MODES[i]]
            if j!=len(arm):
                raise ValueError("unsynchronized arms")
            arm.append(classify(row))
    rows=[]
    for k,p in enumerate(meta["rates"]):
        arms={m:records[k,m] for m in modes}
        if any(len(arm)!=meta["n"] for arm in arms.values()):
            raise ValueError("missing trial")
        if any(len({a[j]["hits"] for a in arms.values()})!=1 for j in range(meta["n"])):
            raise ValueError("inconsistent trial")
        comparisons=[(modes[0],m) for m in modes[1:]] if modes!=MODES else (
            [("bypass","intact")]+[("intact",m) for m in MODES[2:]])
        rows.append(dict(p=p,arms={m:totals(arm,by_resource) for m,arm in arms.items()},
            paired={f"{a} -> {b}":paired(arms[a],arms[b]) for a,b in comparisons}))
    return dict(seed=meta["seed"],stim=meta["stim"],shots_per_rate=meta["n"],rows=rows)


def report(root=ROOT):
    return dict(distance=7,prescribed_branches=BRANCHES,templates=NAMES,
                modes=MODES,sweep=summarize(root/"noise"),replication=summarize(root/"holdout"),
                quiet=summarize(root/"quiet"))


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reuse-samples",action="store_true")
    parser.add_argument("--out",type=Path,default=Path("docs/walk-filter-sweep.json"))
    args=parser.parse_args()
    compile_sweep()
    for name,n,seed,rates in (("noise",256,9001,RATES),("holdout",2048,77531,[3e-5,1e-4]),
                              ("quiet",2048,119701,[1e-5])):
        if not args.reuse_samples:
            sample(ROOT/name,n,seed,rates)
        decode(ROOT/name)
    tests=validate(stitch(list(fixed_continuation(7,p,42))) for p in (1e-4,1e-3))
    args.out.write_text(json.dumps(dict(report(),verified_traces=tests),indent=2)+"\n")
