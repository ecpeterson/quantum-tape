"""Streaming hardware generator and cycle-by-cycle test bench for the box rule."""
from dataclasses import dataclass
import json
from pathlib import Path
import re
from shutil import which
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT/"build"/"walk-rtl"/"stream"
SOURCES = [ROOT/"rtl"/f"walk_stream_{s}.sv" for s in ("ingress","arbiter","priority","stage")]


@dataclass(frozen=True)
class Config:
    slots: tuple = (24,16)
    scales: tuple = (2,4)
    period: int = 56
    width: int = 14
    bits: int = 16
    row: int = 400
    depth: int = 8
    latency: int = 1
    prefer_count: bool = False
    fan: int = 64
    degree: int = 4
    span: int = 2
    trim: bool = True
    isolate: bool = False
    time_bits: int = 12

    @property
    def coord_bits(self):
        return max(6,(self.period-1).bit_length())

    @property
    def physical_key(self):
        return max(20,self.bits)+8

    @property
    def box_key(self):
        return self.time_bits+2*self.coord_bits

    @property
    def channels(self):
        return self.scales[0]==0

    @property
    def channel_width(self):
        return self.width+(self.degree-1)*self.bits+self.physical_key+1

    def __post_init__(self):
        previous = 1
        if self.isolate and (not self.scales or not self.channels or self.span<2):
            raise ValueError("singleton deferral needs a physical stage with at least two rows of lookahead")
        if not self.scales or min(self.latency,self.bits,self.row,self.width,self.depth,*self.slots)<1:
            raise ValueError("invalid stream dimensions")
        for i,(n,t) in enumerate(zip(self.slots,self.scales,strict=True)):
            if not i and t==0:
                if self.fan<2 or self.fan>256 or self.degree<2:
                    raise ValueError("channel dimensions")
                continue
            b = t//2
            if t<2 or t%2 or b%previous or self.period%b or self.period<4*t:
                raise ValueError("unsupported mesh or period")
            previous = b


def emit(c):
    """Unroll the scales, reusing each stage across every center and time."""
    if c.coord_bits!=6 or c.time_bits!=12 or c.physical_key!=28:
        raise ValueError("use walk_stream_ring.emit for widened coordinates, time or detector IDs")
    w, m, d, l = c.width,c.row,c.bits,len(c.scales)
    extra = (f"""    output wire [{d+(c.fan-1).bit_length()-1}:0] channel_addr,
    input wire [{c.channel_width-1}:0] channel_data,
""" if c.channels else "")
    wire = [f"""module walk_stream(
    input wire clk, rst, row_valid, row_last,
    input wire [{d-1}:0] row_base,
    input wire [{m-1}:0] row_hits,
    output wire row_ready,
    output wire [{d-1}:0] xy_addr,
    input wire [11:0] xy_data,
{extra}    output wire [{l-1}:0] rom_en,
    output wire [{l*(d+6)-1}:0] rom_addr,
    input wire [{l*(16+w)-1}:0] rom_data,
    output wire [{l-1}:0] commit,
    output wire [{l*12-1}:0] commit_time,
    output wire [{l*w-1}:0] delta,
    output wire overflow,
    output wire out_valid,out_end,out_last,
    output wire [{d-1}:0] out_id,
    input wire out_ready
);
    wire [{l-1}:0] failed;
    assign overflow = |failed;
    wire [{l}:0] valid,finish,final_row,ready;
    wire [{d-1}:0] id [0:{l}];
    wire [5:0] x [0:{l}], y [0:{l}];
    walk_stream_ingress #(.M({m}),.ID({d}),.DEPTH({c.depth})) queue(
        .clk(clk),.rst(rst),.row_valid(row_valid),.row_last(row_last),
        .row_base(row_base),.row_hits(row_hits),.row_ready(row_ready),
        .xy_addr(xy_addr),.xy_data(xy_data),
        .out_valid(valid[0]),.out_ready(ready[0]),.out_end(finish[0]),
        .out_last(final_row[0]),.out_id(id[0]),.out_x(x[0]),.out_y(y[0]));"""]
    prev = 1
    for j,(n,t) in enumerate(zip(c.slots,c.scales,strict=True)):
        k,b = j+1,max(1,t//2)
        if t:
            header = f"""walk_stream_stage #(.N({n}),.ID({d}),.W({w}),.GROUP({b//prev}),
                       .B({b}),.PERIOD({c.period}),.LATENCY({c.latency}),
                       .PREFER_COUNT({int(c.prefer_count)}))"""
            ports = f""".rom_addr(rom_addr[{j*(d+6)}+:{d+6}]),
        .rom_tag(rom_data[{j*(16+w)+w}+:16]),.rom_label(rom_data[{j*(16+w)}+:{w}])"""
        else:
            header = f"""assign rom_addr[0+:{d+6}]=0;
    walk_stream_channels #(.N({n}),.ID({d}),.W({w}),.K(28),.FAN({c.fan}),
                            .PERIOD({c.period}),.ISOLATE({int(c.isolate)}),
                            .DEG({c.degree}),.SPAN({c.span}),.TRIM({int(c.trim)}))"""
            ports = ".rom_addr(channel_addr),.rom_data(channel_data)"
        wire.append(f"""    wire [{n-1}:0] selected{j}, occupied{j};
    wire [{(24 if t else 28)*n-1}:0] keys{j};
    {header} level{j}(
        .clk(clk),.rst(rst),.in_valid(valid[{j}]),.in_ready(ready[{j}]),
        .in_end(finish[{j}]),.in_last(final_row[{j}]),.in_id(id[{j}]),
        .in_x(x[{j}]),.in_y(y[{j}]),
        .out_valid(valid[{k}]),.out_ready(ready[{k}]),.out_end(finish[{k}]),
        .out_last(final_row[{k}]),.out_id(id[{k}]),.out_x(x[{k}]),.out_y(y[{k}]),
        .rom_en(rom_en[{j}]),{ports},
        .commit(commit[{j}]),.commit_time(commit_time[{12*j}+:12]),
        .delta(delta[{w*j}+:{w}]),.selected(selected{j}),.win_keys(keys{j}),
        .occupied(occupied{j}),.overflow(failed[{j}]));""")
        prev = b
    wire.append(f"""    assign out_valid = valid[{l}];
    assign out_end = finish[{l}];
    assign out_last = final_row[{l}];
    assign out_id = id[{l}];
    assign ready[{l}] = out_ready;
endmodule
""")
    return "\n".join(wire)


def banks(c, *, mapped=False, dictionary=None):
    w,m,d,l = c.width,c.row,c.bits,len(c.scales)
    start,read,monitor = [],[],[]
    for j,n in enumerate(c.slots):
        start.append(f"""    reg [{w+15}:0] map{j} [0:WORDS-1];
    wire [{d+5}:0] addr{j}=rom_addr[{j*(d+6)}+:{d+6}];
    initial $readmemh("{j}.hex",map{j});""")
        read.append(f"""        if (rom_en[{j}]) begin
            if ((^addr{j})===1'bx || (^page[addr{j}[{d+5}:6]])===1'bx)
                $fatal(1,"missing geometry address {j}");
            pipeline[0][{j*(16+w)}+:{w+16}] <= map{j}[{{page[addr{j}[{d+5}:6]],addr{j}[5:0]}}];
            reads[{j}] <= reads[{j}]+1;
        end""")
        key_bits = 24 if c.scales[j] else 28
        if c.scales[j]==0:
            shift = (c.fan-1).bit_length()
            start[-1] = f"""    wire [D+{shift}-1:0] channel_addr;
    reg [{c.channel_width-1}:0] channel_data, channels [0:(WORDS/64)*{1<<shift}-1];
    initial $readmemh("channels.hex",channels);"""
            read[-1] = f"""        if (rom_en[0]) begin
            if ((^channel_addr)===1'bx || (^page[channel_addr[D+{shift}-1:{shift}]])===1'bx)
                $fatal(1,"missing physical channel");
            channel_data<=channels[{{page[channel_addr[D+{shift}-1:{shift}]],channel_addr[{shift-1}:0]}}];
            reads[0]<=reads[0]+1;
        end"""
        monitor.append(f"""            if (commit[{j}])
                $display("C {j} %0d %0d %h",cycle,commit_time[{12*j}+:12],delta[{w*j}+:{w}]);""")
        if not mapped:
            monitor.append(f"""            if (dut.level{j}.state==2) scans[{j}]=scans[{j}]+1;
            if (dut.level{j}.state==4) begin
                $display("Q {j} %0d %0d",scans[{j}],$countones(dut.occupied{j}));
                scans[{j}]=0;
            end
            if (commit[{j}]) for (i=0;i<{n};i=i+1)
                if (dut.selected{j}[i]) $display("W {j} %0d %0d",commit_time[{12*j}+:12],dut.keys{j}[i*{key_bits}+:{key_bits}]);
            if (dut.valid[{j+1}] && dut.ready[{j+1}])
                $display("F {j} %0d %0d",dut.finish[{j+1}],dut.id[{j+1}]);""")
    if dictionary:
        from .walk_stream_rom import bench_banks
        if c.latency!=3 or c.channels:
            raise ValueError("dictionary needs three synchronous reads")
        start,read = [],[]
        for j in range(l):
            root = dictionary/str(j)
            stats = json.loads((root/"stats.json").read_text())
            if stats["width"]!=w:
                raise ValueError("incompatible ROM word")
            start.append(bench_banks(j,stats,root))
            read.append(f"        if (rom_en[{j}]) reads[{j}]<=reads[{j}]+1;")
    return start,read,monitor


def bench(c, *, mapped=False, dictionary=None):
    w,m,d,l = c.width,c.row,c.bits,len(c.scales)
    start,read,monitor = banks(c,mapped=mapped,dictionary=dictionary)
    bus = (f"wire [(16+W)*L-1:0] rom_data;" if dictionary else
           f"wire [(16+W)*L-1:0] rom_data=pipeline[{c.latency-1}];")
    return f"""module bench;
    localparam integer L={l}, M={m}, D={d}, W={w}, ROWS=ROWS_PARAM, IDS=IDS_PARAM, WORDS=WORDS_PARAM;
    reg clk=0,rst=1,row_valid=0,row_last=0,out_ready=1;
    reg [D-1:0] row_base=0;
    reg [M-1:0] row_hits=0;
    wire row_ready,overflow,out_valid,out_end,out_last;
    wire [D-1:0] xy_addr,out_id;
    reg [11:0] xy_data;
    wire [L-1:0] commit,rom_en;
    wire [L*(D+6)-1:0] rom_addr;
    wire [L*12-1:0] commit_time;
    wire [W*L-1:0] delta;
    reg [(16+W)*L-1:0] pipeline [0:{c.latency-1}];
    {bus}
    reg [D+M-1:0] data [0:ROWS-1];
    reg [11:0] xy [0:IDS-1];
    reg [D-1:0] page [0:IDS-1];
    walk_stream dut(.*);
    integer cycle=0,i,k,interval=1,pauses=0,next_row=0,t=0,waits=0;
    integer reads [0:L-1], scans [0:L-1];
    reg blocked=0;
    reg [D+1:0] held;
    {chr(10).join(start)}
    always @(posedge clk) begin
        xy_data<=xy[xy_addr];
        for (integer r=1;r<{c.latency};r=r+1) pipeline[r]<=pipeline[r-1];
{chr(10).join(read)}
    end
    initial begin
        $readmemh("rows.hex",data);
        $readmemh("xy.hex",xy);
        $readmemh("page.hex",page);
        if (!$value$plusargs("interval=%d",interval)) interval=1;
        pauses=$test$plusargs("stalls");
        for (k=0;k<{c.latency};k=k+1) pipeline[k]=0;
        for (k=0;k<L;k=k+1) begin scans[k]=0; reads[k]=0; end
        repeat (3) begin #1 clk=1; #1 clk=0; end
        rst=0;
        while (cycle<20000000) begin
            row_valid=t<ROWS && cycle>=next_row;
            row_last=t==ROWS-1;
            {{row_base,row_hits}}=t<ROWS ? data[t] : 0;
            out_ready=!pauses || ((cycle%17)>5 && cycle%7!=2);
            #1;
            if ((^{{row_ready,rom_en,commit,overflow,out_valid}})===1'bx)
                $fatal(1,"unknown control at %d",cycle);
            if (row_valid && row_ready) begin
                $display("A %0d",cycle);
                t=t+1; next_row=cycle+interval;
            end else if (row_valid) waits=waits+1;
            if (blocked && (out_valid!==1 || held!=={{out_end,out_last,out_id}}))
                $fatal(1,"unstable output under stall");
            blocked=out_valid && !out_ready;
            held={{out_end,out_last,out_id}};
{chr(10).join(monitor)}
            if (out_valid && out_ready) begin
                $display("O %0d %0d",out_end,out_id);
                if (out_last) begin
                    if (!out_end || t!=ROWS) $fatal(1,"premature last");
                    $display("Z %0d %0d %0d",cycle,waits,overflow);
                    for (k=0;k<L;k=k+1) $display("R %0d %0d",k,reads[k]);
                    $finish;
                end
            end
            clk=1; #1 clk=0; cycle=cycle+1;
        end
        $fatal(1,"timeout");
    end
endmodule
"""


def sources(c):
    return SOURCES + ([ROOT/"rtl/walk_stream_channels.sv"] if c.channels else [])


def build(out,c,rows,ids,pages,*,mapped=False,dictionary=None):
    out.mkdir(parents=True,exist_ok=True)
    (out/"stream.sv").write_text(emit(c))
    tb = bench(c,mapped=mapped,dictionary=dictionary).replace("ROWS_PARAM",str(rows)).replace(
        "IDS_PARAM",str(ids)).replace("WORDS_PARAM",str(64*pages))
    if mapped:
        # The mapped model evaluates a LUT as a shift by all inputs.
        # X in an unused slot poisons even the LUT outputs independent
        # of it. Model concrete power-up values before synchronous reset.
        regs = re.findall(r"^  reg (?:\[[^]]+\] )?([^ ;]+)",(out/"mapped.v").read_text(),re.M)
        if not regs:
            raise ValueError("mapped flop names not found")
        init = "\n".join(f"        dut.{name} = '0;" for name in regs)
        tb = tb.replace("    walk_stream dut(.*);", "    walk_stream dut(.*);\n"
                        f"    initial begin\n{init}\n    end")
    (out/"tb.sv").write_text(tb)
    files = ["mapped.v"] if mapped else [*sources(c),"stream.sv"]
    if dictionary:
        files.append(ROOT/"rtl/walk_stream_dictionary.sv")
    subprocess.run(["iverilog","-g2012","-s","bench","-o","sim",*files,"tb.sv"],
                   cwd=out,check=True,timeout=240)


def synthesize(out,c):
    from .walk_automaton_synth import statistics
    out.mkdir(parents=True,exist_ok=True)
    yosys = which("yosys") or which("yowasp-yosys")
    if not yosys:
        raise RuntimeError("need Yosys with ABC")
    (out/"design.sv").write_text("\n".join(p.read_text() for p in sources(c))+"\n"+emit(c))
    script = ("read_verilog -sv design.sv; hierarchy -check -top walk_stream; "
              "synth -flatten -top walk_stream -noabc -nofsm; check -assert; "
              "abc -lut 6; clean; check -assert; stat -json; ltp -noff; "
              "write_verilog -noattr mapped.v")
    with (out/"synth.log").open("w") as f:
        subprocess.run([yosys,"-p",script],cwd=out,stdout=f,stderr=subprocess.STDOUT,
                       check=True,timeout=900)
    return statistics((out/"synth.log").read_text())
