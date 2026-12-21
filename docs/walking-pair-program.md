# Programming the two rings

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Compiler](../php/walk_pair_program.py) · [Program controller](../rtl/walk_pair_program.sv) · [Integrated RTL](../rtl/walk_pair_stream.sv)

For the timed Lake simulation see the [new program specification](walking-lake-program.md).
It retains the inner word language and adds an envelope with route selectors
and a success continuation. This page describes the earlier RTL interface.

**The original computer schedule fits in three instructions.** The previous 120-bit request selected a retry limit, a decoder policy and the one installed CNOT route. The controller always ran that CNOT at the first verdict, including on rejection. Now the host compiles the computer schedule before starting the experiment. It sends the whole request once. The controller can take different paths on successive attempts without calling back to the host.

```python
from php.walk_pair_program import Program, run, port, fix
from php.walk_pair_host import packet

program = Program.compile(
    "again",
    run(34),
    port("again", when="!r0", write=("r0", 1)),
    fix(),
)
print(*program.listing(), sep="\n")
print(packet(program).hex())
```

| PC | Word | Meaning |
|---|---|---|
| 00 | 0022 | Walk the five registers for 34 laps. Keep extracting syndrome. |
| 01 | 4cc0 | Run CX04 if r0 is clear, then set r0 on that path. A failed CHECK sends the next attempt to PC 00. |
| 02 | 8000 | Use the delivered state, apply S if the corrected dock bit is set, return through CX04 and finish. |

The four bits r0 through r3 start clear and survive retries. PC 01 reads the old r0 and commits the write on the issue edge. The CNOT therefore runs once whether the first batch succeeds or fails. The machine retires the resulting Pauli-frame changes later, using the operation it actually issued. Rebuilding the decoder directory after the S choice uses the same saved history. Re-evaluating the earlier predicate would silently skip that first CNOT.

## Change the experiment

Replacing just the middle line by `port("again", when="check_ok")` delays the first CNOT until delivery is certain. Alternatively the host can schedule the CNOT at startup and point rejection at a second routine that omits it. Each compiled program below ran through the same streaming RTL with fresh circuit-level draws at distance seven, seed 4024 and active error probability 0.0002. All three saw corrected CHECK values 0100 then 0000. The programs use different physical circuits, so a common seed does not imply identical faults.

| Program | Serial bits | Outward CX starts at t | D4 while waiting for the second verdict | Detector hits | Total simulated clocks |
|---|---:|---:|---|---:|---:|
| First verdict | 184 | 3,808 | A ⊕ E | 11,243 | 14,247,206 |
| Acceptance | 184 | 7,728 | E | 11,267 | 14,156,017 |
| Startup | 248 | 0 | A ⊕ E | 11,271 | 14,101,421 |

At 3,808 the original program changes r0 from 0 to 1. One lap later the startup version jumps to PC 04. At 7,728 only the acceptance version starts CX04. All three consume the replacement at 7,840 and complete in 72 laps with conditional entanglement fidelity one and no pending reports. These selected examples establish functional behavior only.

## What can change on the wire?

One request can consume one successfully delivered state. The fixed factory has 35 laps per attempt. The computer executes exactly 34 laps of RUN or STORE, then PORT. On acceptance it falls through to the following two-lap FIX. On rejection the hardware retires the failed resource and jumps to the compiled retry address, subject to a maximum of one to three attempts. Exhaustion ends the request without FIX. The hardware enforces the acceptance test and the delivery slot.

| Instruction | If predicate is true | If predicate is false |
|---|---|---|
| `run(n, when=..., write=...)` | CX04 and optional write each lap | Wait |
| `store(n, when=..., write=...)` | Wait and write one bit | Wait |
| `port(label, when=..., write=...)` | CX04 and optional write on the verdict lap | Wait on the verdict lap |
| `fix(when=...)` | Complement the corrected S choice for T† | Use the corrected S choice for T |

Each lap reads a constant, one local bit, the latest corrected factory T choice (`head`, available from zero-based lap 3), or the corrected four-check zero test (`check_ok`, available at PORT and FIX). Prefix a source with `!` to negate it. The first head belongs to lap 2 and arrives before lap 3. An attempt cannot reuse the previous attempt's head. RUN, PORT and FIX default to false. STORE defaults to true. A true write assigns a constant bit. For example, these three laps copy a corrected measurement even if r2 was already set, then condition a CNOT on it.

```python
from php.walk_pair_program import store

remember = Program.compile(
    "again",
    run(2),
    store(1, write=("r2", 0)),
    store(1, when="head", write=("r2", 1)),
    run(1, when="r2"),
    run(29),
    port("again", when="check_ok"),
    fix(),
)
```

This last example can change the logical target. If the number of outward CNOTs is odd, the complete operation applies T or T† to the parity of D0 and D4. If it is even, the operation applies T or T† to D4 followed by CX04. The score compares against the target of the executed branch. The off-board `program.targets(limit=3)` analysis tracks the possible register contents, latest T bit and CNOT parity at each lap, merging histories that agree on those values. It explores both values of each new corrected head and both CHECK outcomes, and reports the possible ideal operations separately for each successful attempt and for exhaustion. This is a check of the instruction semantics. It assumes the quantum primitives work as specified.

There is a useful difference if all attempts fail. The first-verdict and startup programs have already applied CX04. The acceptance program leaves the ideal computer permutation unchanged. In that case it is easier to reason about retrying a request later. Run `python -m php.walk_pair_online --program on-pass --limit 1` to reproduce exhaustion after the first rejected batch. The current hardware reports exhaustion and stops. It does not yet resume from that boundary.

Complementing the S choice uses the same two physical arms. When S is installed on the inverse path a known Z4 propagates through the return CNOT to Z0 Z4, adding `0x220` to the physical frame by XOR. The [live register test](../tests/test_walk_pair_program_live.py) exercises this case and uses two conditional CNOTs that cancel.

### Wire format

The [serializer](../php/walk_pair_host.py) sends bytes most significant bit first. The total length is 136 + 16N bits for N words, at most 392 bits. The original program sends

```text
d2  2d  0022 4cc0 8000  09  0818191a13343b140b2221201001
```

In order these are the configuration byte, the last PC with its four-bit complement, N big-endian words, CRC-8 with polynomial 0x07 over length and words, and the independently checked 112-bit route. The loader checks the timing and fields during transfer and follows the retry graph during the CRC byte. Each rejection target must start a whole attempt. The receiver rejects unavailable sources, malformed routines, unreachable routines and uninstalled routes.

| Bits of each word | Interpretation |
|---|---|
| 15–14 | 0 RUN, 1 PORT, 2 FIX, 3 STORE |
| 13–11 | 0 constant zero, 1–4 r0 through r3, 5 head, 6 check_ok |
| 10 | XOR into the source |
| 9–7, 6 | Destination 0 for none or 1–4 for r0 through r3, then value |
| 5–0 | Number of laps 1–34, absolute retry PC 0–15 for PORT, zero for FIX |

The integrated testbench logs each issue on a K line. Fields are comparison, lap within attempt, PC, word, old register bits, CX enable (inversion for FIX, zero for STORE), new register bits. The final FIX produces one entry for both laps. The log is instrumentation. Only the serial request and physical measurements enter the simulated device during normal execution.

Using the [RTL prerequisites](walking-pair-rtl.md#reproduce-locally), run

```sh
python -m php.walk_pair_online --program original --emit
python -m php.walk_pair_online --program on-pass
python -m php.walk_pair_online --hex 2d002270008000c5
python -m php.walk_pair_variants
python -m php.walk_pair_stream on-pass
```

The second and third commands select the same program. The hex argument takes `program.to_bytes().hex()`, excluding configuration and route. The fourth command regenerates both [alternate recordings](walk-pair-variants.json). The last command replays the acceptance program from its seed. The Python sampler reproduces the program to choose which physical circuit to sample. The simulator checks the device's issued words and register transitions, physical gate bundles, local measurement outcomes, station pins, decoder commitments and final frames against independent models. The older expanded-image implementation covers the original schedule.

## What remains built in

* **Quantum vocabulary.** The installed computer templates cover memory, CX(0,4), and a two-lap D4–D5 injection with S or discard and a compulsory return CNOT. The Bell transfer, factory branches, decision cuts and that consumer sequence remain fixed. Supporting another route takes circuit and decoder data plus a compatible frame update. The route compiler stays off board.
* **Lifetime.** One reset loads one request. The final ideal probes and drain provide a clean scoring boundary. The next experiment should execute two consecutive consuming operations without that boundary. Carry the physical frame, live detectors and outstanding corrections into the next operation, and test rejection during the second request. Reusing a history slot before all its corrections arrive is a particular risk.
* **Service.** CHECK has four enabled clocks from verdict to use. The local controller meets that simulated interface. The [decoder sweeps](walking-pair-rtl.md#feedback-and-time) stall the simulated tape without adding quantum noise. A physical design needs a service budget, bounded buffering and a noisy policy for missed deadlines.
* **Reliability.** CRC covers loading. Mutable program memory, PC, local bits and common control paths remain potential shared failures. The new controller alone maps to an estimated 176 Xilinx logic cells, 115 flip-flops and four RAM32M blocks in Yosys, before placement. The complete design has a structural check only. These tests do not establish fault tolerance of the classical path or distance scaling of the decoder.
