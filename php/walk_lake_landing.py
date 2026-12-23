"""Direct cultivated-T delivery on D4, using the ordinary two-panel aperture.

The compiler may retire D3 as well as D4 and start the first parity
measurement before the Bell packet has finished. No work here precedes
the decision accepting F0. A failed station therefore leaves both old
data lifetimes intact.
"""

from dataclasses import asdict
from types import SimpleNamespace

from .walk_lake_aperture import rendezvous
from .walk_lake_channel import wire
from .walk_lake_flyby import forward_contact
from .walk_lake_machine import inputs, packet, steps
from .walk_lake_pair import ReceiverTimeout
from .walk_lake_program import Measure


def _collect(c, masks):
    if c.ca.rejected:
        raise ReceiverTimeout
    signs = list(zip(*c.readings(masks)))
    c.clear(masks)
    return signs


def land(sim, trial, *, terminal=False, measure=None, merge=False, dual=False,
         resource_frames=(0, 0), fixed_y=False):
    """Retire D4 and land F0. Optionally return ZZ23 or (ZZ23, ZZ34).

    F0 is already live with its physical cut in the channel. Any incoming
    discrepancy packets from previous buffer intervals join at the output.
    With merge=True the caller must immediately finish the direct parity
    instruction. Its D2/D3 frames stay live in the same decoder. With
    dual=True we also overlap ZZ34 with the final Bell readouts.
    """
    c = sim.ch
    if not sim.flyby or sim.d != 7 or sim.timing != "fast":
        raise ValueError("direct landing requires the d=7 fast forward port")
    if set(c.active) != {"F0", *inputs("WAIT")} or c.geo.contacts:
        raise ValueError("need one accepted F0 and five independent data slots")
    if measure is not None and (not isinstance(measure, Measure)
                                or measure != Measure(3, "Z", "X", measure.dest)):
        raise ValueError("landing can only include an unconditional MZ3 with X reset")
    if merge and (measure is None or terminal):
        raise ValueError("early ZZ23 needs a relay reset and an unfinished parity instruction")
    if fixed_y and not dual:
        raise ValueError("fixed Y reader needs both parity checks at landing")
    if dual and not merge:
        raise ValueError("ZZ34 requires an earlier ZZ23")
    if len(resource_frames) != 2 or any(v not in range(4) for v in resource_frames):
        raise ValueError("expected a pair of two-bit incoming frames")
    start = c.t
    initial, local, fresh, (cross,), joints, reads = steps("LAND4")

    # MZ4 (also MZ3 when fused) on the last round of the W0,W6 prep.
    prep = {q: b for op, b, q in initial if op == "prep"}
    retire = {q: b for op, b, q in initial if op == "read"}
    births = {q: b for _, b, q in fresh}
    if measure is not None:
        sim.issues.append(dict(t=start, block=44, mid=sim.mid, instruction=asdict(measure)))
        retire["D3"] = "Z"
        births["D3"] = "X"
    for q, b in prep.items():
        c.prep(q, b)
    masks = [wire(c.active[q], 0) for q in retire]
    c.span(c.h, prep=prep, read=retire)
    # W6,W0 merged during the full retirement guard. Then both Bell
    # halves are born simultaneously and get a full preparation guard.
    masks.extend(c.join(local, split_prep=births))
    old4, *old3, local_zz = _collect(c, masks)
    signs = [old4, local_zz]

    pitch = 2 * (sim.d + 1)
    options = dict(data_phase=sim.data_phase, receiver=cross[-1])
    sim.wait = rendezvous(c.t, pitch, **options) - c.t
    for offset in range(0, sim.wait, 1022):
        c.span(min(sim.wait - offset, 1022))
    sim.aperture, bell = forward_contact(c, **options)
    signs.append(bell)
    if c.ca.rejected:
        raise ReceiverTimeout

    if merge:
        first, second = steps("DIR0")[:2]
        joints.extend(first)
    after = sim.layer(joints)
    if c.ca.rejected:
        raise ReceiverTimeout
    zz23 = after.pop() if merge else None
    signs.extend(after)
    if dual:
        # F0,W0,W5,W6 are disjoint from D3,D4. Their readouts commute
        # with the parity projection even before the Bell frame arrives.
        # Both the split and the four retirements get their full guard.
        masks = [wire(c.active[q], "ZX".index(b)) for _, b, q in reads]
        masks.extend(c.join(second, read={q: b for _, b, q in reads}))
        *outcomes, zz34 = _collect(c, masks)
        signs.extend(outcomes)
    else:
        signs.extend(sim.layer(reads))
    # A fixed reader requires the suffix to start at J + 1656 on
    # every visit. Keep all 112-round padding at the end of the suffix.
    pad = 0 if fixed_y else -c.t % c.cal.revolution
    if pad:
        c.span(pad)
    stop = c.t
    if terminal:
        c.finish()

    # Only the retired D4 measurement reaches bit 10. Each remaining
    # signed PORT column and the fresh D4 discrepancy contribute once
    # to the two resource-frame bits. Leave D2,D3 live if ZZ23 started.
    # With ZZ34 already measured, keep D4 live too: its patch errors
    # already enter ZZ34 and will enter MX/Y4 at the final read.
    slots = inputs("WAIT")
    if merge:
        slots = ("D0", "D1") if dual else ("D0", "D1", "D4")
    masks = [wire(c.active[q], s) for q in slots for s in (0, 1)]
    axes = _collect(c, masks)
    port, data = [], []
    for lane, incoming in enumerate(resource_frames):
        x = dict(zip(slots, (pair[lane] for pair in axes[::2]), strict=True))
        z = dict(zip(slots, (pair[lane] for pair in axes[1::2]), strict=True))
        port.append(packet("LAND4", [p[lane] for p in signs], x, z) ^ incoming)
        if "D4" in slots:
            del x["D4"], z["D4"]
        data.append(packet("WAIT", [], x, z))
    right = measure or "WAIT"
    if merge:
        right = "MR3+ZZ23+ZZ34" if dual else "MR3+ZZ23"
    sim.steps.append(dict(start=start, stop=stop, left="LAND4", right=right, packets=[port, data]))

    raw = sim._project_read("Z", "D4", old4[0])
    sim.evolution.project(
        4, "Z", sim.projection, "T", (0, 0),
        resource=SimpleNamespace(x=0, z=0, amplitudes=trial.amplitudes),
        resource_frames=[p & 3 for p in port],
    )
    # PORT's normalized Bell convention already accounts for all signs.
    # There is no second teleportation and hence no extra ZZ,X byproduct.
    sim.decisions.append(dict(t=stop, kind="TAKE", raw=[raw], value=0, receiver="D4"))
    if measure is not None:
        from .walk_lake_fusion import relay
        relay(sim, measure, old3[0])
    sim.evolution.route(None, data)
    return (zz23, zz34) if dual else zz23
