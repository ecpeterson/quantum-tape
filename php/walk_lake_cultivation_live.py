"""Run a local, strict d=7 station before the ordinary PORT and TAKE."""

from types import SimpleNamespace

from .walk_lake_aperture import LENGTHS
from .walk_lake_cultivation_source import Source, decode
from .walk_lake_pair import ReceiverTimeout

LAP = LENGTHS[0] * 16


def acquire(sim, terminal):
    if (not getattr(sim, "flyby", False) or sim.d != 7 or sim.timing != "fast"
            or sim.ch.t or sim.prepared is not None):
        raise ValueError("cultivation needs a cold d=7 fast forward port")
    station = Source(sim.rng.getrandbits(62))
    for i in range(sim.image.limit):
        first = sim.ch.t
        sim._cultivated_issue(i, 47, 0)
        trial = station.sample(sim.p, strike=sim.strike)
        sim.strike = False
        readout = sim._cultivate(i, trial.reports, decode(trial.reports))
        if sim.ch.ca.rejected:
            raise ReceiverTimeout
        sim.attempts.append(dict(
            start=first, stop=sim.ch.t, supply="cultivated", accepted=readout.accepted,
            syndrome=readout.detectors, station_faults=trial.faults,
        ))
        sim.decisions.append(dict(t=sim.ch.t, kind="CULTIVATE", attempt=i,
                                  value=int(readout.accepted), reports=f"{trial.reports:076x}"))
        if readout.accepted:
            break
    else:
        sim._finish_exhausted()
        return {"exhausted": True}

    sim.ch.source("F0", "accepted", trial.cut(readout))
    sim._cultivated_issue(i, 34, 1)
    port, data = sim.block("PORT", "WAIT")
    sim.evolution.route(None, data)
    sim._cultivated_issue(i, 43, 2)
    return take(sim, trial, port, terminal)


def take(sim, trial, port, terminal):
    """Move a delivered D5 to D4, leaving the factory clear."""
    sim.local_meters = []
    _, pair = sim.block("EMPTY", "TAKE", finish=terminal)

    _, zz, x = sim.local_meters
    teleport = zz | (x << 1)
    # PORT has already carried the actual and estimated Pauli frames. The
    # two amplitudes here are the *unframed* conditional prefix state.
    sim.evolution.project(4, "Z", sim.projection, "T", pair,
                          resource=SimpleNamespace(x=0, z=0, amplitudes=trial.amplitudes),
                          resource_frames=port, teleport=teleport)
    sim.decisions.append(dict(t=sim.steps[-1]["stop"], kind="TAKE",
                              raw=sim.local_meters, value=teleport))
    sim.local_meters = None
    return dict(exhausted=False, actual=None, installed=None)
