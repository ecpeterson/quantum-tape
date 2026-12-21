# Stationary quantum gate instructions

[Gate emitter](../rtl/walk_lake_emitter.sv) · [Station hardware](../rtl/walk_lake_station_gates.sv) · [Fixed ROM compiler](../php/walk_lake_station_gates.py) · [Circuit checks](../tests/test_walk_lake_station_gates.py) · [MY noise argument](walking-lake-reader-bound.md)

At a given code distance the device stores three local circuits. The
[motion controller](../rtl/walk_lake_motion.sv) selects an instrument,
its elapsed round and a fixed laboratory origin. It does not need
a gate stream from the host. One accepted physical round issues six
ordered layers. A held descriptor repeats no physical gates.

| `st_kind` | Instrument | Tick range | ROM row at tick 0 | Station origin |
|---:|---|---|---|---|
| 0 | Raw T and stationary CSS growth | $0,\ldots,d$ | 0 | Outgoing walker birth |
| 1 | Y+ launch and CSS suffix | $0,\ldots,2d+1$ | $d+1$ | Outgoing walker birth |
| 2 | Destructive Y after final ordinary walk | $0,\ldots,2d+1$ | $3(d+1)$ | Old walker end |

The T circuit emits one `RT` command at doubled coordinates $(1,1)$
in its first layer. This commands a supply of raw T states. Physical
state injection below that interface remains an assumption. The RX
carrier used by the stabilizer simulator never replaces this command.
The Y launch uses the [forward circuit](../php/walk_lake_sources.py),
while MY uses the [checked inverse](../php/walk_lake_y_read.py),
including the inverse square root. Probe measurements, detection
annotations and simulated fault channels do not issue gates.

## Command and placement

Each site gets five bits per layer. For a two-qubit command both sites
point at each other. Direction numbers 0 through 3 mean NW, NE, SW, SE
with north decreasing $y$.

| Code | Action |
|---|---|
| 0 | Vacant |
| 1 | Live idle, reserved against other users |
| 2, 3 | R, RX |
| 4, 5 | M, MX |
| 6–9 | CX control, plus direction from control to target |
| 10–13 | CX target, plus direction from target to control |
| 14, 15 | RT, H |
| 16, 17 | C_XYZ, C_ZYX |
| 18, 19 | SQRT_X, SQRT_X_DAG |
| 20–23 | CZ, plus direction to the other site |

Write $P=2(d+1)$ and $S=P(d+1)$. In the lab, take panel number $a$
in F0…F6, W0…W6, D0…D6, V0…V6 order. In-panel coordinates satisfy
$0\le x,y<P$ with equal parity. The command in layer $j$ occupies
five bits starting at

$$
 5\left((28j+a)S+y(d+1)+\lfloor x/2\rfloor\right).
$$

`st_addr` gives the panel containing the origin. `st_phase` is the
even offset of that origin within the panel. Add it to local $x$.
If this crosses $P$, subtract $P$ and advance by one panel modulo
seven on the same tape. The station stays fixed while neighboring
patches move. For example, for the $d=7$ D4 cut at round 3,992,
the lap position is 72. The origin is in physical D1 at offset 8.
The station extends into D2. The upstream D3 patch has already retired.

The hardware rejects an invalid instrument, time, panel or phase.
It tests simultaneous use of every wire against the walking grid,
including occupied idles. A conflict suppresses issue at the emitter.
Each sensor has a fixed index in its circuit. Entry $i$ of
`station(d, kind).reports` gives its round, layer and **local** site
index $y(d+1)+\lfloor x/2\rfloor$ for measurement $i$ in circuit order.
This supplies the permutation for checking the gate stream against
the simulated records. The station matcher and acquisition of
physical analog signals are separate from this gate interface.

## Checks and costs

The ROM holds $5(d+1)$ rows of $30S$ bits. At distance seven this
is 153,600 bits. The command counts below count a two-site gate once.
Measurements are included in the gate count.

| Instrument at $d=7$ | Rounds | Gates | Live idles | Measurements |
|---|---:|---:|---:|---:|
| T | 8 | 2,161 | 1,151 | 384 |
| Y+ | 16 | 3,654 | 2,280 | 438 |
| MY | 16 | 3,654 | 2,280 | 487 |

~~~sh
python -m php.walk_lake_station_gates --d 7 -o build/walk_lake_station.hex
python -m unittest tests.test_walk_lake_station_gates
~~~

The [testbench](../tests/walk_lake_station_gates_tb.sv) drives every
round, sweeping every legal offset and crossing panel 6 to 0. Python
independently decodes the full lab bus and checks every endpoint,
gate, occupied idle and report index against the simulation circuits.
The regular tests use $d=3,7,9$. A separate run passed at $d=17$.
Negative tests include a duplicated wire, silent RT substitution,
an invalid time and collisions on both sides of a wrap. At $d=7$
Yosys elaboration and `proc`, `opt_clean`, `check` passed for the
overlay. This gives no timing or FPGA utilization result.
