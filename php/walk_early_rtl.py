"""35-lap live feedback and per-link recordings for the protected dock.

python -m php.walk_early_rtl
python -m php.walk_early_rtl --site
python -m php.walk_early_rtl --site --mapped
python -m php.walk_scope --early-y

The only input to the job is DIN. Packed measurements come from a separate
physical capture. The software hierarchy responds only to RTL detector rows.
"""
import argparse
import json
import re
import subprocess
from pathlib import Path
from shutil import which

from .walk_broadcast import changed_sites
from .walk_dock_rtl import layout, simulate_many, verify
from .walk_frame_trace import _exchange, _verify
from .walk_hierarchy_factory import FactoryHierarchy, T_WITH_Y
from .walk_meter_rtl import emit
from .walk_noisy import attempt
from .walk_program import early_y_program

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
OUT = BUILD / "walk-rtl/early"
SITE = BUILD / "walk-rtl/site"
STEMS = ("early-low7", "early-noisy7")
FIELDS = ("tx", "tx_valid", "flip", "tap_j", "tap_valid")


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2) + "\n")


def capture():
    BUILD.mkdir(exist_ok=True)
    for seed, p, stem in [(41071, 0.0001, STEMS[0]), (41271, 0.001, STEMS[1])]:
        engine = FactoryHierarchy(7, p, p/10, seed, raw=True)
        report = attempt(engine, 1, seed, raw_p=0.001, requests=early_y_program(), capture=True)
        report.update(early_y=True, macro="NARROW", overlap=True, t_wait=0, check_wait=1)
        save(BUILD / (stem + ".json"), report)


def mapping_stats(log, *, site=False):
    header = re.search(r'^\{\s*"creator"\s*:', log, re.MULTILINE)
    if not header or "End of script." not in log:
        raise ValueError("incomplete synthesis")
    data, _ = json.JSONDecoder().raw_decode(log, header.start())
    cells = data["design"]["num_cells_by_type"]
    modules = {name.lstrip("\\"): m["num_cells_by_type"] for name, m in data["modules"].items()}
    if (modules["walk_early_control"].get("walk_early_lane") != 3
            or modules["walk_early_lane"].get("walk_meter") != 1):
        raise ValueError("mapping lost controller or meter redundancy")
    def ffs(counts):
        return sum(v for name, v in counts.items() if "DFF" in name)

    result = dict(tool=data["creator"], luts=cells["$lut"], flip_flops=ffs(cells),
                  lanes=3, meter_luts_per_lane=modules["walk_meter"]["$lut"])
    if site:
        if (modules["walk_early_lane"].get("walk_report_ring") != 1
                or modules["walk_early_control"].get("walk_event_link") != 1
                or modules["walk_event_link"].get("walk_event_sender") != 3):
            raise ValueError("mapping lost report or link redundancy")
        # Attribute each primitive to its containing module without counting
        # the hierarchy twice. Include the actual multiplicity of each relay.
        blocks = {}
        def count(name, instances):
            group = "walk_dock_tree" if "walk_dock_relay" in name else name
            block = blocks.setdefault(group, dict(luts=0, flip_flops=0))
            counts = modules[name]
            block["luts"] += instances * counts.get("$lut", 0)
            block["flip_flops"] += instances * ffs(counts)
            for sub, n in counts.items():
                if sub in modules:
                    count(sub, n * instances)

        count("walk_early", 1)
        if any(sum(b[k] for b in blocks.values()) != result[k] for k in ("luts", "flip_flops")):
            raise ValueError("incomplete resource attribution")
        result["blocks"] = blocks
    return result


def build(mapped=False, *, site=False):
    out = SITE if site else OUT
    out.mkdir(parents=True, exist_ok=True)
    defines = ["-DWALK_SITE"] if site else []
    sources = [out / "meter.sv"]
    if site:
        from .walk_site_meter import emit as site_meter
        sources[0].write_text(site_meter())
        sources.extend([ROOT / "rtl/walk_report_ring.sv", ROOT / "rtl/walk_event_link.sv"])
    else:
        sources[0].write_text(emit(7, narrow=True))
    sources.extend([ROOT / "rtl/walk_early_control.sv", ROOT / "rtl/walk_dock_tree.sv",
                    ROOT / "rtl/walk_early.sv"])
    if mapped:
        yosys = which("yosys") or which("yowasp-yosys")
        if not yosys:
            raise RuntimeError("need Yosys with ABC")
        script = ('read_verilog -sv ' + ' '.join(defines + [f'"{p}"' for p in sources])
                  + '; hierarchy -check -top walk_early; proc -norom; '
                    'synth -top walk_early -noabc -nofsm; check -assert; stat; '
                    'abc -lut 6; clean; check -assert; stat -json; write_verilog -noattr mapped.v')
        log = out / "synthesis.log"
        with log.open("w") as output:
            subprocess.run([yosys, "-p", script], cwd=out, stdout=output, stderr=subprocess.STDOUT,
                           check=True, timeout=900)
        save(out / "mapping.json", mapping_stats(log.read_text(), site=site))
        sources = [out / "mapped.v"]
        defines.append("-DMAPPED")
    subprocess.run([
        "iverilog", "-g2012", *defines, "-s", "bench", "-o", out / ("mapped-sim" if mapped else "sim"),
        *sources,
        "rtl/walk_serial_vote.sv", "tests/walk_early_tb.sv"
    ], cwd=ROOT, check=True, timeout=240)


def dock_records():
    tree, _ = layout()
    index = {q: i for i, q in enumerate(tree)}
    active = changed_sites(7)
    nodes = [[*q, index.get(parent, -1), depth,
              sum(1 << t for t, sites in active.items() if q in sites)]
             for q, (parent, depth) in tree.items()]
    # The first two cases are also checked inside complete feedback jobs.
    # The destructive third case is a standalone tree test only.
    specs = {"clean": (0, []), "stress": (1, [0, 1, 2]),
             "break": (0, [0, 1, 2, 6, 7, 8, 12, 13, 14])}
    vectors = [(j*7 ^ lane, {t: 2 for t in errors})
               for lane, errors in specs.values() for j in range(2)]
    cases = {name: [] for name in specs}
    for i, ((src, _), rows) in enumerate(zip(vectors, simulate_many(vectors), strict=True)):
        name = list(specs)[i//2]
        stats = verify(src, rows)
        if stats["wrong_taps"] != (60 if name == "break" else 0):
            raise ValueError("unexpected extent of dock fault")
        cases[name].append(dict(**stats, ticks=[serialize(row) for row in rows]))
    return dict(nodes=nodes, cases=cases, fields=FIELDS)


def serialize(row):
    return [format(row[k], "x") for k in FIELDS]


class Monitor:
    """Check every fast tick, including clocks when no new reports arrive."""

    def __init__(self, dock, stress):
        self.launches = []
        self.use = []
        self.ticks = 0
        self.dock = dock
        self.case = "stress" if stress else "clean"
        self.ready = None

    def __call__(self, proc, decoder, command, fields):
        if command == "early":
            line = decoder.line
            clock = int(fields[0])
            if (line.g.key != T_WITH_Y or line.g.following is not ... or line.t != 93
                    or line.clock + 112 != clock):
                raise ValueError("noncausal early decision")
            self.ready = (clock, int(line.pred[10]))
            print(self.ready[1], file=proc.stdin, flush=True)
        elif command == "launch":
            clock, source = map(int, fields)
            if self.ready is None or self.ready[0] != clock - 2:
                raise ValueError("incorrect decision clock")
            j = int(source.bit_count() >= 2)
            self.expected = self.dock["cases"][self.case][j]
            if source != self.expected["source"]:
                raise ValueError("unexpected source lanes")
            self.launches.append(dict(lap=clock//112, clock=clock, source=source,
                                      j=j, correction=self.ready[1]))
            self.ready = None
        elif command == "tree":
            tick = int(fields[0])
            if (tick != self.ticks % 56 or len(self.launches) != self.ticks//56+1 or
                    [f"{int(s,16):x}" for s in fields[1:]] != self.expected["ticks"][tick]):
                raise ValueError(f"incorrect link or local vote at fast tick {tick}")
            self.ticks += 1
        elif command == "use":
            clock, used, joined = int(fields[0]), int(fields[1], 16), int(fields[2], 16)
            use = sum(1 << i for i, node in enumerate(self.dock["nodes"])
                      if node[4] >> (clock%112) & 1)
            request = self.launches[-1]
            if (clock != (request["lap"] + 1)*112 + len(self.use)%7 or used != use
                    or joined != use*request["j"] or use.bit_count() != 32):
                raise ValueError("local drive mask differs from compiled physical schedule")
            self.use.append(clock)

    def check(self, entries):
        if (self.ticks, len(self.launches), len(self.use)) != (840, 15, 105):
            raise ValueError("missing decision, tick or gate")
        for job in self.launches:
            i = job["lap"]
            prev, packet, chosen = entries[i-2:i+1]
            correction = packet["raw"][10] ^ packet["decoded"][10]
            expected = (prev["x"] >> 4) ^ packet["decoded"][10]
            if (job["correction"] != correction or job["j"] != expected
                    or job["j"] != chosen["template"].startswith("S")
                    or job["clock"] != chosen["dispatch"]):
                raise ValueError("early sign, later correction and physical branch disagree")


def replay(report, dock, stress=False, *, simulator=OUT / "sim", pins=False,
           site=False, blind=False, frames=None):
    engine = FactoryHierarchy(7, report["p"], report["idle"], 0)
    monitor = Monitor(dock, stress)
    packed = [r["packed"] for r in report["first"]["trace"]]
    args = ["vvp", simulator] + (["+stress"] if stress else []) + (["+pins"] if pins else [])
    if blind:
        if not site or not stress:
            raise ValueError("clamp only in a site stress test")
        args.append("+blind")
    with subprocess.Popen(args, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT) as proc:
        try:
            transcript = _exchange(proc, engine, packed, monitor, site=site, frames=frames)
        finally:
            if proc.poll() is None:
                proc.kill()
    entries, result = _verify(report, *transcript)
    monitor.check(entries)
    result["stream"] = engine.resources()
    for key, ref in (("rows", "slices"), ("hits", "events"), ("packets", "laps")):
        if result["stream"].get(key, 0) != result[ref]:
            raise ValueError("incomplete live decoder")
    return entries, result, monitor.launches


def run(stem, dock, *, site=False):
    out = SITE if site else OUT
    report = json.loads((BUILD / (stem + ".json")).read_text())
    frames, recovered = [], []
    entries, result, launches = replay(report, dock, site=site, simulator=out / "sim",
                                       frames=frames)
    stress, summary, _ = replay(report, dock, stress=True, pins=True, site=site, blind=site,
                                simulator=out / "sim", frames=recovered)
    if (entries, result, frames) != (stress, summary, recovered):
        raise ValueError("stress changed the controller trajectory")
    folder = out / stem
    folder.mkdir(exist_ok=True, parents=True)
    result.update(early_y=True, fast_ticks=4*result["clocks"], launches=len(launches),
                  link_uses=2425*len(launches), endpoint_selections=224*len(launches),
                  stress=dict(early_bit_flips=15, source_lane_flips=15,
                              link_flips=45, din_flips=1, dout_flips=4,
                              start_lead_ticks=2, identical=True))
    if site:
        if len(frames) != result["slices"]:
            raise ValueError("missing detector frames")
        save(folder / "frames.json", frames)
        result.update(master_edges=16 * result["clocks"], report_sites=1792,
                      detector_words=13 * result["slices"], detector_word_width=32)
        result["stress"].update(blind_aligner="B", inverted_link="B",
                                inverted_words=result["detector_words"])
    save(folder / "results.json", result)
    save(folder / "trace.json", entries)
    save(folder / "dock.json", dict(**dock, launches=launches))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reuse-captures", action="store_true")
    parser.add_argument("--reuse-sim", action="store_true")
    parser.add_argument("--site", action="store_true",
                        help="use fixed physical readout wires and protected detector links")
    parser.add_argument("--mapped", action="store_true",
                        help="replay mapped logic against the corresponding RTL reference")
    args = parser.parse_args()
    out = SITE if args.site else OUT
    if not args.reuse_captures and not args.mapped:
        capture()
    if not args.reuse_sim:
        build(args.mapped, site=args.site)
    records = dock_records()
    summaries = []
    for stem in STEMS:
        if args.mapped:
            report = json.loads((BUILD / (stem + ".json")).read_text())
            stress = stem == STEMS[1]
            entries, result, _ = replay(report, records, stress=stress,
                                        simulator=out / "mapped-sim", site=args.site,
                                        pins=stress and args.site)
            if entries != json.loads((out / stem / "trace.json").read_text()):
                raise ValueError("mapped trace differs from RTL")
            summaries.append(dict(seed=report["seed"], stress=stress,
                                  reply=result["reply"], commits=len(entries),
                                  reports_sha256=result["reports_sha256"]))
        else:
            summaries.append(run(stem, records, site=args.site))
        print(stem, summaries[-1]["reply"], flush=True)
    if args.mapped:
        # Keep the original pre-optimization walk-early-mapped.json as
        # the baseline. Both current variants use fixed final-row slices.
        tag = "site" if args.site else "packed"
        save(ROOT / f"docs/walk-{tag}-mapped.json",
             dict(json.loads((out / "mapping.json").read_text()), replays=summaries))
    else:
        tag = "site" if args.site else "early"
        save(ROOT / f"docs/walk-{tag}-feedback.json", summaries)
