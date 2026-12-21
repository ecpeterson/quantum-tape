# Five routing gates in one lap

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Route audit](walk-route.json) · [50-lap feedback replay](walk-overlap-feedback.json) · [50-lap noise samples](walk-overlap-noise.json)

The [factory program](../php/walk_program.py) has two new choices for the fixed Clifford sequence CX0, XC1, SWAP1, SWAP2, SWAP3. Both send the five data labels

\[
(A,B,C,D,E)\quad\longmapsto\quad(A,C,D,E,A\oplus B\oplus C)
\]

and return all work slots empty. This is a coherent map of computational basis labels. For this version of the decoder, **use NARROW**. The clean route tests used 50 laps per variant. The six earlier noisy recordings retain their original 124-lap schedule.

## The schedule to use

Let U = A ⊕ B and P = U ⊕ C. Top slots are D0–D4. Work slots W0–W4 are immediately below. A fresh Z slot starts in |0⟩ and a fresh X slot in |+⟩. Each window takes d walking comparisons. Preparation is in the first reset layer and retirement in the last readout layer. A horizontal seam measures ZZ and a vertical seam measures XX. The remaining patches continue walking.

| Rounds at d = 7 | Joins | Fresh | Read and retire | Result up to Pauli signs |
|---|---|---|---|---|
| 0–6 | D1 W1 | W1 Z | — | B splits into B ⊕ J above and J below. |
| 7–13 | D0 D1 | — | D1 X | J is fixed to U. W1 holds the first sum. |
| 14–20 | D1 W1 | D1 Z | — | Fresh D1 carries K, and W1 carries U ⊕ K. |
| 21–27 | D1 D2 and W1 W2 | W2 X | D2 X and W1 X | The upper join fixes K to C. D1 keeps C while W2 receives P. |
| 28–34 | D2 D3 and W2 W3 | D2 X and W3 X | D3 X and W2 X | D moves left, P moves right. |
| 35–41 | D3 D4 and W3 W4 | D3 X and W4 X | D4 X and W3 X | E moves left, P moves right. |
| 42–48 | D4 W4 | D4 Z | W4 Z | P moves up to D4. |
| 49–111 | — | — | — | Five independent moving memories. |

J and K are summed coherently. For example, a positive XX projection on B and a fresh zero gives a superposition of (B,0) and (B ⊕ 1,1). The next ZZ measurement compares A with B ⊕ J. Its random outcome fixes J relative to A ⊕ B while revealing neither input. The X read erases the old target and contributes a phase sign. The same idea makes the fourth window do two jobs. The second control lands in its final slot, and the parity starts its journey to the dock.

## Running two stations together

The 50-lap schedule includes a route alone at lap 2, a route with S at lap 5 and a route with discard at lap 23.

S uses a ZZ seam between D4 and the Y patch in D5. Both S and discard load D5 at the first reset and read it in X at the end of the first window. D1 and W1 can begin the next route on exactly those same clocks. At distance 7 the dock finishes at +6 and NARROW first needs D4 at +35. Even the five-window variant only needs D4 at +21. The two schedules can share a lap at all supported distances.

The [original controller](../rtl/walk_factory.sv) selected an entire lap by number. The new route format uses the three-bit prefix **011** followed by three fields **D J V**. D consumes the Y resource, J joins D4 to that resource and V chooses seven windows (1) or five (0). Joining requires consumption. The first three words below keep the same route, changing only the dock controls.

| Word | Route | Consume Y | D4–Y seam |
|---|---|---|---|
| 011001 | Seven windows | Off | Off |
| 011101 | Seven windows | On | Off |
| 011111 | Seven windows | On | On |
| 010001 | Off | On | Off |
| 010000 | Off | On | On |

The hardware supports this particular composition. A single high DIN sample starts the autonomous program and the internal relay tree carries one six-bit word in the preceding lap. The serial four-bit instruction set is unchanged. There are four additional valid six-bit patterns across the two route variants, with two per variant. The [local decoder](../rtl/walk_route_controls.sv) drives independent XX, ZZ, preparation and readout lines from the latched word and round counter. The D4–Y line can turn on while the D1–W1 line is already on. The dock signals turn off at +7. The word stays latched.

This does not make arbitrary instructions composable. The [compiler](../php/walk_program.py) combines equal-duration windows with disjoint explicit slot operations before filling the idle walks. It then checks physical gates, detector stitching and signed propagation. For these schedules, every physical drive operation occurs at a site and layer already used by one of the two component actions. [Regression tests](../tests/test_walk_overlap_physical.py) check that fact and the local detector supports. Neither the tape nor the set of surgery sites grows from the previous single-lap routes. The compiler still builds separate physical measurement indices and sign masks for each supported combination, and the meter uses separate case addresses. Adding a combination can cost classical logic even when no new instruction field is needed.

## Frames and timing

There is no branch during a route. The preceding T decision selects J before broadcast. On a shared S lap the [frame tracker](../rtl/walk_frame.sv) applies the S update on incoming D4 before transporting that frame through the route. The updated qubit emerges on D3. The original packet retains three S signs separately from the ten route byproducts in 14 bits. The noisy meter equivalently folds the S transport signs into X3 and Z3 and leaves the branch sign in bit 10.

For frames written in D0–D4 order, the route forms

\[
x'=(x_0,x_2,x_3,x_4,x_0\oplus x_1\oplus x_2),\qquad
z'=(z_0\oplus z_1,z_1\oplus z_2,z_3,z_4,z_1).
\]

The controller then XORs the ten output byproducts from [the measurement masks](../php/walk_route.py), including memory transport through the lap boundary. Pending decoder corrections follow the same linear map. For example, a pending X₂ becomes X₁ ⊕ X₄, and a pending Z₁ becomes Z₀ ⊕ Z₁ ⊕ Z₄. The following T is unconditional. With the existing wait lap the modeled route packet commits at round +49 of the T lap. The T packet is due one lap later, just before the S or DUMP dispatch.

The factory issues INIT, a first route, fifteen T injections each followed by a wait with Y preparation and a correction, then CHECK, WAIT and EXIT. Fourteen correction laps also start the next route. The final correction has no successor route. All fifteen phase rotations remain in their original order.

The [35-lap implementation](walking-early-rtl.md) moves Y preparation into each T lap and sends only the late S decision to the dock. It retains the CHECK wait. The timings below describe the 50-lap program.

| Schedule | Resident laps | Resident rounds at distance 7 | Clocks through the four-bit reply |
|---|---:|---:|---:|
| Five separate gates | 124 | 13,888 | 14,116 |
| Route with separate correction | 64 | 7,168 | 7,396 |
| Route and correction together | 50 | 5,600 | 5,828 |

The pin interval includes startup, one reply transport lap and four reply clocks. The VCD models output serialization separately from quantum storage. See the generated `build/walking-narrow.vcd` for the lap word, active station enables, commits and frame. The original 124-lap program remains the default for the legacy entry points.

## How much parallelism to use

A direct concatenation of the old active windows costs 15d. At distance 7 that already fits in 112 rounds. At distance 15 it exceeds the lap by one round. Both new routes fit the general circumference 14(d + 1).

| Physical route at d = 7 | Surgery rounds | Memory rounds | Peak active sites | Peak reports | Peak detector outputs including carry |
|---|---:|---:|---:|---:|---:|
| NARROW | 49 | 63 | 752 | 507 | 480 |
| ROUTE | 35 | 77 | 1,088 | 745 | 584 |
| Existing device or meter limit | | | 1,792 | 507 | 576 |

The faster variant spends a fifth work slot. First it moves A down and splits B and C vertically. Three horizontal joins then create the shared parity across W2 and W3. Four simultaneous joins return A, split U, shift D and advance the parity's right end. A ZZ measurement and two X reads on W1 and W2 implement a Bell measurement while E shifts left. Finally the parity moves up. W2 and W3 sharing P describes a single encoded superposition.

This variant also introduces a closed path inside the detector graph whose accumulated frame change is nonzero. The hierarchy assigns a reference correction to each vertex by adding edge labels along a path from a root. Going around this loop would give the same vertex two different corrections. Its [current compiler](../php/walk_parity_atlas.py) rejects ROUTE at d = 3, 5 and 7. NARROW passes this check, uses less readout bandwidth and gets the same lap count. The remaining memory rounds carry live data and collect syndromes.

## A correction crossing a lap

The [two-fault probe](../php/walk_scope_probe.py) inserts two X errors on occupied D4 sites (63, 1) and (65, 1) just before round +110 of lap 5. Background noise is off. This is the walking tail of a shared S and route lap. The two X errors give one Z detection at (66, 0).

| Lap and round | What the decoder does |
|---|---|
| 6 +0 | The two-round filter sends the survivor to the X₄ grid. |
| 6 +2 | The T injection changes the pending correction to X₄ ⊕ a. |
| 6 +7 | The route packet closes with that choice still open in the T packet. |
| 6 +12 | Level 1 receives the charge. |
| 6 +22 | The charge exits right. The outgoing X₄ sign and T parity a both flip. |
| 7 +49 | The controller uses **incoming** X₄ = 0 and corrected a = 1. It requests S. |
| 7 +50 | The master broadcasts 011111. |
| 8 +0 | D1 joins W1 and D4 joins Y. Without the decoder correction the controller would have discarded Y. |

The comparison with an uncorrected controller stops at the first different branch. Only the chosen branch has physical readouts. The injected run accepted with reply 1111 and unit simulated fidelity.

The [two stochastic replays](walk-overlap-feedback.json) use the same circuit with independent recordings. The numbers below are individual shots. The [two-batch comparison](walk-overlap-noise.json) covers 96 attempts at each noise setting.

| Recording | Hits | Paired hits | Boundary exits | Hints | L0 / L1 / L2 intakes | Rounds with a live charge or promotion |
|---|---:|---:|---:|---:|---:|---:|
| Low noise | 2,108 | 1,900 | 206 | 2 | 0 / 0 / 0 | 0 |
| High noise | 19,184 | 17,358 | 1,706 | 107 | 13 / 9 / 2 | 324 |

* At lap 9 +10, a filter action changes the T parity. The controller sends the combined S and route word for lap 11.
* At lap 23 +2, X₀ becomes X₀ ⊕ X₄. The [proposed placement](walking-machine.md) assigns the grid to the highest numbered slot, so the change calls for communication from D0 to D4. A local hardware route and its latency remain open.
* A filter boundary resolution and an L1 right exit both flip Z₁ in packet 26. Their contributions cancel under XOR.
* An X₁ choice survives the T packet closure and reaches L2. The top grid updates every fourth round. Its proposed storage moves on every round.

## Checks and limits

* The [physical audit](walk-route.json) checks signed X, Y and Z propagation on each of the five arbitrary inputs against the original five-gate tableau, including the memory tail. It checks every physical layer for local, disjoint gates. The [tests](../tests/test_walk_route.py) compare all 1,024 incoming X/Z frames.
* In common X preparation and readout and separately in common Z, every output of each isolated route lap took exactly d silent physical faults to flip at d = 3, 5 and 7. Reset and readout faults, occupied idles and correlated CX faults are included. The [distance search](../php/walk_surgery_distance.py) now considers interior cycles as well as paths between boundaries and replays physical witnesses. These tests leave the full adaptive factory's fault tolerance open.
* Each clean distance-7 recording used physical Clifford sampling plus the 32 logical phases, verified the signed shadow, replayed all controller decisions from packed readouts, and accepted a corrected T state. NARROW produced 1,561,224 reports and 1,358,955 quiet comparisons. ROUTE produced 1,593,333 reports and 1,386,171 quiet comparisons.
* The [50-lap noise experiment](walk-overlap-noise.json) used the [continuous hierarchy](walking-hierarchy-factory.md) with its existing front filter, noiseless classical processing, one wait lap per adaptive decision, physical gate error probability p, occupied-idle probability p/10 per layer and independent seed Z probability 0.001. It included the receiver. Each batch replayed its first shot from the packed records alone with the fixed program. The hierarchy experiment supports distances 5 and 7 with the available Y stations.

| NARROW at d = 7 | Accepted / attempts | Unit fidelity / accepted | Attempts with an incorrect S decision | Live transfers into route | Transfers changing mask |
|---|---:|---:|---:|---:|---:|
| p = 0.0001 | 92 / 96 | 92 / 92 | 1 | 1 | 1 |
| p = 0.001 | 5 / 96 | 1 / 5 | 84 | 181 | 164 |

The low-noise batch had eight wrong S decisions concentrated in one accepted attempt whose final state still scored unit fidelity. In the high-noise batch three accepted states were orthogonal to the target and one had intermediate fidelity. The [64-lap measurements](walk-route-noise.json) are retained separately. The samples exercise the machine and expose a substantial high-noise problem. They give little precision on rare logical errors. Neither experiment measures a hardware clock rate or establishes a backpressure bound.

The [clock-by-clock replay results](walk-overlap-feedback.json) cover two distance-7 shots. The [controller](../rtl/walk_factory.sv), [meter](../php/walk_meter_rtl.py) and [frame tracker](../rtl/walk_frame.sv) ran in RTL simulation. The [feedback interface](../rtl/walk_frame_trace.sv) passed detector rows to the Python hierarchy and took its corrections at the scheduled commits. Both replays processed 5,600 resident rows and matched the reference decisions through the four-bit reply at 5,828 modeled clocks. At p = 0.001 the machine saw 19,184 events and rejected (`1000`). At p = 0.0001 it saw 2,108 events and accepted (`1100`), processing seven additional receiver rows. Simulation waits for Python at the interface, so this tests the sequence of decisions without timing the decoder.

## Reproduce

Use the [factory dependencies](walking-factory.md#reproduce-the-machine) from the project root. For the seven-window shared schedule set `ROUTING=1, OVERLAP=1` on the standalone master or `NARROW=1, OVERLAP=1` on the feedback interface.

```sh
python -m php.walk_factory run -d 7 --overlap --vcd build/walking-narrow.vcd
python -m php.walk_route_audit > docs/walk-route.json
python -m php.walk_route_noise --overlap > docs/walk-overlap-noise.json
python -m php.walk_meter_rtl -d 3 --narrow --out build/walk-rtl/meter3-narrow.sv
python -m php.walk_noisy --overlap --decoder hierarchy -d 7 --shots 1 --seed 41271 --p 0.001 --raw --save build/overlap-noisy7.json
python -m php.walk_noisy --overlap --decoder hierarchy -d 7 --shots 1 --seed 41071 --p 0.0001 --raw --save build/overlap-low7.json
python -m php.walk_frame_trace build/overlap-noisy7.json build/overlap-low7.json --out build/walk-rtl/overlap --save docs/walk-overlap-feedback.json
python -m php.walk_scope_probe --overlap
python -m unittest tests.test_walk_scope tests.test_walk_scope_ca tests.test_walk_scope_overlap_wire tests.test_walk_scope_wire tests.test_walk_dual_records
python -m unittest tests.test_walk_overlap tests.test_walk_overlap_physical tests.test_walk_meter_rtl tests.test_walk_route tests.test_walk_logical tests.test_walk_gate_audit tests.test_walk_surgery_distance
```

The [probe](../php/walk_scope_probe.py) generates the separate two-fault recording and runs it through the same RTL.
