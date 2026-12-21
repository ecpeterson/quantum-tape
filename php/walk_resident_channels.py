"""Physical fault dictionary for all acceptance paths of a 35-lap factory.

Build the four ROM banks with python -m php.walk_resident_channels ROOT --distance 9.
All records are indexed by static geometry and local mechanism order.
"""

import argparse
import json
from pathlib import Path

import numpy as np

from .walk_port_rank import JOINS, layout
from .walk_program import SLOTS
from . import walk_stream_channels as channels


RTL = Path(__file__).resolve().parents[1]/"rtl"/"walk_resident_channels.sv"


def _profile(d,table,rows):
    """Measure endpoint separations on all intact mechanisms, before deduplication.

    Each side of a join uses exactly its own original endpoint coordinates.
    A shared row merges two lists of proposals, never the proposals themselves.
    Use chunks so the temporary gather is bounded even for a large template.
    """
    period = SLOTS*(d+1)
    pos = np.array([(t,(x//2)%period,y//2)
                    for t,row in enumerate(rows) for x,y in row],dtype=np.int32)
    entries = np.frombuffer(table.data,dtype="<u2").reshape(-1,4)
    boundaries = np.asarray(table.offsets,dtype=np.int64)//table.entry.size
    span = np.zeros(3,dtype=np.int32)
    weight = 0
    for i in range(0,len(table),8192):
        stop = min(i+8192,len(table))
        back = entries[boundaries[i]:boundaries[stop],:3]
        if not len(back):
            continue
        v = np.repeat(np.arange(i,stop,dtype=np.int32),np.diff(boundaries[i:stop+1]))
        if (v[:,None]<back).any():
            raise ValueError("physical record reaches before its template")
        weight = max(weight,1+int(np.count_nonzero(back,axis=1).max()))
        # Zero offsets duplicate the anchor for groups smaller than four.
        coords = [pos[v]]+[pos[v-x] for x in back.T]
        for j,a in enumerate(coords):
            for b in coords[:j]:
                delta = np.abs(a-b)
                delta[:,1] = np.minimum(delta[:,1],period-delta[:,1])
                span = np.maximum(span,delta.max(axis=0))
    return dict(max_span=int(span[0]),max_x_span=int(span[1]),
                max_y_span=int(span[2]),max_weight=weight)


def _pages(interior, joins, d=7, profiles=None):
    """Emit compact pin order. Preserve old-before-new on exact ties."""
    ports = {}
    pin = 0
    for name in JOINS:
        incoming, outgoing, rows = layout(d,name)
        table = channels.book(d,name)
        terminal = len(incoming) if name=="PARK" else 0
        end = len(table)-len(outgoing)
        if end!=sum(map(len,rows))+terminal:
            raise ValueError(("inconsistent physical template",name))
        if profiles is not None:
            profiles[name] = dict(size=end,**_profile(d,table,[
                *rows,incoming if name=="PARK" else outgoing]))
        interior[name] = pin
        ports[name] = incoming,outgoing
        for v in range(len(incoming),end):
            i,j = table.offsets[v],table.offsets[v+1]
            yield bytes(table.data[i:j])
            pin += 1

    for before, afters in JOINS.items():
        old = channels.book(d,before)
        outgoing = ports[before][1]
        base = len(old)-len(outgoing)
        for after in afters:
            if outgoing!=ports[after][0]:
                raise ValueError(("inconsistent shared port",before,after))
            joins[f"{before} -> {after}"] = pin
            new = channels.book(d,after)
            for v in range(len(outgoing)):
                records = [(hits,label|16384) for hits,label in old[base+v]]
                records.extend((tuple(base+w for w in hits),label) for hits,label in new[v])
                records.sort(key=lambda item: (-len(item[0]),item[0]))
                merged = bytearray()
                for hits,label in records:
                    deltas = [base+v-u for u in hits[:-1]]
                    deltas.extend([0]*(3-len(deltas)))
                    merged.extend(channels.Book.entry.pack(*deltas,label))
                yield bytes(merged)
                pin += 1


def _width(n):
    return max(1,(n-1).bit_length())


def _emit(root,pages,d=7):
    """Intern identical ordered pages, then individual records."""
    page_ids, word_ids = {}, {}
    pins, directory, slots = [], [], []
    records = max_page = max_back = 0
    for blob in pages:
        count = len(blob)//channels.Book.entry.size
        if count>48:
            raise ValueError("channel page exceeds maximum fan-in")
        records += count
        max_page = max(max_page,count)
        if blob not in page_ids:
            page_ids[blob] = len(page_ids)
            directory.append((len(slots)<<6)|count)
            for x,y,z,label in channels.Book.entry.iter_unpack(blob):
                max_back = max(max_back,x,y,z)
                if (d==7 and max_back>=1024) or label>=32768:
                    raise ValueError("relative channel word overflow")
                word = (x,y,z,label)
                slots.append(word_ids.setdefault(word,len(word_ids)))
        pins.append(page_ids[blob])
    if not slots or (d==7 and len(pins)>1<<18):
        raise ValueError("empty program or too many pins")

    # Keep the original interface for distance seven, including its small fixtures.
    back = max(10,max_back.bit_length())
    packed = [(label<<(3*back))|(z<<(2*back))|(y<<back)|x for x,y,z,label in word_ids]
    p,s,w = _width(len(directory)),_width(len(slots)),_width(len(word_ids))
    # A final empty page has no first slot. Keep its unused base in range.
    if directory[-1]&63==0:
        directory[-1] = 0
    banks = {"pin":(pins,p), "directory":(directory,s+6), "slot":(slots,w),
             "word":(packed,3*back+15)}
    root = Path(root)
    root.mkdir(parents=True,exist_ok=True)
    bits = {}
    for name,(data,width) in banks.items():
        bits[name] = len(data)*width
        with (root/f"{name}.hex").open("w") as f:
            digits = (width+3)//4
            f.writelines(f"{v:0{digits}x}\n" for v in data)
    return dict(d=d,pins=len(pins),pages=len(directory),slots=len(slots),
                words=len(word_ids),records=records,max_page=max_page,max_back=max_back,
                pin_bits=max(18,_width(len(pins))),back_bits=back,word_bits=3*back+15,fan=48,
                bits=bits,stored_bits=sum(bits.values()),latency=4)


def _max_job_ids(profiles):
    """Largest stitched detector extent at the end of 35 laps and PARK."""
    # The first lap contributes its entire extent. Thereafter edges in
    # JOINS identify the end port with the next lap's first row. Each
    # profile includes its incoming port and excludes its outgoing one.
    initial = "INIT" if "INIT" in JOINS else next(iter(JOINS))
    counts = {initial:profiles[initial]["size"]}
    for _ in range(35):
        following = {}
        for name,total in counts.items():
            for target in JOINS[name]:
                following[target] = max(following.get(target,0),
                                        total+profiles[target]["size"])
        if not following:
            break
        counts = following
    return counts["PARK"] if "PARK" in JOINS else max(counts.values())


def build(root,d=7):
    """Return an image and its address map. A joint pin belongs to the new lap."""
    interior, joins, profiles = {}, {}, {}
    stats = _emit(root,_pages(interior,joins,d,profiles),d)
    ids = _max_job_ids(profiles)
    # The directory also stores the exclusive end, including at exact
    # powers of two, so its ID fields must be able to represent ids itself.
    stats.update(interior=interior,joins=joins,max_job_ids=ids,id_bits=max(20,ids.bit_length()))
    for key in ("max_span","max_x_span","max_y_span","max_weight"):
        stats[key] = max(v[key] for v in profiles.values())
    (Path(root)/"stats.json").write_text(json.dumps(stats,indent=2)+"\n")
    return stats


def module(root):
    """Standalone wrapper with absolute ROM initialization filenames."""
    root = Path(root).resolve()
    stats = json.loads((root/"stats.json").read_text())
    args = [f".{k.upper()}({stats[k]})" for k in ("pins","pages","slots","words")]
    pin,id_bits,back = (stats.get(k+"_bits",v) for k,v in (("pin",18),("id",20),("back",10)))
    args.extend((f".PIN({pin})",f".ID({id_bits})",f".BACK({back})"))
    for name in ("pin","directory","slot","word"):
        path = str(root/f"{name}.hex")
        args.append(f".{name.upper()}_FILE({json.dumps(path)})")
    params = ",\n        ".join(args)
    return RTL.read_text()+f"""
module walk_resident_physical(
    input wire clk,en,
    input wire [{pin-1}:0] pin,
    input wire [{id_bits-1}:0] id,
    input wire [5:0] offset,
    input wire [1:0] lane,
    output wire [{50+4*id_bits}:0] data,
    output wire valid
);
    walk_resident_channels #(
        {params}
    ) decoder(.*);
endmodule
"""


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--distance",type=int,default=7)
    args = parser.parse_args()
    print(json.dumps(build(args.root,args.distance),indent=2))
