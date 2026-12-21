"""Compile the wire stream into signed moving circuits, including lap joins.

Compile measurement XORs from the actual station stream, independently of
the source-level instruction. A second check compares the resulting map
with the requested gates. There are no per-address measurement templates.
"""

from dataclasses import dataclass

from .walk_address import N, REGISTERS, SLOTS, Op, compile_program, decode
from .walk_drive import Drive, Window


def windows(d, stream):
    if type(d) is not int or d < 3 or d % 2 == 0:
        raise ValueError("need an odd distance of at least three")
    if not stream or len(stream) % 14:
        raise ValueError("need complete laps")
    for cursor in range(0, len(stream), 14):
        packet = stream[cursor : cursor + 14]
        for byte, win in zip(packet[:-1], decode(packet), strict=True):
            yield Op(byte >> 3), byte & 7, win
        yield Op.WALK, 0, Window(rounds=N * (2 * d + 2) - SLOTS * d)


def symbolic(d, stream):
    """Transport ten independent frame variables plus local parity/read labels.

    A transfer across a ZZ seam contributes X^parity Z^read. On a vertical
    XX seam the two exponents interchange. Ordinary walking contributions
    are included by walk_tile in the local readings and final representatives.
    """
    frames = {i: ({i}, {5 + i}) for i in REGISTERS}
    specs = []
    split = None
    for t, (op, i, w) in enumerate(windows(d, stream)):
        if w.rounds is not None:
            if set(frames) != set(REGISTERS) or split is not None:
                raise ValueError("unfinished lap")
            specs.append(([], {}, {}, w.rounds))
            continue
        joins = [(a, b, (t, a, "seam")) for a, b in w.joins]
        reads = {s: (basis, (t, s, "read")) for s, basis in w.read.items()}

        # The rectangular tile indexes its lower row immediately after
        # the five occupied columns, while the physical ring has seven.
        def local(s):
            return s if s < N else s - N + len(REGISTERS)

        specs.append(
            (
                [(local(a), local(b), key) for a, b, key in joins],
                {local(s): b for s, b in w.prep.items()},
                {local(s): v for s, v in reads.items()},
            )
        )

        if split is not None:
            target, start, middle = split
            if middle is None:
                if op not in (Op.JOIN_LEFT, Op.JOIN_RIGHT) or target not in reads:
                    raise ValueError("expected ZZ at the split target")
                control = 2 * i + 1 - target
                split = target, start, (control, joins[0][2], reads[target][1])
            else:
                if op != Op.UP or i != target:
                    raise ValueError("expected XX lift to finish the CNOT")
                control, zz, xread = middle
                xc, zc = frames[control]
                xt, zt = frames[target]
                frames[control] = xc, zc ^ zt ^ {xread}
                frames[target] = xt ^ xc ^ {zz, reads[i + N][1]}, zt ^ {start, joins[0][2]}
                split = None
        elif op == Op.SPLIT:
            if i not in frames or i + N in frames:
                raise ValueError("cannot split target")
            split = i, joins[0][2], None
        elif op in (Op.JOIN_RIGHT, Op.JOIN_LEFT):
            raise ValueError("missing split")
        else:
            for a, b, seam in joins:
                src, dst = (a, b) if a in reads else (b, a)
                if dst in frames or src not in frames:
                    raise ValueError("invalid transfer")
                x, z = frames.pop(src)
                read = reads[src][1]
                dx, dz = (read, seam) if b - a == N else (seam, read)
                frames[dst] = x ^ {dx}, z ^ {dz}

    equations = [frames[i][k] for k in (0, 1) for i in REGISTERS]
    masks = tuple(sum(1 << v for v in eq if isinstance(v, int)) for eq in equations)

    def correction(records):
        out = {}
        for k, eq in enumerate(equations):
            sign = set()
            for term in eq:
                if not isinstance(term, int):
                    sign ^= records[term]
            out[k % 5, "XZ"[k // 5]] = sign
        return out

    return specs, masks, correction


def expected(program):
    """Independent Heisenberg/Pauli oracle for a source-level gate list."""
    rows = [1 << i for i in range(10)]
    for kind, a, b in program:
        if kind == "CX":
            rows[b] ^= rows[a]
            rows[5 + a] ^= rows[5 + b]
        elif kind == "SWAP":
            for offset in (0, 5):
                i, j = a + offset, b + offset
                rows[i], rows[j] = rows[j], rows[i]
        else:
            raise ValueError("unknown gate")
    return tuple(rows)


@dataclass
class Circuit:
    d: int
    stream: bytes
    masks: tuple
    tile: object

    def apply(self, frame):
        """Carry a pending Pauli through the whole stream in slot order."""
        return sum(((frame & row).bit_count() & 1) << k for k, row in enumerate(self.masks))

    def audit(self):
        """Compare every gate on every wire with the independent mask drive."""
        from .walk_circuit import emit_round
        import stim

        drive = Drive(self.d, slots=N, live=REGISTERS)
        ids = {tuple(xy): i for i, xy in self.tile.circuit.get_final_qubit_coordinates().items()}

        # Keep order within the six layers immaterial. Compare sets of
        # directed pairs and measured/reset sites, including physical bases.
        def layers(c):
            slot = []
            for op in c:
                if op.name == "TICK":
                    if slot:
                        yield frozenset(slot)
                    slot = []
                elif op.name in ("CX", "R", "RX", "M", "MX"):
                    wires = [u.value for u in op.targets_copy()]
                    if op.name == "CX":
                        slot.extend(
                            ("CX", a, b) for a, b in zip(wires[::2], wires[1::2], strict=True)
                        )
                    else:
                        slot.extend((op.name, a) for a in wires)
            if slot:
                yield frozenset(slot)

        peak = reports = 0
        reference = layers(self.tile.circuit)
        for _, _, win in windows(self.d, self.stream):
            for f in drive.run(win):
                f.check(drive.width, drive.height)
                peak = max(peak, len(f.active))
                reports = max(reports, len(f.step.measure))
                c = stim.Circuit()
                emit_round(c, ids, f.step)
                if any(next(reference, None) != part for part in layers(c)):
                    raise ValueError(f"wire mismatch in comparison {f.t}")
        if next(reference, None) is not None or drive.live != frozenset(REGISTERS):
            raise ValueError("incomplete replay")
        return dict(peak=peak, reports=reports, comparisons=drive.t, flows=len(self.tile.flows))


def replay(d, stream):
    from .walk_tile import _compile

    specs, masks, correction = symbolic(d, stream)

    def outputs(i, b):
        shift = 5 if b == "Z" else 0
        return tuple(k for k in REGISTERS if (masks[shift + k] >> (shift + i)) & 1)

    tile = _compile(
        d,
        labels="ABCDE",
        windows=specs,
        correction=correction,
        outputs=outputs,
        circumference=N * (2 * d + 2),
    )
    return Circuit(d, stream, masks, tile)


def compile_checked(d, program):
    program = tuple(program)
    c = replay(d, compile_program(program))
    if c.masks != expected(program):
        raise ValueError("packet action does not match the source program")
    return c
