"""Export illustrative deterministic traces of the actual in-line rules."""
import json

from .walk_ca import Schedule, SeamCA, parity
from .walk_head import head_records
from .walk_inline import Stream, Wiring
from .walk_ring import Ring


def trace(w, faults, radius):
    shot = w.dec.shot(faults)
    frames = []
    stream = Stream(w, radius=radius, schedule=Schedule())

    class Recording(SeamCA):
        def push(self, events):
            super().push(events)
            frames.append(dict(layers=self.snapshot(), accepted=stream.flips,
                               caught=self.sign, flag=self.reject))

    stream.ca = Recording(5, w.ring.before)
    for cols in w.rounds:
        stream.push({u: 1 for u in shot["events"] if u in cols})
    prediction, flag = stream.finish()
    raw = parity(int(m in w.raw) for m in shot["flips"])
    ideal = shot["actual"] ^ parity(int(u in w.selected) for u in shot["events"])
    assert raw == ideal  # Z truth-table test, ideal ZZ = +1
    return dict(frames=frames, result=raw ^ prediction, flag=flag, raw=raw,
                mwpm=shot["actual"] ^ shot["predicted"],
                events=[w.loc[v] for v in shot["events"] if v in w.loc])


def examples():
    r = Ring(5)
    for hold in (12, 5):
        w = Wiring(r, hold)
        args = dict(r.head_args, after=0, merge_rounds=hold)
        chain = head_records(5, **args)["timelike"]
        q = next(i for i, xy in w.dec.circuit.get_final_qubit_coordinates().items()
                 if xy == [9, 3])
        for name, k, start, note in (
            ("Readout flip", 0, 8,
             "An X before the Z readout at (9, 3) in round 7 causes two nearby events. "
             "The sweep in round 11 loses one at the outside edge. The other outlives its timer "
             "away from the seam in round 16. The local pass pairs both before the sweep."),
            ("One bad reset", 1, 14,
             "The first Z reset at the moving seam flips. The next comparison reports it. "
             "The old seam can still absorb that event on the upper layer."),
            ("Three bad resets", 3, 18,
             "Three consecutive X faults after the same moving reset leave one late event. "
             + ("The automaton promotes it twice. The last promotion reaches the old seam above layer 1."
                if hold == 12 else
                "The short window makes a path to the open end cheaper. The local pass and matching both give the wrong sign.")),
            ("Five bad resets", 5, 19,
             "Five consecutive reset faults reverse the initial parity. "
             + ("The lone event survives past the last chance to count an absorption. Matching still recovers this sign."
                if hold == 12 else "The error string reaches the cut. The entire available syndrome is silent.")),
        ):
            faults = chain[:k] if k else [[42, q, 'X']]
            yield dict(name=name, hold=hold, start=start, note=note,
                       bare=trace(w, faults, 0), hybrid=trace(w, faults, 4))


if __name__ == "__main__":
    print(json.dumps(list(examples())))
