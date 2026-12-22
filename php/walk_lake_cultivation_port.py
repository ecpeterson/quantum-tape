"""Exercise a heralded F0 source through the existing direct T consumer.

python -m php.walk_lake_cultivation_port --ready 257 --rejects 53 121 --signs 3

This Python bench supplies the final CSS cut as a test input. It assumes
perfect storage inside the station, including alignment after READY.
Only the walking processor and its existing stations incur simulated noise.
No cultivation gates, acceptance probabilities or new wire opcodes are implied.
"""

import argparse
import json
from cmath import exp, pi
from types import SimpleNamespace

from .walk_lake_aperture import LENGTHS
from .walk_lake_auto_t import branch_score
from .walk_lake_flyby import _FlybyRun
from .walk_lake_gallery import compile_examples
from .walk_lake_pair import ReceiverTimeout
from .walk_lake_program import TakeT
from .walk_lake_sources import SourceShot


class _Acquisition(_FlybyRun):
    """Replace only the first TakeT of the direct-factory fixture."""

    def __init__(self, *, ready, rejects, shot, **kwargs):
        super().__init__(reverse=False, timing="fast", **kwargs)
        self.ready, self.rejects, self.shot = ready, rejects, shot
        self.departure = self.d5 = self.d4 = None
        self.heralds = []

    def _walk_to(self, target):
        # Each interval carries both unfinished comparisons and the two
        # frame lanes forward. PORT's data WAIT will fold all of them.
        while self.ch.t < target:
            self.ch.span(min(1022, target - self.ch.t))
            if self.ch.ca.rejected:
                raise ReceiverTimeout

    def _program(self, coin, *, terminal, legacy):
        if not isinstance(self.image, TakeT) or self.ch.t or self.prepared is not None:
            raise ValueError("the bench needs a single initial TakeT with F/W empty")
        for t in self.rejects:
            self._walk_to(t)
            self.heralds.append(dict(t=t, accepted=False))
        if self.ready is None:
            self._finish_exhausted()
            return {"exhausted": True}

        self._walk_to(self.ready)
        self.heralds.append(dict(t=self.ready, accepted=True))
        # F0's lab origin is zero once per physical factory lap. Reserve
        # panels 7 and 0 for the stationary attempt until the accepted cut.
        lap = LENGTHS[0] * 2 * (self.d + 1)
        self._walk_to(self.ready + (-self.ready) % lap)
        self.departure = self.ch.t
        self.ch.source("F0", "accepted", self.shot)
        port, data = self.block("PORT", "WAIT")
        self.evolution.route(None, data)
        self.d5 = self.ch.t

        # Use the ordinary TAKE meters. Keep F/W free instead of
        # prefetching the next 15-to-1 INIT in parallel with this step.
        self.local_meters = []
        _, pair = self.block("EMPTY", "TAKE", finish=terminal)
        self.d4 = self.steps[-1]["stop"]
        _, zz, x = self.local_meters
        self.local_meters = None
        teleport = zz | (x << 1)
        # PORT already transported the entire F0 X/Z pair in each lane.
        # Give the scorer an unframed |T> so these signs enter only once.
        self.evolution.project(
            4, "Z", self.projection, "T", pair,
            resource=SimpleNamespace(x=0, z=0, amplitudes=(1, exp(1j * pi / 4))),
            resource_frames=port, teleport=teleport,
        )
        self.decisions.append(dict(t=self.d4, kind="TAKE", value=teleport))
        return dict(exhausted=False, actual=None, installed=None)


def experiment(*, ready, rejects=(), signs=0, seed=1, p=0, d=7,
               source_error=0, source_face=(), idle_faults=()):
    """Replay a stream of station responses, with absolute times in walk rounds.

    READY follows all rejects, or is None for exhaustion. The station
    declares its final output frame as x + 2*z. The simulator alone sees
    source_error, an additional Pauli on the accepted state. source_face
    holds the changed CSS comparisons at departure, in doubled coordinates.
    idle_faults are (time, slot, site, Pauli) walking-memory test inputs.
    """
    rejects = tuple(rejects)
    events = rejects if ready is None else (*rejects, ready)
    if (not events or any(type(t) is not int or t < 0 for t in events)
            or any(a >= b for a, b in zip(events, events[1:]))):
        raise ValueError("supply strictly increasing nonnegative herald rounds")
    if any(type(k) is not int or not 0 <= k < 4 for k in (signs, source_error)):
        raise ValueError("expected two-bit Pauli signs")
    if ready is None and (signs or source_error or source_face):
        raise ValueError("an exhausted source has no output signs")
    raw = signs ^ source_error
    shot = SourceShot(0, (), raw & 1, raw >> 1, tuple(source_face), signs & 1, signs >> 1, ())
    sim = _Acquisition(ready=ready, rejects=rejects, shot=shot, seed=seed, p=p, d=d)
    for fault in idle_faults:
        sim.ch.add_idle_fault(*fault)
    result = sim.execute_sequence(compile_examples()["direct-factory"])
    result.update(
        heralds=sim.heralds, departure=sim.departure,
        joint=sim.aperture.start if sim.aperture else None,
        d5=sim.d5, d4=sim.d4,
        score=branch_score(sim, meter_bits=4) if result["released"] else None,
    )
    return sim, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ready", type=int, help="accepted round, omit if exhausted")
    parser.add_argument("--rejects", type=int, nargs="+", default=())
    parser.add_argument("--signs", type=int, choices=range(4), default=0)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--p", type=float, default=0)
    args = parser.parse_args()
    if args.ready is None and not args.rejects:
        parser.error("provide at least one of --ready and --rejects")
    _, result = experiment(**vars(args))
    del result["requests"]
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
