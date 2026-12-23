"""Schedule independent parts of a cultivated transfer and a direct T together.

The three decoded requests still specify the same physical meters. D3 and D4
are projected in program order in the logical oracle, even when the two
commuting Z measurements share a cut. Both ZZ signs and the local Pauli
discrepancies on the data remain live until the ordinary parity retirement.
"""

from dataclasses import asdict

from .walk_lake_channel import wire
from .walk_lake_machine import packet, physical_steps
from .walk_lake_pair import ReceiverTimeout, _flip
from .walk_lake_program import Measure, Parity, TakeT


def matches(images, i):
    """Only fuse the exact, unconditional direct sequence after acceptance."""
    if not 0 <= i <= len(images) - 3:
        return False
    take, measure, parity = images[i:i + 3]
    return (isinstance(take, TakeT) and take.supply == "cultivated"
            and measure == Measure(3, reset="X", dest=2)
            and isinstance(parity, Parity) and parity.direct)


def relay(sim, measure, sign):
    """Retire the old MZ3 and install |+>. Leave fresh signs in Channel."""
    if not isinstance(measure, Measure) or measure != Measure(3, reset="X", dest=measure.dest):
        raise ValueError("expected unconditional MZ3, X reset")
    if sim.ch.ca.rejected:
        raise ReceiverTimeout
    before = sim.mid
    raw = sim._project_read("Z", "D3", sign[0])
    correction = _flip(sim.data[1] ^ sim.evolution.known, 3, "Z") ^ sign[1]
    value = sim._decision(dict(
        t=sim.ch.t, kind="MR", wire=3, basis="Z", reset="X", dest=measure.dest,
        before=before, raw=raw, correction=correction, value=raw ^ correction,
    ))
    sim.mid = (before & ~(1 << measure.dest)) | (value << measure.dest)
    sim.evolution.project(3, "Z", sim.projection, "X", (0, 0))


def finish(sim, zz23, parity, *, zz34=None, terminal=False):
    """Resume the standard conditional X/Y suffix after one or two ZZs."""
    if not isinstance(parity, Parity) or not parity.direct:
        raise ValueError("expected direct parity")
    if sim.ch.ca.rejected:
        raise ReceiverTimeout
    prefix = (zz23,) if zz34 is None else (zz23, zz34)
    return sim._parity(parity, terminal, prefix=prefix)


def consume(sim, resource, port, measure, parity, *, terminal=False):
    """Transfer from D5, prepare the relay and issue both direct ZZs.

    ZZ23 commutes with ZZ45. MX5 commutes with ZZ34, even though D4 is
    entangled with D5 when ZZ34 starts. No choice of basis is made until
    the two teleportation byproducts and both ZZ signs are available.
    """
    c = sim.ch
    if (measure != Measure(3, reset="X", dest=2) or not isinstance(parity, Parity)
            or not parity.direct or sim.prepared is not None or sim.timing != "fast"):
        raise ValueError("unsupported fused acquisition")

    def layer(ops):
        result = sim.layer(ops)
        if c.ca.rejected:
            raise ReceiverTimeout
        return result

    take = physical_steps("TAKE")
    mr = physical_steps(measure)
    direct = physical_steps("DIR0")
    start = c.t
    sim.issues.append(dict(t=start, block=44, mid=sim.mid, instruction=asdict(measure)))
    mz4, mz3 = layer(take[0] + mr[0])
    layer(take[1] + mr[1])
    zz45, zz23 = layer(take[2] + direct[0])

    # MX5 ends on the split of D3--D4. Drain the read during the full
    # split guard before extracting either sign. No other contact is open.
    mx5_mask = wire(c.active["D5"], 1)
    (zz34_mask,) = c.join(direct[1], read={"D5": "X"})
    if c.ca.rejected:
        raise ReceiverTimeout
    masks = [mx5_mask, zz34_mask]
    mx5, zz34 = zip(*c.readings(masks))
    c.clear(masks)

    # Keep only the three TAKE meter terms here. The new D4 Pauli signs
    # are still in the channel and are included in ZZ34 and MX/Y4. Taking
    # a data packet now would count them twice. The same applies to D2,D3.
    transfer = [packet("TAKE", signs, {}, {}) for signs in zip(mz4, zz45, mx5, strict=True)]
    raw = [sim._project_read("Z", "D4", mz4[0]), sim.rng.getrandbits(1), sim.rng.getrandbits(1)]
    teleport = raw[1] | (raw[2] << 1)
    sim.evolution.project(
        4, "Z", sim.projection, "T", transfer, resource=resource,
        resource_frames=port, teleport=teleport,
    )
    sim.decisions.append(dict(t=c.t, kind="TAKE", raw=raw, value=teleport))
    relay(sim, measure, mz3)
    sim.steps.append(dict(start=start, stop=c.t, left="EMPTY", right="TAKE+MR3+ZZ23+ZZ34",
                          packets=[[0, 0], transfer]))
    return finish(sim, zz23, parity, zz34=zz34, terminal=terminal)
