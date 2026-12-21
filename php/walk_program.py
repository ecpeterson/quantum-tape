"""One-pin microprogram for the double tape.

The master issues at a fixed angular origin once per lap. Its autonomous
input is one high sample. A second encoding uses the same pin to stream
four-bit opcodes. Everything else, including the S decisions and the
accept latch, is generated on chip under the ideal classical assumption.
"""
from dataclasses import dataclass

from .walk_drive import Window
from .walk_route import MACROS
from .walk_route import windows as route_windows

SLOTS = 7
DOCK = 5
DATA = tuple(range(5))
PAIRS = tuple(f"{kind}{i}" for kind in ("CX", "XC", "SWAP") for i in range(4))
ISA = ("WAIT", *PAIRS, "T", "INIT", "CHECK")
BODY = ("CX0", "XC1", "SWAP1", "SWAP2", "SWAP3", "T")


def split_action(name):
    """Return the two independent actions selected for this lap, if any.

    Compound strings in traces are labels for two simultaneous enables.
    FIX is the unresolved choice between S and DUMP.
    """
    if name in MACROS:
        return "", name
    if name in ("S", "DUMP", "FIX"):
        return name, ""
    if isinstance(name, str):
        dock, _, macro = name.partition("+")
        if dock in ("S", "DUMP", "FIX") and macro in MACROS:
            return dock, macro
    return "", ""


def route(rows, op):
    """Rows of the current invertible binary map, indexed by physical slot."""
    if split_action(op)[1]:
        a, b, c, d, e = rows
        return a, c, d, e, a ^ b ^ c
    i = int(op[-1])
    a, b = rows[i:i+2]
    out = {"CX": (a, a ^ b), "XC": (a ^ b, b), "SWAP": (b, a)}[op[:-1]]
    return (*rows[:i], *out, *rows[i+2:])


def program(*, macro=None):
    """Repeat until a four-bit shift register returns to its seed."""
    if macro is not None and macro not in MACROS:
        raise ValueError("unknown route macro")
    yield 'INIT'
    state = 1
    while True:
        yield from ((macro, "T") if macro is not None else BODY)
        state = (state >> 1) | (((state ^ (state >> 1)) & 1) << 3)
        if state == 1:
            break
    yield 'CHECK'


def tour(ops=None):
    """Calculate actual T masks from adjacent gates, without a mask table."""
    rows = initial = (1, 2, 4, 8, 16)
    result = []
    for op in (program() if ops is None else ops):
        if op in PAIRS or split_action(op)[1]:
            rows = route(rows, op)
        elif op == 'T':
            result.append(rows[4])
    if rows != initial:
        raise ValueError("the network did not restore its input coordinates")
    return tuple(result)


def pin_words(autonomous=True):
    """One initial mode bit. Zero selects subsequent four-bit serial words."""
    if autonomous:
        return "1"
    return "0" + "".join(f"{ISA.index(op):04b}" for op in program())


def commands(bits, *, macro=None):
    """Sample a single job. Reject trailing data or a missing final check."""
    if bits == "1":
        yield from program(macro=macro)
        return
    if macro is not None:
        raise ValueError("the compact factory uses the autonomous start pin")
    if (not bits or bits[0] != "0" or (len(bits)-1) % 4 or set(bits) - set('01')):
        raise ValueError("expected a start pulse or serial mode plus whole nibbles")
    ops = [ISA[int(bits[i:i+4], 2)] for i in range(1, len(bits), 4)]
    if (len(ops) < 2 or ops[0] != 'INIT' or ops[-1] != 'CHECK'
            or 'INIT' in ops[1:] or 'CHECK' in ops[:-1]):
        raise ValueError("one job runs from INIT through CHECK")
    yield from ops


@dataclass(frozen=True)
class Lap:
    name: str
    instruction: int
    source: bool = False
    wait_for: str = ""


def coissue(laps):
    """Fuse only FIX immediately followed by a route. Preserve the final FIX."""
    pending = None
    for lap in laps:
        if pending:
            if lap.name in MACROS:
                yield Lap("FIX+" + lap.name, lap.instruction)
                pending = None
                continue
            yield pending
            pending = None
        if lap.name == "FIX":
            pending = lap
        else:
            yield lap
    if pending:
        yield pending


def sequence(bits="1", slack=1, *, macro=None, overlap=False):
    """One instruction can trigger additional, internally timed laps."""
    if type(slack) is not int or slack < 0:
        raise ValueError("expected nonnegative extra laps")
    if overlap:
        if macro not in MACROS:
            raise ValueError("overlap requires a route macro")
        yield from coissue(sequence(bits, slack, macro=macro))
        return
    for i, op in enumerate(commands(bits, macro=macro)):
        yield Lap(op, i, op == 'T' and not slack)
        if op in ("T", "CHECK"):
            for k in range(slack):
                yield Lap("WAIT", i, op == 'T' and k == slack-1, op)
            yield Lap("FIX" if op == "T" else "EXIT", i)


def early_y_program():
    """Resident experiment. Keep the CHECK wait and launch each Y during T."""
    for lap in sequence(macro="NARROW", overlap=True):
        if lap.name == "T":
            yield Lap("T", lap.instruction, source=True)
        elif lap.wait_for != "T":
            yield lap


def dock_window(dock):
    """Load the Y patch and retire it in X. Only S enables its ZZ seam."""
    if dock not in ("S", "DUMP"):
        raise ValueError("resolve the dock branch before issuing")
    return Window(((4, DOCK),) if dock == "S" else (), read={DOCK: "X"}, load=(DOCK,))


def parallel(a, b):
    """Compose explicit operations before Drive fills in the idle memories."""
    def active(w):
        if w.park is not None:
            raise ValueError("stationary growth cannot share this window")
        return set(w.prep) | set(w.read) | set(w.load) | {i for pair in w.joins for i in pair}

    if a.rounds != b.rounds or active(a) & active(b):
        raise ValueError("parallel windows require disjoint slots and equal duration")
    return Window(a.joins + b.joins, a.prep | b.prep, a.read | b.read,
                  a.load + b.load, rounds=a.rounds)


def windows(d, action):
    """Expand the selected opcode. Unspecified slots continue walking."""
    dock, macro = split_action(action)
    from .walk_tile import _windows
    if action in PAIRS:
        left = int(action[-1])
        def slot(i):
            return left + (i % 2) + SLOTS*(i // 2)
        for pairs, prep, read in _windows(action[:-1]):
            yield Window(tuple((slot(i), slot(j)) for i, j, _ in pairs),
                         {slot(i): b for i, b in prep.items()},
                         {slot(i): b for i, (b, _) in read.items()})
        n = 3*d
    elif macro:
        steps = tuple(route_windows(SLOTS, macro))
        yield parallel(steps[0], dock_window(dock)) if dock else steps[0]
        yield from steps[1:]
        n = len(steps)*d
    elif action == "INIT":
        yield Window(prep=dict.fromkeys(DATA, 'X'))
        n = d
    elif action == "T":
        # Stationary growth ends on the next southeast gait. The moving
        # dock arrives at exactly the source coordinate at this boundary.
        yield Window(park=DOCK, rounds=d+1)
        yield Window(((4, DOCK),), read={DOCK: 'X'})
        n = 2*d+1
    elif action in ("S", "DUMP"):
        yield dock_window(action)
        n = d
    elif action == "CHECK":
        yield Window(read=dict.fromkeys(range(1, 5), 'X'))
        n = d
    elif action == "REJECT":
        yield Window(read={0: 'X'})
        n = d
    elif action in ("WAIT", "ACCEPT"):
        n = 0
    else:
        raise ValueError(f"unknown action {action}")
    yield Window(rounds=SLOTS*(2*d+2)-n)


def start_slots(action, wait_for):
    if action == "INIT":
        return ()
    if action in ("ACCEPT", "REJECT") or wait_for == "CHECK":
        return (0,)
    return DATA


def wiring(d):
    """A constant-fanout tree for opcode and decision bits.

    Each node has one parent on the diagonal grid. Wires relay a serial
    bit in one round. The local lap strobe latches the received word at
    the next origin. Spatially staggered taps need no deep delay queues.
    """
    p = 2*d+2
    w = SLOTS*p
    root = (5*p, 0)
    parent, depth = {root: None}, {root: 0}
    queue = [root]
    for x, y in queue:
        for dx in (-1, 1):
            for dy in (-1, 1):
                q = ((x+dx) % w, y+dy)
                if q not in parent and 0 <= q[1] < 2*p:
                    parent[q] = (x, y)
                    depth[q] = 1 + depth[x, y]
                    queue.append(q)
    if len(queue) != w*p or max(depth.values()) > 4*p:
        raise ValueError("broadcast failed its lap budget")
    return parent, depth


def pin_samples(bits, slack, width, *, macro=None, overlap=False):
    """Absolute round -> DIN sample. Lap zero is the empty startup lap.

    First word uses clocks 1..4. Each subsequent instruction uses 1..4 of
    the lap preceding it, even when an internal correction occupies that lap.
    All unsampled clocks are low in the supplied waveform.
    """
    rows = {0: int(bits[0])}
    for lap, spec in enumerate(sequence(bits, slack, macro=macro, overlap=overlap)):
        if bits[0] == "0" and spec.name in ISA and not spec.wait_for:
            start = 1+4*spec.instruction
            for j, b in enumerate(bits[start:start+4]):
                rows[lap*width+1+j] = int(b)
    return rows
