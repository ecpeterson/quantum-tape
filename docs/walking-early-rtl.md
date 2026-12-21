# The 35-lap controller and the protected Y dock

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

The [physical-site readout](walking-site-rtl.md) keeps this schedule and dock,
adds three detector links and reduces the mapped core from 153,676 to 27,373
LUTs. The four fast ticks below are the dock ticks in the new implementation.
Each now spans four master edges.

[RTL results](walk-early-feedback.json)

The resident factory fixes the route and the times of the 15 dock windows in advance. It needs one adaptive bit at each window.

\[
J = X_{4,\mathrm{in}} \oplus a_{\mathrm{raw}} \oplus \Delta a.
\]

J = 1 joins D4 to the Y resource in ZZ to implement S. J = 0 discards the resource. Both operations retire Y in X. Preparation of Y is unconditional. Its sign can enter a later Z-frame update. This is why we can prepare Y during T, act on the next lap, and still use seven rows of lookahead to close the T packet.

## A decision on lap 7

In the high-noise run the merge produces a = 0 at +8. The hit at (90, 14) changes the correction to 1 at +10. The incoming X₄ is zero. The hierarchy could still have changed this bit through +92. Tick 0 of the decision tree is the rising edge at +95. There are four fast ticks per comparison. The final local votes become valid at tick 55, the fourth edge of +108. J determines the primitive schedules of 32 sites across the six layers of the first affected round.

In the low-noise run the inputs are 1, 1, 0. All 25 symbols per link still travel, this time carrying J = 0. The first shared window runs the route while discarding Y. In a separate link test the first group is corrupted and the other four repair it. Nine flips corrupt three groups on the same link and leave 60 of 80 physical taps wrong. This last experiment ends at the tree outputs. A simulation of a partially actuated seam would require a different physical circuit and detector model.

## Clocks and data flow

The [top level](../rtl/walk_early.sv) is specialized to distance 7, the seven-window route and a single resident job. Clock enable `ce` marks the first fast edge of each comparison. Reset precedes comparison zero. Start is sampled at comparison zero. The first physical comparison is 112. The remaining external data signal is DOUT, carrying done, accept, X₀ and Z₀. The wide ports expose on-chip measurement, decoder and verification signals.

| Comparison relative to T | Signal |
|---:|---|
| +0…14 | Grow and consume T. The raw parity enters the running meter at +8. |
| +49 | Commit the preceding route, giving the incoming frame. |
| +93 | Capture three copies of the current correction to a after processing through +92. |
| +94 | Each controller lane combines its refreshed parity with incoming X₄. |
| +95 | Sample three J lanes, launch the tree and install the selected successor in the decoder. |
| +96…111 | Reserve the stationary Y pitch. Physical preparation begins in zero-based layer 1 of +103. |
| +109 | All local votes are available at a comparison boundary. |
| +112…118 | The local votes select gates. Fourteen of the fifteen dock windows also begin a new route. |
| +119 | Close the full T packet. |
| +161 | Commit the T frame and Y sign. Check the final parity against the operation actually installed. |

The dock has 17 comparison intervals from launch to first use. Four fast ticks per comparison give the tree 68 ticks. It uses 56, leaving **three comparison intervals** of margin at the dock. This margin is downstream of the +93 decoder deadline. The controller has already selected the successor by +95.

The last adaptive release still uses a full wait lap. The job runs INIT, R, fourteen pairs of T+Y and shared correction/route, one final T+Y and correction, CHECK, WAIT and EXIT. The 35 resident laps take 3,920 comparisons. Startup, final drain and four reply bits bring the total to 4,148 comparisons, or 16,592 fast clocks. Each removed wait lap saves 112 comparisons. A comparison interval of 1 μs would give 4.148 ms per job versus 5.828 ms for the old 50-lap controller, conditional on the decoder and interconnect meeting those rates.

## What is protected

* [Three lanes](../rtl/walk_early_control.sv) contain separate meters, phase counters, program state, XORs, both Pauli frames and response logic. Each lane refreshes its packed state from a bitwise majority of the three banks. Meter histories and J latches remain separate. The main state uses majority refresh each comparison. The meter history shifts out and J reloads at the next T. The three copies of each decoder input use separate ports.
* [The tree](../rtl/walk_dock_tree.sv) holds three source lanes. Each emission uses their majority. A single local result at the root does not drive the descendants. The tree has 98 nodes including the root and 97 directed links. Each carries five groups of five symbols with a one-tick gap. At depths 5 and 10 the group majority regenerates five copies. At all taps another majority combines the five group results. The [link bound](walking-broadcast.md#a-protected-local-broadcast) applies to faults on **data symbols** with reliable logic and timing.
* The top level receives three independent copies of dock timing and forms the local request masks from them. Each gate tap uses its own vote. The seven masks are checked against the reset, measurement and directed CX differences compiled from the actual two physical branches. The controller emits local gate selectors. Pulse generation and the qubit plant are outside the RTL.
* At the end of the dock window a tap expires. If the next launch is missed, an old asserted tap cannot request a new join. A missing vote invalidates the job and suppresses the reply. Missing early or full corrections and a contradiction at the later commit are also errors. Invalidation cannot undo a surgery that already happened.
* [The optional pin receiver](../rtl/walk_serial_vote.sv) protects a known time slot by voting three consecutive samples. The start pulse spans the two fast edges before comparison zero and its first edge. DOUT already holds a bit over four fast edges. The host samples it on edges 1, 2 and 3 of each reply comparison. This costs two lead ticks and no extra data pins. The host and chip need a shared framing convention.

## Evidence and limits

The [feedback driver](../php/walk_early_rtl.py) streams packed reports from a separate physical simulation. The RTL chooses the next measurement template. The software hierarchy receives only the emitted detector rows. It returns the early bit before the decoder knows which successor will run. The full packet follows later. The driver checks every detector, control decision, frame commit, actuator mask and reply against the independent capture. It compares all 840 tree ticks per job to [standalone RTL](../php/walk_dock_rtl.py) and every ready time and final vote to the [Python link model](../php/walk_broadcast.py).

| Single-shot recording | Comparisons with reports | Fired detectors | Local gate selections | Reply |
|---|---:|---:|---:|---|
| 41071, p = 0.0001 | 3,927 | 1,505 | 3,360 | 1111, accepted |
| 41271, p = 0.001 | 3,920 | 13,512 | 3,360 | 1000, rejected |

There are 36,375 link uses per job. The accepted run includes seven receiver rows. These two captures are separate from the [two 96-shot software batches](walk-early-y-noise.json). Those batches measure quantum noise with reliable control. At p = 0.001 only 8 of the 16 accepted outputs had unit fidelity. Protecting the distribution of an incorrect answer leaves it incorrect.

The recovery test flips lane B's early correction at +93 and lane A's source latch at +94. On link 1, to (79, 1), it flips symbols at ticks 0, 1 and 2. This pattern repeats at every T. In the same run the pin test corrupts the third start sample and one sample of each reply bit. **Both jobs preserved every detector row, frame commit, gate selection and reply** under these 80 injected errors per job. The controller detected lane disagreement in both cases.

The controller-only test also clamps an entire state bank and its J output for a whole job, testing each lane separately on both acceptance and rejection using a simplified meter. The [stale-vote regression](../tests/test_walk_early_actuator.py) uses the real tree and actuator with a test controller.

The software hierarchy, the original measurements supplied to the three meters, the common detector interface, clock, reset, launch timing and final output port are shared dependencies. One common erroneous decoder result can still command a wrong operation. The single-fault model for data symbols does not cover stuck links, timing slips, persistent voter failures, common-mode transients or bad physical actuators. The RTL is a finite experiment. The classical and quantum fault-tolerance proofs remain open.

## Original packed implementation

Yosys and ABC mapped the original distance-seven core to six-input LUTs with the lane hierarchy preserved. The meters account for 88% of the LUTs. This historical count predates the fixed output slices now shared by both builds. It includes the verification ports and fault inputs. It excludes the software decoder, optional pin receivers and physical pulse generators.

| Logic | LUTs | Flip-flops |
|---|---:|---:|
| Three meters | 135,768 | 3,405 |
| Three controller lanes excluding meters | 13,911 | 1,128 |
| Shared controller outputs and monitoring | 1,698 | 1 |
| Multicast root and relays | 1,802 | 2,048 |
| Site selection and top-level monitoring | 497 | 161 |
| **Core** | **153,676** | **6,743** |

An initial synthesis run lost state bits when indexing an array of packed structs. The RTL simulation passed, but the mapped replay failed. The controller now uses separate named state nets. The build checks all three lane instances and the meter in each lane.

The [mapped replays](walk-early-mapped.json) matched the RTL for all 35 commits in each job, including all 15 decisions and their downstream gate selections. The accepted job ran with clean control. The rejected job included the lane and link faults. The pin tests ran separately at RTL. Only occupied links are compared, since idle data can be unspecified after mapping. Physical separation, clock frequency and wire delay still need place and route.

## Reproduce

Use the [factory dependencies](walking-factory.md#reproduce-the-machine) and Icarus Verilog. Run from the repository root with the Y-source archive available through `GIDNEY_Y_ZIP`. The build directory holds the generated meter, simulations, and matched traces.

~~~sh
python -m php.walk_early_rtl
python -m unittest tests.test_walk_broadcast tests.test_walk_dock_rtl tests.test_walk_early_control tests.test_walk_early_actuator tests.test_walk_serial_vote tests.test_walk_scope_early
~~~

For the additional gate-level cross-check, use Yosys with ABC and run `python -m php.walk_early_rtl --mapped` after the RTL run. This preserves the three lane instances and checks a clean accepted job and a stressed rejected job against their RTL transcripts. The optional pin adapters sit outside the mapped core. Simulation waits for the software decoder at each interface, so it verifies causal ordering without measuring real-time service.
