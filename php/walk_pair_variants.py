"""Record alternate off-board programs driving the same two-ring hardware."""

from hashlib import sha256
from pathlib import Path

from .walk_pair_grid import backend
from .walk_pair_online import Coupled
from .walk_pair_program import EARLY, JUST_IN_TIME
from .walk_pair_rtl import save
from .walk_pair_terms import terms

ARCHIVE = Path(__file__).resolve().parents[1] / "docs/walk-pair-variants.json"
VARIANTS = {
    "on-pass": (
        JUST_IN_TIME,
        "Program · CX on acceptance",
        "CHECK controls the outward CNOT. A rejected batch leaves D4 in its input basis.",
        34 * 112,
    ),
    "early": (
        EARLY,
        "Program · CX at startup",
        "The first lap computes the parity. On rejection the controller jumps to a different routine that preserves it.",
        0,
    ),
}


def finish(key, result, trace, lines, raw):
    if result["exhausted"]:
        raise ValueError(f"{key} exhausted the attempt budget before delivery")
    _, title, note, focus = VARIANTS[key]
    result.update(id=key, title=title, note=note, focus=focus)
    trace = dict(trace, id=key, simulator=backend(), sensorSha256=sha256(raw.encode()).hexdigest())
    trace.pop("pins")
    trace["terms"] = terms(result, raw, lines)
    result["rtl"]["stream"] = trace
    return result


def record(key):
    trial = Coupled(7, 2e-4, 4024, program=VARIANTS[key][0])
    result = trial.run(retain_inputs=True)
    return finish(key, result, trial.verified, trial.trace, "".join(trial.records))


if __name__ == "__main__":

    save(ARCHIVE, dict(runs=[record(key) for key in VARIANTS]))
    print(ARCHIVE)
