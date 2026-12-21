"""Compare two frame histories up to their first adaptive fork."""

import json
from hashlib import sha256
from pathlib import Path

from .walk_blind import _signs
from .walk_bus import opcode
from .walk_factory import Controller
from .walk_program import PAIRS, SLOTS, early_y_program, route, sequence, split_action, tour


def _step(control, op, bits):
    gate = op.removesuffix("+Y").removesuffix("_OUT")
    control.latch(gate, _signs((gate, op.endswith("+Y"), ""), bits))


def _choice(control, op):
    return control.need_s if op in ("T", "T+Y") else control.checks


def _terms(prefix, difference):
    """XOR contributions to the first differing decision for fixed earlier gates.

    Gate selection is held fixed here. Until the first fork, every frame and
    decision bit is affine in the incoming sign packets. Toggle each edited
    sign alone, keeping the recorded command sequence, and check superposition.
    """
    terms, paths = [], []
    op = prefix[-1]["template"]
    base = prefix[-1]["need_s"] if op in ("T", "T+Y") else prefix[-1]["checks"]
    total = 0
    for i, row in enumerate(prefix):
        for j, (a, b) in enumerate(zip(row["raw"], row["decoded"], strict=True)):
            if a == b:
                continue
            control, path = Controller(), []
            for k, event in enumerate(prefix):
                bits = event["decoded"].copy()
                if k == i:
                    bits[j] ^= 1
                _step(control, event["template"], bits)
                if k >= i:
                    path.append((control.x ^ event["x"], control.z ^ event["z"]))
            changed = base ^ _choice(control, op)
            if changed:
                terms.append((i + 1, j, changed))
                paths.append(path)
                total ^= changed
    if total != difference:
        raise ValueError("nonlinear change on the common prefix")
    return terms, paths


def _attach_rtl(directory, report, data):
    """Associate a matching co-simulation with a capture, including all packet fields."""
    results = json.loads((directory / "results.json").read_text())
    commits = json.loads((directory / "trace.json").read_text())
    trace = report["first"]["trace"]
    digest = sha256(b"".join(bytes.fromhex(row["packed"]) for row in trace)).hexdigest()
    if results["reports_sha256"] != digest or results["decoder"] != data["decoder"]:
        raise ValueError("different raw recording or decoder in RTL run")
    w = data["width"]
    for i, (frame, commit) in enumerate(zip(data["frames"], commits, strict=True)):
        for key in ("lap", "template", "x", "z", "checks", "need_s", "raw", "decoded", "events"):
            if trace[i][key] != commit[key]:
                raise ValueError(f"inconsistent RTL {key} at lap {i + 1}")
        dispatch = i * w + w // 2 - 6
        if report.get("early_y") and i and trace[i - 1]["template"] == "T+Y":
            from .walk_hierarchy_factory import T_CAPTURE

            dispatch = i * w + T_CAPTURE + 2
        if (commit["dispatch"], commit["commit"]) != (dispatch, (i + 2) * w + w // 2 - 7):
            raise ValueError(f"inconsistent RTL timing at lap {i + 1}")
        frame.update(
            dispatch=commit["dispatch"],
            commit=commit["commit"],
            code=f"{opcode(frame['op']):06b}",
        )
    last = data["frames"][-1]
    if (
        results["din"] != "1"
        or results["reply"] != f"1{int(data['accepted'])}{last['x']}{last['z']}"
    ):
        raise ValueError("inconsistent RTL interface")
    data["reply"] = results["reply"]
    if "ticks_total" in results:
        ticks = json.loads((directory / "ticks.json").read_text())
        if (
            len(ticks) != w * len(commits) + report["d"]
            or sum(ticks) != results["ticks_total"]
            or max(ticks) != results["ticks_peak"]
        ):
            raise ValueError("inconsistent decoder tick log")
        data["peak"] = max(ticks)
        for i, frame in enumerate(data["frames"]):
            frame["ticks"] = ticks[i * w : (i + 1) * w]


def _live(report, data):
    """Replay only the raw first shot, retaining the two sides of each clock cut."""
    from .walk_blind import verify
    from .walk_dual import DualMachine

    if report["decoder"] != DualMachine.decoder_name:
        raise ValueError("live state requires a dual decoder capture")

    class Recorder(DualMachine):
        def decode(self, key, following, events, out):
            prior = self.stats.copy()
            result = super().decode(key, following, events, out)
            now = self.stats - prior
            g = self.make_decoder(key, following)
            _, charges, hints, promoted, mask = self.live.get(0, (None, (), (), (), 0))
            d = self.d
            bins = [0] * d
            for v in charges:
                bins[g.pos[g.n + v][0] - g.a.nt] += 1
            # Last d rows of this lap, then the actual prefix from the next.
            counts = [
                int(events[0, g.cuts[r] : g.cuts[r + 1]].sum())
                for r in range(g.a.nt - d, g.a.nt + (d if following else 0))
            ]
            if any(a > b for a, b in zip(bins, counts[d:])):
                raise ValueError("retained charge without a corresponding event")
            index = self.stats["packets"] - 1
            data["frames"][index]["live"] = dict(
                hits=counts,
                held=bins,
                hints=len(hints),
                up=len(promoted),
                mask=mask,
                pairs=now["straddling_pairs"] + now["straddling_wave_pairs"],
            )
            return result

    engine = Recorder(data["d"], data["p"], data["idle"], seed=0)
    verify(report, engine)
    expected = data["width"] * len(data["frames"]) + data["d"] * int(data["accepted"])
    if engine.stats["rows"] != expected:
        raise ValueError("incorrect streaming row count")


def packet(report, rtl=None, *, live=False):
    """Validate command order, signs and both frames before dropping the raw records."""
    shot = report["first"]
    trace = shot["trace"]
    receiver = trace and trace[-1]["template"] == "PARK"
    if receiver:
        trace = trace[:-1]
    control, other = Controller(), Controller()
    program = early_y_program() if report.get("early_y") else sequence(
        macro=report.get("macro"), overlap=report.get("overlap", False)
    )
    expected = (req.name + ("+Y" if req.source else "") for req in program if req.name != "WAIT")
    parity = (1, 2, 4, 8, 16)
    previous = 0
    frames, rotations = [], []
    fork = None
    for lap, row in enumerate(trace, 1):
        op = row["template"]
        if row["lap"] != lap or row["events"] < previous:
            raise ValueError(f"out of order at lap {lap}")
        if op not in ("WAIT", "WAIT_OUT", "WAIT+Y"):
            req = next(expected, None)
            if op != control.choose(req):
                raise ValueError(f"unexpected command at lap {lap}")
        for key in ("raw", "decoded"):
            if len(row[key]) != 14 or not set(row[key]) <= {0, 1}:
                raise ValueError(f"bad {key} packet at lap {lap}")
        if op in PAIRS or split_action(op)[1]:
            parity = route(parity, op)
        if op in ("T", "T+Y"):
            rotations.append(parity[4])
        item = dict(
            lap=lap,
            op=op,
            events=row["events"] - previous,
            rows=parity,
            raw=row["raw"],
            decoded=row["decoded"],
            y=control.y,
        )
        previous = row["events"]
        _step(control, op, row["decoded"])
        if (control.x, control.z, bool(control.need_s), control.checks or 0) != (
            row["x"],
            row["z"],
            row["need_s"],
            row["checks"],
        ):
            raise ValueError(f"wrong decoded frame or decision at lap {lap}")
        item.update(x=control.x, z=control.z, branch=control.need_s, checks=control.checks)
        if fork is None:
            _step(other, op, row["raw"])
            item["alt"] = dict(x=other.x, z=other.z, branch=other.need_s, checks=other.checks)
            if op in ("T", "T+Y", "CHECK") and bool(_choice(other, op)) != bool(_choice(control, op)):
                difference = _choice(other, op) ^ _choice(control, op)
                terms, paths = _terms(trace[:lap], difference)
                fork = dict(lap=lap, terms=terms, paths=paths)
        frames.append(item)

    if not frames or next(expected, None) or tuple(rotations) != tour():
        raise ValueError("expected one complete 15-to-1 program")
    if parity != (1, 2, 4, 8, 16):
        raise ValueError("parity routing did not close")
    if shot["accepted"] != (control.checks == 0) or receiver and not shot["accepted"]:
        raise ValueError("inconsistent release")
    data = dict(
        d=report["d"],
        width=SLOTS * (2 * report["d"] + 2),
        p=report["p"],
        idle=report["idle"],
        raw_p=report.get("raw_p", 0),
        decoder=report.get("decoder", "matching"),
        fidel=shot.get("fidelity"),
        accepted=shot["accepted"],
        frames=frames,
        fork=fork,
        receiver=receiver,
    )
    if rtl is not None:
        _attach_rtl(Path(rtl), report, data)
    if live:
        _live(report, data)
    return data
