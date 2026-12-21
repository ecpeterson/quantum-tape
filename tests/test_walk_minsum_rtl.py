"""Connected detector cells, programmable edge costs and padded lanes.

    python -m tests.test_walk_minsum_rtl
    python -m tests.test_walk_minsum_rtl --mapped
    python -m tests.test_walk_minsum_rtl --window 3 5 7
    python -m tests.test_walk_minsum_rtl --window 3 --all-windows --shots 8 --mapped

The --window mode wires both offer and exchange cells. The default
operation is T followed by WAIT+Y. --all-windows replays all 18 resident
command pairs. Each case checks the selected edges and full correction at
the end of voting and after each of two partner exchanges.

The min-sum bench connects four detector vertices. Port 0
terminates at a boundary and ports 1..3 each see a different neighbor's
previous outgoing message. The remaining ports can mimic distant parts
of a larger graph by driving arbitrary legal input messages. Every update,
hold and restart is compared with an independent integer implementation.

The sparse offer bench connects all nine nodes directly. Test mutual
votes, ties, all-zero offers and pruning after message updates stop.
"""

import argparse
import subprocess
import unittest
from importlib.util import find_spec
from pathlib import Path
from random import Random
from shutil import which
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
IVERILOG = which("iverilog")
VVP = which("vvp")
N = 4


def _peer(v, port, degree):
    # Vertex v looks at v+port via lane port. The reverse lane is N-port.
    return ((v + port) % N) * degree + N - port


def _pack(values, bits=1):
    return "".join(f"{x % (1 << bits):0{bits}b}" for x in reversed(values))


def _vectors(degree, width, damp, mapped):
    rng = Random(921)
    total = N * degree
    cap = (1 << (width - 1)) - 1
    other = {v * degree + i: _peer(v, i, degree) for v in range(N) for i in range(1, N)}
    assert all(other[j] == i for i, j in other.items())

    def incoming(out, external):
        return [out[other[i]] if i in other else external[i] for i in range(total)]

    def select_cost():
        return rng.choice((1, 2, cap, cap // 2, rng.randint(1, cap)))

    covered = set()
    for trial in range(36):
        # Sweep all 16 syndromes on a loopy, equal-cost graph first.
        # Include a fully disabled row and one-ended constraints.
        valid = [False] * total
        weights = [0] * total
        for i in range(total):
            if other.get(i, i) < i:
                continue
            j = other.get(i, i)
            if trial < 16:
                enabled = i % degree < N
            elif trial == 16:
                enabled = False
            elif trial == 17:
                enabled = i % degree == 0
            else:
                enabled = rng.randrange(4) > 0
            valid[i] = valid[j] = enabled
            if enabled:
                weights[i] = weights[j] = cap // 2 if trial < 16 else select_cost()
        hits = [(trial >> v) & 1 for v in range(N)]
        out = [0] * total
        for tick in range(11):
            init = int(tick == 0)
            step = int(tick not in (3, 7))
            ext = [
                w if i % degree == 0 else rng.choice((-cap, -1, 0, cap, rng.randint(-cap, cap)))
                for i, w in enumerate(weights)
            ]
            if init:
                out = weights.copy()
            elif step:
                m = incoming(out, ext)
                nxt = [0] * total
                for i, w in enumerate(weights):
                    if not valid[i]:
                        continue
                    v = i // degree
                    inputs = [
                        m[j] for j in range(v * degree, (v + 1) * degree) if j != i and valid[j]
                    ]
                    sign = (hits[v] + sum(x < 0 for x in inputs)) % 2
                    extrinsic = min(map(abs, inputs), default=cap) * (-1 if sign else 1)
                    if w + extrinsic > cap:
                        covered.add("clip")
                    proposal = min(cap, max(-cap, w + extrinsic))
                    avg = out[i] + proposal
                    if avg < 0 and avg % 2:
                        covered.add("negative half")
                    nxt[i] = avg // 2 if damp else proposal
                out = nxt
            m = incoming(out, ext)
            edges = [int(valid[i] and out[i] + m[i] < weights[i]) for i in range(total)]
            assert all(edges[i] == edges[j] for i, j in other.items())
            if any(valid[i] and out[i] + m[i] == weights[i] for i in range(total)):
                covered.add("tie")
            if any(edges[i] for i in other):
                covered.add("internal")
            if any(edges[v * degree] for v in range(N)):
                covered.add("boundary")
            residual = [(hits[v] + sum(edges[v * degree : (v + 1) * degree])) % 2 for v in range(N)]

            # Poison unused data on the RTL. Mapping can optimize X states.
            def bus(xs):
                return "".join(
                    _pack([xs[i]], width) if valid[i] or mapped else "x" * width
                    for i in reversed(range(total))
                )

            yield (
                str(init)
                + str(step)
                + _pack(hits)
                + _pack(valid)
                + bus(weights)
                + bus(ext)
                + _pack(out, width)
                + _pack(edges)
                + _pack(residual)
            )
    assert covered == {"clip", "negative half", "tie", "internal", "boundary"}, covered


def _bench(degree, width, cycles, mapped):
    wires = []
    for v in range(N):
        for port in range(degree):
            i = (v * degree + port) * width
            if 1 <= port < N:
                source = f"outgoing[{_peer(v, port, degree) * width}+:W]"
            else:
                source = f"external_in[{i}+:W]"
            wires.append(f"    assign incoming[{i}+:W] = {source};")
    inputs = "\n".join(wires)
    params = "" if mapped else "#(.DEG(D),.WIDTH(W),.DAMP(`DAMP))"
    # LUTs evaluate as X when any input is X, even if init masks it.
    # Simulate one arbitrary binary power-up state in the mapped case.
    power_up = "initial dut.outgoing = (v%2) ? '1 : '0;" if mapped else ""
    return f"""
module bench;
    localparam integer D={degree}, W={width}, N={N}, CYCLES={cycles};
    localparam integer P=D*N, B=P*W;
    logic clk=0, init, step;
    logic [N-1:0] hits, expected_residual;
    logic [P-1:0] valid, expected_edges;
    logic [B-1:0] weight, external_in, expected_out;
    wire [B-1:0] incoming, outgoing;
    wire [P-1:0] selected;
    wire [N-1:0] residual;
    logic [2+2*N+2*P+3*B-1:0] vectors [0:CYCLES-1];
{inputs}
    for (genvar v=0; v<N; v=v+1) begin : tile
        walk_minsum {params} dut (
           .clk(clk), .init(init), .step(step), .hit(hits[v]),
           .valid(valid[v*D+:D]), .weight(weight[v*D*W+:D*W]),
           .incoming(incoming[v*D*W+:D*W]), .outgoing(outgoing[v*D*W+:D*W]),
           .selected(selected[v*D+:D]), .residual(residual[v])
        );
        {power_up}
    end
    integer i;
    initial begin
        $readmemb("vectors.txt",vectors);
        for(i=0; i<CYCLES; i=i+1) begin
            {{init,step,hits,valid,weight,external_in,expected_out,expected_edges,expected_residual}}=vectors[i];
            #1 clk=1; #1;
            if(outgoing!==expected_out) $fatal(1,"clock %0d messages %h expected %h",i,outgoing,expected_out);
            if(selected!==expected_edges) $fatal(1,"clock %0d edges %h expected %h",i,selected,expected_edges);
            if(residual!==expected_residual) $fatal(1,"clock %0d residual %h expected %h",i,residual,expected_residual);
            #1 clk=0;
        end
        $display("verified %0d clocks",CYCLES);
        $finish;
    end
endmodule
"""


def _offer_ports(d):
    """One lane per other node, using cyclic priority in a complete graph."""
    n = d + 1
    return [((v + i + 1) % n) * d + d - 1 - i for v in range(n) for i in range(d)]


def _offer_vectors(d, width, damp, mapped):
    rng = Random(1141)
    n = d + 1
    rev = _offer_ports(d)
    size = len(rev)
    assert all(rev[j] == i for i, j in enumerate(rev))
    cap = (1 << width) - 1
    coverage = set()
    for trial in range(32):
        gain = [0] * size
        active = [False] * size
        for i, j in enumerate(rev):
            if i < j:
                gain[i] = gain[j] = cap if trial < 4 else rng.choice((1, cap, rng.randint(1, cap)))
                # Complete graph with cyclic ties, empty graph, one edge, path.
                if trial < 4:
                    enabled = (True, False, i == 0, j // d == i // d + 1)[trial]
                else:
                    enabled = rng.randrange(4) > 0
                active[i] = active[j] = enabled
        previous = None
        for tick in range(11 + n // 2):
            init = int(tick == 0)
            step = int(tick < 11 and tick != 3)
            if init:
                messages = [w if active[i] else 0 for i, w in enumerate(gain)]
            elif step:
                nxt = [0] * size
                for i, w in enumerate(gain):
                    if active[i]:
                        start = i // d * d
                        best = max(
                            (
                                messages[rev[j]]
                                for j in range(start, start + d)
                                if active[j] and j != i
                            ),
                            default=0,
                        )
                        proposal = max(0, w - best)
                        nxt[i] = (messages[i] + proposal) // 2 if damp else proposal
                messages = nxt
            offers = [messages[j] for j in rev]
            votes = [False] * size
            for v in range(n):
                ports = [i for i in range(v * d, (v + 1) * d) if active[i]]
                if ports:
                    best = max(ports, key=lambda i: offers[i])
                    votes[best] = True
                    if not offers[best]:
                        coverage.add("zero")
            selected = [int(votes[i] and votes[j]) for i, j in enumerate(rev)]
            if all(active) and not any(selected):
                coverage.add("cyclic")
            if previous is not None and any(selected):
                coverage.add("rematch")
            costs = "".join(
                _pack([gain[i]], width) if active[i] or mapped else "x" * width
                for i in reversed(range(size))
            )
            yield (
                str(init)
                + str(step)
                + _pack(active)
                + costs
                + _pack(messages, width)
                + _pack(votes)
                + _pack(selected)
            )
            if tick >= 10:
                matched = {i // d for i, x in enumerate(selected) if x}
                active = [
                    active[i] and i // d not in matched and j // d not in matched
                    for i, j in enumerate(rev)
                ]
                previous = matched
    assert coverage == {"zero", "cyclic", "rematch"}, coverage


def _offer_bench(d, width, mapped, cycles):
    params = "" if mapped else "#(.DEG(D),.WIDTH(W),.DAMP(`DAMP))"
    power_up = "initial dut.outgoing = (v%2) ? '1 : '0;" if mapped else ""
    wiring = "\n".join(
        f"    assign incoming[{i}*W+:W] = outgoing[{j}*W+:W]; assign remote_vote[{i}] = vote[{j}];"
        for i, j in enumerate(_offer_ports(d))
    )
    return f"""
module bench;
    localparam integer D={d}, W={width}, N=D+1, CYCLES={cycles};
    localparam integer P=D*N, B=P*W;
    logic clk=0, init, step;
    logic [P-1:0] valid, expected_edges, expected_vote;
    logic [B-1:0] gain, expected_out;
    wire [B-1:0] incoming, outgoing;
    wire [P-1:0] selected, vote, remote_vote;
    logic [2+3*P+2*B-1:0] vectors [0:CYCLES-1];
{wiring}
    for (genvar v=0; v<N; v=v+1) begin : tile
        walk_offer {params} dut (
           .clk(clk), .init(init), .step(step), .valid(valid[v*D+:D]),
           .gain(gain[v*D*W+:D*W]), .incoming(incoming[v*D*W+:D*W]),
           .remote_vote(remote_vote[v*D+:D]), .outgoing(outgoing[v*D*W+:D*W]),
           .selected(selected[v*D+:D]), .vote(vote[v*D+:D])
        );
        {power_up}
    end
    integer i;
    initial begin
        $readmemb("vectors.txt",vectors);
        for(i=0; i<CYCLES; i=i+1) begin
            {{init,step,valid,gain,expected_out,expected_vote,expected_edges}}=vectors[i];
            #1 clk=1; #1;
            if(outgoing!==expected_out) $fatal(1,"clock %0d messages %h expected %h",i,outgoing,expected_out);
            if(vote!==expected_vote) $fatal(1,"clock %0d votes %h expected %h",i,vote,expected_vote);
            if(selected!==expected_edges) $fatal(1,"clock %0d edges %h expected %h",i,selected,expected_edges);
            #1 clk=0;
        end
        $display("verified %0d clocks",CYCLES);
        $finish;
    end
endmodule
"""


def run(degree=16, width=12, damp=0, mapped=False, offer=False):
    if degree < N or width < 4:
        raise ValueError("bench requires degree and width >= 4")
    name = "offer" if offer else "minsum"
    if mapped:
        source = ROOT / "build" / "walk-rtl" / f"{name}_{degree}_{width}_{damp}.v"
    else:
        source = ROOT / "rtl" / f"walk_{name}.sv"
    if not source.is_file():
        raise FileNotFoundError(source)
    if offer:
        rows = list(_offer_vectors(degree, width, damp, mapped))
        bench = _offer_bench(degree, width, mapped, len(rows))
    else:
        rows = list(_vectors(degree, width, damp, mapped))
        bench = _bench(degree, width, len(rows), mapped)
    with TemporaryDirectory() as tmp:
        Path(tmp, "bench.sv").write_text(bench)
        Path(tmp, "vectors.txt").write_text("\n".join(rows) + "\n")
        for cmd in (
            [
                IVERILOG,
                "-g2012",
                "-Wall",
                "-s",
                "bench",
                "-o",
                "sim",
                f"-DDAMP={damp}",
                str(source),
                "bench.sv",
            ],
            [VVP, "sim"],
        ):
            res = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=180)
            if res.returncode:
                raise AssertionError(res.stdout + res.stderr)
        if f"verified {len(rows)} clocks" not in res.stdout:
            raise AssertionError("incomplete cell verification")
    return len(rows)


# Only the cells are hardware under test. This bench models wiring to
# occupied neighbors, exchange metadata, the held mate registers and pair
# XORs. It does not implement the neighborhood search or charge for routing.
WINDOW_BENCH = r"""
module bench;
    localparam integer N=`CELLS, L=`MASK, D=8, W=12, P=D*N;
    localparam integer A=$clog2(P), SHOTS=`SHOTS, S=`STEPS, T=`PASSES;
    localparam [15:0] NONE=65535;
    logic clk=0, init, step;
    integer q,i,t,r,s,j;
    logic [P*W-1:0] gain;
    logic [P*A-1:0] back;
    logic [P*L-1:0] delta;
    logic [N-1:0] free_cells;
    wire [P-1:0] valid, vote, remote_vote, selected;
    wire [P*W-1:0] incoming, outgoing;
    logic [L+D*(A+W+L)-1:0] tables [0:N*SHOTS-1];
    logic [L+P-1:0] expected [0:3*SHOTS-1];
    logic [L-1:0] correction, ground, baseline;
    logic [P-1:0] used;
    logic [N*N*12-1:0] weights;
    logic [N*D*16-1:0] ports;
    logic [15:0] mate [0:N-1];

    for(genvar i=0; i<P; i=i+1) begin : link
        wire [A-1:0] rev = back[i*A+:A];
        assign valid[i] = |gain[i*W+:W] && free_cells[i/D] && free_cells[rev/D];
        assign incoming[i*W+:W] = outgoing[rev*W+:W];
        assign remote_vote[i] = vote[rev];
    end
    for(genvar v=0; v<N; v=v+1) begin : tile
        walk_offer `PARAMS dut (
            .clk(clk), .init(init), .step(step), .valid(valid[v*D+:D]),
            .gain(gain[v*D*W+:D*W]), .incoming(incoming[v*D*W+:D*W]),
            .remote_vote(remote_vote[v*D+:D]), .outgoing(outgoing[v*D*W+:D*W]),
            .selected(selected[v*D+:D]), .vote(vote[v*D+:D])
        );
        `OFFER_INIT
    end
    if(1) begin : improve
        `EXCHANGE
    end

    initial begin
        $readmemb("window.txt",tables);
        $readmemb("expected.txt",expected);
        for(q=0; q<SHOTS; q=q+1) begin
            t=-1; free_cells='1; baseline=0; weights=0; ports='1;
            for(i=0; i<N; i=i+1) begin
                {ground,back[i*D*A+:D*A],gain[i*D*W+:D*W],delta[i*D*L+:D*L]}=tables[q*N+i];
                baseline=baseline^ground;
                mate[i]=NONE;
            end
            for(i=0; i<P; i=i+1) if(gain[i*W+:W]!=0) begin
                j=back[i*A+:A]/D;
                ports[i*16+:16]=j;
                weights[((i/D)*N+j)*W+:W]=gain[i*W+:W];
            end
            for(s=0; s<1+S+T; s=s+1) begin
                init=s==0; step=s>0 && s<=S;
                #1 clk=1; #1;
                if(s>S) begin
                    for(i=0; i<P; i=i+1) if(selected[i]) begin
                        mate[i/D]<=ports[i*16+:16];
                        free_cells[i/D]<=0;
                    end
                end
                #1 clk=0; #1;
            end
            for(r=0; r<=2; r=r+1) begin
                if(r>0) for(t=0;t<D+4;t=t+1) begin
                    #1 clk=1; #1;
                    if(t==D+3) for(i=0;i<N;i=i+1) mate[i]<=improve.next_mate[i];
                    #1 clk=0; #1;
                end
                used=0; correction=baseline;
                for(i=0; i<P; i=i+1) if(mate[i/D]!=NONE && mate[i/D]==ports[i*16+:16]) begin
                    used[i]=1;
                    correction=correction^delta[i*L+:L];
                end
                if({used,correction}!==expected[q*3+r])
                    $fatal(1,"shot %0d sweep %0d got %h/%h expected %h",q,r,used,correction,expected[q*3+r]);
            end
        end
        $display("verified %0d clocks",SHOTS*(1+S+T+24));
        $finish;
    end
endmodule
"""


def _samples(distance, shots, key, following):
    import numpy as np
    import pymatching

    from php.walk_faults import augmented
    from php.walk_offers import Offers

    p = 0.0004 if distance == 3 else 0.0001
    c = augmented(distance, key, following, p, p / 10, distance)
    g = pymatching.Matching.from_detector_error_model(c.detector_error_model(decompose_errors=True))
    model = Offers(g, radius=3, steps=8, passes=3, refine=0, near=False)
    arcs = model.arcs()
    labels = model.labels()
    ends = [labels[x] for x in model.terminations()]
    indices = np.searchsorted(arcs[:, 0], np.arange(1 + model.num_detectors))

    def neighbors(u):
        return arcs[indices[u] : indices[u + 1], 1:]

    inputs = np.zeros((shots + 2, model.num_detectors), dtype=bool)
    inputs[:shots] = c.compile_detector_sampler(seed=201).sample(shots)
    # Include an empty window and one with more hits than local ports.
    center = int(np.argmax(np.diff(indices)))
    inputs[-1, center] = 1
    inputs[-1, neighbors(center)[:16, 0]] = 1
    snapshots = []
    for r in range(3):
        model.refine = r
        snapshots.append(list(zip(*model.decode_batch(inputs, trace=True))))

    for row, history in zip(inputs, zip(*snapshots)):
        active = np.flatnonzero(row).tolist()
        ports = {}
        for i, u in enumerate(active):
            arcs_u = [
                (int(v), int(gain), int(label)) for v, gain, _, label in neighbors(u) if row[v]
            ]
            for k, (v, gain, label) in enumerate(arcs_u[:8]):
                ports[u, v] = 8 * i + k, gain, label
        blocks = [[ends[u], [0] * 8, [0] * 8, [0] * 8] for u in active]
        for (u, v), (j, gain, mask) in ports.items():
            if (v, u) in ports:
                i, k = divmod(j, 8)
                blocks[i][1][k] = ports[v, u][0]
                blocks[i][2][k] = gain
                if u < v:
                    blocks[i][3][k] = ends[u] ^ ends[v] ^ labels[mask]
        expected = []
        for answer, trace in history:
            used = sum(1 << ports[u, v][0] for u, v in trace if v is not None)
            value = int.from_bytes(np.packbits(answer, bitorder="little").tobytes(), "little")
            expected.append((used, value))
        yield blocks, expected, model.num_fault_ids


def run_window(distance, mapped=False, shots=32, all_windows=False):
    """Check mates and full XORs after voting and after each of two exchanges."""
    from php.walk_processor import windows
    from tests.test_walk_exchange import wiring

    commands = windows() if all_windows else [(("T", False, ""), ("WAIT", True, "T"))]
    cases = [row for key, future in commands for row in _samples(distance, shots, key, future)]
    n = max(len(c[0]) for c in cases)
    size = max(c[2] for c in cases)
    addr = (8 * n - 1).bit_length()
    table = []
    expected = []
    pairs = 0
    changed = [0, 0]
    logical = outgoing = 0
    for blocks, history, _ in cases:
        for baseline, links, gains, deltas in blocks:
            table.append(
                _pack([baseline], size)
                + _pack(links, addr)
                + _pack(gains, 12)
                + _pack(deltas, size)
            )
        table.extend(["0" * (size + 8 * (addr + 12 + size))] * (n - len(blocks)))
        expected.extend(_pack([used], 8 * n) + _pack([value], size) for used, value in history)
        for i in range(2):
            changed[i] += int(history[i] != history[i + 1])
        used, value = history[-1]
        pairs += used.bit_count() // 2
        logical += (value & 0x3FFF).bit_count()
        outgoing += (value >> 14).bit_count()

    if mapped:
        sources = [ROOT / "build" / "walk-rtl" / f for f in ("offer_8_12_1.v", "exchange.v")]
    else:
        sources = [ROOT / "rtl" / f for f in ("walk_offer.sv", "walk_exchange.sv")]
    params = "" if mapped else "#(.DAMP(1))"
    power = "initial dut.outgoing='1;" if mapped else ""
    bench = WINDOW_BENCH.replace("`PARAMS", params).replace("`OFFER_INIT", power)
    bench = bench.replace("`EXCHANGE", wiring(mapped))
    cycles = len(cases) * (8 + 3 + 1 + 24)
    with TemporaryDirectory() as tmp:
        Path(tmp, "window.txt").write_text("\n".join(table) + "\n")
        Path(tmp, "expected.txt").write_text("\n".join(expected) + "\n")
        Path(tmp, "bench.sv").write_text(bench)
        for cmd in (
            [
                IVERILOG,
                "-g2012",
                "-s",
                "bench",
                "-o",
                "sim",
                f"-DCELLS={n}",
                f"-DMASK={size}",
                "-DSTEPS=8",
                "-DPASSES=3",
                f"-DSHOTS={len(cases)}",
                *map(str, sources),
                "bench.sv",
            ],
            [VVP, "sim"],
        ):
            res = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=300)
            if res.returncode:
                raise AssertionError(res.stdout + res.stderr)
        if f"verified {cycles} clocks" not in res.stdout:
            raise AssertionError("incomplete offer window")
    return dict(
        distance=distance,
        mapped=mapped,
        windows=len(commands),
        shots=shots * len(commands),
        synthetic=2 * len(commands),
        cells=n,
        cycles=cycles,
        mask_bits=size,
        pairs=pairs,
        changed=changed,
        logical_activity=logical,
        outgoing_activity=outgoing,
    )


@unittest.skipUnless(IVERILOG and VVP, "needs Icarus")
class MinSumTests(unittest.TestCase):
    @unittest.skipUnless(
        find_spec("stim") and find_spec("pymatching") and which("c++"),
        "needs walk packages and c++",
    )
    def test_window(self):
        self.assertGreater(run_window(3)["pairs"], 0)

    def test_offer(self):
        for damp in (0, 1):
            with self.subTest(damp=damp):
                self.assertEqual(run(8, 12, damp, offer=True), 480)

    def test_connected(self):
        for degree in (16, 17):
            for damp in (0, 1):
                with self.subTest(degree=degree, damp=damp):
                    self.assertEqual(run(degree, 12, damp), 396)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mapped", action="store_true")
    parser.add_argument("--degree", type=int, nargs="+", default=[16, 17])
    parser.add_argument("--width", type=int, default=12)
    parser.add_argument("--only", choices=["minsum", "offer"])
    parser.add_argument("--offer-degree", type=int, nargs="+", default=[8])
    parser.add_argument("--window", type=int, nargs="+", choices=(3, 5, 7))
    parser.add_argument("--all-windows", action="store_true")
    parser.add_argument("--shots", type=int, default=32)
    args = parser.parse_args()
    if args.window:
        for distance in args.window:
            print(run_window(distance, args.mapped, args.shots, args.all_windows), flush=True)
        raise SystemExit(0)
    for name, degrees in [("minsum", args.degree), ("offer", args.offer_degree)]:
        if args.only and args.only != name:
            continue
        for d in degrees:
            for damping in (0, 1):
                clocks = run(d, args.width, damping, args.mapped, name == "offer")
                print(
                    f"{name} degree={d} damp={damping} mapped={args.mapped} clocks={clocks}",
                    flush=True,
                )
