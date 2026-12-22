"""Compare every escape fault's 339-bit mask to forward Stim propagation."""

from collections import defaultdict
from importlib.util import find_spec
import unittest


HAVE = all(find_spec(m) for m in ("numpy", "stim", "pymatching"))
if HAVE:
    import numpy as np
    import stim

    from php.walk_circuit import checks, logical_sites
    from php.walk_lake_cultivation import D, position
    from php.walk_lake_cultivation_install import installed
    from php.walk_lake_cultivation_seed import _DATA
    from php.walk_lake_cultivation_source import Source


def schedule(rom, data):
    """Recover idles as gaps between consecutive uses within a wire lifetime."""
    last = dict.fromkeys(data, 34)
    gates, idle = defaultdict(list), defaultdict(list)
    tick = 0
    for op in rom.body:
        if op.name == "TICK" and not op.tag:
            tick += 1
        if tick < 35 or op.name in ("DETECTOR", "TICK"):
            continue
        ids = tuple(q.value for q in op.targets_copy())
        width = 2 if op.name == "CX" else 1
        for k in range(0, len(ids), width):
            gates[tick].append((op.name, ids[k:k + width]))
        for q in ids:
            if q in last:
                for t in range(last[q] + 1, tick):
                    idle[t].append(q)
            if op.name in ("M", "MX"):
                del last[q]
            else:
                last[q] = tick
    for q, prev in last.items():
        for t in range(prev + 1, tick):
            idle[t].append(q)
    return gates, idle


@unittest.skipUnless(HAVE, "walking dependencies")
class EscapeMasks(unittest.TestCase):
    def test_all_single_faults(self):
        rom = installed()
        ids = {p: q for q, p in rom.coords.items()}
        data = [ids[p] for p in _DATA]
        gates, idle = schedule(rom, data)
        self.assertEqual(sorted(gates), list(range(35, 77)))

        # One independent simulation lane per fault. The 21 input Paulis
        # include Y on each site as a check on the two X and Z generators.
        n = 21 + 15_246 + 2_202
        sim = stim.FlipSimulator(batch_size=n, disable_stabilizer_randomization=True)
        expected = []

        def inject(name, wires, columns):
            flip = {"M": "X", "MX": "Z", "R": "X", "RX": "Z"}.get(name)
            self.assertEqual(len(columns), 1 if flip else 2 * len(wires))
            for code in range(1, 1 << len(columns)):
                mask = 0
                for j, col in enumerate(columns):
                    if code >> j & 1:
                        mask ^= col
                for j, q in enumerate(wires):
                    letter = flip or "IXZY"[(code >> (2 * j)) & 3]
                    sim.set_pauli_flip(letter, qubit_index=q, instance_index=len(expected))
                expected.append((name, wires, code, mask))

        # The source compiles its tables in reverse chronological order.
        source = Source(0)
        active, waiting = reversed(source.gates), reversed(source.idle)
        for q, cols in zip(data, source.start, strict=True):
            inject("input", (q,), cols)
        for tick in sorted(gates):
            for name, wires in gates[tick]:
                if name in ("M", "MX"):
                    inject(name, wires, next(active))
                if name in ("R", "RX"):
                    # With randomization disabled, Stim can retain the old
                    # commuting Pauli on reset. Clear both axes so a fresh
                    # wire starts with the same raw-report convention.
                    other = "RX" if name == "R" else "R"
                    sim.do(stim.CircuitInstruction(other, wires))
                sim.do(stim.CircuitInstruction(name, wires))
                if name not in ("M", "MX"):
                    inject(name, wires, next(active))
            for q in sorted(idle[tick]):
                inject("idle", (q,), next(waiting))
        self.assertIsNone(next(active, None))
        self.assertIsNone(next(waiting, None))
        self.assertEqual(len(expected), n)
        self.assertEqual(sim.num_measurements, 289)

        # Final 48 check signs and both Bell parities. The untouched
        # reference cannot contribute a flip to either logical probe.
        tape = {position(p): q for q, p in rom.coords.items()}
        probes = [v for _, v in sorted(checks(D).items())]
        probes.extend((b, logical_sites(D, b)) for b in "ZX")
        for basis, sites in probes:
            terms = [basis + str(tape[s]) for s in sites]
            sim.do(stim.Circuit("MPP " + "*".join(terms)))
        self.assertEqual(sim.num_measurements, 339)
        rows = np.packbits(sim.get_measurement_flips().T, axis=1, bitorder="little")
        for lane, (name, wires, code, mask) in enumerate(expected):
            self.assertEqual(int.from_bytes(rows[lane], "little"), mask,
                             f"lane {lane}, {name} {wires}, fault {code}")
