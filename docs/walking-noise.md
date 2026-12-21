# Circuit noise and a walking T decoder

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

The [local decoding experiment](walking-local.md) now runs every window
without a matching fallback, tests backpressure, and follows the silent
seed fault through the final distillation checks.

[Physical machine](walking-factory.md) · [Measurements and counts](walking-noise.json)

At distance 3, lap 63, the raw ZZ bit is
1. The walking decoder says to flip it. Full-window matching says to leave it
alone. The incoming X frame is 1, so the two proposals request opposite gates.
This recording lets the walking decoder decide. Lap 64 makes a Y state, lap
65 uses it in S, and the program eventually rejects. The simulator can tell
that matching had the correct sign here. It cannot attribute rejection to
this decision alone. The example was selected to show a disagreement.

## What is a Clifford shadow?

It is the part of the simulation that generates a physical measurement record
using only Clifford gates, stabilizer preparations and Pauli measurements.
In the [original simulator](walking-factory.md#what-ran), replace each
raw |T⟩ by |+⟩ in that copy. Keep the actual phases elsewhere. The
[noisy implementation](../php/walk_raw.py) can even restart this copy at
a lap boundary with the appropriate stabilizer signs. Neither trick is a
physical step in the processor.

Why does this work? For a fixed record before the final X measurements, each
gate on the data is proportional to a unitary. For instance, the two diagonal
entries left by a ZZ injection with either equatorial state have equal
magnitude. Their relative phase changes the output, while the norm gives
the same record probability. Pauli faults preserve that property. The
[small matrix tests](../tests/test_walk_kraus.py) exercise the individual
instruments. This argument is specific to this circuit.

The [logical simulator](../php/walk_logical.py) keeps all 32 exponents of
exp(iπ/4) modulo eight and distinguishes the true Pauli frame from the
controller's estimate. At T, the true instrument and physical X frame
determine the rotation sign. The controller's two guesses determine whether
to request S. The physical simulation executes the requested operation even
after a mistake. During CHECK it computes a Walsh transform over D1 through
D4, samples the **joint** X outcome by the Born rule and retains the
conditional two-component state of D0. Changing a reported logical X
sector by a logical Z column preserves the local checks. Rejected states
get their own X readout. This treatment matters because wrong branches can
give partially overlapping states and correlated X outcomes.

## Physical fault model and decoder interface

The [lap compiler](../php/walk_faults.py) instruments the actual reset,
gate and measurement layers of the [double tape](walking-factory.md).
That includes the adjacent surgeries, walking memory, injection, Gidney Y
source and launch, conditional gate, readout and handoff.

* Each ordinary reset gets a wrong eigenvalue with probability p. Each
  measurement bit flips with probability p.
* Each one- or two-qubit Clifford gets a uniformly random nonidentity Pauli
  on its support with probability p. An occupied site left idle gets a
  one-qubit depolarizing error with probability p/10 **per layer**.
* Each raw T preparation separately incurs a Z with probability 0.001.
  It enters once, in the phase calculation. Subsequent seed operations
  and idles have the same noise as the other sites.
* The locations are independent. A two-qubit channel can cause several
  correlated events. The sampler keeps the correlations. Only graph
  construction for matching uses a decomposition. Classical circuitry
  is reliable. Leakage, crosstalk, coherent errors, correlated bursts and
  classical faults are outside the experiment.

The [sampler](../php/walk_noisy.py) works a lap at a time. Auxiliary input
and output stabilizer probes let us describe open channels. At each join
the two comparisons use the same hidden sign, which cancels by XOR.
[Stim's Pauli observable annotations](https://github.com/quantumlib/Stim/blob/main/doc/gates.md#the-observable_include-instruction)
label how faults change complementary logical axes. These labels are for
scoring and for compiling the fault graph. No such probe or label is a
measurement supplied to the controller.

A window contains the current lap and the first d rounds of the following
operation where available. Decode a **14-bit correction and a separate
outgoing stabilizer correction**. The first ten bits correct the X and Z
byproducts on five wires. Four more are available for operation-specific
signs, such as T's ZZ outcome at bit 10 or the four final X outcomes. Carry
the predicted stabilizer correction into the first comparisons of the next
lap. Only the current lap's correction is committed. The following d rounds
will participate again. A [blind replay](../php/walk_blind.py) reconstructs
the controller using packed physical reports, the design and noise priors.
It compares against debug metadata after reconstructing the trace.

The acceptance decision is made before scoring. Released states spend d
noisy rounds in stationary memory. Their reports contribute the lookahead
for the release frame. A final ideal syndrome closes the receiver for
**scoring only**. This scores a recovered state. It leaves longer-term
receiver operation and any additional waiting for communication open.

## What the automaton actually controls

The [T station](../php/walk_seed_ca.py) has a parked seed and an incoming
patch D4. Keep Z detectors for both through their d moving merge rounds.
Use a stationary origin on the dock until launch and subtract the alternating
SE/NE displacement from the other checks. Use both moving frames after
launch. A change of parity representative includes the left Z checks
**through the first merge round**, which still compares separate patches.
Interior graph edges then carry zero sign. Only designated boundary
absorptions flip the answer.

The [radius-four filter](../php/walk_filter_rtl.py) inspects the original
hit pattern in parallel. It removes isolated adjacent pairs, selected
two-hop pairs, small connected sets admitting a two-fault explanation and
certain boundary events. The register pipeline uses eight clocks and four
future detector slices. Remaining hits go to [two levels of cells](../rtl/walk_automaton.sv)
in the co-moving frame. The timers are 2 and 4, with seam changes at
merge ages 0, 4 and 12. Each update includes a drift opportunity, a vote
and movement pass and two extra movement passes. Empty slices drain the
frozen prefix. A promotion escaping the last modeled level off the seam
raises a flag. This is a finite adaptation of
[Selub, Bhardwaj and Lake, §§6 and 8](https://arxiv.org/pdf/2609.11457#page=100).
The [earlier experiment](walking-inline.md) gives the local rules and tests
a different geometry with two incoming encoded patches.

The [buffered head](../php/walk_seed_head.py) takes its events from the
same hardware meter as the rest of the machine. For d = 5, one lap has 84
rounds, with positions numbered from zero.

| Position | Action |
|---|---|
| 1–11 | Store 284 selected bits from rounds 0–10. XOR in the previous raw outgoing signs at position 1. |
| 36 | The previous window's correction is available. Fold it into the first slice and begin replaying one slice per clock. |
| 62 | Latch the correction and flag. Hold them through the following wait lap. |
| Next lap, 35 | The frame tracker uses corrected ZZ ⊕ incoming X₄ to select S or DUMP. |

In **walking** mode an unflagged answer controls ZZ even if the full graph
disagrees. A flag uses the graph answer. The graph still updates the other
packet bits and outgoing stabilizers. The T decoder does not perform full
state recovery or decode the other surgeries. Its output arrives early
enough to explore a shorter wait. The implemented program keeps one wait
lap and the original commit timing.

### Same checks, four decision rules

Each column below counts 100,000 trials on the physical T prefix at d = 5,
with known incoming stabilizer signs. Wrong counts exclude flags. The
last count uses matching on these same prefix checks for flagged trials.
The raw phase channel does not change this particular ZZ sign.

| Method | Wrong / flags / after fallback at p = 0.0001 | Wrong / flags / after fallback at p = 0.001 |
|---|---:|---:|
| Automaton | 302 / 3,253 / 331 | 2,602 / 27,858 / 3,000 |
| Filter | 62 / 1 / 62 | 722 / 903 / 747 |
| Filter then automaton | 62 / 0 / 62 | 764 / 268 / 776 |
| Prefix matching | 62 / 0 / 62 | 663 / 0 / 663 |

[Low-rate results](walk-seed-ca.json) · [Stress results](walk-seed-stress.json)

The main improvement here comes from the filter. The automaton reduces
the number of deferrals. In the stress test it also commits more wrong
answers than deferring every residual to matching. In the full factory at
d = 5 and low p, 14,999 unflagged decisions agreed with the wider graph
and one deferred. At high p, 52 deferred and 22 unflagged decisions
disagreed with the wider graph. Of those, the wider graph had the correct
ZZ correction 21 times. This comparison is made at the same decision
on the trajectory the walking processor actually took.

### A physical limit near the seed

At all three distances there are 29 individual Pauli alternatives flipping
the sign without a Z event in the projected prefix. The corresponding
error mechanism has probability 0.0002733 at low p. There is also a
one-hit signature with two possible signs, with probabilities 0.0003066
and 0.0003399. For this signature both local and prefix matching rules
use the more probable sign. Some prefix ambiguities can be visible outside
the prefix.

A [specific regression](../tests/test_walk_seed_ca.py) goes further.
Inject X on site 75 at (67,1) during the first round of the d = 5 T lap,
after four ticks. It flips only observable 10. **Every detector in the
whole lap, including the closing check comparisons, is quiet.** There is
no detector evidence for the decoder to use. An X on a raw equatorial
resource can reverse the effective rotation. A wrong branch at injection
is not automatically a bad released state. [Following that fault through
all 15 positions](walking-local.md#the-silent-seed-error) gives rejection
with probability one half and a perfect state on acceptance when the
rest of the factory is ideal.

## The remaining windows

[walk_processor](../rtl/walk_processor.sv) connects the resident
[program](../rtl/walk_factory.sv), [meter](../php/walk_meter_rtl.py),
[graph engine](../rtl/walk_graph.sv), walking head and [frame tracker](../rtl/walk_frame.sv).
The resident program takes one start bit on DIN. Clock and reset are
separate. Physical measurements and optional matching replies are internal
interfaces in the proposed design. The present simulator supplies these
from a recording and a software replay. DOUT returns a leading 1, acceptance,
X₀ and Z₀. A sticky fault invalidates the job if the graph engine misses its
deadline or a required answer is unavailable. The frame tracker has no
access to the true fault labels.

The [compiler](../php/walk_processor.py) builds 18 graph tables, one per
ordered pair of current and following commands used by the resident loop.
Each edge carries an XOR for packet bits and endpoint predictions.
The implementation has three distinct modes.

* **Graph only** consumes adjacent pairs, direct boundary hits, then
  two-hop pairs. Remaining hits take precomputed cheapest paths to a
  boundary. All four passes run in RTL. It keeps the result even if the
  certificate below fails. At d = 5 and low p, 645 of 1,000 attempts were
  accepted, 36 impaired, with mean conditional infidelity 5.04%. This
  includes using the same decoding rule in the simulated receiver.
* **Guarded** checks a sufficient condition for an isolated correction
  before removing any hits. On failure the entire window goes to
  [matching](../php/walk_graph.py). In hardware simulation, matching
  replies come from a blind software replay. The testbench checks every
  request and reply against the branch actually selected by the circuit.
* **Walking** uses the guarded graph plus the early T override above.
  The assistance port supplies the original graph answer, so the actual
  override takes place in RTL. The testbench checks the graph bit, local
  correction, flag, packet, frame, checks, commands and final response.

### What does the graph certificate guarantee?

Work in the positive-weight graph **after** decomposition and parallel-edge
merging. Let m be 0.999 times its smallest edge weight. Accept a pair only
if each hit's only adjacent hit is its partner and the connecting edge
costs less than 2m. A singleton must have no other hit within two edges
and a direct boundary cost below 1.5m.

Give each paired endpoint half of its edge cost and each singleton its
whole boundary cost. These prices sum to the proposed cost. Every unused
connection between two paired hits takes at least two edges. If a singleton
is involved it takes at least three. In either case the path costs strictly
more than the sum of those two prices. A paired hit cannot terminate more
cheaply at a boundary, and an alternative boundary path for a singleton
takes at least two edges. This certifies the minimum for this graph. It
does not identify the true physical fault, resolve ambiguous parallel
edges or certify any subsequent walking override.

The **components** software variant partitions each graph before decoding
by connectivity with boundary vertices removed. A boundary can absorb
arbitrarily many endpoints. It creates no coupling between these regions.
Solve certified regions independently and send only the remaining detector
hits to matching. The current version masks the other vertices in the
matching input. It still invokes matching on a full-size graph. Counts
measure work presented to the decoder, not achieved speedup.

| d = 5, 1,000 attempts each | p = 0.0001 | p = 0.001 |
|---|---:|---:|
| Full windows certified | 113,790 / 124,000 | 1,423 / 124,000 |
| Nonempty regions sent | 11,320 / 687,731 | 654,340 / 1,171,981 |
| Hits sent | 56,572 / 1,867,689 | 11,952,837 / 18,389,078 |
| Fraction of hits sent | 3.03% | 65.00% |

Counts include lookahead and carried endpoints. They exclude scoring the
receiver. Both splits were cross-checked against full matching, including
all outgoing corrections. In the d = 3 low-rate run the whole-window
test certified 122,632 of 124,000 windows.

## Released states

These are [full raw-record attempts](walking-noise.json), with one wait
lap and seed 420. The first six rows use matching on every window. The
last two allow the walking head to control S, with a guarded graph for
the other results. Impaired means fidelity below one after recovery and
the declared frame. Infidelity is the mean of 1 − |⟨T|ψ⟩|² over accepted
conditional states. No observations of impairment in a sample do not
establish a zero error rate.

| Method | d | p | Accepted / tried | Impaired | Mean infidelity if released |
|---|---:|---:|---:|---:|---:|
| Matching | 3 | 0.0001 | 828 / 1,000 | 26 | 2.72% |
| Matching | 5 | 0.0001 | 952 / 1,000 | 0 | 0 observed |
| Matching | 7 | 0.0001 | 477 / 500 | 0 | 0 observed |
| Matching | 3 | 0.001 | 55 / 1,000 | 37 | 43.64% |
| Matching | 5 | 0.001 | 140 / 1,000 | 70 | 43.93% |
| Matching | 7 | 0.001 | 264 / 500 | 10 | 3.79% |
| Walking | 5 | 0.0001 | 952 / 1,000 | 0 | 0 observed |
| Walking | 5 | 0.001 | 134 / 1,000 | 57 | 36.57% |

A difference in an early sign can change subsequent gates, which
trajectories are batched together and which samples survive. Compare the
two decoders on the same checks for a direct test of the sign decision.
These small output samples do not establish a ranking or a threshold.
The wrong_s field compares the chosen S to the request in the true
incoming X frame. One earlier error can affect several such comparisons.
At d = 5 and low p, 18 attempts had at least one discrepancy, seven of
those were accepted, and all seven had unit recovered fidelity.

## Classical resources and outstanding work

[Generic synthesis](walk-seed-head-synth.json) uses Yosys and ABC with
six-input lookup tables. The rows include the T buffer, filter, automaton
and parity reductions. They start at the detector bus and exclude the
meter. The same test vectors passed 10,080 clock checks in RTL and 10,080
after mapping, including independent incoming signs and delayed carry.

| d | Detector bits buffered | Ready offset / lap rounds | LUT6 | Flip-flops | Longest LUT path |
|---:|---:|---:|---:|---:|---:|
| 3 | 62 | 46 / 56 | 3,652 | 859 | 16 |
| 5 | 284 | 62 / 84 | 15,595 | 2,287 | 18 |
| 7 | 762 | 78 / 112 | 32,354 | 4,505 | 20 |

The separate [24-template meter](walk-meter-synth.json) at d = 5 uses
17,168 LUT6 and 593 flip-flops. The [two-patch benchmark](walking-filter-rtl.json)
and [its synthesis](walking-automaton-synth.json) use different input
wiring and include filter bypass.

In the d = 5 walking replay (`build/noisy/walking5.json`), the controller
runs 124 laps, returns 1100 and asks for 16 graph assists. After d rounds
of lookahead there are 30 round intervals before the latch. With eight
internal clocks per round the largest graph service was 141 of 240 clocks.
At an assumed microsecond per round that allows 30 µs. The controller uses
synchronous clock phases. Its simulation excludes matcher latency, memory
read timing and wire delay. These are recorded service counts, not bounds.

The current all-window engine is expensive. At d = 5 it has 11,400 hit
positions, a global priority encoder and 153,068 rows of 405 bits plus 379
labels of 158 bits. That is 62,052,422 logical ROM bits before replication
for ports. No complete placement, routed frequency, sustained throughput
or hardware matcher has been demonstrated. Walking currently means that
the input mapping tracks the moving checks. Transporting the classical
state on a physically local mesh remains an implementation problem.

The [follow-up experiment](walking-local.md) implements a finite queue,
tests the automaton on all five moving memories and replaces both decoder
stages with one local rule. Always-on matching remains the accuracy
reference.

## Reproduce

From the project root use the pinned [walk packages](../requirements-walk.txt),
Icarus Verilog and vvp. For one program, save a recording, independently
reconstruct its decisions, then run the integrated controller.

```sh
python -m php.walk_noisy -d 5 --decoder walking --raw --check-guard --shots 1000 --save build/noisy/walking5.json
python -m php.walk_blind build/noisy/walking5.json
python -m php.walk_processor build/noisy/walking5.json
python -m php.walk_seed_ca -d 5 --shots 100000
python -m php.walk_seed_head -d 5 --out build/walk_seed_head.sv
python -m unittest tests.test_walk_noisy tests.test_walk_seed_ca tests.test_walk_seed_head
```

The controller build writes the ROMs, inputs, testbench, log, waveform
and summary to build/walk-rtl/job5. For the lap-63 example set d to 3,
use one shot with --seed 432 --p .001, and give the processor --fast 12.
Exact seeded samples can vary by Stim build or machine. No debug fields
are program inputs.

```sh
python -m php.walk_noise_sweep
```

The sweep regenerates both prefix experiments, raw batches, first-shot
replays and waveforms. Use `--resume` to keep saved sample files.
For the mapped tests also install Yosys with ABC or yowasp-yosys.

```sh
python -m php.walk_automaton_synth --seed-head --export
python -m tests.test_walk_seed_head -d 3 5 7
python -m tests.test_walk_seed_head -d 3 5 7 --mapped
python -m php.walk_automaton_synth --export
python -m tests.check_walk_automaton_mapped
python -m php.walk_meter_rtl -d 5 --synth
```
