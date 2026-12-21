"""Compile template descriptors for the resident decoder.

Three rolling descriptors cover the previous, active and prefetched lap.
Joint pins at shared checks belong to the new lap. A box can also reach
the next lap from its final comparisons, so subsequent installation
supplies an address bias for the preceding tail.
"""
from dataclasses import asdict, dataclass
from functools import cache
import json
from pathlib import Path

from .walk_bus import opcode
from .walk_program import SLOTS
from .walk_port_rank import JOINS, layout
from .walk_stream_rtl import BUILD, ROOT

RESIDENT = BUILD.parent/"resident"


def code(name):
    if name is None:
        return 63
    return 23 if name=="PARK" else opcode(name)


@dataclass(frozen=True)
class Window:
    size: int
    incoming: int
    head: int
    tail: int
    physical_first: int
    physical_main: int
    box_first: int
    box_main: int

    def physical(self,i):
        return i + (self.physical_first if i<self.incoming else self.physical_main)

    def box(self,i,following):
        if i<self.head:
            return i+self.box_first
        if i<self.tail:
            return i+self.box_main
        return i-self.size+following.box_first


@cache
def rows(name,d=7):
    incoming,_,body = layout(d,name)
    return tuple(body) + ((incoming,) if name=="PARK" else ())


def positions(name,d=7):
    return [(t,x//2%(SLOTS*(d+1)),y//2) for t,row in enumerate(rows(name,d)) for x,y in row]


def sizes(root=RESIDENT):
    """Dimensions of a compiled image. Original d=7 images predate these fields."""
    return json.loads((root/"layout.json").read_text()).get("dimensions",
        dict(d=7,banks=4,period=56,lap=112,coord=6,y=5,time=12,id=20,pin=18,
             size=15,row=400,back=10,fan=48))


def _dimensions(physical,box,table):
    d=physical["d"]
    period=SLOTS*(d+1)
    # The physical compiler includes both outcomes at every S/DUMP choice.
    extent=physical.get("max_job_ids",956088)
    if physical.get("fan",48)>63 or physical.get("max_weight",4)>4:
        raise ValueError("physical page exceeds supported format")
    coord=max(6,(period-1).bit_length())
    y=max(5,max(y for name in JOINS for _,_,y in positions(name,d)).bit_length())
    if y>coord or physical.get("max_span",2)>2 or physical.get("max_x_span",2)>2:
        raise ValueError("coordinates or physical overlap outside supported range")
    if len(box["levels"]) not in (2,3):
        raise ValueError("expected two or three box scales")
    return dict(levels=1+len(box["levels"]),d=d,banks=(d+1)//2,period=period,lap=2*period,coord=coord,y=y,
        time=(35*2*period+d+6).bit_length(),id=max(20,extent.bit_length()),
        pin=(max(physical["pins"],box["pins"])-1).bit_length(),
        size=max(w.size for w in table.values()).bit_length(),
        row=max(len(row) for name in JOINS for row in rows(name,d)),
        back=physical.get("back_bits",10),fan=physical.get("fan",48))


def windows(root=RESIDENT):
    physical = json.loads((root/"physical"/"stats.json").read_text())
    box = json.loads((root/"boxes"/"stats.json").read_text())
    d=physical["d"]
    lap=2*SLOTS*(d+1)
    margin=box["margin"]
    if box.get("d",7)!=d or margin!={2:8,3:20}.get(len(box["levels"])):
        raise ValueError("unsupported seam width")
    result = {}
    for old,new in [(None,"INIT")]+[(a,b) for a in JOINS for b in JOINS[a]]:
        pair = f"{old} -> {new}"
        body = rows(new,d)
        size = sum(map(len,body))
        n = len(layout(d,new)[0])
        head = sum(map(len,body[:margin])) if old else 0
        tail = size if new=="PARK" else sum(map(len,body[:lap-margin]))
        join = box["spans"][pair] if old else None
        start = join["base"]+join["size"]-head if old else 0
        if old and join["size"]!=head+sum(map(len,rows(old,d)[lap-margin:])):
            raise ValueError("bad joint extent")
        main = box["spans"].get(new,dict(base=0,size=0))
        if main["size"]!=tail-head:
            raise ValueError("bad template extent")
        result[old,new]=Window(size,n,head,tail,physical["joins"].get(pair,0),
                               physical["interior"][new]-n,start,main["base"]-head)
    return result


def plan(names,root=RESIDENT):
    info=json.loads((root/"layout.json").read_text())
    dims=sizes(root)
    d=dims["d"]
    desc={(None if a=="None" else a,b):Window(**v)
          for k,v in info["descriptors"].items() for a,b in [k.split(" -> ")]}
    xy=[int(v,16) for v in (root/"xy.hex").read_text().split()]
    y=dims["y"]
    ws = [desc[a,b] for a,b in zip([None,*names],names)]
    for i,(w,name) in enumerate(zip(ws,names,strict=True)):
        following = ws[i+1] if i+1<len(ws) else None
        lengths=info["row_lengths"][name] if "row_lengths" in info else map(len,rows(name,d))
        u=0
        for t,length in enumerate(lengths):
            for _ in range(length):
                pin=w.physical(u)
                yield i,t,xy[pin]>>y,xy[pin]&((1<<y)-1),pin,w.box(u,following)
                u+=1
        if u!=w.size:
            raise ValueError("inconsistent stored row lengths")


def compact(root=RESIDENT):
    """Static xy image indexed by physical pin. No dependence on a shot or branch."""
    table=windows(root)
    physical=json.loads((root/"physical"/"stats.json").read_text())
    box=json.loads((root/"boxes"/"stats.json").read_text())
    dims=_dimensions(physical,box,table)
    d,ys=dims["d"],dims["y"]
    size=physical["pins"]
    xy=[None]*size
    for (_,name),w in table.items():
        for u,(_,x,y) in enumerate(positions(name,d)):
            a = w.physical(u)
            if not (0<=a<size and 0<=x<dims["period"] and 0<=y<1<<ys):
                raise ValueError("unrepresentable coordinate")
            if xy[a] not in (None,(x<<ys)|y):
                raise ValueError("inconsistent xy table")
            xy[a]=(x<<ys)|y
    if None in xy:
        raise ValueError("uninitialized xy address")
    (root/"xy.hex").write_text("".join(f"{v:0{(ys+dims['coord']+3)//4}x}\n" for v in xy))
    stats=dict(pins=size,bits=(dims["coord"]+ys)*size,dimensions=dims,
               row_lengths={name:list(map(len,rows(name,d))) for name in JOINS},descriptors={
        f"{old} -> {new}": asdict(v) for (old,new),v in table.items()})
    (root/"layout.json").write_text(json.dumps(stats,indent=2)+"\n")
    return stats


def templates(d=7):
    """Build all geometries without a job or syndrome input."""
    from .walk_stream_inputs import InputSlab
    from .walk_incidence import incidence
    for name in JOINS:
        pos,edges,_ = incidence(d,name)
        incoming,outgoing,body = layout(d,name)
        yield name,InputSlab(name,pos,edges,len(body),
            len(incoming if name=="PARK" else outgoing),(),0)


def previous_packet_rows(root):
    """Latest possible previous-lap contribution from each level.

    Test every pin in the base dictionaries. Every reachable packed page
    must equal its base page, as checked by walk_resident_shards.build.
    In a box answer the low 14 bits are the previous packet before lane
    rotation. In a physical answer only a shared anchor can own it.
    """
    import numpy as np
    from .walk_resident_shards import _tables

    info=json.loads((root/"layout.json").read_text())
    dims=sizes(root)
    levels=dims.get("levels",3)
    result={}
    for j in range(levels):
        image=_tables(root,j)
        if j==0:
            shift=3*dims["back"]
            pages=[]
            for entry in image["directory"]:
                start=entry>>6
                words=(image["word"][k]>>shift for k in image["slot"][start:start+(entry&63)])
                pages.append(any((w>>14) and (w&16383) for w in words))
            pages=np.asarray(pages)
        else:
            words=np.asarray(image["quartet"],dtype=np.uint64).reshape(-1,4)
            groups=((words&16383)!=0).any(axis=1)
            pages=groups[np.asarray(image["page"]).reshape(-1,16)].any(axis=1)
        previous=pages[image["pin"]]
        accounted=np.zeros(len(previous),dtype=bool)
        last={}
        for pair,desc in info["descriptors"].items():
            old,name=pair.split(" -> ")
            if old=="None":
                continue
            w=Window(**desc)
            start,n=(w.box_first,w.head) if j else (w.physical_first,w.incoming)
            accounted[start:start+n]=True
            hits=np.flatnonzero(previous[start:start+n])
            lengths=info["row_lengths"][name] if "row_lengths" in info else list(map(len,rows(name,dims["d"])))
            last[pair]=int(np.searchsorted(np.cumsum(lengths),hits[-1],side="right")) if len(hits) else -1
        bound=(2<<j)-1 if j else 0
        if np.any(previous & ~accounted) or max(last.values())>bound:
            raise ValueError(("late contribution to previous packet",j,last))
        result["physical" if not j else f"radius_{1<<j}"]=last
    return result


def build(root=RESIDENT,d=7,*,levels=2):
    from . import walk_resident_boxes,walk_resident_channels
    walk_resident_channels.build(root/"physical",d=d)
    walk_resident_boxes.build(root/"boxes",dict(templates(d)),d=d,levels=levels)
    return compact(root)


def constants(root=RESIDENT):
    table = json.loads((root/"layout.json").read_text())["descriptors"]
    dims=sizes(root)
    size,pin=dims["size"],dims["pin"]
    total=4*(size+pin)
    entries=[]
    for name,w in table.items():
        a,b=name.split(" -> ")
        key=64*code(None if a=="None" else a)+code(b)
        packed=0
        for key_name in ("size","incoming","head","tail","physical_first","physical_main",
                         "box_first","box_main"):
            width=size if key_name in ("size","incoming","head","tail") else pin
            packed=(packed<<width)|(w[key_name]% (1<<width))
        entries.append(f"            12'd{key}: fields={total}'h{packed:0{(total+3)//4}x};")
    return f"""module walk_resident_constants(
    input wire [5:0] prev,template_code,
    output logic allowed,
    output wire [{size-1}:0] size,incoming,head,tail,
    output wire [{pin-1}:0] physical_first,physical_main,box_first,box_main
);
    logic [{total-1}:0] fields;
    assign {{size,incoming,head,tail,physical_first,physical_main,box_first,box_main}}=fields;
    always @* begin
        allowed=1;
        case ({{prev,template_code}})
{chr(10).join(entries)}
            default: begin fields=0; allowed=0; end
        endcase
    end
endmodule
"""


def modules(root=RESIDENT):
    from . import walk_resident_shards
    return constants(root)+"\n"+walk_resident_shards.module(root)


if __name__=="__main__":
    print(json.dumps(build(),indent=2))
