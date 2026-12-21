# Reproducing a run

[Gallery](gallery.md) · [Paper simulator](paper.md) · [CI workflow](../.github/workflows/checks.yml) · [Research history](history.md)

Run commands from the repository root. Python 3.11 or newer suffices for playback. The circuit and RTL checks below were exercised on macOS ARM64 with Python 3.12.7, Stim 1.16.0, PyMatching 2.4.0, NetworkX 3.7, NumPy 2.5.5, SciPy 1.18.1 and Icarus Verilog 13.0. The [workflow](../.github/workflows/checks.yml) separates the standard-library, circuit, RTL and browser jobs. A clean local run does not establish results on hosted runners.

## Play recordings and inspect a job

~~~sh
python3 -S -m php view --seed 7
python3 -S -m php.walk_lake_view
python3 -S -m php.walk_lake_gallery
python3 -S -m tests.check_public
python3 -S -m unittest tests.test_state tests.test_tiles tests.test_steane
python3 -S -m unittest tests.test_walk_lake_gallery tests.test_walk_lake_gate_archive
~~~

Open `build/index.html` for the paper companion or `build/walking-lake.html` for the walking processor. The third command prints the listings for the five binaries under `build/programs/`. Building the walking viewer checks the serial inputs, saved control and detector records and the [physical fault overlay](../php/walk_lake_physical.py). For the two direct T recordings it checks the gate archive and all 2,804 walking fault locations, including both ends of each CX. The separate stationary instrument simulations do not expose every fault location.

For broad discovery run `python3 -S -m unittest discover -v`. Optional tests announce skips when dependencies are missing. The required circuit and RTL runners below fail on skips. The walking viewer never needs an external Y archive. Some historical comparisons with the original dataset require [additional files](walking-y-scaling.md).

## Simulate a program

~~~sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-walk.txt
python -m php.walk_lake_pair build/programs/direct-raw.lake --seed 29 --trace build/shot.json
python -m tests.check_walk_lake_proof
python -m unittest -v tests.test_walk_lake_reader_comparison
~~~

Add `--protected` to the simulation command for the controller and moving decoder in Icarus. Install `iverilog` and `vvp` first. On macOS the Homebrew formula is `icarus-verilog`. The raw job with seed 29 has 4,368 moving rounds, 12 walking faults, 28 hits and zero residual in the reference recording. Its known frame includes Z on D2. This tracked byproduct differs from an unknown residual. A final ideal comparison and 656 stationary drain rows are included in the 5,025 reported ticks.

The [binary compiler](../php/walk_lake_gallery.py) sets the program. Simulation controls set the input and noise. The following controls go after the file name in `python -m php.walk_lake_pair build/programs/NAME.lake`.

| File | Simulation controls | Extra intervention |
|---|---|---|
| `direct-raw.lake` | `--seed 29 --p 2e-6` | Raw resource |
| `direct-factory.lake` | `--seed 1 --p 2e-6 --strike-at 0` | First T seed in request 0 |
| `conditional.lake` | `--seed 1 --p 2e-6 --strike-at 0` | First T seed in request 0 |
| `reuse.lake` | `--seed 1 --p 2e-6 --input-label 5 --strike-at 1` | First T seed in request 1 |
| `handoff.lake` | `--seed 4 --p 3e-5` | Reference. The [burst](../php/walk_lake_showcase.py) and [stress interval](../php/walk_lake_busy.py) use separate injection code. |
| `handoff.lake` | `--seed 7 --p 3e-5 --strike-at 0` | The [controller upset trial](walking-lake-protected.md) is an additional RTL intervention. |

The simulator uses seeds for program choices, noise and station samples. Stim draws can change with machine or version. The gallery replays the archived physical and decoder records for exact comparison. The [recorder](../php/walk_lake_view.py) and [gate recorder](../php/walk_lake_gate_record.py) replace research fixtures when explicitly invoked for recording. Use ordinary playback for inspection. See the [program guide](walking-lake-program.md) for a new circuit and [proof checklist](walking-lake-proof-checks.md) for deeper tests.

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
python3 -S -m php.walk_lake_view
python3 -S -m unittest -v tests.test_browser_engine
npm run test:browser
npm run movie
python3 -S -m php.release
~~~

The browser checks run a new paper simulation with network access disabled, then check walking playback, lab coordinates, fault and correction overlays, gate layers, local writes, responsive layout and binary downloads. Use `npm run preview` to replace the tracked README screenshot. The movie command writes `build/direct.mp4`, a capture record and temporary PNG frames in a new subdirectory of `build/`.

The [packager](../php/release.py) compares both pages with fresh renders, checks every program, and binds the clip to the viewer, capture script and video digest. It writes `build/processor-demo.zip` with the two offline pages, five input files, clip, guide, license, credits, citation and a manifest. Only the named files enter the ZIP. The manifest identifies the packaging checkout separately from the earlier archived experiments. Original recording commit IDs are unavailable for the pre-Git records. The manifest includes their content hashes, seeds, interventions and solver profiles.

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
