"""Logical contact schedules and packet signs for the two-ring experiment.

F/W are the factory rows, D/V the computer rows. Each active window expands
into separate preparation, contact and retirement layers. The physical
scheduler supplies motion, guard intervals and the T and Y sources.

An addressed CX or SWAP uses D0..D4 and V0..V4, leaving D5 available to
the Bell port. H4 borrows D5 and V4 outside the factory cycle. The string
"CX" still means CX(0,4). "HOLD" walks F0..F4 while the computer continues,
and "EMPTY" has no live factory slots. A terminal Readout consumes D0..D4
in one layer, with a separate X/Z basis choice per wire. Measure retires
one data patch and prepares a new lifetime in its place. TAKE replaces
D4 with the accepted state from D5. LOCAL_H takes D3,D4 after a
direct T reset, uses D3 and V2 for Y launches, and returns D3,D4 in Z+.

For each name we compile the old instrument's signed Pauli flows against the
new ordering of the elementary meters once, off board. Runtime transport is
just XOR of the selected columns. No detector data enters the compiler.
"""

from collections import defaultdict
from functools import cache

import stim

from .walk_address import decode
from .walk_drive import Window
from .walk_faults import _effects
from .walk_lake_program import CX04, H4, ROUTE_PACKETS, Measure, Readout
from .walk_program import DATA, DOCK, SLOTS, split_action, start_slots, windows
from .walk_ring_port import schedule as bell_windows

_ROWS = "FWDV"
_FIX = ("FIX0", "FIX1")
DIRECT = ("DIR0", "DIR1")
PARITY = ("PAR0", "PAR1", *DIRECT)
LOCAL_H = "LOCAL_H"
_COMPUTER = ("WAIT", "CX", "TAKE", LOCAL_H, *_FIX, *PARITY)


def _slot(i, row=0):
    return _ROWS[row + i // SLOTS] + str(i % SLOTS)


def _index(q):
    return SLOTS * _ROWS.index(q[0]) + int(q[1])


def _factory(name):
    return {"T+Y": "T", "WAIT_OUT": "WAIT", "HOLD": "WAIT"}.get(name, name)


def _check_gate(gate):
    if type(gate) is not tuple or len(gate) != 3:
        raise ValueError("expected a (kind, a, b) gate")
    kind, a, b = gate
    if type(kind) is str and type(a) is int and type(b) is int and gate == H4:
        return
    if type(kind) is not str or kind not in ("CX", "SWAP"):
        raise ValueError("expected CX, SWAP or H4")
    if any(type(i) is not int or i not in DATA for i in (a, b)) or a == b:
        raise ValueError("need two distinct registers in 0..4")


def _computer(name):
    if isinstance(name, str):
        return name in _COMPUTER
    if isinstance(name, Measure):
        if name.when is not None:
            raise ValueError("resolve the conditional basis before scheduling")
    elif not isinstance(name, Readout):
        _check_gate(name)
    return True


def carry_gate(gate, frame):
    """Conjugate an incoming frame (X in bits 0..4, Z in 5..9) by a tuple gate."""
    _check_gate(gate)
    if type(frame) is not int or not 0 <= frame < 1024:
        raise ValueError("expected a ten-bit frame")
    kind, a, b = gate
    if gate == H4:
        change = ((frame >> 4) ^ (frame >> 9)) & 1
        return frame ^ (change << 4) ^ (change << 9)
    if kind == "SWAP":
        # Compare the X and Z bits at the two slots in parallel.
        change = ((frame >> a) ^ (frame >> b)) & (1 | 1 << 5)
        return frame ^ (change << a) ^ (change << b)
    # X follows the control to the target. Z follows the reverse direction.
    x = (frame >> a) & 1
    z = (frame >> (5 + b)) & 1
    return frame ^ (x << b) ^ (z << (5 + a))


def inputs(name):
    """Occupied slots at entry. A T seed becomes live at its own prep."""
    if _computer(name):
        return tuple(_slot(i, 2) for i in DATA) + (
            ("D5",) if name in (*_FIX, "TAKE") else ()
        )
    if name == "EMPTY":
        return ()
    if name == "LAND4":
        return ("F0", "D4")
    if name == "PORT":
        return ("F0",)
    op = _factory(name)
    slots = start_slots(op, "CHECK" if name == "WAIT_OUT" else "")
    if split_action(op)[0] in ("S", "DUMP"):
        slots = (*slots, DOCK)
    return tuple(_slot(i) for i in slots)


def _windows(name):
    # Only the window order is used. All three generators have the same
    # discrete operations at every distance, even when durations differ.
    if isinstance(name, Readout):
        yield Window(read={i: "ZX"[name.x_mask >> i & 1] for i in DATA})
    elif isinstance(name, Measure):
        yield Window(read={name.wire: name.basis})
        yield Window(prep={name.wire: name.reset})
    elif name == "TAKE":
        # Retire the scratch lifetime before teleporting D5 onto a fresh
        # |+> in D4. The ZZ and X outcomes supply the X and Z byproducts.
        yield Window(read={4: "Z"})
        yield Window(((4, DOCK),), prep={4: "X"}, read={DOCK: "X"})
    elif name == H4:
        # Consume a freshly launched Y+ on each leg. The middle joint
        # uses the north-south X orientation of the same CSS patch.
        for site, basis in ((DOCK, "X"), (SLOTS + 4, "Z"), (DOCK, "X")):
            yield Window(((4, site),), read={site: basis}, load=(site,))
    elif name == "PORT":
        yield from bell_windows()
    elif isinstance(name, tuple) or name == "CX":
        gate = CX04 if name == "CX" else name
        if gate[0] == "SWAP" and gate[1] > gate[2]:
            gate = ("SWAP", gate[2], gate[1])
        yield from decode(ROUTE_PACKETS[gate])
    elif name in _FIX:
        from .walk_pair_consumer import schedule

        yield from schedule(7, int(name[-1]))
    elif name != "EMPTY":
        yield from windows(7, _factory(name))


def steps(name, *, packed=False):
    """Ordered layers of disjoint ('prep'|'join'|'read', axis, *slots).

    Joins run west to east (ZZ, including W6 to W0) or north to south
    (XX). FIX0 and FIX1 begin with the same ZZ, X read and Y launch.
    The first ZZ gives their selector. Pure memory returns no layers.
    """
    if name == "LAND4":
        # Retire the old D4 during W0/W6 preparation. The W5 and D4
        # births move together into the W6/W0 split guard. The contact
        # order and Pauli signs of the rest of PORT are unchanged.
        prep, (local, _), joints, reads = steps("PORT")
        return [
            [*prep[:2], ("read", "Z", "D4")],
            [local],
            [("prep", "Z", "W5"), ("prep", "Z", "D4")],
            [("join", "X", "W5", "D4")],
            joints, reads,
        ]
    if name == LOCAL_H:
        # D4 is the vacant downstream runway for a D3 launch. The
        # input pair is known scratch. Never infer this from a slot ID.
        layers = [[("read", "Z", "D3"), ("read", "Z", "D4")]]
        for q, joint, read in (("D3", "Z", "X"), ("V2", "X", "Z"), ("D3", "Z", "X")):
            layers.extend([
                [("prep", "Y", q)], [("join", joint, "D2", q)], [("read", read, q)]
            ])
        layers.append([("prep", "Z", "D3"), ("prep", "Z", "D4")])
        return layers
    if name in DIRECT:
        return [
            [("join", "Z", "D2", "D3")],
            [("join", "Z", "D3", "D4")],
            [("read", "X", "D3"), ("read", "Y" if name == "DIR1" else "X", "D4")],
            [("prep", "Z", "D3"), ("prep", "Z", "D4")],
        ]
    if name in PARITY:
        return [
            [("join", "Z", "D2", "D3")],
            [("join", "Z", "D3", "D4")],
            [("prep", "Y", "V4")],
            [("join", "X", "D4", "V4")],
            [
                ("read", "X", "D3"),
                ("read", "Z", "D4"),
                ("read", "Z" if name == "PAR1" else "X", "V4"),
            ],
            [("prep", "Z", "D3"), ("prep", "Z", "D4")],
        ]
    row = 2 if _computer(name) else 0
    result = []
    for win in _windows(name):
        if win.park is not None:
            result.append([("prep", "T", _slot(win.park, row))])
        # Factory Y was launched at the end of T+Y and is already live.
        if (name in _FIX or name == H4) and win.load:
            result.append([("prep", "Y", _slot(i, row)) for i in win.load])
        if win.prep:
            result.append([("prep", b, _slot(i, row)) for i, b in win.prep.items()])
        if win.joins:
            result.append(
                [
                    (
                        "join",
                        "X" if j == i + SLOTS else "Z",
                        _slot(i, row),
                        _slot(j, row),
                    )
                    for i, j in win.joins
                ]
            )
        if win.read:
            result.append([("read", b, _slot(i, row)) for i, b in win.read.items()])
    if name == "T+Y":
        result.append([("prep", "Y", "F5")])
    if packed and name in ("S+NARROW", "DUMP+NARROW"):
        # Slide the F5 read past the independent F0/F1 joint, and prepare
        # W2 alongside F1 before F1/W1. No operation crosses its own wire.
        def combine(i, j, moving):
            crossed = range(min(i, j), max(i, j) + 1)
            if (result[j] != [moving] or result[i][0][0] != moving[0]
                    or any(moving[2] in op[2:] for k in crossed if k != j
                           for op in result[k])):
                raise ValueError("incompatible factory schedule")
            result[i] = result[i] + result[j] if i < j else result[j] + result[i]
            del result[j]

        combine(5, 7, ("prep", "X", "W2"))
        combine(4, 2, ("read", "X", "F5"))
    return result


def fold_rows(name, layers):
    """Pairs sharing a split guard, enabled only with the data lane idle."""
    indices = set()
    if name in ("T+Y", "S+NARROW", "DUMP+NARROW", "S"):
        for i, (joint, read) in enumerate(zip(layers, layers[1:])):
            if joint[0][0] == "join" and read[0][0] == "read":
                if max(len(joint), len(read)) > 2 or any(b not in "ZX" for _, b, _ in read):
                    raise ValueError("unsupported shared guard")
                indices.update((i, i + 1))
    return indices


def physical_steps(name):
    """Issue an implicit Z birth as part of an eligible destructive read.

    The signed flow checker still sees the separate read and preparation
    in steps(). Only the hardware timing changes. V directly under each
    recycled slot is vacant in these templates, including V3 for PAR.
    """
    layers = steps(name)
    if name in DIRECT:
        slots = {"D3", "D4"}
    elif name in PARITY:
        slots = {"D3"}  # V4 is measuring the helper, D4 is an ordinary MZ
    elif isinstance(name, Measure) and name.basis in ("X", "Y") and name.reset == "Z":
        slots = {f"D{name.wire}"}
    else:
        return layers
    old, new = layers[-2:]
    if not all(
        ("prep", "Z", q) in new
        and any(op == "read" and b in ("X", "Y") and a == q for op, b, a in old)
        for q in slots
    ):
        raise ValueError("missing read/reset pair")
    if any("V" + q[1] in op[2:] for q in slots for layer in layers for op in layer):
        raise ValueError("occupied decoder bank during early reset")
    read = [(*op, "Z") if op[2] in slots else op for op in old]
    rest = [op for op in new if op[2] not in slots]
    return [*layers[:-2], read, *([rest] if rest else [])]


def outputs(name):
    """Occupied slots at exit, checking the same layers used for transport."""
    live = set(inputs(name))
    for layer in steps(name):
        busy = set()
        for op, _, *qs in layer:
            if busy.intersection(qs) or len(qs) != len(set(qs)):
                raise ValueError(f"{name} concurrent use of {qs}")
            busy.update(qs)
            if op == "prep":
                if live.intersection(qs):
                    raise ValueError(f"{name} overwrites {qs}")
                live.update(qs)
            elif not live.issuperset(qs):
                raise ValueError(f"{name} missing input to {op} on {qs}")
            elif op == "read":
                live.difference_update(qs)
    return tuple(sorted(live, key=_index))


def _flows(name):
    """Packet bit, preimage, image and sign of each logical flow."""
    if name == "EMPTY":
        return
    if name in PARITY:
        yield 10, [("Z", "D2"), ("Z", "D4")], [], False
        for i in range(3):
            q = "D" + str(i)
            yield i, [("Z", q)], [("Z", q)], False
            pre = [("X", q)]
            if i == 2:
                pre += [("X", "D3"), ("Y" if name in ("PAR1", "DIR1") else "X", "D4")]
            yield i + 5, pre, [("X", q)], i == 2 and name == "PAR1"
        return
    if name in ("PORT", "LAND4"):
        receiver = "D4" if name == "LAND4" else "D5"
        if name == "LAND4":
            yield 10, [("Z", "D4")], [], False
        for bit, b in enumerate("ZX"):
            yield bit, [(b, "F0")], [(b, receiver)], False
        return
    if isinstance(name, Readout):
        for i in DATA:
            yield i, [("ZX"[name.x_mask >> i & 1], _slot(i, 2))], [], False
        return
    if isinstance(name, Measure) or name == "TAKE":
        wire, basis = (name.wire, name.basis) if isinstance(name, Measure) else (4, "Z")
        yield 10, [(basis, _slot(wire, 2))], [], False
        for i in DATA:
            if i == wire and isinstance(name, Measure):
                continue  # the new patch has its own source or reset signs
            q = _slot(i, 2)
            source = "D5" if i == wire else q
            for b, bit in (("Z", i), ("X", i + 5)):
                yield bit, [(b, source)], [(b, q)], False
        return
    if _computer(name):
        if name in _FIX:
            yield 10, [("Z", "D4"), ("Z", "D5")], [], False
        kind, src, dst = name if isinstance(name, tuple) else ("CX", 0, 4)
        for i in DATA:
            for b, bit in (("Z", i), ("X", i + 5)):
                after = [(b, _slot(i, 2))]
                before = after.copy()
                if name in (H4, LOCAL_H):
                    # At zero meter outcomes the three rotations give
                    # Z H Z up to global phase. Both Pauli flows on the
                    # target acquire a minus sign and exchange axes.
                    if name == LOCAL_H and i in (3, 4):
                        continue
                    target = 4 if name == H4 else 2
                    if i == target:
                        before = [("X" if b == "Z" else "Z", _slot(i, 2))]
                    yield bit, before, after, i == target
                    continue
                if kind == "SWAP":
                    if i in (src, dst):
                        before = [(b, _slot(dst if i == src else src, 2))]
                elif name != "WAIT":
                    if (b, i) == ("Z", dst):
                        before.append(("Z", _slot(src, 2)))
                    if (b, i) == ("X", src):
                        before.append(("X", _slot(dst, 2)))
                # Conjugating X backwards through S gives -Y. Both
                # branches of the injection consume the D5 X result.
                negate = name == "FIX1" and ("X", "D4") in before
                if name in _FIX and ("X", "D4") in before:
                    if negate:
                        before.remove(("X", "D4"))
                        before.append(("Y", "D4"))
                    before.append(("X", "D5"))
                yield bit, before, after, negate
        return

    # Reuse the factory's open packet contract, including CHECK's four
    # destructive X reads. Leave the physical record lists empty since
    # we solve for the new logical meter lists below.
    op = _factory(name)
    slots = (0,) if name in ("WAIT_OUT", "ACCEPT", "REJECT") else DATA
    signs = defaultdict(list, {f"x{i}": [] for i in slots})
    for bit, old, _, new in _effects(op, signs, name == "T+Y"):
        yield (
            bit,
            [(b, _slot(i)) for b, i in old],
            [(b, _slot(i)) for b, i in new],
            False,
        )


def _compile(name, *, packed=False):
    # Validate before caching. For example, False and 0 are equal tuple keys.
    _computer(name)
    return _cached_compile(name, packed)


@cache
def _cached_compile(name, packed=False):
    def pauli(terms):
        p = stim.PauliString(len(_ROWS) * SLOTS)
        for b, q in terms:
            p[_index(q)] = b
        return p

    circuit = stim.Circuit()
    for layer in steps(name, packed=packed):
        for op, b, *qs in layer:
            # Leave the arbitrary T seed open. The compiler only needs
            # the Clifford part of its channel, including both seed Paulis.
            if b == "T":
                continue
            gate = {"prep": "R" + b, "join": "M" + b + b, "read": "M" + b}[op]
            circuit.append(gate, [_index(q) for q in qs])

    meters = [0] * circuit.num_measurements
    x = dict.fromkeys(outputs(name), 0)
    z = x.copy()
    for bit, old, new, negate in _flows(name):
        p, q = pauli(old), pauli(new)
        if negate:
            p = -p
        (indices,) = circuit.solve_flow_measurements([stim.Flow(input=p, output=q)])
        if indices is None or not circuit.has_flow(
            stim.Flow(input=p, output=q, measurements=indices)
        ):
            raise ValueError(f"{name} has no signed flow for packet bit {bit}")
        for j in indices:
            meters[j] ^= 1 << bit
        for b, slot in new:
            if b != "X":
                x[slot] ^= 1 << bit
            if b != "Z":
                z[slot] ^= 1 << bit
    if isinstance(name, Measure):
        # Only one signed flow leaves a stabilizer reset. A raw T port
        # has no Pauli stabilizer. Carry both physical discrepancy bits
        # at the live cut in either case so later repairs compose.
        slot = _slot(name.wire, 2)
        if name.reset != "T" and not circuit.has_flow(
            stim.Flow(output=pauli([(name.reset, slot)]))
        ):
            raise ValueError(f"{name} has no signed preparation flow")
        x[slot] = 1 << name.wire
        z[slot] = 1 << (name.wire + 5)
    if name in PARITY or name == LOCAL_H:
        for i in (3, 4):
            q = "D" + str(i)
            if not circuit.has_flow(stim.Flow(output=pauli([("Z", q)]))):
                raise ValueError("missing scratch reset")
            x[q], z[q] = 1 << i, 32 << i
    return tuple(meters), x, z


def columns(name, *, packed=False):
    """Meter masks in read/join order and X and Z masks by output slot."""
    meters, x, z = _compile(name, packed=packed)
    return meters, x.copy(), z.copy()


def packet(name, m, x, z, *, packed=False):
    """Fold local discrepancies into a walk_pair packet.

    Each m bit already includes the frame on the patches at measurement.
    x and z map surviving slots to final Pauli bits. Omitted bits are zero.
    Start each block with zero discrepancies. The caller propagates packets
    from earlier blocks using signature(), carry_gate() or walk_pair.transport().
    """
    meters, xm, zm = _compile(name, packed=packed)
    out = 0
    for value, mask in zip(m, meters, strict=True):
        if value:
            out ^= mask
    for values, masks in ((x, xm), (z, zm)):
        for slot, mask in masks.items():
            if values.get(slot, 0):
                out ^= mask
    return out


def hadamard_byproduct(meters):
    """Physical byproduct of H4 for six logical outcomes in order of issue.

    Apply this once to the unframed raw outcomes. Discrepancies between
    two frames use packet() alone because the fixed signs cancel.
    """
    meters = tuple(meters)
    if len(meters) != 6 or any(m not in (0, 1) for m in meters):
        raise ValueError("H4 requires six binary logical outcomes")
    return (1 << 4 | 1 << 9) ^ packet(H4, meters, {}, {})


def local_h_byproduct(meters):
    """Six physical H meters on D2. Initial MZ3, MZ4 have zero weight."""
    meters = tuple(meters)
    if len(meters) != 6 or any(m not in (0, 1) for m in meters):
        raise ValueError("local H requires six binary logical outcomes")
    return (1 << 2 | 1 << 7) ^ packet(LOCAL_H, (0, 0, *meters), {}, {})
