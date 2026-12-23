"""Programs in the walking processor gallery. No simulation packages required."""

from pathlib import Path
from zlib import crc32

from .walk_lake_program import (
    Clifford, Image, Readout, compile_auto_t, compile_h, compile_parity_t,
    compile_phase, pack_sequence,
)


def interference(*, direct=False, use_copy=False):
    """Copy D2 onto both recycled slots and undo the copies before readout.

    The T injection returns D3 and D4 to zero. On the support of the state
    after the two CXs, D2, D3 and D4 have identical Z labels. Therefore a
    phase on D4 acts exactly like one on D2, including on a superposition.
    Selecting D4 avoids the outward and return SWAPs. Neither continuation
    inspects the injection's local measurement records.
    """
    if type(use_copy) is not bool:
        raise ValueError("expected a boolean use_copy flag")
    copy = (("CX", 2, 3), ("CX", 3, 4))
    return (
        compile_h(2),
        *compile_auto_t(2, direct=direct),
        Clifford(copy),
        compile_phase(1 << (4 if use_copy else 2), inverse=True),
        Clifford(tuple(reversed(copy))),
        Readout(4),
    )


def programs(*, optimized=False):
    """Optimize reuse on request. Keep conditional as the two-CNOT control."""
    return {
        "direct-raw": compile_parity_t(raw=True, direct=True),
        "direct-factory": compile_parity_t(direct=True),
        "direct-cultivated": compile_parity_t(supply="cultivated", direct=True),
        "conditional": compile_auto_t(2),
        "reuse": interference(direct=optimized, use_copy=optimized),
        "handoff": (Image.bind(limit=3),),
    }


def compile_examples(*, optimized=False):
    return {
        name: pack_sequence(op.to_bytes() for op in ops)
        for name, ops in programs(optimized=optimized).items()
    }


def fixed_programs():
    t = compile_parity_t(supply="cultivated", direct=True, limit=3)
    inverse = compile_parity_t(supply="cultivated", direct=True, inverse=True, limit=3)
    return {"tht": (*t, compile_h(2), *inverse), "train": t * 4}


def pack_fixed(ops):
    """Offline encoding for the two B examples. Checked against Schedule.pack."""
    body = bytes((0xB0 | (len(ops) - 1), 0xF5)) + b"".join(op.to_bytes() for op in ops)
    return body + crc32(body).to_bytes(4, "big")


def public_examples():
    return {
        **compile_examples(),
        **{"fixed-y-" + name: pack_fixed(ops) for name, ops in fixed_programs().items()},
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


CULTIVATION = (
    ("cult", "direct-cultivated", "Direct T · cultivation"),
    ("cultRetry", "direct-cultivated", "Direct T · cultivation retry"),
)
# The continuous tapes precede the reset-fault example. The switched
# loops add that example, and only the forward port supports cultivation.
CARRY = ("carry", "handoff", "Two reset faults · L1 correction")
GALLERY = (CARRY, *REFERENCE)
FORWARD_GALLERY = (CARRY, *CULTIVATION, *REFERENCE)

# The original single-request handoff logs predate the wire field.
# Run.execute binds limit=3, then RTLRun._execute sends this envelope.
HANDOFF_WIRE = "a0502d00224cc0800009040400117ecdf0a9"


def gallery(saved=None):
    from .walk_lake_flyby_archive import attach
    from .walk_lake_flyby_view import recordings, validate
    from .walk_lake_view import CHUNK

    from .walk_lake_flyby_archive import attach_pipeline
    from .walk_lake_pipeline_view import recordings as b_recordings, validate as validate_b

    if saved is None:
        runs, fixed = recordings(), b_recordings()
    else:
        runs = [r for r in saved["runs"] if "pipeline" not in r]
        fixed = [r for r in saved["runs"] if "pipeline" in r]
        if [r["id"] for r in fixed] != list(fixed_programs()):
            raise ValueError("unexpected fixed-Y gallery entries")
        for r in fixed:
            validate_b(r)
    selected = []
    for (key, program, title), r in zip(FORWARD_GALLERY, runs, strict=True):
        if key != r["id"] or program != r["example"]:
            raise ValueError("unexpected forward gallery entry")
        validate(r)
        selected.append(dict(r, title=title))
    attach(selected)
    attach_pipeline(fixed)
    selected.extend(fixed)
    return dict(chunk=CHUNK, runs=selected, handoffListing=list(programs()["handoff"][0].listing()))


def write_examples(folder, *, optimized=False):
    folder.mkdir(exist_ok=True, parents=True)
    images = compile_examples(optimized=True) if optimized else public_examples()
    for name, wire in images.items():
        (folder / f"{name}.lake").write_bytes(wire)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--optimized", action="store_true",
        help="compile reuse with direct T and the D4 copy into build/programs-optimized",
    )
    args = parser.parse_args()
    folder = Path("build/programs-optimized" if args.optimized else "build/programs")
    write_examples(folder, optimized=args.optimized)
    listing = programs(optimized=args.optimized)
    if not args.optimized:
        listing.update({"fixed-y-" + key: ops for key, ops in fixed_programs().items()})
    for name, ops in listing.items():
        print(f"{name}.lake")
        for op in ops:
            print(*op.listing(), sep="\n")

