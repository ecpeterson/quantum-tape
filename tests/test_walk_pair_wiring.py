"""Round-trip sector bitmaps against the on-device detector wiring."""

from importlib.util import find_spec
import json
from pathlib import Path
import unittest

DOCS = Path(__file__).resolve().parents[1] / "docs"
WALK = find_spec("stim") and find_spec("numpy")


@unittest.skipUnless(WALK, "requires walking circuit dependencies")
class WiringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import numpy as np

        from php.walk_pair_wiring import wiring

        folder = wiring()
        cls.rom = np.stack(
            [
                np.frombuffer(
                    bytes.fromhex((folder / f"sector{s}.hex").read_text()), dtype=">u2"
                ).reshape(16, 256, 256)
                for s in range(4)
            ]
        )

    def test_all_detector_wires(self):
        import numpy as np

        from php.walk_pair_grid_image import NAMES, image

        grid = np.memmap(image(7), dtype="<u8", mode="r").reshape(-1, 2)
        self.assertFalse(self.rom[:, 0].any())
        self.assertEqual((self.rom != 0).sum(axis=3).max(), 238)
        for code, name in enumerate(NAMES, 1):
            with self.subTest(name=name):
                desc = int(grid[code, 0])
                base, n = desc & 0xFFFFFFFF, desc >> 32 & 0xFFFFF
                xy = grid[base : base + 3 * n : 3, 0]
                links = self.rom[:, code]
                sector, time, slot = np.nonzero(links)
                address = links[sector, time, slot]
                np.testing.assert_array_equal(np.sort(address), np.arange(1, n + 1))
                np.testing.assert_array_equal(time, xy[address - 1] & 65535)
                np.testing.assert_array_equal(sector, (xy[address - 1] >> 16 & 1023) // 14)
                self.assertTrue(
                    ((links[:, :, 1:] > links[:, :, :-1]) | (links[:, :, 1:] == 0)).all()
                )
                self.assertFalse(((links[:, :, :-1] == 0) & (links[:, :, 1:] != 0)).any())

        a, b = (NAMES.index(arm) + 1 for arm in ("FIX0", "FIX1"))
        np.testing.assert_array_equal(self.rom[:, a, :112], self.rom[:, b, :112])

    def test_cut_overlap_and_last_row(self):
        from php.walk_pair_wiring import stimulus

        row = {"d": 7, "laps": 2, "rtl": {"machine": {"templates": ["INIT", "NARROW", "FIX1"]}}}
        # t=112 shared INIT output / NARROW input, concurrent with a
        # computer report halfway through FIX1. The terminal row also
        # includes both factory and computer probes.
        ids = [26761, (1 << 20) | 1, (2 << 20) | 27508, (1 << 20) | 30721, (2 << 20) | 62331]
        text = "ab 1 0 5\n" + "".join(f"{w:x}\n" for w in ids) + "5\n"
        config, taps, *rows = stimulus(row, text).splitlines()
        self.assertEqual((config, taps), ("ab 1 0", "1 5"))
        self.assertEqual(len(rows), 225)

        def active(t):
            return {i: int(w, 16) for i, w in enumerate(rows[t].split()) if int(w, 16)}

        self.assertEqual(active(112), {0: 1, 8: 1, 12: 1})
        self.assertEqual(active(224), {0: 1, 6: 1 << 71})
        with self.assertRaisesRegex(ValueError, "duplicate report"):
            stimulus(row, "ab 1 0 2\n1\n1\n")

    def test_recover_recording_from_each_local_bitmap(self):
        from php.walk_pair_grid_image import NAMES
        from php.walk_pair_wiring import stimulus

        for row in json.loads((DOCS / "walk-pair-rtl.json").read_text())["runs"]:
            with self.subTest(case=row["id"]):
                config, taps, *lines = stimulus(row).splitlines()
                src = DOCS / "walk-pair-inputs" / (row["id"] + ".txt")
                header, *words = src.read_text().splitlines()
                params, count = header.rsplit(" ", 1)
                n = int(count)
                self.assertEqual(config, params)
                self.assertEqual(taps.split(), [str(len(words) - n), *words[n:]])
                codes = [NAMES.index(k) + 1 for k in row["rtl"]["machine"]["templates"]]
                final = row["laps"] - 2
                observed = []
                for time, line in enumerate(lines):
                    self.assertEqual(len(line), 16 * 65 - 1)
                    for lane, bits in enumerate(line.split()):
                        mask = int(bits, 16)
                        if not mask:
                            continue
                        bus, sector = divmod(lane, 4)
                        lap, dt = divmod(time, 112)
                        if bus < 2:
                            self.assertEqual(dt, 0)
                            dt = 112
                            lap -= 1
                        self.assertTrue(0 <= lap < row["laps"])
                        if lap < final:
                            owner = 2 * lap + bus % 2
                        elif bus % 2:
                            owner = len(codes) - 1
                            dt += (lap - final) * 112
                        else:
                            owner = lap + final
                        while mask:
                            low = mask & -mask
                            slot = low.bit_length() - 1
                            local = int(self.rom[sector, codes[owner], dt, slot])
                            self.assertNotEqual(local, 0)
                            observed.append(f"{(owner << 20) | local:x}")
                            mask ^= low
                self.assertCountEqual(observed, words[:n])


if __name__ == "__main__":
    unittest.main()
