# A cultivation station for the walking tape

**Cultivate in place. Walk away in the surface code.** At distance seven
the station fits across the end and beginning of F, one of the two
eight-panel factory lanes. The output leaves as the usual F0. The other
ring never stops. The fast distance-seven RTL can run a program using this source, raw
injection or the [15-to-1 program](walking-lake-program.md). The
cultivated state enters the same Bell and direct T circuits as a
distilled state. The station is fixed. Only its output walks.

[Step through a fault at the outgoing surface](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=cult&t=127&sub=4) · [Watch the retry](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=cultRetry&t=116&sub=3) · [Viewer controls and checkpoints](gallery.md#cultivation)

## Run the program

Use the [walking dependencies](reproduction.md#simulate-a-program) and
Icarus. All the circuit data needed to run this experiment are included.

~~~sh
mkdir -p build
python -m php.walk_lake_program --supply cultivated -o build/cultivated.lake
python -m php.walk_lake_pair build/cultivated.lake --flyby --p 3e-5 --seed 1023 --trace build/open.json
python -m php.walk_lake_pair build/cultivated.lake --flyby --p 2e-6 --seed 1 --strike-at 0
~~~

The first shot accepts a state with four unresolved check signs. The
second injects a physical Z after the first T rotation, rejects at
round 128 and succeeds at 256. Compile with `--limit 1` and repeat the
strike to see exhaustion. Use `--supply distilled` or `--supply raw` to
change the source. The two earlier programs keep their original bytes.

| Direct T on D2, clean first attempt | Rounds | At 1 µs per round |
|---|---:|---:|
| Raw injection on D4 | 4,032 | 4.032 ms |
| Cultivation, Bell handoff and TAKE | 9,184 | 9.184 ms |
| 15-to-1, Bell handoff and TAKE | 147,728 | 147.728 ms |

All three runs apply the same operation with D3 and D4 as scratch.
The table measures [program time](walking-lake-program-timing.md) through
the last physical action. It excludes the 657 diagnostic rounds at the
end. The three resources have different error mechanisms. The ratio
of their times says nothing about relative fidelity.

The [repeated-supply experiment](walking-lake-pipeline.md) keeps this
station on F, overlaps the next request with data readout, and uses D4
as the Bell receiver. Its experimental B-format schedule reduces a
single direct T to 3,808 rounds. The timings and instruction limits
below describe the installed A-format controller.

## Where the station goes

~~~text
                            Direction of travel →
Factory lane F     ... | panel 7          | panel 0           | panel 1 | ...
                         7 data + helpers   5×5 grows to 7×7    F0 walks →
                                └── ZZ ──┘

Work lane W        ... |                  |                   |         | ...
                                             W5 visits the fixed port
                                              ║   existing two panels   ║
Computer lane D    ... |                  |                   |         | ...
                                             D5 meets W5 for XX
~~~

The local ZZ operation along F transfers the state from one type of code
to another. Much later the [Bell port](forward-port.md) uses XX between
W5 and D5. The new station needs no direct couplings to D.

The protocol follows [Gidney, Shutty and Jones](https://arxiv.org/abs/2409.17595)
for cultivation and [Hirano et al., sections IV A–C](https://arxiv.org/pdf/2510.24615#page=7)
for lattice-surgery escape. [Liao et al.](https://arxiv.org/abs/2611.22035)
report a related distance-five hardware experiment. The numbers below
come from the tape experiments. We do not import a fidelity or yield
estimate from those papers.

The [layout check](../php/walk_lake_cultivation.py) uses the
[authors' generator at a fixed revision](https://github.com/yutakahirano/msc-ls/tree/e4c90b0236bf42e65d243772f3ca62e04bf9e449/src)
with the ZXZ extraction order. In doubled coordinates map their
$(x,y)$ to $(y-16,x)$ and wrap the first component modulo 128. This
transposes their patch into the tape's orientation. Logical X is
horizontal, Z is vertical and the new data are at odd, odd sites. The
49 output data sites and 48 check centers agree with
[the walking patch](../php/walk_circuit.py).

* The circuit touches 16 sites in panel 7 and 100 in panel 0. The latter
  includes three temporary seam sites. It occupies longitudinal
  positions −6 through 14 and transverse positions 0 through 14.
* All 1,060 CX operations use 197 distinct edges already exercised by
  one complete lap of a single walking F patch. Maximum degree is four.
  Of 216 directed pairs, two need the reverse direction on existing
  edges, from (126, 0) to (125, 1) and (127, 1). Hardware with
  directional CXs needs either these directions or basis changes.
* Reserve F and W exclusively during this experiment. There is no
  arbitrary stream of factory patches passing through a stationary
  state. The receiver D and work lane V continue normal memory cycles.
  The [one-slot pipeline](walking-lake-pipeline.md#repeated-supply)
  retains this exclusivity until the previous F and W retirements clear.

## From a physical seed to a moving patch

| Gate layers | Operation |
|---:|---|
| 13 | Inject and encode on seven color-code data qubits |
| 10 | Stabilize and check the flags |
| 12 | Two checks of the encoded T state |
| 18 | Prepare a distance-five X+ receiver, measure joint ZZ three times and read the color code in X |
| 6 | Expand into the distance-seven rotated code and extract checks |
| 18 | Three further rounds of stationary surface-code checks |
| **77** | **Total before any additional wait for a decision** |

At six gate layers per walking round a pitch allows 96 layers. This
counts layers in the generated circuit. It assumes comparable gate
durations and excludes controller latency and any extra basis changes.
Ten extra stationary checks bring the count to 137. The station can
start late enough to finish on an aligned cut. During a longer wait it
must keep extracting noisy checks. A factory lap takes 128 rounds.
The independent acquisition bench assumes perfect storage until the cut.

For a receiver in X+, the transfer byproduct is $X^{m_{ZZ}}Z^{m_X}$
up to phase. The bits are logical parities of physical records. Individual
outcomes on the seam can be random. The first walking extraction compares
its contractions with the **actual previous 48 check signs**. In a
physical implementation those signs pass locally to the F0 bank, along
with the two frame bits. The current simulator works with differences
from a reference record. Its ideal probes cancel at the interface and
are never inputs to a decoder. Dropping the departing checks makes
detectors nondeterministic. Dropping the logical byproducts makes the
logical output nondeterministic.

The station keeps the color-code and expansion records locally.
The walking Lake hierarchy starts on the ordinary CSS surface code.
It needs neither a Steane geometry nor a backlog of the full preparation.
This is similar to the [existing Y launch](../php/walk_lake_sources.py).
A translating color-code version would need new moving extraction
circuits, a schedule for the flagged rotations, and a mixed-code seam
that translates while measured. None is needed for an exclusive source.

## Evidence and its boundaries

The [recorded audit](walk-lake-cultivation.json) combines the following
checks. Each has a different scope.

1. **Actual T gates on the small code.** The
   [state-vector calculation](../php/walk_lake_cultivation_seed.py)
   replaces the generator's S proxies by the desired rotations. In our
   convention use T on the injection and first seven rotations, then
   T† on the last seven. Reversing these choices gives the conjugate
   state with squared overlap 1/2. The clean desired branch has unit
   acceptance and unit logical overlap to numerical precision.
2. **Single faults in the first 35 layers.** The sweep has 1,365
   active-gate fault alternatives and 726 occupied-idle alternatives.
   Of these, 1,552 always reject and 267 leave the target intact.
   Another 198 survive outside the code, and 74 have probability 1/2
   to survive outside the code. No accepted component with the wrong
   logical state inside the code was found. This is why the escape
   cannot simply trust successful T checks.
3. **Detecting the remaining syndromes.** In a separate Clifford
   calculation with no new faults, Pauli flips at Steane sites 1, 3
   and 6 generate the six independent syndrome bits. The first,
   second and third rounds of surgery distinguish 1, 32 and 64
   patterns cumulatively. Thus all nontrivial syndrome sectors are
   detectable by the third round under strict postselection.
4. **First moving pitch.** Use encoded X and Z inputs, plus a separate
   run of the full upstream S proxy (negative Y in this convention).
   Remove the ideal end measurement. Append 16 actual walking rounds,
   then close with an ideal diagnostic. The detector error models have
   no silent single term or equal detector sets with opposite logical
   bits. This test rejects *every* detection event through the pitch.
   It checks the interface, not the streaming decoder's acceptance rule.
5. **Actual Lake decisions.** Entangle the ideal Steane input with a
   reference and track both Pauli signs in the same noisy Clifford
   escape. Reject only on detections *inside* the station. For a fault
   invisible there, send the residual face to the walking decoder,
   keeping the true logical label hidden. All 171 distinct nontrivial
   single-fault outputs passed the Bell transfer, TAKE and corrected
   direct T operation. For paired faults the internal detection patterns
   must coincide to cancel. XOR their two output records. The union
   with the single outputs gives 13,971 nontrivial cases, including
   combinations that may be mutually exclusive physically. All resolved
   to the correct frame within 328 clean walking rounds in each of the
   three drift phases. This last check stops at F0.

The two-fault check excludes faults in the non-Clifford prefix, mixed
station and walking faults, and further noise during resolution.
In particular it does not establish a distance-three bound on the
entire gadget. The error models use nonzero noise to expose fault
signatures. Counting signatures gives no probability or threshold.
The strict reject rule is a useful first implementation. The
published complementary-gap rule would require a separate decoder,
a confidence threshold and a latency budget. Reusing the present
station matching interface would still require checking its handling
of correlated detector events.

## Scripted acquisition and alignment sensitivity

The [acquisition bench](../php/walk_lake_cultivation_port.py) replaces
only the first TAKE of the 15-byte direct-factory example. Rejected
attempts never create an F0 lifetime. While the station works, both
clocks advance and data syndromes continue. On acceptance, F0 leaves
at the next multiple of 128. PORT transfers its state to D5. TAKE
consumes D5 into D4. The usual two ZZ measurements and conditional
read execute the direct T on D2. The bench suppresses the five-wire
factory prefetch during TAKE.

| Event in a scripted example | Round |
|---|---:|
| Reject two attempts | 53, 121 |
| Accept the third | 257 |
| F0 departs | 384 |
| W5 and D5 meet | 2,080 |
| D5 holds the output | 3,808 |
| D4 holds the output | 6,160 |
| Direct T completes | 9,184 |

At one microsecond per round that is 9.184 ms. A first-attempt success
of the installed fast 15-to-1 direct T at seed 1 and `p=2e-6` takes
147,728 rounds.
These are different resource assumptions. We have not measured a
cultivated source with equivalent infidelity. Five data-noise runs
at $p=3×10^{-5}$ and seeds 1–5 succeeded for the scripted example
with ideal station storage. Injecting a hidden logical Pauli on F0
without a corresponding check pattern spoils the result.

A simple timing model allows one attempt per 128-round factory lap.
If the first success is on lap $n$ counting from one, the meeting
is at $J=2080+1152\lfloor n/9\rfloor$. The direct T ends at
$112\lceil(J+1656)/112\rceil+5376$. These expressions include the existing
112-round block padding and the unequal-ring rendezvous. In particular
any of the first eight attempts can supply the same first usable
meeting. [Timing tests](../tests/test_walk_lake_cultivation_port.py)
cover all 63 relative phases and the next lap. For independent successes
with probability 10% per lap and unbounded retries, geometric averaging
gives 9,979 rounds. At 1% it gives 21,458. These are sensitivity
calculations, not estimates of the station yield.

## Noisy trajectories and acceptance

The machine samples the entire preparation, including reports from
failed trials. The [trajectory simulator](../php/walk_lake_cultivation_prefix.py)
executes the first 35 layers on a small state vector. It samples
measurements, traces unused wires and projects the seven data qubits
onto one of 64 Steane syndrome sectors. It retains a complex logical
state and the representative Pauli for that sector. Moving the
projection earlier is valid here because the subsequent physical
measurements distinguish the sectors. An independent Pauli fault
permutes the labels. A different escape circuit or coherent noise
would require rechecking this reduction.

The [escape simulator](../php/walk_lake_cultivation_source.py) samples
the 42 Clifford layers on one half of a simulated encoded Bell pair.
The ideal reference labels both Pauli byproducts without measuring the
logical input. The transfer preserves the prefix amplitudes up to those
Paulis. Backward propagation supplies the XOR masks of sampled faults.
A [forward Stim test](../tests/test_walk_lake_cultivation_masks.py)
checks all 339 bits for each of 15,246 gate alternatives, 2,202 idle
alternatives and 21 boundary Paulis. Only 289 of those bits are escape
reports. The other 50 are noiseless simulation probes that cancel
at the cut or label the true logical frame. A negative control flips
the hidden logical amplitude without changing the reports. It passes
the checks and fails the final operator comparison as expected.

For this experiment a reset or report flips with probability $p$.
Each CX acquires a uniformly chosen nonidentity Pauli pair with
probability $p$. A rotation gets a single-qubit Pauli with probability
$p$, and an occupied idle gets one with probability $p/10$. All draws
are independent. There is no leakage or correlated control noise.

**Accept exactly when all 269 internal checks are zero.** The first
15 compare individual prefix reports with zero. The next 254 cover
the surgery, growth and stabilization. The decision uses no estimate
of what the walking decoder might do later. A nonempty outgoing cut
can be perfectly recoverable.

| $p$ | Accepted / 4,096 | Fraction | 95% Wilson interval | Accepted with a residual check or frame | At least one success in 3, estimated |
|---:|---:|---:|---:|---:|---:|
| 0.000002 | 4,090 | 99.85% | 99.68–99.93% | 0 | >99.99% |
| 0.00003 | 3,879 | 94.70% | 93.97–95.35% | 4 | 99.99% |
| 0.0001 | 3,449 | 84.20% | 83.06–85.29% | 10 | 99.61% |
| 0.001 | 675 | 16.48% | 15.37–17.65% | 26 | 41.74% |

The [survey](walk-lake-cultivation-yield.json) measures isolated
station yield. The last column substitutes the observed fraction $q$
in $1-(1-q)^3$, assuming independent attempts. Neither a herald nor a
zero residual frame certifies a correct logical amplitude. The samples
do not resolve rare logical errors. Leave strict rejection enabled for
the low-noise runs. At the high setting most three-attempt requests
would exhaust their budgets. The data ring can also independently
abort while the source retries. At $p=0.001$ the controller tests
with seeds 1 and 22 both stop at round 256 when the live decoder
rejects. The second station reply would have been a rejection in
the first case and an acceptance in the second. Neither can start
a third attempt or open the Bell port.

## The installed instruction and its wires

The new 15-byte sequence is `a3e6bcc33042f2d0da013fb2ad7bc5`.
The new request occupies two bytes including its CRC8. The header
is `0xe4`, `0xe5` or `0xe6` for one, two or three attempts. The normal
CRC32 covers the whole program. Only the first request may select
cultivation. This keeps the station clear of live factory patches.
A general `Image` request can run companion gates and update locals.
It always runs its actual 15-to-1 program. After a cultivated TAKE
the factory is empty, so a subsequent distillation request starts cold.
A clean mixed program applying a cultivated T and then a distilled T†
on D2 returned the identity on all eight input columns at round 156,912.

The [controller](../rtl/walk_lake_program.sv) issues block 47. While
the computer keeps walking, one factory lap provides 768 sublayers.
The first 691 leave F7 and F0 free of gates. The last 77 execute the
[station circuit](../php/msc_ls_d7.stim). There is no waiting with a
prepared resource in storage. A rejection discards the trial and
repeats the lap or returns exhausted. Success issues ordinary PORT
(block 34) and TAKE (43), skipping prefetch. The meeting starts at
2,080 regardless of which allowed attempt succeeded. D5 receives
the resource at 3,808, D4 at 6,160. The rest of the adaptive program
uses two ZZ contacts and the conditional X/Y read.

* **Program input.** The same serial load and data lines carry the
  whole sequence. The host provides no schedule, accept bit or sign.
* **Local instruments.** The [station RTL](../rtl/walk_lake_cultivator.sv)
  emits five bits per site on F7 then F0. Codes 24 and 25 command T
  and T†. The other codes use the walking gate convention. A local
  bus returns one bit per site with 304 scheduled measurement taps.
  The mask ROM computes the 269 checks, frame X from reports
  73, 110 and 111, frame Z from 70, 80 and 76, and the 48 outgoing
  comparisons from reports 256–303. Indices start at zero.
* **Handoff.** The [device](../rtl/walk_lake_device.sv) consumes the
  voted result internally. The frame initializes F0 and the face is
  XORed once into its first physical contraction. The slow decoder
  continues its existing data history through the trial. No earlier
  Steane records enter the hierarchy. RTL replicates local control
  and isolates disagreement. Faults on shared instrument pins and
  common timing remain outside this protection.
* **Timing.** Each ordinary walking row has six local sublayers. While
  `cult_ready` is asserted, sample `cult_gates` and return that
  slice's `cult_pins` on `cult_valid`. A held offer must not reissue
  a physical gate. The ordinary row retires after the six slices.
  The last 42 reports must be available at the final capture edge.
  The design does not budget extra noisy idle time for a late report.
  Stalling that interface tests sequencing only.

The [processor comparison](walk-lake-cultivation-processor.json) runs
all three programs on one compiled device, with two additional noisy
successes and one exhausted request. For each successful run the
scorer compares all 32 output rows for the eight clean-scratch input
columns, allowing one overall phase for the entire measured branch.
The seed-1023 trial at $p=3\times10^{-5}$ has four residual checks at
departure. Hardware and software agree on 1,229 comparison events.
There were zero decoder stall clocks at 100 clocks per round in that
shot. That service counter excludes the six local pin handshakes.
The uncompressed replay exercises held offers and a fault in one copy
of the slice counter. Neither simulation establishes clock closure.
The trace lists station faults under each attempt. The top-level
`faults` count covers the walking circuit.

A separate Yosys 0.72 mapping of `walk_lake_cultivator` with
`synth -noabc` and `abc -lut 6` used 11,937 generic six-input LUTs
and 1,971 flip-flops including three rails and their voter. This
excludes the tape device, integration logic and physical routing.
Regenerate the local ROMs with
`python -m php.walk_lake_cultivator_rtl build/station`.
The integrated device adds `WALK_LAKE_CULTIVATION` to the protected
d=7 fast forward build. The tests cover
[station gates and voting](../tests/test_walk_lake_cultivator.py),
[co-simulation](../tests/test_walk_lake_cultivation_rtl.py) and
[uncompressed pins](../tests/test_walk_lake_device_replay.py).

## Reproduce

Use the [walking dependencies](reproduction.md#simulate-a-program).
The following commands use the installed station. The first two reproduce
the tables above. The processor comparison requires Icarus.

~~~sh
python -m php.walk_lake_cultivation_yield
python -m php.walk_lake_cultivation_yield --processor
python -m unittest tests.test_walk_lake_cultivation_prefix tests.test_walk_lake_cultivation_masks tests.test_walk_lake_cultivation_live
python -m unittest tests.test_walk_lake_cultivator tests.test_walk_lake_cultivation_rtl tests.test_walk_lake_device_replay.DeviceReplay.test_cultivation_device
python -m unittest tests.test_walk_lake_cultivation tests.test_walk_lake_cultivation_seed tests.test_walk_lake_cultivation_port
python -m php.walk_lake_cultivation_port --ready 257 --rejects 53 121 --signs 3 --p 3e-5 --seed 1
~~~

For the reference audit, use a trusted checkout of
[MSC-LS](https://github.com/yutakahirano/msc-ls). This imports the
authors' circuit generator locally and checks the version of the five
source files it uses. Only an [adapted circuit](../php/msc_ls_d7.stim) is included here,
with [attribution and licensing](../NOTICE.md). The check regenerates it in memory.

~~~sh
git clone https://github.com/yutakahirano/msc-ls.git build/msc-ls
git -C build/msc-ls checkout e4c90b0236bf42e65d243772f3ca62e04bf9e449
python -m php.walk_lake_cultivation_install --reference build/msc-ls --check
python -m php.walk_lake_cultivation --reference build/msc-ls --exhaustive
python -m php.walk_lake_cultivation --reference build/msc-ls --wait 10
~~~

Omitting `--exhaustive` keeps the 45 rotation faults and the single-fault
escape replay. The wait option adds noisy stationary CSS checks before
the first walking step.
