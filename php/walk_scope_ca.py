"""Clock-level monitor for the hierarchical double tape factory.

Run python -m php.walk_scope_ca after php.walk_hierarchy_demo and optionally
php.walk_scope_probe. For the shared route see docs/walking-route.md.
Only the packed reports feed comparisons. The capture and RTL summary are
independent checks on what the monitor observes.

Time 0 is the first INIT detector row. rows[t] records state after that
comparison, before any packet rotation on the following edge. Each row is
[first, stop, held, actions, lap, correction, successor_correction].
hits[first:stop] are the new hits as [time, lab x, lab y, basis, kind, vertex].
held is a list of still-live indices into hits. actions = [kind, hit, partner,
mask] with -1 for an absent partner. Mask bits 0..13 address lap (1-based)
and 14..27 address its successor. The final d rows are physical receiver
comparisons on acceptance, or decoder-only empty drain steps on rejection.

grids[t][mask][k] lists sparse cells on level k of one projected chart.
[x, y, charge age, msg0 age, msg1 age, msg2 age, flags] uses decoder coordinates
x=1..w, y=0..h-1 and -1 for absence. Message directions in order are
(+x,+y), (+x,-y), (-x,+y). Flags are 1 inbox, 2 promotion with one firing
left, 4 promotion with two firings left. A grid may retain only messages.
"""

import argparse
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

import numpy as np

from .walk_blind import _events, _future, _packet, _read
from .walk_circuit import checks
from .walk_dual import MASK, WIDTH
from .walk_frame_trace import _key_for
from .walk_hierarchy import levels
from .walk_hierarchy_factory import FactoryHierarchy, StreamRow
from .walk_noisy import PARK
from .walk_program import SLOTS
from .walk_syndrome import _plan

ROOT = Path(__file__).resolve().parents[1]


def _word(bits):
    return sum(int(v) << i for i, v in enumerate(bits))


def _grid(ca):
    out = []
    for fields, inbox, pipes in zip(ca.fields, ca.inbox, ca.pipes, strict=True):
        flags = (inbox, *pipes)
        cells = []
        for q in sorted(set().union(*fields, *flags)):
            ages = [min(f[q]) if q in f else -1 for f in fields]
            cells.append([*q, *ages, _word([f.get(q, 0) for f in flags])])
        out.append(cells)
    return out


class Monitor(StreamRow):
    """Use the live decoder without copying its filter or transfer logic."""

    def __init__(self, g, engine):
        super().__init__(g, engine)
        self.rows = []
        self.hits = []
        self.ids = {}
        self.grids = {}
        self.trace = self._action
        self.promoted = []

    def _id(self, v):
        return self.ids[self.lap + int(v >= self.g.n), v - self.g.n if v >= self.g.n else v]

    def _action(self, kind, a, b, mask, bits):
        assert bits == 1
        self.actions.append([kind, self._id(a), self._id(b) if b != -1 else -1, mask])

    def push(self, hits):
        t = self.clock
        self.lap = 1 + (t - self.t) // self.g.a.nt
        first = len(self.hits)
        for v in hits:
            local = v - self.g.cuts[self.t]
            kind, basis, (x, y) = self.labels[local]
            vertex = v - self.g.n if v >= self.g.n else v
            self.ids[self.lap + int(v >= self.g.n), vertex] = len(self.hits)
            self.hits.append([t, x, y, basis, kind, vertex])
        self.actions = []
        start = len(self.log)
        before = _word(self.pred)
        super().push(hits)
        for event in self.log[start:]:
            if event["kind"] == "input":
                bank = int(
                    self.t - 1 - self.front_delay >= self.g.a.nt and self.g.following is not None
                )
                i = self.ids[self.lap + bank, event["vertex"]]
                self.promoted.append(i)
                self.actions.append(["promote", i, -1, event["base"] << (WIDTH * bank)])
            elif event["kind"] == "exit":
                before ^= event["mask"] << (WIDTH * event["bank"])
        for _, _, _, mask in self.actions:
            before ^= mask
        word = _word(self.pred)
        if before != word:
            raise ValueError(f"unexplained correction at tick {t}")
        held = [self._id(v) for v in self.q]
        self.rows.append(
            [first, len(self.hits), held, self.actions, self.lap, word & MASK, word >> WIDTH]
        )
        if self.charts:
            self.grids[t] = {m: _grid(ca) for m, ca in self.charts.items()}


def _verify_actions(rows):
    """A hit is born once, then held, paired, removed or promoted once."""
    live = set()
    end = 0
    for t, (first, stop, held, actions, *_) in enumerate(rows):
        if first != end or stop < first:
            raise ValueError(f"hit range at tick {t}")
        live.update(range(first, stop))
        end = stop
        for _, i, j, _ in actions:
            for hit in (i, j):
                if hit != -1:
                    if hit not in live:
                        raise ValueError(f"hit {hit} unavailable at tick {t}")
                    live.remove(hit)
        if sorted(live) != sorted(held):
            raise ValueError(f"filter mismatch at tick {t}")


def replay(shot, summary):
    """Derive display data by feeding the stream a detector row at a time."""
    d = shot["d"]
    w = SLOTS * (2 * d + 2)
    trace = shot["first"]["trace"]
    digest = sha256(b"".join(bytes.fromhex(r["packed"]) for r in trace)).hexdigest()
    if digest != summary["reports_sha256"] or any(
        k in summary and shot.get(k) != summary[k]
        for k in ("seed", "d", "p", "idle", "raw_p", "decoder", "slack")
    ):
        raise ValueError("capture does not match RTL transcript")
    engine = FactoryHierarchy(d, shot["p"], shot["idle"], 0, record=True)
    stream = engine.stream()
    keys = [_key_for(row["template"]) for row in trace]
    if keys[0][0] != "INIT":
        raise ValueError("expected INIT")
    if len(keys) != summary["laps"] + int(keys[-1] == PARK):
        raise ValueError("wrong resident lap count")
    if any(row["lap"] != i for i, row in enumerate(trace, 1)):
        raise ValueError("inconsistent lap numbering")
    if "templates" in summary and summary["templates"] != Counter(
        row["template"] for row in trace[: summary["laps"]]
    ):
        raise ValueError("controller templates differ from RTL transcript")
    stream.line = line = Monitor(engine.make_decoder(keys[0], ...), engine)
    incoming = np.empty(0, dtype=np.uint8)
    detectors = 0
    for i, key in enumerate(keys):
        if key == PARK:
            events = _future(d, trace, i, key, incoming)
            ports = checks(d)
            labels = [("receiver", ports[q][0], q) for q in sorted(ports)]
            rows = [(labels, bits) for bits in events.reshape(d, -1)]
        else:
            plan = _plan(d, *key)
            bits = _read(trace, i, plan.rounds[-1].stop)
            if _packet(d, key, bits) != trace[i]["raw"]:
                raise ValueError(f"raw signs at lap {i + 1}")
            events, incoming = _events(plan, bits, incoming)
            cuts = np.cumsum([len(g.labels) for g in plan.rounds])
            rows = [
                (g.labels, b) for g, b in zip(plan.rounds, np.split(events, cuts[:-1]), strict=True)
            ]
        detectors += len(events)
        for t, (labels, bits) in enumerate(rows):
            if i and t == d:
                _retire(stream, keys[i - 1], trace[i - 1])
            if line.g.following is ... and t == stream.issue_clock():
                stream.issue(keys[i + 1])
            line.labels = labels
            stream.push(bits)
        # PARK's simulator count may include a perfect closing comparison.
        # The physical stream through handoff is checked against RTL below.
        if key != PARK and trace[i]["events"] != len(line.hits):
            raise ValueError(f"cumulative events at lap {i + 1}")
    last = summary["laps"] - 1
    _retire(stream, keys[last], trace[last])
    if (
        len(line.rows) != (last + 1) * w + d
        or detectors != summary["detectors"]
        or engine.resources() != summary["stream"]
        or ("events" in summary and len(line.hits) != summary["events"])
    ):
        raise ValueError("stream differs from RTL row counts")
    events = json.loads(json.dumps(engine.log))
    # walk_noisy --raw saves raw and decoded packet words but no internal
    # hierarchy log. Each commit is checked against those words in _retire.
    # The older walk_hierarchy_demo also recorded the internal transitions.
    if "log_records" in summary and (
        len(events) != summary["log_records"] or "trace_ca" not in shot
    ):
        raise ValueError("inconsistent hierarchy trace length")
    if "trace_ca" in shot and events != json.loads(json.dumps(shot["trace_ca"][: len(events)])):
        raise ValueError("inconsistent hierarchy trace")
    for e, h in zip((e for e in events if e["kind"] == "input"), line.promoted, strict=True):
        e["hit"] = h
    _verify_actions(line.rows)
    return dict(
        seed=shot["seed"],
        d=d,
        width=w,
        levels=[[k.w, k.h, k.stride, k.timer] for k in levels(d)],
        rows=line.rows,
        hits=line.hits,
        grids=line.grids,
        events=events,
    )


def _retire(stream, key, ref):
    if stream.retire(key) != _word(ref["raw"]) ^ _word(ref["decoded"]):
        raise ValueError(f"packet at lap {ref['lap']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "scope")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    records = json.loads((ROOT / "docs" / "walk-hierarchy-demo.json").read_text())
    probe = ROOT / "build" / "scope" / "probe.json"
    if probe.exists():
        records.append(json.loads(probe.read_text()))
    if args.seed is not None and not any(s["seed"] == args.seed for s in records):
        parser.error("no summary for that seed")
    for summary in records:
        seed = summary["seed"]
        if args.seed is not None and args.seed != seed:
            continue
        data = replay(
            json.loads((ROOT / "build" / f"atlas-{summary['d']}-{seed}.json").read_text()), summary
        )
        filename = args.out / f"ca-{seed}.json"
        filename.write_text(json.dumps(data, separators=(",", ":")))
        print(filename, len(data["rows"]), len(data["hits"]), len(data["grids"]), flush=True)


if __name__ == "__main__":
    main()
