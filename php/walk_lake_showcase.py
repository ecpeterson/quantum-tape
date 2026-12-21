"""Direct handoff with a deliberate three-site X string during PORT.

Replay the ordinary seed-4 sampler unchanged. Add three simultaneous X
errors on idle data wires of W5, just before its destructive X readout.
They leave one Z-sector endpoint near the divider. A copied message can
pull the charge back after outward drift until the delayed read absorbs
it. This is a selected physical witness, unsuitable for rate estimates.
"""

from .walk_lake_channel import Channel
from .walk_lake_pair import Run
from .walk_lake_rect import _plan

TICK = 203113
SLOT = "W5"
SITES = ((10, 6), (12, 6), (14, 6))


def metadata():
    """JSON-ready locations in doubled coordinates from the incoming origin."""
    return {
        "t": TICK,
        "slot": SLOT,
        "layer": 5,
        "op": "I",
        "sites": SITES,
        "pauli": "X",
        "note": "Three deliberately added X errors on adjacent W5 data idles.",
    }


def faults():
    """Use the normal rectangle circuit to propagate each physical Pauli."""
    plan = _plan(7, "single", TICK % 2, None, None, False, False)
    for site in SITES:
        location = (5, "I", (site,))
        if location not in plan.locations:
            raise ValueError("showcase requires an occupied idle")
        yield plan.fault(location, "X")


class _PortChannel(Channel):
    def consume(self, rows, end):
        # Channel.span has already accumulated the background noise. At
        # this interior step both comparison rows are in the same span.
        if self.t <= TICK < end:
            i = self.active[SLOT]
            p = self.geo.life[i]
            if not (self.t < TICK < end - 1 and p.end == end and p.read == "X"):
                raise ValueError("expected the final W5 walk before X readout")
            for fault in faults():
                self._fault(rows, TICK, end, None, i, fault, None, p.read)
        super().consume(rows, end)


def make_run(trace=None, *, run_cls=None):
    """Return a fresh direct-handoff Run with the selected burst enabled."""
    run = (run_cls or Run)(d=7, p=3e-5, seed=4, trace=trace)
    # Keep the initialized sampler, including its first unspent gap.
    channel = _PortChannel(d=run.d, p=run.p, trace=trace, sampler=run.ch.sampler)
    for slot in run.ch.active:
        channel.prep(slot)
    run.ch = channel
    run.showcase = metadata()
    return run
