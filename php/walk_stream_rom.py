"""Geometry-only box decoder program, addressed by level and detector.

One page describes all 64 proposals covering an original detector. Map
construction uses only the signed incidence graph and never sees a shot.
"""
from array import array
from collections import defaultdict
from itertools import product
import json
from pathlib import Path

from .walk_stream_forest import StreamForest


class Geometry:
    """Compile path labels and per-proposal parity tags on demand.

    Offset bits [5:4], [3:2], [1:0] select t, x and y respectively.
    Subtract one from each field to obtain the center relative to the
    containing cell, in units of its side b. Tags are local to a *center*.
    Tag zero absorbs any parity. Every nonzero tag must occur evenly.
    """
    def __init__(self, pos, edges, period, scales):
        self.pos = pos
        self.period = period
        self.scales = tuple(scales)
        if not self.scales:
            raise ValueError("need at least one box scale")
        old = 1
        for t in self.scales:
            b = t//2
            if t<2 or t%2 or b%old or (period and (period%b or period<4*t)):
                raise ValueError("need nested widths and aligned circumference")
            old = b
        self.forest = StreamForest(pos,edges,period)

    def _lift(self, level, u):
        """Transport one unit hit through every tentative cell forest."""
        if not 0<=level<len(self.scales) or not 0<=u<len(self.pos):
            raise IndexError("unknown level or detector")
        t,x,y = self.pos[u]
        label = 0
        for i in range(level+1):
            b = self.scales[i]//2
            low = t//b*b, x//b*b, y//b*b
            u, path, _ = self.forest.maps(low,b,b//4)[u]
            label ^= path
        return b,low,u,label

    def _route(self, b, low, u, label, dt, dx, dy):
        # Field 0..3 gives center offset -1..2, hence offset -3..0
        # for its low corner. StreamForest normalizes the horizontal seam.
        t,x,y = low
        corner = t+(dt-3)*b, x+(dx-3)*b, y+(dy-3)*b
        paths = self.forest.maps(corner,4*b,b//4)
        root, path, free = paths[u]
        label ^= path
        if free is not None:
            # Every transported odd root pays the same free path. All
            # duplicate uses cancel by XOR, even across different cells.
            return 0, label ^ free
        # Dense rank among all core detector IDs. Absolute IDs may span
        # multiple laps and need not fit the hardware tag width.
        tag = 1+sum(v<root for v in paths)
        if tag>65535:
            raise OverflowError("component tag exceeds 16 bits")
        return tag, label

    def word(self, level, u, offset):
        """Return (parity tag, cumulative packet label) for one offset."""
        if not 0<=offset<64:
            raise IndexError("offset outside page")
        return self._route(*self._lift(level,u),offset>>4,(offset>>2)&3,offset&3)

    def page(self, level, u):
        """All words in offset order, sharing the same tentative lift."""
        b,low,v,label = self._lift(level,u)
        return [self._route(b,low,v,label,*d) for d in product(range(4),repeat=3)]


def emit_dense(geometry, level, path, width=14):
    """Write every detector's page in detector order, with tag above label.

    Transpose the queries to visit each nonempty proposal exactly once.
    Group by center time to avoid materializing 64 references per cell for
    the whole experiment. The packed ROM below is a host-side build buffer.
    """
    if width < 1 or not 0<=level<len(geometry.scales):
        raise ValueError("invalid word width or level")
    b = geometry.scales[level]//2
    period = geometry.period
    rows = defaultdict(lambda: defaultdict(list))
    for u in range(len(geometry.pos)):
        _, (t,x,y), v, label = geometry._lift(level,u)
        rows[t][x%period if period else x,y].append((64*u,v,label))

    n = 64*len(geometry.pos)
    words = (array("I" if width<=16 else "Q",[0])*n if width<=48 else [0]*n)
    times = sorted({t+dt*b for t in rows for dt in range(-1,3)})
    count = 0
    for z in times:
        proposals = defaultdict(list)
        for dt in range(4):
            t = z-(dt-1)*b
            if t not in rows:
                continue
            for (x,y), pins in rows[t].items():
                for dx in range(4):
                    cx = x+(dx-1)*b
                    if period:
                        cx %= period
                    for dy in range(4):
                        cy = y+(dy-1)*b
                        proposals[cx,cy].append((16*dt+4*dx+dy,pins))
        for (cx,cy), cells in proposals.items():
            low = z-2*b, cx-2*b, cy-2*b
            routes = geometry.forest.maps(low,4*b,b//4)
            ranks = {v:k for k,v in enumerate(sorted(routes),1)}
            for offset, pins in cells:
                for base,v,label in pins:
                    root, lift, free = routes[v]
                    tag = ranks[root] if free is None else 0
                    mask = label ^ lift ^ (free or 0)
                    if tag>65535 or not 0<=mask<1<<width:
                        raise OverflowError("word would truncate a tag or label")
                    words[base+offset] = (tag<<width) | mask
                    count += 1
    if count!=n:
        raise ValueError("incomplete geometry program")
    path = Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    digits = (width+16+3)//4
    with path.open("w") as f:
        for i in range(0,n,4096):
            f.write("".join(f"{word:0{digits}x}\n" for word in words[i:i+4096]))


def verify_dictionary(dense_path, out_dir):
    """Check all addresses against the dense program, reading back the files."""
    root = Path(out_dir)
    pins, pages, quartets = ([int(s,16) for s in (root/f"{bank}.hex").read_text().split()]
                             for bank in ("pin","page","quartet"))
    count = 0
    with Path(dense_path).open() as f:
        for addr,line in enumerate(f):
            p = pins[addr>>6]
            q = pages[16*p + ((addr>>2)&15)]
            if quartets[4*q + (addr&3)]!=int(line,16):
                raise ValueError(f"dictionary mismatch at {addr}")
            count += 1
    if count!=len(pins)*64:
        raise ValueError("incomplete dictionary")
    return count


def emit_dictionary(dense_path, out_dir, width=14):
    """Pack one complete 64-word-per-detector image into three ROM banks."""
    pins, pages, quartets = [], [], []
    page_ids, quartet_ids = {}, {}
    with Path(dense_path).open() as f:
        words = []
        for line in f:
            word = int(line,16)
            if not 0<=word<1<<(width+16):
                raise ValueError("word would truncate")
            words.append(word)
            if len(words)!=64:
                continue
            page = tuple(words)
            words.clear()
            if page not in page_ids:
                page_ids[page] = len(page_ids)
                for i in range(0,64,4):
                    quartet = page[i:i+4]
                    if quartet not in quartet_ids:
                        quartet_ids[quartet] = len(quartet_ids)
                        quartets.extend(quartet)
                    pages.append(quartet_ids[quartet])
            pins.append(page_ids[page])
    if words or not pins:
        raise ValueError("need a nonempty image of complete pages")

    pbits = max(1,(len(page_ids)-1).bit_length())
    qbits = max(1,(len(quartet_ids)-1).bit_length())
    root = Path(out_dir)
    root.mkdir(parents=True,exist_ok=True)
    stored = 0
    for name,items,bits in (("pin",pins,pbits),("page",pages,qbits),
                            ("quartet",quartets,width+16)):
        stored += len(items)*bits
        digits = (bits+3)//4
        with (root/f"{name}.hex").open("w") as f:
            f.writelines(f"{item:0{digits}x}\n" for item in items)
    verified = verify_dictionary(dense_path,root)
    stats = dict(pins=len(pins),pages=len(page_ids),quartets=len(quartet_ids),
                 width=width,page_bits=pbits,quartet_bits=qbits,stored_bits=stored,
                 dense_bits=len(pins)*64*(width+16),verified_words=verified)
    (root/"stats.json").write_text(json.dumps(stats,indent=2)+"\n")
    return stats


def bench_banks(level, stats, folder):
    """Connect a dictionary to the level's request and response bus slices.

    The surrounding bench defines D (ID bits), W (packet bits), clk, rst,
    rom_en, rom_addr and the wire rom_data. The read latency is three.
    """
    j = level
    p, q = stats["page_bits"], stats["quartet_bits"]
    banks = (("pin","D",p,stats["pins"]),
             ("page",p+4,q,16*stats["pages"]),
             ("quartet",q+2,"W+16",4*stats["quartets"]))
    lines = [f"    wire rom_valid{j};"]
    ports = []
    for bank,abits,bits,depth in banks:
        k = f"{bank}{j}"
        path = Path(folder)/f"{bank}.hex"
        lines.append(f"""    wire {k}_en;
    wire [{abits}-1:0] {k}_addr;
    reg [{bits}-1:0] {k}_data, {k}_rom [0:{depth-1}];
    initial $readmemh("{path}",{k}_rom);
    always @(posedge clk) if ({k}_en) begin
        if ((^{k}_addr)===1'bx || {k}_addr>={depth})
            $fatal(1,"invalid {bank} address at level {j}");
        {k}_data <= {k}_rom[{k}_addr];
    end""")
        ports.extend(f".{bank}_{s}({k}_{s})" for s in ("en","addr","data"))
    hookups = ",\n        ".join(ports)
    lines.append(f"""    walk_stream_dictionary #(.ID(D),.W(W),.P({p}),.Q({q})) dictionary{j}(
        .clk(clk),.rst(rst),.rom_en(rom_en[{j}]),
        .rom_addr(rom_addr[{j}*(D+6)+:D+6]),
        .rom_valid(rom_valid{j}),.rom_data(rom_data[{j}*(W+16)+:W+16]),
        {hookups});""")
    return "\n".join(lines)
