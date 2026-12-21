"""Build the selected replays and verify all decision cuts without future hits."""

import json
from pathlib import Path

import stim

from .walk_pair import Run


def check_memory(run):
    """Withhold the three-hit pattern from the full record and decode again.

    The two physical faults in the regression test have zero joint sign.
    Removing this contribution therefore leaves the sign word unchanged.
    """
    index, gate = run.segments[30]
    assert gate == "WAIT"
    tape = run.tape
    triple = {(index, i) for i in (24977, 24980, 25216)}
    assert triple <= tape.hits
    assert {tape.raw(v) for v in triple} == {(3464, 1, 22), (3464, 2, 21), (3465, 1, 20)}
    original = tape.solve()
    tape.hits -= triple
    try:
        alternate = tape.solve()
    finally:
        tape.hits.update(triple)
    assert not alternate.pending
    assert alternate.word ^ original.word == 32 << (14 * index)


def record(key, title, seed, focus, note, fault=None, p=1e-4, policy="guard"):
    run = Run(7, p, seed, fault=fault, policy=policy)
    result = run.execute(record=True, verify=True)
    if result["exhausted"] or result["pending"]:
        raise ValueError("recording did not finish")
    if key == "memory":
        check_memory(run)
    result.update(id=key, title=title, focus=focus, note=note)
    print(
        key,
        result["checked"],
        result["hit_count"],
        result["stages"],
        result["fidelity"],
        flush=True,
    )
    return result


def examples():
    launch = 35 * 112 - 16
    seam = record(
        "seam",
        "One extra seam fault",
        100,
        launch + 1,
        "A forced YY after one cross-ring CNOT is added to the background run.",
        fault="YY",
    )
    background = record(
        "noise",
        "Background only",
        100,
        launch + 1,
        "Same sampled gates and readouts as the seam example, without the added fault.",
    )
    retry = record(
        "retry",
        "Reject and retry",
        323,
        34 * 112,
        "The first batch fails its check under sampled noise. All five registers keep walking.",
    )
    memory = record(
        "memory",
        "Memory error",
        1012,
        30 * 112 + 104,
        "At comparison 3464 the filter starts pairing the wrong hits. A radius-2 repair leaves a logical Z on D0.",
        p=3e-5,
    )
    repair = record(
        "repair",
        "Same hits, two faults",
        1012,
        memory["focus"],
        "The decoder checks a two-fault explanation before committing. The first hit stands alone and the last two pair.",
        p=3e-5,
        policy="pairs",
    )
    assert memory["hits"] == repair["hits"] and memory["attempts"] == repair["attempts"]
    assert repair["fidelity"] > 1 - 1e-9 and repair["residual"] == 0
    assert any(
        b["at"] == 3476
        and b["r"] == 0
        and [repair["hits"][i] for i in b["hits"]] == [[3464, 2, 44], [3464, 4, 42], [3465, 2, 40]]
        for b in repair["boxes"]
    )
    pair = sorted(set(map(tuple, seam["hits"])) ^ set(map(tuple, background["hits"])))
    assert pair == [(launch + 1, 66, 30), (launch + 1, 66, 32)]
    assert seam["raw"] != background["raw"] and seam["decision"] == background["decision"]
    assert any(
        b["selector"] and [tuple(seam["hits"][h]) for h in b["hits"]] == pair for b in seam["boxes"]
    )
    assert [a["syndrome"] for a in retry["attempts"]] == [11, 0]
    assert all(r["fidelity"] > 1 - 1e-9 for r in (seam, retry, background))
    assert memory["residual"] == 32 and memory["fidelity"] == 0
    return dict(stim=stim.__version__, runs=[seam, retry, background, memory, repair])


if __name__ == "__main__":
    Path("docs/walk-pair-traces.json").write_text(
        json.dumps(examples(), allow_nan=False, separators=(",", ":")) + "\n"
    )
