"""Check the factory meter, including optional full noisy traces.

    python -m tests.test_walk_meter_rtl build/noisy/graph3.json build/noisy/graph5.json
"""
import argparse
from importlib.util import find_spec
import json
from pathlib import Path
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    import numpy as np
    from php.walk_bus import opcode
    from php.walk_faults import _effects
    from php.walk_lap import compile_lap
    from php.walk_meter_rtl import NARROW_TEMPLATES, TEMPLATES, _key, emit, layout, rows
    from php.walk_noisy import Machine, attempt
    from php.walk_program import sequence
    from php.walk_syndrome import _plan

IVERILOG = which("iverilog")
VVP = which("vvp")


def _value(bits):
    return int.from_bytes(np.packbits(bits, bitorder="little").tobytes(), "little")


def _expected(d, name, bits):
    """Use full-record indices instead of the hardware shift register."""
    if name == "PARK":
        last = 0
        for chunk in bits.reshape(d, -1):
            word = _value(chunk)
            yield chunk, word ^ last, 0, len(chunk)
            last = word
        return
    key = _key(name)
    plan = _plan(d, *key)
    code = compile_lap(d, *key)
    changes = np.zeros(len(bits), dtype=np.uint16)
    for k, _, terms, _ in _effects(key[0], code.signs, key[1]):
        np.bitwise_xor.at(changes, terms, bits[terms].astype(np.uint16) << k)
    packet = 0
    for g in plan.rounds:
        chunk = bits[g.start:g.stop]
        packet ^= int(np.bitwise_xor.reduce(changes[g.start:g.stop], initial=0))
        window = np.append(bits[g.oldest:g.stop], np.uint8(0))
        flags = np.bitwise_xor.reduce(window[g.terms], axis=1) ^ g.expected
        yield chunk, _value(flags), packet, len(flags)


def _vectors(d, trace=None):
    m, k = layout(d)
    inputs = "x"*(14+m)
    previous = "0"*(k+30)
    yield "10"+inputs+previous
    rng = np.random.default_rng(811)
    stream = trace or [dict(template=t) for t in TEMPLATES]
    for item in stream:
        name = item["template"]
        code = TEMPLATES.index(name) if name == "PARK" else opcode(name)
        size = sum(n for n, _ in rows(d, name))
        if trace:
            data = np.frombuffer(bytes.fromhex(item["packed"]), dtype=np.uint8)
            if data.size != (size+7)//8:
                raise ValueError("wrong physical record size")
            bits = np.unpackbits(data, bitorder="little")[:size]
        else:
            bits = rng.integers(2, size=size, dtype=np.uint8)
        for t, (chunk, flags, packet, count) in enumerate(_expected(d, name, bits)):
            if not trace and t % 11 == 3:
                yield "00"+inputs+previous
            pad = "x"*(m-len(chunk))
            raw = f"{_value(chunk):0{len(chunk)}b}" if len(chunk) else ""
            previous = f"{flags:0{k}b}{packet:014b}{count:016b}"
            yield f"01{code:06b}{t:08b}{pad}{raw}{previous}"
        if trace and packet != _value(np.array(item["raw"], dtype=np.uint8)):
            raise ValueError(f"recorded packet mismatch in {name}")


BENCH = r"""
module bench;
    localparam integer N=`SAMPLES, M=`INPUTS, K=`OUTPUTS;
    logic clk=0, rst, valid;
    logic [5:0] code;
    logic [7:0] step;
    logic [M-1:0] bits;
    wire [K-1:0] detectors;
    wire [13:0] packet;
    wire [15:0] count;
    walk_meter dut (.*);
    logic [K+29:0] expected;
    logic [M+K+45:0] vectors [0:N-1];
    integer i;
    initial begin
        $readmemb("vectors.txt", vectors);
        for (i=0; i<N; i=i+1) begin
            {rst,valid,code,step,bits,expected}=vectors[i];
            #1 clk=1;
            #1;
            if ({detectors,packet,count} !== expected)
                $fatal(1,"edge %0d op %0d step %0d got %b expected %b",i,code,step,
                       {detectors,packet,count},expected);
            clk=0;
        end
        $display("verified %0d samples",N);
        $finish;
    end
endmodule
"""


def check(d, trace=None, mapped=False):
    m, k = layout(d)
    narrow = any(item["template"] in NARROW_TEMPLATES for item in (trace or ()))
    vectors = list(_vectors(d, trace))
    with TemporaryDirectory() as tmp:
        text = "\n".join(vectors)+"\n"
        if mapped:
            text = text.replace("x", "0")
            suffix = "-narrow" if narrow else ""
            src = str(Path(f"build/walk-rtl/meter{d}{suffix}.v").resolve())
        else:
            src = "meter.sv"
            Path(tmp, src).write_text(emit(d, narrow=narrow))
        Path(tmp, "vectors.txt").write_text(text)
        Path(tmp, "bench.sv").write_text(BENCH)
        for cmd in ([IVERILOG, "-g2012", "-Wall", "-s", "bench", "-o", "sim",
                     f"-DSAMPLES={len(vectors)}", f"-DINPUTS={m}", f"-DOUTPUTS={k}",
                     src, "bench.sv"], [VVP, "sim"]):
            r = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=240)
            if r.returncode:
                raise AssertionError(r.stdout+r.stderr)
        if f"verified {len(vectors)} samples" not in r.stdout:
            raise AssertionError("incomplete simulation")
    return len(vectors)


@unittest.skipUnless(HAVE and IVERILOG and VVP, "requires walking packages and Icarus")
class MeterTests(unittest.TestCase):
    def test_all_templates(self):
        self.assertGreater(check(3), 23*56+3)

    def test_parallel_dock_reports(self):
        self.assertEqual(TEMPLATES.index("PARK"), 23)
        self.assertEqual([opcode(name) for name in NARROW_TEMPLATES], [25, 29, 31])
        requests = sequence(macro="NARROW", overlap=True)
        machine = Machine(3, 0.0001, 0.00001, 42, raw=True)
        job = attempt(machine, 1, 42, requests=requests, capture=True)
        first = job["first"]
        self.assertTrue(set(NARROW_TEMPLATES) <= {lap["template"] for lap in first["trace"]})
        self.assertGreater(job["events"], 0)
        # Reset, 50 physical laps and the receiver's three rows on acceptance.
        self.assertEqual(check(3, first["trace"]), 1 + 50*56 + 3*int(first["accepted"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path, nargs="+")
    parser.add_argument("--mapped", action="store_true")
    args = parser.parse_args()
    for path in args.paths:
        shot = json.loads(path.read_text())
        edges = check(shot["d"], shot["first"]["trace"], args.mapped)
        print(f"{path} verified {edges} edges", flush=True)
