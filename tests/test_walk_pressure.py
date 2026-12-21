"""Clock-by-clock checks of the one-pin backpressure controller.

    python -m unittest tests.test_walk_pressure
    python -m tests.test_walk_pressure --decoder offers --scenario burst -d 3
    python -m tests.test_walk_pressure --decoder offers --service 65 -d 5
    python -m tests.test_walk_pressure --record build/wide/pace5-.0001.json

The CLI simulates noisy physical trajectories and blind replays the first
trajectory. The RTL meter and circular buffer see physical measurements.
Every row is checked on both start and finish. A software decoder supplies
the expected corrected packets and endpoint carry at the requested service
latency. Other tests independently randomize the endpoint carry.
"""

import argparse
import json
import subprocess
import unittest
from importlib.util import find_spec
from pathlib import Path
from random import Random
from shutil import which
from tempfile import TemporaryDirectory

HAVE = find_spec("stim") and find_spec("pymatching")
IVERILOG, VVP = which("iverilog"), which("vvp")
RTL = Path(__file__).resolve().parents[1] / "rtl" / "walk_pressure.sv"

if HAVE:
    from php.walk_bus import CODES, pack_signs
    from php.walk_factory import Controller
    from php.walk_pressure import examples, requests, schedule, verify_source
    from php.walk_program import PAIRS, sequence


def _code(op):
    return 63 if op is None else 23 if op == "PARK" else CODES.index(op)


def _packets(r, branches, recording):
    """Map retirement edge to packet, outgoing carry, and expected frame."""
    rng = Random(404)
    ports = 6 * (r["d"] ** 2 - 1)
    decisions = iter(branches)
    tracker = Controller()
    frames = {}
    for row in r["trace"]:
        if "commit" not in row:
            continue
        template = row["template"]
        if recording is not None:
            q = recording[row["lap"] - 1]
            assert template == q["template"]
            signs = sum(b << i for i, b in enumerate(q["decoded"]))
            x, z, checks = q["x"], q["z"], q["checks"]
        else:
            op = "WAIT" if template in ("WAIT+Y", "WAIT_OUT") else template
            n = 1 if template in ("WAIT_OUT", "ACCEPT", "REJECT") else 5
            bits = {k + str(i): int(i < n) & rng.getrandbits(1) for i in range(5) for k in "xz"}
            if op in PAIRS:
                bits.update((k, rng.getrandbits(1)) for k in ("XA", "XB", "ZA", "ZB"))
            if op in ("T", "S"):
                bits.update((k, rng.getrandbits(1)) for k in "abx")
                if op == "T":
                    bits["a"] = int(next(decisions)) ^ (tracker.x >> 4)
            if op == "CHECK":
                target = 0 if next(decisions) else 1
                for i in range(1, 5):
                    bits["readX" + str(i)] = (
                        ((target >> (i - 1)) & 1) ^ ((tracker.z >> i) & 1) ^ bits["z" + str(i)]
                    )
            if template == "WAIT+Y":
                bits["source"] = rng.getrandbits(1)
            if op in ("S", "DUMP"):
                assert tracker.choose("FIX") == op
            if op in ("ACCEPT", "REJECT"):
                assert tracker.choose("EXIT") == op
            signs = pack_signs(op, bits)
            tracker.latch(op, bits)
            x, z, checks = tracker.x, tracker.z, tracker.checks or 0
        carry = q["carry"] if recording is not None else rng.getrandbits(ports)
        frames[row["commit"]] = signs, carry, x, z, checks
    return frames


def _vectors(r, branches, recording=None):
    width, d = r["width"], r["d"]
    ports = 6 * (d * d - 1)
    packets = _packets(r, branches, recording)
    queue = {a["ready"]: a for a in r["trace"] if "ready" in a}
    starts = {a["start"]: a for a in r["trace"] if "start" in a}
    issue = {a["issue"]: _code(a["broadcast"]) for a in r["trace"]}
    stop = r["response"] + 6 if r["ok"] else r["fault"]["edge"]
    issued = 63
    tx = answer = ""
    pushes = pops = carry = x = z = checks = 0
    for t in range(stop + 1):
        lap, offset = divmod(t, width)
        failed = not r["ok"] and t == stop
        if not lap:
            op = None
        elif lap <= r["laps"]:
            rec = r["trace"][lap - 1]
            op = rec["broadcast"] if offset <= width // 2 - 6 else rec["template"]
        else:
            op = "PARK" if branches[-1] and lap == r["laps"] + 1 and offset <= d else None
        if t in issue:
            issued = issue[t]
            tx = f"{issued:06b}"
        result = answer[:1] or "0"
        answer = answer[1:]
        pre = (
            f"{int(t in queue and not failed)}{int(t in starts and not failed)}"
            f"{_code(op):06b}{pushes % r['capacity']:08b}{pops % r['capacity']:08b}"
            f"{carry:0{ports}b}"
        )
        tag = 0
        if t in starts and not failed:
            a = starts[t]
            tag = _code(a["template"]) * 64 + _code(a["following"])
        if t in queue:
            pushes += 1
        if t in packets:
            pops += 1
            signs, carry, x, z, checks = packets[t]
            packet = f"{signs:014b}{carry:0{ports}b}"
        else:
            packet = "x" * (14 + ports)
        done = r["ok"] and t >= r["commit"]
        if r["ok"] and t == r["commit"]:
            answer = f"1{int(branches[-1])}{x}{z}"
        post = (
            f"{int(t in issue)}{issued:06b}{int(bool(tx))}{tx[:1] or '0'}"
            f"{pushes - pops:08b}{x:05b}{z:05b}{checks:04b}{int(done)}{result}"
        )
        tx = tx[1:]
        yield f"{int(t == 0)}{int(t in packets)}{packet}{pre}{tag:012b}{int(failed)}{post}"


BENCH = r"""
module bench;
    localparam D=`DISTANCE,N=`SAMPLES,C=`CAPACITY,P=6*(D*D-1);
    localparam I=2+14+P, OLD=2+6+16+P+12, NEW=1+1+6+2+8+5+5+4+1+1;
    logic clk=0,rst=1,din,finish;
    logic [13:0] signs;
    logic [P-1:0] new_carry;
    wire [P-1:0] carry;
    wire [7:0] read_id,write_id,size,position;
    wire [(C<2?1:$clog2(C))-1:0] read_slot,write_slot;
    wire [$clog2(C+1)-1:0] occupancy;
    assign read_id=read_slot;
    assign write_id=write_slot;
    assign size=occupancy;
    wire [5:0] active,code,first,second;
    wire [4:0] frame_x,frame_z;
    wire [3:0] checks;
    wire push,start,fault,done,dout,dispatch,bus_valid,bus_bit;
    wire [OLD-1:0] before_edge={push,start,active,write_id,read_id,carry,
                                start ? {first,second} : 12'b0};
    wire [NEW-1:0] after_edge={fault,dispatch,code,bus_valid,bus_bit,size,
                               frame_x,frame_z,checks,done,dout};
    reg [I+OLD+NEW-1:0] vectors [0:N-1];
    reg [OLD-1:0] expected_before;
    reg [NEW-1:0] expected_after;
    integer i;
`ifdef BUFFER
    localparam W=14*(D+1), M=9*D*D+10*D-4, K=12*(D*D-1), B=$clog2(K+1), L=`LAPS;
    reg [M-1:0] samples [0:N-1];
    reg [K+B-1:0] rows [0:(W+D)*L-1];
    reg [13:0] packets [0:L-1];
    wire [K-1:0] detectors;
    wire [15:0] count;
    wire [13:0] packet, raw;
    wire [(W+D)*K-1:0] window_data;
    wire [(W+D)*B-1:0] window_sizes;
    integer j, ordinal=0;
    walk_meter meter(.valid(active!=63),.code(active),.step(position),.bits(samples[i]),.*);
    walk_pressure_buffer #(.D(D),.CAPACITY(C)) storage(.*);
    initial begin
        $readmemh("reports.txt",samples);
        $readmemh("rows.txt",rows);
        $readmemh("packets.txt",packets);
    end
`endif
    walk_pressure #(.D(D),.CAPACITY(C),.HIGH_WATER(`STOP),.MAX_LAPS(`MAXIMUM)) dut(.*);
    initial begin
        $readmemb("input.txt",vectors);
        #1 clk=1; #1 clk=0; #1 rst=0;
        for (i=0;i<N;i=i+1) begin
            {din,finish,signs,new_carry,expected_before,expected_after}=vectors[i];
            #1;
            if (before_edge!==expected_before)
                $fatal(1,"pre edge %0d got %b want %b",i,before_edge,expected_before);
`ifdef BUFFER
            if (start || finish) begin
                if (raw!==packets[ordinal])
                    $fatal(1,"edge %0d window %0d raw %b want %b",i,ordinal,raw,packets[ordinal]);
                for (j=0;j<W+D;j=j+1) begin
                    if ({window_sizes[j*B+:B],window_data[j*K+:K]}!==rows[ordinal*(W+D)+j])
                        $fatal(1,"edge %0d window %0d row %0d got %h want %h",i,ordinal,j,
                            {window_sizes[j*B+:B],window_data[j*K+:K]},rows[ordinal*(W+D)+j]);
                end
                if (finish) ordinal=ordinal+1;
            end
`endif
            clk=1; #1;
            if (fault!==expected_after[NEW-1] || (!fault && after_edge!==expected_after))
                $fatal(1,"post edge %0d got %b want %b",i,after_edge,expected_after);
            clk=0; #1;
        end
`ifdef BUFFER
        if (ordinal!=L) $fatal(1,"incomplete detector stream");
`endif
        $display("checked %0d edges",N);
        $finish;
    end
endmodule
"""


def _records(temp, r, recording, edges):
    """Drive physical reports and check the independently reconstructed windows."""
    from php.walk_meter_rtl import _key, emit, layout, rows
    from php.walk_syndrome import _plan

    d, w = r["d"], r["width"]
    k = layout(d)[1]
    Path(temp, "meter.sv").write_text(emit(d))
    samples = ["0"] * w
    with Path(temp, "rows.txt").open("w") as stream, Path(temp, "packets.txt").open("w") as packets:
        for j, q in enumerate(recording):
            t = q["template"]
            packed = int.from_bytes(bytes.fromhex(q["packed"]), "little")
            for length, _ in rows(d, t):
                samples.append(f"{packed & ((1 << length) - 1):x}")
                packed >>= length
            if packed:
                raise ValueError("measurement record too wide")
            if t == "PARK":
                continue
            first = _plan(d, *_key(t))
            lengths = [len(x.labels) for x in first.rounds]
            following = r["trace"][j]["following"]
            if following in ("PARK", None):
                lengths += [d * d - 1 if following else 0] * d
            else:
                lengths += [len(x.labels) for x in _plan(d, *_key(following)).rounds[:d]]
            events = q["events"]
            if sum(lengths) != len(events) or len(lengths) != w + d:
                raise ValueError("incorrect detector rows")
            offset = 0
            for length in lengths:
                word = sum(int(b) << i for i, b in enumerate(events[offset : offset + length]))
                print(f"{(length << k) | word:x}", file=stream)
                offset += length
            print(f"{sum(b << i for i, b in enumerate(q['raw'])):x}", file=packets)
    samples += ["0"] * (edges - len(samples))
    Path(temp, "reports.txt").write_text("\n".join(samples) + "\n")


def _simulate(r, branches, recording=None):
    with TemporaryDirectory() as temp:
        with Path(temp, "input.txt").open("w") as stream:
            for n, row in enumerate(_vectors(r, branches, recording), 1):
                print(row, file=stream)
        Path(temp, "bench.sv").write_text(BENCH)
        extra = []
        if recording is not None:
            _records(temp, r, recording, n)
            extra = ["-DBUFFER", f"-DLAPS={r['laps']}", "meter.sv"]
        for cmd in [
            [
                IVERILOG,
                "-g2012",
                "-Wall",
                "-s",
                "bench",
                "-o",
                "sim",
                f"-DSAMPLES={n}",
                f"-DDISTANCE={r['d']}",
                f"-DCAPACITY={r['capacity']}",
                f"-DSTOP={r['high_water']}",
                f"-DMAXIMUM={r['max_laps']}",
                *extra,
                str(RTL),
                "bench.sv",
            ],
            [VVP, "sim"],
        ]:
            p = subprocess.run(cmd, cwd=temp, text=True, capture_output=True, timeout=180)
            if p.returncode:
                raise AssertionError(p.stdout + p.stderr)
        if f"checked {n} edges" not in p.stdout:
            raise AssertionError("simulation incomplete")
        return n


def _replay(report, service, endpoints):
    d = report["d"]
    trace = report["first"]["trace"]
    bits = [int(q["template"] == "S") for q in trace if q["template"] in ("S", "DUMP")]
    bits.append(int(report["first"]["accepted"]))
    recording = [
        dict(q, carry=c, events=events)
        for q, (c, events) in zip(
            (x for x in trace if x["template"] != "PARK"), endpoints, strict=True
        )
    ]
    if trace[-1]["template"] == "PARK":
        recording.append(trace[-1])
    return _simulate(schedule(d, service, branches=bits), bits, recording)


def exercise(d, decoder, scenario, shots=1, p=0.0001, seed=420, service=None, record=None):
    from php.walk_blind import verify
    from php.walk_noisy import Machine, attempt

    report = None
    if record is not None:
        report = json.loads(record.read_text())
        d, p, decoder = report["d"], report["p"], report["decoder"]
        if service is None:
            service = report.get("service")
    if service is None:
        service = examples(d)[scenario]
    else:
        scenario = "fixed" if isinstance(service, int) else "recorded"
    plan = requests(d, service)
    base = Machine
    config = {}
    if decoder in ("offers", "local-walk"):
        from php.walk_offers import LocalMachine, LocalWalkingMachine

        base = LocalMachine if decoder == "offers" else LocalWalkingMachine
        if report is not None:
            params = report.get("resources", {})
            config = {
                "refine": 0,
                **{
                    k: params[k]
                    for k in ("steps", "passes", "radius", "refine", "near")
                    if k in params
                },
            }
    elif decoder != "matching":
        raise ValueError("unsupported replay decoder")
    if report is None:
        engine = base(d, p, p / 10, seed, raw=True)
        report = attempt(engine, shots, seed, 0.001, capture=True, requests=plan)
        del engine
    endpoints = []

    class Blind(base):
        def decode(self, key, following, events, out):
            if following == ("WAIT", True, "T"):
                following = ("WAIT", False, "T")
            predicted = super().decode(key, following, events, out)
            endpoints.append(
                (sum(int(b) << i for i, b in enumerate(predicted[0, 14:][::-1])), events[0])
            )
            return predicted

    verify(report, Blind(d, p, report["idle"], 0, **config), requests=plan)
    count = _replay(report, service, endpoints)
    return dict(
        scenario=scenario,
        service=service,
        edges=count,
        window_bits=sum(len(x) for _, x in endpoints),
        accepted_replay=report["first"]["accepted"],
        **{
            k: v for k, v in report.items() if k not in ("first", "service", "scenario", "pressure")
        },
    )


@unittest.skipUnless(HAVE, "needs walking packages")
class PressureTests(unittest.TestCase):
    def test_source(self):
        for d in (3, 5, 7):
            self.assertEqual(verify_source(d)["margin"], 3 * d + 5)

    def test_timing(self):
        for d in (3, 5, 7):
            width = 14 * (d + 1)
            for name, n in (
                ("last_on_time", 124),
                ("one_late", 140),
                ("half_lap", 155),
                ("burst", 185),
            ):
                r = schedule(d, examples(d)[name])
                self.assertTrue(r["ok"])
                self.assertEqual(r["laps"], n)
                self.assertEqual(sum(x["template"] == "WAIT+Y" for x in r["trace"]), 15)
                previous = -1
                for j, row in enumerate(r["trace"], 1):
                    self.assertEqual(row["ready"], (j + 1) * width + d)
                    self.assertEqual(row["start"], max(row["ready"], previous + 1))
                    self.assertEqual(row["commit"], row["start"] + row["service"])
                    previous = row["commit"]
                self.assertEqual(r["response"], previous + 1)
            self.assertEqual(schedule(d, 2 * width)["fault"]["kind"], "overflow")
            self.assertEqual(
                schedule(d, width - 1, high_water=1, max_laps=24)["fault"]["kind"], "timeout"
            )

    def test_program(self):
        for n, key in ((1, "last_on_time"), (2, "one_late")):
            self.assertEqual(requests(5, examples(5)[key]), list(sequence(slack=n)))
        with self.assertRaises(ValueError):
            requests(5, {"*": 30, "DUMP": 31})
        with self.assertRaises(ValueError):
            requests(5, lambda i, a, b: 1 if b == "REJECT" else 2)
        with self.assertRaises(ValueError):
            requests(5, 168)

    @unittest.skipUnless(IVERILOG and VVP, "needs Icarus")
    def test_rtl(self):
        branches = [i % 2 for i in range(16)]
        for name, opts in [
            ("one_late", {}),
            ("burst", dict(capacity=3)),
            ("overload", {}),
            ("last_on_time", dict(max_laps=16)),
            ("last_on_time", dict(capacity=1, high_water=1)),
        ]:
            with self.subTest(name=name, options=opts):
                r = schedule(3, examples(3)[name], branches=branches, **opts)
                _simulate(r, branches)
        branches[-1] = 0
        r = schedule(3, lambda n, a, b: 5 + n * 131 % 89, branches=branches)
        self.assertTrue(r["ok"])
        _simulate(r, branches)
        # A full FIFO can retire and enqueue on the very same edge.
        r = schedule(3, {"INIT": 56, "*": 8}, capacity=1, high_water=1, branches=branches)
        self.assertEqual(r["trace"][0]["commit"], r["trace"][1]["ready"])
        self.assertEqual(r["pressure_waits"], 1)
        _simulate(r, branches)

    @unittest.skipUnless(IVERILOG and VVP, "needs Icarus")
    def test_noisy_packets(self):
        self.assertGreater(exercise(3, "matching", "burst")["edges"], 185 * 56)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-d", type=int, choices=(3, 5, 7), default=3)
    parser.add_argument("--decoder", choices=("matching", "offers", "local-walk"), default="offers")
    parser.add_argument(
        "--scenario", choices=("last_on_time", "one_late", "half_lap", "burst"), default="burst"
    )
    parser.add_argument("--shots", type=int, default=1)
    parser.add_argument("--record", type=Path, help="replay a saved raw job instead of sampling")
    parser.add_argument(
        "--service", type=int, help="use constant rounds per window instead of a scenario"
    )
    parser.add_argument("--p", type=float, default=0.0001)
    parser.add_argument("--seed", type=int, default=420)
    print(json.dumps(exercise(**vars(parser.parse_args())), indent=2))
