# Reproducing a run

[Gallery](gallery.md) · [Paper simulator](paper.md) · [CI workflow](../.github/workflows/checks.yml) · [Research history](history.md)

Run commands from the repository root. Python 3.11 or newer suffices for playback. The circuit and RTL checks below were exercised on macOS ARM64 with Python 3.12.7, Stim 1.16.0, PyMatching 2.4.0, NetworkX 3.7, NumPy 2.5.5, SciPy 1.18.1 and Icarus Verilog 13.0. The [workflow](../.github/workflows/checks.yml) separates the standard-library, circuit, RTL and browser jobs. A clean local run does not establish results on hosted runners.

## Play recordings and inspect a job

~~~sh
python3 -S -m php view --seed 7
python3 -SB -m php.walk_lake_view
python3 -S -m php.walk_lake_gallery
python3 -S -m tests.check_public
python3 -S -m unittest tests.test_state tests.test_tiles tests.test_steane
python3 -S -m unittest tests.test_walk_lake_gallery tests.test_walk_lake_flyby_archive tests.test_walk_lake_cultivation_view tests.test_walk_lake_pipeline_view
~~~

Open `build/index.html` for the paper companion or `build/walking-lake.html` for the walking processor. The third command prints the listings for the eight binaries under `build/programs/`. Building the walking viewer checks the serial inputs, saved control and detector records and the [forward port traces](../php/walk_lake_flyby_view.py). For the four direct T recordings the [gate archive](../php/walk_lake_flyby_archive.py) is checked against all 3,399 walking fault locations, including both ends of each CX. The cultivated recordings also include the station gate faults, 304 reports per attempt and the 269 parity masks. Other stationary instruments do not expose every fault location.

For broad discovery run `python3 -S -m unittest discover -v`. Optional tests announce skips when dependencies are missing. The required circuit and RTL runners below fail on skips. The walking viewer never needs an external Y archive. Some historical comparisons with the original dataset require [additional files](walking-y-scaling.md).

## Simulate a program

Install `iverilog` and `vvp` for the [forward-only port](forward-port.md).
On macOS the Homebrew formula is `icarus-verilog`. Build the eight inputs
as above, then run the following commands.

~~~sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-walk.txt
python -m php.walk_lake_pair build/programs/direct-raw.lake --flyby --seed 29 --trace build/shot.json
python -m tests.check_walk_lake_proof
python -m unittest -v tests.test_walk_lake_reader_comparison
~~~

The `--flyby` flag selects the protected Icarus controller, physical pins
and moving decoder on the 8/9-panel device. New runs default to
[`fast`](walking-lake-program-timing.md). The raw program bypasses the
factory. At seed 29 it takes 4,032 moving rounds with 12 walking faults,
31 hits and zero residual. An ideal comparison and 656 drain rounds
bring the total to 4,689 ticks. Add `--timing standard` to reproduce
the original 4,368-round schedule shown in the viewer.

To see the two-panel connection, run the following command. The
`flyby.apertures` list in the JSON summary gives the preparation,
wait duration, first joined round, first separate round and end of the
guard. Clock values count rounds since reset. To check the timing without
circuit noise use `--p 0`.

~~~sh
python -m php.walk_lake_pair build/programs/handoff.lake --flyby --seed 4 --p 3e-5 --trace build/bell.json
~~~

The [compiler](../php/walk_lake_gallery.py) sets the program. Simulation
controls set the input and noise. The two fixed Y files use the [B processor](walking-lake-pipeline.md). Run its matching benchmarks with the gallery controls.

~~~sh
python -m php.walk_lake_pipeline tht --rtl --seed 1023 --p 3e-5 --strike-at 5
python -m php.walk_lake_pipeline train --rtl --seed 1 --p 3e-5 --strike-at 4
~~~

For the six A programs append these options to
`python -m php.walk_lake_pair build/programs/NAME.lake --flyby`.

| File | Options | Effect |
|---|---|---|
| `direct-cultivated.lake` | `--seed 1023 --p 3e-5` | Four checks enter the walking decoder |
| `direct-cultivated.lake` | `--seed 1 --p 2e-6 --strike-at 0` | Reject and repeat the station attempt |
| `direct-raw.lake` | `--seed 29 --p 2e-6` | Raw resource |
| `direct-factory.lake` | `--seed 1 --p 2e-6 --strike-at 0` | Strike the first T seed |
| `conditional.lake` | `--seed 1 --p 2e-6 --strike-at 0` | Strike the first T seed |
| `reuse.lake` | `--seed 3 --p 2e-6 --input-label 5` | Two accepted deliveries and a final read |
| `handoff.lake` | `--seed 4 --p 3e-5` | Reference handoff |
| `handoff.lake` | `--seed 7 --p 3e-5 --strike-at 0` | Reject the first attempt and retry |

The original five examples support all three [timing options](walking-lake-program-timing.md). A separate `--optimized` compiler option shortens the reuse example. For the [cultivation example](walking-lake-cultivation.md#run-the-program) use the fast forward port and the same Icarus dependencies. No external circuit generator is required.

~~~sh
python -m php.walk_lake_program --supply cultivated -o build/programs/direct-cultivated.lake
python -m php.walk_lake_pair build/programs/direct-cultivated.lake --flyby --p 3e-5 --seed 1023
~~~

### Reproduce the thirteen gallery recordings

Run `python -m php.walk_lake_view --record-rtl` in the environment
above to regenerate the full set. This replaces
`docs/walk-lake-flyby.json`, `docs/walk-lake-flyby-gates.json`, `docs/walk-lake-cultivation-view.json`, `docs/walk-lake-cultivation-gates.json`, `docs/walk-lake-pipeline-view.json` and `docs/walk-lake-pipeline-gates.json`.
The [recorder](../php/walk_lake_flyby_view.py) adds the paired reset
faults, three-site burst, high-noise window and single-controller upset
for the respective experiments. The table above omits these interventions.
The [gate recorder](../php/walk_lake_flyby_archive.py) covers the three
direct programs and both fixed Y jobs. To set the worker count or repeat just one stage,
run the equivalent sequence below.

~~~sh
python -m php.walk_lake_flyby_view --jobs 4
python -m php.walk_lake_flyby_archive --build build/forward
python -m php.walk_lake_pipeline_view --record
python -m php.walk_lake_flyby_archive --pipeline
python -SB -m php.walk_lake_view
~~~

To regenerate only the two A-format cultivation recordings, run
`python -m php.walk_lake_flyby_view --cultivation-only` and
`python -m php.walk_lake_flyby_archive --cultivation`, then rebuild the viewer.
Use `python -m php.walk_lake_flyby_archive --verify-full` for a separate
comparison against every site command on both full RTL runs.

The first step stores per-run logs in `build/forward/`. Use
`python -m php.walk_lake_flyby_view --archive` to check those logs and
rebuild the trace archive. A single named shot such as
`python -m php.walk_lake_flyby_view carry` only refreshes its local logs.
Stim draws can vary with machine and version. For exact playback use
the archived stimuli and build the viewer without `--record-rtl`.

### Earlier layouts

The program runner still defaults to [parked strips](walking-lake-strips.md)
when no layout is selected. Use `--lengths 8 13 9 11` for custom F, W, D,
V circumferences, `--turnout 8 9` for the [switched loops](walking-lake-turnout.md),
or `--continuous` for the earlier fully coupled seven-panel rings.
Each takes the same serial input. See the [program guide](walking-lake-program.md)
and [proof checklist](walking-lake-proof-checks.md) for further experiments.

## Check RTL and known failures

~~~sh
python -m tests.check_walk_lake_rtl
python -m unittest -v tests.test_walk_lake_reader_witness
~~~

The [RTL runner](../tests/check_walk_lake_rtl.py) includes the pin interface, quorum loss, early sampling, both terminal bases and a nonempty reader queue. The [full device test](../tests/test_walk_lake_device_replay.py) runs seed 29 with every gate word present and seeds 2 and 3 with descriptors. The [longer emission audit](walking-lake-emission.md) uses an accelerated bench. The [reader witnesses](walking-lake-reader-witness.md) intentionally require a weighted success and a bounded failure at the documented locations. A future solver improvement should keep the physical fault records and revise the expectations.

For a structural check use Verilator and Yosys with the slang plugin. The following descriptor configuration was checked with Verilator 5.053 development and Yosys 0.69+10. Look for circular logic warnings and require zero combinational strongly connected components. Functional interlock tests exercise both the descriptor and full bus configurations.

~~~sh
verilator --lint-only -Wno-fatal -Werror-UNOPTFLAT --top-module walk_lake_device \
  -DWALK_LAKE_PROTECTED -DWALK_LAKE_PINS -DWALK_LAKE_SPATIAL \
  -DWALK_LAKE_DESCRIPTOR_ONLY rtl/walk_lake*.sv
yosys -m slang -p 'read_slang --top walk_lake_device -DWALK_LAKE_PROTECTED -DWALK_LAKE_PINS -DWALK_LAKE_SPATIAL -DWALK_LAKE_DESCRIPTOR_ONLY rtl/walk_lake*.sv; scc -expect 0'
~~~

## Build and check the offline download

Use Node.js 22 or newer, npm and FFmpeg with libx264. Install the browser once. On Linux, Playwright may also need system libraries, installed in CI via `npx playwright install --with-deps chromium`. To use an installed Chrome instead set `CHROME_CHANNEL=chrome` for browser commands. Set `FFMPEG` to the executable path if needed.

~~~sh
npm ci --ignore-scripts --no-audit --no-fund
npx playwright install chromium
python3 -S -m php view --seed 7
python3 -SB -m php.walk_lake_view
python3 -S -m unittest -v tests.test_browser_engine
npm run test:browser
npm run movie
python3 -S -m php.release
~~~

The browser checks run a new paper simulation with network access disabled, then check walking playback, lab coordinates, fault and correction overlays, gate layers, local writes, responsive layout and binary downloads. Use `npm run preview` to replace the tracked README screenshot. The movie command writes `build/direct.mp4`, a capture record and temporary PNG frames in a new subdirectory of `build/`.

The [packager](../php/release.py) compares both pages with fresh renders, checks every program, and binds the clip to the viewer, capture script and video digest. It writes `build/processor-demo.zip` with the two offline pages, eight input files, clip, guide, license, credits, citation and a manifest. Only the named files enter the ZIP. The manifest identifies the packaging checkout separately from the earlier archived experiments. Original recording commit IDs are unavailable for the pre-Git records. The manifest includes their content hashes, seeds, interventions and solver profiles.

The browser job uploads a workflow artifact named with the commit SHA. It does not publish a site or create a release. To distribute a checked build, use the inner `processor-demo.zip` from the matching successful workflow run.

## GitHub Pages

The [Pages workflow](../.github/workflows/pages.yml) builds the [paper companion](https://ecpeterson.github.io/quantum-tape/) and [walking processor](https://ecpeterson.github.io/quantum-tape/walking-lake.html) from the same templates and recordings as the offline exports. It adds relative links between them. Both HTML files are self-contained, including the Python runtime in the paper companion.

Pull requests targeting `main` build and test the site. Pushes to `main` and manual runs on `main` also deploy it. Only the two HTML files in `dist/` are published. The separate processor checks and ZIP build run independently. In a new repository, select **Settings → Pages → GitHub Actions** as the publishing source and update the project URLs.

To preview the site locally after installing the browser dependencies above, run the following commands. Open [the local preview](http://127.0.0.1:8000/) and stop the server with Ctrl+C when finished.

~~~sh
python3 -S -m php.pages
node tests/pages.cjs
python3 -m http.server --bind 127.0.0.1 --directory dist 8000
~~~
