"""Verify packet, fresh hits and promotions on every packed RTL row.

Use arbitrary dense detector patterns for logic coverage. Their law has
nothing to do with the physical error model. Includes the two isolated
hits of the measured d=5 triple in walk_dual_wave before dense traffic.
"""

import argparse
import json
import subprocess
from collections import Counter
from pathlib import Path
from random import Random

from .walk_dual import MASK, WIDTH, Join, Rolling, forward
from .walk_dual_rtl import D, K, W, _keys, _number

BENCH = """
module stress;
  logic fast=0,rst=1,start=0;
  logic [5:0] op;
  logic [7:0] row;
  logic [287:0] hits;
  wire busy,valid,failed;
  wire [13:0] correction;
  walk_dual dut(.*);
  integer i,j,fd,rc;
  initial begin
    fd=$fopen("rows.txt","r");
    for(i=0;i<@COUNT@;i=i+1) begin
      rc=$fscanf(fd,"%d %d %d %h",j,op,row,hits);
      if(rc!=4) $fatal(1,"short input");
      if(j) begin rst=1; #1 fast=1; #1 fast=0; #1 rst=0; end
      start=1; #1 fast=1; #1 fast=0; #1 start=0;
      j=0;
      while(busy && j<22000) begin
        #1 fast=1; #1 fast=0; #1 j=j+1;
      end
      if(busy!==0 || failed!==0) $fatal(1,"decoder at %d",i);
      $display("%h %h %h %h %h",valid,correction,dut.packet,dut.q,dut.raised);
    end
    $finish;
  end
endmodule
"""


def _program():
    # Cover both possible successors of S and DUMP and both EXIT paths.
    start = ("INIT", False, "")
    route = [(op, False, "") for op in ("CX0", "XC1", "SWAP1", "SWAP2", "SWAP3", "T")]
    wait = ("WAIT", True, "T")
    for release, order in (("ACCEPT", ("DUMP", "S")), ("REJECT", ("S", "DUMP"))):
        ops = [start]
        for gate in order:
            ops.extend([*route, wait, (gate, False, "")])
        ops.extend([("CHECK", False, ""), ("WAIT", False, "CHECK"), (release, False, "")])
        yield list(zip(ops, ops[1:] + [("PARK", False, "") if release == "ACCEPT" else None]))


def _shift(line, g):
    after = Rolling(g, line.stats)
    after.t = D
    after.pred[:WIDTH] = line.pred[WIDTH:]
    n = line.g.n
    after.q = {v - n: 1 for v in line.q}
    after.up = {v - n: 1 for v in line.up}
    for v, h in line.hints.items():
        for m in h:
            after._hint(v - n, (m >> WIDTH) ^ forward(m & MASK, g.key[0]), 1)
    return after


def _cases(stats):
    rng = Random(3977)
    seen = set()
    for j, actions in enumerate(_program()):
        line = None
        for lap, (key, nxt) in enumerate(actions):
            seen.add((key, nxt))
            g = Join(D, key, nxt)
            line = Rolling(g, stats) if line is None else _shift(line, g)
            for t in range(line.t, W + D):
                lo, hi = g.cuts[t : t + 2]
                if j == 0 and lap == 1 and t >= W:
                    v = {2: 323, 3: 433}.get(t - W, -1)
                    hits = {g.n + v: 1} if v >= 0 else {}
                elif j == 0 and ((lap == 1 and t >= W - 5) or (lap == 2 and t < 11)):
                    hits = {}
                else:
                    pressure = (0, 0.02, 0.09, 0.25, 0.5, 1)[rng.randrange(6)]
                    hits = {v: 1 for v in range(lo, hi) if rng.random() < pressure}
                line.push(hits)

                def plane(mapping):
                    return sum(
                        1 << ((t - g.pos[v][0]) * K + v - g.cuts[g.pos[v][0]]) for v in mapping
                    )

                packet = sum(bit << i for i, bit in enumerate(line.pred))
                valid = t == W + D - 1
                if j == 0 and lap == 1 and valid:
                    assert set(line.up) == {g.n + 323} and set(line.q) == {g.n + 433}
                if valid:
                    correction = packet & MASK
                    packet >>= WIDTH
                else:
                    correction = None
                request = (int(lap == t == 0), _number(key if t < W else nxt), t % W, plane(hits))
                yield request, (valid, correction, packet, plane(line.q), plane(line.up))
    if seen != set(_keys()):
        raise ValueError("missing transition")
    stats["joins"] = len(seen)


def verify(target):
    stats = Counter()
    expected = []
    with (target / "rows.txt").open("w") as f:
        for (rst, op, row, word), want in _cases(stats):
            print(f"{rst} {op} {row} {word:x}", file=f)
            expected.append(want)
    (target / "stress.sv").write_text(BENCH.replace("@COUNT@", str(len(expected))))
    subprocess.run(
        ["iverilog", "-g2012", "-s", "stress", "-o", "stress", "decoder.sv", "stress.sv"],
        cwd=target,
        check=True,
    )
    with (target / "stress.log").open("w") as f:
        subprocess.run(["vvp", "stress"], cwd=target, check=True, stdout=f, timeout=600)
    lines = [s for s in (target / "stress.log").read_text().splitlines() if "$finish" not in s]
    for t, (word, want) in enumerate(zip(lines, expected, strict=True)):
        for name, got, reference in zip(
            ("valid", "correction", "banks", "q", "up"), word.split(), want, strict=True
        ):
            if reference is not None and int(got, 16) != reference:
                raise ValueError((t, name, got, hex(reference)))
    return dict(
        scope="Synthetic logic test including a quiet d5 physical triple. Compare both packet banks, q, promotions and validity each row. Compare correction at commitment.",
        rows=len(lines),
        **stats,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("target", type=Path)
    print(json.dumps(verify(p.parse_args().target), indent=2))
