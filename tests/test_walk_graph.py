"""Exhaust a small irregular graph and check sparse full-width RTL traffic."""
from collections import deque
from pathlib import Path
from random import Random
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest

RTL = Path(__file__).resolve().parents[1] / "rtl" / "walk_graph.sv"
IVERILOG = which("iverilog")
VVP = which("vvp")


def _graph(vertices, edges, endpoints, width):
    """Assign random symmetric labels and precompute nearest terminations."""
    rng = Random(7395)
    neighbors = {u: [] for u in vertices}
    for u, v in edges:
        label = rng.getrandbits(width)
        neighbors[u].append((v, label))
        neighbors[v].append((u, label))
    boundary = {u: rng.getrandbits(width) for u in endpoints}
    paths = {}
    for start in vertices:
        queue = deque([(start, 0)])
        seen = {start}
        while queue:
            v, label = queue.popleft()
            if v in boundary:
                paths[start] = label ^ boundary[v]
                break
            for u, delta in neighbors[v]:
                if u not in seen:
                    queue.append((u, label ^ delta))
                    seen.add(u)
    return neighbors, boundary, paths


def _reference(hits, graph):
    neighbors, boundary, paths = graph
    live = set(hits)
    correction = reject = 0
    accesses = []
    for stage in range(4):
        for root in sorted(live):
            if root not in live:
                continue
            accesses.append(root)
            if stage == 0:
                for mate, label in neighbors[root]:
                    if mate in live and mate != root:
                        live -= {root, mate}
                        correction ^= label
                        break
            if stage == 1 and root in boundary:
                live.remove(root)
                correction ^= boundary[root]
            if stage == 2 and len(live) > 1:
                for mid, first in neighbors[root]:
                    accesses.append(mid)
                    for mate, second in neighbors[mid]:
                        if mate in live and mate != root:
                            live -= {root, mate}
                            correction ^= first ^ second
                            break
                    if root not in live:
                        break
            if stage == 3:
                live.remove(root)
                if root in paths:
                    correction ^= paths[root]
                else:
                    reject = 1
        accesses.append(0)  # pass transition
    return correction, reject, accesses


def _certificate(hits, graph, guard):
    """Use the unmodified hit set, including both ends of every pair."""
    if guard is None:
        return 0, []
    pairs, singles = guard
    neighbors, boundary, _ = graph
    visits = []
    for u in sorted(hits):
        visits.append(u)
        others = set(hits) - {u}
        adjacent = [v for v, _ in neighbors[u] if v in others]
        if adjacent:
            if len(adjacent) != 1 or (u, adjacent[0]) not in pairs:
                return 1, visits
        elif u not in boundary or u not in singles:
            return 1, visits
        elif others:
            for mid, _ in neighbors[u]:
                visits.append(mid)
                if any(v in others for v, _ in neighbors[mid]):
                    return 1, visits
    return 0, visits + [0]


def _rom(graph, k, b, width, guard):
    """Pack one row per present vertex. Include holes between neighbors."""
    neighbors, boundary, paths = graph
    pairs, singles = guard if guard is not None else (set(), set())
    for u, row in neighbors.items():
        dest = (1 << (b*k)) - 1
        label = 0
        safe = 0
        if len(row) > k:
            raise ValueError("degree exceeds K")
        positions = sorted(Random(u).sample(range(k), len(row)))
        for slot, (v, bits) in zip(positions, row):
            dest ^= ((1 << b)-1-v) << (slot*b)
            label |= bits << (slot*width)
            if (u, v) in pairs:
                safe |= 1 << slot
        flags = (int(u in singles) << k) | safe
        head = (flags << (width+1)) | paths.get(u, 0) | (int(u in paths) << width)
        head = (head << (width+1)) | boundary.get(u, 0) | (int(u in boundary) << width)
        value = ((head << (k*width)) | label) << (k*b) | dest
        yield f"@{u:x} {value:x}"


BENCH = r"""
module bench;
    localparam integer V = `NUM, B = $clog2(V+1), L = `WIDTH, K = `NEIGH;
    logic clk = 0, rst, start;
    logic [V-1:0] hits;
    wire [B-1:0] vertex;
    wire [K*B-1:0] neighbors;
    wire [K*L-1:0] labels;
    wire boundary, reachable, busy, done, reject, single_safe, fallback;
    wire [K-1:0] pair_safe;
    wire [L-1:0] boundary_label, path_label, correction;
    logic [K*(L+B)+2*L+K+2:0] rom [0:V-1];
    logic [V-1:0] jobs [0:`CASES-1];
    logic [L+1:0] expected [0:`CASES-1];
    logic [B-1:0] access [0:`CYCLES-1];
    assign {single_safe,pair_safe,reachable,path_label,boundary,boundary_label,labels,neighbors} = rom[vertex];
    walk_graph #(.V(V),.L(L),.K(K),.GUARD(`GUARD)) dut (.*);
    integer i, j;
    task tick;
        begin
            #1 clk=1;
            #1 clk=0;
            #1;
        end
    endtask
    initial begin
        $readmemh("rom.txt",rom);
        $readmemh("hits.txt",jobs);
        $readmemh("scores.txt",expected);
        $readmemh("access.txt",access);
        rst=1; start=0; hits='x; tick();
        if ({busy,done,fallback,reject,correction} !== 0) $fatal(1,"reset");
        rst=0; j=0;
        for (i=0; i<`CASES; i=i+1) begin
            start=1; hits=jobs[i]; tick();
            if ({busy,done,fallback,reject,correction} !== {1'b1,3'b000,{L{1'b0}}}) $fatal(1,"start");
            start=0; hits='x;
            while (busy) begin
                if (j >= `CYCLES || vertex !== access[j])
                    $fatal(1,"case %0d access %0d state %0d got %0d expected %0d",
                           i,j,dut.state,vertex,access[j]);
                j=j+1;
                tick();
            end
            repeat(2) begin
                if ({busy,done,fallback,reject,correction} !== {2'b01,expected[i]})
                    $fatal(1,"case %0d result %h/%b/%b expected %h",
                           i,correction,reject,fallback,expected[i]);
                tick();
            end
        end
        if (j !== `CYCLES) $fatal(1,"missed accesses");
        $display("verified %0d accesses",j);
        $finish;
    end
endmodule
"""


def _run(n, k, width, graph, cases, guard=None):
    cases = list(cases)
    expected, words, accesses, latency = [], [], [], []
    for hitset in cases:
        correction, reject, trace = _reference(hitset, graph)
        flag, prefix = _certificate(hitset, graph, guard)
        trace = prefix + trace
        words.append(f"{sum(1 << i for i in hitset):x}")
        expected.append(f"{(flag << (width+1)) | (reject << width) | correction:x}")
        accesses.extend(f"{i:x}" for i in trace)
        latency.append(len(trace))
    with TemporaryDirectory() as tmp:
        Path(tmp, 'bench.sv').write_text(BENCH)
        for name, data in (("hits", words), ("scores", expected), ("access", accesses),
                           ("rom", _rom(graph, k, n.bit_length(), width, guard))):
            Path(tmp, name+'.txt').write_text("\n".join(data)+"\n")
        for command in (
                [IVERILOG, "-g2012", "-Wall", "-s", "bench", "-o", "sim",
                 f"-DNUM={n}", f"-DNEIGH={k}", f"-DWIDTH={width}",
                 f"-DGUARD={int(guard is not None)}",
                 f"-DCASES={len(cases)}", f"-DCYCLES={len(accesses)}",
                 str(RTL), "bench.sv"],
                [VVP, "sim"]):
            result = subprocess.run(command, cwd=tmp, capture_output=True, text=True, timeout=30)
            if result.returncode:
                raise AssertionError(result.stdout + result.stderr)
        if f"verified {len(accesses)} accesses" not in result.stdout:
            raise AssertionError("incomplete simulation")
    return latency


@unittest.skipUnless(IVERILOG and VVP, "requires Icarus Verilog")
class GraphTests(unittest.TestCase):
    def test_all_hit_sets(self):
        # The two paths 0-2-4 and 0-1-4 have different labels. Vertex 8
        # has no path to a boundary. Edge order and reject both matter.
        graph = _graph(range(9), [(0, 2), (0, 1), (1, 3), (1, 4), (2, 4),
                                  (2, 3), (2, 5), (5, 6), (6, 7)], (3, 6), 17)
        cases = [[i for i in range(9) if y >> i & 1] for y in range(512)]
        latency = _run(9, 5, 17, graph, cases)
        self.assertEqual(latency[0], 4)
        self.assertEqual(latency[1 << 8], 8)

    def test_one_vertex(self):
        _run(1, 1, 1, _graph([0], [], [0], 1), [[], [0]])

    def test_guard(self):
        graph = _graph(range(9), [(i, i+1) for i in range(8)], (0, 2, 4, 5, 8), 21)
        pairs = {(u, v) for u, row in graph[0].items() for v, _ in row}
        pairs.remove((2, 1))  # Only the reverse slot is unsafe.
        guard = (pairs, {0, 2, 4, 6, 8})
        # 5 has an unsafe boundary, 6 has no boundary despite single_safe.
        for hits, flag in (([0, 1], 0), ([1, 2], 1), ([0, 1, 2], 1), ([5], 1),
                           ([6], 1), ([0, 2], 1), ([0, 4], 0), ([0, 1, 3, 4], 0),
                           ([0, 1, 4, 8], 0), ([2, 3, 5, 6, 8], 1)):
            self.assertEqual(_certificate(hits, graph, guard)[0], flag)
        cases = [[i for i in range(9) if y >> i & 1] for y in range(512)]
        _run(9, 4, 21, graph, cases, guard=guard)

    def test_sparse(self):
        # Full-width labels and detector vector, sparse irregular graph.
        vs = [0, *Random(530).sample(range(1, 11999), 58), 11999]
        edges = list(zip(vs, vs[1:]))
        graph = _graph(vs, edges, vs[1::7], 144)
        latency = _run(12000, 24, 144, graph, [[], [11999], vs[::2], vs[1::2], vs])
        self.assertEqual(latency[0], 4)
        self.assertLess(max(latency), 256)
