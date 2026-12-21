# Pauli faults at a memory boundary

The paper describes recursive, feedback-free recovery in
[§§2.2.1–2](https://arxiv.org/pdf/2611.23919#page=14) and places encoded
blocks on a tape in [§4.5](https://arxiv.org/pdf/2611.23919#page=45).
Here a concrete nine-qubit Shor block lets us follow the effect of an error
from one lap to the next. Two implementations give different views.

* [The gate-by-gate memory tile](../php/s4_5_memory.py) encodes half of a
  Bell pair, inserts specified Pauli faults, corrects them coherently,
  discards the syndrome and re-encodes. The reference qubit stays outside
  the device. Inspect the individual stations in the memory viewer.
* [The block channel](../php/s4_5_blocks.py) computes the probability of each
  residual logical Pauli. A simulator can apply one draw per slot at each
  recovery boundary, including on qubits entangled with other slots.

The physical noise parameter `p` is the probability of a **nonidentity
Pauli** on each physical data qubit immediately before ideal recovery.
The probabilities of I, X, Y and Z are `1-p`, `p/3`, `p/3` and `p/3`.
Faults are independent across qubits, blocks and boundaries. This is a
separate parameter from the bit-flip rate on the program and readout wires.

## From nine faults to one logical operation

Write each Pauli up to global phase as $X^x Z^z$. For one repetition
triple, a computational basis bit $b$ arrives on the three lanes as
$b \oplus x_i$. The two CNOTs in `_majority` record disagreements with
the first lane. The final Toffoli flips that lane if both others disagree
with it. The output bit error is therefore the majority of the three
$x_i$. A phase on any one input contributes a factor $(-1)^b$, so the
output phase error is the parity of the three $z_i$. The two disagreement
bits depend only on the faults. Discarding them preserves superpositions
of $b$ and correlations with a reference.

In `DECODE`, apply that rule to lanes 0–2, 3–5 and 6–8. Each head then
passes through H, exchanging bit and phase errors. Apply the same rule to
the three heads. The resulting Pauli acts on the logical qubit. Ideal
re-encoding preserves that logical action.

```python
from php.s4_5_blocks import logical_channel, logical_pauli

assert logical_pauli("XIIIIIIII") == "I"
assert logical_pauli("XXIIIIIII") == "Z"  # majority bit error within one row
assert logical_pauli("ZIIZIIIII") == "X"  # odd phase parity in two rows
assert logical_pauli("YXIZIIIII") == "Y"
```

## Concatenation without expanding the memory

For independent inputs with distribution $q$, the probability of a triple
$(a,b,c)$ is $q(a)q(b)q(c)$. Group its contribution by the residual Pauli.
Repeat the sum on the three identically distributed heads after H.
This costs two sums over $4^3$ possibilities per level. Keeping all four
weights preserves the X–Z correlation of a Y error. Even when the input
is isotropic, the logical channel generally gives X and Z different weights.

Level zero is a bare qubit. At level $\ell$, the $9^\ell$ physical data
qubits are partitioned into disjoint blocks. Recover the innermost blocks
first and use their channel as the input to the next level. No additional
noise is introduced at higher levels. The simulator caches the resulting
four weights across repeated shots.

```python
from math import fsum
from php.s4_5_blocks import logical_channel

for level in range(5):
    q = logical_channel(0.05, level)
    print(level, 9**level, fsum(q[op] for op in "XYZ"))
```

| Level | Physical data qubits per slot | Chance of a residual logical fault per boundary |
| ---: | ---: | ---: |
| 0 | 1 | 0.05 |
| 1 | 9 | 0.0334015 |
| 2 | 81 | 0.00770689 |
| 3 | 729 | 0.000794915 |
| 4 | 6,561 | 0.00000503946 |

Use the sum of the nonidentity terms for small probabilities. The identity
weight can round to 1 in floating-point arithmetic even while the other
weights remain nonzero. Extremely small weights can underflow.

[The tests](../tests/test_blocks.py) compare 392 patterns with the actual
encoded Bell pair, including every single and double fault. They also
count all $4^9$ patterns independently and check the channel through four
levels. At small $p$, the single-block probability starts at $16p^2$.
Of the two-fault patterns, 108 flip the logical bit and 36 flip its phase,
each with leading weight $(p/3)^2$.

## Limits of this experiment

The recovery and logical gates are ideal. A physical error inside the
recovery circuit could spread before correction. The simulator does not
model such propagation here, correlated faults or coherent gate errors.
The paper's [Ingredient 4.2](https://arxiv.org/pdf/2611.23919#page=39)
assumes a family of fault-tolerant gadgets for all the required operations.
This finite example does not establish its threshold or resource bounds.
