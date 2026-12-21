"""Circuit input. As in §3.2, registers, layers and ticks are zero based."""

from dataclasses import dataclass
from typing import NamedTuple


class Gate(NamedTuple):
    op: str
    a: int
    b: int | None = None

    @property
    def targets(self) -> tuple[int, ...]:
        return (self.a,) if self.b is None else (self.a, self.b)

    def __str__(self):
        return " ".join(map(str, (self.op, *self.targets)))


ARITY = {**dict.fromkeys("H T S X Z M RESET".split(), 1),
         **dict.fromkeys("CS CZ CX SWAP".split(), 2)}


@dataclass(frozen=True)
class Circuit:
    n: int
    gates: tuple[Gate, ...]

    def __post_init__(self):
        if self.n < 1:
            raise ValueError("QUBITS must be positive")
        for gate in self.gates:
            if ARITY.get(gate.op) != len(gate.targets):
                raise ValueError(f"unsupported instruction or wrong arity: {gate}")
            if gate.a == gate.b or not all(0 <= i < self.n for i in gate.targets):
                raise ValueError(f"expected distinct qubits in [0, {self.n}): {gate}")

    @classmethod
    def parse(cls, source: str):
        n = None
        gates = []
        for line_no, line in enumerate(source.splitlines(), start=1):
            words = line.partition("#")[0].upper().split()
            if not words:
                continue
            op, *args = words
            try:
                indices = [int(x) for x in args]
                if n is None:
                    if op != "QUBITS" or len(indices) != 1:
                        raise ValueError("start with QUBITS <count>")
                    n = indices[0]
                elif op in ARITY and len(indices) == ARITY[op]:
                    gates.append(Gate(op, *indices))
                else:
                    raise ValueError(f"unknown instruction or wrong arity: {line.strip()}")
            except ValueError as e:
                raise ValueError(f"line {line_no}: {e}") from e
        if n is None:
            raise ValueError("missing QUBITS <count>")
        return cls(n, tuple(gates))
