"""Pack bank-private geometry readers for each stage.

Only pins reaching a bank's home or either halo are accessible there.
Group consecutive pin addresses in fixed-size blocks. A block can share
storage with any other whose live offsets do not overlap. Store a small
combinational high-bit translation table before the original synchronous
pin ROM. A global bank uses the original pin address directly. No hit
or branch sample is used.
"""
import json
from pathlib import Path

from .walk_pool import bank_layout
from .walk_resident_geometry import RESIDENT, Window, sizes
from . import walk_resident_boxes, walk_resident_channels

BANKS = 4
HALOS = (4,6,12)


def halos(dims):
    # Some callers only specify the hierarchy depth. The original
    # placement had one bank per 14 fine columns at every level.
    banks = dims.get("banks",BANKS)
    return bank_layout(dict(banks=banks,period=14*banks) | dims)[1]


def _load(path):
    return [int(s,16) for s in path.read_text().split()]


def _axes(root):
    dims=sizes(root)
    physical = [x>>dims["y"] for x in _load(root/"xy.hex")]
    boxes = [None]*json.loads((root/"boxes"/"stats.json").read_text())["pins"]
    descriptors = json.loads((root/"layout.json").read_text())["descriptors"]
    previous = {p.split(" -> ")[1]:Window(**v) for p,v in descriptors.items()}

    def assign(pin,x):
        if not 0<=pin<len(boxes) or boxes[pin] not in (None,x):
            raise ValueError("inconsistent box pin")
        boxes[pin] = x

    for pair,value in descriptors.items():
        old,_ = pair.split(" -> ")
        w = Window(**value)
        for i in range(w.tail):
            assign(w.box(i,None),physical[w.physical(i)])
        if old!="None":
            before = previous[old]
            for i in range(before.tail,before.size):
                assign(before.box(i,w),physical[before.physical(i)])
    if None in boxes or max(physical)>=dims["period"]:
        raise ValueError("incomplete coordinate maps")
    return (physical,)+(boxes,)*(dims.get("levels",3)-1)



def _pack(n,keys,shift):
    """Disjoint first-fit on live offsets, largest requests first."""
    size = 1<<shift
    masks = [0]*((n+size-1)//size)
    for u in keys:
        masks[u>>shift] |= 1<<(u%size)
    translation = [0]*len(masks)
    available = {}
    count = 0
    for src in sorted(range(len(masks)),key=lambda i:-masks[i].bit_count()):
        mask = masks[src]
        if not mask:
            continue
        target = next((v for v in available if not v&mask),None)
        if target is None:
            dst = count
            count += 1
        else:
            dst = available[target].pop()
            if not available[target]:
                del available[target]
            mask |= target
        if mask.bit_count()<size:
            available.setdefault(mask,[]).append(dst)
        translation[src] = dst
    return translation,count*size



def _bits(n):
    return max(1,(n-1).bit_length())


def _tables(root,j):
    path = root/"physical" if not j else root/"boxes"/str(j)
    names = ("pin","directory","slot","word") if not j else ("pin","page","quartet")
    return {name:_load(path/f"{name}.hex") for name in names}


def _write(path,inputs,xs,bank,halo,period=56,back=10,*,count=BANKS,pin=18):
    if count<1 or period%count or not 0<=bank<count:
        raise ValueError("invalid bank partition")
    width = period//count
    if len(xs)!=len(inputs["pin"]):
        raise ValueError("pin extent mismatch")
    if len(xs)>1<<pin:
        raise OverflowError("logical address exceeds PIN width")
    shift = min(6,pin-1)
    mask = (1<<shift)-1
    files = {}
    if count==1:
        accessible = range(len(xs))
        size = len(xs)
    else:
        accessible = [u for u,x in enumerate(xs) if (x-width*bank+halo)%period < width+2*halo]
        table,size = _pack(len(xs),accessible,shift)
        if size>1<<pin:
            raise OverflowError("local address exceeds PIN width")
        files["translation"] = (table,_bits(size>>shift))
    pins = [0]*size
    pages = {}
    for u in accessible:
        key = inputs["pin"][u]
        dst = u if count==1 else (table[u>>shift]<<shift) | (u&mask)
        pins[dst] = pages.setdefault(key,len(pages))

    words = {}
    slots = []
    payload = []
    pbits = _bits(len(pages))
    files["pin"] = (pins,pbits)
    stats = dict(shift=shift,logical=len(xs),reachable=len(accessible),pins=size,
                 pages=len(pages),page_bits=pbits)
    if "word" in inputs:
        directory = []
        for page in pages:
            entry = inputs["directory"][page]
            start,n = entry>>6,entry&63
            directory.append((len(slots)<<6)|n if n else 0)
            for index in inputs["slot"][start:start+n]:
                slots.append(words.setdefault(index,len(words)))
        payload = [inputs["word"][i] for i in words]
        files.update(directory=(directory,_bits(len(slots))+6),
                     slot=(slots,_bits(len(payload))),word=(payload,3*back+15))
        stats.update(slots=len(slots),words=len(payload))
    else:
        for page in pages:
            for index in inputs["page"][16*page:16*page+16]:
                slots.append(words.setdefault(index,len(words)))
        for index in words:
            payload.extend(inputs["quartet"][4*index:4*index+4])
        files.update(page=(slots,_bits(len(words))),quartet=(payload,58))
        stats.update(quartets=len(words),quartet_bits=_bits(len(words)))

    path.mkdir(parents=True,exist_ok=True)
    stats["bits"] = {}
    for name,(values,bits) in files.items():
        if max(values)>=1<<bits:
            raise OverflowError(name)
        stats["bits"][name] = bits*len(values)
        digits = (bits+3)//4
        with (path/f"{name}.hex").open("w") as f:
            f.writelines(f"{v:0{digits}x}\n" for v in values)
    stats["stored_bits"] = sum(stats["bits"].values())
    stats["translation_width"] = 0 if count==1 else files["translation"][1]

    # Read back the actual files. Check every reachable pin and the
    # entire sequence of words at each translated page, in order.
    local = {name:_load(path/f"{name}.hex") for name in files}
    for u in accessible:
        dst = u if count==1 else (local["translation"][u>>shift]<<shift) | (u&mask)
        if local["pin"][dst]!=pages[inputs["pin"][u]]:
            raise ValueError("local pin conflict")
    for old,new in pages.items():
        if _page(inputs,old)!=_page(local,new):
            raise ValueError("changed page")
    return stats


def _page(image,page):
    if "word" in image:
        entry = image["directory"][page]
        start,n = entry>>6,entry&63
        return [image["word"][i] for i in image["slot"][start:start+n]]
    return [image["quartet"][4*i+k] for i in image["page"][16*page:16*page+16]
            for k in range(4)]


def build(root=RESIDENT):
    """Pack every reachable pin, including transitions on all legal paths."""
    root = Path(root)
    folder = root/"shards"
    dims=sizes(root)
    counts, margins = bank_layout(dims)
    levels = []
    total = translation = 0
    for j,(xs,h,count) in enumerate(zip(_axes(root),margins,counts,strict=True)):
        inputs = _tables(root,j)
        level = [_write(folder/str(j)/str(b),inputs,xs,b,h,dims["period"],dims["back"],
                        count=count,pin=dims["pin"]) for b in range(count)]
        total += sum(v["stored_bits"] for v in level)
        translation += sum(v["bits"].get("translation",0) for v in level)
        levels.append(level)
    physical = json.loads((root/"physical"/"stats.json").read_text())["stored_bits"]
    boxes = json.loads((root/"boxes"/"stats.json").read_text())
    unbanked = physical+boxes["stored_bits"]
    replicated = physical*counts[0]+sum(level["stored_bits"]*count
        for level,count in zip(boxes["levels"],counts[1:],strict=True))
    result = dict(levels=levels,stored_bits=total,translation_bits=translation,
                  unbanked_bits=unbanked,replicated_bits=replicated,halos=margins,
                  bank_counts=counts)
    (folder/"stats.json").write_text(json.dumps(result,indent=2)+"\n")
    return result


def _translation(program,directory,pin=18):
    if not program["translation_width"]:
        return f"        wire [{pin-1}:0] local_pin = pin;"
    shift = program["shift"]
    entries = 1+((program["logical"]-1)>>shift)
    translation = json.dumps(str(directory/"translation.hex"))
    return f"""        (* rom_style="distributed" *) reg [{program["translation_width"]-1}:0] high [0:{entries-1}];
        initial $readmemh({translation},high);
        wire [{pin-1}:0] local_pin = {{high[pin[{pin-1}:{shift}]],pin[{shift-1}:0]}};"""


def _read_levels(folder,dims):
    counts,margins = bank_layout(dims)
    stats = json.loads((folder/"stats.json").read_text())
    levels = stats["levels"]
    if tuple(map(len,levels))!=counts or tuple(stats["halos"])!=margins:
        raise ValueError("bank layout changed, rebuild the shards")
    for level in levels:
        for program in level:
            if max(program["logical"],program["pins"])>1<<dims["pin"]:
                raise OverflowError("bank address exceeds PIN width")
    return counts,levels


def module(root=RESIDENT):
    """Return the synchronous readers with a BANK parameter."""
    folder = Path(root).resolve()/"shards"
    dims=sizes(root)
    _,levels = _read_levels(folder,dims)
    pin,bits=dims["pin"],dims["id"]
    code = [walk_resident_channels.RTL.read_text(),walk_resident_boxes.RTL.read_text()]
    for j,level in enumerate(levels):
        ports = f"input wire [{bits-1}:0] id," if j==0 else ""
        name = f"box{j}" if j else "physical"
        code.append(f"""
module walk_resident_{name} #(parameter integer BANK=0)(
    input wire clk,en,
    input wire [{pin-1}:0] pin,
    {ports}
    input wire [5:0] offset,
    input wire [1:0] lane,
    output wire [{57 if j else 50+4*bits}:0] data,
    output wire valid
);""")
        for b,program in enumerate(level):
            directory = folder/str(j)/str(b)
            if j:
                reader = "walk_resident_boxes"
                params = dict(NPIN="pins",NPAGE="pages",NQUARTET="quartets",
                              P="page_bits",Q="quartet_bits")
            else:
                reader = "walk_resident_channels"
                params = dict(PINS="pins",PAGES="pages",SLOTS="slots",WORDS="words")
            args = [f".{key}({program[field]})" for key,field in params.items()]
            args.append(f".PIN({pin})")
            if not j:
                args.extend([f".ID({bits})", f".BACK({dims['back']})"])
            for table in program["bits"]:
                if table!="translation":
                    filename = json.dumps(str(directory/f"{table}.hex"))
                    args.append(f".{table.upper()}_FILE({filename})")
            code.append(f"""    if (BANK=={b}) begin : bank{b}
{_translation(program,directory,pin)}
        {reader} #(
            {", ".join(args)}
        ) reader(.pin(local_pin),.*);
    end""")
        code.append("endmodule\n")
    return "\n".join(code)


def synthesize(root=RESIDENT, *, unit=None):
    """Map all pre-read tables, or one independent reader for larger designs."""
    from shutil import which
    import re
    import subprocess

    folder = Path(root)/"shards"
    dims = sizes(root)
    _,levels = _read_levels(folder,dims)
    pin = dims["pin"]
    readers = [(j,b,program) for j,level in enumerate(levels)
               for b,program in enumerate(level)]
    if unit is not None:
        j,b=unit
        folder=folder/str(j)/str(b)
        readers=[(j,b,levels[j][b])]
    count = len(readers)
    design = [f"""module translations(
    input wire [{pin*count-1}:0] pins,
    output wire [{pin*count-1}:0] mapped
);"""]
    for index,(j,b,program) in enumerate(readers):
        directory=Path(".") if unit is not None else Path(str(j))/str(b)
        design.append(f"""    if (1) begin : unit{index}
        wire [{pin-1}:0] pin = pins[{pin*index}+:{pin}];
{_translation(program,directory,pin)}
        assign mapped[{pin*index}+:{pin}] = local_pin;
    end""")
    (folder/"translate.sv").write_text("\n".join(design)+"\nendmodule\n")
    yosys = which("yosys") or which("yowasp-yosys")
    if not yosys:
        raise RuntimeError("need Yosys with ABC")
    # Map large memories one independent unit at a time. Bound ABC's cut
    # search, since a single full-size table can contain 16k words.
    abc = "abc"
    if unit is not None:
        (folder/"cuts.abc").write_text("strash\nif -K 6\n")
        abc = "abc -script cuts.abc"
    script = ("read_verilog -sv translate.sv; synth -top translations -flatten -noabc; "
              f"{abc} -lut 6; clean; check -assert; stat -json; ltp -noff")
    logfile = folder/"translate.log"
    with logfile.open("w") as stream:
        subprocess.run([yosys,"-p",script],cwd=folder,check=True,timeout=600,
                       stdout=stream,stderr=subprocess.STDOUT)
    log = logfile.read_text()
    start = re.search(r'^\{\s*"creator"\s*:',log,flags=re.MULTILINE)
    path = re.search(r"^Longest topological path .*\(length=(\d+)\):",log,flags=re.MULTILINE)
    if not start or not path or "End of script." not in log:
        raise ValueError("incomplete translation map report")
    report,_ = json.JSONDecoder().raw_decode(log,start.start())
    cells = report["design"]["num_cells_by_type"]
    if set(cells)-{"$lut","$scopeinfo"}:
        raise ValueError(("unexpected translation hardware",cells))
    result = dict(tool=report["creator"].split(",")[0].rstrip(")")+")",
                  luts=cells.get("$lut",0),longest_lut_path=int(path.group(1)))
    (folder/"translate.json").write_text(json.dumps(result,indent=2)+"\n")
    return result


if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synth",action="store_true",help="map existing translation tables")
    print(json.dumps(synthesize() if parser.parse_args().synth else build(),indent=2))
