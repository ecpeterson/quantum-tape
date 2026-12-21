"""Check synchronous partner exchange on small and T-window graphs.

    python -m tests.test_walk_exchange -d 3 5 7
    python -m tests.test_walk_exchange -d 3 5 7 --mapped

The bench uses a dense table to supply old gains, candidate gains and
neighboring mate metadata. Each vertex instantiates the actual serial
exchange cell. It directly wires rank, request and replacement messages,
then updates the symmetric mate relation simultaneously. Production
routing and table costs are outside this cell test.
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
NONE = 65535

WIRING = r"""
    wire [15:0] request [0:N-1], replacement [0:N-1], next_mate [0:N-1];
    wire [56:0] rank [0:N-1];
    wire [N-1:0] commit;
    wire clear = t==0, scan = t>=1 && t<=D, vote = t==D+1, decide = t==D+2;
    wire [2:0] lane = scan ? t-1 : 0;
    for(genvar a=0;a<N;a=a+1) begin : hit
        localparam [15:0] vertex=a;
        wire [15:0] b=ports[(a*D+lane)*16+:16], p=mate[a];
        wire [15:0] z=b==NONE ? NONE : mate[b];
        wire [15:0] asked=request[a];
        wire [11:0] gain=b==NONE ? 0 : weights[(a*N+b)*12+:12];
        wire [11:0] old_gain=p==NONE ? 0 : weights[(a*N+p)*12+:12];
        wire [11:0] peer_old_gain=z==NONE ? 0 : weights[(b*N+z)*12+:12];
        wire [11:0] cross_gain=(p==NONE || z==NONE) ? 0 : weights[(p*N+z)*12+:12];
        walk_exchange dut(
            .clk(clk), .clear(clear), .scan(scan), .vote(vote), .decide(decide),
            .vertex(vertex), .mate(p), .peer(b), .peer_mate(z), .gain(gain),
            .old_gain(old_gain), .peer_old_gain(peer_old_gain), .cross_gain(cross_gain),
            .mate_rank(p==NONE ? 57'd0 : rank[p]),
            .peer_request(asked==NONE ? NONE : request[asked]),
            .mate_commit(p!=NONE && commit[p]),
            .mate_replacement(p==NONE ? NONE : replacement[p]),
            .rank(rank[a]), .request(request[a]), .replacement(replacement[a]),
            .commit(commit[a]), .next_mate(next_mate[a])
        );
        `POWERUP
    end
"""


BENCH = r"""
module bench;
    localparam integer N=`CELLS, S=`CASES, D=8;
    localparam [15:0] NONE=65535;
    logic clk=0;
    integer q,r,t,i;
    logic [12*N+16*D+48-1:0] data [0:N*S-1];
    logic [N*N*12-1:0] weights;
    logic [N*D*16-1:0] ports;
    logic [15:0] mate [0:N-1];
    logic [15:0] first [0:N-1], second [0:N-1];
    `EXCHANGE
    initial begin
        $readmemb("data.txt",data);
        for(q=0;q<S;q=q+1) begin
            for(i=0;i<N;i=i+1)
                {weights[i*N*12+:N*12],ports[i*D*16+:D*16],mate[i],first[i],second[i]}=data[q*N+i];
            for(r=0;r<2;r=r+1) begin
                for(t=0;t<D+4;t=t+1) begin
                    #1 clk=1; #1;
                    if(t==D+3) begin
                        for(i=0;i<N;i=i+1) begin
                            if(next_mate[i] !== (r==0 ? first[i] : second[i]))
                                $fatal(1,"case %0d sweep %0d vertex %0d got %0d expected %0d",
                                       q,r,i,next_mate[i],(r==0 ? first[i] : second[i]));
                            mate[i]<=next_mate[i];
                        end
                    end
                    #1 clk=0; #1;
                end
            end
        end
        $display("verified %0d clocks",S*2*(D+4));
        $finish;
    end
endmodule
"""


def wiring(mapped):
    # Mapped LUTs propagate X on any unknown input. Choose a binary
    # initial register state and verify that clear overwrites it.
    power = (
        "initial {dut.rank,dut.best,dut.other,dut.request,dut.replacement,dut.commit}='1;"
        if mapped
        else ""
    )
    return WIRING.replace("`POWERUP", power)


def _simple():
    # Matrices omit zero-gain edges. Verify re-pairing two old pairs,
    # releasing one or both mates, equal-gain ties, and 13-bit arithmetic.
    for prior, edges, after in [
        ([1, 0, 3, 2], [(0, 1, 1), (2, 3, 2), (0, 2, 4095), (1, 3, 4095)], [2, 3, 0, 1]),
        ([1, 0, 3, 2], [(0, 1, 1), (2, 3, 2), (0, 2, 4)], [2, NONE, 0, NONE]),
        ([1, 0, NONE], [(0, 1, 10), (1, 2, 11)], [NONE, 2, 1]),
        ([NONE] * 3, [(0, 1, 99), (0, 2, 99), (1, 2, 99)], [1, 0, NONE]),
        ([1, 0, 3, 2], [(0, 1, 4000), (2, 3, 4000), (1, 2, 4095)], [1, 0, 3, 2]),
        ([1, 0, 3, 2], [(0, 1, 100), (2, 3, 100), (1, 2, 200)], [1, 0, 3, 2]),
    ]:
        graph = [{} for _ in prior]
        for i, j, gain in edges:
            graph[i][j] = graph[j][i] = gain
        yield graph, [prior, after, after]


def _components(gains, history):
    # Components do not communicate. Preserve vertex order so edge
    # priorities are invariant in the compact test instance.
    unseen = set(gains)
    while unseen:
        comp = [unseen.pop()]
        for u in comp:
            for v in gains[u]:
                if v in unseen:
                    comp.append(v)
                    unseen.remove(v)
        ids = {v: i for i, v in enumerate(sorted(comp))}
        graph = [{ids[v]: w for v, w in gains[u].items()} for u in ids]
        yield graph, [[ids[m[u]] if m[u] is not None else NONE for u in ids] for m in history]


def _windows(distance, shots):
    import numpy as np
    import pymatching

    from php.walk_faults import augmented
    from php.walk_offers import Offers

    p = 0.001 if distance in (3, 5) else 0.0005
    c = augmented(distance, ("T", False, ""), ("WAIT", True, "T"), p, p / 10, distance)
    g = pymatching.Matching.from_detector_error_model(c.detector_error_model(decompose_errors=True))
    model = Offers(g, radius=3, steps=8, passes=3, refine=0)
    arcs = model.arcs()
    bounds = np.searchsorted(arcs[:, 0], np.arange(1 + model.num_detectors))
    inputs = np.zeros((shots + 16, model.num_detectors), dtype=bool)
    inputs[:shots] = c.compile_detector_sampler(seed=744).sample(shots)
    # Dense collisions at deterministic centers exercise additional swaps.
    for i, vertex in enumerate(np.argsort(np.diff(bounds))[-16:]):
        inputs[shots + i, vertex] = 1
        inputs[shots + i, arcs[bounds[vertex] : bounds[vertex] + 10, 1]] = 1

    snapshots = []
    for t in range(3):
        model.refine = t
        _, trace = model.decode_batch(inputs, trace=True)
        snapshots.append(trace)
    for row, steps in zip(inputs, zip(*snapshots)):
        history = list(map(dict, steps))
        ports = {}
        for u in history[0]:
            candidates = arcs[bounds[u] : bounds[u + 1]]
            ports[u] = {
                int(v): int(gain) for _, v, gain, _, _ in candidates[row[candidates[:, 1]]][:8]
            }
        gains = {u: {v: w for v, w in vals.items() if u in ports[v]} for u, vals in ports.items()}
        yield from _components(gains, history)


def _pack(values, bits):
    return "".join(f"{v:0{bits}b}" for v in reversed(values))


def run(distance=None, mapped=False, shots=32):
    cases = list(_simple()) if distance is None else list(_windows(distance, shots))
    # Isolated vertices have no gains to improve. Keep one as a control.
    active = [c for c in cases if len(c[0]) > 1]
    active.append(([{}], [[NONE]] * 3))
    n = max(len(g) for g, _ in active)
    moved = [sum(hist[t] != hist[t + 1] for _, hist in active) for t in range(2)]
    data = []
    rng = Random(420)
    for graph, history in active:
        for i in range(n):
            candidates = graph[i] if i < len(graph) else {}
            peers = list(candidates)
            rng.shuffle(peers)
            peers += [NONE] * (8 - len(peers))
            weights = [candidates.get(j, 0) for j in range(n)]
            states = [m[i] if i < len(graph) else NONE for m in history]
            data.append(_pack(weights, 12) + _pack(peers, 16) + _pack(states[::-1], 16))

    source = ROOT / ("build/walk-rtl/exchange.v" if mapped else "rtl/walk_exchange.sv")
    with TemporaryDirectory() as tmp:
        Path(tmp, "bench.sv").write_text(BENCH.replace("`EXCHANGE", wiring(mapped)))
        Path(tmp, "data.txt").write_text("\n".join(data) + "\n")
        for cmd in (
            [
                IVERILOG,
                "-g2012",
                "-s",
                "bench",
                "-o",
                "sim",
                f"-DCELLS={n}",
                f"-DCASES={len(active)}",
                str(source),
                "bench.sv",
            ],
            [VVP, "sim"],
        ):
            res = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=180)
            if res.returncode:
                raise AssertionError(res.stdout + res.stderr)
        if f"verified {24 * len(active)} clocks" not in res.stdout:
            raise AssertionError("incomplete comparison")
    return dict(
        distance=distance,
        mapped=mapped,
        components=len(active),
        cells=n,
        changes=moved,
        clocks=24 * len(active),
    )


@unittest.skipUnless(IVERILOG and VVP, "needs Icarus")
class ExchangeTests(unittest.TestCase):
    def test_small(self):
        self.assertEqual(run()["changes"], [4, 0])

    @unittest.skipUnless(
        find_spec("stim") and find_spec("pymatching") and which("c++"),
        "requires walk packages and C++",
    )
    def test_window(self):
        self.assertGreater(run(3)["changes"][0], 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-d", type=int, nargs="+", default=[3, 5], choices=[3, 5, 7])
    parser.add_argument("--mapped", action="store_true")
    args = parser.parse_args()
    for distance in (None, *args.d):
        print(run(distance, args.mapped), flush=True)
