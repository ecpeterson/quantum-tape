"""Check each local serial schedule through signed gates at several distances."""

import argparse
import json
from pathlib import Path

import stim

from .walk_address import gates
from .walk_address_circuit import compile_checked

ROOT = Path(__file__).resolve().parents[1]


def audit(d, gate):
    circuit = compile_checked(d, [gate])
    record = circuit.audit()
    active = sum(bool(k) for k in circuit.stream[:-1])
    return dict(
        d=d,
        gate=gate,
        packet=circuit.stream.hex(" "),
        surgery=active * d,
        memory=record["comparisons"] - active * d,
        **record,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-d", type=int, choices=(3, 5, 7))
    args = parser.parse_args()
    for d in [args.d] if args.d else (3, 5, 7):
        result = dict(stim=stim.__version__, rows=[])
        for gate in gates():
            row = audit(d, gate)
            result["rows"].append(row)
            print(row, flush=True)
        (ROOT / "docs" / f"walk-address-{d}.json").write_text(json.dumps(result, indent=2) + "\n")
