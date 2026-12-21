"""Compile the raw report interface of the entire double-tape processor.

    python -m php.walk_meter_rtl -d 3 --out build/walk-rtl/meter3.sv
    python -m php.walk_meter_rtl -d 3 --narrow --out build/walk-rtl/meter3-narrow.sv
    python -m php.walk_meter_rtl -d 5 --synth

The optional synthesis step writes build/walk-rtl/meter{d}.sv, .v and
.log and prints generic Yosys/ABC logic counts. It maps the meter alone.
Physical placement, clocking and downstream graph decoding are separate.

The hardware consumes one physical round per valid clock. Step zero starts
a new XOR packet. The output ordering follows walk_syndrome._plan, with a
lap's outgoing check signs appended at its last step. XOR them against the
next lap's leading signs externally to form the actual join detectors.
The stationary receiver has only d physical rounds and no scoring probe.
"""
import argparse
from collections import defaultdict
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from shutil import which
import subprocess

from .walk_bus import CODES, opcode
from .walk_faults import _effects
from .walk_lap import compile_lap
from .walk_readout import _rows
from .walk_syndrome import _plan


TEMPLATES = (*CODES, "PARK")
# Preserve PARK and the legacy dense indices. Route words have sparse addresses.
NARROW_TEMPLATES = ("NARROW", "DUMP+NARROW", "S+NARROW")


def layout(d):
    """Maximum physical inputs and emitted parity bits per round."""
    if d not in (3, 5, 7):
        raise ValueError("supported distances are 3, 5, 7")
    # SWAP's parallel retirement sets M. The final Y-source boundary
    # has both the active check comparisons and outgoing signs.
    return 9*d*d+10*d-4, 12*(d*d-1)


def _key(template):
    if template not in CODES and template not in NARROW_TEMPLATES:
        raise ValueError(f"unknown lap template {template!r}")
    if template == "WAIT_OUT":
        return "WAIT", False, "CHECK"
    return template.removesuffix("+Y"), template.endswith("+Y"), ""


@lru_cache(maxsize=96)
def rows(d, template):
    """Return (raw report count, output count) for each accepted step."""
    layout(d)
    if template == "PARK":
        n = d*d-1
        return ((n, n),)*d
    return tuple((g.stop-g.start, len(g.expected)) for g in _plan(d, *_key(template)).rounds)


def _wiring(d, template):
    """Generate (detector terms, packet terms) in round-relative addresses.

    Each detector is (constant, tuple of tap indices). Bits zero through
    M-1 are the new reports, M through 2M-1 are the preceding cycle, etc.
    Each packet expression uses new reports only.
    """
    width, _ = layout(d)
    if template == "PARK":
        for t in range(d):
            yield (tuple((0, (j, width+j) if t else (j,)) for j in range(d*d-1)),
                   ((),)*14)
        return
    key = _key(template)
    plan, code = _plan(d, *key), compile_lap(d, *key)
    active = [[] for _ in range(code.circuit.num_measurements)]
    for bit, _, ms, _ in _effects(key[0], code.signs, key[1]):
        for m in ms:
            active[m].append(bit)
    addresses = []
    for t, group in enumerate(plan.rounds):
        packet = [set() for _ in range(14)]
        for m in range(group.start, group.stop):
            offset = m-group.start
            addresses.append(offset-t*width)
            for bit in active[m]:
                packet[bit].symmetric_difference_update((offset,))
        detectors = tuple((int(b), tuple(sorted(t*width+addresses[m] for m in ms)))
                          for b, ms in zip(group.expected, _rows(group), strict=True))
        yield detectors, tuple(tuple(sorted(ms)) for ms in packet)


def _expression(terms, constant=0):
    values = [f"window[{j}]" for j in terms]
    if constant:
        values.append("1'b1")
    return " ^ ".join(values) if values else "1'b0"


def _labels(addresses):
    return ", ".join(f"14'h{a:04x}" for a in addresses)


def _word(expressions):
    if not expressions:
        return "0"
    return "{\n                " + ",\n                ".join(reversed(expressions)) + "}"


def emit(d, *, narrow=False):
    """Emit walk_meter, optionally with all three legal narrow route words."""
    templates = TEMPLATES + (NARROW_TEMPLATES if narrow else ())
    option = " --narrow" if narrow else ""
    return _emit_rows(d, templates, _wiring, layout(d)[0],
                      f"python -m php.walk_meter_rtl -d {d}{option}")


def _emit_rows(d, templates, wiring, input_width, generator):
    """Share the synchronous XOR backend across physical readout layouts."""
    m, k = layout(d)
    comparisons = defaultdict(list)
    packets = defaultdict(list)
    maxima = [0, 0]
    first = 0
    for name in templates:
        code = TEMPLATES.index(name) if name == "PARK" else opcode(name)
        for t, ((n, length), (detectors, changes)) in enumerate(
                zip(rows(d, name), wiring(d, name), strict=True)):
            maxima[0] = max(maxima[0], n)
            maxima[1] = max(maxima[1], length)
            if length != len(detectors) or t >= 256:
                raise ValueError("incorrect detector or clock count")
            first = max(first, *(idx for _, ms in detectors for idx in ms), 0)
            addr = code*256+t
            comparisons[detectors].append(addr)
            packets[changes].append(addr)
    if tuple(maxima) != (m, k):
        raise ValueError("unexpected interface width")
    m = input_width
    h = m*(first//m)
    compare_cases = []
    for detectors, addresses in comparisons.items():
        # Leave common expression sharing to synthesis. A case on the
        # round address avoids evaluating all XORs during RTL simulation.
        exprs = [_expression(terms, bit) for bit, terms in detectors]
        compare_cases.append(f"""            {_labels(addresses)}: begin
                next_count = 16'd{len(detectors)};
                next_detectors = {_word(exprs)};
            end""")
    packet_cases = []
    for changes, addresses in packets.items():
        exprs = [_expression(ms) for ms in changes]
        packet_cases.append(f"            {_labels(addresses)}: flips = {_word(exprs)};")
    lines = "\n".join
    return f"""// Generated by {generator}.
// One slice per valid edge. Reset synchronously before the first lap.
// code follows walk_bus.CODES, with 23 = PARK. Step indices start at 0.
// Ignore unused inputs. Step zero starts a new packet with no history.
// Output bits [0,count) follow detector order with outgoing check signs
// appended at the last step. A PARK lap uses {d} stationary sign slices.
// Packet fields combine pair and surgery byproducts with walk signs.
module walk_meter (
    input  wire clk, rst, valid,
    input  wire [5:0] code,
    input  wire [7:0] step,
    input  wire [{m-1}:0] bits,
    output logic [{k-1}:0] detectors,
    output logic [13:0] packet,
    output logic [15:0] count
);
    logic [{h-1}:0] history;
    wire [{h+m-1}:0] window = {{history,bits}};
    wire [13:0] address = {{code,step}};
    logic [{k-1}:0] next_detectors;
    logic [15:0] next_count;
    logic [13:0] flips;
    always @(window or address) begin
        case (address)
{lines(compare_cases)}
            default: begin
                next_count = 0;
                next_detectors = 0;
            end
        endcase
        case (address)
{lines(packet_cases)}
            default: flips = 0;
        endcase
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            history <= 0;
            detectors <= 0;
            count <= 0;
            packet <= 0;
        end else if (valid) begin
            history <= window[{h-1}:0];
            detectors <= next_detectors;
            count <= next_count;
            packet <= (step == 0 ? 14'b0 : packet) ^ flips;
        end
    end
endmodule
"""


def synthesize(d, yosys, text, *, narrow=False):
    """Map one complete selector and XOR datapath to generic LUTs."""
    from .walk_automaton_synth import ROOT, BUILD, statistics

    m, k = layout(d)
    base = BUILD/(f"meter{d}-narrow" if narrow else f"meter{d}")
    (ROOT/BUILD).mkdir(parents=True, exist_ok=True)
    (ROOT/base).with_suffix(".sv").write_text(text)
    script = (f"read_verilog -sv {base}.sv; synth -top walk_meter -flatten -noabc; "
              f"abc -lut 6; clean; check -assert; stat -json; ltp -noff; "
              f"write_verilog -noattr {base}.v")
    log = (ROOT/base).with_suffix(".log")
    with log.open("w") as stream:
        subprocess.run([yosys, "-p", script], cwd=ROOT, stdout=stream,
                       stderr=subprocess.STDOUT, check=True)
    count = len(TEMPLATES) + (len(NARROW_TEMPLATES) if narrow else 0)
    return dict(d=d, templates=count, input_width=m, output_width=k,
                source_sha256=sha256(text.encode()).hexdigest(), **statistics(log.read_text()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-d", "--distance", type=int, default=3)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--narrow", action="store_true",
                        help="include NARROW and the two parallel dock settings")
    parser.add_argument("--synth", action="store_true")
    parser.add_argument("--yosys", default=which("yosys") or which("yowasp-yosys"))
    args = parser.parse_args()
    if args.synth and not args.yosys:
        parser.error("need Yosys with ABC for --synth")
    text = emit(args.distance, narrow=args.narrow)
    if args.out or not args.synth:
        suffix = "-narrow" if args.narrow else ""
        path = args.out or Path(f"build/walk-rtl/meter{args.distance}{suffix}.sv")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        if not args.synth:
            print(path)
    if args.synth:
        print(json.dumps(synthesize(args.distance, args.yosys, text, narrow=args.narrow)))


if __name__ == "__main__":
    main()
