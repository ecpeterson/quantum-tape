# Simulation notes

## §2.1 · Which qubits actually need state?

[Figure 1](https://arxiv.org/pdf/2611.23919#page=10) labels physical sites
on a ring of length 2W. The first layer exchanges sites (0,1), (2,3), …
and the second exchanges (1,2), (3,4), …, (2W−1,0). The even-site
information moves forward by two sites, and the odd-site information
moves backward by two. No gate at a tick boundary needs an odd site.
[`transport`](../php/s2_1_tapes.py) returns both full layers. The ordinary
simulation uses the permutation at their output.

One station here denotes an even site. With station 0 at the control tile
and slots labeled in arrival order,

$$s(i,t)=(t-i)\bmod W,\qquad i(s,t)=(t-s)\bmod W.$$

The Figure 1 example starts at tick 0 before Equation (1). Both control bits
in `Figure1.tick(c,d)` switch **both** flanks. In the routing example,
the C pulse at tick 1 exchanges slots 0 and 10 with their counterparts on
the auxiliary tape. The `two_tapes` experiment in `php/experiments.py` records
the input labels after each step.

```python
from php.s2_1_tapes import Figure1

ring = Figure1(12)
ring.state.h(0)
for t in range(1, 13):
    swapped = ring.tick(t in (1, 3), t in (7, 9))
    if swapped:
        print(t, swapped)
print(ring.state.bloch(0))
```

The later Fig. 12 bank uses moving controls. A bit reaches the entrance and
exit switches at different times. This lets the compiler steer a single
payload without switching the opposite flank at the same instant.

## §3 · Fault paths

A fault path remembers **where** faults occur. The illustrative
[`Family`](../php/s3_faults.py) implements Eqs. (8)–(16) on small sets.

```python
from php.s3_faults import two_faults

bad = two_faults(3)
assert bad.avoided_by({0})
assert not bad.avoided_by({0, 1, 2})
print(bad.weight(.01), bad.compose(bad).weight(.01))
```

Here the bad paths are any two failures in a three-location block.
The weight enumerator gives $3p^2$ for one block and $27p^4$ for two
levels. For independent faults the actual failure probability of a single
majority vote is $3p^2-2p^3$. Multiple bad paths can occur together.
The finite simulation covers selected Pauli channels. The general
superoperator and diamond-norm arguments in the article remain analytic.

## §4 · Change from laboratory to comoving coordinates

[`Tile.from_circuit`](../php/s4_tiles.py) moves remote operands together,
packs disjoint gates into layers and includes an identity termination.
An XCHG is a routing instruction implemented by crossing the incoming
transport wires. A SWAP is an actual gate within a station.

[Construction 4.3](https://arxiv.org/pdf/2611.23919#page=40) puts
the gate layer **before** the two transport layers. This differs by a
clock phase from §2.1. Each call to `tick` applies the same three disjoint
layers on the entire ribbon. A CX in the first layer denotes a single
two-qubit operation, simulated internally as H CZ H. A `PREP` replaces a
lane with a fresh zero. Its internal trajectory draw is discarded.

```python
from php.circuit import Gate
from php.s4_tiles import Tile
from php.state import State

tile = Tile.from_circuit(3, [Gate("H", 0), Gate("CX", 0, 2)])
full = State(tile.sites)
for _ in tile.layers:
    tile.tick(full)
slot = State(3)
tile.follow(slot)
assert slot.probabilities() == {"000": .5, "101": .5}
assert full.bloch(0) == slot.bloch(0)
```

When specifying layers by hand, the comoving input is just before any
incoming XCHG at station zero. A physical input placed directly on row
zero is already on the far side of that crossing. `from_circuit` puts an
identity station first when needed to make the lap boundary straight.
Supply `faults=[(1, 3, "X")]` to a particular `tick` to fault site 3 after
the first transport layer. Indices for layers are 0, 1 and 2. Sites are
flattened in row-major order.

In the [memory experiment](blocks.md) the 161-station recovery circuit has
2 × 161 × 9 = 2,898 physical sites. Only one encoded slot is under test.
Other rows start in zero, the reference stays outside the ribbon, and
the encoder and final decoder run in the comoving frame. The following
two invocations compare the same recovery with 10 and 2,899 simulated
qubits, respectively.

```sh
python3 -m php memory Y4
python3 -m php memory Y4 --physical
```

The [test](../tests/test_tiles.py) checks the nine lane probabilities at
every station and the final Bell fidelity. The [block tests](../tests/test_blocks.py)
separately check the induced logical Pauli on a Bell pair. These tests do
not require the Shor decoder to tolerate internal gate faults.

## §5 · What drives a gate?

[`compile_circuit`](../php/s5_2_operations.py) batches disjoint instructions.
A distant pair is brought together by odd-even sorting and restored
after the layer. Each adjacent SWAP lowers to three CXs, each CX to H
on its target, two CSs, then H on its target. An S uses CS with a reserved
|1⟩ slot. The implementation shares one extra slot for S, X and Z, which
can cost more routing than interspersing many ancillas.

For the [§5.3 stream](https://arxiv.org/pdf/2611.23919#page=53), the
control tile accepts symbol $c(t)$ for slot $i=t\bmod W$ in layer
$\lfloor t/W\rfloor$. The tape is padded to at least 16 stations. These
offsets are a concrete choice of logical delays for Fig. 12.

| Symbol | Operation | Enter | Gate | Return |
| ---: | --- | ---: | ---: | ---: |
| 0 | Idle | — | — | — |
| 1 | H | 2 | 3 | 4 |
| 2 | Measure and reset | 1 | 1 | 1 |
| 3 | CS, first operand | 8 | 10 | 12 |
| | CS, second operand | 9 | 10 | 13 |
| 4 | Optional native T | 5 | 6 | 7 |

All offsets are relative to the **same** issuing tick. The second CS
operand skips a station on entry and takes the extra delay on exit.
The frame decoder supplies the first four symbols. The optional third
bit plane selects T. An optional memory recovery station follows at 14.

```python
from pathlib import Path
from php.circuit import Circuit
from php.s5_2_reference import Figure12
from php.s5_3_processor import run

circuit = Circuit.parse(Path("examples/interference.phpq").read_text())
r = run(circuit, seed=7, trace=True)
print(r.inbound.frame(3))
print([e for e in r.events if e["tick"] == 58])
bank = Figure12(r.program.width, seed=7, extension=True)
assert tuple(bank.run(r.codes)) == r.outbound.expected
```

[`Figure12`](../php/s5_2_reference.py) explicitly advances the memory,
control and auxiliary registers. Idle H inputs become |+⟩. These outputs
are unprepared before recycling. The [optimized driver](../php/s5_3_processor.py)
contracts the auxiliary registers because every unused path starts fresh
and rejoins only when selected. It merges four time-shifted streams in
gate-arrival order. Given a decoded stream it never consults the source
gate or target index to decide what to execute.

On a corrupted stream the T enable takes priority, the first of two
overlapping CS requests keeps its operands, and an accidental CS at the
end of a lap reaches the next slot around the ring. A different earlier
tile may already have acted on that slot. These are simulator conventions
for controls outside the compiler's legal language. The explicit reference
rejects malformed streams. The host still samples its originally planned
readout positions.

The report's `ticks` counts issue symbols and `elapsed` includes the last
active return or memory boundary. Neither includes the common
encoding/decoding latency. `stream_errors` counts differences after output
transmission including dummies. `readout_errors` restricts those differences
to requested positions. An erroneous command or memory fault can change
the quantum result even if the output wires have zero readout errors.

## §6 · Teleportation

See [the grid guide](fast.md) for both scheduling algorithms and the Bell
contraction. The miniature shows the path selected by the address.
The correction circuit shows both directions of entanglement swapping
and both parity bits for each receiver.
The [physical grid](grid-1d.md) steps through every tick. Its 1D viewer
expands the same groups of gates and transport links used in the shot,
including both recovery passes inside each encoded memory visit.

## Scaling

[`State`](../php/state.py) represents the pure state of one trajectory as
a product of sparse amplitude vectors with a deferred diagonal circuit.
For basis bits $x_i$ and $\omega=e^{i\pi/4}$, the remaining phase has form

$$\omega^{\sum_i a_i x_i + 2 \sum_{i<j} b_{ij}x_ix_j}.$$

T increments $a_i$ modulo eight. CS increments $b_{ij}$ modulo four.
These gates commute, so many applications require only updating
integers. A Z measurement substitutes the observed bit in that polynomial.
Applying H to a vertex brings together the factors of that vertex and
its current phase neighbors. Other edges remain deferred. The cost of
this step can be exponential in the size of the interacting factors.

Within each factor the common normalization and global phase are irrelevant.
Four integers represent each coefficient in the basis
$1,\omega,\omega^2,\omega^3$. Use $\omega^4=-1$ to reduce products.
A Hadamard becomes a sum and difference with the shared factor of
$1/\sqrt2$ omitted. After interference, zero amplitudes vanish exactly.
Proportional columns let the simulator split off individual product
qubits by testing two-by-two minors. It does not try every possible
multipartite factorization.

Squared weights belong to $\mathbb Z[\sqrt2]$. Measurement compares
successive blocks of pseudorandom bits to the Born ratio by integer
inequalities. Reported probabilities, Bloch vectors and classical
noise-channel weights use floating point. No small-amplitude cutoff is
used. Integers can grow with depth even for small support.

Try these cases from the repository root.

```python
from php.state import State

s = State(1_000_000, max_terms=2)
for i in range(4096):
    s.h(i)
    s.t(i)
    if i:
        s.cz(i - 1, i)
assert s.largest_factor == 1
assert len(s.component(0)) == 4096
print(s.bloch(1))
```

That state has $2^{4096}$ possible Z outcomes. The 4,096 active qubits
need two terms each plus the pending edges. A later H can force a merge.
The test intentionally uses a tiny limit. `peak_terms` is the maximum sum
of stored factor lengths after a state update, counting one term per
basis bit. It excludes edges, temporary workspace and integer bit lengths.

```sh
printf 'QUBITS 4096\nX 0\n' | python3 -m php run -
```

This intentionally routes the reserved partner from the far end of the
line. The schedule spans 402,673,645 ticks. In a noiseless untraced CLI
run above 100,000 ticks, `ideal` skips empty issue positions and uses
the identity of decoding after encoding. It evaluates the same nonidle
pulses and measurement order. Read the `Program.issues()` iterator to
inspect long programs without materializing `Program.codes`.

Wire and trace experiments still need storage proportional to the
number of transmitted symbols plus recorded observations. The default
`--max-ticks` limit is 1,000,000 for expanded CLI runs and 100,000 for
HTML. `--max-ops` limits tape instructions after initialization to
1,000,000. The amplitude guard is per factor, so none of these options
is a total memory limit. Use the Python API for targeted probes rather
than exporting every event on a large device.
