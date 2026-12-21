# Testing local sign consistency across surgery and lap boundaries

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Results](walk-port-rank.json) · [Binary elimination](../php/walk_port_rank.py) · [Port tests](../tests/test_walk_port_rank.py) · [Sufficient condition](walking-local-lift.md) · [Factory](walking-fault-tolerance.md)

The test uses the **inclusive diagonal T preparation** and the original gates after reset. At distance seven the new circuit passed a local rank test on all 11 distinct templates and all 13 legal adjacent pairs on the path to an output, including both S choices, both final dock choices and the PARK scoring closure. The only remaining nonzero local signatures after removing two exact redundancies act like errors of one raw input.

This finite result is about sufficiently small windows of **detector support**. It is a more stringent test than trying individual faults inside a window because it checks their entire binary span. A separate [scaling argument](walking-cleaning.md) uses physical fault locations and a radius growing linearly with d.

## Construction

Generate each [physical slab](../php/walk_faults.py) with nonzero gate and idle rates, using [the replacement T preparation](../php/walk_tip_audit.py) for T+Y. Extract Stim detector error mechanisms with decomposition disabled. Keep all detectors and packet bits of each mechanism together. Duplicates need only appear once in a span. Different mechanisms at one location may be combined in the test. This can only enlarge the possible silent space. A raw seed input error can be added directly in its allowed two-bit subspace.

Use comparison index and the floors of the two lab coordinates divided by two. The lab column wraps. Detector position is the comparison's label in the circuit plan, including the stationary source's assigned readout position. Use 2h bins on each axis, starting every h bins. A set fitting in h+1 consecutive bins per axis fits in at least one window. For a nonempty column, intersect the lists of windows containing each of its hits. It participates **only** in those windows. A combination can be arbitrarily large but the union of its constituent detector patterns must fit. A cancellation of two faraway hits does not put either column in a smaller window. Check detector-free labels separately by the [physical tip audit](walking-tip-audit.md).

In each window eliminate the detector rows of (H,L) over the binary field, retaining a basis of the residual label space. At an interface the outgoing probe of the old lap and incoming probe of the new one denote the same detector, so identify their indices. Relabel the old packet by [forward](../php/walk_dual.py) into the new packet, then combine the **full bases** of both windows, including their own silent rows, and eliminate again. An internal detector of the old lap has a negative index in this join. Both the window starting at −h and the one starting at zero can see the shared port. Windows this short meet at most one port. No missing future hit is set to zero.

Each legal time neighborhood appears in one of these templates or joins. At a T input the permitted two-bit error maps to whatever rotation number this is. The transfer is checked on unit packet bits for every legal join in the [tests](../tests/test_walk_port_rank.py). The exact [error map](walking-fault-tolerance.md#which-mistakes-matter) explains the only reductions made.

* An X mask leaving the very first NARROW can be absorbed in the initial X eigenstates. The same mask after a later route cannot in general be absorbed.
* On an installed S, flipping both its parity and the Z byproduct on the recipient cancels exactly. The redundant word is 1536 in S and 1280 in S+NARROW, since the latter routes old D4 to D3. This reduction is disabled for discard.
* At the beginning of T+Y the span of 512 and 1024 is precisely the error space of one input. We record the actual spatial extent of these exceptions. The test allows them only in windows starting at −h, 0 or h of this template. Distant occurrences in that time range would be important even with a zero violation count.

## What was checked

| d | h | Distinct mechanism lines summed over templates | Nonempty columns in ≥1 window | Template windows | Joined windows | Initial X / S redundancies | Input windows | Unexplained windows |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 5 | 1 | 1,405,028 | 925,428 | 135,904 | 4,863 | 120 / 48 | 103 | 0 |
| 7 | 2 | 4,076,178 | 4,076,175 | 53,002 | 2,792 | 100 / 40 | 80 | 0 |

Window counts include only nonempty spans. Template and joined windows overlap extensively. Each nonempty column at d = 7 occurs in the cover. The three other signatures have no detectors and labels 512, 1024, 1536. The farthest exceptional input window has minimum spatial distance four bins from the seed at both distances. At d = 7 all such windows start at −2 or 0, hence finish by comparison 3. These distances refer to detector windows. Locating the producing fault itself requires the circuit light cone. The small d = 5 cover misses many wider columns. At that distance increasing to h = 2 already allows whole logical strings in some windows, including 907 nontrivial windows inside NARROW. There is no claim of clean arbitrary four-bin windows at d = 5.

This is exhaustive within each indicated window, across both check sectors and including mixed Y mechanisms. It does **not** say that arbitrary unions of neighboring windows are safe, that the old projected decoder finds the right lift, or that a distance-seven attempt has low infidelity. The last PARK comparison is ideal and no REJECT continuation is needed to score accepted outputs.

## Independent route diagnostic

The [edge audit](../php/walk_signed_distance.py) answers a different question on the graph the existing filter sees. At d = 5, 7, 9 each of NARROW, S+NARROW and DUMP+NARROW has [open signed edge distance d](walk-signed-distance.json), including both ports. These are decomposed graph edges. The count cannot be used as a physical gate distance or as the distance of a concatenation of slabs.

The code first finds a potential whose difference gives every interior edge label, checking every cycle. Gauge away that potential. A nonzero silent chain then needs a path between two different boundary labels. Conversely such a path including its two boundary edges is silent and nonzero. Grow a breadth-first search simultaneously from all boundary vertices with initial cost one. A collision of different colors gives a candidate. Any shortest path of different endpoint colors contains such a collision, with total cost at most the path length, so the minimum is exact.

For the [three-reset witness](walking-atlas-obstruction.md) the optional tight pre-pass at t = 2 solves on the original graph in the bounding box of the two hits. All nine examples give the correct label zero, with no ambiguous local generator. A larger local solve at a small distance need not have a unique answer. This is why the kernel check matters.

~~~sh
python -m php.walk_port_rank > docs/walk-port-rank.json
python -m php.walk_port_rank --distances 5 --stride 2 > build/wide-control.json
python -m php.walk_signed_distance > docs/walk-signed-distance.json
python -m unittest tests.test_walk_port_rank tests.test_walk_local_lift
~~~
