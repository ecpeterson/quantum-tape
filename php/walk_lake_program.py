"""Host compiler and executable semantics for one Lake two-ring request.

The fixed factory clocks the 16-bit issue core in logical blocks. Each
RUN/PORT has a statically bound route. The success continuation is FIX
and up to six more linear gates, or a TakeT handoff. Four measurement
bits persist across requests, separately from the inner program's locals.
See docs/walking-lake-program.md.
"""

from copy import copy
from dataclasses import dataclass
from zlib import crc32

from .walk_address import compile_gate, crc8, gates
from .walk_pair_program import DEFAULT, Program, fix, port, run

# Version 1 freezes the order from walk_address.gates(). Zero is reserved
# for words with no route field. The IDs select off-board compiled routes.
ROUTES = (None, *gates())
ROUTE_PACKETS = {gate: compile_gate(*gate) for gate in ROUTES[1:]}
CX04 = ("CX", 0, 4)
H4 = ("H", 4, 4)
CLIFFORD_ROUTES = (*ROUTES, H4)
IDENTITY = (1, 2, 4, 8, 16)
MAX_TAIL = 6
HEAD_BLOCKS = range(2, 31, 2)


def _route_id(gate, *, standalone=False):
    routes = CLIFFORD_ROUTES if standalone else ROUTES
    if gate is not None and (
        type(gate) is not tuple
        or len(gate) != 3
        or type(gate[0]) is not str
        or any(type(i) is not int for i in gate[1:])
        or gate not in routes
    ):
        raise ValueError(
            "uninstalled Clifford route"
            if standalone
            else "expected CX(a,b) or SWAP(a<b) on D0..D4"
        )
    return routes.index(gate)


def _routed(word):
    return word >> 14 in (0, 1)  # RUN, PORT


def _name(gate):
    op, a, b = gate
    return f"{op}{a}{b}"


def _move(x, gate):
    """Action on a computational basis label, little-endian D0..D4."""
    if gate is None:
        return x
    op, a, b = gate
    if op == "CX":
        return x ^ ((x >> a & 1) << b)
    if op != "SWAP":
        raise ValueError("a basis change has no action on a single label")
    return x ^ (((x >> a ^ x >> b) & 1) * ((1 << a) | (1 << b)))


def rows_after(rows, gate):
    """Update the five GF(2) row masks of the ideal data map."""
    if gate is None:
        return rows
    op, a, b = gate
    out = list(rows)
    if op == "CX":
        out[b] ^= out[a]
    elif op == "SWAP":
        out[a], out[b] = out[b], out[a]
    else:
        raise ValueError("a basis change has no linear row map")
    return tuple(out)


@dataclass(frozen=True)
class Target:
    """|x> -> exp(i pi/4 * power * parity(x & mask)) |rows x>."""

    rows: tuple = IDENTITY
    mask: int = 0
    power: int = 0

    def __post_init__(self):
        object.__setattr__(self, "rows", tuple(self.rows))
        if (
            len(self.rows) != 5
            or any(type(i) is not int or not 0 < i < 32 for i in self.rows)
            or type(self.mask) is not int
            or not 0 <= self.mask < 32
            or type(self.power) is not int
            or self.power not in (-1, 0, 1)
            or bool(self.power) != bool(self.mask)
        ):
            raise ValueError("invalid five-wire target")
        if len({self.apply(x)[0] for x in range(32)}) != 32:
            raise ValueError("singular output map")

    def apply(self, x):
        if type(x) is not int or not 0 <= x < 32:
            raise ValueError("expected a five-bit input")
        y = sum(((x & row).bit_count() & 1) << i for i, row in enumerate(self.rows))
        return y, self.power * ((x & self.mask).bit_count() & 1)


@dataclass(frozen=True)
class Issue:
    block: int
    pc: int
    before: int
    after: int
    gate: tuple | None
    inverse: bool = False


def issue(image, machine, block, head, checks=None):
    """Commit this block's write and freeze its action before any meters run."""
    before = machine.regs
    if block in (35, 43) and (block == 43) != isinstance(image, TakeT):
        raise ValueError("factory continuation must match the request")
    inner = 35 if block == 43 else block
    pc, take, after = machine.step(inner, head=head, checks=checks)
    return Issue(
        block,
        pc,
        before,
        after,
        image.routes[pc] if take else None,
        block == 35 and take,
    )


@dataclass(frozen=True)
class Image:
    program: Program
    routes: tuple
    tail: tuple = ()
    limit: int = 3

    def __post_init__(self):
        if not isinstance(self.program, Program):
            raise TypeError("expected a validated program")
        object.__setattr__(self, "routes", tuple(self.routes))
        object.__setattr__(self, "tail", tuple(self.tail))
        if type(self.limit) is not int or not 1 <= self.limit <= 3:
            raise ValueError("expected 1 to 3 attempts")
        if len(self.tail) > MAX_TAIL or any(g is None for g in self.tail):
            raise ValueError("expected at most six unconditional tail gates")
        for word, gate in zip(self.program.words, self.routes, strict=True):
            if _routed(word) != (gate is not None):
                raise ValueError("only RUN and PORT take a route")
        for g in self.routes + self.tail:
            _route_id(g)

    @classmethod
    def bind(cls, program=DEFAULT, bindings=None, *, tail=(), limit=3):
        """Bind gates by PC. Unspecified RUN and PORT use the old CX04."""
        routes = [CX04 if _routed(w) else None for w in program.words]
        for pc, gate in (bindings or {}).items():
            if (
                type(pc) is not int
                or not 0 <= pc < len(routes)
                or routes[pc] is None
                or gate is None
            ):
                raise ValueError("expected a RUN or PORT address and a gate")
            routes[pc] = gate
        return cls(program, tuple(routes), tuple(tail), limit)

    def to_bytes(self):
        header = 0x40 | (self.limit - 1) << 3 | len(self.tail)
        body = bytes([header]) + self.program.to_bytes()
        body += bytes(_route_id(g) for g in self.routes + self.tail)
        return body + bytes([crc8(body)])

    @staticmethod
    def byte_count(data):
        """Size of the first request, including both checksums."""
        if not isinstance(data, bytes) or len(data) < 2 or data[0] >> 5 != 2:
            raise ValueError("missing or unsupported Lake request header")
        return 4 + 3 * ((data[1] >> 4) + 1) + (data[0] & 7)

    @classmethod
    def from_bytes(cls, data):
        if cls.byte_count(data) != len(data) or crc8(data[:-1]) != data[-1]:
            raise ValueError("Lake request length or CRC mismatch")
        count = (data[1] >> 4) + 1
        stop = 3 + 2 * count
        program = Program.from_bytes(data[1:stop])
        ids = data[stop:-1]
        if any(i >= len(ROUTES) for i in ids):
            raise ValueError("uninstalled route")
        path = tuple(ROUTES[i] for i in ids)
        return cls(program, path[:count], path[count:], 1 + (data[0] >> 3 & 3))

    def listing(self):
        result = []
        for line, gate in zip(self.program.listing(), self.routes, strict=True):
            result.append(line.replace("CX04", _name(gate)) if gate else line)
        return result + [f"tail {i}  {_name(g)}" for i, g in enumerate(self.tail)]

    def verify(self, success, *, exhausted=None):
        """Check a single declared contract against all corrected bit histories.

        Analyze each basis input separately to avoid tracking an entire GL(5,2)
        map per path. PC and remaining count depend only on block and attempt.
        One witness per (locals, head, basis label) suffices.
        """
        if not isinstance(success, Target) or (
            exhausted is not None
            and (not isinstance(exhausted, Target) or exhausted.power)
        ):
            raise ValueError(
                "expected a success target and optional linear exhaustion map"
            )
        for x in range(32):
            live = {(0, None, x): (self.program.machine(), ())}
            for attempt in range(self.limit):
                for block in range(34):
                    following = {}
                    for (_, head, y), (m, history) in live.items():
                        op = issue(self, m, block, head)
                        z = _move(y, op.gate)
                        for bit in (0, 1) if block in HEAD_BLOCKS else (head,):
                            path = history + (bit,) if block in HEAD_BLOCKS else history
                            key = m.regs, bit, z
                            if key not in following:
                                following[key] = copy(m), path
                    live = following
                failed = {}
                for (_, head, y), (m, history) in live.items():
                    passed = copy(m)
                    z = _move(y, issue(self, passed, 34, head, 0).gate)
                    inverse = issue(self, passed, 35, head).inverse
                    exponent = -(z >> 4) if inverse else z >> 4
                    for gate in (CX04,) + self.tail:
                        z = _move(z, gate)
                    if success.apply(x) != (z, exponent):
                        raise Mismatch(x, history, True, success, (z, exponent))
                    # Only the zero test is observable. 1 stands for all rejects.
                    z = _move(y, issue(self, m, 34, head, 1).gate)
                    if (
                        attempt + 1 == self.limit
                        and exhausted is not None
                        and exhausted.apply(x) != (z, 0)
                    ):
                        raise Mismatch(x, history, False, exhausted, (z, 0))
                    failed.setdefault((m.regs, None, z), (m, history))
                live = failed


class Mismatch(ValueError):
    """One replayable history refuting an asserted logical contract."""

    def __init__(self, x, history, accepted, target, got):
        self.heads = tuple(
            "".join(map(str, history[i : i + 15])) for i in range(0, len(history), 15)
        )
        self.accepted = accepted
        self.x = x
        self.got = got
        status = "accepted" if accepted else "exhausted"
        super().__init__(
            f"{status} at attempt {len(self.heads)}, heads={self.heads}, "
            f"x={x:05b}, expected {target.apply(x)}, got {got}"
        )


def compile_phase(mask, *, inverse=False, limit=3):
    """Apply T or T dagger to a parity and restore the five data labels."""
    if type(mask) is not int or not 1 <= mask <= 31 or type(inverse) is not bool:
        raise ValueError("expected a nonempty five-bit parity and a boolean inverse")
    support = [i for i in range(5) if mask >> i & 1]
    pivot = support.pop()
    route = [] if pivot == 4 else [("SWAP", pivot, 4)]
    route.extend(("CX", i, 4) for i in reversed(support))
    # Compute once across all attempts, ending on the first PORT. r0
    # becomes 1 after that issue even when delivery fails.
    if route:
        ops = [run(35 - len(route))]
        ops += [run(1, when="!r0") for _ in route[:-1]]
        ops.append(port(0, when="!r0", write=("r0", 1)))
    else:
        ops = [run(34), port(0)]
    program = Program.compile(*ops, fix(when=inverse))
    # Cancel the fixed CX04 at the end of FIX, then undo the outward map.
    tail = [CX04, *reversed(route)]
    if tail[:2] == [CX04, CX04]:
        tail = tail[2:]
    image = Image.bind(program, dict(enumerate(route, 1)), tail=tail, limit=limit)
    # Check the emitted bytes against contracts derived from the request.
    # On exhaustion D4 still holds the parity, and the pivot holds old D4.
    rows = list(IDENTITY)
    rows[pivot] = 16
    rows[4] = mask
    image = Image.from_bytes(image.to_bytes())
    image.verify(Target(mask=mask, power=-1 if inverse else 1), exhausted=Target(rows))
    return image


@dataclass(frozen=True)
class Clifford:
    """One to six sequential data instructions, with no T request."""

    gates: tuple

    def __post_init__(self):
        object.__setattr__(self, "gates", tuple(self.gates))
        if not 1 <= len(self.gates) <= MAX_TAIL:
            raise ValueError("expected one to six Clifford instructions")
        for gate in self.gates:
            if gate is None:
                raise ValueError("empty route")
            _route_id(gate, standalone=True)

    def to_bytes(self):
        body = bytes(
            (0x60 | len(self.gates), *(CLIFFORD_ROUTES.index(g) for g in self.gates))
        )
        return body + bytes([crc8(body)])

    @staticmethod
    def byte_count(data):
        if not isinstance(data, bytes) or not data or not 0x61 <= data[0] <= 0x66:
            raise ValueError("invalid Clifford count")
        return (data[0] & 7) + 2

    @classmethod
    def from_bytes(cls, data):
        if cls.byte_count(data) != len(data) or crc8(data[:-1]) != data[-1]:
            raise ValueError("Clifford length or CRC mismatch")
        if any(not 0 < i < len(CLIFFORD_ROUTES) for i in data[1:-1]):
            raise ValueError("uninstalled Clifford route")
        return cls(tuple(CLIFFORD_ROUTES[i] for i in data[1:-1]))

    def listing(self):
        return ["H4" if g == H4 else _name(g) for g in self.gates]


def compile_h(target):
    """Use the existing routed SWAP to borrow D4 and restore all labels."""
    if type(target) is not int or not 0 <= target < 5:
        raise ValueError("H needs a wire in 0..4")
    if target == 4:
        return Clifford((H4,))
    swap = ("SWAP", target, 4)
    return Clifford((swap, H4, swap))


@dataclass(frozen=True)
class Readout:
    """Destructively measure all five data wires. Bit i selects X on Di, else Z."""

    x_mask: int = 0

    def __post_init__(self):
        if type(self.x_mask) is not int or not 0 <= self.x_mask < 32:
            raise ValueError("expected a five-bit readout mask")

    def to_bytes(self):
        body = bytes([0x80 | self.x_mask])
        return body + bytes([crc8(body)])

    @staticmethod
    def byte_count(data):
        if not isinstance(data, bytes) or not data or data[0] >> 5 != 4:
            raise ValueError("invalid readout header")
        return 2

    @classmethod
    def from_bytes(cls, data):
        if cls.byte_count(data) != len(data) or crc8(data[:-1]) != data[-1]:
            raise ValueError("readout length or CRC mismatch")
        return cls(data[0] & 31)

    def listing(self):
        return ["READ " + "".join("ZX"[self.x_mask >> i & 1] for i in range(5))]


def _mid_address(wire, register):
    if type(wire) is not int or not 0 <= wire < 5:
        raise ValueError("expected a wire in 0..4")
    if type(register) is not int or not 0 <= register < 4:
        raise ValueError("expected a measurement register in 0..3")


@dataclass(frozen=True)
class Measure:
    """Measure Di into m[dest] and replace Di by |0>, |+>, |Y+> or raw |T>.

    If when is set, the previous m[when] toggles X/Z or changes Y to X.
    A standalone Y read uses D0, with D6 free behind the reader. The
    destination may overwrite that same register only at retirement.
    Y and raw T preparations use the D4 source station. T bypasses all distillation.
    """

    wire: int
    basis: str = "Z"
    reset: str = "Z"
    dest: int = 0
    when: int | None = None

    def __post_init__(self):
        _mid_address(self.wire, self.dest)
        if self.when is not None:
            _mid_address(self.wire, self.when)
        if type(self.basis) is not str or self.basis not in ("Z", "X", "Y"):
            raise ValueError("expected Z, X or Y measurement")
        if self.basis == "Y" and self.wire != 0:
            raise ValueError("standalone Y read needs D0 with D6 clear")
        if type(self.reset) is not str or self.reset not in ("Z", "X", "Y", "T"):
            raise ValueError("expected a Z, X, Y or raw T reset")
        if self.reset in ("Y", "T") and self.wire != 4:
            raise ValueError(f"{self.reset} reset needs the D4 launch site")

    def effective(self, mid):
        toggle = 0 if self.when is None else mid >> self.when & 1
        if self.basis == "Y":
            return "YX"[toggle]
        return "ZX"[(self.basis == "X") ^ toggle]

    def to_bytes(self):
        guard = 0 if self.when is None else 4 | self.when
        body = bytes(
            [
                0xC0 | (self.basis == "X") << 3 | self.wire,
                (self.basis == "Y") << 7
                | "ZXYT".index(self.reset) << 5
                | self.dest << 3
                | guard,
            ]
        )
        return body + bytes([crc8(body)])

    @staticmethod
    def byte_count(data):
        if not isinstance(data, bytes) or not data or data[0] >> 4 != 12:
            raise ValueError("invalid Measure header")
        return 3

    @classmethod
    def from_bytes(cls, data):
        if cls.byte_count(data) != len(data) or crc8(data[:-1]) != data[-1]:
            raise ValueError("Measure length or CRC mismatch")
        h, p, _ = data
        if (p & 0x80 and h != 0xC0) or 0 < (p & 7) < 4:
            raise ValueError("reserved Measure field")
        return cls(
            h & 7,
            "Y" if p & 128 else "ZX"[h >> 3 & 1],
            "ZXYT"[p >> 5 & 3],
            p >> 3 & 3,
            p & 3 if p & 4 else None,
        )

    def listing(self):
        guard = "" if self.when is None else f" XOR m{self.when}"
        if self.basis == "Y" and self.when is not None:
            guard = f" or MX if m{self.when}"
        reset = "raw T" if self.reset == "T" else self.reset
        return [f"M{self.basis}{guard} D{self.wire} -> m{self.dest}, reset {reset}"]


@dataclass(frozen=True)
class When:
    """Apply a logical Pauli if m[source] XOR invert is set."""

    wire: int
    axis: str
    source: int
    invert: bool = False

    def __post_init__(self):
        _mid_address(self.wire, self.source)
        if type(self.axis) is not str or self.axis not in ("X", "Z"):
            raise ValueError("expected an X or Z Pauli")
        if type(self.invert) is not bool:
            raise ValueError("expected a boolean invert flag")

    def enabled(self, mid):
        return bool((mid >> self.source & 1) ^ self.invert)

    def to_bytes(self):
        body = bytes(
            [0xD0 | (self.axis == "Z") << 3 | self.wire, self.invert << 2 | self.source]
        )
        return body + bytes([crc8(body)])

    @staticmethod
    def byte_count(data):
        if not isinstance(data, bytes) or not data or data[0] >> 4 != 13:
            raise ValueError("invalid When header")
        return 3

    @classmethod
    def from_bytes(cls, data):
        if (
            cls.byte_count(data) != len(data)
            or crc8(data[:-1]) != data[-1]
            or data[1] > 7
        ):
            raise ValueError("When length, payload or CRC mismatch")
        h, p, _ = data
        return cls(h & 7, "XZ"[h >> 3 & 1], p & 3, bool(p & 4))

    def listing(self):
        return [
            f"{self.axis} D{self.wire} if {'!' if self.invert else ''}m{self.source}"
        ]


_TAKE_PREFIX = Image.bind(Program.compile(run(34), port(0), fix()))


@dataclass(frozen=True)
class TakeT:
    """Request one heralded resource and transfer it to D4."""

    limit: int = 3
    supply: str = "distilled"
    program = _TAKE_PREFIX.program
    routes = _TAKE_PREFIX.routes
    tail = ()

    def __post_init__(self):
        if type(self.limit) is not int or not 1 <= self.limit <= 3:
            raise ValueError("expected 1 to 3 attempts")
        if self.supply not in ("distilled", "cultivated"):
            raise ValueError("unknown heralded T supply")

    def to_bytes(self):
        header = 0xE4 if self.supply == "cultivated" else 0xE0
        body = bytes([header | (self.limit - 1)])
        return body + bytes([crc8(body)])

    @staticmethod
    def byte_count(data):
        if not isinstance(data, bytes) or not data or (data[0] & 0xFB) not in range(0xE0, 0xE3):
            raise ValueError("invalid TakeT header")
        return 2

    @classmethod
    def from_bytes(cls, data):
        if cls.byte_count(data) != len(data) or crc8(data[:-1]) != data[-1]:
            raise ValueError("TakeT length or CRC mismatch")
        return cls(1 + (data[0] & 3), "cultivated" if data[0] & 4 else "distilled")

    def listing(self):
        mode = " cultivated" if self.supply == "cultivated" else ""
        return [f"TAKE T{mode} D4, limit {self.limit}"]


@dataclass(frozen=True)
class Parity:
    """Consume D3,D4 using two ZZ contacts and a selectable suffix.

    direct=True selects the stationary Y reader in place of the XX helper.

    With D3 in |+> and D4 in |T>, When(2,"Z",1) completes T or T†.
    The basis selector goes to m0 and the virtual Z predicate to m1.
    """

    inverse: bool = False
    direct: bool = False

    def __post_init__(self):
        if type(self.inverse) is not bool or type(self.direct) is not bool:
            raise ValueError("expected boolean inverse and direct flags")

    def to_bytes(self):
        body = bytes([0xF0 | (self.direct << 1) | self.inverse])
        return body + bytes([crc8(body)])

    @staticmethod
    def byte_count(data):
        if (
            not isinstance(data, bytes)
            or not data
            or data[0] not in (0xF0, 0xF1, 0xF2, 0xF3)
        ):
            raise ValueError("invalid parity header")
        return 2

    @classmethod
    def from_bytes(cls, data):
        if cls.byte_count(data) != len(data) or crc8(data[:-1]) != data[-1]:
            raise ValueError("parity length or CRC mismatch")
        return cls(bool(data[0] & 1), bool(data[0] & 2))

    def listing(self):
        op = "MX3 M[X/Y]4" if self.direct else "XX4V4"
        return ["ZZ23 ZZ34 " + op + (" inverse" if self.inverse else "") + " -> m0,m1"]


def _request(data, *, final=True):
    if isinstance(data, bytes) and data:
        if data[0] >> 5 == 4:
            if not final:
                raise ValueError("readout must be the last request")
            return Readout
        if data[0] >> 5 == 3:
            return Clifford
        if data[0] >> 4 == 12:
            return Measure
        if data[0] >> 4 == 13:
            return When
        if data[0] >> 4 == 14:
            return TakeT
        if data[0] >> 4 == 15:
            return Parity
    return Image


def _validate_registers(images, *, repeat_cultivation=False):
    written = set()
    for i, image in enumerate(images):
        if i and not repeat_cultivation and isinstance(image, TakeT) and image.supply == "cultivated":
            raise ValueError("cultivation requires the initial empty factory")
        if isinstance(image, Parity):
            written.update((0, 1))
        elif isinstance(image, Measure):
            if image.when is not None and image.when not in written:
                raise ValueError("measurement basis reads an unwritten register")
            written.add(image.dest)
        elif isinstance(image, When) and image.source not in written:
            raise ValueError("Pauli condition reads an unwritten register")


def pack_sequence(requests):
    """Load up to sixteen existing request packets, in order, before starting."""
    packets = tuple(requests)
    if not 1 <= len(packets) <= 16:
        raise ValueError("expected 1 to 16 requests")
    _validate_registers(
        _request(packet, final=i + 1 == len(packets)).from_bytes(packet)
        for i, packet in enumerate(packets)
    )
    body = bytes([0xA0 | (len(packets) - 1)]) + b"".join(packets)
    # A CRC over all bytes with a different polynomial protects ordering.
    return body + crc32(body).to_bytes(4, "big")


def unpack_sequence(wire):
    """Check the envelope and *every* inner request before any issue."""
    if (
        not isinstance(wire, bytes)
        or len(wire) < 5
        or wire[0] >> 4 != 10
        or crc32(wire[:-4]) != int.from_bytes(wire[-4:], "big")
    ):
        raise ValueError("bad sequence header or CRC")
    return _decode_requests(wire[1:-4], wire[0] & 15)


def _decode_requests(body, last, *, repeat_cultivation=False):
    images = []
    for i in range(last + 1):
        request = _request(body, final=i == last)
        size = request.byte_count(body)
        images.append(request.from_bytes(body[:size]))
        body = body[size:]
    if body:
        raise ValueError("extra bytes at end of sequence")
    _validate_registers(images, repeat_cultivation=repeat_cultivation)
    return tuple(images)


def compile_ccz(a, b, c, *, limit=3):
    """Seven checked requests, to be issued in one live sequence."""
    if (
        any(type(i) is not int or not 0 <= i < 5 for i in (a, b, c))
        or len({a, b, c}) != 3
    ):
        raise ValueError("CCZ needs three distinct data wires")
    x, y, z = (1 << i for i in (a, b, c))
    return tuple(
        compile_phase(mask, inverse=mask.bit_count() == 2, limit=limit)
        for mask in (x, y, z, x | y, x | z, y | z, x | y | z)
    )


def compile_y_read(wire, *, reset="Z", dest=0, when=None):
    """Read one wire in Y via D0, restoring the spectator and slot order.

    A set source register switches the read to X. D6 is free throughout
    a standalone D0 read even when all five computer slots are occupied.
    """
    _mid_address(wire, dest)
    move = () if wire == 0 else (Clifford((("SWAP", 0, wire),)),)
    return (*move, Measure(0, "Y", reset, dest, when), *move)


def compile_parity_t(*, raw=False, inverse=False, limit=3, direct=False, supply=None):
    """Inject on D2 with D3/D4 scratch. Raw bypass is an explicit opt-in."""
    if type(raw) is not bool:
        raise ValueError("expected boolean raw")
    if raw and supply is not None:
        raise ValueError("specify only one of raw and supply")
    if supply is None:
        supply = "raw" if raw else "distilled"
    return (
        Measure(4, reset="T", dest=2) if supply == "raw" else TakeT(limit, supply),
        Measure(3, reset="X", dest=2),
        Parity(inverse, direct),
        When(2, "Z", 1),
    )


def compile_auto_t(target=2, *, inverse=False, limit=3, direct=False):
    """Auto-correct a factory T with two disposable scratch wires.

    The two highest numbered wires other than target are scratch, replaced
    by |0> at exit. m3 is preserved. The two-CNOT program stores the T
    and helper reads in m0 and m1, and a discarded scratch read in m2.

    Set direct=True when the X/Y reader is available and the caller does
    not need these particular measurement records. The direct program
    stores the basis selector, Z predicate and scratch read in m0..m2.
    D2 is the physical target of the two ZZ measurements.
    """
    if type(target) is not int or target not in range(5) or type(inverse) is not bool:
        raise ValueError("expected a data wire and a boolean inverse")
    if type(direct) is not bool:
        raise ValueError("expected a boolean direct flag")
    i = 2 if direct else min(target, 2)
    move = () if target == i else (Clifford((("SWAP", *sorted((i, target))),)),)
    if direct:
        body = compile_parity_t(inverse=inverse, limit=limit, direct=True)
        return (*move, *body, *move)
    # The two CNOTs entangle both resources before either is measured.
    # For T dagger the S branch must supply S dagger, hence an extra
    # Z when the first bit is zero.
    return (
        *move,
        TakeT(limit),
        Clifford((("SWAP", 3, 4),)),
        Measure(4, reset="Y", dest=2),
        Clifford((("CX", i, 3), ("CX", i, 4))),
        Measure(3, dest=0),
        Measure(4, "Z" if inverse else "X", dest=1, when=0),
        When(i, "Z", 1),
        *((When(i, "Z", 0, invert=True),) if inverse else ()),
        *move,
    )


def compile_toffoli(a, b, target, *, limit=3):
    """Conjugate CCZ by a pair of data Hadamards."""
    h = compile_h(target)
    return (h, *compile_ccz(a, b, target, limit=limit), h)


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(
        description="Compile and check a Lake parity phase."
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("mask", nargs="?", type=lambda s: int(s, 0), help="D0 is the low bit")
    mode.add_argument("--supply", choices=("raw", "distilled", "cultivated"),
                      help="compile a direct adaptive T on D2 with D3 and D4 as scratch")
    parser.add_argument("--inverse", action="store_true", help="request T dagger")
    parser.add_argument("--limit", type=int, choices=(1, 2, 3), default=3)
    parser.add_argument("-o", "--output", type=Path, help="write the binary request")
    parser.add_argument(
        "--rom", type=Path, help="write the shared 30-route command table"
    )
    args = parser.parse_args()
    if args.supply:
        ops = compile_parity_t(supply=args.supply, direct=True, inverse=args.inverse, limit=args.limit)
        wire = pack_sequence(op.to_bytes() for op in ops)
        for op in unpack_sequence(wire):
            print(*op.listing(), sep="\n")
    else:
        compiled = compile_phase(args.mask, inverse=args.inverse, limit=args.limit)
        wire = compiled.to_bytes()
        print(*compiled.listing(), sep="\n")
        print(
            f"{len(wire) * 8} bits, {compiled.limit} attempts, checked success and exhaustion"
        )
    print(wire.hex())
    if args.output:
        args.output.write_bytes(wire)
    if args.rom:
        args.rom.write_bytes(b"".join(ROUTE_PACKETS.values()))
