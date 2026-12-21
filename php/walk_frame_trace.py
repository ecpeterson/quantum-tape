"""Close the 15-to-1 feedback loop between Python and clocked Icarus RTL.

The simulated hardware runs the resident program, chooses the physical
template, consumes raw reports, builds both kinds of detector, applies
corrections, commits both frames and serializes the EXIT reply. The decoder
remains Python. The transcript gives the simulated round of each transfer,
without measuring or guaranteeing the decoder's wall-clock latency.

    python -m php.walk_frame_trace build/dual/shot.json [--mapped]

A raw capture must contain a compatible trajectory. A different decoder
can choose a branch for which that capture has no physical measurements.
"""

import argparse
import json
import subprocess
from collections import Counter, deque
from hashlib import sha256
from pathlib import Path
from shutil import which

import numpy as np

from .walk_blind import _events, _future, _read
from .walk_bus import decode
from .walk_dual_live import Live
from .walk_meter_rtl import _key, emit, rows
from .walk_noisy import PARK
from .walk_program import PAIRS, SLOTS, sequence
from .walk_syndrome import _plan

RTL = Path(__file__).resolve().parents[1] / "rtl"


BENCH = r"""
module bench;
    localparam integer D=`DISTANCE, W=7*(2*D+2), LAPS=`LAPS;
    localparam integer M=9*D*D+10*D-4, K=12*(D*D-1);
    logic clk=0, rst=1, din=0, correction_valid=0;
    logic [M-1:0] bits;
    logic [13:0] correction;
    wire commit, fault, done, frame_done, dout, dispatch, bus_valid, bus_bit;
    wire [5:0] code, active, measured, retired;
    wire valid, event_valid;
    wire [7:0] step, measured_step;
    wire [K-1:0] events;
    wire [15:0] event_count;
    wire [13:0] raw, signs;
    wire [4:0] frame_x, frame_z;
    wire [3:0] checks;
    wire need_s, accept;
`ifdef MAPPED
    walk_frame_trace dut(.*);
`else
    walk_frame_trace #(.D(D), .SLACK(`SLACK), .NARROW(`NARROW_MODE), .OVERLAP(`SHARE)) dut(.*);
`endif
    integer t, offset;
    logic latch;
    reg [3:0] answer=0;
    initial begin
        #1 clk=1; #1 clk=0; #1 rst=0;
        for(t=0;t<(LAPS+2)*W+4;t=t+1) begin
            din=t==0;
            // Pause after exactly D prefix rows, before any further input.
            if(t%W==D && t>=2*W && t<(LAPS+2)*W) begin
                $display("decode %0d",retired);
                $fflush();
                if($fscanf(32'h80000000,"%h",correction)!=1) $fatal(1,"no correction");
                correction_valid=1;
            end
            if(valid) begin
                $display("read %0d %0d",active,step);
                $fflush();
                if($fscanf(32'h80000000,"%h",bits)!=1) $fatal(1,"no reports");
            end else bits='x;
            latch=commit;
            #1 clk=1; #1;
            if(fault!==0 || done!==(t>=(LAPS+1)*W) ||
               frame_done!==(t>=(LAPS+1)*W+W/2-7)) $fatal(1,"control at %d",t);
            offset=t%W-(W/2-6);
            if(dispatch!==(t<LAPS*W && offset==0) ||
               bus_valid!==(t<LAPS*W && offset>=0 && offset<6) ||
               (bus_valid && bus_bit!==code[5-offset])) $fatal(1,"bus at %d",t);
            if(dispatch) $display("issue %0d %0d",t,code);
            if(event_valid) $display("event %0d %h",event_count,events);
            if(latch) begin
                $display("commit %0d %0d %0d %0d %0d %0d %0d %0d %0d",t,retired,
                         raw,signs,frame_x,frame_z,need_s,checks,accept);
                correction_valid=0;
                correction='x;
            end
            if(t>=(LAPS+2)*W) answer={answer[2:0],dout};
            else if(dout!==0) $fatal(1,"early output");
            #1 clk=0;
        end
        $display("reply %b",answer);
        $finish;
    end
endmodule
"""


def _build(d, slack, laps, target, yosys, *, narrow=False, overlap=False):
    """Generate meter and compile the controller, optionally mapping first."""
    target.mkdir(exist_ok=True, parents=True)
    (target / "bench.sv").write_text(BENCH)
    source = emit(d, narrow=narrow) + "".join(
        (RTL / f"walk_{s}.sv").read_text() for s in ("factory", "frame", "frame_trace")
    )
    (target / "circuit.sv").write_text(source)
    stats = {}
    inputs = ["circuit.sv"]
    if yosys:
        from .walk_automaton_synth import statistics

        script = (
            f"read_verilog -sv circuit.sv; chparam -set D {d} -set SLACK {slack} "
            f"-set NARROW {int(narrow)} -set OVERLAP {int(overlap)} walk_frame_trace; "
            "proc -norom; synth -top walk_frame_trace -flatten -noabc -nofsm; "
            "abc -lut 6; clean -purge; check -assert; stat -json; ltp -noff; "
            # Shift-index LUT models propagate X even when reset or an
            # unused correction completely determines the table output.
            # Write the affected LUTs as their equivalent mux trees.
            "lut2mux w:rst w:correction %% %coe* t:$lut %i; "
            "splitnets; clean -purge; write_verilog -noattr mapped.v"
        )
        with (target / "synthesis.log").open("w") as log:
            subprocess.run(
                [yosys, "-p", script],
                cwd=target,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=600,
                check=True,
            )
        stats = statistics((target / "synthesis.log").read_text())
        inputs = ["-DMAPPED", "mapped.v"]
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-s",
            "bench",
            "-o",
            "sim",
            f"-DDISTANCE={d}",
            f"-DSLACK={slack}",
            f"-DLAPS={laps}",
            f"-DNARROW_MODE={int(narrow)}",
            f"-DSHARE={int(overlap)}",
            *inputs,
            "bench.sv",
        ],
        cwd=target,
        check=True,
        timeout=180,
    )
    return stats


def _template(code):
    return "PARK" if code == 23 else decode(code)


def _key_for(template):
    # wait_for=T is part of the decoder's schedule, even though only
    # wait_for=CHECK changes the meter geometry.
    if template == "PARK":
        return PARK
    if template in ("WAIT", "WAIT+Y"):
        return "WAIT", template == "WAIT+Y", "T"
    return _key(template)


def _bits(value, width):
    data = value.to_bytes((width + 7) // 8, "little")
    return np.unpackbits(np.frombuffer(data, np.uint8), bitorder="little", count=width)


def _exchange(proc, engine, packed, monitor=None, *, site=False, frames=None):
    """Only the RTL chooses the next action. With engine=None the d=7 site
    controller also computes its own corrections and only requests reports.
    """
    if engine is None and not site:
        raise ValueError("autonomous replay needs the d=7 site meter")
    d = 7 if engine is None else engine.d
    laps, issued, commits = [], [], []
    if site:
        from .walk_site_meter import lab_bits
        from .walk_site_order import order
    # A site meter can start aligning the next physical row while still
    # transmitting the previous detector row, even across a lap boundary.
    pending = deque()
    reply = None
    decoder = None
    if engine is not None:
        decoder = engine.stream() if hasattr(engine, "stream") else Live(engine)
    for line in proc.stdout:
        command, *fields = line.split()
        if command == "read":
            code, step = map(int, fields)
            template = _template(code)
            if step == 0:
                layout = rows(d, template)
                data = bytes.fromhex(packed[len(laps)])
                if len(data) != (sum(n for n, _ in layout) + 7) // 8:
                    raise ValueError(f"wrong number of reports for lap {len(laps) + 1} {template}")
                record = int.from_bytes(data, "little")
                laps.append((_key_for(template), []))
            n = layout[step][0]
            payload = record & ((1 << n) - 1)
            if site:
                payload = lab_bits(template, step, payload)
            pending.append((laps[-1][1], template, step))
            if len(pending) > 1 + int(site):
                raise ValueError("readout overran the detector stream")
            print(f"{payload:x}", file=proc.stdin, flush=True)
            record >>= n
        elif command == "event":
            length, value = int(fields[0]), int(fields[1], 16)
            if value >> length:
                raise ValueError("detector padding contains outgoing checks")
            bits = _bits(value, length)
            slices, name, t = pending.popleft()
            if site:
                if frames is not None:
                    frames.append(f"{length:04x}{value:0100x}")
                labels = order(name)[t][:length]
                if decoder is not None:
                    decoder.push(bits, labels=labels)
                # Only the audit reconstructs the original packed vector.
                original = np.empty_like(bits)
                original[list(labels)] = bits
                bits = original
            else:
                decoder.push(bits)
            slices.append(bits)
        elif command == "decode" and decoder is not None:
            key = _key_for(_template(int(fields[0])))
            print(f"{decoder.retire(key):x}", file=proc.stdin, flush=True)
        elif command == "issue":
            clock, code = map(int, fields)
            if decoder is not None:
                decoder.issue(_key_for(_template(code)))
            issued.append((clock, code))
        elif command == "commit":
            commits.append(tuple(map(int, fields)))
        elif command == "reply":
            reply = fields[0]
        elif monitor is not None and command in (
            ("result", "timing", "launch", "tree", "use") if decoder is None
            else ("early", "launch", "tree", "use")
        ):
            monitor(proc, decoder, command, fields)
        elif "$finish called" not in line:
            raise RuntimeError(line)
    if proc.wait(timeout=30) or reply is None or pending:
        raise RuntimeError("incomplete RTL replay")
    return laps, issued, commits, reply


def _verify(report, laps, issued, commits, reply):
    """Audit complete RTL transcript against independent indices and capture."""
    d = report["d"]
    width = SLOTS * (2 * d + 2)
    first = report["first"]
    trace = first["trace"]
    incoming = np.empty(0, np.uint8)
    hits = detectors = 0
    checks = []
    if len(trace) != len(laps) or len(laps) != len(commits) + int(first["accepted"]):
        raise ValueError("wrong number of records")
    for j, (key, slices) in enumerate(laps):
        if key == PARK:
            expected = _future(d, trace, j, key, incoming)
        else:
            plan = _plan(d, *key)
            bits = _read(trace, j, plan.rounds[-1].stop)
            expected, incoming = _events(plan, bits, incoming)
        if not np.array_equal(expected, np.concatenate(slices)):
            raise ValueError(f"wrong detector row in lap {j + 1}")
        detectors += len(expected)
        hits += int(expected.sum())
        if key != PARK:
            checks.append(hits)
    entries = []
    for j, ((dispatch, opcode), result, total) in enumerate(
        zip(issued, commits, checks, strict=True)
    ):
        clock, code, raw, signs, x, z, need_s, syndrome, accept = result
        local_j = report.get("early_y") and j and trace[j - 1]["template"] == "T+Y"
        if (dispatch, opcode, clock) != (
            j * width + (95 if local_j else width // 2 - 6),
            code,
            (j + 2) * width + width // 2 - 7,
        ):
            raise ValueError(f"wrong dispatch or retirement at lap {j + 1}")
        item = dict(
            lap=j + 1,
            template=_template(code),
            raw=_bits(raw, 14).tolist(),
            decoded=_bits(signs, 14).tolist(),
            x=x,
            z=z,
            checks=syndrome,
            need_s=bool(need_s),
            events=total,
        )
        for field, value in item.items():
            if trace[j].get(field) != value:
                raise ValueError(f"lap {j + 1} has inconsistent {field}")
        entries.append(dict(item, dispatch=dispatch, commit=clock, accept=accept))
    if reply != f"1{int(first['accepted'])}{x}{z}" or bool(accept) != first["accepted"]:
        raise ValueError("incorrect EXIT response")
    changes = Counter()
    for item in entries:
        mask = [a ^ b for a, b in zip(item["raw"], item["decoded"], strict=True)]
        for name, bits in (("x", mask[:5]), ("z", mask[5:10]), ("other", mask[10:])):
            changes[name] += sum(bits)
            if item["template"] in PAIRS:
                changes["pair_" + name] += sum(bits)
    return entries, dict(
        d=d,
        slack=report["slack"],
        seed=report["seed"],
        p=report["p"],
        idle=report["idle"],
        raw_p=report["raw_p"],
        decoder=report["decoder"],
        laps=len(entries),
        templates=Counter(i["template"] for i in entries),
        din="1",
        reply=reply,
        checks=syndrome,
        corrections=changes,
        detectors=detectors,
        events=hits,
        slices=sum(len(row) for _, row in laps),
        clocks=(len(entries) + 2) * width + 4,
        reports_sha256=sha256(b"".join(bytes.fromhex(r["packed"]) for r in trace)).hexdigest(),
    )


def run(report, engine, target, *, yosys=None):
    """Replay the first raw shot with a fresh engine and verify every decision."""
    target = Path(target).resolve()
    slack, d = report["slack"], report["d"]
    if not slack or slack < 1 or engine.d != d:
        raise ValueError("need compatible distance and at least one wait lap")
    macro, overlap = report.get("macro"), report.get("overlap", False)
    if macro not in (None, "NARROW"):
        raise ValueError("this meter supports only the seven-window route")
    n = len(list(sequence("1", slack, macro=macro, overlap=overlap)))
    stats = _build(d, slack, n, target, yosys, narrow=bool(macro), overlap=overlap)
    return _feedback(report, engine, target, target / "sim", stats)


def _feedback(report, engine, target, simulation, stats):
    target.mkdir(parents=True, exist_ok=True)
    packed = [r["packed"] for r in report["first"]["trace"]]
    with subprocess.Popen(
        ["vvp", str(simulation.resolve())],
        cwd=target,
        text=True,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    ) as proc:
        try:
            transcript = _exchange(proc, engine, packed)
        finally:
            if proc.poll() is None:
                proc.kill()
    entries, result = _verify(report, *transcript)
    result["stream"] = engine.resources()
    for key, reference in (("rows", "slices"), ("hits", "events"), ("packets", "laps")):
        if result["stream"].get(key, 0) != result[reference]:
            raise ValueError("live decoder skipped or repeated data")
    if stats:
        result["mapped"] = stats
    (target / "trace.json").write_text(json.dumps(entries, indent=2) + "\n")
    (target / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main():
    from .walk_dual import DualMachine

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, default=Path("build/walk-rtl/frame-trace"))
    parser.add_argument("--mapped", action="store_true")
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    yosys = which("yosys") or which("yowasp-yosys") if args.mapped else None
    if args.mapped and not yosys:
        parser.error("need Yosys for mapped replay")
    results = []
    for path in args.report:
        report = json.loads(path.read_text())
        if report.get("decoder") == "reconsider":
            from .walk_reconsider import Reconsider

            engine = Reconsider(
                report["d"], report["p"], report["idle"], 0, **Reconsider.settings(report)
            )
        elif report.get("decoder") == "hierarchy":
            from .walk_hierarchy_factory import FactoryHierarchy

            engine = FactoryHierarchy(report["d"], report["p"], report["idle"], 0)
        else:
            engine = DualMachine(report["d"], report["p"], report["idle"], 0)
        results.append(run(report, engine, args.out / path.stem, yosys=yosys))
    text = json.dumps(results, indent=2)
    if args.save:
        args.save.write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
