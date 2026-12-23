"""Verify and package the offline demos. See docs/reproduction.md."""

import hashlib
import json
import platform
import re
from pathlib import Path
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from . import browser_runtime, experiments, viewer, walk_lake_view
from .walk_lake_flyby_view import RECORDING_TIMING
from .walk_lake_gallery import gallery, public_examples as compile_examples
from .walk_lake_physical import _identity

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
VIDEO = "direct.mp4"
NOTICES = ("LICENSE", "CITATION.cff", "NOTICE.md", "docs/msc-ls-LICENSE.txt")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def source():
    """Identify a checkout without assuming a Git repository or a clean HEAD."""
    state = dict(head=None, modified=None)
    if (ROOT / ".git").exists():
        def git(*args):
            return subprocess.run(
                ["git", *args], cwd=ROOT, capture_output=True, text=True, check=False
            ).stdout.strip()

        state.update(head=git("rev-parse", "--verify", "HEAD") or None,
                     modified=bool(git("status", "--porcelain")))
    # Hash the implementation and replay records even before a first commit.
    files = set()
    for pattern in ("php/**/*", "rtl/**/*", "examples/*", "docs/walk-lake*.json",
                    "requirements-walk*.txt", "package*.json"):
        files.update(p for p in ROOT.glob(pattern)
                     if p.is_file() and "__pycache__" not in p.parts and p.name != ".DS_Store")
    hashes = {str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in sorted(files)}
    state["implementation_sha256"] = digest(json.dumps(hashes, sort_keys=True).encode())
    state["replay_archives"] = {k: v for k, v in hashes.items() if k.startswith("docs/")}
    return state


def describe(r):
    """Record the experiment controls separately from the serial program."""
    info = {k: r[k] for k in (
        "id", "title", "seed", "d", "p", "phase", "burst", "stress", "input_label",
        "seed_strikes", "faults", "hits", "terminal", "ticks", "released", "residual",
        "expected", "fidelity", "mid", "known",
    ) if k in r}
    port = r["flyby"]
    gates = port["gates"]
    # Bind the event record to the actual program, lab geometry and
    # sampled physical faults, including waits selected by the sequencer.
    stimulus = (_identity(r), r["binary"], port["lengths"], port["apertures"], r["physical"])
    evidence = ("frames", "joints", "mapped", "station")
    if "pipeline" in r:
        evidence = ("expanded",)
        stimulus += (r["data_phase"], r["receiver"], r["pipeline"])
        info.update(receiver=r["receiver"], data_phase=r["data_phase"],
                    pipeline=r["pipeline"])
    if "cultivation" in r:
        # The cold station runs before the walking source exists. Its rejected
        # attempts, physical faults and reports would escape the walking hash.
        c = r["cultivation"]
        stimulus += (c,)
        info["cultivation"] = dict(
            decision="reject-any-detector", layers=len(c["gates"]), reports=len(c["taps"]),
            detectors=len(c["detectors"]),
            attempts=[{k: a[k] for k in (
                "request", "attempt",
                "start", "stop", "accepted", "frame", "fired", "faults", "residual"
            ) if k in a} for a in c["attempts"]],
        )
    info.update(
        timing=r.get("timing", RECORDING_TIMING),
        supply=r.get("supply", "raw" if r.get("raw") else "distilled"),
        program=f'programs/{r["example"]}.lake',
        checks=r.get("checks", [a["syndrome"] for a in r.get("attempts", [])]),
        struck_source_ticks=[s["t"] for s in r["sources"] if s.get("strike")],
        controller_trial=r["station"].get("upset"),
        stimulus_sha256=digest(walk_lake_view.serialize(stimulus).encode()),
        replay_solver=r.get("replaySolver", "weighted"),
        gate_solver=r.get("gateSolver", "weighted" if r.get("direct") else None),
        gate_evidence={k: gates[k] for k in evidence},
        physical_panels=port["lengths"],
        deliveries=port["apertures"],
        alignment_rounds=sum(a["wait"] for a in port["apertures"]),
    )
    if "directed" in r:
        info["directed"] = r["directed"]
    return info


def check_video(meta, video, html, script):
    for key, data in (("viewer", html), ("script", script), ("video", video)):
        if meta[key] != digest(data):
            raise ValueError(f"stale {key} for {VIDEO}, rerun npm run movie")
    if (meta["recording"], meta["frames"], meta["fps"]) != ("dirRaw", 504, 12):
        raise ValueError("unexpected capture or duration")


def guide():
    text = (ROOT / "docs/gallery.md").read_text()
    text = text[text.index("\n## ") + 1:]
    def local_link(match):
        label, href = match.groups()
        if "walking-lake.html#" in href:
            return f"[{label}](walking-lake.html#{href.split('#', 1)[1]})"
        return label

    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", local_link, text)
    return """# Quantum Tape Machine

Open walking-lake.html to follow a local H between two T requests, or play direct.mp4 for a
42-second tour. Choose a recording at the top and download its input there
or find the same file under programs/. No server or network is required.
Open index.html for the separate Pattison–Haah–Preskill paper simulator.

For a side-by-side check, open the [pass](walking-lake.html#lake=cult&t=128&cam=lab)
and [retry](walking-lake.html#lake=cultRetry&t=128&cam=lab) at tick 128.
Both run programs/direct-cultivated.lake. Only the first releases F0 on this lap.

These research simulations use an ideal terminal probe. Compare raw injection,
15-to-1 distillation and cultivation. The cultivated runs use fast timing.
Their RTL station rejects a batch if any detector fires. Other recordings use
standard timing. The solver fields in manifest.json refer to the separate
station matching tasks. A bounded alternative to weighted matching can miss
a logical Z on D2 even with a clean seed and just three Y-reader faults.
The full source contains the reproducer in tests/test_walk_lake_reader_witness.py.
See manifest.json for seeds, selected faults, solver profiles and checksums.
Each cultivation fault lists the layer, site and Pauli. Numbering starts at
zero, with F7 sites first and F0 sites next. A rejected frame has no effect.
See NOTICE.md for attribution and docs/msc-ls-LICENSE.txt for the Apache
license covering the adapted cultivation circuit.

""" + text


def bundle():
    if not browser_runtime.PYODIDE.is_dir():
        raise ValueError("install the pinned Python runtime with npm ci first")
    files = {name: (ROOT / name).read_bytes() for name in NOTICES}
    files["START-HERE.md"] = guide().encode()
    paper = files["index.html"] = (BUILD / "index.html").read_bytes()
    if paper != viewer.render(experiments.gallery(seed=7)).encode():
        raise ValueError("rebuild the offline paper viewer with python -S -m php view --seed 7")
    saved = gallery()
    tape = files["walking-lake.html"] = walk_lake_view.OUT.read_bytes()
    if tape != walk_lake_view.render(saved).encode():
        raise ValueError("rebuild the gallery with python -S -m php.walk_lake_view")
    for name, expected in compile_examples().items():
        key = f"programs/{name}.lake"
        files[key] = (BUILD / key).read_bytes()
        if files[key] != expected:
            raise ValueError(f"stale program {key}")
    meta = json.loads((BUILD / (VIDEO + ".json")).read_text())
    files[VIDEO] = (BUILD / VIDEO).read_bytes()
    check_video(meta, files[VIDEO], tape, (ROOT / "examples/walk_lake_auto_movie.cjs").read_bytes())
    manifest = dict(
        schema=1, source=source(), capture=meta, paper_seed=7,
        packaging=dict(python=platform.python_version(), pyodide=browser_runtime.VERSION,
                       playwright=json.loads((ROOT / "node_modules/playwright/package.json")
                                             .read_text())["version"]),
        circuit_requirements=(ROOT / "requirements-walk.txt").read_text().splitlines(),
        randomness="Recorded simulation. Python and circuit samplers are seeded. "
                   "Use the archived stimuli for exact playback across platforms.",
        boundary="RTL control, cultivation decisions, moving decoder and frame feedback. "
                 "Software models the quantum circuit, noise and station matching. "
                 "Ideal terminal probe. No placed hardware timing.",
        recordings=[describe(r) for r in saved["runs"]],
        sha256={k: digest(v) for k, v in files.items()},
    )
    files["manifest.json"] = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode()
    return files


def write(files, path):
    # Explicit entries only. Keep other experiments and local build products out.
    with ZipFile(path, "w") as archive:
        for name, data in sorted(files.items()):
            entry = ZipInfo(name)
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=6)
    with ZipFile(path) as archive:
        expected = json.loads(archive.read("manifest.json"))["sha256"]
        actual = {k: digest(archive.read(k)) for k in archive.namelist() if k != "manifest.json"}
        if expected != actual:
            raise ValueError("demo checksum mismatch")


if __name__ == "__main__":
    output = BUILD / "processor-demo.zip"
    write(bundle(), output)
    print(f"{digest(output.read_bytes())}  {output}")
