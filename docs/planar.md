# A memory patch with local classical communication

This [numerical reference](../tests/planar_reference.cjs) models one
open-boundary [surface code](https://arxiv.org/abs/quant-ph/0110143)
patch. Four local pairing phases and a fixed number of outward sweeps
clear every single pre-existing data error in the tested sizes under
noiseless extraction. **Two data errors already defeat this rule at
distance 5.** The model has no threshold guarantee.

## Scope

[§2.2.1 and footnote 5](https://arxiv.org/pdf/2611.23919#page=14)
describe a coherent recovery circuit with one-dimensional locality and
point to the hierarchical toric-code automaton of
[Balasubramanian, Davydova and Lake](https://arxiv.org/abs/2412.19803).
[§2.5](https://arxiv.org/pdf/2611.23919#page=28) also discusses moving
parts of the recovery into local classical hardware.

This experiment isolates local communication on a finite patch without
wraparound wiring or a hierarchy. It runs independently of the Steane
processor and the [walking decoder](walking-lake-spatial.md).
Replacing a processor's computation code would also require compatible
logical gates, routing, injection and readout.

## Circuit and update rule

At distance d the checkerboard has side 2d − 1. There are
d² + (d − 1)² data qubits and 2d(d − 1) checks. Each check touches three
or four adjacent data qubits. In `patch`, the CNOTs with each check's
north, west, east and south neighbors execute in that order. Each layer
is disjoint. An X check and a Z check sharing two data qubits interact
in the same relative order on both. This cancels the two indirect
CNOT contributions between their ancillas. X checks use a fresh |+⟩
control and X readout. Z checks use a |0⟩ target and Z readout.
`simulate` propagates Pauli masks through the circuit relative to an
ideal encoded input.

Each phase of the synchronous decoder takes two nearest-neighbor hops.

1. Check controllers send one bit per incident edge. Each data site
   receives at most four bits and chooses an X and a Z pulse.
2. The site applies the combined pulse and returns a 1 to each check
   whose parity the intended pulse changes. Each check XORs its incoming
   messages into its stored bit.

During pairing, all checks send their current values. Data sites use
four fixed colors, one per phase. Each check touches at most one site
of the active color. Active sites apply X if two neighboring Z checks
are on, and Z if two neighboring X checks are on.

During a sweep, each check sends its bit toward the nearer absorbing
edge and zero on its other links. Z checks send horizontally and X checks
vertically. One received 1 triggers the corresponding pulse. A defect
moves through the intervening data site to the next check or disappears
at a boundary. The clock runs ⌊d/2⌋ sweep phases regardless of syndrome.

With probability `p` the simulator independently samples a uniform
nonidentity Pauli after each ancilla preparation, each of the two CNOT
outputs and each nonidentity repair. With probability `logic` it
independently flips each readout and transmitted bit, including zeros.
Idle noise, correlated gate errors and faults in the local decision
rule are omitted. The generator is Mulberry32.

The diagnostic `inspect` counts stabilizer violations from the actual
data masks. Only at zero syndrome does it report the logical Pauli,
using overlap with a vertical logical Z and horizontal logical X.
The decoder sees only check reports and local messages.

## Two ways a quiet controller can be wrong

Coordinates start at (0, 0) in the upper left. At distance 5, seed 7,
`p = 0.005` and `logic = 0`, two circuit faults occur after some of
the relevant gates have already run.

* In the west layer, an X hits data site (1, 3). Only the Z check above
  it will notice this error.
* In the east layer, an X hits the X ancilla at (6, 7). Its last CNOT
  propagates X south to (6, 8), after both adjacent Z checks have
  interacted with that site.

One check reports a defect, while the data violate four stabilizers.
The sweep applies X at (0, 2). All controller bits clear, leaving **three
actual defects**. A noiseless round on the residual data repairs (6, 8)
and closes the chain at (0, 4). The three remaining X errors form the
boundary stabilizer at (0, 3), preserving the logical state.

In a second distance-five test, start with X on (2, 4) and (4, 4) and
run a noiseless round. The endpoints sweep to opposite boundaries.
Here even the actual syndrome vanishes, but the resulting string is a
**logical X**.

## Reproduce

The [Node tests](../tests/planar.cjs) use only built-in modules.
They check gate ordering and connectivity, every single pre-existing
X, Z or Y data error at distances 3, 5, 7 and 9, logical strings,
message and readout flips, and both examples above. From the repository
root, run

```sh
node tests/planar.cjs
```

The Python suite invokes the same check through
`python -m unittest tests.test_device_map.DeviceMapTests.test_planar_memory_and_automaton`
when Node is installed.
