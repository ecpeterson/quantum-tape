# Repeated cultivated T gates on two strips

The factory stays on F. The computer can request another checked state
before the preceding operation finishes. Moving the Bell receiver from D5
to a **fresh D4** saves the second teleportation. Measuring the two data
parities during the existing transfer saves another two operations.

At distance seven the first direct T takes **3,808 rounds** with room for
two rejected attempts. The next three take **3,472 rounds each** in the
four-request test. Both strips keep walking through the fixed two-panel
aperture. There are still 28 cross-strip couplers. No cultivation gates
are required on the computer.

The optional `--fixed-y` schedule concentrates all Y operations at one
position along D and V. It reduces **T, H, T† from 32,592 to 14,224
rounds** by using freshly cleared neighbors for the Hadamard.

## Run it

Install the [walking dependencies](../requirements-walk.txt). Run from the
checkout root. The optional hardware checks require Icarus Verilog.

```sh
python -m php.walk_lake_pipeline tht --fixed-y --strike-at 5 --seed 1 --p 3e-5 --trace tht.json --output tht.lake
python -m php.walk_lake_pipeline single --data-phase 4 --strike-at 0
python -m php.walk_lake_pipeline tht --strike-at 5 --seed 1023 --p 3e-5 --station-rtl --audit-grid
python -m php.walk_lake_pipeline train --strike-at 4 --seed 1023 --p 3e-5 --trace train.json --output train.lake
python -m php.walk_lake_pipeline train --strike-at 4 --seed 1023 --p 3e-5 --no-prefetch
```

`single`, `pair` and `train` perform one, two and four T gates on D2.
`tht` performs T, H, then T† on D2. The repeated phases deliberately
remain separate to exercise the supply and feedback. `--strike-at` injects
a Z fault on the first seed of a zero-based **instruction**. The second
TAKE is instruction 4 in the train and 5 in the Hadamard program.
`--limit 1` with either strike exercises exhaustion.

The [B-format simulator](../php/walk_lake_pipeline.py) can run the whole
job in software. To check the integrated fixed-Y processor with Icarus, run

```sh
python -m php.walk_lake_pipeline tht --rtl --strike-at 5 --seed 1023 --p 3e-5
python -m php.walk_lake_pipeline train --rtl --strike-at 4 --seed 1 --p 3e-5
python -m php.walk_lake_pipeline tht --rtl-gates --strike-at 5 --seed 1 --p 3e-5
python -m unittest tests.test_walk_lake_pipeline_control tests.test_walk_lake_pipeline_decoder tests.test_walk_lake_pipeline_rtl
```

Both RTL modes select `--fixed-y`. The older `--station-rtl` checks
the [cultivator](../rtl/walk_lake_cultivator.sv) alone. The optional
`--audit-grid` checks the software schedule separately, expanding
representatives of equal moving descriptors and checking placement
in each round. The [gallery](gallery.md#fixed-y-and-local-h) opens on the fixed Y profile, with a second run of four T gates and the original A-format recordings available in the menu.

## Fixed Y processor in RTL

The [top level](../rtl/walk_lake_pipeline.sv) implements the restricted
B profile described [below](#instruction-contract-and-evidence).
It builds with `WALK_LAKE_PIPELINE`, `WALK_LAKE_FLYBY` and the RTL
directory on the include path. The [build helper](../php/walk_lake_pipeline_rtl.py)
generates the station ROMs. The reset phase is a build parameter.
The loader rejects a mismatched image. The A-format processor retains
its D5, raw injection and 15-to-1 programs. B schedules with bit 7 clear
are software comparison cases.

* The [sequencer](../rtl/walk_lake_pipeline_control.sv) receives the
  image over `load` and `din`, most significant bit first. Dropping
  `load` commits the checked image. Three rails compute timing,
  reservations and [local frames](../rtl/walk_lake_pipeline_frames.sv).
  The voter isolates a disagreeing rail until reset. The cultivator has
  its own three rails. The physical samples, decoder, buffer and final
  gate distribution are shared. Triplication of the command word alone
  gives no guarantee against faults at those shared points.
* A walking row commits on `row_valid && row_ready`. The [gate endpoint](../rtl/walk_lake_pipeline_gates.sv)
  emits six layers per row. The walking lattice is placed first.
  **Only physical panel 7 of D and panel 7 of V connect to the Y ROM.**
  These are zero-based panel numbers, independent of which patch is
  passing. The D panel supports both operations and V only prepares.
  Collision detection counts an occupied idle. The separate F7/F0
  cultivator accepts six sublayers per reserved row, with the sixth
  coincident with the walking handshake. Its reports determine retry,
  exhaustion and the accepted F0 frame and comparison face.
* The [receiver](../rtl/walk_lake_pipeline_decoder.sv) uses the same
  stage geometry as the gates. Physical comparisons enter the spatial
  Lake hierarchy. Its wall timers distinguish a retiring patch from
  a joint on other patches. The controller retains the W5/D4 Bell
  sign before reusing W5, then chooses MX4 or MY4 from both raw parity
  meters, their decoded signs, the incoming frame and phase direction.
  The H legs collect each sign after its guard. A buffered F0 survives
  data-only packet boundaries.
* The local Y solver returns two signs, a 64-bit panel face and, on MY,
  one raw meter. During MY, one pitch of walking samples waits in a
  16-row buffer. Replay begins with the delayed face XORed into the
  first contraction. Physical time advances monotonically. Only the
  decoder reads the saved timestamps. If the result or replay takes
  longer than the available classical time the next row waits. Tests
  use handshake delays without adding quantum idle faults. The launch
  waits for its local result at the birth cut.
* A single ideal terminal comparison and 656 diagnostic rows follow
  the physical program. Only `released` authorizes the output.
  Exhaustion, a decoder abort and a hardware fault are distinct.
  An early abort stops issue immediately, even inside a software
  sampling interval.

### What the hardware check establishes

The [bench](../tests/walk_lake_pipeline_tb.sv) replays samples from
the noisy circuit. Python supplies the quantum measurements and the
existing checked local Y matching results. It supplies no decoder hits,
heralds, basis choices, gate calendars or Pauli updates. The simulator
and RTL run independently on the same trajectory. A divergent basis
fails the comparison. This is replay, so a divergent RTL decision
cannot cause the sampler to generate a new trajectory.

`--rtl` compares every command descriptor and detector event, all
station verdicts, basis choices, local registers and both frames at
retirement. It also checks all physical gate words during each Bell
contact and each Y visit. `--rtl-gates` keeps the 130,560-bit walking
gate bus connected continuously inside the processor, checks collisions
on all rows and samples additional physical words at stage boundaries
and every 112 rounds. It takes considerably longer in Icarus.

At $p=3\times10^{-5}$, seed 1023, with a strike on instruction 5,
the first command above checks 14,224 descriptors, 96 physical rows
and 1,745 detector hits including 10 on seams. It chooses X at 3,096
and Y at 13,464. In the JSON, `y_cuts` lists the physical cut and a
read flag (0 for launch and 1 for MY). The last cut is 13,792.
The corresponding entry in `y_results` is 13,808, after the reader
has the complete face. Final `mid`, estimated frame and known frame are
1, 578 and 0. The bench takes 40,475 clocks after loading including
the final drain. Its largest interval between accepted walking rows
is 31 clocks. Those figures describe a bench with inputs ready.
They exclude the time to solve the Y matching problems and do not
establish a clock frequency or a bound on backpressure.

In a separate continuous gate run, seed 1 with the same strike selects
MY twice. With input stalls and one control rail corrupted, all 1,687
detector hits and 327 sampled gate rows agreed. For a decoder abort,
try `python -m php.walk_lake_pipeline single --rtl --seed 1 --p 1e-3`.
The first herald rejects at 128. The physical controller stops at 231,
with 822 matching detector hits. The software sampler finishes its
current interval at 256. The abort check only compares issued rows.
Any unobserved raw meters in the discarded block have no effect on
earlier retirements.

## What each change saves

These are simulated physical rounds through the last operation, excluding
the final ideal probe and 656 diagnostic rounds. At one microsecond per
round the first and last entries take 9.184 and 3.808 ms. Every entry uses
the fast schedule, a full 328-round guard on ordinary joins and a 16-round
Bell contact followed by 328 rounds. The table includes the zero-rejection
and one-rejection cases, which coincide at these offsets.

| Receiver | D/V offset | Shared work | First XX | Finish |
|---|---:|---|---:|---:|
| D5 | 0 | None, gallery baseline | 2,080 | 9,184 |
| D5 | 3 | None | 1,312 | 8,400 |
| D5 | 0 | TAKE and direct T | 2,080 | 6,832 |
| D5 | 3 | TAKE and direct T | 1,312 | 6,048 |
| D4 | 4 | None beyond direct delivery | 1,312 | 6,048 |
| D4 | 4 | Both parity checks during transfer | 1,312 | 3,696 |
| D4 | 5 | Same with two retries covered | 1,440 | 3,808 |

Use `--receiver D5`, `--no-fuse` and `--data-phase` to isolate these changes.
The [D5 schedule](../php/walk_lake_fusion.py) reads and prepares D3 and
D4 together, pairs ZZ23 with ZZ45, then pairs ZZ34 with MX5. The
[D4 schedule](../php/walk_lake_landing.py) reuses the receiving patch
directly. It also combines the two parity checks with work already
required for the transfer.

### Choosing the phase

At pitch number $k$, W5 reaches physical column zero when
$k+6=0\pmod 8$. Receiver D$j$ must satisfy $k+j+s=0\pmod 9$, where
$s$ is the initial displacement of **both** computer lanes. Each pair
meets every 72 pitches, or 1,152 rounds. The compiler searches the nine
offsets once for the earliest meeting at or after $128n+984$, with $n$
the first TAKE's attempt budget. This choice is for a cold start.
It makes no claim of global optimality for arbitrary programs.

For direct D4 delivery, +3 reaches 3,584 rounds on the first try but
takes 4,704 on a retry. At +4, two attempts fit. A third pushes the finish
to 4,816. The default +5 gives away 112 rounds relative to +4 and
absorbs all three attempts. No later instruction changes the phase.

### A single D4 delivery

Here is the first-attempt timeline at +5 without `--fixed-y`. Old D3 and D4 can be dirty.
The instrument measures them before using their physical sites again.

| Rounds, end excluded | Factory and port | Computer |
|---|---|---|
| 0–128 | Check the seed and launch F0 on acceptance | Walk the five old patches |
| 128–456 | Prepare W0 and W6 in X | Read old D3 and D4 in Z at the cut |
| 456–784 | Merge W6 and W0 in ZZ | Retire old D3 and D4 |
| 784–1,112 | Split guard and fresh Z on W5 | Fresh Z on D4 and X on D3 |
| 1,112–1,440 | Walk to the aperture | Walk to the aperture |
| 1,440–1,784 | XX on W5 and D4 for 16 rounds, then split guard | Same Bell pair |
| 1,784–2,440 | XX on F0 and W0, ZZ on W5 and W6, then guards | ZZ on D2 and D3, then guard |
| 2,440–3,096 | Read F0 and W0 in Z, W6 and W5 in X, then retire | ZZ on D3 and D4, then guard |
| 3,096–3,136 | Free after retirement | Pad the block and settle the basis decision |
| 3,136–3,808 | May start the next request | MX3 and conditional MX4 or MY4, Z resets, padding and conditional Z2 |

The last two parallel layers act on disjoint sets of patches. Their
measurements commute even while the two sides remain entangled. The
computer needs both parity signs and the Bell frame **before selecting
the X/Y basis**. During the earlier ZZ34, the fresh D4 discrepancies
remain in the live decoder. Moving these into a second packet as well
would double-count them. [Signed-flow tests](../tests/test_walk_lake_landing.py)
recover the circuit from the lifetime history, check both conditional
branches and vary the true and estimated D4 Paulis independently.

## Repeated supply

F and W must be empty and their old measurements retired for a full
guard. On the last read layer of a direct parity or Clifford request,
the sequencer can look past conditional Paulis to one unconditionally
upcoming TAKE. It launches on the next aligned F7/F0 lap. One attempt
costs 128 rounds. Even the worst alignment and three attempts fit inside
the 656 rounds of ordinary read and retirement. A failed attempt never
creates an F0 lifetime. A success immediately starts a **noisy walking
F0** with the measured open face, pending comparisons and both decoder
signs. Data-only packet boundaries leave those signs alone. No second
launch can overwrite the buffer.

For the four-T example above, the station rejects the second seed at
3,328 and accepts its replacement at 3,456. The first T finishes at
3,808. The accepted state has walked for 352 rounds when requested.
The subsequent W5/D4 contact begins at 4,896. Without prefetch it
begins at 6,048. The early start saves a whole rendezvous period before
block padding.

| Benchmark with the second seed struck | On demand | One slot | Rounds saved |
|---|---:|---:|---:|
| Two T gates | 8,400 | 7,280 | 1,120 |
| Four T gates | 17,696 | 14,224 | 3,472 |
| T, routed H, T† | 32,592 | 32,592 | 0 |
| T, local H, T† with `--fixed-y` | 14,224 | 14,224 | 0 |

With routed H the 31-byte T, H, T† program waits 368 fewer rounds for the source,
then waits 368 more at the aperture. The intervening H takes **24,752**
rounds, including two SWAPs of 9,856 rounds each to reach and restore
the D4 basis-change site. The four-T program is 46 bytes. Its three
observed intervals exclude the initial cold start. Longer runs can see
different padding and alignment.

## One fixed Y location on each computer lane

With `--fixed-y` the D lane needs the [Y preparation and inverse readout
circuits](walking-lake-parity.md) at one lab position. The V lane needs
only preparation at the same position along the strip. D3 and D4 see
that station at different times. This uses two lane footprints, a shared
schedule and the existing D/V neighbor contacts. There is no Y transfer
across the F/W to D/V aperture. The count refers to positions that need
the special gates. It does not measure physical area or the number of
controls needed inside each instrument.

At a cut $t$ the origin of slot $j$ on either lane is
$x=(t+16(j+s))\bmod144$. A Y launch **ends** at the cut, while an MY
**starts** there. The aperture sets $x=0$ for D4 at the start $J$ of
the Bell contact. Issue the basis decision at $J+1656$ after the Bell
contact, split guard and two guarded joints. Another 328 walking rounds
put D4 at $x=1984\bmod144=112$. That fixes the Y location independently
of the phase, retries or prefetch. In the example above, the decision
moves from 3,136 to 3,096 and the reader starts at 3,424 if selected.
Only the final suffix pads to a multiple of 112 rounds. Both basis
branches still finish at 3,808. This assumes the decoded signs are
available at the decision cut. A controller that misses a deadline must
account for the next visit to this site.

### Local H on D2

The direct T ends with D3 and D4 in Z+ up to tracked signs. Discard
those patches in Z and leave D4 free during both D3 launches. Each of
three legs waits for the next 16-round launch window ending at $x=112$.
All live patches keep walking and accumulating noise. D3 supplies the
horizontal ZZ contacts and V2 the vertical XX contact. The
[three rotations](walking-lake-hadamard.md#six-raw-bits-and-two-frames)
act directly on D2. D0 and D1 stay in memory.

| Rounds at +5 | Operation | Y enters | Join interval | Read cut |
|---|---|---:|---|---:|
| 3,808–4,464 | Clear D3 and D4, then retire both | | | MZ at 4,136 |
| 4,464–6,232 | Wait 112, launch D3, use and retire | 4,592 | ZZ [4,920, 5,248) | MX at 5,904 |
| 6,232–7,976 | Wait 88, launch V2, use and retire | 6,336 | XX [6,664, 6,992) | MZ at 7,648 |
| 7,976–9,688 | Wait 56, launch D3, use and retire | 8,048 | ZZ [8,376, 8,704) | MX at 9,360 |
| 9,688–10,080 | Restore Z+ on D3 and D4, then pad 64 | | | |

Each launch has a full 328-round guard. Each join and read costs 656
rounds including its guard. Final Z preparation takes 328 rounds.
Prefetch can begin at 9,032 when the last read layer starts. With a
strike on instruction 5, the next attempt starts at 9,088, rejects at
9,216 and its replacement succeeds at 9,344. F0 walks for 736 rounds
before use. The next Bell contact starts at 11,808 with or without
prefetch. **H takes 6,272 rounds** in this example. The same 31-byte
program takes 14,224 rounds instead of 32,592, a saving of 18,368
rounds, or 18.368 ms at one microsecond per round.

For each leg XOR the joint outcome with the destructive outcome to get
$a,b,c$ in order. The ideal branch implements
$X_2^{1\oplus a\oplus b}Z_2^{1\oplus b\oplus c}H_2$ up to global phase.
The known frame includes both constant bits. The discrepancy packet
uses columns `0, 0, 4, 4, 132, 132, 128, 128` in time order. The initial
MZ pair carries no logical weight. Incoming D2 Paulis exchange axes and
the fresh D3 and D4 retain their own signs. A hidden Y sign flip on leg
one, two or three leaves respectively X, XZ or Z on D2.

## Instruction contract and evidence

The first byte is `0xB0 | (request_count - 1)` with one to sixteen
requests. The next byte contains the reset panel in bits 0–3, D4
selection in bit 4, fusion in bit 5, prefetch in bit 6 and the
fixed Y schedule in bit 7. The remaining [request packets](walking-lake-program.md)
retain their individual checksums, followed by the big-endian CRC32
over the entire preceding frame. The loader checks all instructions,
register uses and limits before issuing anything. Pipeline programs
reserve the source for cultivation. Raw and distilled programs retain
their existing A-format implementation.

Bit 7 requires fused D4 delivery. It accepts an initial direct T or
T† block and then any sequence of direct T, T† or H2 within the packet
limit. A T block comprises exactly four requests ending in the normal
conditional Z2. H2 is the existing `compile_h(2)` packet with the two
routing SWAPs elided by the backend. This restricted grammar proves
scratch availability inductively. Every admitted H follows a block
that returned D3 and D4 in Z+, and does so itself. An H on arbitrary
input data would risk erasing two live qubits. With bit 7 clear the
general backend retains its existing behavior.

Only a cultivated TAKE, unconditional MZ3 with X reset into m2, and
direct parity instruction in that order can fuse. The parity may be
forward or inverse. One retirement record spans those three instructions
and records the inclusive last index in `through`. m3 is preserved. The
conditional Z still executes as a separate local instruction. The output
trace distinguishes station launch, each herald, demand, accepted
storage, aperture wait and physical completion. A speculative exhaustion
lets the preceding request finish, then terminates at the failed TAKE
before modifying its scratch. A decoder abort suppresses release.

[Regression tests](../tests/test_walk_lake_pipeline.py) cover malformed
programs, the third attempt, exhaustion, continuous storage faults,
a deliberately hidden logical error and repeated RTL station use. For
a small circuit-noise sweep, use the default +5 schedule and three
attempts with the Python station. At each of $p=2\times10^{-6}$ and
$p=3\times10^{-5}$ run `single` with seeds 1–128 and no strike, then
`train` and `tht` with seeds 1–32 and a first-attempt strike on their
second request for a resource. We repeated the sweep with `--fixed-y`.
The table gives the counts for either schedule.

| Physical error rate | Single T | Four T | T, H, T† |
|---|---:|---:|---:|
| 0.000002 | 128/128 | 32/32 | 32/32 |
| 0.000030 | 128/128 | 31/32 | 32/32 |

Each numerator counts a released branch matching the expected operation
to $10^{-10}$. The higher-noise train at seed 6 exhausted its second
request. The check compares all 32 output rows and eight clean-scratch
input columns up to a single common phase, including the branch
normalization. The [fixed Y tests](../tests/test_walk_lake_fixed_y.py) check
all nine phases, derive signed flows from the measured schedule, cover
all 64 H outcomes and deliberately hide an error on each Y launch. To
repeat these checks and audit a noisy two-transfer example, run

```sh
python -m unittest tests.test_walk_lake_fixed_y
python -m php.walk_lake_pipeline tht --fixed-y --strike-at 5 --seed 1 --p 3e-5 --audit-grid
```

These finite samples test scheduling and feedback.
They do not establish resource fidelity, a threshold or a bound on the
probability of silent logical errors.
