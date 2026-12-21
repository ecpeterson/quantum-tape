# One adaptive bit at the Y dock

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[35-lap RTL and recordings](walking-early-rtl.md) · [35-lap trials](walk-early-y-noise.json) · [50-lap reference](walking-route.md) · [Link experiment](../php/walk_broadcast.py) · [Tests](../tests/test_walk_broadcast.py)

In the resident factory the first route is fixed. Every T is followed by the consumption of a Y patch. The next route runs concurrently with the first fourteen consumptions. **Only the presence of the dock ZZ seam depends on the T result.** The fifteenth consumption has no route alongside it. CHECK introduces a separate release decision.

This lets us do two things at once. Make the Y state unconditionally during the T lap, and distribute one late bit to a small part of the machine.

## What PHP protects

In [Pattison, Haah and Preskill, Fig. 2](https://arxiv.org/pdf/2611.23919#page=15) the host encodes a stream of instructions using a classical block code. The interface immediately encodes each received physical bit into their computation code. That freezes even an incorrect bit. A protected computation decodes the outer block, recovering the instructions while keeping them encoded. Framing has its own metronome. Replies cross the boundary in the reverse order. See [our two-code example](encoded_interfaces.md). Their [faster variant](https://arxiv.org/pdf/2611.23919#page=24) assumes perfect classical logic and noiseless instantaneous broadcast.

Our [noise model](walking-route.md) assumes reliable classical processing and communication with a finite delay. For noisy pins and reliable internal logic we can still use a classical program code at the boundary. In resident mode a repeated start in a known time slot suffices. Keep the existing pin count, protect the mode and framing as well as the contents, and encode done, accept and both frame bits before serialization. For a general streamed program, decode ahead of execution and buffer whole verified instruction blocks. An unframed stream needs synchronization too.

An **internal** fault is a separate problem. In the [current controller](../rtl/walk_factory.sv) the two legal shared words are `011111` (S) and `011101` (discard). One bit flip at the root can faithfully command a wrong logical operation. A fault farther down can produce inconsistent gates and measurement interpretation. Correct local stabilizers need not flag a consistently wrong logical gate. Even a perfect surface-code memory for the program would leave this problem if we decoded to a single vulnerable latch upstream of fanout.

## The lap we can remove

All offsets count comparisons from the start of T, with round zero first. At distance 7 the pitch is 16 and a lap is 112. The [50-lap hardware replay](walking-route.md) and the new [35-lap Python experiment](../php/walk_route_noise.py) use the same seven-window route. Each job still has an initial startup outside the quoted resident laps.

| Event | Existing | Early Y |
|---|---:|---:|
| T growth, then ZZ and X retirement | 0–7, 8–14 | 0–7, 8–14 |
| Incoming route frame committed under the existing frame convention | 49 | 49 |
| Latest bound for a correction to the T decision | 92 | 92 |
| Capture, apply incoming frame, issue | 160, 161, 162 | 93, 94, 95 |
| Y slot reserved | 208–223 | 96–111 |
| First physical Y operation | 215, layer 1 | 103, layer 1 |
| S or discard begins | 224 | 112 |
| Full T packet closes after seven successor comparisons | 119 | 119 |

There are 193 intervening walking rounds between retirement and the original reservation, and 81 in the new schedule. These rounds generate syndrome and incur faults. The Y source has 43 idle elementary layers at the front of its reserved pitch. In either schedule the stationary source must clear the passing data and end aligned with slot 5.

The decision is `J = incoming X4 XOR raw a XOR correction[a]`. The transport X4 in the **outgoing** T packet is for the next frame. The Y eigenvalue sign is needed only to compute a later Z byproduct on S. Discard also reads Y out in X. A heralded source with possible failure would change this dependency.

* [Decision support](../php/walk_hierarchy_decision.py) for the actual T+Y sheet ends at row 14 for ambiguous inputs, 11 for direct base terms and 9 for signed edges. At one hierarchy update per comparison, the [clearing bound](../php/walk_hierarchy.py) gives last possible changes at 60, 76, 92, 68, 84, repeated three times. These bounds concern this rule's answer. They do not guarantee the answer is correct.
* [The live decoder](../php/walk_hierarchy_factory.py) consumes through row 92 with no successor installed. The [sampler](../php/walk_noisy.py) uses that correction, the measured parity and incoming X4 to choose S or discard **before sampling the successor**. The decoder installs that geometry at 95. It continues on the same grids and packet banks, with no drain. It checks the early sign against the final correction on every shot. The [blind replay](../php/walk_blind.py) independently chooses the successor before inspecting its measurements.
* The previous [chart alignment](../php/walk_atlas_align.py) only oriented the Y sign after WAIT+Y. Applying the same rule to T+Y fixes all 44 reversed comparable dock edges going into S, both standalone and alongside NARROW. The same orientation works for discard. This tests consistency across the cut, with no guarantee of selecting the correct physical error.

The unchanged six-bit tree needs 56 hops and six serial bits. A one-lap action would require dispatch at +50 and a final correction by the end of +47. The early tap alone cannot meet that deadline. A local seam command changes this budget.

## What ran

Each batch has 96 attempts at distance 7, occupied-idle probability p/10 per layer and independent T seed Z probability 0.001. The two schedules have different noisy circuits. Identical seeds do not give paired physical histories.

| Gate p | Resident laps | Attempts with any wrong S choice | Wrong choices out of 1,440 | Accepted | Unit fidelity among accepted |
|---:|---:|---:|---:|---:|---:|
| 0.0001 | 50 | 1 | 8 | 92 | 92/92 |
| 0.0001 | 35 | 2 | 9 | 92 | 92/92 |
| 0.001 | 50 | 84 | 493 | 5 | 1/5 |
| 0.001 | 35 | 77 | 362 | 16 | 8/16 |

All **2,880** early choices agreed with the later packet. Each batch's first shot also replayed from packed reports alone. The high-noise 35-lap batch had four orthogonal and four intermediate-fidelity accepted outputs. These small batches test the schedule and expose errors. They cannot establish a threshold or a reliable improvement in fidelity. The later [RTL experiment](walking-early-rtl.md) used two separate single-shot captures. The separate link calculation below is outside these quantum-noise trials.

## A protected local broadcast

For this resident job, put the deterministic lap and round schedule at the stations. Select only the seam using J. Retain the same decision for meter, decoder and frame selection. CHECK and the release path still need separate protection. One option is a fixed handoff of D0 into isolated storage with a protected valid bit and frame. The receiver must never use a rejected output. Today ACCEPT and REJECT still differ physically.

[The audit](../php/walk_broadcast.py) differences reset, directed CX and measurement layers for S versus discard, including both ends of every changed CX. The first seven rounds differ at 32 sites each. Their union has 80 of 1,792 lab sites, identical with and without the concurrent route. Pruning the existing tree rooted at (80, 0) gives 98 nodes, 97 links and depth 15. The root is itself a tap. Its two child links serve 60 and 19 more taps. These counts cover physical gate selection only. They exclude the parity reduction **into** the root and distribution to classical consumers.

With a correct J at the root at +95, ideal relays reach the last gate site at +110. For a noisy channel, use this fixed pipeline.

1. Launch five groups of five equal bits on each outgoing link, six ticks between group starts. A directed hop takes one tick.
2. At every fifth hop, vote within the group in one tick, then send five copies of that vote. Keep receiving while sending the preceding group. Never mix groups in transit.
3. At each tap, vote within each arriving group, then take a local majority of the five votes. No single final voter feeds a whole seam.

The last group launches at tick 24. Its inner decisions at depths 5, 10 and 15 are ready at 34, 44 and 54. The final vote is ready at tick 55. At one tick per round the current wait lap has room, from +162 to +217. At **four classical ticks per comparison** a launch at +95 finishes by +109, before +112. This is a timing budget. It assumes reliable timing, logic and storage, including the source, and that the decoder can deliver J to the root on time. No placement or clock closure has been demonstrated.

Suppose any specified k distinct link uses are jointly faulty with probability at most q to the k. On a fixed root-to-tap path a wrong group requires some segment of at most five hops with errors on at least three distinct symbol paths. Three groups must fail. They use disjoint link-time locations. Thus at least nine bad transmissions are necessary. The [test](../tests/test_walk_broadcast.py) also constructs a nine-flip failure. Fanout correlates different taps, so take a union bound across them. For all 15 choices the probability of any wrong physical tap is at most

\[
15\cdot80\binom53\left[3\binom53(5q)^3\right]^3.
\]

At q = 0.001 this is **6.33 × 10⁻¹³** for the link experiment only. It excludes gate noise, decision errors, stuck links, shared drivers, faulty voters and clock faults.

Five by five is a finite example. For paths of O(d) hops keep five-hop segments, use odd group length k and odd group count b. The same bound per tap becomes

\[
\binom{b}{\lceil b/2\rceil}
\left[O(d)\binom{k}{\lceil k/2\rceil}(5q)^{\lceil k/2\rceil}\right]^{\lceil b/2\rceil}.
\]

For small enough fixed q, choose k proportional to log d with a sufficiently large constant so the bracket is inverse polynomial. Taking b proportional to d/log d gives exponential suppression in d even with polynomially many taps. Pipelining groups with O(k) local majority time gives O(d log d) ticks assuming reliable local resources. The one-lap budget at d = 7 makes no asymptotic promise.

## If classical gates can also fail

The next proof obligation is to keep control protected until its last local use. A candidate is a fault-tolerant classical circuit for the program counter, phase, frame reductions, decision source and distribution, using encoded registers, independently refreshed copies and bounded fanout. The decoder's own storage and logic need protection as well. Never form one noisy unencoded J and then replicate it. A single bad source would defeat every group above.

At the boundary to a physical gate, decode independently over a bounded neighborhood, refresh before the next use and prevent an upset from persisting for a whole surgery. A final local fault must produce only bounded spacetime damage. This needs a circuit model for missing operations, unintended resets, wrong bases, incompatible two-qubit commands and bad reports. A proof must bound the probability of global control failures and show that the remaining faults map to an admissible local noise model for the quantum decoder. A Pauli-only noise run leaves this obligation open.

## Reproduce

Use the [walking dependencies and Y-source archive](walking-route.md) from the existing experiment.

~~~sh
python -m php.walk_broadcast
python -m php.walk_route_noise --early-y > docs/walk-early-y-noise.json
python -m unittest tests.test_walk_broadcast
~~~
