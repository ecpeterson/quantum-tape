"""Export control, raw parity accumulation and detector supports for the scope.

Run after php.walk_hierarchy_demo. Times are controller rising-edge numbers,
starting at DIN. Detector row zero and INIT step zero occur one lap later.

The command, packet and frame edges are those verified by walk_frame_trace.
The relay travel model adds one comparison per diagonal link. The partial
packet at step s includes that step's reports. For each fired detector,
a tap is 512 * comparisons_ago + index_in_that_comparison, including carried
terms from the previous lap. Indices are in the physical measurement order.
"""

import argparse
import json
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

import numpy as np

from .walk_blind import _events, _future, _read, _signs
from .walk_bus import deliver, opcode, receive
from .walk_factory import Controller
from .walk_hierarchy import deadline, levels
from .walk_hierarchy_decision import horizon
from .walk_hierarchy_factory import T_CAPTURE
from .walk_lap import name
from .walk_meter_rtl import _key, _wiring, layout, rows
from .walk_noisy import PARK
from .walk_program import SLOTS, early_y_program, wiring
from .walk_syndrome import _plan

ROOT = Path(__file__).resolve().parents[1]
STRIDE = 512


def _word(bits):
    return sum(int(b) << j for j, b in enumerate(bits))


@lru_cache(maxsize=32)
def _template(d, op):
    """The same mask compiler that emitted the checked RTL walk meter."""
    width, _ = layout(d)
    if width > STRIDE:
        raise ValueError("insufficient address width for a raw report")
    result = []
    for (n, k), (checks, packet) in zip(rows(d, op), _wiring(d, op), strict=True):
        if len(checks) != k:
            raise ValueError("wrong detector count")
        # Convert RTL window offsets to distance-independent addresses.
        detectors = [
            (bit, [i // width * STRIDE + i % width for i in terms]) for bit, terms in checks
        ]
        result.append((n, detectors, packet))
    return result


def _support(check, carry=None):
    """Concatenate a seam detector with its predecessor's raw check terms."""
    bit, terms = check
    if carry is not None:
        old, past = carry
        bit ^= old
        terms = terms + [i + STRIDE for i in past]
    return bit, terms


def _verify_hit(history, constant, terms):
    parity = constant
    for address in terms:
        age, index = divmod(address, STRIDE)
        if age >= len(history) or index >= len(history[-1 - age]):
            raise ValueError("raw detector tap outside its physical row")
        parity ^= history[-1 - age][index]
    if parity != 1:
        raise ValueError("detector signal does not match its raw support")


def _meter(d, trace):
    """Replay each measurement and check every exported tap against raw bits."""
    incoming = np.empty(0, np.uint8)
    history, detectors, packets, carry = [], [], [], []
    count = hits = 0
    for i, row in enumerate(trace):
        op = row["template"]
        template = _template(d, op)
        bits = _read(trace, i, sum(g[0] for g in template))
        if len(carry) != len(incoming):
            raise ValueError("wrong incoming port count")
        if op == "PARK":
            events = _future(d, trace, i, PARK, incoming)
            incoming = ()
        else:
            plan = _plan(d, *_key(op))
            events, incoming = _events(plan, bits, incoming)
        cursor = head = word = 0
        partial = []
        for step, (n, checks, packet) in enumerate(template):
            sample = bits[cursor : cursor + n].tolist()
            cursor += n
            history.append(sample)
            word ^= _word(sum(sample[v] for v in indices) & 1 for indices in packet)
            partial.append(word)
            k = len(checks) - (len(incoming) if step + 1 == len(template) else 0)
            fired = []
            for j in np.flatnonzero(events[head : head + k]).tolist():
                old = carry[j] if step == 0 and j < len(carry) else None
                const, addresses = _support(checks[j], old)
                _verify_hit(history, const, addresses)
                fired.append([j, const, addresses])
            detectors.append(fired)
            count += k
            hits += len(fired)
            head += k
        carry = template[-1][1][k:]
        if head != len(events) or cursor != len(bits):
            raise ValueError("inconsistent detector or measurement count")
        if op != "PARK":
            if word != _word(row["raw"]) or hits != row["events"]:
                raise ValueError(f"wrong packet or hit count in lap {i + 1}")
            packets.append(partial)
    if carry:
        raise ValueError("missing receiver comparison")
    return packets, detectors, count


@lru_cache(maxsize=4)
def _relay(d):
    parents, depths = wiring(d)
    index = {v: j for j, v in enumerate(depths)}
    depth = [[*v, h] for v, h in depths.items()]
    parent = [index.get(parents[v], -1) for v in depths]
    return depth, parent


@lru_cache(maxsize=64)
def _code(d, op):
    width = SLOTS * (2 * d + 2)
    parents, depths = wiring(d)
    word = opcode(op)
    deliver(word, parents, depths, width)
    return f"{word:06b}"


@lru_cache(maxsize=8)
def _support_times(d, op, launch=False):
    return horizon(d, op, launch=launch)


def _controller(d, trace, commits, closed, packets, *, macro=None, overlap=False, early_y=False):
    """Retire each verified packet. Check the adaptive choice on each issue."""
    w = SLOTS * (2 * d + 2)
    control = Controller()
    program = early_y_program() if early_y else receive({0: 1}, 1, w, macro=macro, overlap=overlap)
    laps = []
    for i, (req, row, rtl, close, partial) in enumerate(
        zip(program, trace, commits, closed, packets, strict=True), 1
    ):
        op = control.choose(req.name)
        key = op, req.source, req.wait_for
        template = name(*key)
        if template != row["template"] or i != row["lap"]:
            raise ValueError("incorrect instruction")
        start = i * w
        dispatch = start - w // 2 - 6
        if early_y and req.name.startswith("FIX"):
            dispatch = start - w + T_CAPTURE + 2
        commit = start + w + w // 2 - 7
        retire = start + w + d
        raw, decoded = partial[-1], _word(row["decoded"])
        if close is not None and (close["op"], close["t"] + w, close["word"]) != (
            op,
            retire,
            raw ^ decoded,
        ):
            raise ValueError(f"decoder closure disagrees with lap {i}")
        incoming = control.x >> 4
        control.latch(op, _signs(key, row["decoded"]))
        actual = {
            "lap": i,
            "template": template,
            "dispatch": dispatch,
            "commit": commit,
            "raw": row["raw"],
            "decoded": row["decoded"],
            "x": control.x,
            "z": control.z,
            "need_s": bool(control.need_s),
            "checks": control.checks or 0,
            "accept": int(control.checks == 0),
            "events": row["events"],
        }
        if any(rtl[k] != v or (k in row and row[k] != v) for k, v in actual.items()):
            raise ValueError(f"frame or timing mismatch at lap {i}")
        decision = None
        if op in ("T", "CHECK"):
            # The hierarchy's slow shift is phased from INIT, one lap after
            # DIN. Changing the route changes this phase on each decision.
            tag = _support_times(d, op, req.source)
            last = max(
                start + tag["direct"],
                w + deadline(levels(d), start - w + tag["ambiguity"]),
            )
            # The T+Y branch is dispatched directly from the early tap.
            # CHECK and older schedules consume a complete committed packet.
            early = template == "T+Y"
            consumer = i if early else i + 1
            capture = start + T_CAPTURE if early else commit - 1
            decision = dict(
                last=last,
                spare=capture - 1 - last,
                action=trace[consumer]["template"],
                dispatch=commits[consumer]["dispatch"],
                start=(consumer + 1) * w,
            )
            if decision["dispatch"] != capture + 2:
                raise ValueError("unexpected decision consumer")
            if early:
                a = (partial[T_CAPTURE - 1] >> 10) & 1
                correction = ((raw ^ decoded) >> 10) & 1
                j = incoming ^ a ^ correction
                if (
                    decision["spare"] < 0
                    or j != control.need_s
                    or j != int(decision["action"].split("+")[0] == "S")
                    or any((v >> 10) & 1 != a for v in partial[T_CAPTURE:])
                ):
                    raise ValueError(f"incorrect early T choice at lap {i}")
                decision.update(capture=capture, incoming=incoming, raw=a, correction=correction, j=j)
        laps.append(
            dict(
                lap=i,
                op=template,
                code=_code(d, template),
                dispatch=dispatch,
                start=start,
                end=start + w - 1,
                retire=retire,
                capture=commit - 1,
                commit=commit,
                partial=partial,
                raw=raw,
                correction=raw ^ decoded,
                decoded=decoded,
                x=control.x,
                z=control.z,
                y=control.y or 0,
                need_s=int(bool(control.need_s)),
                checks=control.checks or 0,
                accept=actual["accept"],
                decision=decision,
            )
        )
    return laps


def wire(report, folder):
    """Return the wire display object for a checked resident recording."""
    result = json.loads((folder / "results.json").read_text())
    rtl = json.loads((folder / "trace.json").read_text())
    trace = report["first"]["trace"]
    d = report["d"]
    w = SLOTS * (2 * d + 2)
    accepted = report["first"]["accepted"]
    if (
        report["decoder"] != "hierarchy"
        or report["slack"] != (None if report.get("early_y") else 1)
        or result["din"] != "1"
        or len(trace) != len(rtl) + int(accepted)
        or accepted != (trace[-1]["template"] == "PARK")
        or any(report[k] != result[k] for k in ("d", "decoder", "seed", "slack"))
    ):
        raise ValueError("incompatible controller recording")
    digest = sha256(b"".join(bytes.fromhex(row["packed"]) for row in trace)).hexdigest()
    if result["reports_sha256"] != digest:
        raise ValueError("raw reports disagree with RTL recording")
    packets, detectors, count = _meter(d, trace)
    if (len(detectors), sum(map(len, detectors)), count) != (
        result["slices"],
        result["events"],
        result["detectors"],
    ):
        raise ValueError("incorrect event stream")
    # Captures without the optional hierarchy log still carry the decoded
    # signs in both transcripts. The scope checks the regenerated CA banks
    # against their XOR with the independently reconstructed raw packet.
    closed = (
        [p for p in report["trace_ca"] if p["kind"] == "commit"]
        if "trace_ca" in report
        else [None] * len(rtl)
    )
    laps = _controller(
        d,
        trace[: len(rtl)],
        rtl,
        closed,
        packets,
        macro=report.get("macro"),
        overlap=report.get("overlap", False),
        early_y=report.get("early_y", False),
    )
    depth, parent = _relay(d)
    last = laps[-1]
    done = last["end"] + 1
    reply_at = done + w
    reply = f"1{last['accept']}{last['x']}{last['z']}"
    if (reply, reply_at + 4) != (result["reply"], result["clocks"]):
        raise ValueError("incorrect frame reply")
    taps = {
        op: [packet for _, _, packet in _template(d, op)]
        for op in sorted({row["template"] for row in trace})
    }
    return dict(
        seed=report["seed"],
        width=w,
        d=d,
        clocks=result["clocks"],
        din="1",
        reply=reply,
        done=done,
        frameDone=last["commit"],
        replyAt=reply_at,
        receiver=d * int(accepted),
        laps=laps,
        depth=depth,
        parent=parent,
        taps=taps,
        detectors=detectors,
    )


def export(seed, directory=ROOT / "build", d=7):
    stem = f"atlas-{d}-{seed}"
    report = json.loads((directory / (stem + ".json")).read_text())
    data = wire(report, directory / "walk-rtl" / stem)
    path = directory / "scope" / f"wire-{seed}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, separators=(",", ":")) + "\n")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("seeds", nargs="*", type=int)
    opts = parser.parse_args()
    for seed in opts.seeds or [
        v["seed"] for v in json.loads((ROOT / "docs/walk-hierarchy-demo.json").read_text())
    ]:
        print(export(seed), flush=True)
