"""Complete geometry for two or three rolling box levels and every legal join.

The ROMs store one instance of each interior and each legal transition.
Time is aligned to an even number of rows at every lap boundary. The
largest default box is eight rows wide and has no halo. Reserve eight rows *on
both sides* of each cut for the transition image. In particular a pin
at row 6 can query a box containing the shared port at row 0. Neither
adjacent interior needs to see the other template's edges.
PARK is terminal, so its remaining rows after the join, including the
scoring probe, belong to its own interior. At d=7 this interior is empty.
Optionally add radius 8, requiring alignment to four bins in time and x.
Its 16-row core has one graph-only row of padding on either side. Round
up to 20 rows for each side of a join, keeping cell boundaries aligned.

The compact address order is all interiors in JOINS order, then all
joins in nested JOINS order. Within an image use chronological detector
order. The 42 label bits are previous/current/next in ascending order
relative to the pin's lap. A shared pin belongs to the new lap. The
wrapper rotates this word into the three physical packet slots.

At d>7, use the C++17 compiler if available to build the same pages in
binary. Set native=False to exercise the Python forest and text packer.
"""
from bisect import bisect_left
from contextlib import ExitStack
import json
from pathlib import Path
from shutil import which
import subprocess
from tempfile import TemporaryDirectory

from .walk_port_rank import JOINS
from .walk_program import SLOTS
from .walk_stream_check import Edge, stitch
from .walk_stream_rom import Geometry, emit_dense, emit_dictionary


RTL = Path(__file__).resolve().parents[1] / "rtl" / "walk_resident_boxes.sv"
MARGIN = 8
MASK = (1 << 28) - 1


def _segments(templates, d, margin):
    rows = 2*SLOTS*(d+1)
    for name in JOINS:
        s = templates[name]
        if s.rows != (d if name == "PARK" else rows):
            raise ValueError(f"unrecognized duration for {name}")
        start = 0 if name == "INIT" else margin
        stop = d+1 if name == "PARK" else rows-margin
        if stop > start:
            yield name, s.pos, s.edges, start, stop
    for name, choices in JOINS.items():
        for following in choices:
            pair = stitch([templates[name], templates[following]])
            # Retain an additional full box on both sides. Dropping an
            # endpoint means dropping the whole column, never adding a free
            # end. The retained ID order keeps local tree and tag ties.
            lo = bisect_left(pair.pos, (rows-2*margin,))
            hi = bisect_left(pair.pos, (rows+2*margin,))
            edges = (Edge(tuple(v-lo for v in col.detectors), col.label)
                     for col in pair.edges if all(lo <= v < hi for v in col.detectors))
            yield f"{name} -> {following}", pair.pos[lo:hi], edges, rows-margin, rows+margin


def _append(dense, out, start, cut, stop):
    """Shift the two source labels into adjacent lanes of the stored word."""
    with dense.open() as f:
        for _ in range(64*start):
            next(f)
        for n, shift in ((cut-start, 14), (stop-cut, 0)):
            for _ in range(n):
                page = []
                for _ in range(64):
                    w = int(next(f), 16)
                    page.append(f"{((w >> 28) << 42) | ((w & MASK) << shift):015x}\n")
                out.writelines(page)


def _pack_binary(dense, root, count):
    """Same first-seen page and quartet order as emit_dictionary, using byte keys."""
    import numpy as np
    pins, pages, quartets = [], {}, {}
    indices = []
    with dense.open("rb") as f:
        for page in iter(lambda:f.read(512),b""):
            if len(page)!=512:
                raise ValueError("short dense page")
            if page not in pages:
                pages[page] = len(pages)
                for i in range(0,512,32):
                    group = page[i:i+32]
                    indices.append(quartets.setdefault(group,len(quartets)))
            pins.append(pages[page])
    if len(pins)!=count:
        raise ValueError("missing dense pages")
    root.mkdir(parents=True,exist_ok=True)
    p, q = max(1,(len(pages)-1).bit_length()), max(1,(len(quartets)-1).bit_length())
    words = np.frombuffer(b"".join(quartets),dtype=np.uint64)
    stored = 0
    for name, values, bits in (("pin",pins,p),("page",indices,q),("quartet",words,58)):
        stored += len(values)*bits
        digits = (bits+3)//4
        with (root/f"{name}.hex").open("w") as f:
            f.writelines(f"{v:0{digits}x}\n" for v in values)

    # Read the three actual ROM files back. Compare every expanded word
    # against the original binary stream in bounded-size batches.
    def load(name):
        with (root/f"{name}.hex").open() as f:
            return np.fromiter((int(s,16) for s in f),dtype=np.uint64)
    pin = load("pin")
    page = load("page").reshape(-1,16)
    quartet = load("quartet").reshape(-1,4)
    with dense.open("rb") as f:
        for i in range(0,count,4096):
            expanded = quartet[page[pin[i:i+4096]]].ravel()
            original = np.fromfile(f,dtype=np.uint64,count=min(count-i,4096)*64)
            if not np.array_equal(original, expanded):
                raise ValueError(f"dictionary mismatch near pin {i}")
    stats = dict(pins=count,pages=len(pages),quartets=len(quartets),width=42,
                 page_bits=p,quartet_bits=q,stored_bits=stored,
                 dense_bits=count*64*58,verified_words=count*64)
    (root/"stats.json").write_text(json.dumps(stats,indent=2)+"\n")
    return stats


def _native(tmp, paths, period, segments):
    src = Path(__file__).with_suffix(".cpp")
    subprocess.run([which("c++") or "c++","-std=c++17","-Wall","-O3",src,
                    "-o",tmp/"compile"],check=True)
    with (tmp/"input").open("w") as f:
        for pos,edges,start,cut,stop in segments:
            print(len(pos),period,start,cut,stop,file=f)
            for t,x,y in pos:
                if t < 0 or not 0 <= x < period or y < 0:
                    raise ValueError("expected nonnegative coordinates on the tape")
                print(t,x,y,file=f)
            for e in edges:
                ends = tuple(e.detectors)
                if len(ends)==0:
                    continue
                if len(ends)>2 or not 0<=e.label<1<<28 or not all(0<=u<len(pos) for u in ends):
                    raise ValueError("invalid signed edge")
                print(ends[0],ends[1] if len(ends)==2 else -1,e.label,file=f)
            print(-1,file=f)
        print(0,file=f)
    with (tmp/"input").open() as f:
        subprocess.run([tmp/"compile",*paths],stdin=f,check=True)


def build(root, templates, d=7, *, native=None, levels=2):
    """Emit resident ROMs from all 11 templates. Only geometry affects the result.

    native=True forces the C++17 path, native=False the Python reference.
    Both have the same layout, including first-appearance dictionary order.
    """
    if d < 3 or not d%2:
        raise ValueError("expected an odd code distance >=3")
    period = SLOTS*(d+1)
    rows = 2*period
    if levels not in (2,3):
        raise ValueError("expected two or three box levels")
    if levels==3 and (period%4 or period<32):
        raise ValueError("radius 8 needs at least 32 columns aligned to four bins")
    scales = (2,4,8)[:levels]
    margin = MARGIN if levels==2 else 20
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    count = 0
    spans = {}

    def segments():
        nonlocal count
        for name, pos, edges, first, last in _segments(templates,d,margin):
            start = bisect_left(pos, (first,))
            stop = bisect_left(pos, (last,))
            cut = min(stop, bisect_left(pos, (rows,)))
            if not start <= cut <= stop or start == stop:
                raise ValueError("invalid segment")
            spans[name] = dict(base=count, size=stop-start)
            count += stop-start
            yield pos,edges,start,cut,stop

    if native is None:
        native = d>7 and which("c++") is not None
    with TemporaryDirectory(dir=root) as tmp:
        tmp = Path(tmp)
        if native:
            paths = [tmp/f"all{i}.bin" for i in range(1,levels+1)]
            _native(tmp,paths,period,segments())
            levels = [_pack_binary(path,root/str(i),count) for i,path in enumerate(paths,1)]
        else:
            dense = tmp/"segment.hex"
            paths = [tmp/f"all{i}.hex" for i in range(1,levels+1)]
            with ExitStack() as stack:
                files = [stack.enter_context(path.open("w")) for path in paths]
                for pos, edges, start, cut, stop in segments():
                    geometry = Geometry(pos, edges, period, scales)
                    for j, dest in enumerate(files):
                        emit_dense(geometry, j, dense, width=28)
                        _append(dense, dest, start, cut, stop)
            levels = [emit_dictionary(path, root/str(i), width=42)
                      for i,path in enumerate(paths, 1)]
    if any(level["pins"] != count for level in levels):
        raise ValueError("inconsistent geometry addresses")
    stats = dict(d=d, margin=margin, pins=count, pin_bits=(count-1).bit_length(),
                 spans=spans, levels=levels,
                 stored_bits=sum(level["stored_bits"] for level in levels),
                 dense_bits=sum(level["dense_bits"] for level in levels),
                 latency=3)
    (root/"stats.json").write_text(json.dumps(stats,indent=2)+"\n")
    return stats


def module(root):
    """SV source for all levels with the individual ROM paths installed."""
    root = Path(root).resolve()
    layout = json.loads((root/"stats.json").read_text())
    pin = layout.get("pin_bits",18)
    levels = layout["levels"]
    blocks = [RTL.read_text()]
    for i, stats in enumerate(levels, 1):
        path = root/str(i)
        blocks.append(f"""module walk_resident_box{i}(
    input wire clk, en,
    input wire [{pin-1}:0] pin,
    input wire [5:0] offset,
    input wire [1:0] lane,
    output wire [57:0] data,
    output wire valid
);
    walk_resident_boxes #(
        .PIN({pin}), .NPIN({stats["pins"]}), .NPAGE({stats["pages"]}), .NQUARTET({stats["quartets"]}),
        .P({stats["page_bits"]}), .Q({stats["quartet_bits"]}),
        .PIN_FILE("{path/'pin.hex'}"), .PAGE_FILE("{path/'page.hex'}"),
        .QUARTET_FILE("{path/'quartet.hex'}")
    ) rom(.*);
endmodule
""")
    return "\n".join(blocks)

