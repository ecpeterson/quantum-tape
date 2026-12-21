"""Record one complete factory run with two physical X errors and no other noise."""

import argparse
import json
from pathlib import Path

import stim

from .walk_faults import slab
from .walk_hierarchy_decision import SWAP, inject
from .walk_hierarchy_demo import replay
from .walk_hierarchy_factory import FactoryHierarchy
from .walk_noisy import attempt
from .walk_program import sequence
from .walk_raw import Sampler
from .walk_reconsider_range import _cut

SEED = 61007
ROOT = Path(__file__).resolve().parents[1]


class Probe(FactoryHierarchy):
    target = SWAP

    def draw(self, key, rows, incoming):
        if key != self.target or hasattr(self, "injection"):
            return super().draw(key, rows, incoming)
        self.injection = inject(self.d, key)
        c = slab(self.d, key, 0.001, 0.0001)
        cut = _cut(c, self.injection["row"])
        errors = stim.Circuit()
        errors.append("X_ERROR", self.injection["wires"], 1)
        forced = c[:cut].without_noise() + errors + c[cut:].without_noise()
        # Replace only the first visit to this gate. Restore normal sampling
        # before the next visit on rotation 2.
        self.samplers[key] = Sampler(self.d, key, forced, int(self.rng.integers(2**62)))
        chunk = super().draw(key, rows, incoming)
        del self.samplers[key]
        return chunk


def capture(seed, *, overlap=False):
    e = Probe(7, 0, 0, seed, raw=True, record=True)
    requests = None
    if overlap:
        e.target = ("S+NARROW", False, "")
        requests = sequence(macro="NARROW", overlap=True)
    r = attempt(e, 1, seed, raw_p=0, capture=True, requests=requests)
    if overlap:
        r.update(slack=1, macro="NARROW", overlap=True)
    r["trace_ca"] = e.log
    f = r["first"]
    lap = next(v["lap"] for v in f["trace"] if v["template"] == e.target[0])
    r["injection"] = dict(lap=lap, **e.injection)
    assert r["events"] == 1 and f["accepted"] and f["fidelity"] == 1
    assert f["trace"][lap]["raw"][10] ^ f["trace"][lap]["decoded"][10] == 1
    return r


def main(overlap=False):
    b = ROOT / "build"
    b.mkdir(exist_ok=True)
    r = capture(SEED, overlap=overlap)
    print(
        r["injection"],
        r["first"]["trace"][r["injection"]["lap"] + 2]["template"],
        [e for e in r["trace_ca"] if e["kind"] != "commit"],
        flush=True,
    )
    stem = "overlap-probe7" if overlap else f"atlas-7-{SEED}"
    (b / (stem + ".json")).write_text(json.dumps(r))
    folder = b / "walk-rtl"
    if overlap:
        folder /= "overlap"
    result = replay(r, folder / stem)
    (b / "scope").mkdir(exist_ok=True)
    path = b / "scope" / ("overlap-probe.json" if overlap else "probe.json")
    path.write_text(json.dumps(result, indent=2) + "\n")
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--overlap", action="store_true")
    main(parser.parse_args().overlap)
