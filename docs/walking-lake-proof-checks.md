# Keeping the walking decoder aligned with the threshold argument

Run this from the repository root with [the walking dependencies](../requirements-walk.txt)
installed whenever the walking circuit, schedule, decoder or observer changes.

```sh
python -m tests.check_walk_lake_proof
```

The [runner](../tests/check_walk_lake_proof.py) collects the relevant
unittests and fails on a missing suite, a skipped test, or Python with
assertions disabled. The [scaled decoder tests](../tests/test_walk_lake_proof.py)
also run under ordinary unittest discovery.

For the [experimental schedules](walking-lake-program-timing.md#evidence-and-limits), this runner also checks [the compiler](../tests/test_walk_lake_compiler_timing.py), [signs and geometry changes](../tests/test_walk_lake_fast_timing.py) and [three rejection witnesses](../tests/test_walk_lake_timing_witness.py). The RTL runner covers [packed ROMs](../tests/test_walk_lake_fast_factory.py) and [both timing profiles](../tests/test_walk_lake_timing_rtl.py). Earlier chart changes remain a proof obligation.

The [pipeline study](walking-lake-pipeline.md) adds signed checks for
[shared operations](../tests/test_walk_lake_fusion.py) and [direct D4
landing](../tests/test_walk_lake_landing.py). [Continuous-program
checks](../tests/test_walk_lake_pipeline.py) exercise buffer faults,
retry and exhaustion. The RTL suite checks [reset alignment and
physical gate placements](../tests/test_walk_lake_data_phase.py) and
station rearming. [Local H checks](../tests/test_walk_lake_fixed_y.py)
reconstruct signed flows and exercise all nine reset offsets.
[Fixed Y RTL checks](../tests/test_walk_lake_pipeline_rtl.py) compare
the entire two-strip execution through feedback, including aborts and
a failed control rail. The new combined schedule still needs an argument
for the joint packet boundaries and control protection.

The [cultivation study](walking-lake-cultivation.md) has separate tests for
[the non-Clifford seed](../tests/test_walk_lake_cultivation_seed.py),
[the CSS cut](../tests/test_walk_lake_cultivation.py) and
[scripted arrivals](../tests/test_walk_lake_cultivation_port.py). The [prefix trajectories](../tests/test_walk_lake_cultivation_prefix.py), [escape fault masks](../tests/test_walk_lake_cultivation_masks.py) and [live transfer](../tests/test_walk_lake_cultivation_live.py) run on the installed circuit. The RTL suite also exercises [local commands and voting](../tests/test_walk_lake_cultivator.py), [controller feedback](../tests/test_walk_lake_cultivation_rtl.py) and [uncompressed device pins](../tests/test_walk_lake_device_replay.py). These checks concern one finite device. They give no asymptotic cultivation bound.
The full escape fault sweep requires the external reference generator and
runs separately from the proof checks.

For [the spatial RTL](walking-lake-spatial.md), also run the Icarus tests and the live program comparison below. They check the embedding of the same rule into moving banks, including promotion, signs, pitch crossings and FIFO order. Controller waits do not count as noiseless physical memory steps in the argument. Any future schedule that inserts extra comparisons needs an explicit circuit and decoder history for them.

```sh
python -m unittest tests.test_walk_lake_fine_parallel tests.test_walk_lake_lane \
  tests.test_walk_lake_queue tests.test_walk_lake_spatial
python -m php.walk_lake_rtl_check --spatial --jobs 4
python -m unittest tests.test_walk_lake_pins tests.test_walk_lake_readout \
  tests.test_walk_lake_measured tests.test_walk_lake_protected tests.test_walk_lake_delivery
python -m unittest tests.test_walk_lake_seam tests.test_walk_lake_gate_grid \
  tests.test_walk_lake_station_gates tests.test_walk_lake_emission tests.test_walk_lake_buffer_bound
python -m unittest tests.test_walk_lake_interlock tests.test_walk_lake_device_replay
python -m php.walk_lake_rtl_check --protected --jobs 4
```

The [argument](walking-lake-threshold.md) applies to the default
`Calendar.scaled(d)` family with ideal endpoint probes, faithful classical
processing and local stochastic Pauli faults on physical locations. Its
failure event includes both a wrong final frame and rejection. A smaller
distance used for architecture development can fail on some shots without
contradicting the large-distance argument.

For changes to the [programmable RTL](walking-lake-rtl.md) or its Python
reference, check the hardware boundary as well. These tests require
Icarus Verilog. The second command checks the 69 original two-ring jobs and
compares the decoded state after every motion pass. The last two commands
exercise the mixed Toffoli program with each output interface.

```sh
python -m unittest tests.test_walk_lake_program_rtl tests.test_walk_lake_layers_rtl \
  tests.test_walk_lake_fine_rtl tests.test_walk_lake_upper \
  tests.test_walk_lake_frames tests.test_walk_lake_system tests.test_walk_lake_universal \
  tests.test_walk_lake_direct_rtl tests.test_walk_lake_reader_fifo tests.test_walk_lake_parity_rtl
python -m php.walk_lake_rtl_check --jobs 4
python -m php.walk_lake_universal --protected
python -m php.walk_lake_universal --protected --measure
```

The [strip integration](walking-lake-strips.md) charges actual noisy comparisons while aligning, holding and leaving a bridge. The [parked tests](../tests/test_walk_lake_parked.py) exercise mixed extraction and signed cuts. The threshold argument still requires uniform fault locality through switches and an appropriate error model for inter-module links. A short graphlike-distance test cannot establish these assumptions.

The [continuous Bell port](walking-lake-turnout.md) has separate regression checks for the loop and exit links, wire continuity through the switch, delivery deadlines and signed Bell correlations. These cover the circuit mapping under a reliable switch. The [two-panel experiments](walking-lake-aperture.md) also run in the regression suite. The [one-pitch argument](walking-lake-short.md) gives a conditional extension for the forward contact. Its tests check the skipped-level cutoff, timing of all 32 companion encodings, temporal reset patterns, and both directions of a change in the delayed seam. The [L1 split tests](../tests/test_walk_lake_seam_time.py) check the age rule, actual meter read, and counterexamples to extending all links. Some tests reproduce silent failures. Run the [three-pitch comparisons](walking-lake-seam-time.md#reproduce) separately. The original larger paired sweeps are run separately with the commands in the [reproduction section](walking-lake-short.md#reproduce). The argument excludes westbound gates.

## What a change can invalidate

| Proof dependency | Regression checks |
|---|---|
| Physical faults have bounded support and the correct signed boundary contributions. | [Rectangle identities](../tests/test_walk_surgery_locality.py) check both gaits and edge types. [Wire checks](../tests/test_walk_lake_certificate.py) propagate the compiled signs and both parities backwards, with negative controls for a bad output and a bad detector. [Face](../tests/test_walk_lake_signs.py) and [compact geometry](../tests/test_walk_lake_compact.py) checks cover changes of epoch and coincident comparisons. |
| The schedule grows with distance and uses the specified delayed geometry. | [Calendar tests](../tests/test_walk_lake_patient.py) cover timer growth, duration, link intervals, slot reuse and a direct comparison of the repeated and unrolled circuits. `test_stack_and_temporal_walls` checks the actual schedules at distances 7, 17 and 19 on both sides of every preparation and readout wall. |
| The fine rule is local, each upper plane keeps the youngest charge at an odd collision, and messages retain the trails needed for attraction. | [Fine cell tests](../tests/test_walk_lake_live.py), [motion bounds](../tests/test_walk_lake_erosion.py) and [terminal behavior](../tests/test_walk_lake_receiver.py) are complemented by `test_youngest_collision_and_trail_on_every_message_plane` on the real three-plane schedule. |
| A physical split can leave odd parity on each half while upper transverse links still connect them. | `test_transverse_pair_injected_after_split` injects two charges a tick after the physical split. Both reach the 36-tick plane. The test checks the drift at promotion, an actual crossing of the former seam, cancellation and drainage in all three phases and both contact orientations. |
| Condensing walls collect the right labels or signal a failure on timeout. | [Squeeze tests](../tests/test_walk_lake_squeeze.py) cover the local dynamics. `test_signed_seam_decisions` checks the ten NARROW masks and probes offsets 162, 163, 219 and 220 on the first seam, including a split coincident with expiry. |
| Every occupied bit has recent ancestry. Removing a separated group leaves the other history intact. | `test_ancestry_and_deletion_in_a_busy_decoder` runs an old pinned charge, a stream of newer groups on the same patch and their union in separate lanes. Every tick checks age, sector, displacement, unique charge ancestry, field separation, XOR signs and rejection. The new stream continues through and after rejection of the old charge. |
| Observation does not change decoding. | [Microtrace tests](../tests/test_walk_lake_microtrace.py) reconstruct substep collisions from the recorded edges and compare the four fields, signs and flags with tracing disabled. |

The named tests above are in [test_walk_lake_proof.py](../tests/test_walk_lake_proof.py).
They use synthetic detector packets or seeded states to force specific
transitions. The runner also includes the recorded [gate-fault cases](../tests/test_walk_lake_patient_causes.py)
and [translated memory witnesses](../tests/test_walk_lake_patient_witness.py)
as finite-distance controls. Some deliberately exercise known failures.

The [online sign tests](../tests/test_walk_lake_channel_signed.py) compare
the two-ring implementation with the full signed NARROW chart on the
same calendar and detector stream. They exercise changes of reference
with charges in flight, including crossing a retired transverse seam.
Agreement on completed chains keeps the shared implementation aligned
with the argument. A rejected chain need not have a chart-independent
sign. The [processor](walking-lake-pair.md) discards such a partial result.

## Adaptive two-ring checks

The same runner covers the [adaptive extension](walking-lake-adaptive.md)
and the [source interface](walking-lake-source-bound.md). Keep the
[full-resolution plane assumptions](walking-lake-density.md) explicit
when changing the hardware model.

| Proof dependency | Regression checks |
|---|---|
| Physical schedule separates changes and keeps each meter open through its guard. | [Live layer guards](../tests/test_walk_lake_adaptive.py) run all 544 paired reservations at distances 7 and 19 through `Run.block` with clean source stand-ins of the actual durations. They inspect births, reads, contacts and when the signs are taken. The [rectangle tests](../tests/test_walk_lake_rect.py) compare the sparse circuit model with the physical gates. |
| Packet columns transport the correct signs across joins, reads and source launches. | The [reverse flow checks](../tests/test_walk_lake_flow_check.py) pull back every output mask and perturb the Bell port, temporal faces, Y sign, selector timing and workspace. The [machine tests](../tests/test_walk_lake_machine.py) independently check addressed routes, Bell and consumer actions. |
| A live endpoint at a reference change and a pending expansion are distinct. | [Chart tests](../tests/test_walk_lake_chart.py) inject physical idle faults one and nine ticks before both changes. The deliberate omissions test both gauges and the pending strip. Individual transverse signs can disagree while their product agrees. |
| Source matching and growth respect the open port. | [Source checks](../tests/test_walk_lake_sources.py) inspect edge lifts and comparison chains, corrupt an edge label, force the unit-cost graph through a live retry, inject physical resets on both the old row and new wedge, and check replacement of probes by the next extraction. [Y identities](../tests/test_walk_y_scaling.py) and the [T wedge audit](../tests/test_walk_tip_audit.py) check the sign representatives. |
| Mid-circuit projection, reset and conditional actions preserve the declared logical instrument. | [Branch operators](../tests/test_walk_lake_mid_evolution.py) compare both frame lanes with explicit projectors. [Autocorrection](../tests/test_walk_lake_auto_t.py) checks the four branches, wrong-basis and missing-correction controls, and the protected reuse experiment. Run `python -m unittest tests.test_walk_lake_mid_evolution tests.test_walk_lake_auto_t`. |
| The parity suffix preserves signs and the raw path has no seed check. | [Projector tests](../tests/test_walk_lake_parity.py) check the two-ZZ identity, the no-helper identity, both PAR branches and spectator coherence. [Raw T](../tests/test_walk_lake_raw_t.py) injects a seed strike. [Protected PAR](../tests/test_walk_lake_parity_rtl.py) checks the physical selector, serial encoding, register writes and repeated use. The RTL tests run separately. |
| The destructive Y interface has the launch graph in reverse. | [Y reader](../tests/test_walk_lake_y_read.py) compares signed walk-to-read flows, noise, reader clearance and the two-sector terminal drain. [Direct branch tests](../tests/test_walk_lake_direct.py) verify operator signs and routed reads. Separately run [protected RTL](../tests/test_walk_lake_direct_rtl.py) for both stationary sites, both phase directions and queue backpressure, and [panel storage tests](../tests/test_walk_lake_reader_fifo.py) for full-queue exchanges. The [reader certificate](../tests/test_walk_lake_reader_certificate.py) checks the signed adjoint, full physical noise, local lift and a shortened-prefix attack for the [joint bound](walking-lake-reader-bound.md). |
| A clean syndrome alone cannot certify the logical Y sign. | The [reader witness](walking-lake-reader-witness.md) reproduces wrong signs under bounded matching with 3, 4, 4, 5, 6 and 6 faults at odd distances 7 through 17. The runner includes `ReaderWitnesses`. Run `python -m unittest tests.test_walk_lake_reader_witness.ProtectedReaderWitness` separately for the end-to-end comparison at distance 7. |
| The controller acts only on available results and preserves state across cuts. | [Pair](../tests/test_walk_lake_pair.py), [instruction](../tests/test_walk_pair_program.py), [request](../tests/test_walk_lake_program.py) and [phase](../tests/test_walk_lake_phase.py) tests include retry, exhaustion and abort. [Prefetch](../tests/test_walk_lake_prefetch.py) checks the initial X quotient. [Sequence](../tests/test_walk_lake_sequence.py) drops live state deliberately at a cut and also follows a late correction through an immediate SWAP. |
| H and final measurement preserve the specified signs. | [H projectors](../tests/test_walk_lake_hadamard.py) check all 2,048 branches and the new runway. [Evolution](../tests/test_walk_lake_h_evolution.py) compares the transported frames to physical projections. [Standalone and universal tests](../tests/test_walk_lake_universal.py) exercise all 32 read masks. Run the RTL class separately to check a live late correction and suppression on abort. |
| Released states have the claimed logical action. | [Consumer](../tests/test_walk_lake_consumer.py), [joint projections](../tests/test_walk_pair_instrument.py) and [evolution](../tests/test_walk_lake_evolution.py) compare branch operators. [Adaptive checks](../tests/test_walk_lake_adaptive.py) exercise all initial X coefficients, follow 40 late resource corrections across packet clears, enumerate phase patterns and run two different three-seed failures. |

To regenerate the [logical counts and seed-only probabilities](walk-lake-adaptive.json)
and inspect specific projected matching graphs, run

~~~sh
python -m php.walk_lake_adaptive
python -m php.walk_lake_source_check 7 17 19 --p 2e-6
python -m php.walk_lake_source_check 3 5 7 9 13 --reference
~~~

## Adversarial checks

The [review](walking-lake-review.md) records the scaling argument for
each witness. The standard runner includes the following four modules.

| Proof dependency | Executable attack or check |
|---|---|
| Each level retains its transverse connection long enough. | [Erosion review](../tests/test_walk_lake_erosion_review.py) caps grace and follows physical strings through the full NARROW at distance 33. |
| Launch comparisons account for every physical response, including the signs. | [Launch review](../tests/test_walk_lake_launch_review.py) compares independent gate propagation with the detector model, counts incidence on staggered Y representatives, and drives an undetected Y attack through the consumer. |
| Actual corrections have the required size on each component. | [Source certificate](../tests/test_walk_lake_source_certificate.py) supplies a nearly optimal wrong answer, a legitimate long path and corrupted fast proposals. Exhaustive small-graph tests compare with every feasible edge subset. |
| The contract is about visible logical action, including the final recovery. | [Feedback review](../tests/test_walk_lake_feedback_review.py) covers simultaneous signs across the port, changed physical schedules with exact output, and the last idle before a bare cut or destructive read. |

With the `z3` executable installed, also check the unbounded integer
implications for erosion. The runner keeps this command separate so
the physical tests work in the ordinary walking environment.

~~~sh
python -m tests.test_walk_lake_erosion_review --symbolic
~~~

## What still needs review

A passing suite checks selected finite consequences of the argument. It
cannot establish an asymptotic bound. For example, the deletion test
exercises one overlapping history. The general first-interaction and
witness-counting arguments depend on uniform locality and a one-way stack.
A new feedback path from upper levels, a new gate across simultaneous
patches, or a change to when measurement signs are released needs a fresh
argument even if all these tests pass.

When an intentional change affects a checked identity, revisit the
corresponding proof step and keep a counterexample or distinguishing
test for the old assumption. A variant outside the argument can have
its own schedule and tests alongside the default family.
