# Five programs on the walking processor

[Open the walking processor](https://ecpeterson.github.io/quantum-tape/walking-lake.html) · [Overview](../README.md) · [Run the programs](reproduction.md) · [Compiler](../php/walk_lake_gallery.py) · [Instruction format](walking-lake-program.md)

All nine recordings run the distance-seven [forward-only Bell port](forward-port.md) with protected RTL control and a moving decoder. The recording menu changes the experiment. The download link beside it saves the exact serial job. For offline playback, run `python3 -m php.walk_lake_view` from the repository root and open `build/walking-lake.html`. This also writes all five files to `build/programs/`.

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

Each link opens a cue in the program. Seeds identify simulation runs. The handoff experiments share a single input file permitting up to three factory attempts. Walking rounds exclude the ideal probe and the 656 drain rows. A factory check of 3 causes a retry and 0 accepts a batch.

| Program | Bytes | Recording | Seed | Factory checks | Walking rounds |
|---|---:|---|---:|---|---:|
| `handoff.lake` | 18 | [Two reset faults](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=carry&view=port&cam=lab&t=201383) | 4 | 0 | 248,080 |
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

For the two direct programs, inspect **Physical gates** for the six gate layers on 34 panels. The [bus replay](../php/walk_lake_flyby_archive.py) reuses identical commands with the appropriate panel rotation. The [port audit](../php/walk_lake_flyby_gates.py) independently checks the cross-module edges during each joint. The quantum noise and station matching run in software. The RTL receives measurements and comparison data. Only the simulator knows the physical fault locations.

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
