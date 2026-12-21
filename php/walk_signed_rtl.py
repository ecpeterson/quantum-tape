"""Compile the resident d=7 signed filter. No detector history or decisions as inputs.

The microcode is the three-row restriction of the *circuit* graph, not a
distance stencil on a rectangular grid. Each deduplicated page maps dense
row ordinals to descriptors. Each descriptor points to a variable length
list of directed arcs, with the double edges only on retiring vertices.
"""
import argparse
import json
from pathlib import Path

from .walk_atlas_align import aligned_atlas
from .walk_bus import opcode
from .walk_dual import Join, MASK
from .walk_frame_trace import _key_for
from .walk_noisy import PARK
from .walk_site_meter import WORDS
from .walk_site_order import order
from .walk_surgery import color


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build/walk-rtl/signed"
NEXT = {
    "INIT": ("NARROW",), "NARROW": ("T+Y",),
    "T+Y": ("S+NARROW", "DUMP+NARROW", "S", "DUMP"),
    "S+NARROW": ("T+Y",), "DUMP+NARROW": ("T+Y",),
    "S": ("CHECK",), "DUMP": ("CHECK",), "CHECK": ("WAIT_OUT",),
    "WAIT_OUT": ("ACCEPT", "REJECT"), "ACCEPT": ("PARK",), "REJECT": (None,),
}
# The extra opcode is local to the decoder. It never fires a quantum station.
CODE = {name: 23 if name == "PARK" else opcode(name) for name in WORDS}
CODE[None] = 63


class Pages:
    def __init__(self):
        self.offsets = {(): 0}
        self.words = []

    def intern(self, values):
        page = tuple(values)
        if page not in self.offsets:
            self.offsets[page] = len(self.words)
            self.words.extend(page)
        return self.offsets[page]


def _pack(*fields):
    value = 0
    for width, part in fields:
        if part < 0 or part >= 1 << width:
            raise ValueError(f"{part} exceeds {width} bits")
        value = (value << width) | int(part)
    return value


class Compiler:
    def __init__(self):
        self.rows, self.bases = [], {}
        self.last_t_source = 6
        self.labels, self.mapping, self.arcs = Pages(), Pages(), Pages()
        self.descriptors, self.colors, self.rules = {}, {}, {}

    def window(self, g, t, name, row):
        pos, near, cuts = g.pos, g.near, g.cuts
        width = cuts[t + 1] - cuts[t]
        labels = order(name)[row][:width] if name else ()
        if sorted(labels) != list(range(width)):
            raise ValueError("site wire mapping is not a permutation")
        pages = [0, 0, 0]
        if t >= 2 and cuts[t-2] != cuts[t-1]:
            lo, hi = cuts[t-2], cuts[t+1]
            upper = t-2 >= g.a.nt and g.following is not None
            key = g.following if upper else g.key
            atlas = aligned_atlas(7, key, 7 if key == PARK else None).entries
            # A surviving hint at handoff must target row 5 or 6. Hits
            # cannot acquire hints before arriving. Check the whole support
            # generating these hints, including degree-only arcs.
            shift_only = upper and row >= 5

            def descriptor(v, age):
                first = age == 2
                bound = v in g.bound
                direct, tag, site = g.bound.get(v, 0), 0, 0
                if first and not bound:
                    base, tag, cell = atlas[v-g.n if upper else v]
                    direct = base << (14 if upper else 0)
                    if tag:
                        x, y = cell
                        site = (x-1)*4+y
                        assert 0 <= site < 24
                if shift_only and (direct & MASK):
                    raise ValueError("retirement would need signed hint transport")
                floor = g.n if v >= g.n else 0
                unit, double = [], {}
                for mid, m in near[v].items():
                    if lo <= mid < hi:
                        forward = first and mid >= floor and (pos[v], v) < (pos[mid], mid)
                        unit.append((mid, int(forward), m))
                    if first and mid >= floor:
                        for w, s in near[mid].items():
                            if lo <= w < hi and w not in near[v] and (pos[v], v) < (pos[w], w):
                                double[w] = min(m ^ s, double.get(w, m ^ s))
                arcs = []
                for w, kind, m in unit + [(w, 2, s) for w, s in double.items()]:
                    if shift_only and m & MASK:
                        raise ValueError("late edge still addresses a retiring packet")
                    c = color(pos[v], pos[w]) if kind and pos[v] != pos[w] else (0,)*4
                    rank = self.colors.setdefault(c, len(self.colors))
                    dt = t - pos[w][0]
                    delta = (w - cuts[t-dt] - (v - cuts[t-age])) & 511
                    arcs.append((dt, delta, kind, rank, m))
                # Post-retirement T windows use the low bank. Bound all
                # contributions, even hints generated in the younger rows.
                if name == "T+Y" and row >= 7 and (
                    (direct | tag) & 1024 or any(a[-1] & 1024 for a in arcs)
                ):
                    self.last_t_source = max(self.last_t_source, row)
                if g.key[0] == "T" and t >= g.a.nt and (
                    (direct | (0 if upper else tag)) & 1024 or any(a[-1] & 1024 for a in arcs)
                ):
                    raise ValueError("successor can still toggle the retiring T sign")
                off = self.arcs.intern(sorted(arcs))
                rule = _pack((1, bound), (28, direct), (14, tag), (5, site))
                rule_id = self.rules.setdefault(rule, len(self.rules))
                word = _pack((18, off), (6, len(arcs)), (10, rule_id))
                return self.descriptors.setdefault(word, len(self.descriptors))

            for age in range(3):
                pages[age] = self.mapping.intern(
                    descriptor(v, age) for v in range(cuts[t-age], cuts[t-age+1]))
        return _pack((9, width), (15, self.labels.intern(labels)),
                     *((17, base) for base in reversed(pages)))

    def compile(self):
        for name, successors in NEXT.items():
            print("compiling", name, flush=True)
            key = _key_for(name)
            for j, successor in enumerate(successors):
                g = Join(7, key, _key_for(successor) if successor else None, 7)
                assert g.a.nt == 112
                if not j:
                    self.bases[63, CODE[name]] = len(self.rows)
                    start = 0 if name == "INIT" else 7
                    self.rows.extend([0] * start)
                    for t in range(start, 112):
                        self.rows.append(self.window(g, t, name, t))
                else:
                    # Only the last two windows can even reach a shared
                    # interface by a two-step path. They cannot read future hits.
                    for t in (110, 111):
                        assert self.rows[self.bases[63, CODE[name]] + t] == self.window(g, t, name, t)
                self.bases[CODE[name], CODE[successor]] = len(self.rows)
                for t in range(7):
                    self.rows.append(self.window(g, 112+t, successor, t))

    def write(self, path):
        path.mkdir(exist_ok=True, parents=True)
        colors = {self.colors[c]: i for i, c in enumerate(sorted(self.colors))}
        # For equal colors dt is identical, so two 9-bit row ordinals
        # complete the reference tie break (color, source, destination).
        masks, ports, arcs = {}, {}, []
        for a, d, k, r, m in self.arcs.words:
            port = _pack((2, a), (9, d), (2, k), (8, colors[r]),
                         (4, masks.setdefault(m, len(masks))))
            arcs.append(ports.setdefault(port, len(ports)))
        tables = dict(rows=(75, 11, self.rows), labels=(9, 15, self.labels.words),
                      mapping=(15, 17, self.mapping.words),
                      descriptors=(34, 15, list(self.descriptors)), rules=(48, 10, list(self.rules)),
                      arcs=(15, 18, arcs), ports=(25, 15, list(ports)),
                      masks=(28, 4, list(masks)))
        # Include two more completed rows to flush retained hints. Once
        # this watermark passes an empty chart bank certifies the sign.
        release = self.last_t_source + 2
        if release > 92:
            raise ValueError("T decision mask still sourced after deadline")
        meta = {"colors": len(colors), "bits": 0, "tables": {},
                "last_t_source": self.last_t_source, "t_release": release}
        lines = ["// Generated by python -m php.walk_signed_rtl",
                 "function automatic [11:0] row_page(input [11:0] pair);",
                 "    case(pair)"]
        for (old, new), offset in sorted(self.bases.items()):
            lines.append(f"        12'h{old*64+new:03x}: row_page = 12'd{2048+offset};")
        lines += ["        default: row_page = 0;", "    endcase", "endfunction"]
        lines.append(f"localparam integer T_RELEASE = {release};")
        for name, (bits, addr, words) in tables.items():
            if len(words) > 1 << addr or max(words) >= 1 << bits:
                raise ValueError(f"widen {name} for {len(words)} words / {max(words).bit_length()}")
            meta["tables"][name] = dict(bits=bits, words=len(words))
            meta["bits"] += bits*len(words)
            with (path / f"{name}.hex").open("w") as dest:
                for word in words:
                    print(f"{word:0{(bits+3)//4}x}", file=dest)
            lines.append(f"localparam integer N_{name.upper()} = {len(words)};")
        (path / "signed_sizes.svh").write_text("\n".join(lines) + "\n")
        (path / "rom.json").write_text(json.dumps(meta, indent=2) + "\n")
        print(meta)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=BUILD)
    args = parser.parse_args()
    program = Compiler()
    program.compile()
    program.write(args.out)
