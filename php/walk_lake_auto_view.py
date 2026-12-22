"""Archive protected RTL replays for the adaptive two-ring viewer.

Only recording needs the simulator. Packaging a replay with recordings()
requires the checked archive and the public five-shot experiment report.
"""

import argparse
import base64
import gzip
import json
import struct
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, is_dataclass
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

from .walk_lake_view import CHUNK, ROOT, Tape, processor_taps, serialize

SAVED = ROOT / "docs" / "walk-lake-auto-traces.json"
REFERENCE = ROOT / "docs" / "walk-lake-auto-t.json"


def _cases():
    ref = json.loads(REFERENCE.read_text())
    return [*ref["branches"], ref["reuse"]]


def _compress(raw):
    return base64.b64encode(gzip.compress(raw, mtime=0)).decode()


class _Capture:
    """Observe the existing simulation without changing any inputs or timing."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.ports = defaultdict(list)
        self.layers_seen = []
        self.issue = None

    def _stimulus(self, first, source=0, reader=None):
        # Preserve both sheets of pins just before PinStream.take drains them.
        if self.protected:
            for t, pins in self.pins.rows.items():
                if pins:
                    self.ports[t].extend(pins)
        return super()._stimulus(first, source, reader)

    def _read(self, expect):
        tag, values = super()._read(expect)
        if tag == "I":
            req, attempt, block, pc, local, route, inverse = values[:7]
            self.issue = {
                "request": req,
                "attempt": attempt,
                "block": block,
                "pc": pc,
                "local": local,
                "route": route,
                "inverse": inverse,
            }
        return tag, values

    def _cultivate(self, i, reports, expected):
        # Block 47 advances the data memory without a surgery layer or a
        # terminal fold. Capture its actual I and V records at the two cuts.
        start = self.ch.t
        known, frame = self.evolution.known, self.data[1]
        result = super()._cultivate(i, reports, expected)
        self.steps.append(dict(**self.issue, start=start, stop=self.ch.t,
                               left="CULTIVATE", right="WAIT", layers=[],
                               known=known, frame=frame, mid=self.mid,
                               outFrame=self.frames[0], outKnown=self.frames[1]))
        self.issue = None
        return result

    def _retire(self, raw, *, early=False):
        result = super()._retire(raw, early=early)
        # The middle of FIX is a predicate deadline, not a frame boundary.
        if not early:
            self.steps[-1].update(outFrame=self.frames[0], outKnown=self.frames[1])
        return result

    def layer(self, ops):
        start = self.ch.t
        records = super().layer(ops)
        self.layers_seen.append(
            {
                "start": start,
                "stop": self.ch.t,
                "ops": ops,
                "signs": [s for _, s in records],
            }
        )
        return records

    def block(self, *args, **kwargs):
        data = {"known": self.evolution.known, "frame": self.data[1], "mid": self.mid}
        first = len(self.layers_seen)
        pair = super().block(*args, **kwargs)
        s = self.steps[-1]
        if is_dataclass(s["right"]):
            s["right"] = asdict(s["right"])
        s.update(data, **self.issue, layers=self.layers_seen[first:])
        self.issue = None
        return pair


def _program(sim, report, record):
    """Link each serialized packet to physical time and to corrected decisions.

    read denotes the final tick on the old patch. latch is the layer's
    closing edge after the read guard. t is the block boundary where the
    result enters m, before the next request selects its basis.
    """
    from .walk_lake_program import unpack_sequence

    wire = bytes.fromhex(report["wire"])
    images = unpack_sequence(wire)
    off = 1
    mid = 0
    for j, (image, req) in enumerate(zip(images, sim.requests, strict=True)):
        data = image.to_bytes()
        # Exclude terminal probe and drain from the last request on the tape.
        stop = min(req["stop"], sim.ch.terminal_tick)
        record["requests"].append(
            {
                "index": j,
                "start": req["start"],
                "stop": stop,
                "step": req["step"],
                "offset": off,
                "hex": data.hex(),
                "listing": image.listing(),
                "kind": type(image).__name__,
                "args": asdict(image),
                "before": mid,
                "mid": req.get("mid", mid),
                "known": req.get("known"),
                "frame": req["data"][1] if "data" in req else None,
            }
        )
        off += len(data)
        mid = req.get("mid", mid)
    actions = iter(s for s in sim.steps if s["block"] == 45)
    for d in record["decisions"]:
        if d["kind"] == "WHEN":
            step = next(actions)
            if step["stop"] != d["t"]:
                raise ValueError("mistimed frame action")
        else:
            step = next(s for s in sim.steps if s["start"] < d["t"] <= s["stop"])
        idx = step["request"]
        req = record["requests"][idx]
        d.update(request=idx, start=step["start"])
        if d["kind"] in ("MR", "WHEN"):
            d.update(after=req["mid"])
        if d["kind"] == "TAKE":
            d["latches"] = [
                layer["stop"]
                for layer in step["layers"]
                for op in layer["ops"]
                if op[0] != "prep" and op[2].startswith("D")
            ]
        if d["kind"] != "MR":
            continue
        q = d["wire"]
        shift = q + 5 * (d["basis"] == "X")
        slot = f"D{q}"
        (old,) = (
            i
            for i, p in enumerate(record["life"])
            if p["slot"] == slot and p["end"] and step["start"] < p["end"] <= d["t"]
        )
        read = record["life"][old]["end"] - 1
        (layer,) = (x for x in step["layers"] if x["start"] <= read < x["stop"])
        d.update(
            known=step["known"] >> shift & 1,
            frame=step["frame"] >> shift & 1,
            packet=step["packets"][1][1] >> 10,
            when=req["args"]["when"],
            read=read,
            latch=layer["stop"],
            old=old,
            fresh=sim.requests[idx]["active"][slot],
        )


def _capture(tape, sim, report):
    c = sim.ch
    record = sim.record()
    record["decisions"] = [d.copy() for d in record["decisions"]]
    processor_taps(tape, record, c)
    record.update(
        requests=[],
        attempts=sim.attempts,
        changes=len(c.changes),
        phase=c.ca.phase,
        kind="processor",
        start=0,
        stop=c.t - 1,
        timers=c.cal.timers,
        terminal=c.terminal_tick,
    )
    record.update({k: v for k, v in report.items() if k not in record})
    _program(sim, report, record)
    return record


def _pack(tape, sim, report):
    record = _capture(tape, sim, report)
    _, a, b = [d for d in record["decisions"] if d["kind"] == "MR"]
    pair = f"{a['value']}{b['value']}"
    reuse = "readout" in report
    record.update(
        id="reuse" if reuse else "auto" + pair,
        title="Autocorrected T · reuse and readout"
        if reuse
        else "Autocorrected T · " + pair,
        focus=a["t"],
        note=(
            "Both measured slots are reused before an independent inverse and readout."
            if reuse
            else "The corrected D3 bit selects the D4 basis. The D4 result controls the D2 Z frame."
        ),
    )
    return tape.pack(record)


def _station(sim, run, old, new):
    """Use the same nine plus seven bits and pin layout as the earlier replays."""
    if max(old) >= 512 or max(new) >= 128:
        raise ValueError("service trace exceeds the packed replay format")
    raw = b"".join(
        (a + (b << 9)).to_bytes(2, "little") for a, b in zip(old, new, strict=True)
    )
    events = b"".join(
        struct.pack("<IH", t, pin)
        for t in sorted(sim.ports)
        for pin in sorted(sim.ports[t])
    )
    return {
        "summary": {"spatial": sim.rtl["spatial"]},
        "peak": new.index(max(new)),
        "costs": _compress(raw),
        "inputs": {
            "ticks": run["ticks"],
            "hits": run["hits"],
            "counts": sim.pins.counts,
            "peak": max(sorted(sim.ports), key=lambda t: len(sim.ports[t])),
            "events": _compress(events),
        },
    }


def _run(ref, *, exes, build, experiment=None, pack=_pack):
    if experiment is None:
        from .walk_lake_auto_t import experiment
    from .walk_lake_rtl import RTLRun
    from .walk_lake_stations import costs

    class Replay(_Capture, RTLRun):
        pass

    echo = "readout" in ref
    tape = Tape()
    for protected, exe in zip((True, False), exes, strict=True):
        log = build / f"{ref['seed']}-{echo}-{protected}.log"
        cls = partial(
            Replay,
            trace=tape if protected else None,
            executable=exe,
            protected=protected,
            service_log=log,
        )
        report, sim = experiment(seed=ref["seed"], p=ref["p"], echo=echo, run_cls=cls)
        if protected:
            if json.loads(serialize(report)) != ref:
                raise ValueError("protected shot differs from saved reference")
            new = costs(log, {**sim.rtl, "ticks": report["ticks"]}, True)
            full = sim
            run = pack(tape, sim, report)
        else:
            old = costs(log, {**sim.rtl, "ticks": report["ticks"]}, False)
            expected = {k: v for k, v in ref.items() if k != "rtl"}
            if (
                any(json.loads(serialize(report[k])) != v for k, v in expected.items())
                or sim.rtl["snapshots"] != ref["rtl"]["snapshots"]
            ):
                raise ValueError("shared engine ran a different program")
            run["station"] = _station(full, run, old, new)
    print(run["id"], run["ticks"], run["hits"], len(serialize(run)), flush=True)
    return run


def record(jobs=2):
    from .walk_lake_rtl import compile_rtl

    with TemporaryDirectory() as tmp:
        build = Path(tmp)
        exes = [compile_rtl(protected=p, build=build) for p in (True, False)]
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            runs = list(pool.map(partial(_run, exes=exes, build=build), _cases()))
    SAVED.write_text(serialize({"chunk": CHUNK, "runs": runs}) + "\n")


def restore_take_supply(run):
    """Pre-cultivation replays omitted the supply field from TakeT metadata."""
    from .walk_lake_program import TakeT

    for request in run.get("requests", ()):
        if request["kind"] != "TakeT":
            continue
        packet = TakeT.from_bytes(bytes.fromhex(request["hex"]))
        args = request["args"]
        if "supply" not in args and packet.supply == "distilled":
            args["supply"] = packet.supply
        if args != asdict(packet):
            raise ValueError("TakeT arguments disagree with the recorded packet")


def _checked(saved, cases):
    if saved["chunk"] != CHUNK:
        raise ValueError("stale autocorrection chunk format")
    for run, ref in zip(saved["runs"], cases, strict=True):
        restore_take_supply(run)
        # The browser's arrays expand the summary counts and decisions.
        expanded = {"blocks", "sources", "requests", "decisions"}
        decisions = [d for d in run["decisions"] if d["kind"] not in ("H", "T")]
        pins = run["rtl"]["pins"]
        if (
            any(run[k] != v for k, v in ref.items() if k not in expanded)
            or len(run["steps"]) != ref["blocks"]
            or len(run["sources"]) != ref["sources"]
            or len(run["requests"]) != len(ref["requests"])
            or any(
                any(d[k] != v for k, v in expected.items())
                for d, expected in zip(decisions, ref["decisions"], strict=True)
            )
            or run["station"]["summary"]["spatial"] != ref["rtl"]["spatial"]
            or run["station"]["inputs"]["counts"]
            != [pins["contraction_bits"], pins["expansion_bits"]]
        ):
            raise ValueError(f"stale autocorrection replay for {run['id']}")
    return saved["runs"]


def recordings():
    return _checked(json.loads(SAVED.read_text()), _cases())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=2)
    record(parser.parse_args().jobs)
