"""Join the final factory lap to a remote parity phase, with a new factory job.

Check the complete four-row schedule for physical conflicts. The conditional
channel calculation below is independent of this geometry check. It starts
from an accepted ideal encoded resource with an arbitrary known Pauli frame.
"""

import json
from pathlib import Path
import numpy as np

from .walk_address import compile_gate, decode
from .walk_drive import Drive, Window
from .walk_program import dock_window, parallel, windows
from .walk_ring_port import inputs, path, schedule
from .walk_source import source

# Upper factory, factory work, upper computer, computer work.
BASE = 14
DOCK = BASE + 5


def _computer(w):
    """Translate a two-row computer command into four-row addresses."""
    return Window(
        tuple((a + BASE, b + BASE) for a, b in w.joins),
        {i + BASE: b for i, b in w.prep.items()},
        {i + BASE: b for i, b in w.read.items()},
        tuple(i + BASE for i in w.load),
        w.rounds,
    )


def stages(d, install, *, bell=True):
    """Times are relative to the beginning of a successful ACCEPT lap."""
    packet = compile_gate("CX", 0, 4)
    cx = [_computer(w) for w in decode(packet)]
    pitch = 2 * d + 2
    lap = 7 * pitch
    gap = lap - len(cx) * d - pitch
    # The initial live registers walk independently of F0.
    if not bell:
        # For a fair sequential control, share the last local CNOT
        # windows with steps on the other strip. Align to whole windows.
        hops = list(schedule(d, bell=False))
        first = lap // d - len(hops)
        steps = [*cx, *([Window()] * (first + len(hops) - len(cx)))]
        for t, hop in enumerate(hops, first):
            steps[t] = parallel(steps[t], hop)
        if lap % d:
            steps.append(Window(rounds=lap % d))
        yield 35, steps
    elif gap >= 0:
        yield 35, [*cx, *([Window(rounds=gap)] if gap else []), *schedule(d)]
    else:
        # For larger d, prepare the links alongside the last D0 lift.
        # The two d-round windows end at 14d. The lap ends at 14d + 14.
        prep, read, _ = schedule(d)
        yield 35, [*cx[:-1], parallel(cx[-1], prep), read, Window(rounds=14)]
    # New factory INIT is independent of the first, unconditional dock.
    inject = Window(((DOCK - 1, DOCK),), read={DOCK: "X"})
    yield 36, [parallel(next(windows(d, "INIT")), inject), Window(rounds=lap - d)]
    # Only the Y seam depends on the selector. The second CNOT packet
    # is identical on both branches. Its first operation uses D0 and V0.
    cx[0] = parallel(cx[0], _computer(dock_window("S" if install else "DUMP")))
    factory = list(windows(d, "NARROW"))[:-1]
    for i, w in enumerate(factory):
        cx[i] = parallel(w, cx[i])
    yield 37, [*cx, Window(rounds=lap - len(cx) * d)]


def check_schedule(d, install, *, bell=True):
    drive = Drive(d, slots=7, live=inputs(), rows=4)
    pitch, lap = drive.pitch, drive.width
    station = source(d)
    held = set()
    rows = []
    for number, commands in stages(d, install, bell=bell):
        peak = [0, 0]
        start = drive.t
        port_start = None
        for w in commands:
            if number == 35 and port_start is None and any(a < BASE for a, _ in w.joins):
                port_start = drive.t - start
            for fr in drive.run(w):
                fr.check(drive.width, drive.height)
                if fr.load:
                    if held != fr.load or fr.t != 2 * lap:
                        raise ValueError("Y source handoff mismatch")
                    held.clear()
                counts = [0, 0]
                for _, y in fr.step.measure:
                    counts[int(y >= 2 * pitch)] += 1
                # The source occupies the stationary D5 site during the last
                # pitch of lap 36. Check all six gate layers and stored data.
                if 2 * lap - pitch <= fr.t < 2 * lap:
                    for k in range(6):
                        layer = station.layers[6 * (fr.t - 2 * lap + pitch) + k]
                        for op, *sites in layer:
                            footprint = {(x + 5 * pitch, y + 2 * pitch) for x, y in sites}
                            if not fr.active.isdisjoint(footprint):
                                raise ValueError("Y gate collides with moving register")
                            if op == "R":
                                held.update(footprint)
                            if op == "M":
                                held.difference_update(footprint)
                                counts[1] += 1
                        if not fr.active.isdisjoint(held):
                            raise ValueError("Y storage collision")
                peak = [max(a, b) for a, b in zip(peak, counts, strict=True)]
        expected = set(range(BASE, DOCK))
        if number == 35:
            expected.add(path()[-1])
        else:
            expected.update(range(5))
        if drive.t - start != lap or drive.live != expected:
            raise ValueError("wrong live ports at lap boundary")
        if drive.physical != frozenset(q for i in drive.live for q in drive.data(i)):
            raise ValueError("cut through an unfinished bridge")
        if held != (drive.data(DOCK) if number == 36 else set()):
            raise ValueError("wrong station output")
        rows.append(
            dict(
                lap=number,
                peak_reports=peak,
                live=sorted(expected),
                station=bool(held),
                port_start=port_start,
            )
        )
    return dict(
        d=d, install=install, method="bell" if bell else "step", laps=rows, comparisons=drive.t
    )


def check_channel():
    """Every target/resource frame and both measurement records, on open data.

    Matrices are in D0,D4 order. The three spectators factor as identity.
    Pending control Paulis can be pushed through the CNOTs independently.
    Both measured heads and the pending data frame act on the parity wire.
    """
    X = np.array([[0, 1], [1, 0]], complex)
    identity = np.eye(2)
    Z = np.diag([1, -1])
    paul = np.array([identity, X, Z, X @ Z])
    w = np.exp(1j * np.pi / 4)
    cx = np.eye(4)[[0, 1, 3, 2]]
    goal = np.diag([1, w, w, 1])
    records = np.arange(1 << 11)
    x, z, u, v, A, B, h, k, y, c, e = [(records >> i) & 1 for i in range(11)]

    def head(r, a, b):
        matrix = np.zeros((len(records), 2, 2), complex)
        indices = np.arange(len(records))
        matrix[:, 0, 0] = r[indices, a]
        matrix[:, 1, 1] = (1 - 2 * b) * r[indices, 1 - a]
        return matrix / np.sqrt(2)

    first = head(paul[u + 2 * v] @ (np.array([1, w]) / np.sqrt(2)), A, B)
    second = head(paul[2 * y] @ (np.array([1, 1j]) / np.sqrt(2)), c, e)
    install = A ^ x ^ u
    second[install == 0] = identity
    xf = x ^ h
    zf = z ^ B ^ v ^ k ^ (install & (xf ^ y ^ c ^ e))
    incoming = paul[x + 2 * z]
    result = paul[xf + 2 * zf].transpose(0, 2, 1) @ second @ paul[h + 2 * k] @ first @ incoming
    # Normalize by the known amplitude for these records, checking branch
    # probability and phase on arbitrary inputs rather than just basis states.
    actual = cx @ np.kron(identity, result) @ cx
    normalized = actual * (2 ** (1 + install))[:, None, None]
    phase = normalized[:, 0, 0]
    if not np.allclose(abs(phase), 1, atol=1e-12, rtol=0) or not np.allclose(
        normalized, phase[:, None, None] * goal, atol=1e-12, rtol=0
    ):
        raise ValueError("incorrect parity phase")
    return len(records)


if __name__ == "__main__":
    rows = [
        check_schedule(d, j, bell=bell)
        for d in (3, 5, 7, 13)
        for j in (0, 1)
        for bell in (True, False)
    ]
    data = dict(conditional_checks=check_channel(), geometry=rows)
    out = Path(__file__).resolve().parents[1] / "docs" / "walk-address-parity.json"
    out.write_text(json.dumps(data, indent=2) + "\n")
    print(data["conditional_checks"], rows[-1])
