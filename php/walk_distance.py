"""Build larger resident decoders and compare like-for-like noisy jobs.

The input is a prescribed continuation. These runs exercise the decoder,
including its geometry directory and real seam lookups. They do not
instantiate the distance-seven factory or simulate an adaptive yield.
"""
import argparse
from dataclasses import replace
import json
from pathlib import Path
import subprocess

from . import walk_filter_sweep as sweep
from . import walk_resident_check as check
from . import walk_resident_geometry as geometry
from . import walk_resident_shards as shards
from . import walk_stream_channels as channels
from .walk_pool import bank_layout
from .walk_resident import memory
from .walk_resident_data import sample
from .walk_stream_check import Edge, reference, simulate, stitch

MODES=("intact","isolated_singletons")
RATES=(3e-5,1e-4)
SEED=77531
N=2048


def config(dims,slots=(20,6,4)):
    levels=dims.get("levels",3)
    if levels==4 and len(slots)==3:
        slots=(*slots,4)
    return replace(check.config("low"),slots=slots,scales=(0,2,4,8)[:levels],period=dims["period"],
                   time_bits=dims["time"],bits=dims["id"],row=dims["row"],fan=dims["fan"])


def local_edges(slabs,pos,remaining,largest=4):
    """Reduce memory in the independent batch oracle, preserving edge order.

    Retain all times reachable from any survivor through its largest
    proposal and the padded graph, including tentative cell routing. Drop entire
    out-of-window columns. Never turn a clipped pair into a boundary.
    The hardware still has all pages and sees every detector.
    """
    reach=2*largest-1+largest//8
    relevant={pos[u][0]+k for u in remaining for k in range(-reach,reach+1)}
    base=start=0
    for i,s in enumerate(slabs):
        local={v for v,(t,_,_) in enumerate(s.pos) if start+t in relevant}
        if local:
            labels={e.label:e.label<<(14*i) for e in s.edges}
            for e in s.edges:
                if all(v in local for v in e.detectors):
                    yield Edge(tuple(base+v for v in e.detectors),labels[e.label])
        base+=len(s.pos)-s.outgoing
        start+=s.rows


def inputs(d,slabs,largest=4):
    """Use the actual unfolded physical lists and the independent forest solver."""
    s=stitch(slabs)
    s.channels=channels.pages(d,slabs)
    _,remaining,_=channels.select(s.hits,s.channels)
    s.edges=local_edges(slabs,s.pos,remaining,largest)
    t=next(slab for slab in slabs if slab.name=="T+Y")
    graph=max(t.pos[u][0] for e in t.edges if e.label&1024 for u in e.detectors)
    physical=channels.book(d,t.name)
    anchor=max(t.pos[v][0] for v in range(len(physical))
               if any(mask&1024 for _,mask in physical[v]))
    return s,dict(graph=graph,physical=anchor)


def replay(root,slabs,*,interval=64,slots=(20,6,4),name="low",depth=8):
    dims=geometry.sizes(root)
    c=replace(config(dims,slots),depth=depth)
    s,bounds=inputs(dims["d"],slabs,c.scales[-1])
    out=root/name
    check.build(out,c,s,root)
    ref=reference(c,s)
    result=check.verify(c,s,ref,simulate(out,interval),interval,banks=bank_layout(dims)[0],
                        selector_tail=max(bounds.values()))
    result.update(depth=c.depth,selector_last=bounds,detectors=len(s.pos),rows=s.pos[-1][0]+1,
                  packets=[dict(name=x.name,physical=x.mask,decoded=(ref["word"]>>(14*i))&16383)
                           for i,x in enumerate(slabs)])
    (out/"report.json").write_text(json.dumps(result,indent=2)+"\n")
    return result


def validate(root,trace,slabs):
    """Compare every packet difference and forwarding count with streaming RTL."""
    dims=geometry.sizes(root)
    ids=set()
    base=0
    for row,s in zip(trace["packets"],slabs,strict=True):
        if row["name"]!=s.name or row["physical"]!=s.mask:
            raise ValueError("wrong physical sample")
        ids.symmetric_difference_update(base+v for v in s.hits)
        base+=len(s.pos)-(0 if s.name=="PARK" else s.outgoing)
    if base!=trace["detectors"] or len(ids)!=trace["hits"]:
        raise ValueError("bad test vector")
    vector=" ".join(map(str,(0,0,len(ids),*(row["physical"] for row in trace["packets"]),*sorted(ids))))
    extra=["--outer"] if dims.get("levels")==4 else []
    output=subprocess.run([root/"noise/sweep",root,root/"noise/graph","2",*extra],text=True,
        input=vector+"\n",capture_output=True,check=True)
    actual=list(map(int,output.stdout.split()))
    expected=[0,0,1,len(ids),*(level["survivors"] for level in trace["levels"]),
              *(row["physical"]^row["decoded"] for row in trace["packets"])]
    if actual!=expected:
        raise ValueError(("sweep differs from RTL",dims["d"],actual,expected))
    return len(trace["packets"])


def compare(root,*,reuse_samples=False):
    dims=geometry.sizes(root)
    work=root/"holdout"
    if not reuse_samples:
        sample(work,N,SEED,RATES,d=dims["d"])
    meta=json.loads((work/"samples.json").read_text())
    if (meta.get("distance",7),meta["seed"],meta["n"],tuple(meta["rates"]))!=(dims["d"],SEED,N,RATES):
        raise ValueError("expected the same sample design at each distance")
    sweep.compile_sweep(root)
    sweep.decode(work,root,MODES)
    return sweep.summarize(work,MODES,by_resource=True)


def challenge(slabs):
    """Place the checked six-fault cluster on an otherwise clean path."""
    from .walk_outer_witness import CHALLENGE
    clean=[replace(s,hits=(),mask=0) for s in slabs]
    if clean[1].name!="NARROW":
        raise ValueError("expected NARROW on lap 2")
    hits=set()
    book=channels.book(11,"NARROW")
    for anchor,index,group in CHALLENGE:
        if book[anchor][index]!=(group,0):
            raise ValueError("physical mechanism changed")
        hits.symmetric_difference_update(group)
    clean[1]=replace(clean[1],hits=tuple(sorted(hits)))
    return clean


def summarize(root,traces,holdout,audits):
    dims=geometry.sizes(root)
    dims.setdefault("levels",3)
    mem=memory(root)
    physical=mem["physical"]
    fields=("pins","records","max_page","max_back","stored_bits")
    tables=dict(physical={k:physical[k] for k in fields},
                boxes={k:mem["boxes"][k] for k in ("pins","margin","stored_bits")},
                coordinates=mem["xy"],bank_translation=mem["banks"]["translation_bits"],
                total=mem["all_payload_bits"])
    return dict(dimensions=dims,memory_bits=tables,audits=audits,holdout=holdout,traces=traces)


def run(root,d,*,outer=False,reuse_images=False,reuse_samples=False,audit=False):
    from tests.test_walk_resident_directory import check as check_directory
    from .walk_stream_inputs import local_inputs
    from . import walk_resident_boxes as boxes
    if outer and d!=11:
        raise ValueError("the outer-box challenge uses the d=11 NARROW template")
    templates=dict(geometry.templates(d))
    if not reuse_images:
        channels_dir=root/"physical"
        # A separate build directory for each distance and set of radii.
        if channels_dir.is_symlink():
            raise ValueError("use a dedicated build directory or --reuse-images")
        from .walk_resident_channels import build
        build(channels_dir,d=d)
        boxes.build(root/"boxes",templates,d=d,levels=3 if outer else 2)
        geometry.compact(root)
        shards.build(root)
    dims=geometry.sizes(root)
    if dims["d"]!=d or dims.get("levels",3)!=3+int(outer):
        raise ValueError("wrong image for requested distance or hierarchy")
    check_directory(root)
    audits=dict(previous_rows=geometry.previous_packet_rows(root))
    if audit:
        from tests.test_walk_resident_channels import audit as physical
        from tests.test_walk_resident_boxes import audit as box
        from tests.test_walk_resident_shards import audit as banks
        audits.update(physical=physical(root/"physical"),boxes=box(root/"boxes",templates,d=d),
                      banks=banks(root))
    holdout=compare(root,reuse_samples=reuse_samples)
    if outer:
        slabs=challenge([templates[name] for name in sweep.NAMES])
        cases=[("challenge",8),("buffered",12)]
        slots=(20,12,8,4)
    else:
        slabs=[replace(templates[r["name"]],hits=tuple(r["hits"]),mask=r["physical"])
               for r in local_inputs(d,1e-4,42)]
        cases=[("low",8)]
        slots=({7:16,9:20,11:24}[d],6,4)
    traces={}
    for name,depth in cases:
        trace=replay(root,slabs,slots=slots,name=name,depth=depth)
        trace["matched_packets"]=validate(root,trace,slabs)
        traces[name]=trace
    return summarize(root,traces,holdout,audits)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-d","--distance",type=int,nargs="+",choices=(7,9,11),default=[7,9,11])
    parser.add_argument("--outer",action="store_true",help="also run the d=11 radius-eight build")
    parser.add_argument("--audit",action="store_true",help="include hardware memory audits")
    parser.add_argument("--reuse-images",action="store_true")
    parser.add_argument("--reuse-samples",action="store_true")
    parser.add_argument("--build",type=Path,default=geometry.RESIDENT.parent/"distance")
    parser.add_argument("--out",type=Path,default=Path("docs/walk-distance.json"))
    args=parser.parse_args()
    jobs=[(f"d{d}",d,False) for d in args.distance]
    if args.outer:
        jobs.append(("d11w",11,True))
    result=dict(seed=42,gate_rate=1e-4,fixed_continuation=True,builds={})
    for name,d,outer in jobs:
        result["builds"][name]=run(args.build/name,d,outer=outer,audit=args.audit,
                                reuse_images=args.reuse_images,reuse_samples=args.reuse_samples)
        # Drop all template-specific objects between distance builds.
        channels.book.cache_clear()
        geometry.rows.cache_clear()
    args.out.write_text(json.dumps(result,indent=2)+"\n")


if __name__=="__main__":
    main()
