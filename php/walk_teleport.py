"""Drive the measured Bell receiver using only the common prefix for feedback."""

from dataclasses import dataclass, replace
from functools import cached_property
from random import Random

from .walk_box_decoder import Boxes
from .walk_teleport_circuit import SELECT, ZZ, Z, X
from .walk_teleport_factory import decode_joined
from .walk_teleport_logical import T_STATE, score, score_identity
from .walk_teleport_noise import model, delays, physical_filter, filter_prefix


def bit(word, field):
    return int(bool(word & field))


def assess(resource, actual, installed, delta):
    """Score via the three signed output comparisons.

    The actual state before residual Paulis has amplitudes
    (r[actual], i**installed * r[1-actual]). F_Z transports the resource Z
    to the reference, so its sign contains the actual selector as well as
    the post-cut X error on R. On the S branch F_X also contains the
    selector, from conjugating the logical Y by the conditional X.
    """
    if installed is None:
        return score_identity(xd=bit(delta, ZZ), zd=bit(delta, X))
    shift = actual ^ installed
    xr = bit(delta, Z) ^ shift
    xd = xr ^ bit(delta, ZZ)
    zd = bit(delta, X) ^ (installed & shift)
    return score(resource, actual, installed, xr=xr, xd=xd, zd=zd)


@dataclass
class Experiment:
    d: int = 7
    links: int = 2
    reference: str = "tape"
    identity: bool = False
    filtered: bool = True

    @property
    def ready(self):
        return self.base.ready + (4 if self.filtered else 0)

    @cached_property
    def base(self):
        return model(self.d, None if self.identity else 0, self.links, self.reference)

    @cached_property
    def other(self):
        return model(self.d, 1, self.links, self.reference)

    @cached_property
    def early(self):
        """A separate graph with every future measurement and edge excluded."""
        m = self.base
        if self.ready >= 11 * m.circuit.pitch:
            raise ValueError("need an extra protected wait before Y launch")
        n = next(i for i, (t, _, _) in enumerate(m.pos) if t > self.ready)
        if any(t <= self.ready for t, _, _ in m.pos[n:]):
            raise ValueError("non-contiguous common prefix")
        return Boxes(
            m.pos[:n], [e for e in m.edges if max(e.detectors) < n], period=m.decoder.period
        )

    def input_pairs(self, p, seed, shots):
        """Use a common physical draw through selector close for both suffixes.

        The two compiled branches have identical gates through Y launch.
        Check the sampled prefix explicitly. The random true logical ZZ
        coin is independent of the Pauli errors because D is half a Bell
        pair. Samples are differences from the ideal Pauli-flow records.
        """
        samples = self.base.samples(p, seed, shots)
        if self.identity:
            for row in samples:
                yield (row,), None
            return
        other = self.other.samples(p, seed, shots)
        rng = Random(seed ^ 0xCCA51)
        n = len(self.early.pos)
        if self.base.pos[:n] != self.other.pos[:n]:
            raise ValueError("branches disagree before selection")
        for a, b in zip(samples, other, strict=True):
            if (a[1] ^ b[1]) & SELECT or [u for u in a[0] if u < n] != [u for u in b[0] if u < n]:
                raise ValueError("physical draw diverged before selection")
            yield (a, b), rng.getrandbits(1)

    def choose(self, draw, coin, factory=None):
        if self.identity:
            return None, None
        hits, word = draw
        raw = coin ^ bit(word, SELECT)
        graph = self.early
        early = tuple(u for u in hits if u < len(graph.pos))
        initial = 0
        if self.filtered and factory is None:
            initial, early, _ = physical_filter(self.base, early)
        if factory is None:
            fix, _, _ = graph.decode(early, self.base.scales, prefer_count=True)
        else:
            cut = replace(
                self.base.slab(early, 0), pos=graph.pos, edges=graph.columns, rows=self.ready + 1
            )
            slabs = (*factory.slabs, cut)
            if self.filtered:
                slabs, initial, _, _ = filter_prefix(slabs, graph.period, self.base)
            fix, _, _ = decode_joined(slabs, self.base.scales, graph.period, trace=False)
            fix = (fix ^ initial) >> (14 * len(factory.slabs))
            initial = 0
        return raw, raw ^ bit(fix ^ initial, SELECT)

    def run(self, draws, coin, *, factory=None, trace=False, verify=False):
        factory_wins = factory_erased = 0
        if factory is not None:
            if self.identity:
                raise ValueError("identity has no resource port")
            factory = factory.stretch(self.base.decoder.period)
        raw, installed = self.choose(draws[0], coin, factory)
        m = self.other if installed else self.base
        hits, physical = draws[int(bool(installed))]
        commits = []
        initial, groups = 0, []
        if self.filtered and hits and factory is None:
            initial, hits, groups = physical_filter(m, hits)

        def commit(radius, center, lift):
            commits.append((radius, center, lift))

        kwargs = dict(prefer_count=True, on_commit=commit if trace else None)
        resource = T_STATE
        offset = start = shift = 0
        extra = {}
        if factory is None:
            graph = m.decoder
            word, left, logs = graph.decode(hits, m.scales, **kwargs)
        else:
            slabs = (*factory.slabs, m.slab(hits, physical))
            factory_word = 0
            if self.filtered:
                slabs, factory_word, groups, stats = filter_prefix(slabs, m.decoder.period, m)
                factory_wins = stats["wins"] - len(groups)
            word, left, logs, graph, hits = decode_joined(
                slabs, m.scales, m.decoder.period, return_boxes=True, **kwargs
            )
            shift, offset, start = 14 * len(factory.slabs), factory.offset, factory.rows
            if self.filtered:
                factory_erased = stats["hits"] - len(hits) - sum(len(g) for g, _ in groups)
            word ^= factory_word
            out = factory.state(word)
            resource = out.amplitudes
            extra = dict(
                laps=35,
                hits=sum(u < offset for u in hits) + factory_erased,
                filter_winners=factory_wins,
                fidelity=out.fidelity,
                accepted=out.accepted,
                probability=out.probability,
                installed=factory.branches,
                checks=factory.verify_prefixes(
                    word,
                    m.scales,
                    m.decoder.period,
                    preprocess=filter_prefix if self.filtered else None,
                )
                if verify
                else 0,
            )
        repair = (word >> shift) ^ initial
        if not self.identity and (raw ^ bit(repair, SELECT)) != installed:
            raise ValueError("future data changed the delivered selector")
        delta = physical ^ repair
        pending = len(left)
        result = dict(
            raw=raw,
            decision=installed,
            truth=coin,
            mask=physical,
            repair=repair,
            pending=pending,
            hit_count=len(hits) + sum(len(g) for g, _ in groups) + factory_erased,
            factory=extra or None,
            filtered=len(groups) + factory_wins,
            stages=[len(stage["winners"]) for stage in logs],
        )
        if resource and not pending:
            result.update(assess(resource, coin, installed, delta))
        if trace:
            result.update(
                history(m, graph, hits, commits, start, offset, shift, groups, self.filtered)
            )
        return result


def history(m, graph, hits, commits, start, offset, shift, groups, filtered):
    """Replay at conservative comparison bounds. Use actual winners only."""
    visible = sorted(u for u in hits if u >= offset)
    active = set(visible)
    visible = sorted([*visible, *(offset + u for g, _ in groups for u in g)])
    ids = {u: i for i, u in enumerate(visible)}
    latency = [v + 4 * filtered for v in delays(m.scales)]
    boxes = []
    for g, label in groups:
        t, x, y = m.circuit.positions[g[0]]
        boxes.append(
            dict(
                t=t,
                x=x,
                y=y,
                r=0,
                at=min(m.pos[u][0] for u in g) + 4,
                hits=[ids[offset + u] for u in g],
                mask=label,
            )
        )
    for radius, (t, x, y), lift in commits:

        def inside(u):
            dt, dx, dy = graph.pos[u]
            return (
                -radius <= dt - t < radius
                and -radius <= dy - y < radius
                and (dx - x + radius) % graph.period < 2 * radius
            )

        group = sorted(u for u in active if inside(u))
        if not group:
            continue
        active.difference_update(group)
        at = min(graph.pos[u][0] for u in group) - start + latency[m.scales.index(radius)]
        boxes.append(
            dict(
                t=t - start,
                x=x * 2,
                y=y * 2,
                r=radius,
                at=at,
                hits=[ids[u] for u in group],
                mask=lift.label >> shift,
            )
        )
    return dict(
        hits=[m.circuit.positions[u - offset] for u in visible],
        boxes=sorted(boxes, key=lambda b: b["at"]),
        delays=([4] if filtered else []) + latency,
        ready=m.ready + 4 * filtered,
        deadline=12 * m.circuit.pitch,
        frames=m.circuit.frames,
    )
