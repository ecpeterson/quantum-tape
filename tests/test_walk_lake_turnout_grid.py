"""Compare all six RTL gate layers with the physical walking circuit."""

import unittest
from importlib.util import find_spec
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

from php.walk_lake_turnout import Port, _edge, _frame
from php.walk_lake_turnout_gates import ALL, Request, bits, check, read_selected

HAVE = all(find_spec(m) for m in ("numpy", "stim", "pymatching"))


def requests(d, lengths):
    p = 2 * (d + 1)
    for t in range(7 * p, 9 * p):
        # Ordinary moving XX and horizontal wrap while other sites read or reset.
        yield Request(
            t, zz=bits(3, 13, 17, 24), xx=bits(1, 19), px=1, pz=bits(9),
            mx=bits(20), mz=bits(23), opening=t % 3 == 0, split=t % 3 == 1,
        )
    for split in (3 * p, 9 * p):
        # Include every switch tick in both exit orders, the preparation,
        # the seam birth and split, and the first wholly delivered round.
        port = Port(d, lengths, 0, p // 2, split)
        times = {0, port.join - 1, split - 1, split, port.ready}
        times.update(range(port.join, port.join + p + 1))
        for a in port.starts:
            times.update(range(a - 1, a + p + 1))
        for t in sorted(times):
            joined = port.join <= t < split
            yield Request(
                t, zz=bits(13) if joined else 0, xx=bits(12, 14) if joined else 0,
                pz=bits(12, 19) if t == 0 else 0,
                opening=t == port.join, split=t == split - 1, port=port,
            )
    # Every installed appliance, including a stationary D0 MY spanning
    # the virtual D6 -> D0 cut. Exercise two distinct physical offsets.
    for kind, slot in ((0, 5), (1, 5), (1, 19), (0, 18), (1, 18),
                       (1, 25), (2, 18), (2, 14)):
        n = p // 2 if kind == 0 else p
        neighbour = (slot // 7) * 7 + (slot + (-1 if kind == 2 else 1)) % 7
        for cut in (6 * p + p - 2, 13 * p):
            for tick in range(n):
                t = cut + tick - (n if kind != 2 else 0)
                yield Request(t, live=ALL ^ bits(slot, neighbour),
                              appliance=(kind, slot, cut, tick))


@unittest.skipUnless(which("iverilog") and which("vvp") and HAVE, "requires Icarus and walking dependencies")
class TurnoutGateTests(unittest.TestCase):
    def test_physical_bus(self):
        for d, lengths in ((3, (7, 7)), (5, (8, 10)), (7, (8, 9))):
            with self.subTest(d=d, lengths=lengths):
                samples = [(req.descriptor(2 * d + 2, lengths), req) for req in requests(d, lengths)]
                links = {}
                self.assertGreater(check(d, lengths, samples, links=links), 0)
                for _, req in samples:
                    if not req.port:
                        continue
                    p = req.port.pitch
                    if any(a <= req.t < a + p for a in (req.port.join, *req.port.starts)):
                        actual = links[req]
                        # A second count from undirected circuit edges,
                        # independent of the RTL direction codes.
                        counts = [[0] * 4 for _ in range(3)]
                        for (_, k, op, _), endpoints in _frame(req.port, req.t):
                            if op == "CX":
                                kind = _edge(*endpoints, p, lengths)
                                if kind != "local":
                                    j = 0 if kind == "bridge" else 1 + endpoints[0][0]
                                    counts[j][k - 1] += 1
                        self.assertEqual(actual, [req.t, *counts])
                    else:
                        self.assertNotIn(req, links)


class TurnoutLogTests(unittest.TestCase):
    def test_interpolated_span_and_switch_errors(self):
        # The compressed trace has one descriptor per pitch. Check
        # nontrivial offsets and both edges of a simultaneous exit.
        port = Port(3, (7, 7), 0, 8, 16)
        reqs = {t: Request(t, port=port) for t in (5, 9, 16, 23, 24)}
        log = "".join(
            f"{t} 8 fffffff 0 0 0 0 0 0 0 0 0 0 0 0 {t*0x10001:08x} "
            f"{3 if t < 24 else 0} {3 if t == 16 else 0}\n"
            for t in range(0, 32, 8)
        )
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "gate.log"

            def read(data):
                path.write_text(data)
                return list(read_selected(path, reqs, 8, port.lengths, 32))

            self.assertEqual(len(read(log)), 5)
            for old, new in (("3 3\n", "3 1\n"), ("00100010", "00100011"),
                             ("ffffff", "fffffa"), ("24 8", "24 4")):
                with self.subTest(old=old), self.assertRaises(ValueError):
                    read(log.replace(old, new))
