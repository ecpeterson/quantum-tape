# Five programs on two walking rings

[Open the walking processor](https://ecpeterson.github.io/quantum-tape/walking-lake.html) · [Overview](../README.md) · [Run the programs](reproduction.md) · [Compiler](../php/walk_lake_gallery.py) · [Instruction format](walking-lake-program.md)

Run `python3 -m php.walk_lake_view` from the repository root and open `build/walking-lake.html`, or open `walking-lake.html` in the demo archive. Every experiment here uses the same viewer and distance-seven processor. The recording menu changes the experiment. The link beside it saves the exact serial job. The compiler also writes all five files to `build/programs/`.

| Program | Bytes | Recording and seed | Moving laps |
|---|---:|---|---:|
| `direct-raw.lake` | 16 | [Direct T](#direct-injection) · 29 | 39 |
| `direct-factory.lake` | 15 | [Factory retry](#factory-retry) · 1 | 3,742 |
| `conditional.lake` | 26 | [Conditional basis](#conditional-basis) · 1 | 3,945 |
| `reuse.lake` | 56 | [Reuse](#reuse) · 1 | 6,623 |
| `handoff.lake` | 18 | [Reference](#handoff), [three X faults](#three-x-faults), [high noise](#high-noise) · 4 | 2,211 |
| `handoff.lake` | 18 | [Controller upset](#controller-upset) · 7 | 4,008 |

A lap is seven pitches of 16 moving rounds. Tick numbers count comparisons. The ideal terminal probe and 656 stationary drain rounds are outside the moving lap count. No host instruction is needed to keep a seam active. The [moving receivers](walking-lake-seam-control.md) track its local phase and confirm completion.

## Reading the display

Enter a **Tick** and press Enter, or use the event arrows to step between faults, hits, promotions and frame writes. Space toggles playback. Left and right move one motion pass. Shift with an arrow steps a tick. Click a patch to focus and click again to widen. The page saves the current view in the URL fragment. To open a cue directly, append its fragment below to the HTML file name.

**History** trails the recorded decoder activity behind the quantum state. Log time expands recent events. It changes screen spacing only. **Live layers** shows the registers at the selected pass. **Tracks** compares timing on a focused wire. **Lab** holds the hardware fixed. A dashed outline can belong to an old lifetime still needed by a delayed plane.

An orange hexagon marks a simulated walking-gate fault. A gold dot or blue diamond marks a Z or X check. Arrows carry messages. A promotion moves a charge to the next decoder level. A frame toggle records an actual XOR contribution. Two identical contributions can cancel. The hardware receives comparison information and raw measurements. The simulator alone knows where the faults were inserted.

## Direct injection

`#lake=dirRaw&t=2944&view=trail&scale=log&span=112&cam=lab`

Start here or watch `direct.mp4` in the archive. The 42-second clip skips waits and holds selected ticks. Expand **Serial input** to follow the two ZZ operations and their guards. The two signs determine X or Y for D4. D3 is read in X. Step from the X fault at **2,935** to promotion at **2,942** and the D4 frame write at **2,944**. The stationary Y reader takes **3,992–4,007**. Inspect **Physical gates**, layer 0, at **4,008** for the two Z+ replacements. The old results feed local memory and the conditional Z on D2. The job reaches its terminal boundary at **4,368**. [Circuit and alternatives](walking-lake-parity.md).

## Factory retry

`#lake=dirRetry&t=418736&view=trail&scale=log&span=112&cam=lab`

A deliberate Z on the first T seed produces CHECK 3. The second attempt passes with CHECK 0. The data ring continues memory rounds during the wait. Seek to **401,512** for the transfer or **418,736** for the read. This uses the same 27-lap tail as the raw program. [Gate coverage](walking-lake-emission.md).

Both direct shots use a **weighted** software station solver in the replay and its queue measurements. The physical gate panel comes from a **bounded** run checked against that schedule. These solvers can return [different logical signs](walking-lake-reader-witness.md). Other recordings show the weighted profile. The moving hierarchy is distinct from either station solver.

## Conditional basis

`#lake=auto01&t=424161&pass=1&pin=D4&view=trail&span=40`

The [two-CNOT version](walking-lake-auto-t.md) uses a Y+ helper and lets you inspect the classical registers one at a time. A first-seed Z causes a retry. Follow the D4 detection at **424,154** through promotion at **424,161** and the next exit. Select **Story steps** to follow the sign into the conditional correction.

## Reuse

`#lake=reuse&t=468160&view=trail&scale=log`

Start with computational basis label 5. A Hadamard precedes T injection. A seed strike on request 1 forces a retry. The program reuses D3 and D4, applies the inverse phase and undoes the copies. Compare the final readout with the expected label 5. [Branch and reuse checks](walking-lake-auto-t.md).

## Handoff

`#lake=pass&t=200688&view=trail&scale=log&cam=lab`

Keep the whole tape visible for the Bell handoff between rings. Expand **Serial input** for the bytes and the RUN, PORT and FIX instructions. The remaining three experiments change only the stimulus or injected faults. The same 18 bytes permit up to three attempts. [Handoff experiment](walking-lake-pair.md).

## Three X faults

`#lake=burst&t=203113&view=trail&scale=log&span=240`

Three adjacent [W5 idles](../php/walk_lake_showcase.py) receive X faults at **203,113**. Follow the extra endpoint through all four planes. The physical read occurs at **203,208** and reaches L3 at **203,263**. The released state is correct.

## Controller upset

`#lake=retry&t=12880&view=layers`

A Z on the first T seed forces a rejected factory attempt. **Jump to upset** shows a separate [controller fault injection](walking-lake-protected.md) at **12,880** on the same schedule. The other two controllers agree. Inspect **421,450** to follow the later data movement.

## High noise

`#lake=busy&t=200889&view=trail&scale=log&span=240`

The [stress interval](../php/walk_lake_busy.py) replaces the walking draws over ticks **200,584–201,567** with a separate stream at 20 times the nominal rate. The computation releases with a nonzero residual frame and zero conditional fidelity. This deliberately selected failure shows the difference between completing on time and computing the right operation.
