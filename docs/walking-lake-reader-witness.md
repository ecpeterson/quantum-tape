# A wrong Y sign with no remaining syndrome

At distance seven, three physical faults in a destructive Y read can
leave a logical Z on the output of the direct T program. In the
[reproducer](../tests/test_walk_lake_reader_witness.py), the
[bounded station solver](walking-lake-buffer-bound.md) releases this
answer. The [checked weighted solver](walking-lake-matching-review.md)
corrects the same record. Every other location is clean, including
the raw T seed.

## What differs

Both solvers receive the same internal detector bits from the
[inverse Y circuit](../php/walk_lake_y_read.py). They choose edges on
the same graph. The output includes a predicted flip of the logical
sign and changes to checks at the open input face. The walking decoder
uses these changes in its final CSS comparisons. The two runs differ
in the station correction, upstream of the walking hierarchy.

Count `TICK` instructions in the reader's own Stim circuit from its
start. Apply X on qubit 75 after its CZ at tick 28 and X on qubit 41
after its CZ at tick 32. Flip the Z report on qubit 9 at tick 37.
Each X is one allowed component of a two-qubit location fault. Stim
propagates the three faults through the physical circuit. The result
flips the raw Y sign and fires detectors 174, 190, 198 and 214.

| Solver | Selected paths | Predicted flip | Residual sign | Residual face checks |
|---|---|---:|---:|---:|
| Weighted | boundary–174, 190–198, 214–boundary | 1 | 0 | 0 |
| Bounded | 174–182–190, 198–206–214 | 0 | 1 | 0 |

The boundary edge at 174 carries the sign. Either edge set has the
right parity at every internal detector. The bounded solver contracts a
batch of eligible edges together and selects a parity subset of the
resulting forest. That forest can favor the four internal edges above.
Checking only the syndrome would accept either answer.

The protected co-simulation runs the [direct T program](walking-lake-parity.md)
on D2 with seed 29 and the same station time allowance in both runs.
Station decoding runs in Python. The controller, decoder planes and
frame feedback run in RTL. Both executions release at walking tick
4,368 with the four local bits equal to `0011`. Their output frames
differ by bit 7, the Z bit of D2. The residual relative to the correct
logical operation is zero with weighted matching and 128 with the
bounded solver. Comparing the entire branch operator on all eight
clean-ancilla input columns detects the phase error even when a single
computational-basis experiment would miss it.

## Distance sweep

For each distance below, the X faults follow the CZ operations on the
listed endpoints. One more fault flips the indicated Z measurement.
The simulation checks that all locations are distinct. The graph uses
active and idle rates of 0.000002 and 0.0000002 to set weights. The
faults themselves are deliberately selected.

| Distance d | X at 3d + 7 | X at 3d + 11 | Flipped report at 3d + 16 | Total faults |
|---:|---|---|---:|---:|
| 7 | 75 | 41 | 9 | 3 |
| 9 | 133 | 54, 107 | 12 | 4 |
| 11 | — | 67, 132, 196 | 15 | 4 |
| 13 | 297 | 80, 157, 233 | 18 | 5 |
| 15 | 403 | 93, 182, 270, 359 | 21 | 6 |
| 17 | — | 106, 207, 307, 408, 508 | 24 | 6 |

The search started from a short path between boundaries carrying a
logical sign, chose roughly every third edge and looked for a physical
realization. The tests retain the physical examples so they can be
replayed independently of the search. Weighted matching corrects all six.
The bounded solver leaves a wrong sign on each, with no pending input
checks. Only the distance-seven case runs through the T program.

These counts **upper-bound** the minimum failing weight for each
distance. They tell us neither how often the failure occurs nor whether
there are lower-weight examples. Growth of the selected weights is
compatible with the [conditional large-distance argument](walking-lake-reader-bound.md).

## Paired random reader records

The [comparison](../php/walk_lake_reader_comparison.py) also runs both
solvers on **the same 8,192 independent reader records per noise setting**
at distance seven. Each batch uses the noisy inverse circuit from
[`YRead.flips`](../php/walk_lake_y_read.py) in Stim's `FlipSimulator`,
with stabilizer randomization disabled. The active location noise
parameter is $p$ and the occupied idle parameter is $p/10$. Each shot
records measurement flips relative to the ideal reader on a clean input.
The solvers see only the 411 internal parities. The scoring code then
combines the predicted correction with the raw Y sign and the 48 checks
at the incoming face.

| $p$ | Solver | Residual Y flips | Nonempty faces | Y flips with a clear face |
|---:|---|---:|---:|---:|
| 0.000002 | Weighted | 1 | 4 | 0 |
| 0.000002 | Bounded | 1 | 4 | 0 |
| 0.0006 | Weighted | 170 | 1,006 | 0 |
| 0.0006 | Bounded | 170 | 1,005 | 1 |

A nonempty face means at least one check still differs. It would feed
the final walking comparisons. That can change the eventual sign, so
the first two count columns overlap. The last column isolates sign
flips with no remaining check to signal a problem.

At the lower noise setting all corrections agreed. At the stress setting
the returned corrections differed on **26 records**. Ten differed in
the Y sign, 24 in the face mask and eight in both. Thus the two totals
of 170 conceal different outcomes. On zero-based record 2,550 both
faces were clear. Weighted matching corrected the Y flip and the bounded
solver missed it. The [scalar regression](../tests/test_walk_lake_reader_comparison.py)
rechecks that record with the ordinary single-shot reader.

The experiment stops at the station interface. It includes no incoming
walking errors, subsequent walking correction or processor decisions.
These small counts cannot establish a performance ranking, logical
failure rate or threshold.

The [archive](walk-lake-reader-comparison.json) stores all 487 measurement
flips per shot, packed low bit first into byte-aligned rows, compressed
with zlib and encoded in base64. Replaying those rows avoids dependence
on Stim's machine-specific random stream. The original batches used
Stim 1.16.0 with seeds 2901 and 2902 respectively.

## What the viewer shows

The original two direct examples in the walking viewer are successful shots. They
use weighted matching for the replay and its queue timing. The physical
gate panel uses the [bounded execution](walking-lake-emission.md) of each
program. The examples above explain why solver identity matters even
when local register values agree.

The [archive check](../php/walk_lake_gate_archive.py) binds the two
profiles, program, physical pin stream, lifetimes, station visits,
decisions, measurement faults and packed gate tables with a checksum.
It also independently locates every recorded walking fault in the
physical gate stream, including both endpoints and directions of each
CX. There are 12 such faults in the raw run and 2,792 in the retry run.
These counts exclude the separate stationary instruments. The checksum
detects stale combinations of files. The full gate comparison happens
when [recording the buses](../php/walk_lake_gate_record.py).

## Reproduction

Run these commands from the repository root. The archive check requires
only Python. The physical reader tests use the [walking dependencies](../requirements-walk.txt).
The last command also requires Icarus Verilog and vvp.

~~~sh
python -S -m unittest tests.test_walk_lake_gate_archive
python -m php.walk_lake_reader_comparison
python -m unittest tests.test_walk_lake_reader_comparison
python -m unittest tests.test_walk_lake_reader_witness.ReaderWitnesses
python -m unittest tests.test_walk_lake_reader_witness.ProtectedReaderWitness
~~~

To draw fresh batches, use
`python -m php.walk_lake_reader_comparison --resample`. Add
`--output path.json` to save the new records and counts separately.

Passing the tests reproduces both the corrected and the known erroneous
outcomes. A solver change that corrects one of these records should keep
the physical stimulus and update the expected outcome and this analysis.
