# A walking surface-code ring

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

See [the two-tape extension](walking-machine.md) for simultaneous moving surgeries and live decoding registers.

A single input bit selects a pair of neighbors for a logical **ZZ measurement**.
Every patch keeps walking during the measurement. The gate station only has
to start the merge. The instruction for the joined patch travels with the
seam until it reaches a fixed exit.

This prototype combines the clocked tape of
[Pattison, Haah and Preskill, Construction 4.3](https://arxiv.org/pdf/2611.23919#page=40)
with the stepping circuit of
[McEwen, Bacon and Gidney, §5](https://arxiv.org/pdf/2302.02192#page=28).
[Appendix C](https://arxiv.org/pdf/2302.02192#page=48) gives their parallel
register shift. The periodic strip, co-moving surgery station, control
circuit and decoder experiment here are a proposed combination. The
[reference walking code](https://github.com/Strilanc/midout/tree/941a0ca5b9fd2c0a122eef2a8f41d0d3188ed265/src/midout/walking)
informs the gate geometry. Our compiler derives the measurement parities
from the gates.

See the [in-line decoder and moving S gate](walking-inline.md) for the
subsequent live-record experiment.

## Run or rebuild

To simulate the historical circuit, use Python 3.12 and the
optional packages in [requirements-walk.txt](../requirements-walk.txt).

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-walk.txt
.venv/bin/python -m php.walk run -d 5 --command FLY --shots 10000 \
    --stim build/moving-zz.stim --trace build/moving-zz.json
.venv/bin/python -m php.walk run -d 3 --slots 6 --laps 2 --arrival 8 --basis X
.venv/bin/python -m unittest discover
```

The CLI supports an odd distance of at least 3, at least 3 slots, and
one command per experiment. `--arrival k` schedules the gate after k
slot advances. A lap includes every slot. `--p` sets the per-operation
error probability, default 0.001, and `--shots 0` skips batch sampling.
The trace contains one separately sampled shot, its raw bits, physical
coordinates, record parities, matching graph, faults and chosen edges.
The CLI uses zero-based indices and numbers detectors and measurements across the chip.

## How one command reaches a moving pair

1. A bit enters the chip at (22, 0) in round 1. Delays along the rows make all 27 entrance contacts fire in round 13.
2. Five fresh |+⟩ data qubits at x = 23 bridge the two patches into a 5 × 11 rectangle. Both the rectangle and the spectator patches move.
3. The parity of the six Z readouts along the first seam and the incoming Pauli frame give the raw logical ZZ sign. The bridge exits at x = 28 in round 17. Its five X readouts enter the outgoing frame.
4. Delaying the command to arrival 2, in round 25, couples D and A on the same hardware. This pair started across the coordinate seam.
5. With |+⟩ inputs the ideal merger projects |++⟩ onto one of two Bell sectors. The two final frame-adjusted X signs agree in either sector. The X experiment protects the XX correlation. The complementary X-input, Z-readout experiment in [test_walk_head.py](../tests/test_walk_head.py) checks the measured ZZ sign against the final pair.

In hardware coordinates x = 0 and x = 47 are adjacent. Propagating a measurement product backward through the CNOTs identifies which Pauli errors can affect its parity.

### How much time does the gate cost?

For the four-slot distance-5 Z experiment, including preparation and
destructive readout, the compiler gives these whole-device counts.

| Program | Advancing rounds | Stationary rounds | Physical layers | Detectors | Checked signs |
|---|---:|---:|---:|---:|---:|
| Walk only (`I`) | 48 | 0 | 290 | 4,608 | 4 |
| Stop for ZZ (`ZZ`) | 48 | 5 | 320 | 5,112 | 5 |
| Moving ZZ (`FLY`) | 48 | 0 | 290 | 4,632 | 5 |

**The moving measurement still takes five rounds.** It fits inside the
48-round lap. The station entrance and exit are separated in space.
The bridge and extended checks cost hardware and gates. Results are
decoded after the shot. These counts exclude decoder latency.

## Construct a round

[walk_circuit.py](../php/walk_circuit.py) uses integer coordinates in units
of half a data spacing. Populate sites where x and y have the same parity.
The four neighbors are at (±1, ±1). For distance d and N slots the strip
has circumference N(2d + 2), height 2d + 2 and 2N(d + 1)² sites. Only x
wraps. The hardware assumption is a cylinder or an equivalent layout with
these local edges. A physical floorplan with bends remains to be designed.

A square begins with data at odd coordinates from 1 to 2d − 1. X checks
meet the left and right edges. Z checks meet the top and bottom edges.
The top row represents logical X, the left column logical Z.
Even and odd steps alternate (1, 1) and (1, −1).

| Layer | Action on one isolated walking square |
|---|---|
| Reset | Prepare d² + d − 1 sites in X or Z, including the leading edges |
| CX 1–3 | Perform d(d − 1) disjoint CNOTs in each layer |
| CX 4 | Perform d² CNOTs, completing the exchange of roles |
| Measure | Read d² + d − 1 sites, including the retiring edges |

The disjoint CNOT matchings are in `_couplings`. At the output, the
surviving d² data sites have shifted by a diagonal step. The intervening
quantum state is entangled. Dots and squares identify circuit roles,
not paths of individual unknown qubits. Two rounds advance one data
spacing. We reserve an extra column between patches, so the next slot
arrives after **2d + 2** rounds. The dense shift in MBG costs 2d.

[walk_ring.py](../php/walk_ring.py) interleaves all components, translates
their sites modulo the circumference and reindexes record references.
The compiler rejects double use within a layer, including a reset that
would overwrite another patch's idle data.

## Implement the moving head

[walk_head.py](../php/walk_head.py) constructs a width-(2d + 1) patch.
At entry it prepares the extra column in X, extends the facing X checks,
and starts d + 1 new Z checks. Their product cancels the bridge factors
and leaves a Z column on each neighboring patch. Multiplying by the old
left patch's Z checks changes its right-column representative to our
left-column convention. Include both incoming transport frames.

The new Z checks have intrinsically random individual outcomes. Comparing
them to fictitious zero values would create false events. The first round
establishes their signs. Subsequent rounds compare the transported signs.
At the split, each extended X check factors into the check on its original
patch and X measurements on the departing column. Joint XX also contains
the top bridge qubit. Its measurement updates the frame assigned to the
left output. Both vertical Z representatives continue through the rectangle.

[walk_control.py](../php/walk_control.py) implements the fixed repeating
drive for `I` and `FLY`. Every label stores gate choices for two diagonal
phases, a five-column position or an inactive symbol, and an activation bit.
It is passed to a neighbor each round. Comparing ordinary and joined masks
leaves differences only within two columns of the bridge center. A fixed
entrance activates the appropriate labels. Exit contacts d − 1 steps
downstream release them after the last merged round.

The local fanout network has one pin, diagonal or on-site hops and
2d² + 13d + 5 one-bit registers including the pin. Row y takes y hops
down a zigzag spine, 2d − y delay hops, then two hops to the contacts.
All receive the bit after one slot pitch. Arrival 0 needs the pulse before
preparation. The CLI compares the locally driven gates with the
compiled circuit, layer by layer. The stopped baseline uses a scheduled pause.

## Decode the shot

A detector compares two ways of
obtaining a stabilizer sign. A walking detector can involve several bits
on different sites. At a given round boundary it computes

```text
D = parity(previous expansion records) ⊕ parity(current contraction records)
```

The compiler conjugates CSS Paulis through each layer and eliminates the
propagated reset operators over GF(2) to find the relevant records.
Only deterministic comparisons become detectors. A detector event is
an odd parity.

[walk_decode.py](../php/walk_decode.py) gives every reset and measurement a
basis-flip probability p. Each CNOT has probability p of a uniformly chosen
nonidentity two-qubit Pauli. Idle sites and classical processing are ideal.
Stim decomposes the resulting detector error model into graphlike components.
Each edge carries endpoints, log odds and a mask of affected logical signs.
A one-ended edge goes to a boundary. Standard matching treats decomposed
components independently, losing some correlation information.

The decoder sees the event set. It chooses paths of minimum total weight
with those odd endpoints, then XORs their logical masks into the raw
logical results. The simulator separately knows the injected errors to
score that prediction. There are no physical recovery pulses in this model.
The Python implementation uses PyMatching. A noiseless reference bit can itself be random.

### Make matching fail

Start with distance 5, |0⟩ input and a moving ZZ measurement.
Each round, insert X after the Z reset at (22 + k, 2 + (k mod 2)) for
k = 0,…,4. Consider prefixes of this chain.

| Faulty rounds | Events | Decoder behavior |
|---|---:|---|
| 1 or 2 | 1 | Matches back to the start and restores ZZ |
| 3 or 4 | 1 | Matches toward the split and leaves ZZ wrong |
| 5 | 0 | Both endpoints terminate at time boundaries. ZZ is reversed |

The two individual Z results survive. This illustrates why the moving
rectangle needs temporal extent. In the d = 5 regression, shortening the
merge to k = 1,…,5 rounds gives shortest graphlike error weight k in both
the moving and stopped designs.

## Evidence and scope

The tests check signed stabilizer and logical flows through individual
steps and the surgery channel without relying on a particular input.
They check the ZZ truth table, two complementary Bell correlations,
physical locality, record determinism, a wrapped pair and controller timing. The distance-3, 5 and 7
experiments found shortest graphlike errors of weights 3, 5 and 7 under
this model. These finite checks leave general circuit distance, a threshold
and long computations open.

The ring prototype covers walking memory and one programmable ZZ measurement.
Classical logic is reliable and synchronized, with initialized gate labels.
Decoding in this prototype uses the whole shot and unrestricted classical processing. Supporting
adaptive repeated surgery would require composing the detector and frame
histories across instructions, providing the required classical latency,
and extending the operation set for a universal processor.
