"""Differential test and pressure measurement for the streaming RTL.

python -m php.walk_stream_check --synth > docs/walk-stream.json
"""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
import json
import subprocess
from typing import NamedTuple

from .walk_box_decoder import Boxes
from .walk_stream_rtl import BUILD, Config, build, synthesize
from .walk_stream_pressure import scan_costs, timing
from .walk_stream_rom import Geometry, emit_dense


class Edge(NamedTuple):
    detectors: tuple
    label: int


@dataclass
class Shot:
    pos: list
    edges: object
    hits: tuple
    physical: int = 0
    laps: tuple = ()
    channels: object = None


class Edges:
    """Replayable concatenation, retaining the order at every common port."""
    def __init__(self,slabs):
        self.slabs = slabs

    def __iter__(self):
        offset = 0
        for i,s in enumerate(self.slabs):
            ids = list(range(offset,offset+len(s.pos)))
            masks = {e.label:e.label<<(14*i) for e in s.edges}
            for e in s.edges:
                yield Edge(tuple(ids[u] for u in e.detectors),masks[e.label])
            offset += len(s.pos)-s.outgoing


def stitch(slabs):
    pos, hits, offset, t, label = [],set(),0,0,0
    for i,s in enumerate(slabs):
        if pos[offset:] != [(t+z,x,y) for z,x,y in s.pos[:len(pos)-offset]]:
            raise ValueError("position mismatch across a port")
        pos.extend((t+z,x,y) for z,x,y in s.pos[len(pos)-offset:])
        hits.symmetric_difference_update(offset+u for u in s.hits)
        label |= s.mask << (14*i)
        offset += len(s.pos)-s.outgoing
        t += s.rows
    return Shot(pos,Edges(slabs),tuple(sorted(hits)),label,tuple(s.name for s in slabs))


def by_time(pos,hits,b=1):
    rows = [[] for _ in range(1+pos[-1][0]//b)]
    for u in sorted(hits):
        rows[pos[u][0]//b].append(u)
    return rows


def reference(c,s):
    """Batch solver. Retain full packet identities at every cut."""
    current = by_time(s.pos,s.hits)
    want = dict(rows=current,levels=[])
    initial,remaining = 0,s.hits
    if c.channels:
        from .walk_stream_channels import select
        initial,remaining,groups = select(s.hits,s.channels,
            isolate=s.pos if c.isolate else None,period=c.period)
        costs = channel_costs(c,s,current)
        current = by_time(s.pos,remaining)
        keys = []
        for group in groups:
            v = group[-1]
            i = next(i for i,(g,_) in enumerate(s.channels[v]) if g==group)
            keys.append((s.pos[group[0]][0],(v<<8)+i))
        want["levels"].append(dict(ratio=1,rows=current,winners=sorted(keys),
                                   word=initial,cost=costs))
    scales = c.scales[int(c.channels):]
    dec = Boxes(s.pos,s.edges,period=c.period,trace=True)
    word,left,log = dec.decode(remaining,scales,prefer_count=c.prefer_count)
    want.update(word=initial^word,left=len(left))
    prev, cumulative = 1,0
    for j,t in enumerate(scales):
        b = t//2
        winners = log[j]["winners"] if j<len(log) else []
        value = log[j]["cumulative"] if j<len(log) else cumulative
        kept = []
        charges = {}
        near = defaultdict(list)
        for center in winners:
            for row_t in range(center[0]-t,center[0]+t):
                near[row_t].append(center)
        for row in current:
            for u in row:
                z,x,y = s.pos[u]
                # Direct geometric membership, independent of slot numbering.
                found = [(a,h,v) for a,h,v in near[z]
                         if a-t<=z<a+t and v-t<=y<v+t and (x-h+t)%c.period<2*t]
                if not found:
                    kept.append(u)
                else:
                    center, = found
                    charges[center] = min(z//b,charges.get(center,z//b))
        if len(charges)!=len(winners):
            raise AssertionError("winner without hit")
        keys = sorted((epoch,((z//b+1)<<(2*c.coord_bits))|((x//b)<<c.coord_bits)|(y//b+1))
                      for (z,x,y),epoch in charges.items())
        rows = by_time(s.pos,kept,b)
        want["levels"].append(dict(ratio=b//prev,rows=rows,winners=keys,
                word=value^cumulative,cost=scan_costs(s.pos,current,b,c.period,groups=len(rows))))
        current,prev,cumulative = rows,b,value
    return want


def channel_costs(c,s,rows):
    """One padding reply ends a short page. A final read is in flight."""
    return [sum(min(c.fan,len(s.channels[u])+2) if c.trim else c.fan for u in row)
            for row in rows]+[0]*(2*c.span)


def rows_image(out,c,s,*,coordinates=True):
    if len(s.pos)>1<<c.bits or s.pos[-1][0]+6>=1<<c.time_bits:
        raise ValueError("address or time overflow")
    if any(not (0<=x<c.period and 0<=y<=(1<<c.coord_bits)-4) for _,x,y in s.pos):
        raise ValueError("unsupported lab coordinate")
    if coordinates:
        with (out/"xy.hex").open("w") as f:
            f.writelines(f"{(x<<c.coord_bits)|y:x}\n" for _,x,y in s.pos)
    hits = set(s.hits)
    if len(hits)!=len(s.hits) or not all(0<=v<len(s.pos) for v in hits):
        raise ValueError("hits must be distinct XOR-normalized detector IDs")
    base = 0
    times = s.pos[-1][0]+1
    with (out/"rows.hex").open("w") as f:
        for t in range(times):
            end = base
            while end<len(s.pos) and s.pos[end][0]==t:
                end += 1
            if end-base>c.row:
                raise ValueError("row wider than interface")
            bits = sum(1<<(u-base) for u in range(base,end) if u in hits)
            f.write(f"{(base<<c.row)|bits:x}\n")
            base = end
    if base!=len(s.pos):
        raise ValueError("detectors not ordered in time")
    return times


def folded(label,width):
    # Each local box can straddle at most one lap boundary. Use three
    # alternating lanes in the long replay. The reference never folds.
    value = 0
    while label:
        value ^= label & ((1<<width)-1)
        label >>= width
    return value


def unfold(c,epoch,b,mask,laps):
    if not laps:
        return mask
    i = epoch*b//(2*c.period)
    value = 0
    for k in range(i-1,i+2):
        if 0<=k<len(laps):
            idx = 14*(k%3)
            value |= (mask>>idx & 16383) << (14*k)
            mask &= ~(16383<<idx)
    if mask:
        raise ValueError("packet outside live window")
    return value


def images(out,c,s,*,dense=False,reuse=False):
    """Dense on all inputs, or sparse simulation backing for a large ROM.

    The sparse file materializes *all* 64 offsets at *every* scale for
    each touched page, including invalid proposals and erased detectors.
    Missing pages are X and abort the bench on a read.
    """
    out.mkdir(parents=True,exist_ok=True)
    times = rows_image(out,c,s)
    if s.laps and (c.width!=42 or max(c.scales)>16):
        raise ValueError("need short neighborhoods and three packet slots")
    pages = list(range(len(s.pos))) if dense else sorted(s.hits) or [0]
    if dense:
        index = "".join(f"{v:x}\n" for v in pages)
    else:
        index = "".join(f"@{u:x} {i:x}\n" for i,u in enumerate(pages))
    (out/"page.hex").write_text(index)
    if c.channels:
        channel_image(out,c,s,pages)
    if not reuse:
        scales = c.scales[int(c.channels):]
        geometry = Geometry(s.pos,s.edges,c.period,scales)
        for level in range(len(scales)):
            j = level+int(c.channels)
            if dense:
                emit_dense(geometry,level,out/f"{j}.hex",width=c.width)
            else:
                with (out/f"{j}.hex").open("w") as f:
                    for u in pages:
                        for tag,label in geometry.page(level,u):
                            if not s.laps and label.bit_length()>c.width:
                                raise ValueError("packet truncated")
                            f.write(f"{(tag<<c.width)|folded(label,c.width):x}\n")
    return times,len(s.pos),len(pages)


def channel_image(out,c,s,pages):
    """All supported mechanisms at each supplied vertex, with no validity bits from the shot."""
    stride = 1<<(c.fan-1).bit_length()
    with (out/"channels.hex").open("w") as f:
        for u in pages:
            mechanisms = s.channels[u]
            if len(mechanisms)>c.fan:
                raise ValueError(("page overflow",u,len(mechanisms)))
            for i,(group,label) in enumerate(mechanisms):
                if (len(group)>c.degree or group[-1]!=u or
                        s.pos[u][0]-s.pos[group[0]][0]>c.span):
                    raise ValueError(("mechanism out of range",group))
                if label.bit_length()>c.width and not s.laps:
                    raise ValueError("short packet")
                value = (1<<c.physical_key) | (u<<8) | i
                for v in reversed(group[:-1]+(u,)*(c.degree-len(group))):
                    value = (value<<c.bits) | v
                f.write(f"{(value<<c.width)|folded(label,c.width):x}\n")
            f.write("0\n"*(stride-len(mechanisms)))


def simulate(out,period=1,*,stalls=False):
    args = ["vvp","sim",f"+interval={period}"] + (["+stalls"] if stalls else [])
    with (out/"trace.log").open("w") as f:
        proc = subprocess.run(args,cwd=out,stdout=f,stderr=subprocess.STDOUT,timeout=900)
    proc.check_returncode()
    return (out/"trace.log").read_text()


def parse(text,c,lap_names=()):
    levels = [dict(winners=[],commits=[],changes=[],rows=[[]],cost=[],peak=0,word=0)
              for _ in c.slots]
    actual = dict(accepted=[],levels=levels,output=[[]])
    for line in text.splitlines():
        op,*items = line.split()
        if op=="A":
            actual["accepted"].append(int(items[0]))
        elif op=="Z":
            actual["last"],actual["stalls"],actual["overflow"] = map(int,items)
        elif op=="O":
            end,v = map(int,items)
            if end:
                actual["output"].append([])
            else:
                actual["output"][-1].append(v)
        elif op in ("Q","C","F","W","R"):
            i = int(items[0])
            a = levels[i]
            if op=="Q":
                a["cost"].append(int(items[1]))
                a["peak"] = max(a["peak"],int(items[2]))
            elif op=="W":
                a["winners"].append((int(items[1]),int(items[2])))
            elif op=="R":
                a["reads"]=int(items[1])
            elif op=="C":
                tick,epoch = map(int,items[1:3])
                if epoch!=len(a["commits"]):
                    raise ValueError("nonsequential release")
                a["commits"].append(tick)
                change = unfold(c,epoch,max(1,c.scales[i]//2),int(items[3],16),lap_names)
                a["word"] ^= change
                if change:
                    a["changes"].append((tick,change))
            elif op=="F":
                end,v = map(int,items[1:])
                if end:
                    a["rows"].append([])
                else:
                    a["rows"][-1].append(v)
        elif "$finish" not in line:
            raise ValueError(line)
    for rows in [actual["output"],*(l["rows"] for l in levels)]:
        if rows.pop():
            raise ValueError("missing end marker")
        for r in rows:
            r.sort()
    return actual


def schedule(c,ref,period):
    return timing(ref["rows"],[(a["ratio"],a["rows"],a["cost"]) for a in ref["levels"]],
                  period=period,depth=c.depth,latency=c.latency,
                  channel_span=c.span if c.channels else None)


def verify(c,ref,actual,period,*,mapped=False,stalls=False):
    def match(name,a,b):
        if a!=b:
            if isinstance(a,list):
                diff=next(((k,v,w) for k,(v,w) in enumerate(zip(a,b)) if v!=w),None)
                raise ValueError((name,len(a),len(b),diff))
            raise ValueError((name,a,b))
    match("overflow",actual["overflow"],0)
    match("output",actual["output"],ref["levels"][-1]["rows"])
    model = schedule(c,ref,period) if not stalls else None
    if model:
        for field in ("accepted","last","stalls"):
            match(field,actual[field],model[field])
    for j,(a,b) in enumerate(zip(actual["levels"],ref["levels"],strict=True)):
        match(("packet",j),a["word"],b["word"])
        if model:
            match(("commits",j),a["commits"],model["commits"][j])
        if not mapped:
            match(("winners",j),sorted(a["winners"]),b["winners"])
            match(("scan",j),a["cost"],b["cost"])
            match(("survivors",j),a["rows"],b["rows"])
        reads = sum(b["cost"]) if j==0 and c.channels else 64*sum(
            map(len,ref["rows"] if not j else ref["levels"][j-1]["rows"]))
        match(("reads",j),a["reads"],reads)


def report(c,s,ref,actual,period):
    summary = dict(comparisons=len(ref["rows"]),detectors=len(s.pos),hits=len(s.hits),
                   period=period,depth=c.depth,latency=c.latency,last=actual["last"],
                   stalls=actual["stalls"],pending=ref["left"],
                   pending_hits=sum(map(len,actual["output"])),levels=[])
    for a,b,n in zip(actual["levels"],ref["levels"],c.slots,strict=True):
        summary["levels"].append(dict(slots=n,peak=a["peak"],winners=len(b["winners"]),
            reads=a["reads"],scan_clocks=sum(a["cost"]),forwarded=sum(map(len,a["rows"]))))
    if s.laps:
        summary["slabs"] = [dict(name=name,physical=(s.physical>>14*i)&16383,
                                decoded=(ref["word"]>>14*i)&16383)
                            for i,name in enumerate(s.laps)]
    else:
        summary.update(physical=s.physical,decoded=ref["word"])
    return summary


def run(out,c,s,*,period=64,dense=False,reuse=False,mapped=False,stalls=False):
    ref = reference(c,s)
    shape = images(out,c,s,dense=dense,reuse=reuse)
    build(out,c,*shape,mapped=mapped)
    actual = parse(simulate(out,period,stalls=stalls),c,s.laps)
    verify(c,ref,actual,period,mapped=mapped,stalls=stalls)
    return report(c,s,ref,actual,period)

def deadlines(c,s,actual,period,*,selector_tail=9):
    """Check both the release watermark and the actual correction at use.

    The bench offers rows one clock after the comparison edge. The
    controller has no pauses in these tests. For the last packet it
    continues clocking through the packet read even after PARK stops.
    For scaled open-loop runs these are proposed consumption times only.
    """
    if actual["stalls"] or c.scales not in ((0,2,4),(0,2,4,8)) or len(s.laps)!=36:
        raise ValueError("expected uninterrupted factory replay")
    margins={"selector":[],"packet":[]}
    def read(kind,i,cut,comparison,mask):
        when=comparison*period-1
        through=0
        for a,b in zip(actual["levels"],[max(1,t//2) for t in c.scales],strict=True):
            through=max(through,a["commits"][cut//b])
            for tick,word in a["changes"]:
                if tick>when and (word>>(14*i))&mask:
                    raise ValueError(("late correction",kind,i,tick,when))
        if through>when:
            raise ValueError(("missed release",kind,i,through,when))
        margins[kind].append(when-through)

    lap=2*c.period
    pitch=lap//7
    # Keep the 20-row storage margin as a conservative comparison.
    # A 16-row core aligned to four rows that includes row +16
    # starts at +4 or later. Even its padded graph misses the cut.
    # The compiled sign support check in previous_packet_rows confirms it.
    outer=c.scales[-1]==8
    reach,packet_step=(15,80) if outer else (8,49)
    conservative=[]
    last=35*lap+pitch//2-2
    for i,name in enumerate(s.laps[:-1]):
        if name=="T+Y":
            read("selector",i,lap*i+selector_tail+reach+1,lap*(i+1)-pitch-3,1024)
        base=lap*(i+1)
        read("packet",i,min(last,base+reach),base+packet_step,16383)
        if outer:
            cut=min(last,base+20)
            through=max(a["commits"][cut//b] for a,b in
                        zip(actual["levels"],(1,1,2,4),strict=True))
            conservative.append((base+80)*period-1-through)
    result={k:dict(count=len(v),min_spare_clocks=min(v)) for k,v in margins.items()}
    if outer:
        result["packet"].update(step=packet_step,through_offset=reach,
            through_20=dict(at_step_80=min(conservative),at_step_96=min(conservative)+16*period,
                            missed_laps_at_80=[i+1 for i,v in enumerate(conservative) if v<0]))
    return result


def score(c,s,ref,actual,period,*,mapped=False):
    verify(c,ref,actual,period,mapped=mapped)
    data=report(c,s,ref,actual,period)
    if mapped:
        # These internal nodes may be optimized away by ABC.
        for row,level in zip(data["levels"],ref["levels"],strict=True):
            row.pop("peak")
            row.pop("scan_clocks")
            row["forwarded"]=sum(map(len,level["rows"]))
    if s.laps:
        from .walk_stream_signature import signature
        data["mode"]="count" if c.prefer_count else "containment"
        if not data["pending_hits"]:
            data["signature"]=signature(s.laps,s.physical^ref["word"])
        if c.channels:
            from .walk_stream_channels import select
            data["trim"]=c.trim
            groups=select(s.hits,s.channels,isolate=s.pos if c.isolate else None,period=c.period)[2]
            data["arity"]=dict(sorted(Counter(map(len,groups)).items()))
            if not actual["stalls"]:
                data["deadlines"]=deadlines(c,s,actual,period)
            data["modeled_stalls"]={p:schedule(c,ref,p)["stalls"]
                                    for p in (32,48,64,80,96,128,160,192,240,256)}
    return data


def factory_config(case):
    return Config(slots=(20,8,4) if case=="low" else (56,16,8),scales=(0,2,4),
                  width=42,bits=20,latency=3,prefer_count=True,fan=48)


def check_cuts(slabs):
    """Verify the incidence bounds used by the d=7 packet receiver."""
    from .walk_stream_channels import book
    t=next(s for s in slabs if s.name=="T+Y")
    graph=max(t.pos[u][0] for e in t.edges if e.label&1024 for u in e.detectors)
    physical=book(7,t.name)
    anchors=max(t.pos[v][0] for v in range(len(physical))
                if any(label&1024 for _,label in physical[v]))
    if (graph,anchors)!=(9,9) or any(s.pos[-1][0]>s.rows for s in slabs):
        raise ValueError("revisit the selector and packet cutoffs")


def scenarios(case,slabs):
    from .walk_stream_channels import pages
    for j,name in enumerate(("narrow","head"),1):
        slab=slabs[j]
        c=Config(slots=(24,16) if case=="low" else (56,32),latency=3,prefer_count=True)
        yield case+"_"+name,c,Shot(slab.pos,slab.edges,slab.hits,slab.mask),64
    s=stitch(slabs)
    if case=="low":
        c=Config(width=42,bits=20,latency=3)
        yield "job",c,s,64
        yield "priority",replace(c,prefer_count=True),s,64
    s=replace(s,channels=pages(7,slabs))
    c=factory_config(case)
    period=64 if case=="low" else 128
    yield "chan_"+case,replace(c,trim=False),s,period
    yield "trim_"+case,c,s,period
    yield "strict_"+case,replace(c,prefer_count=False,
                                 slots=c.slots if case=="low" else (56,16,16)),s,period


def dictionary_image(c,s,name):
    from .walk_stream_rom import emit_dictionary
    root=BUILD/"dense"/name
    root.mkdir(parents=True,exist_ok=True)
    geometry=Geometry(s.pos,s.edges,c.period,c.scales)
    for j in range(len(c.scales)):
        path=root/f"{j}.hex"
        emit_dense(geometry,j,path,width=c.width)
        emit_dictionary(path,BUILD/"dictionary"/name/str(j),width=c.width)


def replay(case,slabs,*,synth=False):
    results={}
    for name,c,s,p in scenarios(case,slabs):
        out=BUILD/name
        dictionary=None
        if not s.laps:
            lap=name.split("_")[1]
            if case=="low":
                dictionary_image(c,s,lap)
            dictionary=BUILD/"dictionary"/lap
        ref=reference(c,s)
        shape=images(out,c,s,dense=bool(dictionary),reuse=bool(dictionary))
        build(out,c,*shape,dictionary=dictionary)
        actual=parse(simulate(out,p),c,s.laps)
        results[name]=score(c,s,ref,actual,p)
        if synth and name.startswith("trim_"):
            results[name]["engine"]=synthesize(BUILD/("map_"+name),c)
        if synth and name=="low_narrow":
            direct=BUILD/"direct"
            base=Config()
            stats=synthesize(direct,base)
            build(direct,base,*images(direct,base,s),mapped=True)
            data=score(base,s,reference(base,s),parse(simulate(direct),base),1,mapped=True)
            results["mapped_narrow"]=dict(engine=stats,**data)
    return results


def main():
    from .walk_stream_inputs import fixed_continuation
    from .walk_stream_channels import inventory
    from .walk_stream_feedback import live
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synth",action="store_true")
    parser.add_argument("--live-only",action="store_true")
    args=parser.parse_args()
    data=dict(d=7,seed=42,gate_probabilities=dict(low=1e-4,high=1e-3))
    for case,p in data["gate_probabilities"].items():
        slabs=list(fixed_continuation(7,p,42))
        if case=="low":
            check_cuts(slabs)
            data["live"]=live(BUILD/"live",factory_config(case),slabs)
        if args.live_only:
            break
        data.update(replay(case,slabs,synth=args.synth))
        del slabs
    if not args.live_only:
        data["physical_inventory"]=inventory(7)
    print(json.dumps(data,indent=2))


if __name__=="__main__":
    main()
