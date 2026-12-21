"""The two-ring parity-phase program under physical noise and factory retries.

The decoder sees only detector changes. Pauli truth fields and conditional
amplitudes are used by the simulator to generate reports and score returns.
"""

from collections import Counter
from dataclasses import dataclass, replace
from functools import lru_cache
from math import sqrt
from random import Random

from .walk_factory_theory import mass, signature
from .walk_pair_graph import Tape, field
from .walk_pair_parts import part, noisy
from .walk_stream_inputs import _samples
from .walk_teleport_factory import Prefix, _schedule


def cx(frame):
    """Conjugate a Pauli through the remote CX(0,4)."""
    return frame ^ ((frame & 1) << 4) ^ ((frame & 512) >> 4)


def transport(segments, word):
    frame = 0
    for index, gate in segments:
        if gate == "CX":
            frame = cx(frame)
        frame ^= field(word, index)
    return frame


def score(resource, actual, installed, data, port, consumer, *, inverse=False):
    """Conditional entanglement fidelity for the five-wire parity phase.

    Strip the factory X discrepancy from its resource amplitudes: it is
    already present in the difference between raw and ideal parity.
    The paired states with parity 0 and 1 each occupy half the dimension.
    A Pauli with nonzero X or Z outside the parity subgroup has trace zero
    against any function of parity.
    """
    r = resource.amplitudes
    if resource.x:
        r = r[::-1]
    delta = data ^ ((((port >> 1) & 1) ^ (installed & (data >> 4))) << 9)
    output = cx(delta) ^ (consumer & 1023)
    even, odd = r[actual], (1j**installed) * r[1 - actual]
    overlap = 0j
    if inverse and installed:
        # Installing S on the complemented result produces Z T dagger.
        # The physical output frame absorbs that known Z.
        odd = -odd
    if output in (0, 544):
        sign = -1 if output else 1
        overlap = (even + sign * complex(1, 1 if inverse else -1) / sqrt(2) * odd) / sqrt(2)
    return dict(
        fidelity=min(1.0, abs(overlap) ** 2), residual=output, resource_fidelity=resource.fidelity
    )


def read_check(packets, branches, coin):
    """X readout on F1..F4, in the decoder's frame. F1 is the low bit.

    Moving a Z through each X measurement exchanges its two outcomes.
    Thus the all-positive probability with these four signs toggled is
    the probability of that particular readout. Use the same uniform
    variate and put acceptance first to preserve the binary experiment.
    """
    sig = signature(packets, branches)
    for check in range(16):
        weight, _ = mass(replace(sig, z=sig.z ^ (check << 1)), branches)
        if coin < weight:
            return check
        coin -= float(weight)
    raise ValueError("invalid check distribution")


@dataclass
class Attempt:
    indices: list
    branches: int
    coin: float
    names: list
    start: int
    accepted: bool = False
    probability: float = 0.0
    syndrome: int = 0

    def packets(self, word):
        # The last factory frame is captured just before the handoff lap.
        # PORT has its own packet including the F0 walk and D5 delivery.
        return [field(word, i) for i in self.indices] + [0]

    def state(self, word):
        return Prefix.from_packets(self.packets(word), self.branches, self.coin)

    def check(self, word):
        out = self.state(word)
        self.syndrome = read_check(self.packets(word), self.branches, self.coin)
        self.accepted = self.syndrome == 0
        if self.accepted != out.accepted:
            raise ValueError("inconsistent acceptance")
        self.probability = out.probability

    def record(self):
        return dict(
            accepted=self.accepted,
            probability=self.probability,
            syndrome=self.syndrome,
            branches=self.branches,
            names=self.names,
        )


def _draw(d, p, name, seed, n=1):
    from .walk_pair_readouts import capturing, draw

    if capturing():
        return draw(d, p, name, seed, n)
    if not p:
        return [((), 0)] * n
    return _samples(noisy(d, name, p), seed, n)


def _draws(d, p, rng, names):
    """Batch identical gates within this job. Never reuse a noise sample."""
    groups = {
        k: iter(_draw(d, p, k, rng.getrandbits(62), n)) for k, n in sorted(Counter(names).items())
    }
    return [next(groups[k]) for k in names]


@lru_cache(maxsize=4)
def _selector_end(d):
    times = []
    for name in ("FIX0", "FIX1"):
        piece = part(d, name)
        times.append(
            max(
                piece.pos[v][0] for edge in piece.edges if edge.label & 1024 for v in edge.detectors
            )
        )
    if times[0] != times[1]:
        raise ValueError("branches disagree at the selector")
    return times[0]


@lru_cache(maxsize=8)
def seam(d, paulis):
    from .walk_pair_port import build

    c = build(d)
    return c.witness(paulis), c.seam_fault(paulis)


def _xor(draw, extra, fault=None):
    from .walk_pair_readouts import Readouts, seam_flips

    hits = tuple(sorted(set(draw[0]) ^ set(extra[0])))
    if isinstance(draw[0], Readouts):
        hits = Readouts(hits, draw[0].raw ^ seam_flips(fault, extra))
    return hits, draw[1] ^ extra[1]


class Run:
    def __init__(self, d, p, seed, *, fault=None, policy="guard", fast=False):
        self.d, self.p, self.seed = d, p, seed
        self.lap = 14 * (d + 1)
        self.rng = Random(seed)
        self.tape = Tape(d, policy=policy, fast=fast)
        self.fault = fault
        self.attempts = []
        self.segments = []
        self.invert_s = False

    def attempt(self):
        """Generate the factory and five occupied computational memories together."""
        d, p, rng, L = self.d, self.p, self.rng, self.lap
        start = len(self.attempts) * 35 * L
        branches = rng.getrandbits(15)
        names = list(_schedule(branches))
        ops = names[:34]
        draws = _draws(d, p, rng, ops)
        memory = ["WAIT"] * 34 + ["WAIT" if self.attempts else "CX"]
        registers = _draws(d, p, rng, memory)
        job = Attempt([], branches, rng.random(), names, start)
        self.attempts.append(job)
        for i in range(34):
            t = start + i * L
            job.indices.append(self.tape.add(part(d, ops[i]), t, draws[i]))
            index = self.tape.add(part(d, "WAIT"), t, registers[i], True)
            self.segments.append((index, "WAIT"))
        t = start + 34 * L
        # CHECK results close before the release/reject decision. No
        # release or rejection gate, edge, or output probe is visible.
        decision = self.tape.solve(through=t - 1)
        job.check(decision.word ^ self.tape.faults)
        job.names[-1] = "PORT" if job.accepted else "REJECT"
        last = job.names[-1]
        (draw,) = _draw(d, p, last, rng.getrandbits(62))
        if self.fault and job.accepted:
            draw = _xor(draw, *seam(d, self.fault))
        self.port = self.tape.add(part(d, last), t, draw)
        self.segments.append(
            (self.tape.add(part(d, memory[-1]), t, registers[-1], True), memory[-1])
        )
        return job

    def selector(self, word):
        """Linear part of the S request for a physical or a repair word."""
        a = self.attempts[-1]
        fx = signature(a.packets(word), a.branches).x0
        parity = (transport(self.segments, word) >> 4) & 1
        return fx ^ parity ^ (field(word, self.port) & 1) ^ ((field(word, self.tail) >> 10) & 1)

    def choose_dock(self, raw, early):
        """Resolve the live branch before the simulator installs its suffix."""
        return raw ^ self.selector(early.word) ^ self.invert_s

    def verify(self, final):
        """Replay every upstream deadline without later detector data."""
        checks = 0
        for attempt in self.attempts:
            for i in (*range(2, 32, 2), 33):
                prefix = self.tape.solve(through=attempt.start + (i + 1) * self.lap - 1)
                diff = attempt.packets(prefix.word ^ final)
                if any(diff[:i]) or (i != 33 and diff[i] & 1024):
                    raise ValueError("future changed a factory decision")
                checks += 1
        return checks

    def execute(self, *, record=False, verify=False, limit=3, coin=None):
        if limit < 1:
            raise ValueError("need at least one attempt")
        d, p, rng, L = self.d, self.p, self.rng, self.lap
        for _ in range(limit):
            job = self.attempt()
            if job.accepted:
                break
        t = len(self.attempts) * 35 * L
        info = dict(
            d=d,
            p=p,
            seed=self.seed,
            attempts=[a.record() for a in self.attempts],
            cx_count=sum(k == "CX" for i, k in self.segments),
            laps=35 * len(self.attempts),
        )
        if not job.accepted:
            return dict(**info, exhausted=True)
        # The new factory starts while D5 is consumed. Its second lap is
        # independent of the choice of S in the adjacent computer strip.
        for i, name in enumerate(("INIT", "NARROW")):
            (sample,) = _draw(d, p, name, rng.getrandbits(62))
            self.tape.add(part(d, name), t + i * L, sample)
        seed = rng.getrandbits(62)
        actual = rng.getrandbits(1) if coin is None else coin
        (sample,) = _draw(d, p, "FIX0", seed)
        self.tail = self.tape.add(part(d, "FIX0"), t, sample, True)
        raw = actual ^ self.selector(self.tape.faults)
        ready = t + _selector_end(d) + self.tape.delays[-1]
        if ready >= t + L:
            raise ValueError("selector missed its operating window")
        early = self.tape.solve(through=ready)
        j = self.choose_dock(raw, early)
        if j:
            (alternate,) = _draw(d, p, "FIX1", seed)
            self.change_suffix(alternate, ready)
        result = self.tape.solve(record=record, selector=self.selector)
        if raw ^ self.selector(result.word) ^ self.invert_s != j:
            raise ValueError("late correction changed S request")
        delta = self.tape.faults ^ result.word
        for attempt in self.attempts:
            state = attempt.state(delta)
            if (
                state.accepted != attempt.accepted
                or state.probability != attempt.probability
                or read_check(attempt.packets(delta), attempt.branches, attempt.coin)
                != attempt.syndrome
            ):
                raise ValueError("late correction changed CHECK")
        info.update(
            laps=info["laps"] + 2,
            cx_count=info["cx_count"] + 1,
            exhausted=False,
            raw=raw,
            decision=j,
            truth=actual,
            ready=ready,
            deadline=t + L,
            pending=result.pending,
            hit_count=result.hits,
            filtered=result.filters,
            stages=result.stages,
            checked=self.verify(result.word) if verify else 0,
        )
        if self.tape.policy != "guard" or self.tape.fast:
            info.update(forwarded=result.forwarded, replacements=result.replacements)
        if not result.pending:
            data = transport(self.segments, delta)
            port, consumer = field(delta, self.port), field(delta, self.tail)
            info.update(score(state, actual, j, data, port, consumer, inverse=self.invert_s))
            # These cut-dependent frame differences are diagnostics. Only
            # the complete five-wire score is invariant across all cuts.
            info.update(data=data, port=port, consumer=consumer)
        if record:
            info.update(result.history)
            if self.fault:
                _, (_, _, (u, v), paulis) = seam(d, self.fault)

                def site(q):
                    y, x = divmod(q, L // 2)
                    return [2 * x + y % 2, y]

                info["fault"] = [t - (2 * d + 2), *site(u), *site(v), paulis]
            if any(b["selector"] and b["at"] > ready for b in info["boxes"]):
                raise ValueError("record contains a late selector commit")
            if sum(b["selector"] for b in info["boxes"]) % 2 != raw ^ j ^ self.invert_s:
                raise ValueError("selector trace mismatch")
        return info

    def change_suffix(self, draw, ready):
        """Replace only the counterfactual suffix, retaining every shared check."""
        tape = self.tape
        old = tape.blocks[-1]
        new = part(self.d, "FIX1")
        if old.piece.inputs != new.inputs or old.piece.outputs != new.outputs:
            raise ValueError("different data cuts")

        def prefix(piece, hits):
            return [(v, piece.pos[v]) for v in hits if old.start + piece.pos[v][0] <= ready]

        if prefix(old.piece, old.hits) != prefix(new, draw[0]) or ((old.word ^ draw[1]) & 1024):
            raise ValueError("uncoupled prefix")
        for v in set(draw[0]) ^ set(old.hits):
            tape.hits.symmetric_difference_update((tape.address(self.tail, v),))
        tape.faults ^= (old.word ^ draw[1]) << (14 * self.tail)
        old.piece, old.hits, old.word = new, *draw
        for i, (x, y) in enumerate(new.outputs, len(new.pos) - len(new.outputs)):
            tape.ports[old.start + new.rows, x, y + 2 * old.dy] = self.tail, i
