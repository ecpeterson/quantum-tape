# Moving a surgery seam and issuing lab-frame gates

The [forward-only port](forward-port.md) uses the same serial program on
eight- and nine-panel modules. Exact ticks and viewing instructions below
refer to the earlier continuous layout. See the [gallery](gallery.md) for
the current replay cues.

[Physical emitter](../rtl/walk_lake_emitter.sv) · [Protected controller](../rtl/walk_lake_system.sv) · [Co-simulation](../tests/walk_lake_seam_observe.svh) · [Tests](../tests/test_walk_lake_gate_grid.py)

In the [raw T replay](gallery.md#direct-injection) in **Lab**, the second ZZ starts on D3 and D4 at tick 3,008. D3 is then at physical column 2. One bit at that panel selects the joined rectangle extending east to column 3. The marker moves one column east on each pitch transfer. At tick 3,072 it selects columns 6 and 0 across the wrap. At 3,088 it selects 0 and 1. The last joined extraction starts at 3,335, at phase 7 of 16. The split reads the bridge **after** that extraction's motion, at phase 8. The markers are already clear when comparison 3,336 starts. The separate walks continue through 3,663. The seam controller acknowledges completion at 3,664.

## Two records of the join

The [installed schedule](walking-lake-rtl.md#when-a-seam-opens) supplies a single issue edge with moving addresses. The program has no absolute timing or lab positions to send. Each of three resident controllers supplies an internal 103-bit word `{layer_start, kind, count, ops}`. Up to eight disjoint pairs share one issue. A horizontal ZZ names the first endpoint and its east neighbor, modulo seven within the same row. A vertical XX names the first endpoint and the one below it, e.g. W5 and D5. The receiver checks both addresses, orientation, count, overlap and absence of an unfinished layer. The ROM and compiler remain responsible for deciding which contacts have valid physical and logical implementations.

* [The physical receiver](../rtl/walk_lake_seam.sv) stores two bits at each of the 28 panels, `zz` and `xx`, keyed by the first endpoint. It rotates these two bits to the next panel on the same row every $P=2d+2$ comparisons. A phase counter gives the motion within the pitch. In a replica the only other registers are the origin bank, the duration counter and a malformed-command latch. At $d=7$ and $H=328$ that is 74 bits per replica, 226 bits including triplication and sticky voting state.
* [The spatial decoder](../rtl/walk_lake_spatial.sv) retains both endpoints through the guard. Its levels need the old geometry for different amounts of time. Its own banks advance as the decoder processes rows. A delayed row moving through a FIFO must never move the quantum seam a second time.

Both use the same classical clock. Drive `step` from physical acceptance of one walking comparison **before** the [input FIFO](../rtl/walk_lake_reader_input.sv). Hold it low on the issue edge, idle clocks, acquisition stalls and the stationary diagnostic probe. The [integrated device](../rtl/walk_lake_device.sv) uses `in_valid && gate_valid`. The accelerated bench uses `row_valid && accepting && !probe`. This advances the physical clock during T/Y source or reader waits when the FIFO takes a live row. The receiver's `ready` acknowledgement stops new buffer writes at the end of a layer. A delayed station return and queued decoder rows can still drain. Once an unpausable gate sequence has run, a full FIFO cannot undo it.

## At the gate interface

The control bits describe the upcoming comparison. Sample enables once per `step`. A pause holds them stable and causes no repeated reset or read. At a join issued at $J$ the duration counter loads $2H$.

| Comparison | Counter before edge | Physical selection |
|---|---:|---|
| $J$ | $2H$ | `opening`, reset bridge data on the incoming lattice, start joined extraction |
| $J+1$ through $J+H-2$ | $2H-1$ through $H+2$ | Continue the joined rectangle indicated by the moving flags |
| $J+H-1$ | $H+1$ | `split`, finish joined extraction, measure bridge data on the outgoing lattice |
| $J+H$ through $J+2H-1$ | $H$ through $1$ | `guard`, walk separately, `guard_last` on the final row |
| $J+2H$ | $0$ | `ready`, permit a new layer after decoder completion |

`walk_lake_seam_sites` maps these flags and the local phase to $d+1$ physical column bins per panel. It looks at local and neighboring flags, including the west panel across the wrap. On a ZZ bridge the `x_sites` mask selects one column of $d$ X resets or X measurements. On an XX bridge `z_sites` selects $d$ Z resets or Z measurements along a row. These may span two panels. For a panel-local bin $i$, the doubled horizontal coordinate is $2i+1-\mathrm{odd}$. For ZZ the vertical coordinates are $2j+1+\mathrm{odd}$ for $0\le j<d$. For XX the vertical coordinate is $2d+1$ on the even gait and zero in the next row on the odd gait. `odd` includes the final translation when `split` is high.

The bridge masks are an independent diagnostic for the two ends. The complete gate array also changes the extraction circuit throughout every joined round.

## Tracking physical patch lifetimes

The [motion controller](../rtl/walk_lake_motion.sv) begins with D0 through D4 occupied. It rotates five additional masks per replica for live patches, addressed patches, X basis, stationary instruments and Z replacements. A memory round preserves every live patch. The new masks, timers, and stationary address add 164 bits per replica at $d=7$, for a total of 722 state bits including the seam, all three copies and sticky votes. This is a count of declared registers before optimization, excluding the controller, gate expander, station ROM and decoder.

An ordinary preparation enables data resets on its first incoming lattice. For a launch, the other patches walk for $H$ runway rounds. The source operates in a fixed frame during the final $d+1$ rounds for T or $P$ rounds for Y. Its target panel and phase are calculated at the end of the runway. The walker takes that patch on the next round with no duplicate data resets.

A read ending at $E$ enables X or Z data measurements in the last layer of round $E-1$. A Y input instead leaves the walker at $E$ and enters the stationary reader at that location for $P$ rounds. The physical occupancy bit clears independently of the decoder's lifetime. With the replacement bit set, the new Z patch starts at $E$ for an ordinary read or $E+P$ for a layer containing a Y reader. Reuse in the latter case waits for both footprints to clear. The decision to start these resets comes entirely from the installed command and physical calendar. There is no input for a decoded value on this path.

## From moving flags to fixed gate words

[The grid](../rtl/walk_lake_gate_grid.sv) builds constant templates at elaboration for a single rectangle and each half of a horizontal or vertical double. Each has two gaits. In incoming doubled coordinates odd sites carry data. Even sites are check centers, supplemented by resets on the leading edges. CX layers one and two use incoming centers. Three and four use translated centers. With $s=+1$ on an even step and $-1$ on an odd step the four check-to-data directions for Z are $(1,s),(-1,s),(1,-s),(1,s)$. An X check reverses the middle two directions and controls the CX. A Z check is the target. The check and its partner must both be present on the relevant lattice. This preserves the order at corners and along seams.

Incoming patch or bridge resets replace the corresponding occupied idles in layer zero. Outgoing data reads replace idles in layer five. A bridge reset can fall on one half of a double and the read on the other. The grid translates each packed strip of seven panels by the current phase modulo the tape length, then applies the vertical gait. On the odd phase a bridge row can pass into the next panel row. The [stationary overlay](../rtl/walk_lake_station_gates.sv) inserts the fixed-position commands and checks for a collision, including a collision with an occupied idle.

On `issue`, consume six successive layers $k=0,\ldots,5$. Each panel has $N=2(d+1)^2$ physical sites at doubled coordinates $0\le x,y<P$ with the same parity. The 5-bit field for panel $a$ begins at bit

$$5\left((28k+a)N + (d+1)y + \lfloor x/2\rfloor\right).$$

| Code | Physical command |
|---|---|
| 0, 1 | Absent, occupied idle |
| 2, 3, 4, 5 | R, RX, M, MX |
| 6–9 | CX control with target NW, NE, SW, SE respectively |
| 10–13 | CX target with control NW, NE, SW, SE respectively |
| 14–19 | RT, H, C_XYZ, C_ZYX, SQRT_X, SQRT_X_DAG |
| 20–23 | CZ with partner NW, NE, SW, SE respectively |

Both endpoints of a two-qubit instruction identify the same physical gate. NW means $(-1,-1)$, and $y$ increases downwards. At distance seven the full array has 107,520 bits per round distributed across the 28 panels. This is a parallel internal representation. Pulse synthesis, analog actuation and confirmation from individual qubits remain outside the model. The [Python channel](../php/walk_lake_channel.py) simulates the quantum circuit from the same issued layers.

## Agreement and admission

The controller's command and decoder voters first identify the control replicas agreeing at both endpoints. The seam voter uses only these eligible copies, and the lifetime voter requires a pair eligible at the seam voter. Two **complete** physical trajectories must agree, including occupancy, masks, phase, bank, remaining duration and validity. A dissenting copy stays excluded until reset. Loss of agreement or an invalid trajectory blanks the gate outputs and signals a fault. The system checks `seam_fault` continuously and requires `seam_ready` at `CLOSE`, the next issue and completion. Missing that acknowledgement suppresses issue, decoder commands and release immediately and latches a fault. Ordinary decoder lag occurs before `CLOSE` and can consume extra classical clocks.

Connect `seam_layers`, `seam_excluded` and `seam_inhibit` from the protected system to `layers`, `excluded` and `inhibit` at the receiver, and return `ready` and `fault` to `seam_ready` and `seam_fault`. These are internal wires. The serial program interface is unchanged. The acknowledgement certifies the digital clock and guard. It cannot detect a shared timing error, an incorrect physical acquisition strobe or an actuator failure. The clock, common inputs, interlocks, voting logic and local site decoder are trusted under the [existing fault model](walking-lake-protected.md#what-the-protection-assumes). Timing closure and placement of independent replicas remain physical design tasks.

## Checks

```sh
python -m unittest tests.test_walk_lake_seam tests.test_walk_lake_protected \
  tests.test_walk_lake_gate_grid tests.test_walk_lake_station_gates
```

The uncompressed [standalone bench](../tests/walk_lake_seam_tb.sv) exercises eight simultaneous mixed joins, both gaits, holds, wrap, malformed commands and single and double faults. A shortened $H=2$ calendar visits every starting alignment at $d=7,9,17$. The ordinary $H=328$ tests exercise multiple laps at each distance. Expected bridge sites come from the difference between the [gate lists](../php/walk_lake_rect.py) with and without opening or splitting. The protected system tests also cut the acknowledgement at launch and close, and signal an endpoint fault during a walk.

The [lifetime bench](../tests/walk_lake_motion_tb.sv) holds the clock enable at every stationary instruction, verifies the two reuse delays and injects disagreements in separate lifetime and seam copies. The [walking gate test](../tests/test_walk_lake_gate_grid.py) checks 19,740,672 individual 5-bit words across 288 frames, all phases, six sublayers and all 28 panels at distances 7, 9 and 17. The reference lays down the simulator's actual rectangle gate lists independently, including active idles, both CX endpoints, translated bridge data and unoccupied sites.

The live raw T test checks every join against the channel and deliberately delays the Y reader. The physical clock reaches 4,016 while the decoder is at 3,992. With `+service` the bench records `ahead physical_tick decoder_tick` during lag and `seam tick opening split guard_last bank phase zz_hex xx_hex` on each event. In [co-simulation](../tests/walk_lake_seam_observe.svh) the independent checker derives expected coordinates from absolute acquisition time and the original logical endpoints.

For fast runs, `WALK_LAKE_DESCRIPTOR_ONLY` omits the combinational gate expansion and records its inputs. `WALK_LAKE_SEAM_SKIP` abbreviates empty input runs inside a pitch. The emitted `max_span` bound preserves pitch transfers, reset and read edges, all stationary rows, the first and last joined extractions, and the last guard row. Leave both macros undefined for hardware and present one row per acquisition.

A protected direct T run at $d=7$, physical error rate $2\times10^{-6}$, seed 1, a forced first-attempt seed fault and the controller upset enabled checked 254 join layers. These contained 265 ZZ and 95 XX contacts. Of the layers, 106 had two simultaneous contacts, 13 mixed orientations and 128 split inside a pitch. The second attempt released after 3,742 laps with zero row stalls at 100 clocks per comparison. This is an execution check for that program and seed.
