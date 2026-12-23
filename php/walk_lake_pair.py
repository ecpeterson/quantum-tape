"""Two-ring 15-to-1 retry and parity-phase consumer on a live Lake stack."""

from dataclasses import asdict, replace
from random import Random

from .walk_factory_theory import signature
from .walk_lake_channel import Channel, wire
from .walk_lake_evolution import Evolution, read_flip
from .walk_lake_machine import (
    DIRECT,
    PARITY,
    carry_gate,
    fold_rows,
    hadamard_byproduct,
    inputs,
    outputs,
    packet,
    physical_steps,
    steps,
)
from .walk_lake_program import (
    CX04,
    H4,
    IDENTITY,
    Clifford,
    Image,
    Issue,
    Measure,
    Parity,
    Readout,
    TakeT,
    Target,
    When,
    issue,
    pack_sequence,
    rows_after,
    unpack_sequence,
)
from .walk_lake_sources import sample
from .walk_pair import read_check, score
from .walk_teleport_factory import Prefix


def _flip(frame, i, basis):
    return (
        (frame >> i if basis != "X" else 0) ^ (frame >> (i + 5) if basis != "Z" else 0)
    ) & 1


def delta(pair):
    return pair[0] ^ pair[1]


def score_tail(out, actual, j, data, port, consumer, inverse, tail):
    """Score in the FIX basis, then report both frames in the output basis."""
    # Pull each tail error back through its own gate and all predecessors.
    extra = 0
    for gate, error in reversed(tail):
        extra = carry_gate(gate, extra ^ error)
    result = score(out, actual, j, data, port, consumer ^ extra, inverse=inverse)
    known = 0x220 if inverse and j else 0  # Z4 conjugated through the FIX CX04
    for gate, _ in tail:
        result["residual"] = carry_gate(gate, result["residual"])
        known = carry_gate(gate, known)
    return result, known


class ReceiverTimeout(Exception):
    """An open chain has no closing face. Its frame is undefined."""


TIMINGS = ("standard", "fast", "short")


def installed_timing(timing, *, flyby):
    """Use the same schedule for a new job, its ROM and its live decoder."""
    if timing is None:
        return "fast" if flyby else "standard"
    if timing not in TIMINGS:
        raise ValueError("unknown timing profile")
    if timing != "standard" and not flyby:
        raise ValueError("fast/short timing requires the forward-only port (--flyby)")
    return timing


class Run:
    channel_class = Channel

    def _block_slots(self):
        return self.ch.active.keys()

    def _acquire(self, terminal):
        from .walk_lake_cultivation_live import acquire
        return acquire(self, terminal)

    def __init__(
        self, d=7, p=2e-6, seed=1, *, phase=0, trace=None, strike=False, input_label=0, strips=None,
        timing="standard",
    ):
        if type(input_label) is not int or not 0 <= input_label < 32:
            raise ValueError("expected a five-bit simulator input")
        if timing not in TIMINGS or timing != "standard" and (strips or d not in range(7, 18, 2)):
            raise ValueError("invalid timing or unsupported fast calendar")
        self.timing = timing
        self.packed = timing != "standard"
        self.folded = False
        self.input_label = input_label
        self.read_raw = None
        self.d, self.p, self.seed = d, p, seed
        self.rng = Random(seed)
        self.ch = self.channel_class(d, p, self.rng.getrandbits(62), phase=phase, trace=trace, strips=strips)
        self.strike = strike
        self.steps = []
        self.issues = []
        self.image = self.target = self.known_frame = None
        self.rows = IDENTITY
        self.attempts = []
        self.decisions = []
        self.evolution = Evolution()
        self.data = self.evolution.frames
        self.prepared = None
        self.requests = []
        self.h_meters = None
        self.mid = 0
        self.local_meters = None
        self.parity_signs = None
        self.projection = None
        for q in inputs("WAIT"):
            self.ch.prep(q)

    def layer(self, ops):
        """Operate on one issued layer while every live patch keeps extracting."""
        c = self.ch
        kind = ops[0][0]
        self.acquired = None
        if kind == "join":
            # In a shared guard the pair stays together through the last
            # delayed link, then the two separate patches finish the walk
            # to the preplanned X/Z read. Only 'short' moves other events.
            half = self.folded or self.timing == "short"
            masks = c.join(ops, guard=c.h // 2 if half else c.h)
        elif kind == "read":
            # An ordinary final walk on the Y input supplies expansion
            # signs. Retire the upstream X patch at this same cut.
            reset = {op[2]: op[3] for op in ops if len(op) == 4}
            reads = [op[:3] for op in ops]
            masks = [
                wire(c.active[q], "ZX".index(b)) if b != "Y" else None
                for _, b, q in reads
            ]
            before = c.h // 2 if self.folded else c.h
            c.span(before, read={q: b for _, b, q in reads if b != "Y"})
            for i, (_, b, q) in enumerate(reads):
                if b == "Y":
                    masks[i] = c.read_y(q, self.rng.getrandbits(62))
            if reset:
                truth = c.readings(masks)[0]
                if self.parity_signs is not None:
                    self.acquired = self._read_suffix(truth)
                elif self.local_meters is not None:
                    self.acquired = self._project_read(*reads[0][1:], truth[0])
                if any(b == "Y" for _, b, q in reads):
                    c.span(c.readers[-1]["rounds"])
                for q, b in reset.items():
                    if b != "Z" or q[0] != "D" or "V" + q[1] in c.active:
                        raise ValueError("no vacant decoder for replacement")
                    fresh = c.prep(q, b)
                    c.spare_until[fresh] = c.t + c.h
            c.span(c.h, prep=reset)
        else:
            prep = {}
            for _, b, q in ops:
                if b in "TY":
                    strike = self.strike and b == "T"
                    (shot,) = sample(
                        self.d, b, self.p, self.rng.getrandbits(62), seed_z=int(strike)
                    )
                    runway = 2 * (self.d + 1) if self.packed else c.h
                    if q[0] + str((int(q[1]) + 1) % 7) in c.active or shot.rounds > runway:
                        raise ValueError("occupied launch runway")
                    c.span(runway)
                    c.source(q, b, shot)
                    if strike:
                        self.strike = False
                        c.sources[-1]["strike"] = True
                else:
                    prep[q] = b
            for q, b in prep.items():
                c.prep(q, b)
            c.span(c.h, prep=prep)
            return []
        if self.h_meters is not None:
            # Each of the 64 raw records is equiprobable even for data
            # entangled with a reference. Pauli discrepancies remain in
            # the two packet lanes and do not bias this draw.
            if len(masks) != 1:
                raise ValueError("H requires a single meter per layer")
            self.h_meters.append(self.rng.getrandbits(1))
        result = list(zip(*c.readings(masks)))
        if self.parity_signs is not None:
            self.parity_signs.extend(result)
        if self.local_meters is not None:
            for op, (truth, _) in zip(ops, result, strict=True):
                if op[2][0] != "D":
                    continue
                if not self.local_meters:
                    # The old lifetime is physically measured, even on
                    # TAKE where its value need not reach a program bit.
                    _, basis, q = op[:3]
                    raw = (
                        self._project_read(basis, q, truth)
                        if self.acquired is None
                        else self.acquired
                    )
                else:
                    # The subsequent ZZ and X teleportation outcomes are
                    # each fair, independent of the delivered resource.
                    raw = self.rng.getrandbits(1)
                self.local_meters.append(raw)
        if isinstance(self.image, Readout) and kind == "read":
            # Sample the physical meter with only the truth lane. The
            # readout controller must reconstruct the logical value.
            probs = self.evolution.read_probabilities(
                self.input_label, self.image.x_mask
            )
            draw = self.rng.choices(range(32), weights=probs, k=1)[0]
            self.read_raw = draw ^ sum(
                truth << i for i, (truth, _) in enumerate(result)
            )
        c.clear(masks)
        return result

    def _project_read(self, basis, q, truth):
        i = int(q[1])
        prob = self.evolution.projection_probability(self.input_label, i, basis)
        self.projection = int(self.rng.random() < prob)
        frame = self.evolution.known ^ self.data[0]
        return self.projection ^ _flip(frame, i, basis) ^ truth

    def block(self, left, right, *, choose=None, finish=False):
        c = self.ch
        start = c.t
        if set(inputs(left) + inputs(right)) != self._block_slots():
            raise ValueError(f"invalid inputs to {left}/{right}")
        signs = [[], []]
        layers = [steps(left, packed=self.packed), physical_steps(right)]
        folded = fold_rows(left, layers[0]) if self.packed and right == "WAIT" else set()
        # Only the common prefix of the consumer exists until choose().
        deadline = 2 if right in DIRECT else 3
        if choose:
            layers[1] = layers[1][:deadline]
        parity = right in PARITY
        # An exclusive single-state source can deliver D5 without
        # starting another five-wire factory while TAKE consumes it.
        fused = (choose is not None and not parity) or (right == "TAKE" and left == "INIT")
        if fused and not self.packed:
            # Begin the next independent factory as the dock consumes D5.
            # Its first route overlaps the data return, on the other ring.
            layers[0] += [[], []] + steps("NARROW")
        # A fused acquisition can already have measured one or both
        # direct ZZs. Preserve their ordering in the signed packet and
        # make the same basis decision immediately after the second.
        if right in DIRECT and self.parity_signs:
            if not choose or layers[0] or len(self.parity_signs) > deadline:
                raise ValueError("invalid direct parity prefix")
            signs[1] = self.parity_signs.copy()
        index = len(signs[1])
        while True:
            if choose and index == deadline:
                right = right[:-1] + str(choose(signs[1][0]))
                layers[1] = physical_steps(right)
            if index >= max(map(len, layers)):
                break
            pair = [seq[index] if index < len(seq) else [] for seq in layers]
            for kind in ("prep", "join", "read"):
                queue = [
                    (lane, op)
                    for lane, layer in enumerate(pair)
                    for op in layer
                    if op[0] == kind
                ]
                if queue:
                    ops = [op for _, op in queue]
                    if c.motion and kind == "join" and any(op[1] == "X" for op in ops):
                        c.align(ops)
                    self.folded = index in folded
                    records = self.layer(ops)
                    self.folded = False
                    if c.ca.rejected:
                        raise ReceiverTimeout
                    if kind != "prep":
                        for (lane, _), bits in zip(queue, records, strict=True):
                            signs[lane].append(bits)
            index += 1
        if c.t == start and not isinstance(self.image, When):
            c.span(c.h)
        pad = 0 if c.motion else (-c.t) % c.cal.revolution
        if pad:
            c.span(pad)
        stop = c.t
        if set(outputs(left) + outputs(right)) != self._block_slots():
            raise ValueError("wrong surviving slots")
        if finish:
            c.finish()
        if c.ca.rejected:
            raise ReceiverTimeout
        packets = []
        prefetched = "HOLD" if self.packed else "NARROW"
        for name, ms in zip((prefetched if fused else left, right), signs):
            x, z = [{q: wire(c.active[q], s) for q in outputs(name)} for s in (0, 1)]
            masks = list(x.values()) + list(z.values())
            pair = []
            for lane, bits in enumerate(c.readings(masks)):
                frame = dict(zip(masks, bits))
                pair.append(
                    packet(
                        name,
                        [v[lane] for v in ms],
                        *({q: frame[m] for q, m in axis.items()} for axis in (x, z)),
                        packed=self.packed,
                    )
                )
            packets.append(pair)
            c.clear(masks)
        self.steps.append(
            {
                "start": start,
                "stop": stop,
                "left": "INIT+NARROW" if fused and not self.packed else left,
                "right": right,
                "packets": packets,
            }
        )
        return packets

    def _issue(self, block, head, checks=None):
        if self.ch.ca.rejected:
            raise ReceiverTimeout
        op = issue(self.image, self.machine, block, head, checks)
        self.issues.append(dict(t=self.ch.t, head=head, checks=checks, **asdict(op)))
        return op

    def _decision(self, record):
        """Commit a sampled physical meter and return the installed value."""
        self.decisions.append(record)
        return record["value"]

    def attempt(self):
        start = self.ch.t
        branches = 0
        pairs = []

        head = None

        def play(name, checks=None):
            gate = self._issue(len(pairs), head, checks).gate
            # Keep the historical name for CX04 in the saved browser traces.
            f, d = self.block(name, "CX" if gate == CX04 else gate or "WAIT")
            self.rows = rows_after(self.rows, gate)
            self.evolution.route(gate, d)
            pairs.append(f)
            return f

        def signatures():
            return [
                signature([x[lane] for x in pairs] + [0] * (35 - len(pairs)), branches)
                for lane in (0, 1)
            ]

        if self.prepared is None and not self.packed:
            play("INIT")
            play("NARROW")
        else:
            # A binary permutation fixes |+>^5. The fast schedule prepares
            # the five outputs directly, including on a cold start. Attribute
            # their physical discrepancies to the *output* of route one.
            # Keep both computer issues, including predicates on retries.
            cold = self.prepared is None
            before = [0, 0] if cold else self.prepared
            self.prepared = None
            first = play("INIT" if cold else "HOLD")
            second = play("HOLD")
            combined = [
                a ^ b ^ c for a, b, c in zip(before, first, second, strict=True)
            ]
            pairs[:] = [[0, 0], combined]
        for j in range(15):
            play("T+Y")
            true, fix = signatures()
            actual = self.rng.getrandbits(1)
            raw = actual ^ (true.selector >> j & 1)
            correction = fix.selector >> j & 1
            installed = raw ^ correction
            installed = self._decision(
                {
                    "t": self.ch.t,
                    "kind": "T",
                    "j": j + 1,
                    "raw": raw,
                    "correction": correction,
                    "value": installed,
                    "actual": actual,
                }
            )
            head = installed
            branches |= installed << j
            play(("S" if installed else "DUMP") + ("+NARROW" if j < 14 else ""))
        play("CHECK")
        play("WAIT_OUT")
        packet_errors = [delta(x) for x in pairs] + [0]
        coin = self.rng.random()
        out = Prefix.from_packets(packet_errors, branches, coin)
        syndrome = read_check(packet_errors, branches, coin)
        if out.accepted != (syndrome == 0):
            raise ValueError("CHECK disagrees with amplitudes")
        true, fix = signatures()
        syndrome = self._decision(
            {
                "t": self.ch.t,
                "kind": "CHECK",
                "raw": syndrome ^ (fix.z >> 1),
                "correction": fix.z >> 1,
                "value": syndrome,
            }
        )
        port = play("REJECT" if syndrome else "PORT", syndrome)
        self.attempts.append(
            {
                "start": start,
                "branches": branches,
                "syndrome": syndrome,
                "accepted": out.accepted,
                "probability": out.probability,
            }
        )
        return out, (true, fix), port, head, syndrome

    def execute(self, *, request=None, limit=None, coin=None):
        """Load one complete binary request. No host feedback during execution."""
        if self.image is not None:
            raise ValueError("this Run has already executed a job")
        if request is None:
            request = Image.bind(limit=3 if limit is None else limit).to_bytes()
        elif limit is not None:
            raise ValueError("attempt limit already encoded in the request")
        if isinstance(request, bytes) and request and request[0] >> 5 != 2:
            return self.execute_sequence([request], coins=[coin])
        return self._execute((Image.from_bytes(request),), (coin,), (), legacy=True)

    def execute_sequence(self, requests, *, coins=None, strikes=()):
        """One continuous job. Accept a wire image or an iterable of packets.

        Optional coins and zero-based request indices for first-seed Z faults
        are simulator controls. Feedback never leaves the running machine.
        """
        if self.image is not None:
            raise ValueError("this Run has already executed a job")
        wire = requests if isinstance(requests, bytes) else pack_sequence(requests)
        images = unpack_sequence(wire)
        coins = (None,) * len(images) if coins is None else tuple(coins)
        return self._execute(images, coins, tuple(strikes), legacy=False)

    def _execute(self, images, coins, strikes, *, legacy):
        if len(coins) != len(images) or any(
            bit is not None and (not isinstance(bit, int) or bit not in (0, 1))
            for bit in coins
        ):
            raise ValueError("expected one optional dock bit per request")
        if any(type(i) is not int or not 0 <= i < len(images) for i in strikes):
            raise ValueError("invalid request index for seed strike")

        if any(
            not isinstance(images[i], (Image, TakeT))
            and not (isinstance(images[i], Measure) and images[i].reset == "T")
            for i in strikes
        ):
            raise ValueError("no T seed in this request")
        c = self.ch
        through = -1
        for i, (image, coin) in enumerate(zip(images, coins, strict=True)):
            if i <= through:
                continue
            self.request_index = i
            self.image = image
            self.machine = (
                image.program.machine() if isinstance(image, (Image, TakeT)) else None
            )
            self.rows, self.target = IDENTITY, None
            self.strike = self.strike or i in strikes
            first = len(self.attempts)
            record = {
                "index": i,
                "start": c.t,
                "step": len(self.steps),
                "issue": len(self.issues),
                "prefetched": self.prepared is not None,
            }
            try:
                terminal = i + 1 == len(images)
                if isinstance(image, Readout):
                    result = self._readout(image)
                elif isinstance(image, Parity):
                    result = self._parity(image, terminal)
                elif isinstance(image, (Measure, When)):
                    result = self._adaptive(image, terminal)
                elif isinstance(image, Clifford):
                    result = self._clifford(image, terminal)
                elif isinstance(image, TakeT) and image.supply == "cultivated":
                    result = self._acquire(terminal)
                    if "through" in result:
                        through = record["through"] = result["through"]
                else:
                    result = self._program(coin, terminal=terminal, legacy=legacy)
            except ReceiverTimeout:
                # No CHECK or branch may consume an incomplete sign word.
                result = {"exhausted": False}
            status = "exhausted" if result["exhausted"] else "done"
            record.update(
                stop=c.t,
                checks=[a["syndrome"] for a in self.attempts[first:]],
                status="abort" if c.ca.rejected else status,
                target=asdict(self.target) if self.target else None,
            )
            if "through" in record:
                record["mid"] = self.mid
            if record["status"] == "done" and isinstance(image, Readout):
                record["readout"] = result["readout"]
            elif record["status"] == "done":
                record.update(
                    actual=result["actual"],
                    installed=result["installed"],
                    data=self.data.copy(),
                    known=self.evolution.known,
                    factory=None if self.prepared is None else self.prepared.copy(),
                    active=c.active.copy(),
                    pending=len(c.pending),
                    levels=[
                        (len(q), sum(map(len, fields))) for q, *fields in c.ca.fields
                    ],
                )
            if (
                isinstance(image, (Measure, When, Parity))
                and record["status"] == "done"
            ):
                record["mid"] = self.mid
            self.requests.append(record)
            if record["status"] != "done":
                break

        released = not result["exhausted"] and not c.ca.rejected
        measured = released and isinstance(self.image, Readout)
        self.known_frame = self.evolution.known if released and not measured else None
        if not legacy:
            if len(images) > 1:
                self.target = None  # a single Target cannot describe multiple phases
            result = {
                "exhausted": result["exhausted"],
                "requests": self.requests,
                "terminal_tick": c.terminal_tick,
            }
            instrument = any(
                isinstance(im, (Measure, When, TakeT, Parity)) for im in images
            )
            if released and instrument:
                result.update(
                    mid=self.mid,
                    input_label=self.input_label,
                    branch_probability=self.evolution.branch_probability(
                        self.input_label
                    ),
                )
            if measured:
                result["readout"] = self.requests[-1]["readout"]
                result["input_label"] = self.input_label
            elif released and instrument:
                result.update(
                    known_frame=self.known_frame, residual=self.evolution.residual
                )
            elif released:
                result.update(
                    fidelity=self.evolution.fidelity(),
                    residual=self.evolution.residual,
                    known_frame=self.known_frame,
                    rows=self.evolution.rows,
                    powers=None
                    if self.evolution.powers is None
                    else self.evolution.powers.copy(),
                )
        result.update(
            d=self.d,
            p=self.p,
            seed=self.seed,
            phase=c.ca.phase,
            attempts=self.attempts,
            ticks=c.t,
            hits=len(c.hits),
            faults=c.faults,
            changes=len(c.changes),
            rejected=bool(c.ca.rejected),
            released=released,
        )
        return result

    def _finish_exhausted(self):
        self.ch.finish()

    def _readout(self, image):
        """One final simultaneous destructive read. No post-measurement frame."""
        self.issues.append({"t": self.ch.t, "block": 42, "x_mask": image.x_mask})
        left = "EMPTY" if self.prepared is None else "HOLD"
        _, pair = self.block(left, image, finish=True)
        correction = (
            read_flip(self.data[1] ^ self.evolution.known, image.x_mask) ^ pair[1]
        )
        outcome = {
            "x_mask": image.x_mask,
            "raw": self.read_raw,
            "correction": correction,
            "value": self.read_raw ^ correction,
        }
        self.decisions.append(dict(t=self.steps[-1]["stop"], kind="READ", **outcome))
        return {"exhausted": False, "readout": outcome}

    def _adaptive(self, image, terminal):
        """A guard reads old m bits. Only a retiring measurement writes m."""
        before = self.mid
        if isinstance(image, Measure):
            right = replace(image, basis=image.effective(before), when=None)
            self.local_meters = []
            block = 44
        else:
            right = "WAIT"
            block = 45
        self.issues.append(
            {
                "t": self.ch.t,
                "block": block,
                "mid": before,
                "instruction": asdict(image),
            }
        )
        left = "EMPTY" if self.prepared is None else "HOLD"
        hold, pair = self.block(left, right, finish=terminal)
        if self.prepared is not None:
            self.prepared = [a ^ b for a, b in zip(self.prepared, hold, strict=True)]
        t = self.steps[-1]["stop"]
        i = image.wire
        if isinstance(image, Measure):
            (raw,) = self.local_meters
            correction = _flip(self.data[1] ^ self.evolution.known, i, right.basis) ^ (
                pair[1] >> 10
            )
            value = self._decision(
                {
                    "t": t,
                    "kind": "MR",
                    "wire": i,
                    "basis": right.basis,
                    "reset": image.reset,
                    "dest": image.dest,
                    "before": before,
                    "raw": raw,
                    "correction": correction,
                    "value": raw ^ correction,
                }
            )
            self.mid = (before & ~(1 << image.dest)) | (value << image.dest)
            self.evolution.project(i, right.basis, self.projection, image.reset, pair)
            self.local_meters = None
        else:
            enabled = image.enabled(before)
            self.evolution.conditional_pauli(i, image.axis, enabled, pair)
            self.decisions.append(
                {
                    "t": t,
                    "kind": "WHEN",
                    "wire": i,
                    "axis": image.axis,
                    "source": image.source,
                    "invert": image.invert,
                    "before": before,
                    "value": int(enabled),
                }
            )
        return {"exhausted": False, "actual": None, "installed": None}

    def _parity(self, image, terminal, *, prefix=()):
        from .walk_lake_parity import (
            parity,
            project,
            project_direct,
            sample_prefix,
            sample_suffix,
        )

        ev = self.evolution
        self.issues.append({"t": self.ch.t, "block": 46, "inverse": image.inverse})
        self.parity_signs = list(prefix)
        actual = ev.known ^ self.data[0]
        estimate = ev.known ^ self.data[1]
        e, f = sample_prefix(ev, self.input_label, self.rng)
        j = None

        def choose(_):
            nonlocal j
            # Only the XOR of these two local signs is needed by the controller.
            # The relay's incoming X flips both and cancels.
            (t0, s0), (t1, s1) = self.parity_signs
            u = e ^ t0 ^ ((actual >> 2 ^ actual >> 3) & 1)
            v = f ^ t1 ^ ((actual >> 3 ^ actual >> 4) & 1)
            fix = s0 ^ s1 ^ ((estimate >> 2 ^ estimate >> 4) & 1)
            j = self._decision(
                {
                    "t": self.ch.t,
                    "kind": "BASIS",
                    "meters": [u, v],
                    "raw": u ^ v,
                    "correction": fix,
                    "inverse": image.inverse,
                    "value": u ^ v ^ fix ^ image.inverse,
                }
            )
            return j

        suffix = meters = None

        def acquire(truth):
            # The helper's XX result precedes the read layer.
            nonlocal suffix, meters
            suffix = sample_suffix(
                ev, self.input_label, self.rng, e, f, j, direct=image.direct
            )
            if image.direct:
                flips = (actual >> 8, (actual >> 9) ^ (j & (actual >> 4)))
            else:
                truth = [self.parity_signs[2][0], *truth]
                flips = (actual >> 9, actual >> 8, actual >> 4, 0)
            meters = [
                m ^ v ^ (x & 1) for m, v, x in zip(suffix, truth, flips, strict=True)
            ]
            return sum(m << i for i, m in enumerate(meters))

        self._read_suffix = acquire
        left = "EMPTY" if self.prepared is None else "HOLD"
        hold, packet = self.block(
            left, "DIR0" if image.direct else "PAR0", choose=choose, finish=terminal
        )
        if self.prepared is not None:
            self.prepared = [a ^ b for a, b in zip(self.prepared, hold, strict=True)]
        self._read_suffix = None
        q = meters[0] ^ meters[1] if image.direct else parity(*meters, j)
        raw = sum(m << i for i, m in enumerate(meters))
        value = self._decision(
            {
                "t": self.steps[-1]["stop"],
                "kind": "PARITY",
                "meters": meters,
                "raw": raw,
                "correction": 0,
                "value": j | q << 1,
                "before": self.mid,
                "after": (self.mid & 12) | j | q << 1,
            }
        )
        self.mid = (self.mid & 12) | value
        apply = project_direct if image.direct else project
        apply(ev, e, f, j, *suffix, packet, value >> 1)
        self.parity_signs = None
        return {"exhausted": False, "actual": None, "installed": None}

    def _take(self, out, factory, port, head, terminal):
        """Deliver a raw accepted state onto fresh D4 without a T gate or S decision."""
        self._issue(43, head)
        self.local_meters = []
        self.prepared, pair = self.block("INIT", "TAKE", finish=terminal)
        _, zz, x = self.local_meters
        frames = [
            (s.x0 | ((s.z & 1) << 1)) ^ p for s, p in zip(factory, port, strict=True)
        ]
        teleport = zz | (x << 1)
        self.evolution.project(
            4,
            "Z",
            self.projection,
            "T",
            pair,
            resource=out,
            resource_frames=frames,
            teleport=teleport,
        )
        self.decisions.append(
            {
                "t": self.steps[-1]["stop"],
                "kind": "TAKE",
                "raw": self.local_meters,
                "value": teleport,
            }
        )
        self.local_meters = None
        return {"exhausted": False, "actual": None, "installed": None}

    def _clifford(self, image, terminal):
        """Run cold or carry an already prepared factory through these gates."""
        for k, gate in enumerate(image.gates):
            op = Issue(36 + k, 0, 0, 0, gate)
            self.issues.append(dict(t=self.ch.t, head=None, checks=None, **asdict(op)))
            left = "EMPTY" if self.prepared is None else "HOLD"
            self.h_meters = [] if gate == H4 else None
            hold, pair = self.block(
                left, gate, finish=terminal and k + 1 == len(image.gates)
            )
            if self.prepared is not None:
                self.prepared = [
                    a ^ b for a, b in zip(self.prepared, hold, strict=True)
                ]
            self.evolution.route(gate, pair)
            if self.h_meters is not None:
                byproduct = hadamard_byproduct(self.h_meters)
                self.evolution.known ^= byproduct
                self.decisions.append(
                    {
                        "t": self.steps[-1]["stop"],
                        "kind": "H",
                        "raw": self.h_meters,
                        "value": byproduct,
                        "known": self.evolution.known,
                    }
                )
                self.h_meters = None
        return {"exhausted": False, "actual": None, "installed": None}

    def _cultivate(self, attempt, reports, expected):
        """Advance the data ring through one independent station attempt."""
        from .walk_lake_cultivation_live import LAP
        self.ch.span(LAP)
        return expected

    def _cultivated_issue(self, attempt, block, pc):
        self.issues.append(dict(t=self.ch.t, block=block, pc=pc, before=0, after=0,
                                supply="cultivated", attempt=attempt,
                                checks=0 if block == 34 else None))

    def _program(self, coin, *, terminal, legacy):
        for _ in range(self.image.limit):
            out, factory, port, head, syndrome = self.attempt()
            if not syndrome:
                break
        result = {"exhausted": bool(syndrome)}
        if not syndrome and isinstance(self.image, TakeT):
            return self._take(out, factory, port, head, terminal)
        if not syndrome:
            inverse = self._issue(35, head).inverse
            actual = self.rng.getrandbits(1) if coin is None else coin

            def choose(zz):
                true, fix = [
                    factory[k].x0
                    ^ (self.data[k] >> 4 & 1)
                    ^ (port[k] & 1)
                    ^ zz[k]
                    ^ (self.evolution.known >> 4 & 1)
                    for k in (0, 1)
                ]
                raw = actual ^ true
                j = raw ^ fix ^ inverse
                return self._decision(
                    {
                        "t": self.ch.t,
                        "kind": "DOCK",
                        **({"inverse": True} if inverse else {}),
                        "raw": raw,
                        "correction": fix,
                        "value": j,
                        "actual": actual,
                    }
                )

            tail = self.image.tail
            self.prepared, consumer = self.block(
                "INIT", "FIX0", choose=choose, finish=terminal and not tail
            )
            j = self.decisions[-1]["value"]
            if (delta(consumer) >> 10) ^ (delta(self.data) >> 4 & 1) ^ out.x ^ (
                delta(port) & 1
            ) != j ^ actual ^ inverse:
                raise ValueError("late selector change")
            mask = self.rows[4]
            prior = delta(self.data)
            self.evolution.dock(
                out, actual, j, inverse, [s.z & 1 for s in factory], port, consumer
            )
            self.rows = rows_after(self.rows, CX04)
            errors = []
            for k, gate in enumerate(tail):
                hold, packet = self.block(
                    "HOLD", gate, finish=terminal and k + 1 == len(tail)
                )
                self.prepared = [
                    a ^ b for a, b in zip(self.prepared, hold, strict=True)
                ]
                self.evolution.route(gate, packet)
                self.rows = rows_after(self.rows, gate)
                errors.append((gate, delta(packet)))
            self.target = Target(self.rows, mask, -1 if inverse else 1)
            if legacy:
                # Preserve the historical residual convention and recordings.
                # The old score keeps the resource's Z in its amplitudes.
                scored, known = score_tail(
                    out, actual, j, prior, delta(port), delta(consumer), inverse, errors
                )
                if (
                    known != self.evolution.known
                    or abs(scored["fidelity"] - self.evolution.fidelity()) > 1e-12
                ):
                    raise ValueError("sequence and single-request scorers disagree")
                result.update(scored)
            result.update(actual=actual, installed=j)
        else:
            self._finish_exhausted()
            if not self.ch.ca.rejected:
                self.target = Target(self.rows)
        return result

    def record(self):
        c = self.ch
        return {
            "steps": self.steps,
            "decisions": self.decisions,
            "life": list(map(asdict, c.geo.life)),
            "contacts": list(map(asdict, c.links)),
            **({"strips": c.motion.record()} if c.motion else {}),
            **({"data_phase": self.data_phase} if getattr(self, "data_phase", 0) else {}),
            "sources": c.sources,
            **({"readers": c.readers} if c.readers else {}),
            "hits": c.hits,
        }


if __name__ == "__main__":
    import argparse
    import json
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Execute a binary Lake request.")
    parser.add_argument("request", type=Path)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument(
        "--input-label",
        type=lambda s: int(s, 0),
        default=0,
        help="five-bit simulated basis input for terminal measurements",
    )
    parser.add_argument("--p", type=float, default=2e-6)
    parser.add_argument("--strike", action="store_true", help="add Z on first T seed")
    parser.add_argument(
        "--strike-at",
        action="append",
        type=int,
        default=[],
        help="add Z to first T seed of a zero-based sequence request",
    )
    parser.add_argument(
        "--coin", type=int, choices=(0, 1), help="fix the ideal dock coin"
    )
    parser.add_argument("--trace", type=Path, help="save issue log and physical blocks")
    parser.add_argument(
        "--rtl", action="store_true", help="drive this job with Icarus RTL"
    )
    parser.add_argument(
        "--spatial",
        action="store_true",
        help="run the walking RTL banks at 100 clocks per comparison",
    )
    parser.add_argument(
        "--protected",
        action="store_true",
        help="use physical parity pins and triplicated resident control",
    )
    from .walk_lake_strips import Strips

    layout = parser.add_mutually_exclusive_group()
    layout.add_argument("--flyby", action="store_true",
                        help="protected 8/9-panel RTL with a forward-only two-panel Bell port")
    layout.add_argument("--turnout", nargs=2, type=int, metavar=("FACTORY", "COMPUTER"),
                        help="protected six-row RTL, with a short Bell loop on each module")
    layout.add_argument("--lengths", nargs=4, type=int, metavar=("F", "W", "D", "V"),
                        default=Strips().lengths, help="physical panel counts, at least seven per strip")
    layout.add_argument("--continuous", action="store_true",
                        help="legacy seven-panel rings with fully coupled rows")
    parser.add_argument("--data-phase", type=int, choices=range(9), default=0,
                        help="advance both computer lanes this many panels at reset (--flyby)")
    parser.add_argument("--timing", choices=TIMINGS,
                        help="defaults to fast with --flyby and standard elsewhere. "
                             "Use standard for gallery recordings, short for shorter split waits.")
    args = parser.parse_args()
    if args.data_phase and not args.flyby:
        parser.error("--data-phase requires --flyby")
    try:
        args.timing = installed_timing(args.timing, flyby=args.flyby)
    except ValueError as exc:
        parser.error(str(exc))
    args.protected |= args.flyby or args.turnout is not None
    args.spatial |= args.protected
    backend = Run
    if args.rtl or args.spatial:
        from functools import partial

        from .walk_lake_rtl import RTLRun

        backend = partial(RTLRun, spatial=args.spatial, protected=args.protected, flyby=args.flyby,
                          data_phase=args.data_phase, turnout=tuple(args.turnout) if args.turnout else None)
    simulation = backend(
        p=args.p, seed=args.seed, strike=args.strike, input_label=args.input_label, timing=args.timing,
        strips=None if args.continuous or args.turnout or args.flyby else Strips(tuple(args.lengths))
    )
    payload = args.request.read_bytes()
    if payload and payload[0] >> 4 == 10:
        count = 1 + (payload[0] & 15)
        summary = simulation.execute_sequence(
            payload, coins=[args.coin] * count, strikes=args.strike_at
        )
    else:
        if args.strike_at:
            parser.error("--strike-at requires a sequence")
        summary = simulation.execute(request=payload, coin=args.coin)
        summary.update(
            target=asdict(simulation.target) if simulation.target else None,
            known_frame=simulation.known_frame,
        )
    if args.rtl or args.spatial:
        summary["rtl"] = simulation.rtl
    if args.flyby:
        from .walk_lake_aperture import LENGTHS
        from .walk_lake_flyby_gates import apertures

        c = simulation.ch
        layout_run = dict(simulation.record(), d=simulation.d, timers=c.cal.timers, terminal=c.t)
        ports = apertures(layout_run)
        for port in ports:
            local_guard = c.h // 2 if args.timing == "short" else c.h
            port["wait"] = port["join"] - port["birth"] - 2*c.h - local_guard
        summary["timing"] = args.timing
        if args.data_phase:
            summary["data_phase"] = args.data_phase
        summary["flyby"] = dict(lengths=[n for n in LENGTHS for _ in range(2)], apertures=ports)
    if args.turnout:
        from .walk_lake_turnout import schedule

        layout_run = dict(simulation.record(), d=simulation.d, terminal=simulation.ch.t)
        deliveries = schedule(layout_run, tuple(args.turnout))
        summary["turnout"] = dict(lengths=args.turnout, deliveries=[
            dict(birth=p.birth, split=p.split, exits=p.starts, delivered=p.ready)
            for p, _ in deliveries
        ])
    if simulation.ch.motion:
        from .walk_lake_strips import BANKS
        m = simulation.ch.motion
        summary["strips"] = dict(lengths=m.layout.lengths, banks=BANKS,
                                 reservations=len(m.arrivals),
                                 alignment_rounds=m.reserve * len(m.arrivals),
                                 displacement=m.distances)
    print(json.dumps(summary, indent=2))
    if args.trace:
        trace = {
            "summary": summary,
            "issues": simulation.issues,
            "steps": simulation.steps,
            "decisions": simulation.decisions,
        }
        if simulation.ch.motion or args.turnout or args.flyby:
            trace.update(simulation.record())
        args.trace.write_text(json.dumps(trace, indent=2, default=asdict) + "\n")
