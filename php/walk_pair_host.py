"""Serial input of the programmable two-ring top, and its testbench encoding."""

from .walk_address import compile_gate
from .walk_pair_filter_rtl import POLICIES
from .walk_pair_program import DEFAULT, Program


def packet(program=DEFAULT, *, limit=3, policy="pairs"):
    """Bytes to clock into din, MSB first. No per-shot observations."""
    if not isinstance(program, Program) or not 1 <= limit <= 3 or policy not in POLICIES:
        raise ValueError("expected a compiled program, 1..3 attempts and a filter policy")
    config = limit << 2 | POLICIES[policy]
    return bytes([config << 4 | (config ^ 15)]) + program.to_bytes() + compile_gate("CX", 0, 4)


def bench_header(program, limit, policy):
    """The bench reconstructs the config byte and clocks the same serial packet."""
    wire = packet(program, limit=limit, policy=policy)
    body, route = wire[1:-14], wire[-14:]
    return f"{route.hex()} {limit} {POLICIES[policy]} {len(body)} {body.hex()}"


def program_for(row):
    hw = row["rtl"]
    return Program.from_bytes(bytes.fromhex(hw["script"])) if "script" in hw else DEFAULT


def verify_program(row, trace):
    """Replay only the observed decisions and check each issue against its PC."""
    hw = row["rtl"]
    program = program_for(row)
    machine = program.machine()
    names = hw["machine"]["templates"]
    events = iter(hw["events"])
    before = 0
    expected = []
    count = len(row["attempts"])
    exhausted = row.get("exhausted", False)
    if not 1 <= count <= hw["limit"] or (exhausted and count != hw["limit"]):
        raise ValueError("incorrect attempt budget")
    if row["laps"] != 35 * count + (0 if exhausted else 2):
        raise ValueError("incorrect program duration")
    for attempt in range(count):
        head = checks = None
        for lap in range(35):
            if lap == 34:
                check = next(events)
                if check["kind"] != "check":
                    raise ValueError("missing corrected CHECK")
                checks = check["value"]
                if (checks == 0) != (attempt == count - 1 and not exhausted):
                    raise ValueError("incorrect termination after CHECK")
            pc, take, after = machine.step(lap, head=head, checks=checks)
            index = 35 * attempt + lap
            expected.append([index * 112, lap, pc, program.words[pc], before, int(take), after])
            before = after
            if names[2 * index + 1] != ("CX" if take else "WAIT"):
                raise ValueError(("wrong programmed geometry", index, pc))
            if lap == 34 and (check["cx"] != take or check["release"] != (checks == 0)):
                raise ValueError(("wrong PORT action", index))
            if lap in range(2, 31, 2):
                event = next(events)
                if event["kind"] != "head":
                    raise ValueError("missing corrected T bit")
                head = event["value"]
    if not exhausted:
        pc, inverse, after = machine.step(35, head=head, checks=checks)
        expected.append(
            [(row["laps"] - 2) * 112, 35, pc, program.words[pc], before, int(inverse), after]
        )
        dock = next(events)
        if dock["kind"] != "dock" or dock["value"] != row["decision"]:
            raise ValueError("missing consumer selection")
        if names[-1] != f"FIX{dock['value']}":
            raise ValueError("wrong dock geometry")
    else:
        inverse = False
    if trace != expected or next(events, None) is not None:
        raise ValueError("incorrect program counter, predicate or register trace")
    wire = packet(program, limit=hw["limit"], policy=hw["filter"])
    if wire[-14:].hex() != hw["program"]:
        raise ValueError("wrong installed CX route")
    return dict(serial=wire.hex(), listing=program.listing(), issues=trace, inverse=bool(inverse))
