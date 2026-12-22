"""Programs in the walking processor gallery. No simulation packages required."""

from pathlib import Path

from .walk_lake_program import (
    Clifford, Image, Readout, compile_auto_t, compile_h, compile_parity_t,
    compile_phase, pack_sequence,
)


def interference():
    """Copy D2 onto both recycled slots and undo the copies before readout."""
    copy = (("CX", 2, 3), ("CX", 3, 4))
    return (
        compile_h(2),
        *compile_auto_t(2),
        Clifford(copy),
        compile_phase(4, inverse=True),
        Clifford(tuple(reversed(copy))),
        Readout(4),
    )


def programs():
    return {
        "direct-raw": compile_parity_t(raw=True, direct=True),
        "direct-factory": compile_parity_t(direct=True),
        "conditional": compile_auto_t(2),
        "reuse": interference(),
        "handoff": (Image.bind(limit=3),),
    }


def compile_examples():
    return {
        name: pack_sequence(op.to_bytes() for op in ops)
        for name, ops in programs().items()
    }


# Order, display names and the simulation controls are independent of the
# program. In particular the five handoff experiments load identical bytes.
REFERENCE = (
    ("dirRaw", "direct-raw", "Direct T · raw injection"),
    ("dirRetry", "direct-factory", "Direct T · factory retry"),
    ("auto01", "conditional", "Conditional basis · two CNOTs"),
    ("reuse", "reuse", "Reuse · inverse and readout"),
    ("pass", "handoff", "Handoff · reference"),
    ("burst", "handoff", "Handoff · three X faults"),
    ("retry", "handoff", "Handoff · controller upset"),
    ("busy", "handoff", "Handoff · high noise failure"),
)


GALLERY = (("carry", "handoff", "Two reset faults · L1 correction"), *REFERENCE)

# The original single-request handoff logs predate the wire field.
# Run.execute binds limit=3, then RTLRun._execute sends this envelope.
HANDOFF_WIRE = "a0502d00224cc0800009040400117ecdf0a9"


def gallery(saved=None):
    from .walk_lake_flyby_archive import attach
    from .walk_lake_flyby_view import recordings, validate
    from .walk_lake_view import CHUNK

    runs = recordings() if saved is None else saved["runs"]
    selected = []
    for (key, program, title), r in zip(GALLERY, runs, strict=True):
        if key != r["id"] or program != r["example"]:
            raise ValueError("unexpected forward gallery entry")
        validate(r)
        selected.append(dict(r, title=title))
    attach(selected)
    return dict(chunk=CHUNK, runs=selected, handoffListing=list(programs()["handoff"][0].listing()))


def write_examples(folder):
    folder.mkdir(exist_ok=True, parents=True)
    for name, wire in compile_examples().items():
        (folder / f"{name}.lake").write_bytes(wire)


if __name__ == "__main__":
    write_examples(Path("build/programs"))
    for name, ops in programs().items():
        print(f"{name}.lake")
        for op in ops:
            print(*op.listing(), sep="\n")

