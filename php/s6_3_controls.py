"""§§5.1, 6.3. Send the Compilation A schedule through the protected pins.

This finite instruction encoding uses three command planes (the last
symbol is the access enable) and one serial-address plane. Hold a latched
address across the opening. A pending fixup has priority over an unexpected
command on its return tick. Unused addresses and invalid pulses idle.
"""
from dataclasses import asdict

from .s5_1_encoded import encoded_control, encoded_extra_control
from .s6_fast import AddressPort, route


COMMANDS = ("I", "H", "CS", "S", "T", "M", "RESET", "access")


def control_schedule(run, loc, p, seed, *, trace=False):
    ticks, side, slots = run["ticks"], run["side"], run["slots"]
    commands = bytearray(ticks)
    address = bytearray(ticks)
    by_tick = {e["tick"]: e for e in run["events"]}
    for t, e in by_tick.items():
        if e["kind"] == "address":
            address[t:t+e["duration"]] = bytes(map(int, e["bits"]))
        if e["kind"] == "exchange":
            commands[t] = COMMANDS.index("access")
        if e["kind"] == "gate":
            commands[t] = COMMANDS.index(e["op"])

    lower = encoded_control((c & 3 for c in commands), loc.protect, p=p, seed=f"grid:{seed}")

    def plane(name, bits):
        def protect(stage, tick, value, width):
            return loc.protect(name + stage[5:], tick, value, width)
        return encoded_extra_control(bits, protect, p=p, pulses=lower.pulses,
                                     seed=f"grid:{name}:{seed}")

    upper = plane("opcode", (c >> 2 for c in commands))
    serial = plane("address", address)
    if trace:
        # Keep the actual transmissions. Re-encoding the observed events
        # would lose corrupted or suppressed commands and the address bits.
        run.update(commands=asdict(lower), opcode=asdict(upper), address=asdict(serial))
    received = bytes(a + 4*b for a, b in zip(lower.decoded, upper.decoded))
    errors = dict(wire_flips=lower.errors + upper.errors + serial.errors,
                  frame_errors=len(lower.framing_errors),
                  command_errors=sum(a != b for a, b in zip(commands, received)),
                  address_errors=len(serial.mismatches), skipped=0)

    # Keep source ticks and the selected cell, never servo a bad access
    # back to the intended operand. A missed access leaves both tapes alone.
    port = AddressPort(side)
    held = None
    latch, loading = -1, None
    actual = {}
    for t, code in enumerate(received):
        if t == latch:
            held = loading
        source = by_tick.get(t, {})
        inst = source.get("instruction", "Idle")
        common = dict(tick=t, duration=1, instruction=inst)
        if source.get("kind") == "address":
            bits = serial.decoded[t:t+port.period]
            half = port.width
            word = "".join(map(str, bits))
            x, y = int(word[:half], 2), int(word[half:], 2)
            valid = x < side and y < side
            port.held = (x, y) if valid else (0, 0)
            cols, rows = port.unary()
            cell = list(port.held)
            loading = dict(cell=cell, path=[list(c) for c in route(cols, rows)])
            latch = t + port.period
            # A spurious prior exchange may owe a correction here.
            # The independent address port still shifts its word in.
            actual.setdefault(t, dict(source, bits=word, columns=cols, rows=rows,
                                      invalid=not valid, requested=source["cell"], **loading))
        if not code:
            continue
        if t in actual or t < latch:
            errors["skipped"] += 1
            continue
        op, s = COMMANDS[code], t % slots
        if op == "access":
            if not held or len(held["path"]) < 2 or t+slots >= ticks:
                errors["skipped"] += 1
                continue
            actual[t] = dict(common, kind="exchange", slot=s, **held)
            actual[t+slots] = dict(actual[t], kind="fixup", tick=t+slots)
        elif op == "CS" and s+1 >= slots:
            errors["skipped"] += 1
        else:
            actual[t] = dict(common, kind="gate", op=op, result=None,
                             slots=[s, s+1] if op == "CS" else [s])
    if not actual:
        actual[0] = dict(kind="idle", op="I", instruction="Idle", slots=[0], tick=0, duration=1)
    return actual, lower.pulses, errors
