"""Rebuild a noisy resident job using only packed reports and the design.

    python -m php.walk_blind build/noisy/d3.json

replay() ignores all simulator decisions and labels. verify() compares
them to the independently decoded result only after replay completes.
The returned words use the same format as walk_bus.verify_record. The
experimental early-Y dispatch is software only. The parked receiver
contributes d rounds of lookahead at release. Its perfect scoring probe
and its subsequent logical correction are outside this control trace.
"""

import argparse
import json
from pathlib import Path

import numpy as np

from .walk_bus import opcode
from .walk_factory import Controller
from .walk_lap import compile_lap, name
from .walk_noisy import PARK, Machine
from .walk_program import PAIRS, SLOTS, sequence, split_action
from .walk_syndrome import _plan


def _read(trace, index, n, prefix=False):
    """Read just n low-order bits. Limit lookahead to the required bytes."""
    if index >= len(trace) or "packed" not in trace[index]:
        raise ValueError(f"missing raw reports at lap {index + 1}")
    count = (n + 7) // 8
    data = trace[index]["packed"]
    if prefix:
        data = data[: 2 * count]
    if len(data) != 2 * count:
        raise ValueError(f"raw record size at lap {index + 1}")
    buf = np.frombuffer(bytes.fromhex(data), dtype=np.uint8)
    return np.unpackbits(buf, count=n, bitorder="little")


def _events(plan, bits, incoming, rounds=None):
    """Use only recorded checks to form a boundary, including Y launches."""
    if len(incoming) != len(plan.incoming):
        raise ValueError("incompatible stabilizer interfaces")
    groups = plan.rounds[:rounds]
    rows = []
    for g in groups:
        # g.terms includes one sentinel index for padding short XORs.
        buf = np.empty(g.stop - g.oldest + 1, dtype=np.uint8)
        buf[:-1] = bits[g.oldest : g.stop]
        buf[-1] = 0
        signs = np.bitwise_xor.reduce(buf[g.terms], axis=1) ^ g.expected
        rows.append(signs[: len(g.labels)])
    rows[0][: len(incoming)] ^= incoming
    return np.concatenate(rows), signs[len(groups[-1].labels) :]


def _future(d, trace, index, following, outgoing):
    if following is None:
        return np.empty(0, dtype=np.uint8)
    if following == PARK:
        n = d * d - 1
        reports = _read(trace, index, d * n).reshape(d, n)
        events = reports.copy()
        events[0] ^= outgoing
        events[1:] ^= reports[:-1]
        return events.ravel()
    plan = _plan(d, *following)
    bits = _read(trace, index, plan.rounds[d - 1].stop, prefix=True)
    return _events(plan, bits, outgoing, d)[0]


def _packet(d, key, bits):
    """Fold signs directly from the lap assembler's measurement indices."""
    op, source, _ = key
    signs = compile_lap(d, *key).bits(bits.tolist())
    x = [signs.get(f"x{i}", 0) if op != "INIT" else 0 for i in range(5)]
    z = [signs.get(f"z{i}", 0) for i in range(5)]
    extra = [0, 0, 0, signs["source"] if source else 0]
    dock, macro = split_action(op)
    if op in PAIRS:
        for i, label in enumerate("AB", start=int(op[-1])):
            x[i] ^= signs["X" + label]
            z[i] ^= signs["Z" + label]
    elif op == "T" or dock == "S":
        recipient = 3 if macro else 4
        x[recipient] ^= signs["x"]
        z[recipient] ^= signs["b"]
        extra[0] = signs["a"]
    elif op in ("CHECK", "REJECT"):
        for i, slot in enumerate(range(1, 5) if op == "CHECK" else [0]):
            extra[i] = signs[f"readX{slot}"] ^ z[slot]
            x[slot] = z[slot] = 0
    return x + z + extra


def _signs(key, decoded):
    op, source, _ = key
    labels = [b + str(i) for b in "xz" for i in range(5)]
    if op in PAIRS:
        labels += ["XA", "XB", "ZA", "ZB"]
    elif op == "T" or split_action(op)[0] == "S":
        labels += ["a", "b", "x"]
    elif op == "CHECK":
        labels += [f"readX{i}" for i in range(1, 5)]
    signs = dict(zip(labels, decoded))
    if source:
        signs["source"] = decoded[13]
    return signs


def _run(report, engine, requests=None):
    d, slack = report["d"], report["slack"]
    if requests is None and report.get("early_y"):
        from .walk_program import early_y_program

        requests = early_y_program()
    if requests is None and slack is None and "service" in report:
        from .walk_pressure import requests as scheduled_program

        requests = scheduled_program(d, report["service"])
    if requests is None and (slack is None or slack < 1):
        raise ValueError("a wait lap is required to resolve adaptive commands")
    if engine is None:
        from .walk_graph import (
            ComponentMachine,
            GraphMachine,
            GuardedMachine,
            WalkingMachine,
        )
        from .walk_offers import LocalMachine, LocalWalkingMachine

        decoder = dict(
            offers=LocalMachine,
            graph=GraphMachine,
            guarded=GuardedMachine,
            components=ComponentMachine,
            walking=WalkingMachine,
            matching=Machine,
        ).get(report.get("decoder", "matching"))
        if report.get("decoder") == "local-walk":
            decoder = LocalWalkingMachine
        if report.get("decoder") == "dual":
            from .walk_dual import DualMachine

            decoder = DualMachine
        if report.get("decoder") == "hierarchy":
            from .walk_hierarchy_factory import FactoryHierarchy

            decoder = FactoryHierarchy
        extra = {}
        if report.get("decoder") == "reconsider":
            from .walk_reconsider import Reconsider

            decoder = Reconsider
            extra = Reconsider.settings(report)
        if decoder is None:
            raise ValueError("unknown decoder")
        if issubclass(decoder, LocalMachine):
            config = report.get("resources", {})
            extra = {
                "refine": 0,
                **{
                    k: config[k]
                    for k in ("steps", "radius", "passes", "refine", "near")
                    if k in config
                },
            }
        engine = decoder(d, report["p"], report["idle"], seed=0, **extra)
    if engine.d != d:
        raise ValueError("wrong decoder distance")
    trace = report["first"]["trace"]
    width = SLOTS * (2 * d + 2)
    if requests is None:
        requests = sequence("1", slack, macro=report.get("macro"), overlap=report.get("overlap", False))
    requests = list(requests)
    control = Controller()
    incoming = carry = np.empty(0, dtype=np.uint8)
    total = 0

    def choose(req):
        return control.choose(req.name), req.source, req.wait_for

    dispatch = width // 2 - 6
    for j, req in enumerate(requests):
        key = choose(req)
        plan = _plan(d, *key)
        bits = _read(trace, j, plan.rounds[-1].stop)
        events, outgoing = _events(plan, bits, incoming)
        total += int(events.sum())
        events[: len(carry)] ^= carry
        early = None
        next_dispatch = width // 2 - 6
        if req.name == "T" and req.source:
            # Select the next template before inspecting its records. All
            # T parity terms must already have arrived at the early tap.
            from .walk_hierarchy_factory import T_CAPTURE

            terms = compile_lap(d, *key).signs["a"]
            if max(terms) >= plan.rounds[T_CAPTURE - 1].stop:
                raise ValueError("late raw T parity")
            early = int(engine.early_t(events[None, :], [0])[0])
            control.need_s = (control.x >> 4) ^ int(bits[terms].sum() % 2) ^ early
            next_dispatch = engine.live[0].issue_clock()
        if j + 1 < len(requests):
            following = choose(requests[j + 1])
        else:
            following = PARK if key[0] == "ACCEPT" else None
        prefix = _future(d, trace, j + 1, following, outgoing)
        window = np.concatenate((events, prefix))[None, :]
        correction = engine.decode(key, following, window, len(outgoing))[0]
        if early is not None and early != correction[10]:
            raise ValueError("T sign changed after dispatch")
        # Window decoders index outgoing endpoints in reverse. The
        # continuous decoder keeps its own state and returns zeros here.
        carry = correction[14:][::-1]
        incoming = outgoing
        raw = _packet(d, key, bits)
        decoded = (np.array(raw, np.uint8) ^ correction[:14]).tolist()
        control.latch(key[0], _signs(key, decoded))
        template = name(*key)
        word = dict(
            template=template,
            code=opcode(template),
            dispatch=j * width + dispatch,
            packet=sum(b << i for i, b in enumerate(decoded)),
            branch=control.need_s,
            frame=[control.x, control.z],
            syndrome=control.checks,
        )
        dispatch = next_dispatch
        yield word, raw, decoded, total
    if len(trace) != len(requests) + int(control.checks == 0):
        raise ValueError("wrong number of measurement records for computed release decision")


def replay(report, engine=None, requests=None):
    """Derive every master and frame word through EXIT from raw reports."""
    return [row[0] for row in _run(report, engine, requests)]


def verify(report, engine=None, requests=None):
    """Compare recorded debug fields with a completed blind replay."""
    result = list(_run(report, engine, requests))
    for i, (word, raw, decoded, total) in enumerate(result):
        log = report["first"]["trace"][i]
        expected = dict(
            lap=i + 1,
            template=word["template"],
            x=word["frame"][0],
            z=word["frame"][1],
            checks=word["syndrome"] or 0,
            need_s=bool(word["branch"]),
            raw=raw,
            decoded=decoded,
            events=total,
        )
        for field, value in expected.items():
            if log.get(field) != value:
                raise ValueError(f"lap {i + 1} has inconsistent {field}")
    if report["first"]["accepted"] != (result[-1][0]["syndrome"] == 0):
        raise ValueError("inconsistent acceptance flag")
    return [row[0] for row in result]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("records", type=Path, nargs="+")
    for path in parser.parse_args().records:
        words = verify(json.loads(path.read_text()))
        print(json.dumps(dict(record=str(path), laps=len(words), exit=words[-1])))
