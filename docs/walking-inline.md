# A moving S gate and a deadline for ZZ

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

The [circuit-level extension](walking-noise.md) puts this rule in
SystemVerilog, adapts it to the parked T station and uses its result
in a full 15-to-1 job.

[Numerical results](walking-inline.json) · [Ring geometry](walking-ring.md)

The [double-tape factory](walking-factory.md) now uses this Y source
in a complete distillation job. It reserves a lap for feedback and
tests a bounded history of noisy readouts through the output handoff.

**The Y state can enter the walk. The hard part of the adaptive gate is
delivering one reliable bit on time.** There are two experiments here.
One uses the published Y preparation and consumes it in a moving S gate.
The other asks how well a local classical machine can recover the incoming
ZZ parity from just the measurements available when the bridge leaves.
Only the second experiment runs the local decoder.

## From a fixed Y source to a moving S gate

![A parallel Hadamard layer aligns the launch axes. A five-round moving bridge then couples the source to the data.](walking-s.svg)

Gidney's [Inplace Access to the Surface Code Y Basis, §2](https://arxiv.org/pdf/2302.07395#page=3)
already uses walking. In the transition, one triangle runs a conventional
cycle while the other moves checks to align the checkerboard after exchanging
X and Z. That walk is faster and retains the distinction between data
and measurement sites. Our McEwen–Bacon–Gidney steps exchange their roles.

The simplest interface is at an ordinary square patch. In the auxiliary
lane reserve an empty slot, prepare at a fixed site and time the end of the
transition to the arrival of the empty slot. Then release the whole square
onto the SE, NE, SE, NE schedule. For a source occupying L walk clocks up
to launch, reserve ceil(L / pitch) vacant slots immediately downstream of
the launch slot as well. At launch the first occupied slot downstream is
then at least pitch + L ahead, so even at the start it was at least one
pitch away. This is a clearance proposal. The test uses an isolated pair
and does not schedule multiple stations or pass a live patch through the source.

[The launch adapter](../php/walk_y.py) takes the noiseless preparation prefix
of [Gidney's archived circuits](https://zenodo.org/records/7487893). It
maps source coordinates (x,y) to (2x+1, 2d−1−2y) and appends one layer of H
on data sites with x = 0 or with odd x+y and y ≠ d−1, in source coordinates.
This particular cut of the compiled CZ circuit leaves those data in rotated
bases. The pattern is specific to this archive.

At every odd d from 3 through 17, Stim verified all d²−1 signed checks and
logical Y = iXZ at launch, after SE and after NE. Each check needs at most
two transition records. The Y sign uses d(d+1)/2−1 records in the solutions
found here. Their parities give raw signs, which can still be wrong under
noise. The test closes the experiment with ideal commuting Pauli probes and
checks completeness and independence of the deterministic record parities.

[The S circuit](../php/walk_s.py) prepares the right slot B in Y and
walks the pair for two rounds, merges for d moving rounds, walks separately
for two more rounds and measures B in X. Write s for the sign bit of the
source, a for ZZ and b for the X readout, in transported logical coordinates.
Bit one represents eigenvalue −1. The output is

    Z^(s ⊕ a ⊕ b) S |ψ⟩.

So the source sign can arrive **after** the Clifford operation. Keep the
symbolic Pauli correction until it is needed. In the implementation, the
two transport frames entering Y_A X_B = i(X_A X_B) Z_A come from the
existing XX and left-Z experiments. With the preparation of A removed
and before any output probe, Stim checks the signed X → Y, Y → −X and
Z → Z flows through the channel. These are input-independent checks.

For noisy scoring only, A starts in |+⟩ and the surviving A is measured by
an ideal bank of checks and a Y probe. We use p = 0.001 per active gate,
uniform one- or two-qubit depolarization, basis flips at reset and readout,
ideal idles and full-record matching. This replaces the archived noise
model. Each row is 100,000 shots of this one input and observable.

| d | Detectors | Shortest graphlike error weight | Wrong corrected Y |
|---:|---:|---:|---:|
| 3 | 149 | 3 | 790 |
| 5 | 566 | 5 | 127 |
| 7 | 1,371 | 7 | 6 |
| 9 | 2,684 | 9 | 4 |

These finite graph searches leave the general circuit distance open.
The local two-CSS-sector rule below would need an interface for the mixed
checks at the diagonal twist. No such interface is assumed here.

## What actually needs a timely decision?

For an ideal |T⟩ = (|0⟩ + exp(iπ/4)|1⟩)/√2 in B, merge in ZZ. For
the even result, measure B in X. For the odd result, measure B in Y.
In the odd branch the surviving amplitudes before reading B are
exp(iπ/4) α |01⟩ + β |10⟩, up to normalization. The Y bra supplies the
missing factor of i in their ratio. Either branch gives T up to Z.

More precisely, suppose the physical inputs are X^x Z^z |ψ⟩ and
X^u Z^v |T⟩. Let a and b be decoded physical measurement bits, including
these incoming Pauli frames. Then

    choose Y iff B = a ⊕ x ⊕ u = 1
    x' = x
    z' = z ⊕ b ⊕ v ⊕ (u AND B).

[The matrix test](../tests/test_walk_inline.py) checks all 64 frame and
outcome assignments. Thus only a and the two incoming X bits are urgent.
The Z frame can wait. One could instead always measure X and conditionally
use the S station. Both routes need a branch bit eventually. The direct
Y readout on a populated moving lane and T-state production remain design
work. The stabilizer experiments do not simulate noisy T injection.

## What the classical cells see

The [prefix experiment](../php/walk_prefix.py) cuts the actual moving
circuit at a chosen merged round. It keeps that round's comparisons,
leaves data alive and appends just the incoming ZZ observable. Stim derives
the open time boundary from the truncated circuit. PyMatching gets no
later detectors or terminal data readout. This is an information benchmark
with unrestricted classical processing. At d = 5, cutting at merged rounds
1 through 5 gives shortest graphlike weights 1 through 5. Repeating the
same co-moving reset fault all the way to the cut flips the raw parity
silently. A faster classical computer cannot see the missing endpoint.

For a Z check at doubled position (x,y) in zero-based round t on width W,
the pair's co-moving coordinates are

    i = ((x − t) mod W)/2
    j = (y − (t mod 2))/2.

A check compares the current contraction with the preceding expansion.
The new seam has no comparison on its first round. Use those first signs
to initialize the measurement. Define G as the XOR of all pre-merge Z
detector bits on the **left** patch. Replacing the original raw record
parity R by R' = R ⊕ G telescopes all interior terms. At distance 5 with
12 approach rounds this leaves 66 raw Z readout bits, all within two
columns of the bridge center. In general the count observed is
d × approach + d + 1.

For a recovery edge u–v, change its ZZ label by g(u) ⊕ g(v), where g
is membership in G and g(boundary) = 0. In the tested circuits all
two-ended edges now have label zero. The only marked terminations are
the two facing boundaries before the join and the opening of the seam.
Thus the entire decision in this gauge is

    corrected ZZ bit = R' ⊕ parity of recoveries absorbed at the marked opening.

The gauge applies to the specified preparation and sign convention.
[Regressions](../tests/test_walk_prefix.py) include a wrapped pair and an
ideal Bell-reference fixture with both logical outcomes. The latter hides
the two reference readouts until after the decoder returns its bit.

## The streaming rule

The earlier [planar toy](planar.md) was a memory experiment.
[Balasubramanian, Davydova and Lake](https://arxiv.org/abs/2412.19803)
give a local toric memory. The especially relevant construction is
[Selub, Bhardwaj and Lake, §§6–8](https://arxiv.org/pdf/2609.11457#page=54)
because it includes [how to commit a surgery sign](https://arxiv.org/pdf/2609.11457#page=100).

1. [Meter](../php/walk_inline.py) consumes one round of measurement bits
   at a time. It retains the last readouts, forms new events and accumulates
   R'. In the batch experiments a machine word runs many independent shots.
2. The optional **local filter** works on the actual Z detector graph
   before changing geometry. Adjacency is an allowed single-fault edge.
   The filter sees a ball of radius four in the bulk graph. Boundary
   terminations do not connect distant sites. Explain an isolated pair
   by one edge, a connected triple by an edge and a boundary termination,
   and four connected hits by two disjoint edges when possible. Also join
   two isolated hits two edges apart if neither sees a third hit within
   two edges. A remaining isolated singleton can terminate one step away
   or at two steps if the nearest labels agree. Send unresolved components
   on unchanged. All decisions use the original hits. This needs at most
   four rounds of lookahead and a nine-round rolling window.
3. Compress a remaining Z event to (i − [i > d], floor(j/2)).
   This contracts the pair of seam vertices in each row. Coincident
   charges cancel. In the checked undecomposed fault models each Z
   signature has at most two endpoints and each bulk fault spans at most
   two spatial steps and one time step. This local change of graph can
   still affect decoding quality.
4. [The automaton](../php/walk_ca.py) implements a small uncompressed
   version of the message, timer, drift and seam rules. Three directional
   message channels attract defects. Defects move left with priority over
   down, annihilate in pairs and promote when their timer expires. The
   outward drift sends the inner half of each original patch toward the
   old seam. Before a layer joins, absorption there toggles the sign. The
   lowest layer joins immediately, so a defect can ascend to an older
   version of the geometry. During the merge an extra absorbing seam
   above the last layer catches final promotions. A promotion elsewhere
   above that layer raises a failure flag.
5. The trial uses timers 2 and 4, delay multiplier 2, q = 1, two extra
   motion substeps, and outward drift every ten steps starting at t = 0.
   Closure offsets are 0, 4, 12. The upper layer is untimed outside the
   temporary merge interval. The replay aligns the two paths by processed
   step, so the four-step input delay is additional. For a d-round cut
   with d < 12 we drain the classical state with empty inputs for 12−d
   more steps. This is a heuristic for a frozen record. It does not use
   later comparisons or model a physical split. A separate 12-round trial
   uses a genuinely longer moving rectangle. It would require moving
   the existing exit contacts.

The finite rule borrows the clock choices from
[§6.8](https://arxiv.org/pdf/2609.11457#page=76) and uses the left priority
of Algorithm 5. This differs from the [authors' numerical memory code](https://github.com/a7b/local-decoders/blob/main/phenomenological/surface_ca.py).
The rectangularization, short timers, filter and open cut are experiments
here. The [surgery analysis](https://arxiv.org/pdf/2609.11457#page=95)
uses a growing hierarchy and sufficiently separated operations on a
different geometry and noise model. It gives no threshold for these trials.

## Measurements and tradeoffs

Each row below uses the same 100,000 noisy shots across decoders, with the
original d-round moving merge and 2d+2 approach rounds. The two numbers
in each local column count **wrong unflagged decisions / flagged shots**.
A flag produces no usable branch. The filter flags any residue. The
automaton flags a promotion away from the seam above its last layer.
The rightmost column counts matching errors on the entire physical prefix.

| d | Automaton alone | Filter alone | Filter then automaton | Prefix matching |
|---:|---:|---:|---:|---:|
| 5 | 4,588 / 26,145 | 197 / 1,246 | 254 / 401 | 93 |
| 7 | 1,140 / 39,315 | 18 / 6,113 | 76 / 1,841 | 15 |
| 9 | 952 / 39,203 | 0 / 14,930 | 38 / 2,988 | 2 |

For example, a single readout fault at site (9,3) in round 7 of the
distance-5 experiment triggers (2,2) and then (1,1) in successive
co-moving rounds. A drift step separates the pair before annihilation,
and a promotion later flags the shot. The local filter sees an ordinary
edge and cancels both events. In the 12-round experiment the bare
automaton flags 103 of 3,007 single-fault signatures. The filter handles
all of them. In the original five-round head it also recovers all
1,969,120 XORs of two distinct nonempty Z signatures. Those combinations
include ones that could be mutually exclusive at a single gate.

For a practical interim design I would retain the prefix and call matching
on the filter's flagged shots. At d = 7 that gives **32 wrong signs**
in 100,000 shots. Putting this small automaton between the filter and
fallback matching drops calls from 6,113 to 1,841 but raises total wrong
signs to 87. These fallback numbers were scored by consulting the same
prefix matcher on flagged shots. Running it selectively still requires
a bounded-latency implementation and enough buffering. They do not
measure wall-clock speed or demonstrate a threshold.

## Delivering the answer

Carry the classical cell contents, including messages in flight, by the
same diagonal hop as the quantum walk after each update. The local table
lookups and short neighbor paths in the simulator are abstract. A physical
implementation needs extra local subclocks. With just one hop per round
a signal moving east cannot gain on an eastbound patch. Also reserve
time to XOR the sign contributions and OR the flags across the patch,
then distribute the decision. The scalar operations in the simulator
omit that wire latency.

For a frozen prefix and one decoder update per quantum round, the filtered
two-layer trial finishes internal processing at merge entry + 4 + 12.
For d = 5 that already exceeds the 12-round slot pitch before any final
reduction. Place the adaptive station downstream by the measured latency
plus communication slack. Keep both patches walking independently after
split until the choice of ancilla readout is available. Local reductions
and broadcasts over a patch need order d hops. An order-d pipeline is
plausible with faster fixed-rate classical cells. The present experiment
does not establish a one-pitch branch, concurrent split decoding, both
outgoing Pauli frames, or operation over successive gates. Those require
keeping the live decoder state across contacts and checking a growing
hierarchy with bounded hardware per site.

## Reproduce

From the repository root with the optional walking dependencies installed,
run the following commands. Published data stay external. The command
line checks the archive hash. All reported samples use seed 420, Stim
1.16.0 and PyMatching 2.4.0. Exact sample counts may vary by architecture.

```sh
python -m php.walk_replay
python -m php.walk_inline -d 5 7 9 --shots 100000
python -m php.walk_inline -d 5 --pairs
curl -fL https://zenodo.org/api/records/7487893/files/circuits.zip/content -o /tmp/gidney-y.zip
python -m php.walk_y /tmp/gidney-y.zip --distances 3 5 7 9 11 13 15 17
python -m php.walk_s /tmp/gidney-y.zip -d 3 5 7 9 --shots 100000
GIDNEY_Y_ZIP=/tmp/gidney-y.zip python -m unittest tests.test_walk_inline tests.test_walk_prefix
```
