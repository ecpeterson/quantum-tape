"""Off-board compiler and local controller model for the two-ring processor.

Build a program with Program.compile(*items). Each string labels the next
instruction. A routine runs for 34 laps, issues PORT, then falls through to
FIX on acceptance. A rejection jumps to the named routine if the external
attempt budget permits another try.

For example, sample the corrected first T branch into r2 on lap 3. On
lap 4 use it to undo the conditional CX and clear r2. The two extra CX
gates cancel in the ideal circuit. Only the successful PORT acts on net.

    Program.compile(
        "again",
        run(3),
        run(1, when="head", write=("r2", 1)),
        run(1, when="r2", write=("r2", 0)),
        run(29),
        port("again", when="check_ok"),
        fix(),
    )

Every true RUN or PORT predicate executes the resident CX(0,4).
False selects WAIT. STORE waits while conditionally updating a bit. FIX
performs the two-lap ZZ injection and return CX, XORing its predicate
into the corrected S request.
"""

from copy import copy
from dataclasses import dataclass

from .walk_address import crc8

_RUN, _PORT, _FIX, _STORE = range(4)
_SOURCES = ("0", "r0", "r1", "r2", "r3", "head", "check_ok")


@dataclass(frozen=True)
class _Instruction:
    opcode: int
    source: int
    negate: bool
    dest: int
    value: int
    payload: int | str

    def encode(self, labels):
        p = self.payload
        if self.opcode == _PORT and isinstance(p, str):
            if p not in labels:
                raise ValueError(f"unknown retry label {p!r}")
            p = labels[p]
        if type(p) is not int or not 0 <= p < 64:
            raise ValueError("expected a six-bit payload")
        return (
            self.opcode << 14
            | self.source << 11
            | self.negate << 10
            | self.dest << 7
            | self.value << 6
            | p
        )

    @classmethod
    def decode(cls, word):
        if type(word) is not int or not 0 <= word <= 0xFFFF:
            raise ValueError("expected a 16-bit instruction")
        op, source = word >> 14, word >> 11 & 7
        dest, value, p = word >> 7 & 7, word >> 6 & 1, word & 63
        if (op == _STORE and not dest) or source == 7 or dest > 4 or (dest == 0 and value):
            raise ValueError(f"reserved field in {word:04x}")
        if op in (_RUN, _STORE) and not 1 <= p <= 34:
            raise ValueError("RUN or STORE needs 1 to 34 laps")
        if op == _PORT and p > 15:
            raise ValueError("retry PC exceeds four bits")
        if op == _FIX and (dest or p):
            raise ValueError("FIX has no write or payload")
        return cls(op, source, bool(word & 1024), dest, value, p)

    def describe(self):
        if self.source:
            pred = ("!" if self.negate else "") + _SOURCES[self.source]
        else:
            pred = str(int(self.negate))
        if self.opcode == _FIX:
            gate = {"0": "dock", "1": "!dock"}.get(pred, f"dock XOR {pred}")
            return f"FIX  ZZ, S if {gate}, CX04"
        if self.opcode == _STORE:
            return f"STORE {self.payload}  {_SOURCES[self.dest]}={self.value} if {pred}, WAIT"
        action = {"0": "WAIT", "1": "CX04"}.get(pred, f"CX04 if {pred} else WAIT")
        if self.dest:
            action += f", {_SOURCES[self.dest]}={self.value} if {pred}"
        if self.opcode == _PORT:
            return f"PORT  {action}, retry {self.payload:02d} on reject"
        return f"RUN {self.payload}  {action}"


def _instruction(op, payload, when, write):
    if type(when) is bool:
        source, negate = 0, when
    elif isinstance(when, str) and when.lower().removeprefix("!") in _SOURCES[1:]:
        source = _SOURCES.index(when.lower().removeprefix("!"))
        negate = when.startswith("!")
    else:
        raise ValueError("expected a boolean or optionally negated r0..r3, head or check_ok")
    dest = value = 0
    if write is not None:
        if not isinstance(write, tuple) or len(write) != 2:
            raise ValueError("expected a (register, bit) write")
        register, bit = write
        if register not in _SOURCES[1:5] or not isinstance(bit, int) or bit not in (0, 1):
            raise ValueError("write needs r0..r3 and one bit")
        dest, value = _SOURCES.index(register), int(bit)
    return _Instruction(op, source, negate, dest, value, payload)


def run(laps, *, when=False, write=None):
    """Re-evaluate the predicate and optional write on each of these laps."""
    return _instruction(_RUN, laps, when, write)


def store(laps, *, write, when=True):
    """Wait on the computer strip and conditionally write a bit each lap."""
    return _instruction(_STORE, laps, when, write)


def port(retry, *, when=False, write=None):
    """Execute lap 34 and on rejection jump to a label or absolute PC."""
    return _instruction(_PORT, retry, when, write)


def fix(*, when=False):
    """Invert the corrected S request when the predicate holds, then halt."""
    return _instruction(_FIX, 0, when, None)


def _validate(ops):
    # With positive RUN counts, two distinct entries cannot share a suffix
    # and both land on the same PORT at lap 34. Parse each routine once.
    entries = {}
    pc = 0
    while pc < len(ops):
        start, lap = pc, 0
        while pc < len(ops) and ops[pc].opcode in (_RUN, _STORE):
            inst = ops[pc]
            if inst.source == 5 and lap < 3:
                raise ValueError(f"head unavailable at PC {pc} before lap 3")
            if inst.source == 6:
                raise ValueError(f"CHECK unavailable at PC {pc} before PORT")
            lap += inst.payload
            pc += 1
        if lap != 34 or pc >= len(ops) or ops[pc].opcode != _PORT:
            raise ValueError(f"entry {start} must reach PORT at lap 34")
        entries[start] = ops[pc].payload
        if pc + 1 >= len(ops) or ops[pc + 1].opcode != _FIX:
            raise ValueError(f"PORT at PC {pc} must fall through to FIX")
        pc += 2

    seen = set()
    pc = 0
    while pc not in seen:
        if pc not in entries:
            raise ValueError(f"retry PC {pc} does not start a complete routine")
        seen.add(pc)
        pc = entries[pc]
    if len(seen) != len(entries):
        raise ValueError("unreachable routine")


@dataclass(frozen=True)
class Program:
    """Checked immutable instruction memory. PC zero is the power-on entry."""

    words: tuple[int, ...]

    def __post_init__(self):
        object.__setattr__(self, "words", tuple(self.words))
        if not 1 <= len(self.words) <= 16:
            raise ValueError("expected 1 to 16 instructions")
        _validate([_Instruction.decode(w) for w in self.words])

    @classmethod
    def compile(cls, *items):
        """Resolve labels off-board and check every reachable attempt."""
        labels, ops = {}, []
        for item in items:
            if isinstance(item, str):
                if not item.isidentifier() or item in labels:
                    raise ValueError(f"invalid or repeated label {item!r}")
                labels[item] = len(ops)
            elif isinstance(item, _Instruction):
                ops.append(item)
            else:
                raise ValueError("expected a label, run(), store(), port() or fix()")
        if len(ops) in labels.values():
            raise ValueError("label without a following instruction")
        return cls(tuple(inst.encode(labels) for inst in ops))

    def to_bytes(self):
        """Length and complement, big-endian words, then uncomplemented CRC8."""
        count = len(self.words) - 1
        data = bytes([count << 4 | (count ^ 15)])
        data += b"".join(w.to_bytes(2, "big") for w in self.words)
        return data + bytes([crc8(data)])

    @classmethod
    def from_bytes(cls, data):
        if not data:
            raise ValueError("empty program packet")
        count = (data[0] >> 4) + 1
        if (data[0] & 15) != 16 - count:
            raise ValueError("bad program length complement")
        if len(data) != 2 * count + 2 or crc8(data[:-1]) != data[-1]:
            raise ValueError("program length or CRC mismatch")
        return cls(tuple(data[i] << 8 | data[i + 1] for i in range(1, len(data) - 1, 2)))

    def listing(self):
        return [
            f"{pc:02d}  {word:04x}  {_Instruction.decode(word).describe()}"
            for pc, word in enumerate(self.words)
        ]

    def machine(self):
        return Machine(self)

    def targets(self, limit=3):
        """All ideal branch targets, treating feedback bits as unconstrained.

        For a fixed number of earlier rejections, every path reaches the
        same instruction at each lap. Merge histories with the same locals,
        latest T bit and parity of the number of issued CX04 gates.
        """
        if type(limit) is not int or not 1 <= limit <= 3:
            raise ValueError("expected 1 to 3 attempts")
        accepted = []
        live = {(0, None, False): self.machine()}
        for _ in range(limit):
            for lap in range(34):
                following = {}
                for (_, head, odd), machine in live.items():
                    _, cx, regs = machine.step(lap, head=head)
                    # A new head arrives after this lap's issue and can
                    # be read repeatedly until the next one arrives.
                    for bit in (0, 1) if lap in range(2, 31, 2) else (head,):
                        following[regs, bit, odd ^ cx] = copy(machine)
                live = following
            success, failed = set(), {}
            for (_, head, odd), machine in live.items():
                passed = copy(machine)
                _, cx, _ = passed.step(34, head=head, checks=0)
                _, inverse, _ = passed.step(35, head=head, checks=0)
                success.add(branch_target(odd ^ cx, inverse))
                # Only the zero test is visible, so 1 represents all 15
                # nonzero CHECK values. The next attempt forgets head.
                _, cx, regs = machine.step(34, head=head, checks=1)
                failed[regs, None, odd ^ cx] = machine
            accepted.append(frozenset(success))
            live = failed
        exhausted = frozenset("CX04" if odd else "identity" for _, _, odd in live)
        return tuple(accepted), exhausted


def branch_target(odd, inverse):
    """Name the ideal consumer map, including the fixed return CX04."""
    phase = "T†" if inverse else "T"
    return f"{phase} on D0 XOR D4" if odd else f"{phase} on D4 followed by CX04"


class Machine:
    """One step per issued lap, with a single step for the final two-lap FIX.

    Pass the latest corrected T bit as head whenever it is read, and the
    four-bit CHECK at lap 34. After a reject the caller can stop if its
    budget ran out, or continue with lap zero and the same four registers.
    """

    def __init__(self, program):
        self.ops = tuple(_Instruction.decode(w) for w in program.words)
        self.pc = self.regs = self.lap = self.remaining = 0
        self.halted = False

    def step(self, lap, *, head=None, checks=None):
        """Return the issued PC, CX04 (FIX inversion on lap 35), and new locals."""
        if self.halted or lap != self.lap:
            raise ValueError("unexpected lap or halted machine")
        pc = self.pc
        inst = self.ops[pc]
        if lap == 34 and (not isinstance(checks, int) or not 0 <= checks <= 15):
            raise ValueError("PORT requires the four corrected CHECK bits")
        if lap == 35 and checks not in (None, 0):
            raise ValueError("FIX requires a successful CHECK")
        if inst.source == 5:
            if head not in (0, 1):
                raise ValueError("missing corrected T bit")
            bit = bool(head)
        elif inst.source == 6:
            bit = lap == 35 or checks == 0
        elif inst.source:
            bit = bool(self.regs & (1 << (inst.source - 1)))
        else:
            bit = False
        take = bit ^ inst.negate
        if take and inst.dest:
            mask = 1 << (inst.dest - 1)
            self.regs = self.regs | mask if inst.value else self.regs & ~mask
        if inst.opcode in (_RUN, _STORE):
            self.remaining = (self.remaining or inst.payload) - 1
            if not self.remaining:
                self.pc += 1
            self.lap += 1
        elif inst.opcode == _PORT:
            self.pc, self.lap = (inst.payload, 0) if checks else (pc + 1, 35)
        else:
            self.halted = True
        return pc, take and inst.opcode != _STORE, self.regs


DEFAULT = Program.compile("start", run(34), port("start", when="!r0", write=("r0", 1)), fix())
NEGATIVE = Program.compile(
    "start", run(34), port("start", when="!r0", write=("r0", 1)), fix(when=True)
)
JUST_IN_TIME = Program.compile("start", run(34), port("start", when="check_ok"), fix())
EARLY = Program.compile(
    run(1, when=True),
    run(33),
    port("retry"),
    fix(),
    "retry",
    run(34),
    port("retry"),
    fix(),
)
