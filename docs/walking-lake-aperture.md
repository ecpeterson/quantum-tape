# A two-panel port for Bell teleportation

**Circuit experiment at distance seven.** W5 and D5 start on the two main
strips. They measure XX through a fixed opening two panels long, then
continue on their own strips. The forward-only pass keeps the quantum joint open for one pitch,
then maintains the classical connection through decoding. The Bell protocol teleports the factory output to D5. This removes both short loops and both exit switches.
The [forward RTL](forward-port.md) implements the one-pitch pass. The [switched layout](walking-lake-turnout.md) and reversing walk below are earlier comparisons.

![The loop end has three possible pairs of neighbors. Two moving patches can instead share a two-panel edge.](bell-wiring.png)

[Open the forward pass](https://ecpeterson.github.io/quantum-tape/walking-lake.html#lake=pass&view=port&cam=lab&t=201376)
at the first XX round. The [gate audit](../php/walk_lake_flyby_gates.py)
checks the physical edges across all four CX layers.

## What the switch costs

The short loops W′ and D′ really do meet along their long edges for XX.
The exit to each main strip is different. Draw the loop above main
panel 0, with both feeding the start of panel 1. The loop can also wrap
to itself. This describes connectivity without specifying a packaging
technology.

At the exit the walking gates can connect the final loop column
$x=15$ to main $x=16$ at $y\pm1$. The main panel 0 slot arrives
vacant. For 16 rounds the same patch straddles the cut. There is no
intervening logical measurement. This design only uses outbound exits.

An interior source site has two neighbors behind it and two across
the loop wrap. It needs two more across the exit. Only one partner
is active per gate layer, but the device must support all six. Fourteen
sites per exit reach degree six, counting both ends of those links.

The obstruction goes beyond degree. Take the three loop sites
$(15,1),(15,3),(15,5)$. In each of the three columns to which they
couple (loop 14, loop 0 and main 16), select the site at height 2.
The first two sources connect directly to each selected site. The third
connects via height 4, then height 3 one column farther along that
branch. The nine paths have disjoint interiors, giving a subdivision
of $K_{3,3}$. This rules out drawing all those direct couplers in one
plane without crossings. The [connectivity test](../tests/test_walk_lake_turnout_connectivity.py)
checks every edge of this witness against the physical gate templates.

| Layout at $d=7$ | Links between modules | Extra exit links | Peak degree | Joined rounds |
|---|---:|---:|---:|---:|
| Two loops with exits | 16 | 30 | 6 | 328 |
| Two panels, forward only | 28 | 0 | 4 | 16 |
| Two panels, reverse at the ends | 29 | 0 | 4 | 328 |

These counts are for distinct qubit pairs, with either CX direction
using the same coupler. The two main modules contribute 8,432 links.
With the loop interiors, inter-module links and exits the switched
layout has 8,958. The forward version has 8,460 and the reversing version has 8,461.
These are graph counts for this experiment. They exclude the circuitry
of dedicated injection and readout stations and say nothing about their
layout or the engineering cost of a link between modules.

## How the state gets across

1. Prepare W5 and D5 in $|0\rangle$ at their usual main-strip addresses.
   No unknown state has to enter a side lane. Prepare W6 and W0 in $|+\rangle$.
2. At the opening, perform XX on W5,D5. The resulting Bell pair has
   $ZZ=+1$ and the measured XX sign. The W6,W0 ZZ and D0,V0 XX
   measurements run before this joint in the forward schedule and
   in parallel with it in the reversing comparison.
3. After the split and guard, run the usual XX on F0,W0 and ZZ on W5,W6.
   Read F0,W0 in Z and W6,W5 in X. These measurements teleport F0 to
   D5 up to the [usual frame](../php/walk_ring_port.py). The W and D
   qubits never leave their strips.

This simplification uses the fresh Bell halves in the handoff program.
It does not implement arbitrary loading of a persistent third memory.
For that operation, an additional one-bit teleport would work at the
logical level. Prepare a zero at the destination, measure XX across
the opening, then measure Z on the source. With negative outcomes
encoded as one, the destination frame is $X^{m_Z} Z^{m_{XX}}$.
The additional port and its measurements have not been simulated here.

## How unequal strips meet

A panel is $P=2d+2=16$ doubled lattice columns. Each step moves one
column. From the common reset the W5 home panel is 6 on the eight-panel
factory and D5 is 5 on the nine-panel computer. To arrive at panel 0
at the same time, count forward pitches $k$ satisfying

$$
k+6\equiv 0\pmod 8,\qquad k+5\equiv 0\pmod 9.
$$

The solution is $k=58\pmod{72}$. Memory keeps walking and accumulating
noise until this cut. For general lengths the home offsets must agree
modulo the gcd of the lengths. Otherwise the compiler would need to
choose a different destination or change the relative phase. The
[rendezvous calculation](../php/walk_lake_aperture.py) explicitly rejects
an incompatible pair.

For the **328-round comparison at distance seven**, start from the aligned cut and move all
four lanes east for 16 rounds and west for 16. Repeat ten times, then go
east another eight rounds. Keep extracting, keeping the vertical half-step
alternating and the joint open at every reversal. The origin visits
columns 0 through 16. The 29 diagonal cross-strip links have smaller
endpoint x coordinates 1 through 29. Both endpoints always fit inside
columns 0 through 31. After round 328 split and keep the ordinary
328-round guard, moving east. A single global direction bit can describe
the itinerary. Implementing that bit and scheduling its distribution
remain hardware work.

The [westbound template](../php/walk_lake_shuttle.py) rotates the
opposite-vertical eastbound gate pattern by 180 degrees. Layer order
stays fixed. The logical sign taps are evaluated on the original top
and left representatives. Matching all lanes' directions keeps the
local joints aligned and prevents a following patch from running into
a reversing one. This uses no parking, though the processor gives up
320 columns of forward progress. A later request must use signed
displacement for its lap counters and rendezvous, while the decoder
timers continue to count elapsed rounds. The prototype handles one
accepted delivery, including retries before that delivery.

## Separating the quantum merge from classical processing

**The forward-only pass is the simpler candidate.** The quantum joint
lasts one pitch $P=2d+2$. At $d=7$ this is 16 rounds. The choice matches
the aperture and gives a tested circuit. It makes no claim about the
minimum number of rounds. During the following 328 rounds the patches
continue forward with separate, noisy memory circuits. The decoder
keeps the pair identity, measurement sign and delayed links until their
respective deadlines. No additional joint checks are fabricated.
The prototype finishes the other disjoint local joints first. The
reversing walk above is a comparison that preserves the old calendar.

Let $J$ be the first joined round and $S=J+P$ the first separate round.
The [live decoder](../php/walk_lake_overlap.py) has two different uses
of connectivity. With delay $\Delta$ and timer $T$ the condensing seam
is open for $[J+2\Delta,S+\Delta)$. An empty interval leaves a boundary
on that plane. Its label changes from the old to the new value at
$S+\Delta$. The transverse links exist for $[J+\Delta,S+\Delta+T)$.
They let charges on opposite patches cancel after the quantum split.

| Level | Condensing seam, relative to $J$ | Last transverse link expires at |
|---|---|---|
| Fine | [0, 16) | $S+7$ |
| L1 | [14, 23) | $S+19$ |
| L2 | empty | $S+55$ |
| L3 | empty | $S+163$ |

The receiver at delay 163 is a wall lookup with no stored dynamics.
All decoder times refer to comparisons, including on quiet rounds.
The [fine-plane cache regression](../tests/test_walk_lake_chart.py)
checks that a pair can cross just after the split and cannot use the
expired link after a quiet gap. Chart retirement and meter consumption
remain at $S+328$. The two halves need a classical path until the
delayed interactions end, even outside the fixed quantum opening.

### What the local proof needs

At L1 closure only, the [forward decoder](walking-lake-seam-time.md)
checks the age of a charge already on the XX seam. It applies the old
label for ages at least $P-9$, otherwise the new label. This lets the
early charges resolve without allowing any extra traffic across the
seam. It costs no additional ticks. At distance 11 or above no stored
age qualifies.

The [short-contact audit](walking-lake-short.md) derives a bound on
*any arrival* at the first skipped level under the existing erosion
assumptions. It documents the earlier two-fault errors at distances
seven and nine and a paired test in which a skipped seam changes the
sign at distance 25. The [three-pitch sweeps](walking-lake-seam-time.md#three-pitch-pair-sweeps)
test the revised decoder on faults before, during and after the joint.

The offline calendar check forbids a delayed split from overtaking a
join on **any** stored plane. The online channel evaluates the interval
predicates directly. An empty interval on a high plane does not by
itself invalidate the [switching-boundary argument](walking-lake-threshold.md#a-switching-boundary).

In that argument a group of spacetime diameter $s$ clears on a prefix
of the hierarchy with cumulative time at most $As$. The enlarged time
window, delays, grace periods and local switch neighborhood used to
establish this bound are all at most $Cs$ for a fixed $C$. Choose
$\epsilon$ small enough that for $s\le\epsilon d$ the whole enlarged
window is shorter than $P$. This keeps the two physical switches
separate for the local argument. In particular, near the split the
needed planes satisfy $S-J>\Delta+w$ for the enlarged source width $w$.
Their joined geometry is present before the first relevant arrival.
The same choice leaves the [adaptive clearance margin](walking-lake-adaptive.md)
$H-B$ intact because the post-split guard $H$ is unchanged.

An isolated good group sends no charge above its clearance level.
Higher levels send no motion information downward. On a fixed
transcript the deletion argument therefore never needs the highest
planes to open the seam for this group. This is a proposed extension
of the existing local argument. It relies on the same erosion and
sign hypotheses, a hold proportional to distance, and the full
transverse grace. It gives no finite-distance guarantee. The offline
validator, switched RTL and existing threshold theorem are unchanged.

## Evidence and limits

The [forward](../tests/test_walk_lake_flyby.py) and
[reversing](../tests/test_walk_lake_shuttle.py) Stim tests check the
two signed Bell observables independently at distances 3, 5 and 7.
The shortest graphlike error has length $d$ in each test. In the
reversing test the smaller distances use shorter repeated traversals.
At seven it uses the full 328 rounds. Separate checks cover the signed
stabilizer maps for westbound memory and both orientations of a joint,
and physical gate placement for all simultaneous rectangles at the port.

The [decoder sweep](../tests/test_walk_lake_flyby_decoder.py) starts
from a clean pair and injects every single gate, idle, reset and report
Pauli variant in the joint. At each of three drift phases it checks
111,700 cases for the forward joint and 2,290,396 for the reversing
joint. Both signed correlations decoded correctly with zero receiver
rejections. This excludes faults before and after the joint and
combinations of faults.

A [split experiment](../tests/test_walk_lake_flyby_decoder.py) flips
the middle bridge Z report at distance seven. It produces one detection
on each half at $S$. Fine cancels them at $S+1$. Removing every plane's
post-split grace gives the wrong ZZ sign in all three drift phases,
with a rejection in two. At distance 35 a diagonal string of 15 faults
in the last layer needs L2. Again all three phases succeed with grace
and give the wrong ZZ sign without it.

There is also a finite-size failure. At distance 17 a related 13-fault
string gives the wrong ZZ sign in two phases. Matching the drift phase
at the split gives identical results for 36 and 328 joined rounds.
These tests isolate the final extraction and subsequent decoder work.
The long case uses an unrestricted rectangle for the comparison. They
do not compare exposure to noise earlier in the two joints.

The [noisy Python experiment](../php/walk_lake_flyby.py) loads the
gallery's 18-byte handoff, with $p=3\times10^{-5}$ and idle rate $p/10$.
Seed 7 adds a deliberate Z strike to the first raw T seed. Both
schedules released with zero residual frame on both seeds. These
are example runs, insufficient to estimate a failure probability.

| Schedule | Seed | Factory checks | Alignment wait | XX interval | Total ticks |
|---|---:|---|---:|---|---:|
| Reversing | 4 | 0 | 792 | [201376, 201704) | 249073 |
| Reversing | 7 | 3, 0 | 184 | [421408, 421736) | 449777 |
| Forward | 4 | 0 | 136 | [201376, 201392) | 248737 |
| Forward | 7 | 3, 0 | 680 | [422560, 422576) | 450561 |

The [paired program test](walking-lake-seam-time.md#from-the-reset-faults-to-the-program-output)
adds the two seam reset faults to each forward run and checks the
released frame with both decoder rules.

The waits start after the preceding operations in each schedule.
The live Python decoder uses patch coordinates. Physical comparisons
are still adjacent across the joint. During the guard, decoder links
may extend beyond the opening as the strips continue walking. This
work does not route those classical links, implement bidirectional
decoder bank transfers in RTL, or model faults in the direction control.

With the walking dependencies installed, run

```sh
python -m php.walk_lake_flyby
python -m unittest tests.test_walk_lake_turnout_connectivity tests.test_walk_lake_flyby tests.test_walk_lake_shuttle tests.test_walk_lake_flyby_decoder
```
