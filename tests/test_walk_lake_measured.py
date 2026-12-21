"""Feed actual randomized Stim measurements into the two physical adapters."""

import subprocess
import unittest
from importlib.util import find_spec
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

RTL = Path(__file__).resolve().parents[1] / "rtl"
HAVE = all(find_spec(name) for name in ("stim", "numpy", "pymatching"))
D, SLOT = 7, 8
P = D + 1
M = 28 * P**2
CIRCUMFERENCE = 14 * P


def history(basis, column, phase):
    """Separate the preparations, joints and reads in the walking CX tile."""
    from php.walk_tile import _compile, _correction, _outputs, _windows

    def place(i):
        # Put the two top slots in W, their ancillas in D.
        return (1 + i // 2) * 7 + (column + i % 2) % 7

    windows, controls = [], []

    def issue(kind, operands, duration):
        ops = sum(
            (a + (b << 5) + (s << 10)) << (12 * k)
            for k, (a, b, s) in enumerate(operands)
        )
        controls.extend(
            (remaining, kind, len(operands), ops)
            for remaining in range(duration, 0, -1)
        )

    top = [(place(i), 0, "ZX".index(basis)) for i in (0, 1)]
    issue(0, top, SLOT)
    for pairs, prep, read in _windows("CX"):
        if prep:
            windows.append(([], prep, {}, SLOT))
            issue(0, [(place(i), 0, "ZX".index(b)) for i, b in prep.items()], SLOT)
        if pairs:
            windows.extend([(pairs, {}, {}, SLOT), ([], {}, {}, SLOT)])
            issue(
                1,
                [(place(i), place(j), int(j == i + 2)) for i, j, _ in pairs],
                2 * SLOT,
            )
        if read:
            windows.extend([([], {}, read, SLOT), ([], {}, {}, SLOT)])
            issue(
                2,
                [(place(i), 0, "ZX".index(b)) for i, (b, _) in read.items()],
                2 * SLOT,
            )
    # Close both outputs on the last edge. The terminal transversal
    # measurements of the scored tile fit the last readout's low plane.
    issue(2, top, 2 * SLOT)
    tile = _compile(
        D,
        labels="AB",
        windows=windows,
        before=SLOT,
        after=SLOT,
        basis=basis,
        correction=lambda m: _correction("CX", m),
        outputs=lambda i, b: _outputs("CX", i, b),
        phase=phase,
        offset=2 * P * column,
        circumference=CIRCUMFERENCE,
        timed_windows=True,
        css_check=True,
    )
    assert len(controls) == tile.rounds + SLOT
    return tile, controls


def report_pin(x, y, now):
    """Physical qubit coordinates are on the doubled checkerboard."""
    assert x % 2 == y % 2
    col, i = divmod(x // 2, P)
    row, j = divmod(y // 2, P)
    plane = (x - now) % 2
    return plane * M + ((7 * (1 + row) + col) * P + i) * P + j


def detector_site(x, y, s, now):
    """Map Stim's detector annotation onto one physical decoder bank."""
    # A destructive detector compares the *output* check of this step.
    # Otherwise the center belongs to the unshifted input rectangle.
    frame = now + (x - now) % 2
    assert y % 2 == frame % 2
    col, x = divmod(((x - frame) % CIRCUMFERENCE) // 2, P)
    row, y = divmod(y // 2, P)
    assert s == (x + y) % 2
    u, v = (y, x) if s else (x, y)
    if u == 0:
        # Fold the facing edges of the joint by XOR on the high lip.
        u = D
        row -= s
        col -= 1 - s
    bank = 7 * (1 + row) + (col + now // (2 * P)) % 7
    return ((2 * bank + s) * D + u - 1) * (P // 2) + v // 2


def vectors(basis, column, phase):
    from php.walk_decode import with_noise

    tile, controls = history(basis, column, phase)
    circuit = tile.circuit
    # This converter directly evaluates the parity declarations emitted
    # by the gate compiler, independently of the readout masks in RTL.
    converter = circuit.compile_m2d_converter(skip_reference_sample=True)
    last = tile.rounds - 1
    wires = []
    for t, (x, y) in tile.measurements:
        t = min(t, last)
        wires.append((t, report_pin(x, y, phase + t)))
    assert len(set(wires)) == circuit.num_measurements
    sites = []
    for i, coord in circuit.get_detector_coordinates().items():
        x, y, t, s = map(int, coord)
        t = min(t, last)
        assert i == len(sites)
        sites.append((t, detector_site(x, y, s, phase + t)))
    assert len(sites) == circuit.num_detectors
    for noise in (0, 0.01):
        source = with_noise(circuit, noise) if noise else circuit
        measurements = source.compile_sampler(seed=987 + phase).sample(shots=2)
        detectors = converter.convert(
            measurements=measurements, separate_observables=True
        )[0]
        # Even a noiseless history has thousands of random raw results.
        assert (measurements[0] != measurements[1]).any()
        assert bool(detectors.any()) == bool(noise)
        for sample, syndrome in zip(measurements, detectors, strict=True):
            reports = [0] * len(controls)
            hits = [0] * len(controls)
            for m in sample.nonzero()[0]:
                t, pin = wires[m]
                reports[t] |= 1 << pin
            for i in syndrome.nonzero()[0]:
                t, site = sites[i]
                hits[t] ^= 1 << site
            for t, (remaining, kind, count, ops) in enumerate(controls):
                yield f"{int(t == 0)} {phase + t} {remaining} {kind} {count} {ops:x} {reports[t]:x} {hits[t]:x}\n"


BENCH = """
module bench #(parameter D=7,SLOT=8,ROWS=1,M=28*(D+1)**2,K=28*D*(D+1));
    reg clk=0,rst=0,accept=0,walk=1;
    reg [31:0] now;
    reg [9:0] remaining;
    reg [1:0] kind;
    reg [3:0] count;
    reg [95:0] ops;
    reg [2*M-1:0] reports;
    wire [2*M-1:0] pins;
    wire [K-1:0] hits;
    reg [K-1:0] expected;
    wire pending;
    walk_lake_readout #(.D(D),.SLOT(SLOT)) readout(.*);
    walk_lake_pins #(.D(D),.SLOT(SLOT)) comparisons(.*);
    task pulse;
        begin #1; clk=1; #1; clk=0; #1; end
    endtask
    integer fd,row,i;
    initial begin
        fd=$fopen("vectors","r");
        for(row=0;row<ROWS;row=row+1) begin
            if($fscanf(fd,"%d %d %d %d %d %h %h %h",
                rst,now,remaining,kind,count,ops,reports,expected)!=8)
                $fatal(1,"short vectors");
            if(rst) begin
                if(row>0 && pending!==0) $fatal(1,"undrained history");
                accept=0; pulse(); rst=0;
            end
            accept=1;
            #1;
            if(hits!==expected) begin
                for(i=0;i<K;i=i+1) if(hits[i]!==expected[i])
                    $fatal(1,"row=%0d t=%0d kind=%0d remaining=%0d bit=%0d got %b expected %b",
                        row,now,kind,remaining,i,hits[i],expected[i]);
            end
            pulse();
        end
        if(pending!==0) $fatal(1,"undrained final history");
        $display("verified %0d comparisons",ROWS);
    end
endmodule
"""


@unittest.skipUnless(
    HAVE and which("iverilog") and which("vvp"), "walk extras and Icarus"
)
class MeasuredTests(unittest.TestCase):
    def test_stim_raw_measurements(self):
        # W6-W0 wraps. The second circuit includes W5-D5 and reverses gait.
        rows = [*vectors("Z", 6, 0), *vectors("X", 4, 1)]
        with TemporaryDirectory() as tmp:
            Path(tmp, "vectors").write_text("".join(rows))
            Path(tmp, "bench.sv").write_text(BENCH)
            subprocess.run(
                [
                    "iverilog",
                    "-g2012",
                    "-Wall",
                    "-s",
                    "bench",
                    f"-Pbench.D={D}",
                    f"-Pbench.SLOT={SLOT}",
                    f"-Pbench.ROWS={len(rows)}",
                    "-o",
                    "sim",
                    RTL / "walk_lake_readout.sv",
                    RTL / "walk_lake_pins.sv",
                    "bench.sv",
                ],
                cwd=tmp,
                check=True,
            )
            result = subprocess.run(
                ["vvp", "sim"], cwd=tmp, check=False, capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn(f"verified {len(rows)} comparisons", result.stdout)
