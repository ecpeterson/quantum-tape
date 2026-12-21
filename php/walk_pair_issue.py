"""Drive both station strips with the actual prefix transactions and check every wire."""

from .walk_address import compile_gate, decode
from .walk_drive import Window
from .walk_pair_consumer import schedule as consume
from .walk_pair_cosim import build, simulate
from .walk_program import windows
from .walk_ring_port import schedule as port


def reference(row):
    """Independent pin oracle from the very windows used by the circuits."""
    if row["d"] != 7:
        raise ValueError("station sequencer requires d=7")
    out = [[0] * 9 for _ in range(112 * row["laps"])]

    def strip(start, base, commands):
        t = start
        for w in commands:
            length = w.rounds or 7
            for j in range(length):
                pins = out[t + j]
                for a, b in w.joins:
                    if abs(a - b) == 7:
                        pins[0] |= 1 << (base + min(a, b))
                    elif a // 7 == b // 7 and (a + 1) % 7 == b % 7:
                        pins[1] |= 1 << (base + a)
                    elif a // 7 == b // 7 and (b + 1) % 7 == a % 7:
                        pins[1] |= 1 << (base + b)
                    else:
                        raise ValueError(("nonlocal bond", a, b))
                if j == 0:
                    for i, axis in w.prep.items():
                        pins[2 + (axis == "Z")] |= 1 << (base + i)
                    if w.load:
                        pins[7] |= 1 if not base else 2
                if j == length - 1:
                    for i, axis in w.read.items():
                        pins[4 + (axis == "Z")] |= 1 << (base + i)
                if w.park is not None:
                    pins[8] = 1
            t += length
        return t

    def launch(t, k):
        for pins in out[t + 96 : t + 112]:
            pins[6] |= k

    t = 0
    for a in row["attempts"]:
        for name in a["names"]:
            op = {"T+Y": "T", "WAIT_OUT": "WAIT"}.get(name, name)
            commands = [Window(rounds=96), *port()] if op == "PORT" else windows(7, op)
            if name == "T+Y":
                launch(t, 1)
            if strip(t, 0, commands) != t + 112:
                raise ValueError("factory length")
            t += 112
    templates = row.get("rtl", {}).get("machine", {}).get("templates")
    if templates is None:
        strip(34 * 112, 14, decode(compile_gate("CX", 0, 4)))
    else:
        for lap in range(t // 112):
            if templates[2 * lap + 1] == "CX":
                strip(lap * 112, 14, decode(compile_gate("CX", 0, 4)))
    strip(t, 0, windows(7, "INIT"))
    strip(t + 112, 0, windows(7, "NARROW"))
    launch(t, 2)
    if strip(t, 14, consume(7, row["decision"])) != len(out):
        raise ValueError("computer length")
    return out


def issue(row, events, *, program=None):
    """Only raw taps and corrections enter RTL. Compare outputs after execution."""
    if program is None:
        program = compile_gate("CX", 0, 4)
    inputs = []
    end = 112 * row["laps"]
    for p in row["rtl"]["passes"]:
        due = p["through"] if p["through"] is not None else end
        for beat in p["beats"]:
            inputs.append(f"{due} " + " ".join(f"{v:x}" for v in beat) + "\n")
    exe = build(
        "issue", "walk_address_replay", "walk_dock_tree", "walk_route_controls", "walk_pair_control"
    )
    lines = simulate(
        exe, f"{program.hex()} {row['rtl']['limit']} {end} {len(inputs)}\n" + "".join(inputs)
    )
    return verify_pins(row, events, program, lines)


def verify_pins(row, events, program, lines):
    """Validate both the separate station bench and the integrated machine."""
    commands = []
    decisions = []
    laps = []
    frame = None
    for line in lines:
        tag, *args = line.split()
        if tag == "P":
            t = int(args[0])
            mask = int(args[1], 16)
            pins = [(mask >> (28 * i)) & 0xFFFFFFF for i in range(6)]
            pins.extend([(mask >> 168) & 3, (mask >> 170) & 3, mask >> 172])
            commands.append([t, pins])
        elif tag in ("J", "C"):
            event = events[len(decisions)]
            if (tag == "C") != (event["kind"] == "check") or list(map(int, args)) != [
                event["t"],
                event["value"],
            ]:
                raise ValueError(("wrong station decision", event, line))
            decisions.append(event)
            if tag == "J":
                event.update(taps=[], fresh=[])
        elif tag == "T":
            t, delay, fresh, values = args
            e = decisions[-1]
            k = len(e["taps"])
            if (
                int(delay) != k * 4 + 3
                or int(t) != e["t"] + k
                or int(fresh, 16) * e["value"] != int(values, 16)
            ):
                raise ValueError(("inconsistent relay", e, line))
            e["taps"].append(int(fresh, 16).bit_count())
            e["fresh"].append(fresh)
        elif tag == "L":
            if int(args[0]) != len(laps) * 112:
                raise ValueError("lap slip")
            laps.append(int(args[1]))
        elif tag == "F":
            frame = int(args[0], 16)
        else:
            raise ValueError(line)
    if frame != row["rtl"]["controller"]["frame"] or len(decisions) != len(events):
        raise ValueError(("incomplete control", frame, len(decisions)))
    if laps != list(range(35)) * len(row["attempts"]) + [35, 36]:
        raise ValueError(("wrong lap sequence", laps))
    for e in decisions:
        if e["kind"] != "check" and (len(e["taps"]) != 14 or e["taps"][-1] != 98):
            raise ValueError(("relay timeout", e))
    expected = reference(row)
    compact = [[t, p] for t, p in enumerate(expected) if t % 112 == 0 or p != expected[t - 1]]
    if compact != commands:
        for a, b in zip(commands, compact, strict=True):
            if a != b:
                raise ValueError(("station mismatch", a, b))
    return dict(program=program.hex(), pins=commands, laps=laps, frame=frame)
