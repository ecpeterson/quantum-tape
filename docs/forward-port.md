# A forward-only Bell port between unequal rings

The factory and computer share **two panels of facing edge**. The only
quantum operation across that edge is a joint XX measurement on two
fresh patches, W5 and D5. The Bell protocol transfers the state from F0
to D5 up to a Pauli frame. W5 and D5 stay on their own tapes throughout.

Both modules advance on every acquired round, including while waiting
for the port. The [parked layout](walking-lake-strips.md) paused individual
strips for alignment. The [switched loops](walking-lake-turnout.md) required
a choice of exit neighbors. At distance seven the [coupler audit](walking-lake-aperture.md#what-the-switch-costs)
counts 28 distinct cross-module links, no exit links and peak degree four
in the walking grid. It excludes the dedicated preparation and readout
stations. There are no reversing rounds.

## Addresses and instructions

Each lane retains seven logical slot addresses. These are the physical
home panels at reset, in increasing order of slot number.

| Lane | Panels per lap | Homes of slots 0 through 6 |
|---|---:|---|
| F, factory | 8 | 0, 1, 2, 3, 4, 5, 6 |
| W, factory work | 8 | 0, 1, 2, 3, 4, 6, 7 |
| D, computer | 9 | 0, 1, 2, 3, 4, 5, 6 |
| V, computer work | 9 | 0, 1, 2, 3, 4, 5, 6 |

This placement keeps W5, W6 and W0 consecutive through the factory
wrap. Extra space adds no program wires. The [serial program](walking-lake-program.md)
still addresses D0 through D4. A successful factory check admits the
existing internal PORT operation. After a failed check the controller
can retry and compute the next meeting from the new time. The host sends
neither a crossing time nor a direction bit.

A pitch is $P=2d+2$ rounds, one panel at one doubled lattice column per
round. After $k$ complete pitches each home advances by $k$ modulo its
lane length. W5 and D5 must both enter panel zero, so
$k+6=0\pmod 8$ and $k+5=0\pmod 9$. Thus the first joined round $J$
is the next cut at $58P\pmod{72P}$, including the current cut if
aligned. The RTL fixes these lengths and reset phases. For other lengths
the [alignment calculation](../php/walk_lake_aperture.py) requires
compatible offsets modulo their greatest common divisor.

## What happens during PORT

The [layer sequencer](../rtl/walk_lake_layers.sv) splits one ROM row
into two issues. Each keeps its own meter columns, so folding the first
result leaves the second measurement outstanding. Let $H=328$ rounds.

1. Prepare W5 and D5 in Z+, W6 and W0 in X+. Measure ZZ on W6,W0
   alongside any companion data joins, using the usual $H$ joined
   rounds and $H$ separate rounds.
2. Keep extracting memory checks on both modules until $J$. This costs
   fewer than $72P$ rounds. A held classical handshake advances neither
   the clock of the simulated walk nor the gates. Waiting for alignment
   does advance the walk and incurs noise.
3. Measure XX on W5,D5 alone for $[J,S)$ with $S=J+P$. The moving edge
   sweeps across panels 0 and 1. At $S$ the patches resume independent
   memory circuits. After another $H$ rounds consume the corrected sign.
4. Resume the [Bell schedule](../php/walk_ring_port.py). Measure XX on
   F0,W0 and ZZ on W5,W6. Read F0,W0 in Z and W6,W5 in X. The signed
   results determine the frame of D5.

At $d=7$ the two laps take 128 and 144 rounds. With the default [fast schedule](walking-lake-program-timing.md), the reference handoff reaches the port at round 140,320, splits at 140,336 and settles at 140,664. In the original gallery example, if the
local joins finish their guard at 201,240, both modules walk another
136 rounds, join at 201,376, split at 201,392 and settle at 201,720.

## Which connections persist

The [protected gate controller](../rtl/walk_lake_flyby.sv) checks the
physical positions and seam timing independently of the
[sequencer](../rtl/walk_lake_system.sv). Only the isolated, aligned
W5,D5 contact can open the cross-module quantum links.

The [spatial decoder](../rtl/walk_lake_spatial.sv) moves both sectors'
state one panel per pitch. Queued detectors keep their timestamps until
dispatch. The pair stays assigned to a common decoder through $S+H$,
even when the two banks are far apart in the laboratory. This requires
a **variable classical path** between banks. Its routing cost and delay
are not modeled by the quantum coupler count.

The [decoder lane](../rtl/walk_lake_lane.sv) uses two calendars. For
delay $\Delta$ and timer $T$, the condensing seam exists over
$[J+2\Delta,S+\Delta)$ and the transverse links over
$[J+\Delta,S+\Delta+T)$. The first interval can be empty. At $d=7$
the levels see the following times.

| Level | Condensing seam, relative to $J$ | Transverse links expire |
|---|---|---|
| Fine | [0, 16) | $S+7$ |
| L1 | [14, 23) | $S+19$ |
| L2 | empty | $S+55$ |
| L3 | empty | $S+163$ |

At $S+7$, an L1 charge already on the seam with pre-motion age at least
$P-9$ uses the old boundary sign, toggling the XX meter. Same-tick
arrivals use the new sign. The [age rule](walking-lake-seam-time.md)
changes no links and cannot fire at $d\ge11$.

## Checks and limits

The RTL configuration is `WALK_LAKE_FLYBY`. Separate tests cover
[all 32 companion encodings and alignment waits](../tests/test_walk_lake_flyby_control.py),
[gate layers and pin addresses](../tests/test_walk_lake_flyby_physical.py)
and [moving decoder banks](../tests/test_walk_lake_flyby_spatial.py).
The [three-pitch two-fault study](walking-lake-seam-time.md) found no
wrong accepted signs after the change at $d=7,9$. Four projected ZZ
cases still reject at seven. These are receiver rejections, distinct
from retrying an unsuccessful factory check. The [short-contact argument](walking-lake-short.md)
is conditional. The implementation has a fixed hierarchy and guard,
and this port only covers the fresh Bell pair used by the factory.
