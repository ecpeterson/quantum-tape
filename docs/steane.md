# Inside a concatenated Steane slot

[§2.2.1](https://arxiv.org/pdf/2611.23919#page=14) describes recursive
correction and [§4.3](https://arxiv.org/pdf/2611.23919#page=37) specifies
the properties required of a computation code. The
[Steane implementation](../php/s4_3_steane.py) uses the seven-qubit CSS
code as a concrete finite example. It exposes a codeword sampler, an
encoding circuit, the two Pauli error planes and a noisy syndrome decoder.
The [physical reference](../php/s4_3_reference.py) can instead carry
the amplitudes of a small number of level-one blocks and their ancillas.

## Layout and encoding

`Steane(levels)` has $n = 7^\ell$ physical leaves for $\ell$ levels. Level zero
is a single unencoded qubit. Leaf $i$ occupies bit $i$ of an integer. Bit
zero is the rightmost printed binary digit. Seven consecutive leaves form
a level-one group, seven consecutive such groups form a level-two group,
and so on. Physical X and Z errors occupy two masks. A Y sets both bits.

At every node the seven children, numbered 0 through 6, carry the nonzero
three-bit columns 1 through 7 of the Hamming check matrix. Reading columns
left to right in increasing child order gives these rows.

```text
child     0  1  2  3  4  5  6
column    1  2  3  4  5  6  7
low       1  0  1  0  1  0  1
middle    0  1  1  0  0  1  1
high      0  0  0  1  1  1  1
```

Every row has even weight and every pair overlaps on two children. Thus
the three X checks commute with all three Z checks. Their common +1
eigenspace holds one logical qubit. The three rows span eight even
codewords. Logical zero is the equal positive superposition over these
words. Logical one uses their bitwise complements. X on all seven children
exchanges the two cosets. Z on all seven reads the parity as a phase.
These logical representatives recurse to all-ones masks at every level.

`encoder()` takes an arbitrary state on leaf 0 and six fresh zeroes.
H on columns 2, 4, 7 supplies three independent summation bits. These
columns form a binary basis. Pairs of them XOR to columns 3, 5, 6.
CNOTs from leaf 0 add the input bit to those six children. XORing them
back into leaf 0 adds column 1 since the six input copies cancel there
and the XOR of columns 2 through 7 equals 1. All branches have the
same phase, so an arbitrary superposition, including one entangled
with another block, is encoded by linearity.

`encode_fault(x, z)` conjugates input Pauli masks through the same
Clifford circuit. H exchanges the planes. CNOT copies the control X
bit to the target by XOR and the target Z bit to the control. The
outermost circuit runs first, using the first leaf of each child as
its input. The method ignores global phases and accepts faults present
at the encoder input. To insert a fault between gates, walk `encoder()`.

## Why sampling a word is sufficient

A destructive computational measurement of a logical qubit can be
sampled by first measuring its logical bit, then drawing a uniform word
from the corresponding coset. Each physical outcome belongs to just
one coset, so this gives the same conditional state on an untouched
reference. Apply the physical X mask to the sampled word. A Z mask
only changes the phase of a fixed measurement branch. To measure in X,
first exchange bases with transversal H, which exchanges the CSS checks
and the two logical Pauli operators.

`word(bit, rng)` samples the three independent generator bits at every
node with a Python `random.Random` instance. Each selected row acts on its
children by logical X, expanding to whole subblocks of ones. Integer
masks let one operation apply a row in many disjoint groups at once.
The sampler stores a word of $7^\ell$ bits even though there are eight
choices per internal node and $(7^\ell-1)/6$ nodes.

For X syndrome extraction, the target ancilla in a transversal CNOT is
logical plus. Its uniform superposition over both cosets is invariant
under translation by every codeword. Therefore the measured ancilla
word hides the data's logical bit. One can sample it with a fresh fair
bit followed by `word`, incorporating propagated Pauli errors separately.
For Z extraction use a logical-zero control ancilla and measure it in X.
The same argument holds with X and Z exchanged.

A decoder operating on those basis records can be realized coherently
by retaining the records, writing XORs and ANDs into fresh bits via
CNOT and Toffoli, controlling the corrections and discarding the
records and workspace. Orthogonal records remove interference between
the branches when traced out. Sampling the record and executing its
Boolean circuit reproduces this channel for the output-flip faults
below. This argument requires that the records are never recombined
coherently.

## Inspect a recovery

```python
from php.s4_3_steane import Steane

code = Steane(2)
trace = []
mask = code.recover(0b11, trace=trace)
assert trace[0]["syndrome"] == 3
assert trace[0]["correction"] == 0b100
assert trace[-1]["syndrome"] == 1
assert trace[-1]["correction"] == 1
assert mask == 0b1111011
assert code.decode(0b11) == 0
```

`recover` returns the mask to XOR into one physical error plane.
`decode` returns the logical bit of a destructive readout. Both work
from the leaves toward the root. The syndrome is the XOR of the
columns carrying a one. A nonzero value selects the corresponding
child. A zero syndrome selects none. This is minimum weight on the
seven children of each node. The corrected parity goes to the parent.

In the example, faults on children 0 and 1 make their group flip
child 2. This leaves an odd word. The parent identifies that group
as faulty and toggles its entire seven-leaf logical representative.
The net correction has weight six. The residual mask `0b1111000`
is a stabilizer. This illustrates why concatenated local decisions
can give a different weight from a global minimum over the leaves.

## Put faults inside the decoder

Pass `fault(level, group, gate, index)` to either method. Returning 1
flips a gate output and returning 0 leaves it alone. The decoder visits
levels from 1 upward and groups from 0 upward. Each group visits these
36 two-input gate outputs in order.

| Gate | Indices | Operation |
| --- | --- | --- |
| `xor` | 0–8 | Three XORs per check, low row first, lanes in ascending order |
| `and` | 0–13 | For child $j$, gate $2j$ matches low and middle literals, gate $2j+1$ adds the high literal |
| `flip` | 0–6 | XOR each selection bit into the corresponding child |
| `parity` | 0–5 | XOR the corrected children in ascending order |

A zero in a column means a negative control on the corresponding
AND. A fault anywhere in an XOR chain reaches its output unchanged.
A fault in the first AND may be masked by the high literal. A
`flip` fault changes the effective correction. A `parity` fault can
change the next level's syndrome. At the root, that final parity
affects only destructive readout.

```python
def faulty_parity(level, group, gate, index):
    return (level, group, gate, index) == (1, 3, "parity", 2)

trace = []
mask = code.recover(0, fault=faulty_parity, trace=trace)
assert trace[3]["corrected"] == 0 and trace[3]["bit"] == 1
assert trace[-1]["syndrome"] == 4
assert mask == 127 << 21
```

Each trace record contains the level and group, the seven-bit input,
the three-bit syndrome, the effective correction and corrected word
on the seven children, and the parity bit sent upward.

The callback models classical gate-output flips. Negative controls,
wire fanout and expansion of a logical mask are ideal here. A high-level
decoder fault can affect many physical leaves. The encoder and Boolean
circuit alone provide no threshold guarantee or geometric routing for
[Ingredient 4.2](https://arxiv.org/pdf/2611.23919#page=39).
[The tests](../tests/test_steane.py) include every single and double
leaf flip through level two, coherent encoding with an entangled reference,
a scalar decoder through level four and faults inside the Boolean logic.

## Decode many words in parallel

`decode_many(planes, width, noise=None)` transposes the representation
when a batch of interface outputs needs a readout. Each of the $n$
integers contains one physical lane across `width` words. Bit $j$ of
`planes[i]` holds leaf $i$ of word $j$. The result is a single integer
whose bit $j$ is that word's logical measurement result.

```python
from php.s4_3_steane import Steane

code = Steane(1)
planes = [0b10] * 7  # logical zero in bit 0 and logical one in bit 1
planes[4] ^= 0b11   # one physical fault in each word
assert code.decode_many(planes, 2) == 0b10
```

With ideal logic, the OR of the three syndrome bits says whether
exactly one child will flip. XORing that indicator with the raw parity
gives the decoded bit. With gate faults enabled, the decoder instead
evaluates the full circuit above. It calls `noise()` once per gate in the
same order as the single-word callback. Each returned `width`-bit integer
specifies output flips on that gate across independent words. The caller
can also deliberately correlate flips across the batch.

The [protected interfaces](../php/s3_locations.py) can feed this decoder
just the errors and XOR its output into the payload. For any fixed
gate-flip pattern, adding a valid codeword to the seven inputs leaves
the three syndrome bits and every gate downstream of them unchanged
up to the correction selectors. The same changes are applied to the
children, so the final parity shifts by exactly the codeword's logical
bit. Repeating this argument at every level proves the same relation for
the concatenated block. This optimization applies to encoded basis data.
