"""Replay the factory master using DIN and measurement bits alone.

A word starts at W/2 - 6 in the preceding lap. The last bit reaches the
opposite side by W - 1. The six-bit bus, response bits and debug probes
are internal. Only DIN is an external program signal.
"""
from pathlib import Path

from .walk_factory import Controller
from .walk_lap import compile_lap, name
from .walk_program import ISA, SLOTS, Lap, program, split_action, wiring
from .walk_route import MACROS

CODES = (*ISA, 'S', 'DUMP', 'ACCEPT', 'REJECT', 'WAIT_OUT', 'WAIT+Y', 'T+Y')
# 23 is reserved for the parked receiver. Route words are 011 D J V.
# D consumes a dock patch, J enables its ZZ seam, V selects the route.
MACRO_CODES = {"ROUTE": 0b011000, "NARROW": 0b011001}


def opcode(template):
    dock, macro = split_action(template)
    if not macro:
        return CODES.index(template)
    if dock == "FIX":
        raise ValueError("unresolved dock decision")
    return MACRO_CODES[macro] | (bool(dock) << 2) | ((dock == "S") << 1)


def decode(word):
    """Recover the station enables from the actual six latched bits."""
    if word in range(len(CODES)):
        return CODES[word]
    if word >> 3 != 0b011 or (word & 6) == 2:
        raise ValueError("unknown code or dock join without consumption")
    route = "NARROW" if word & 1 else "ROUTE"
    if not word & 4:
        return route
    return ("S+" if word & 2 else "DUMP+") + route


def enables(word, step, d):
    """Route active, consume dock, enable the dock ZZ seam, in this round."""
    dock, macro = split_action(decode(word))
    route = bool(macro) and step < (7 if macro == "NARROW" else 5) * d
    return int(route), int(bool(dock) and step < d), int(dock == "S" and step < d)


def pack_signs(op, signs):
    """Encode the internal fourteen-bit walk_frame input from sign XORs."""
    fields = [f"{b}{j}" for b in "xz" for j in range(5)]
    if op.startswith(("CX", "XC", "SWAP")):
        fields.extend(("XA", "XB", "ZA", "ZB"))
    elif op == "T" or split_action(op)[0] == "S":
        fields.extend(("a", "b", "x"))
    elif op == "CHECK":
        fields.extend(f"readX{j}" for j in range(1, 5))
    if "source" in signs:
        fields += [None]*(13-len(fields)) + ["source"]
    return sum(signs.get(key, 0) << j for j, key in enumerate(fields))


def receive(samples, slack, width, *, macro=None, overlap=False):
    """Parse only the values at known sample times. Return requests in order."""
    auto = samples.get(0, 0)
    if auto not in (0, 1):
        raise ValueError("non-binary pin")
    if macro is not None and not auto:
        raise ValueError("compact route requires autonomous mode")
    if overlap and macro not in MACROS:
        raise ValueError("overlap requires a route macro")
    it = program(macro=macro) if auto else None
    pending = False
    i = lap = 0
    while True:
        if auto:
            op = next(it)
        else:
            times = [lap*width+j for j in range(1, 5)]
            if any(samples.get(t) not in (0, 1) for t in times):
                raise ValueError("missing word")
            op = ISA[int("".join(str(samples[t]) for t in times), 2)]
        if (op == "INIT") != (i == 0):
            raise ValueError("one INIT required")
        if pending and op not in MACROS:
            yield Lap("FIX", i-1)
            lap += 1
            pending = False
        yield Lap("FIX+" + op if pending else op, i, op == 'T' and slack == 0)
        pending = False
        lap += 1
        if op in ('CHECK', 'T'):
            for k in range(slack):
                yield Lap('WAIT', i, op == 'T' and k+1 == slack, op)
            pending = overlap and op == "T"
            if not pending:
                yield Lap('FIX' if op == 'T' else 'EXIT', i)
            lap += slack + int(not pending)
        if op == "CHECK":
            break
        i += 1


def deliver(word, parent, depth, width):
    """Simulate each local serial relay, one round per diagonal link."""
    decode(word)  # Validate even if the tree has no branches.
    packet = tuple(map(int, f"{word:06b}"))
    outputs = {}
    for q, p in parent.items():  # wiring() returns breadth-first order
        start, bits = (width//2-6, packet) if p is None else outputs[p]
        if p is not None:
            if abs(q[1]-p[1]) != 1 or (q[0]-p[0]) % width not in (1, width-1):
                raise ValueError("nonlocal wire")
            start += 1
        if start != width//2-6+depth[q] or start+6 > width:
            raise ValueError("late arrival")
        latch = 0
        for b in bits:
            latch = (latch << 1) | b
        if latch != word:
            raise ValueError("bad relay")
        outputs[q] = start, bits
    return outputs


def replay(d, samples, slack, packed, *, macro=None, overlap=False):
    """Run blind, with one low-level measurement record per lap.

    No phase exponents, fault mask, accept bit, emitted signs or program
    listing enter the replay. Each lap determines the next template.
    """
    import numpy as np
    samples = {int(t): int(x) for t, x in samples.items()}
    parent, depth = wiring(d)
    w = SLOTS*(2*d+2)
    control = Controller()
    result, propagated = [], set()
    requests = receive(samples, slack, w, macro=macro, overlap=overlap)
    for lap, (req, raw) in enumerate(zip(requests, packed, strict=True), 1):
        op = control.choose(req.name)
        key = (op, req.source, req.wait_for)
        word = opcode(name(*key))
        if word not in propagated:
            deliver(word, parent, depth, w)
            propagated.add(word)
        if split_action(op)[1]:
            op = decode(word)
            key = (op, False, "")
        code = compile_lap(d, *key)
        raw = bytes.fromhex(raw)
        n = code.circuit.num_measurements
        if len(raw) != (n+7)//8:
            raise ValueError("impossible number of measurements for this decision")
        bits = np.unpackbits(np.frombuffer(raw, dtype=np.uint8), bitorder='little',
                             count=n).tolist()
        signs = code.bits(bits)
        control.latch(op, signs)
        result.append(dict(template=name(*key), code=word, dispatch=(lap-1)*w+w//2-6,
                           packet=pack_signs(op, signs),
                           branch=control.need_s, frame=[control.x, control.z],
                           syndrome=control.checks))
    return result


def verify_record(shot):
    words = replay(shot['d'], shot['samples'], shot['slack'],
                   (lap['packed'] for lap in shot['trace']), macro=shot.get('macro'),
                   overlap=shot.get('overlap', False))
    for i, (actual, expected) in enumerate(zip(words, shot['trace'], strict=True)):
        for field in ('template', 'branch', 'frame', 'syndrome'):
            if actual[field] != expected[field]:
                raise ValueError(f"lap {i+1} has inconsistent {field}")
    return words


def waveform(shot, path):
    """Generate a VCD with external pins and separately scoped internal probes.

    Use one initial reset clock followed by nominal one-microsecond rounds.
    The sign-packet timing assumes at least one slack lap. The result is tagged to the
    terminal cut and serialized one lap later. No subsequent quantum
    storage is simulated in the interval reserved for output transport.
    """
    words = verify_record(shot)
    w = shot['width']
    samples = {int(k): v for k, v in shot['samples'].items()}
    report = shot['rounds'] + w
    reply = [1, int(shot['accepted']), *shot['frame']]
    dispatch = {q['dispatch']: q['code'] for q in words}
    commit = {(j+2)*w+w//2-7: q for j, q in enumerate(words)} if shot['slack'] else {}
    with Path(path).open('w') as f:
        f.write("""$timescale 1 ns $end
$scope module pins $end
$var wire 1 ! round_clk $end
$var wire 1 " din $end
$var wire 1 # dout $end
$var wire 1 ) rst $end
$upscope $end
$scope module internal $end
$var wire 1 $ dispatch $end
$var wire 1 % bus_valid $end
$var wire 1 & bus_bit $end
$var wire 6 ' issued [5:0] $end
$var wire 6 ( active [5:0] $end
$var wire 1 * commit $end
$var wire 14 + signs [13:0] $end
$var wire 5 , frame_x [4:0] $end
$var wire 5 - frame_z [4:0] $end
$var wire 1 . route_active $end
$var wire 1 / consume_dock $end
$var wire 1 : dock_zz $end
$upscope $end
$enddefinitions $end
#0
0!
1)
0"
0#
0$
0%
0&
b0 '
b0 (
0*
b0 +
b0 ,
b0 -
0.
0/
0:
#500
1!
#1000
0)
""")
        issued = 0
        x = z = 0
        for t in range(report+4):
            issued = dispatch.get(t, issued)
            j = t % w - w//2+6
            valid = 0 <= j < 6 and t < shot['rounds']-w
            bus = (issued >> (5-j)) & 1 if valid else 0
            active = words[t//w-1]['code'] if w <= t < shot['rounds'] else 0
            route, consume, join = enables(active, t % w, shot["d"])
            out = reply[t-report] if t >= report else 0
            ns = (t+1)*1000
            packet = 0
            if t in commit:
                packet = commit[t]['packet']
                x, z = commit[t]['frame']
            if t:
                f.write(f"#{ns}\n")
            f.write(f"0!\n{samples.get(t,0)}\"\n{int(t in commit)}*\nb{packet:014b} +\n"
                    f"#{ns+500}\n1!\n{out}#\n{int(t in dispatch)}$\n"
                    f"{int(valid)}%\n{bus}&\nb{issued:06b} '\nb{active:06b} (\n"
                    f"b{x:05b} ,\nb{z:05b} -\n{route}.\n{consume}/\n{join}:\n")
    return words
