"""Compare retirement of rolling slot sets with whole-history arbitration."""
from pathlib import Path
from random import Random
from shutil import which
from subprocess import run
from tempfile import TemporaryDirectory
import unittest

RTL = Path(__file__).resolve().parents[1] / "rtl/walk_stream_arbiter.sv"
BENCH = """
module bench;
    localparam N=`N_CELLS, K=`N_KEY, W=`N_PACKET;
    logic clk=0, rst, ce, valid;
    logic [2:0] controls;
    logic [N-1:0] mask, retire;
    logic [K-1:0] key;
    logic [W-1:0] label;
    wire [N-1:0] erase, selected;
    wire [W-1:0] delta;
    wire [N*K-1:0] win_keys;
    logic [N+N+W+N*K-1:0] expected;
    walk_stream_arbiter #(.N(N),.K(K),.W(W)) dut(.*);
    integer input_file, i;
    initial begin
        input_file=$fopen("vectors.txt","r");
        for(i=0;i<`CYCLES;i=i+1) begin
            if ($fscanf(input_file,"%h %h %h %h %h %h", controls,mask,
                        key,label,retire,expected)!=6) $fatal(1,"short input");
            {rst,ce,valid}=controls;
            #1;
            if (!rst && ce && {erase,selected,delta,win_keys}!==expected)
                $fatal(1,"edge %0d got %h %h %h %h expected %h",i,
                       erase,selected,delta,win_keys,expected);
            clk=1; #1 clk=0;
        end
        $display("verified %0d edges",`CYCLES);
        $finish;
    end
endmodule
"""


def winners(proposals):
    """Literal all-pairs spec in logical hit coordinates, never slot IDs."""
    for key, label, group in proposals:
        if all(group.isdisjoint(h) or h < group or (h == group and key <= k)
               for k, _, h in proposals):
            yield key, label, group


def retirement(slots, old, chosen, n, k, w):
    retire = sum(1 << slots[c] for c in old)
    erase = selected = delta = keys = 0
    freed = old.copy()
    for key, label, group in chosen:
        if old.isdisjoint(group):
            continue
        assert not (freed-old) & group
        index = min(slots[c] for c in group)
        erase |= sum(1 << slots[c] for c in group)
        selected |= 1 << index
        delta ^= label
        keys |= key << (index*k)
        freed |= group
    for c in freed:
        del slots[c]
    answer = ((((erase << n) | selected) << w) | delta) << (n*k) | keys
    return 2, 0, 0, 0, retire, answer


def exhaustive(n, k, w, choose=winners):
    """Every family of nonempty subsets on n slots, all retired together."""
    yield 4, 0, 0, 0, 0, 0
    masks = list(range(1, 1 << n))
    sets = {m: {i for i in range(n) if m >> i & 1} for m in masks}
    rng = Random(200)
    for family in range(1 << len(masks)):
        rng.shuffle(masks)
        proposals = []
        # Assign independent key and cost so an earlier equal proposal
        # and an earlier *proper* subset have distinct effects.
        for m in masks:
            if (family >> (m-1)) & 1:
                label = rng.getrandbits(w)
                proposals.append((m, label, sets[m]))
                yield 3, m, m, label, 0, 0
        yield retirement({i:i for i in range(n)}, set(range(n)),
                         choose(proposals), n, k, w)


def rolling(n, k, w, rng, epochs, choose=winners):
    """Generate four-row proposals and retire after six rows of lookahead."""
    width = n//7
    rows = [{t*width+i for i in range(rng.randrange(width+1))} for t in range(epochs)]
    rows += [set() for _ in range(6)]
    stream = []
    for t in range(len(rows)):
        pool = sorted(set.union(*rows[max(0,t-3):t+1]))
        proposals = []
        for i in range(rng.randrange(10)):
            subset = {c for c in pool if rng.randrange(4)==0}
            if subset:
                proposals.append((16*t+i, rng.getrandbits(w), subset))
        if proposals:
            # Tie on mask with a different traversal label.
            proposals.append((16*t+15, rng.getrandbits(w), proposals[0][2]))
        rng.shuffle(proposals)
        stream.append(proposals)
    chosen = list(choose([p for ps in stream for p in ps]))
    slots = {}
    yield 4, 0, 0, 0, 0, 0
    for t, proposals in enumerate(stream):
        free = sorted(set(range(n))-set(slots.values()))
        rng.shuffle(free)
        for hit in sorted(rows[t]):
            slots[hit] = free.pop()
        for key,label,group in proposals:
            if rng.randrange(4)==0:
                yield 1, rng.getrandbits(n), 0, 0, 0, 0  # stalled proposal
            mask = sum(1 << slots[c] for c in group)
            yield 3, mask, key, label, 0, 0
        if t>=6:
            yield 0, 0, 0, 0, rng.getrandbits(n), 0  # stalled retirement
            yield retirement(slots,rows[t-6] & slots.keys(),chosen,n,k,w)
        yield 2, 0, 0, 0, 0, 0
    assert not slots


def simulate(test, n, k, w, vectors, rtl=RTL):
    with TemporaryDirectory() as tmp:
        Path(tmp,"bench.sv").write_text(BENCH.replace("walk_stream_arbiter", rtl.stem))
        with Path(tmp,"vectors.txt").open("w") as f:
            for count,row in enumerate(vectors,1):
                print(*(f"{x:x}" for x in row), file=f)
        run(["iverilog","-g2012","-Wall","-s","bench","-o","sim",
             f"-DN_CELLS={n}",f"-DN_KEY={k}",f"-DN_PACKET={w}",f"-DCYCLES={count}",
             rtl,"bench.sv"],cwd=tmp,check=True,timeout=90)
        p = run(["vvp","sim"],cwd=tmp,text=True,capture_output=True,timeout=120)
        test.assertEqual(p.returncode,0,p.stdout+p.stderr)
        test.assertIn(f"verified {count} edges",p.stdout)


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
class StreamArbiterTests(unittest.TestCase):
    def test_exhaustive(self):
        for n in (1,4):
            simulate(self, n,4,14,exhaustive(n,4,14))

    def test_rolling(self):
        rng = Random(7013)
        for n in (7,15,28):
            # Reset a provisional winner with ce=0 before the first row.
            vectors = [(4,0,0,0,0,0),(3,1,1,1,0,0)]
            for _ in range(6):
                vectors.extend(rolling(n,24,28,rng,60))
            simulate(self, n,24,28,vectors)
