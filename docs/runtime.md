# Running the simulator in a browser

Open the generated `build/index.html` directly. In **Encoded device**, choose
a Steane level, four probabilities and an optional seed, then press
**Run simulation**. The form uses the circuit in the selected experiment.
Blank seeds use a new random 32-bit value. Enter a specific seed to
repeat the run. The selected seed appears in the result.

| Field | Independent trial |
| --- | --- |
| Gate p | Each ordinary quantum gate output gets a uniformly chosen X, Y or Z. A protected classical basis lane gets a bit flip. |
| SWAP p | Each live data or ancilla qubit can acquire X, Y or Z on the forward output of each buffer or advance SWAP. |
| Decoder p | Each measurement bit and each Boolean decoder output can flip. |
| Wire p | Each physical interface bit can flip, including clock bits. |

**Local relays** carries bits through the 1D routing network. **Fast
wires** sends them directly to the receiver. The ring keeps its
nearest-neighbor quantum interactions and still charges a station for
each batch of classical gates. **Wire p** applies only at the external
interface. Internal signal transmission is ideal in both layouts.
**Decoder p** can still flip measurement or Boolean gate outputs.

Changing **Classical links** on either physical device immediately runs
the selected layout or loads a matching shot. If the seed field is empty,
the switch reuses the displayed seed. You stay at the same tick, with the
same wire selected where possible. The bars above **Full circuit · 1D**
compare station counts at a common scale even when the drawing zooms to fit.
The same seed can produce different faults when the number of SWAPs changes.

The ring form shows the memory length, shot-wide count of live qubit transfers
and expected number of SWAP faults for the **next** run. Changing the
level or wiring leaves the rate alone. Use **Set SWAP p for
≈12 faults** to rescale it before running. For example, at level 4 the
interference circuit moves live qubits over 42 trillion times with local
relays and 17 trillion times with fast wires. The suggested rates are
`2.8e-13` and `7e-13` respectively. The draw is independent at each
location, so the actual number can vary. Set **SWAP p** to zero for
ideal transport. An empty field reproduces the original two incoming
moves at **Gate p**, with all additional movement ideal.

The page keeps the embedded recordings and one live shot for each
wiring option, plus one live grid run. **Cancel** terminates the worker. The previous
recording stays available. A saved or reloaded page starts from its
original embedded data.

In [**Full circuit · 1D + teleportation**](fast.md), **Run grid**
recompiles the current grid program or the selected **Ring program**.
Choose **0 · Bare** for noisy unencoded qubits or levels 1–4 for
concatenated Steane blocks. The [physical grid](grid-1d.md) shows the
full classical return path inline. **Auto SWAP p** clears the grid field to target approximately
12 faults on the next run. Use this after increasing the level. The
result shows the chosen rate. Enter zero to disable grid transport noise.

Choose 2 through 6 cells per side and at most 64 slots per cell.
The worker caps the grid trace at 25,000 events. A physical run permits
100,000 cell visits (ticks × cells) and estimates fault count and memory
usage before expanding the trace. If the estimate exceeds 150,000 faults
or 96 MiB, reduce the rates or use a smaller grid, level or program.
The tape comparison is omitted if its sparse schedule would exceed
100,000 nonidle instructions.

## Create an offline copy

From the project root, run the following once to install the pinned
browser runtime and export the application.

```sh
npm ci --ignore-scripts --no-audit --no-fund
python3 -m php view --seed 7
```

This produces a single file with the Python sources, the compressed
WebAssembly runtime, the visualization and the recordings. Once exported
it needs no server, Python installation, Node.js or network access.
A modern browser with Web Workers, WebAssembly and
`DecompressionStream("gzip")` is required to run new shots.

Without the npm dependency, the same Python command creates a smaller
file. Its precomputed recordings still work offline. The first request for
a new simulation loads five pinned Pyodide runtime files from jsDelivr
with subresource integrity checks. These requests omit credentials and the
referrer. The page sends no circuit, settings or trace data to a service.
The status beside the form identifies which version was exported.

The optional runtime comes from the unmodified
[Pyodide 0.27.7 npm package](https://www.npmjs.com/package/pyodide/v/0.27.7).
See [the corresponding source and notices](https://github.com/pyodide/pyodide/tree/0.27.7)
and the [Mozilla Public License 2.0](https://mozilla.org/MPL/2.0/).

## Execution and limits

[The worker](../php/web/engine.js) creates a private CPython interpreter in
WebAssembly. The same [Python entry point](../php/experiments.py) used
for recordings compiles a fresh program and runs the complete system
with `trace=True, full=True`. The worker receives plain JSON data.
It reads the source circuit through `Circuit.parse`. The browser retains
the interpreter between shots to amortize startup.

Live runs need the full Python trace, its JSON representation and the
parsed JavaScript result to fit in memory. [The browser preflight](../php/browser_runtime.py)
counts the individually logged gate outputs of this circuit, including
idle paths and stream edges. It rejects requests exceeding 150,000
expected ring faults or an estimated 96 MiB of JSON. The size estimate
depends on both the number of station visits and the number of expected
faults because sparse high-level checks expand when faults occur.
These are browser resource limits. They neither alter the rates nor
truncate accepted trajectories. The usual viewer limits of 100,000
issued ticks and 100,000 station visits also apply.

For larger runs the CLI can omit the full trace. For example, this
repeats the default circuit with a particular seed and rates.

```sh
python3 -m php run examples/interference.phpq --device system --seed 7 \
    --levels 2 --physical-p 2e-5 --swap-p 6.9e-10 --logic-p 2e-7 --p .012
```

With the npm dependency installed, `python3 -m unittest tests.test_browser_engine`
runs the embedded WebAssembly on a Node worker thread and compares a
full noisy trajectory against native Python. It checks cancellation,
invalid input and a second run at a different level and rates. Other
tests compare the browser's circuit-output counts and
[control graph](../php/web/control.js) with the Python implementation.
