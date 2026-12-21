# Where the factory actually needs an answer

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Timing and parity masks](walk-dependencies.json) · [Analysis](../php/walk_dependencies.py) · [Tests](../tests/test_walk_dependencies.py) · [Existing frame tracker](../rtl/walk_frame.sv) · [Earlier timing experiment](walking-service.md)

**The 124-lap resident program has 16 measurement-dependent instruction choices.** Fifteen decide whether to consume a Y resource in an S operation or discard it. One decides whether to release D0 or measure it and discard it. A released D0 also needs a Pauli frame by the time its consumer uses the signs. None of the 75 routing operations waits on a measurement by mathematical necessity.

The control path can keep collecting measurements and update its interpretation of an earlier result. The physical measurement record stays fixed. The limitation is the first operation that would actually differ under the two possible interpretations.

## What parity matters?

Let Xᵢ and Zᵢ be the incoming frame bits. Let xᵢ[j] and zᵢ[j] denote the additions from the corrected packet in lap j, with gate byproducts already folded into the ten transport bits as in the [meter](../php/walk_meter_rtl.py). The frame adds those bits **after** the gate. CNOT propagates X from control to target and Z from target to control. SWAP exchanges both axes. All lap numbers here start at 1 after startup.

| Consumer | Needed from the associated measurement | Information that can wait |
|---|---|---|
| FIX after T | Incoming X₄ ⊕ corrected T parity a | T's outgoing X and Z additions, the following walk, Y sign |
| EXIT after CHECK | Four corrected retiring X readouts, each XORed with its incoming Z frame on D1 through D4 | The D0 frame and subsequent D0 walk |
| Receiver on acceptance | X₀ and Z₀ at the agreed transfer cut | Later receiver edits can carry forward in their own frame |

For example, the first T is lap 7. Its choice of S in lap 9 is exactly

~~~text
x₁[2] ⊕ x₂[2] ⊕ x₁[3] ⊕ x₂[4] ⊕ x₃[5] ⊕ x₄[6] ⊕ a[7].
~~~

Changing the inferred x₄[6] and a[7] together has no effect on this choice. Changing just one can switch the physical operation. An implementation can thus finalize **one joint parity** while retaining uncertainty in the component signs. A decoder would still have to establish when that parity is safe to publish. The symbolic calculation gives the parity and its deadline, without certifying reliability.

The sign of the Y resource only enters the Z frame update if the branch is S. That update adds the S measurement parity XOR the X₄ frame entering S XOR the Y sign. The sign is dropped on discard. The next injection only depends on X. The Z contribution can travel through the later Clifford gates until CHECK or output needs it. The physical Y patch still needs to exist and be ready at S. A preparation protocol that heralded failure would introduce another control dependency.

The [script](../php/walk_dependencies.py) propagates the full binary expressions and cross-checks every frame bit, branch, and CHECK on three recorded noisy jobs, using the corrected packets as input. Its [output](walk-dependencies.json) includes each decision's exact support for seed 41271. For each output bit XOR the constant with the parity of every indicated packet mask. Support is conditional on the previously selected path. Changing an earlier choice invalidates subsequent physical records. Tests also cover 60 synthetic trajectories.

## What generated the previous holds?

The old [processor](../rtl/walk_reconsider_processor.sv) requires the **entire** correction packet on the same clock of every lap. One can instead capture corrections in order as they arrive, retaining each raw packet and its opcode until then. Apply at most one frame update per comparison. Keep the existing dispatch and serial response times. Test deadlines only at the 16 choices and the final response.

The following is a counterfactual scheduling calculation using the **same recorded row costs** as the earlier variable-service experiment. It changes which late results would force a hold. It does not change the prior decoder, re-simulate delayed trajectories, or implement the new controller in RTL.

| Gate p | Fast clocks per comparison | Waiting rows | Jobs missing any old deadline or capacity | Jobs missing a required deadline or capacity | Late T | Late CHECK or reply | FIFO overflow |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.001 | 250 | 64 | 36 / 500 | **7 / 500** | 3 | 0 | 4 |
| 0.001 | 250 | 81 | 36 / 500 | **3 / 500** | 3 | 0 | 0 |
| 0.001 | 300 | 64 | 0 / 500 | 0 / 500 | 0 | 0 | 0 |
| 0.0001 | 150 | 8 | 0 / 500 | 0 / 500 | 0 | 0 | 0 |

The three delayed T cases and four overflows at 250 clocks with 64 waiting rows were disjoint. One raw packet and tag awaiting capture sufficed on these particular traces. In the older 236-clock example on seed 41270, the 234-clock miss was lap 73, a DUMP. With flexible retirement even the tightest adaptive decision had 20 **comparison periods** to spare. At 220 clocks and with capacity increased to 128 to isolate timing, lap 47's T packet missed by 3,478 fast ticks. Its FIX dispatch really would have to wait for that packet with the old decoder interface.

The model measures time from the first INIT comparison. For a budget B and measured service cost sᵢ, row i completes at Fᵢ = max(iB, Fᵢ₋₁) + sᵢ. With Q waiting rows, Fᵢ must be no later than (i+Q+1)B if that arrival exists. The old decoder completes one-based packet j on zero-based row jW+d−1. The retimed capture edge is the later of ⌈F/B⌉ and the preceding packet's capture plus one. Its frame update follows one edge later. The simulation checks the original dispatch edges and requires the final packet two edges before the fixed reply. Later misses on an already late trace are diagnostic. The hierarchy's constant input cadence changes the service model entirely.

## How far apart should stations be?

Spacing can absorb a bounded latency. The master presently broadcasts an opcode with a lead of W/2 + 6 comparison periods, where W = 7(2d+2) is the circumference. Reserve two more edges for capture and frame application. For two operation starts separated by G periods, suppose the relevant measurement block ends at offset e and the corrected parity can be captured L periods later, including any extra measurements, computation and routing. The current broadcast convention requires

~~~text
G ≥ e + L + W/2 + 8.
~~~

A local trigger wire could have a smaller lead. Closer physical stations can also encounter the same logical slot one or more laps later. The constraint is the elapsed time along the trajectory, with a deadline for communication in the lab.

The program currently uses G = 2W for T to FIX and CHECK to EXIT, including one intervening protected wait. At d = 7 the pitch is 16, W = 112 and the decision capture edge is 160 from the start of T or CHECK. Dispatch is 162 and the dependent operation starts at 224.

| d = 7 dependency | Last raw contribution | End used for budgeting, e | Available periods after e |
|---|---:|---:|---:|
| T parity | 8 | 14, end of merge | **146** |
| Four CHECK readouts | 6 | 6, destructive measurement | **154** |
| All transport bits in a T or CHECK lap | 111 | 111, end of lap | **49** |

The raw offsets come from the generated meter XORs. T parity uses a representative early in the merge. Later syndrome comparisons can change its interpretation, so the raw offset alone says little about the decoding deadline. The incoming X₄ frame also needs to contribute, including its latest SWAP3 packet. The larger budgets require a decoder that can finalize a decision separately from the tail of the lap.

### Sensitivity to hierarchical latency

The [factory follow-up](walking-hierarchy-factory.md#how-far-apart-do-the-stations-have-to-be) computes per-decision bounds from the actual distance-seven hierarchy and the compiled signed graph. The table here explores a more general hypothetical schedule.

No closed-memory cleanout bound proves a deadline on a continuously measured surgery. For a quantitative scale only, take the [closed hierarchy](walking-hierarchy.md)'s worst delay over clock phases and add two periods for the last update and registration. Use that number as a **hypothetical** L. These are geometry calculations. The current Y source and factory RTL do not support every distance in the table.

| d | Assumed L | T to FIX, minimum pitches | CHECK to EXIT, minimum pitches | Whole-packet minimum pitches | Reply margin, periods |
|---:|---:|---:|---:|---:|---:|
| 5 | 37 | 9 | 8 | 15 | 46 |
| 7 | 83 | 11 | 10 | 17 | 28 |
| 9 | 83 | 9 | 9 | 15 | 56 |
| 13 | 175 | 11 | 11 | 17 | 20 |
| 17 | 175 | 10 | 10 | 16 | 76 |
| 19 | 359 | 14 | 14 | 20 | −80 |
| 25 | 359 | 12 | 12 | 18 | 4 |
| 33 | 359 | 10 | 10 | 16 | 116 |

With the 14-pitch separation in the existing 124-lap tour, each decision fits under the assumed separate parity interface. If the full lap's transport bits must also be complete then each decision needs one extra lap, for 140 laps. A retimed frame path is essential in either case. Adding wait commands alone leaves the hardwired per-packet capture test in place. On release the assumed output delay may additionally exceed the fixed DOUT budget of W−1 periods from the last lap row. Distance 19 illustrates the issue. The receiver must keep protecting the output, and can carry its frame while waiting for the earlier tagged signs.

For a predictable slower decoder use enough protected WAIT laps before FIX or EXIT. Launch the Y source only on the last such lap. For a variable-latency decoder the [existing elastic scheduler](../php/walk_pressure.py) demonstrates the provisional WAIT and late Y-launch pattern. Each added lap costs W more noisy comparisons. This works when the measurement stream can be serviced continuously and a particular old result can be sealed in bounded time while fresh defects arrive. No amount of station spacing cures a decoder whose sustained input service rate is too low.

## Reproduce

Regenerate the three distance-seven failure records, RTL timing logs and two native cost archives with the [previous experiment](walking-service.md#reproduction). Then run from the project root with the walking dependencies.

~~~sh
python -m php.walk_dependencies --save docs/walk-dependencies.json
python -m unittest tests.test_walk_dependencies
~~~
