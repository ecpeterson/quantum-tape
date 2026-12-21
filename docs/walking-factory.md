# One input bit for a double-tape 15-to-1 factory

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

The [distance-seven factory study](walking-machine.md) connects the moving patches, decoder and control wires.

The [one-lap routing extension](walking-route.md) reduces a resident attempt from 124 to 50 laps by sharing the route with the preceding correction. Run the shorter schedule with `--overlap`.

For gate faults, the walking T decoder and the controller built from
physical readouts, continue to [Circuit noise and decoding](walking-noise.md).

The reproduction commands generate `build/factory/d5.vcd`, `build/factory/d5-0.json` and `build/factory/d5-rom.jsonl.gz`.

The factory runs one attempt of [Litinski's five-qubit distillation circuit, Fig. 3](https://arxiv.org/pdf/1905.06903#page=4).
Its most useful property on a tape is that **one six-instruction loop makes all fifteen rotations**. The same physical site supplies every noisy T. The lower tape enables adjacent exchanges. The processor derives each S correction and the release decision from measurements. After reset, the only external program input is one bit on DIN.

The [Pattison–Haah–Preskill processor](https://arxiv.org/abs/2611.23919) motivates the control constraint. This implementation assumes reliable classical logic and on-chip decoding. It uses a generous amount of time and space to make the geometry and feedback explicit. It establishes a working example at three distances. Fault tolerance of the composed processor remains open.

## The loop is the routing algorithm

Number the upper slots D0 through D6. D0 through D4 start in |+⟩. The entries below are binary linear forms in their initial computational basis bits. Temporarily set the tracked Paulis aside. One pass through the [program](../php/walk_program.py) has this effect, where ⊕ denotes XOR.

| Action | D0 | D1 | D2 | D3 | D4 |
|---|---|---|---|---|---|
| Start | a | b | c | d | e |
| CNOT 0 → 1 | a | a⊕b | c | d | e |
| CNOT 2 → 1 | a | a⊕b⊕c | c | d | e |
| SWAP 1,2 | a | c | a⊕b⊕c | d | e |
| SWAP 2,3 | a | c | d | a⊕b⊕c | e |
| SWAP 3,4 | a | c | d | e | a⊕b⊕c |
| T on D4 | a | c | d | e | a⊕b⊕c |

The last instruction appends a phase on the parity that just arrived.
Subtract a from each of the last four forms over the binary field. Their
update is now (u,v,w,x) → (v,w,x,u⊕v). Starting with four independent
forms, the last position visits all fifteen nonzero combinations and the
whole register returns to its initial value. Adding a back gives exactly
the odd five-bit masks other than 00001. Here is the execution order, with
D0 the low bit.

```
00111 01101 11001 10110 01011
10101 01110 11100 11111 11010
10011 00010 00100 01000 10000
```

Thus there are 30 adjacent CNOTs and 45 adjacent SWAPs. There is no
separate uncompute pass. The phase rotations commute in the initial
coordinates, so this reordering preserves the circuit.

Write ω = exp(iπ/4). Including all sixteen odd masks gives exponent 0,
8 or 16 on every basis state. Omitting 00001 leaves ω to the power −a.
D1 through D4 therefore return to |+⟩ and D0 carries T†|+⟩. An X in
the final Pauli frame converts it to |T⟩ up to global phase. The
[logical reference](../php/walk_distill.py) checks all 32 amplitudes for
every one of the 32,768 possible patterns of raw Z faults.

## Geometry and time

Use the [alternating southeast and northeast walk](walking-ring.md)
from [McEwen, Bacon and Gidney](https://arxiv.org/pdf/2302.02192#page=28).
In doubled coordinates the sites satisfy x = y modulo 2. The four
neighbors differ by (±1,±1). Pitch P = 2d+2 is the spacing of slot origins
and the time in rounds to advance one slot. The strip is periodic in x,
of circumference W = 7P and height 2P. It contains 7P² physical sites.
Only the x direction wraps.

```
      x = 0      P      2P     3P     4P     5P     6P      7P ≡ 0
top       D0     D1     D2     D3     D4     dock   guard    →
bottom    W0     W1     W2     W3     W4     W5     W6       →
```

Each lap starts at the same angular origin. A lap lasts W rounds.
A moving [round](../php/walk_drive.py) has a reset layer, four
nearest-neighbor CX layers and a measurement layer. Fresh data enter
the leading side and retiring sites are measured on the trailing side.
The [lap assembler](../php/walk_lap.py) checks occupancy, disjoint gate
layers, adjacency and handoff sites. Idle slots with data keep walking.
The Y station can run a different local Clifford operation in parallel
with each layer. This assumes the listed gates fit the common clock.

**Adjacent gates.** A [two-by-two block](../php/walk_tile.py) uses three
windows of d rounds. The two lower slots start and end empty. A vertical
seam measures XX and a horizontal seam measures ZZ.

| Window | CNOT on the upper pair | SWAP on the upper pair |
|---|---|---|
| First XX | Couple the target to a fresh lower \|0⟩ patch | Move the left state down and retire the upper left in Z |
| Middle ZZ | Couple the upper pair and retire the target in X | In parallel move the upper right leftward and the lower left rightward, retiring both donors in X |
| Last XX | Recreate the upper target, couple vertically and read the lower patch in Z | Move the lower right state up and retire the lower right in Z |

The swaps exchange **logical** states by surgery. Ordinary propagation
around the cylinder needs no physical SWAP network. The remaining W−3d
rounds are memory. Giving every action a full lap is a scheduling choice.

**T injection.** At the start of every T lap a fixed station with origin
(5P+d+1, 0) prepares exactly one raw |T⟩ at (5P+d+2, 1). Other top-row
data are |+⟩ and the remaining data are |0⟩. This makes the top X row
and left Z column act like the seed's X and Z. Hold the patch still
for d+1 rounds. The empty D5 slot reaches the patch on the correct gait.
Run a moving D4–D5 ZZ merge for d rounds, measure D5 in X at the split
and continue walking D4. The raw state remains a fallible local resource.

**Y correction.** During the final P rounds of the wait lap, a stationary
source at x = 5P creates a Y eigenstate. D5 and its downstream guard D6
give the source clearance. It meets D5 precisely at the lap boundary.
The [source masks](../php/walk_source.py) adapt Craig Gidney's
[archived circuits](https://doi.org/10.5281/zenodo.7487893) under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). They remap the
coordinates, extract the preparation, align its final bases and pad the
start to one pitch. See [the launch tests](walking-inline.md) and
[Inplace Access to the Surface Code Y Basis](https://arxiv.org/pdf/2302.07395#page=3).
Always make one Y per T. If the correction is requested, do the moving
ZZ and retire D5 in X. Otherwise retire D5 in X without a merge.
The two paths take the same time.

### The actual default schedule

| Lap | Action |
|---|---|
| 0 | Empty startup, issue INIT |
| 1 | Prepare the five data patches |
| 2+8k through 6+8k | Two CNOTs and three SWAPs for rotation k+1, k = 0…14 |
| 7+8k | T injection |
| 8+8k | Walk, decode the T decision and launch a Y |
| 9+8k | Consume or discard Y |
| 122 | X readout of D1 through D4 |
| 123 | Walk D0 and decide release |
| 124 | Keep D0 or measure it and free the strip |

With s wait laps per decision the attempt takes (109+16s)W rounds
including startup. Use s ≥ 1 for the decoding and frame circuits.
The zero-wait option only exercises functional sequencing. The default
s = 1 leaves a blank interval for feedback after each adaptive instruction.
The number of physical layers **per walking round** is fixed. A complete
surgery, lap and attempt each scale linearly with d at fixed s.

## Every input and decision

The chip is parameterized by d and s. A single synchronous reset edge
precedes round 0. Clocks refer to syndrome rounds, with the six physical
slots within each clock generated locally. There are **three external
input wires** in this model, CLK, RST and DIN. No qubit address, decoder
decision, gate pulse train or choice of resource sign enters from the host.
There is a serial status output DOUT. The quantum output stays on chip.

| Mode | DIN samples after reset | Meaning |
|---|---|---|
| Resident | 1 on edge 0 | Run the built-in loop once. All later DIN values are ignored. |
| Serial | 0 on edge 0, then the hexadecimal program `E (16ABCD)¹⁵ F` | One mode bit and 92 four-bit instructions, 369 sampled bits in total |

In the serial program the E and F occur once each. Write each nibble most
significant bit first on offsets 1 through 4 in the lap **before** its
command. For a concrete generator use [pin_samples](../php/walk_program.py).
WAITs inserted by the sequencer, S decisions and the exit step consume no
nibbles. In particular the wait after T leaves a gap in the stream. The
next explicit instruction can be sent while the correction is running.
The serial opcodes 0, 1–4, 5–8, 9–C, D, E, F select wait, left-controlled
CNOT, right-controlled CNOT, SWAP, T, initialize and check. Pair ranges
index the left slot from 0 to 3.

The [master](../rtl/walk_factory.sv) uses a three-bit phase and a
four-bit shift register in resident mode. It issues one of 23 internal
templates, serialized on a local tree in six rounds. Its root is at
(5P,0). Each link takes a round. The [wire model](../php/walk_bus.py)
checks that a packet starting at W/2−6 in the preceding lap reaches all
sites by offset W−1, even after W/2 hops. Each site has a known receive
phase, a latch, access to the common lap clock and local gate masks.
The expanded distance-5 ROM (`build/factory/d5-rom.jsonl.gz`) gives a
machine-readable description of every physical layer. Each JSON line
contains one named template. Site IDs are y(W/2)+floor(x/2), each TICK
begins a parallel layer, RT prepares a raw T at one site, and the XOR
indices are zero-based within the lap. The ROM is an expansion for
inspection. The external control width does not bound internal storage.

### Feed-forward

The [frame tracker](../rtl/walk_frame.sv) takes **one internal 14-bit word
per lap**. Bits 0–4 and 5–9 are the X and Z updates from ordinary walking.
The last four carry the pair gate's XA, XB, ZA, ZB, or the consumption
signs a, b, h, or the four X readouts. The Y source sign occupies bit 13
of its wait packet. These signs are XORs of physical records corrected by
the decoder. Remaining stabilizer information stays with the decoder.

Write a Pauli frame as X^x Z^z. For data and resource amplitudes c[i,j],
the [open consumption circuit](../php/walk_inject.py) returns, up to
normalization and global phase,

    X^h Z^b ∑ᵢ c[i, i⊕a] |i⟩.

Here a is the transported ZZ sign, b comes from the X retirement and h
is the X byproduct of walking through the operation. One denotes a
negative sign. A T seed therefore asks for S exactly when **a XOR the
incoming X frame of D4** is one. Toggle x by h and z by b. When consuming
an encoded Y with sign y, additionally toggle z by a⊕x⊕y, using the
pre-consumption x. Then apply ordinary transport updates. This is why the
Y sign can arrive after the S instruction is issued. CHECK compares the
four logical X readouts to the transported Z frame. Release requires four
positive corrected signs. A rejected D0 is measured and its frame cleared.

For a lap j ≥ 1 the frame tracker samples at (j+1)W + W/2−7. The next
dispatch is one round later. At distance 5 this gives the following
first rotation (`build/factory/d5.vcd`). The VCD includes a
reset cycle, then numbers the first edge with reset low as round zero.

| Edge or range | Event |
|---|---|
| 588–593 | Hold the raw seed still for six cycles |
| 594–598 | Merge the source with D4, then read the source |
| 672–676 | First five rounds of the wait lap provide lookahead |
| 707 | Commit the T signs. Here a=1 and x=0. |
| 708–713 | Broadcast S as 010000. The farthest site has it by 755. |
| 744–755 | Y source interval, including padding |
| 756–760 | S surgery and retirement |
| 791 | Commit the wait packet, including y |
| 875 | Commit the S packet using y |

For R rounds in a job, the output frame is ready at R+W/2−7.
DOUT returns a 1, acceptance, x₀ and z₀ on edges R+W through R+W+3.
The clean distance-5 example returns 1110 and the
rejected example (`build/factory/d5-reject.vcd`) returns 1000.
The frame refers to the quantum cut at R. A consumer must keep the
patch protected while the response travels. The receiver experiment
below models its first d rounds. The status interval adds no simulated
memory beyond that experiment. Each new attempt needs a reset and a
free strip.

The sign delivery time is a **budget**. For d=5 it leaves 30 round
intervals after collecting five future rounds until the packet latch.
The classical matching, parity reduction and delivery network have no
hardware timing model. Extra wait laps separate the decision from its
use. Exploiting all the extra time for classical processing would also
require retiming the commit pipeline.

## What ran

The [physical simulation](../php/walk_factory.py) samples all stabilizer
and surgery records using a Stim Clifford circuit with |+⟩ in place of
each raw T, and carries the 32 true logical phases separately as exact
integers modulo eight. This works here because each pre-check branch
of a pair gate or an equatorial resource consumption is proportional to
a unitary on the input. The phase affects the conditional output and
leaves the branch probability unchanged. A
[separate matrix test](../tests/test_walk_kraus.py) contracts all
320 adjacent-gate outcomes and checks the resource projections.

Before CHECK the simulator compares the five shadow logical generators
against the physical tableau after each lap. At CHECK it derives each
actual X sector from the phases. When necessary it flips a logical
Z column of the transversal record to map the sampled strings into the
correct sector while preserving their local checks. A rejected final
X measurement uses the true Born probability. This method relies on
the circuit structure and noise assumptions above.

[Recorded attempts](factory-runs.json) use seed 42. The site column is
the entire strip, and peak counts simultaneously occupied sites including
reset ancillas. Times assume one microsecond per complete round.

| d | Sites | Peak | Rounds | Time | Measurements | Detectors | S used | Final (x,z) |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| 3 | 448 | 152 | 7,000 | 7 ms | 391,412 | 282,845 | 8 | (0,0) |
| 5 | 1,008 | 396 | 10,500 | 10.5 ms | 1,543,028 | 1,272,822 | 9 | (1,0) |
| 7 | 1,792 | 752 | 14,000 | 14 ms | 3,897,460 | 3,394,059 | 7 | (0,1) |

All three clean shots release |T⟩ after frame correction. The distance-5
run uses 4,515,740 physical CX gates, 4,860 CZs, 15 raw T seeds and 15 Y
preparations. The [detector stream](../php/walk_syndrome.py) includes
14,928 comparisons across lap boundaries. It produced no events. The
meter peaked at 487 retained measurement and check bits, excluding its
tables, scratch space and the matching decoder's much larger buffer.

A second pass reconstructs the controller solely from timed DIN samples,
the fixed design parameters and the packed measurements, low bit first
in each byte. It recomputes the next template, every adaptive decision and
the frames. The [Icarus testbench](../tests/test_walk_frame.py) drives
the two connected RTL modules with DIN and the internally reconstructed
packets. All eight recordings passed across 74,724 sampled clocks,
including the serial program and rejection. Unused input times are driven
unknown. The quantum gate drivers and the matcher run in software.

### Raw T faults

A raw Z fault on rotation k contributes its five-bit mask to an XOR.
Bits 1–4 of the result are the rejection syndrome. Bit 0 says whether a
released state has a Z error. This last bit is a diagnostic available
only to the experiment. In the physical runs at d=3 and 5, a fault on
seed 1 gives syndrome 3 and rejection. Faults on seeds 6, 7 and 10 give
21⊕14⊕26 = 1, so the machine releases Z|T⟩ with all four checks positive.

For independent raw Z errors, enumeration gives 35 undetected bad
triples. At p=0.001 it gives acceptance 0.985104581 and error conditional
on acceptance 3.51054 × 10⁻⁸. This calculation assumes perfect Clifford
operations, measurements, decoding and Y preparations. The raw seed site
has no protection against an actual state error during preparation.

## In-line decoding with a deadline

For this factory the experiment uses **local detector formation followed
by bounded-window matching**. The earlier
[filter and automaton](walking-inline.md) were tested on a single seam.
A lap gives enough scheduling room to try the full detector graph first,
including the Y source, split and retirement checks. The experiment keeps
the classical computation noiseless and leaves matcher hardware open.

1. Form each deterministic parity as soon as its last report arrives.
   For every surviving stabilizer, XOR the outgoing sign of the old lap
   with the input contraction in the new lap. Source checks enter the
   same interface. The four distillation checks are logical results and
   stay separate from the detectors.
2. The [matcher](../php/walk_readout.py) sees one lap, its incoming
   stabilizer signs and d rounds of the next lap. Write H for the binary
   detector matrix and F for the logical and outgoing-sign parities.
   Each reported bit has at most two detector endpoints here. Decode the
   observed events by minimum-weight matching with equal edge weights
   and use F on the predicted flips to correct the frame packet and
   carry. Ties between parallel edges use circuit order.
3. Reuse the same noisy prefix next time. Commit only the current lap.
   A T or CHECK lap looks into an unconditional wait. When that wait
   looks into the adaptive lap, the branch has already been chosen.
   An incorrect branch ends that replay immediately. The experiment
   never uses subsequent measurements from a path it failed to follow.
4. After acceptance compare three cuts. Stop immediately, keep walking
   for d noisy receiver rounds, or stand still for d noisy receiver
   rounds. A stationary cycle measures each incoming stabilizer directly
   and leaves both logical representatives unchanged. These extra
   measurements belong to the receiving station. No logical output is
   measured in this test.

### Two places where standing still helps

Growing a T while walking measures the seed on the first step. A
[single flipped report](../tests/test_walk_inject.py) there can silently
change the ZZ sign, even with both endpoint syndromes. Repeating the
stationary checks before launch costs one extra local round relative
to d moving rounds and fits inside the existing T lap.

There is a second ambiguity exactly at the output. For d=5 the ACCEPT
lap has 2,436 reports. With a moving receiver, flips of reports 2,412
and 2,440 have the same detector signature individually, yet differ on
the outgoing Z-frame bit and a carried check. The second report is
already in the receiver. Indices start at zero. Extra time downstream
does not resolve which side of this moving cut owns the correction.
Parking the receiver makes the check signs repeat without adding
transport byproducts.

The [shortest-path calculation](../php/walk_handoff.py) finds the fewest
flipped reports with **zero detector change** and a changed sign. The
graph has two copies of each detector for the running sign parity. An
odd cycle goes from one copy of a vertex to its other copy. The
[explicit witnesses](factory-distances.json) satisfy both parity
conditions when substituted back into H and F.

| d | T decision after parked growth | Last (X,Z), open | Last (X,Z), moving | Last (X,Z), parked |
|---|---:|---|---|---|
| 3 | 3 | (3,1) | (3,2) | (3,4) |
| 5 | 5 | (5,1) | (5,2) | (5,6) |
| 7 | 7 | (7,1) | (7,2) | (7,8) |

Each column assumes correct inputs to that one window. A weight-two
silent change can already make two possible single faults ambiguous.
An individual frame discrepancy at a moving cut may still be locally
correctable by the consumer. These distances do not establish a fault
distance for the composed algorithm.

### Replay results

[All counts](factory-handoff.json) use 1,000 independent readout-noise
draws on **one clean physical trajectory per distance**, repeated for
each strategy. Each measurement report flips independently with
probability 0.001 in this table. Quantum operations and actual projective
outcomes are ideal. The same random seed pairs the three handoffs up to
the final cut. The JSON includes a second sweep at 0.0001.

| d | Wrong S | Wrong release | Full agreement, open | Moving | Parked |
|---|---:|---:|---:|---:|---:|
| 3 | 178 | 6 | 809 | 811 | 812 |
| 5 | 0 | 0 | 992 | 997 | 1,000 |
| 7 | 0 | 0 | 989 | 996 | 1,000 |

Full agreement requires every branch, the release decision, the X and
Z frame bits and all d²−1 stabilizer signs at the output. For d=5 the
open cut has five wrong frames and eight wrong stabilizer sectors, with
overlap. The moving receiver has three of each. The stationary receiver
has zero of either in this sample. Zero observations in 1,000 draws
cannot resolve a rate near 10⁻⁸. The experiment measures record
agreement under one noise channel, separately from the raw-state
distillation calculation.

## Reproduce the machine

From the repository root use Python 3.11 or newer. The Y masks for
d=3,5,7 are bundled. The full distance-7 trajectory can take several
minutes.

```sh
python -m pip install -r requirements-walk.txt
python -m php.walk_factory verify --p .001
for d in 3 5 7
do
    python -m php.walk_factory run -d "$d" --save "build/factory/d$d-0.json" --vcd "build/factory/d$d.vcd"
done
python -m php.walk_factory rom -d 5 build/factory/d5-rom.jsonl.gz
python -m php.walk_factory audit build/factory/d5-0.json
python -m php.walk_factory run -d 3 --serial --save build/factory/d3-serial.json --vcd build/factory/serial.vcd
for d in 3 5
do
    python -m php.walk_factory run -d "$d" --faults 1 --save "build/factory/d$d-1.json"
    python -m php.walk_factory run -d "$d" --faults triple --save "build/factory/d$d-608.json"
done
python -m php.walk_factory readout build/factory/d5-0.json --shots 1000 --p .001 --receiver parked
python -m php.walk_handoff
python -m unittest discover
python -m tests.test_walk_frame build/factory/d*-*.json
```

Use `--receiver open` or `--receiver moving` for the other cuts.
The readout seed is 420. These sampled results are separate
from its analytical raw-Z controls. Icarus Verilog and vvp are needed
for the RTL comparisons. An optional archive regeneration test reads
GIDNEY_Y_ZIP as described in the [Y notes](walking-inline.md#reproduce).

The [circuit-level experiment](walking-noise.md) follows the physical
trajectory even when the decoder requests the wrong gate. The results
above remain the readout-only baseline. Measuring the full decoder's
latency, including communication, remains open.
