# Eight programs on the walking processor

[Open the walking processor](https://ecpeterson.github.io/quantum-tape/walking-lake.html) · [Overview](../README.md) · [Run the programs](reproduction.md) · [Compiler](../php/walk_lake_gallery.py) · [Instruction format](walking-lake-program.md)

All thirteen recordings use the distance-seven [forward-only Bell port](forward-port.md) with protected RTL control and a moving decoder. The four recordings with cultivation use [`fast`](walking-lake-program-timing.md), the current simulation default. The original nine use `standard`. The recording menu changes the experiment. The download link beside it saves the exact serial job. For offline playback, run `python3 -m php.walk_lake_view` from the repository root and open `build/walking-lake.html`. This also writes all eight files to `build/programs/`.

## Fixed Y and local H

The [local Hadamard](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=tht&t=6328&cam=lab) opens halfway through a Y+ launch on V2. Choose **Lab** to see two lime outlines at the same physical column. D[7] prepares and reads. V[7] only prepares. D3 and V2 are moving slots, so the numbers on the patches need not match the panel underneath. The computer starts five panels ahead of the factory. The lap counters count distance traveled since that reset.

| Tick | Cross-check in T–H–T† |
|---:|---|
| [1,440](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=tht&t=1440&view=port&cam=lab) | W5 and D4 open XX at panel 0. The link closes at 1,456. The two data parities overlap the Bell projections. |
| 4,576 / 6,320 / 8,032 | D3, V2 and D3 take turns at panel 7 for 16 ticks each. Select the three Y+ buttons to visit their midpoints. D2 stays on its wire. The joint sequence is ZZ, XX, ZZ. |
| [9,216](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=tht&t=9216&cam=lab) | Seven strict checks fire during the final D3 read. P6 retries while P5 keeps running. At 9,344 the next state passes and F0 walks until H finishes at 10,080. |
| [13,792](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=tht&t=13792&cam=lab) | D4 stops at the Y reader. The buffer fills as D3 and the tape continue. Click it to jump to the result at 13,808. The decoder volume dates each sample by the quantum tick it describes. The buffer gives the measured delay to decoder issue in RTL clocks. |
| 14,224 | The final conditional Z takes zero extra rounds. The ideal probe and decoder drain end at 14,880. |

To compare with a stream of requests, choose [Four T gates](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=train&t=3328&cam=lab). Jump to 3,424 to see another attempt run while the receiver buffers D4 readout. Both examples use the [fixed Y instruction profile](walking-lake-pipeline.md). The simulator supplies the quantum samples and local Y matching results.

## Two-panel Bell port

[Start with two faulty resets](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=carry&view=port&cam=lab&t=201383). Both rings move one column per round. The factory takes 128 rounds to circle its eight panels, the computer 144 to circle nine. A pair of fresh patches can measure XX together only when both arrive at the same two-panel opening. The controller computes the wait after the factory check. Watch W5 on the factory work lane and D5 on the computer.

| Tick | What to look for |
|---:|---|
| 201,240 | Local joins have finished. Both modules walk another 136 rounds to line up. |
| 201,376 | The XX measurement starts. A Z fault hits a W5 reset. |
| 201,383 | A second Z fault hits W5. The first two detections cancel. |
| 201,384 | A third detection appears. It reaches L1 at **201,391**. |
| 201,392 | The quantum joint splits. The charge travels to the next decoder bank. |
| 201,399 | L1 closes its seam. The [age rule](walking-lake-seam-time.md) changes the XX sign for the charge already there. |
| 201,720 | The controller consumes the sign and continues the Bell protocol. |

For a comparison, open the [reference shot](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=pass&view=port&cam=lab&t=201399) at the L1 decision. Both recordings use the same 18 bytes and the same background noise. The two extra faults change the decoder's work. Both runs deliver the right logical frame.

## Choose a recording

Each link opens a cue in the program. Seeds identify simulation runs. The handoff experiments share a single input file permitting up to three factory attempts. Walking rounds exclude the ideal probe and the 656 drain rows. For 15-to-1 distillation a factory check of 3 causes a retry and 0 accepts a batch. For cultivation the table counts failed strict checks.

| Program | Bytes | Recording | Seed | Factory checks | Walking rounds |
|---|---:|---|---:|---|---:|
| `fixed-y-tht.lake` | 31 | [T · local H · T†](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=tht&t=6328&cam=lab) | 1023 | 0, 7, 0 | 14,224 |
| `fixed-y-train.lake` | 46 | [Four T gates](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=train&t=3328&cam=lab) | 1 | 0, 7, 0, 0, 2, 0 | 14,224 |
| `handoff.lake` | 18 | [Two reset faults](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=carry&view=port&cam=lab&t=201383) | 4 | 0 | 248,080 |
| `direct-cultivated.lake` | 15 | [Cultivation](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=cult&t=127&sub=4) | 1023 | 0 | 9,184 |
| `direct-cultivated.lake` | 15 | [Cultivation retry](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=cultRetry&t=116&sub=3) | 1 | 7, 0 | 9,184 |
| `direct-raw.lake` | 16 | [Direct T](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=dirRaw&t=2944&view=trail&span=112&scale=log&cam=lab) | 29 | Bypassed | 4,368 |
| `direct-factory.lake` | 15 | [Factory retry](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=dirRetry&view=port&cam=lab&t=402976) | 1 | 3, 0 | 420,224 |
| `conditional.lake` | 26 | [Conditional basis](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=auto01&t=431761&pass=1&pin=D4&view=trail&span=40) | 1 | 3, 0 | 442,960 |
| `reuse.lake` | 56 | [Reuse and readout](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=reuse&view=port&cam=lab&t=468640) | 3 | 0, 0 | 543,872 |
| `handoff.lake` | 18 | [Reference](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=pass&view=port&cam=lab&t=201376) | 4 | 0 | 248,080 |
| `handoff.lake` | 18 | [Three X faults](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=burst&t=203593&view=trail&span=240&scale=log) | 4 | 0 | 248,080 |
| `handoff.lake` | 18 | [Controller upset](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=retry&t=12880&view=layers) | 7 | 3, 0 | 449,904 |
| `handoff.lake` | 18 | [High noise failure](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=busy&view=port&cam=lab&t=201388) | 4 | 0 | 248,080 |

## Reading the display

The serial input, logical circuit and decoder share a round cursor. Select a gate to seek or enter a tick. Space toggles playback. Left and right step through motion passes. Shift with an arrow moves one tick. The page saves the selection in the URL fragment.

Gold brackets mark the fixed port on panels 0 and 1, even while the link is off. Blue shows the active XX merge. The decoder state moves once per pitch of 16 rounds, so its bank can lag the leading edge of a patch. A classical connection between banks can outlive the quantum links. Logarithmic time expands recent events. It changes the spacing on screen only.

For the two fixed Y and three direct programs, inspect **Physical gates** for the six gate layers on 34 panels. The [bus replay](../php/walk_lake_flyby_archive.py) reuses identical commands with the appropriate panel rotation. The [port audit](../php/walk_lake_flyby_gates.py) independently checks the cross-module edges during each joint. The quantum noise and matching for ordinary launches and Y readout run in software. The cultivation station checks its reports in RTL. The RTL receives measurements and comparison data. Only the simulator knows the physical fault locations.

## Cultivation

Select **Cultivate T** or either single-request cultivation recording. Both use the same 15 bytes. The fixed station straddles the periodic edge of the F strip. The close-up puts the rightmost panel F7 beside the leftmost panel F0. The label F0 also names the moving patch that leaves from panel 0. In **Lab** you can see the patch leave the station.

**Layers** plays the station circuit through its decision. Use the small arrows beside it to advance one physical gate layer. The station starts at tick 115, layer 1 of 6 (numbered 0–5). The 77 station layers are numbered 0–76. **Physical gates** shows the same slice over the entire device. The pass selector is independent and steps the decoder.

* [Seven T gates](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=cult&t=119&sub=0) act in parallel. Follow the **ZZ** and **Grow** steps to see the state move onto the surface code.
* [A Y fault](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=cult&t=127&sub=4) lands on a CX control in layer 75. Step through the last measurements to [the decision](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=cult&t=128). The 269 internal parities all pass. Four outgoing checks disagree. [Follow F0](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=cult&t=129&pin=F0&view=trail&scale=log&span=40) to see the decoder cancel them in two pairs.
* [A deliberate Z on the seed](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=cultRetry&t=116&sub=3) makes seven checks odd. Select any check on the rejection grid to inspect the report bits in its parity. [At tick 128](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=cultRetry&t=128) the hardware rejects the attempt. P1 stays current, with no F0 patch released. [At 256](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=cultRetry&t=256) the second attempt succeeds.

The extra 128 rounds reduce the later alignment wait from 968 to 840. Both shots catch [the same XX window](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=cultRetry&t=2080&view=port&cam=lab) at 2,080–2,095. The state reaches D4 at 6,160. At 8,480 the first recording selects [X](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=cult&t=8480) and the retry selects [Y](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=cultRetry&t=8480). The two selected outcomes illustrate timing and control. They do not estimate the logical error rate. [Circuit, noise and assumptions](walking-lake-cultivation.md).

## Direct injection

The raw program skips the factory and the port. Step from the X fault at **2,935** through promotion at **2,942** to the committed D4 correction at **2,944**. Two ZZ results select the D4 basis. The Y reader runs over **3,992–4,007**. Inspect gate layer 0 at **4,008** for the D3 and D4 resets while the old results are still resolving. At **4,368**, register m1 triggers Z on D2. [Injection circuit](walking-lake-parity.md).

## Factory retry

A deliberate Z on the first T seed produces CHECK 3. The next batch passes with CHECK 0. Both modules continue extracting memory checks while they approach the opening. Inspect XX at **402,976** and the Y read at **419,848**. In this shot the final conditional Z stays off.

## Conditional basis

The [two-CNOT version](walking-lake-auto-t.md) uses a Y+ helper. A D4 detection at **431,752** reaches L1 at **431,759** and exits at **431,761**. At **442,288**, the Z read of D3 has stored zero in m0. This selects X on D4. Its result sets m1, enabling the correction on D2.

## Reuse

Start with label 5. The program applies a Hadamard and consumes two accepted factory outputs. Compare the first XX opening at **227,872** with the second at **468,640**. The program reuses D3 and D4, applies the inverse phase and undoes the copies. The final read at **543,872** returns 5.

## Handoff

The reference shot runs the Bell transfer without a directed fault. Expand **Serial input** to inspect the RUN, PORT and FIX instructions. The first factory batch passes. Compare this with the [two-reset experiment](#two-panel-bell-port) or one of the following three changes to the stimulus.

## Three X faults

Three adjacent W5 idles receive X faults at **203,593**, after the two modules have separated. A surviving detection at **203,594** reaches L1 at **203,601**, L2 at **203,613** and L3 at **203,649**. W5 is read at **203,688**. Watch L3 absorb the charge at **203,743**.

## Controller upset

A Z on the first T seed forces a rejected factory attempt. At **12,880**, a separate [control injection](walking-lake-protected.md) corrupts one controller. The two remaining controllers agree. The retry uses the same meeting rule from the new time. W5 and D5 meet at **422,560**.

## High noise

Between **201,376 inclusive and 201,720 exclusive**, a separate seed-3 stream replaces the walking noise with a rate of 0.0006, twenty times the usual handoff rate. The machine releases a wrong answer with residual frame 0x90 and zero conditional fidelity. This deliberately selected failure illustrates the distinction between a successful controller exit and a correct output.
