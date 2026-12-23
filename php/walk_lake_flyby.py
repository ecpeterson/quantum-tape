"""Two-panel Bell aperture. The RTL and Python controllers share a contact model."""

from .walk_lake_aperture import LENGTHS, PAIR, check_phase, rendezvous
from .walk_lake_channel import Contact, meter
from .walk_lake_gallery import compile_examples
from .walk_lake_pair import Run, installed_timing
from .walk_lake_turnout import local_join


class _Alternating:
    """Wrap a live sampler for one uninterrupted join on all four lanes.

    Reversing changes the extraction gates, never the syndrome cut. There
    is still just one call to Channel.span for the whole joint.
    """

    def __init__(self, sampler, pitch, start):
        self.start = start
        self.sampler = sampler
        self.pitch = pitch

    def batch(self, t, n, shape, *, prep, read, join, split):
        if t != self.start:
            yield from self.sampler.batch(t, n, shape, prep=prep, read=read, join=join, split=split)
            return
        for at in range(0, n, self.pitch):
            leg = min(n - at, self.pitch)
            first, last = at == 0, at + leg == n
            yield from self.sampler.batch(
                t + at, leg, shape, west=bool((at // self.pitch) % 2),
                prep=prep if first else None, read=read if last else None,
                join=first and join, split=last and split,
            )


class _FlybyRun(Run):
    """Reschedule just the PORT layer of the handoff experiment."""

    def __init__(self, *, reverse, timing=None, data_phase=0, **kwargs):
        super().__init__(timing=installed_timing(timing, flyby=not reverse), **kwargs)
        if reverse and data_phase:
            raise ValueError("data_phase requires the forward port")
        self.data_phase = check_phase(data_phase)
        self.flyby = not reverse
        self.reverse = reverse
        # Only the forward one-pitch XX contact uses the resident rule.
        # Earlier long joints and the reversing control keep their charts.
        self.ch.geo.resident = not reverse
        self.wait = self.aperture = None

    def layer(self, ops):
        for kind, basis, *slots in ops:
            if kind == "join" and (kind, basis, *slots) != PAIR:
                if not local_join(*slots, "ZX".index(basis), LENGTHS):
                    raise ValueError("nonlocal joint outside aperture")
        if PAIR not in ops:
            return super().layer(ops)

        # Local contacts follow the installed split policy. Only the
        # forward-only run serializes them before the full-guard Bell link.
        c = self.ch
        index = ops.index(PAIR)
        local = ops[:index] + ops[index + 1:]
        if any(set(op[2:]) & set(PAIR[2:]) for op in local):
            raise ValueError("overlapping joints")
        result = super().layer(local) if local and not self.reverse else []
        pitch = 2 * (self.d + 1)
        start = rendezvous(c.t, pitch, data_phase=self.data_phase)
        self.wait = start - c.t
        for offset in range(0, self.wait, 1022):
            c.span(min(self.wait - offset, 1022))  # even 10-bit row counts

        if self.reverse:
            # All simultaneous joints and idle rectangles have the same
            # displacement at every tick. Restore ordinary forward motion
            # for the split guard. The original meter order is unchanged.
            first = len(c.links)
            sampler = c.sampler
            if sampler:
                c.sampler = _Alternating(sampler, pitch, start)
            try:
                result = super().layer(ops)
            finally:
                c.sampler = sampler
            self.aperture = c.links[first + index]
            return result

        self.aperture, value = forward_contact(c, data_phase=self.data_phase)
        result.insert(index, value)
        return result


def forward_contact(c, *, data_phase=0, receiver="D5"):
    """Sample a fresh W5/receiver operation issued at the aperture."""
    pitch = 2 * (c.cal.d + 1)
    start = c.t
    if start != rendezvous(start, pitch, data_phase=data_phase, receiver=receiver):
        raise ValueError(f"W5 and {receiver} are outside the two-panel port")
    a, b = c.active["W5"], c.active[receiver]
    contact = Contact(start, start + pitch, a, b, 1)
    c.geo.contacts = [contact]
    c.links.append(contact)
    c.change(True)
    c.span(pitch, joined=True)
    c.span(c.h)
    c.change(False)
    c.geo.contacts = []
    masks = [meter(contact)]
    value = tuple(row[0] for row in c.readings(masks))
    c.clear(masks)
    return contact, value


def handoff(*, p=3e-5, seed=4, strike=False, reverse=False, timing=None, data_phase=0):
    """Run the gallery program. Use timing="standard" for the recorded schedule."""
    run = _FlybyRun(p=p, seed=seed, strike=strike, reverse=reverse, timing=timing,
                    data_phase=data_phase)
    result = run.execute_sequence(compile_examples()["handoff"])
    return run, result


if __name__ == "__main__":
    # The aperture comparison holds the factory schedule fixed across both ports.
    for reverse in (False, True):
        for seed, strike in ((4, False), (7, True)):
            run, result = handoff(seed=seed, strike=strike, reverse=reverse, timing="standard")
            print("shuttle" if reverse else "forward", "seed", seed,
                  "checks", [a["syndrome"] for a in run.attempts],
                  "wait", run.wait, "joint", run.aperture, "faults", run.ch.faults,
                  "ticks", run.ch.t, "released", result.get("released"),
                  "residual", result.get("residual"))
