"""RTL-only feedback replay for the resident d=5 factory.

    python -m php.walk_dual_bench build/dual/d5-821.json build/dual/rtl

The target contains decoder.sv and its ROM images. The simulator sees
one DIN pulse and the packed measurement stream, without sign packets,
branches, fault annotations or oracle answers. At every comparison clock
the bench runs fast clocks to completion. Service counts measure simulated
work, independent of any assumption about physical clock rates.
"""

import argparse
import json
import subprocess
from pathlib import Path
from shutil import copyfile

from .walk_frame_trace import RTL, _bits, _key_for, _verify
from .walk_meter_rtl import TEMPLATES, emit, rows

D = 5
LAPS = 124
W = 7 * (2 * D + 2)


BENCH = r"""
module dual_bench;
    localparam integer D=5, W=84, LAPS=124, M=9*D*D+10*D-4, K=288;
    reg [M*W-1:0] physical [0:LAPS];
    reg [8:0] lengths [0:24*256-1];
    logic clk=0, fast=0, rst=1, din=0;
    logic [M-1:0] bits;
    wire fault, done, frame_done, dout, valid, busy;
    wire [5:0] active;
    wire [7:0] step;
    walk_dual_processor dut(.*);

    integer t, offset, base, count, ticks;
    logic latch;
    logic [3:0] answer=0;
    initial begin
        $readmemh("physical.hex",physical);
        $readmemh("lengths.hex",lengths);
        #1 clk=1; #1 clk=0; #1 fast=1; #1 fast=0; #1 rst=0;
        for(t=0;t<(LAPS+2)*W+4;t=t+1) begin
            din=t==0;
            if(valid) begin
                if(step==0) begin
                    base=0;
                    $display("lap %0d",active);
                end
                // Only the hardware-selected operation addresses this
                // geometry ROM. The input file holds whole physical laps.
                count=lengths[{active,step}];
                bits=physical[t/W-1][base+:M] & ({M{1'b1}} >> (M-count));
                base=base+count;
            end else bits='x;
            latch=dut.commit;
            #1 clk=1; #1;
            if(fault!==0 || done!==(t>=(LAPS+1)*W) ||
               frame_done!==(t>=(LAPS+1)*W+W/2-7)) $fatal(1,"control at %d",t);
            offset=t%W-(W/2-6);
            if(dut.dispatch!==(t<LAPS*W && offset==0) ||
               dut.bus_valid!==(t<LAPS*W && offset>=0 && offset<6) ||
               (dut.bus_valid && dut.bus_bit!==dut.code[5-offset])) $fatal(1,"bus at %d",t);
            if(dut.dispatch) $display("issue %0d %0d",t,dut.code);
            if(latch) begin
                $display("commit %0d %0d %0d %0d %0d %0d %0d %0d %0d",t,dut.retired,
                         dut.raw,dut.signs,dut.frame_x,dut.frame_z,dut.need_s,dut.checks,dut.accept);
                $fflush();
            end
            if(t>=(LAPS+2)*W) answer={answer[2:0],dout};
            else if(dout!==0) $fatal(1,"early output");
            #1 clk=0;
            // Supply only clock edges. The processor owns the start
            // strobe, the retire clock and the held correction register.
            if(busy!==(t>=W && t<(LAPS+1)*W+D)) $fatal(1,"service at %0d",t);
            ticks=0;
            while(busy===1 && ticks<1000000) begin
                #1 fast=1; #1 fast=0; #1;
                ticks=ticks+1;
            end
            if(busy!==0 || fault!==0) $fatal(1,"decoder at %0d",t);
            if(ticks!=0) begin
                if(dut.ready!==(t>=2*W && t%W==D-1))
                    $fatal(1,"correction timing at %0d",t);
                if(dut.event_valid)
                    $display("event %0d %h %0d",dut.event_count,dut.events,ticks);
                else $display("flush %0d",ticks);
            end
        end
        $display("reply %b",answer);
        $finish;
    end
endmodule
"""


def _inputs(packed, target):
    """The static transfer lengths cover every template on both branches."""
    if len(packed) not in (LAPS, LAPS + 1):
        raise ValueError("expected a raw 124-lap run with optional receiver")
    lengths = [0] * (24 * 256)
    for code, template in enumerate(TEMPLATES):
        for step, (size, _) in enumerate(rows(D, template)):
            lengths[code * 256 + step] = size
    (target / "lengths.hex").write_text("".join(f"{n:x}\n" for n in lengths))
    with (target / "physical.hex").open("w") as f:
        for record in packed:
            print(f"{int.from_bytes(bytes.fromhex(record), 'little'):x}", file=f)
        if len(packed) == LAPS:
            print(0, file=f)


def _read_log(path):
    laps, issued, commits, ticks = [], [], [], []
    reply = None
    for line in path.read_text().splitlines():
        cmd, *fields = line.split()
        if cmd == "lap":
            laps.append((_key_for(TEMPLATES[int(fields[0])]), []))
        elif cmd == "issue":
            issued.append(tuple(map(int, fields)))
        elif cmd == "commit":
            commits.append(tuple(map(int, fields)))
        elif cmd == "event":
            length, value = int(fields[0]), int(fields[1], 16)
            if value >> length:
                raise ValueError("outgoing checks leaked into a detector row")
            laps[-1][1].append(_bits(value, length))
            ticks.append(int(fields[2]))
        elif cmd == "flush":
            ticks.append(int(fields[0]))
        elif cmd == "reply":
            reply = fields[0]
        elif "$finish called" not in line:
            raise RuntimeError(line)
    if len(ticks) != LAPS * W + D or len(commits) != LAPS:
        raise ValueError("incomplete decoder service")
    return (laps, issued, commits, reply), ticks


def run(report, target):
    """Compile and simulate meter, decoder and control. Verify after EXIT."""
    if report["d"] != D or report["slack"] != 1:
        raise ValueError("the decoder hardware requires d=5 and one wait lap")
    target = Path(target).resolve()
    if not (target / "decoder.sv").is_file():
        raise ValueError("generate decoder.sv and its ROM images first")
    _inputs([r["packed"] for r in report["first"]["trace"]], target)
    (target / "meter.sv").write_text(emit(D))
    (target / "dual_bench.sv").write_text(BENCH)
    circuit = [
        str(RTL / f"walk_{s}.sv") for s in ("factory", "frame", "frame_trace", "dual_processor")
    ]
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-s",
            "dual_bench",
            "-o",
            "dual_sim",
            *circuit,
            "meter.sv",
            "decoder.sv",
            "dual_bench.sv",
        ],
        cwd=target,
        check=True,
        timeout=300,
    )
    log = target / "simulation.log"
    with log.open("w") as stream:
        proc = subprocess.run(
            ["vvp", "dual_sim"],
            cwd=target,
            stdout=stream,
            stderr=subprocess.STDOUT,
            timeout=3600,
        )
    if proc.returncode:
        raise RuntimeError(log.read_text()[-800:])
    transcript, ticks = _read_log(log)
    entries, result = _verify(report, *transcript)
    result.update(
        ticks_total=sum(ticks),
        ticks_peak=max(ticks),
        decoder_rows=len(ticks),
        ticks_p99=sorted(ticks)[99 * len(ticks) // 100],
        flush=len(ticks) - result["slices"],
    )
    for filename, value in (("trace", entries), ("ticks", ticks), ("results", result)):
        (target / f"{filename}.json").write_text(json.dumps(value, indent=2) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, nargs="+")
    parser.add_argument("--save", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    results = []
    for path in args.report:
        result = run(json.loads(path.read_text()), args.target)
        results.append(result)
        directory = args.target / path.stem
        directory.mkdir(exist_ok=True)
        for name in ("trace.json", "ticks.json", "results.json", "simulation.log"):
            copyfile(args.target / name, directory / name)
        print(json.dumps(result), flush=True)
    if args.save:
        rom = json.loads((args.target / "rom.json").read_text())
        args.save.write_text(json.dumps(dict(rom=rom, shots=results), indent=2) + "\n")


if __name__ == "__main__":
    main()
