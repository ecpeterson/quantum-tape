"""Station evidence in the two forward-processor recordings."""
from copy import deepcopy
from importlib.util import find_spec
import json
import unittest

from php.walk_lake_cultivation_view import validate_station
from php.walk_lake_flyby_view import CULTIVATION_ARCHIVE


class CultivationView(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {r["id"]: r for r in json.loads(CULTIVATION_ARCHIVE.read_text())}

    def test_open_f0_and_rejected_seed(self):
        for record in self.runs.values():
            validate_station(record)
        c = self.runs["cult"]["cultivation"]
        shot, = c["attempts"]
        self.assertEqual((shot["stop"], shot["frame"], shot["fired"]), (128, 1, []))
        (layer, site, pauli), = shot["faults"]
        self.assertEqual(divmod(691 + layer, 6), (127, 4))
        self.assertEqual((site, pauli), (219, "Y"))
        self.assertEqual([c["taps"][c["face"][j]][1] for j in shot["residual"]],
                         [211, 227, 212, 228])

        c = self.runs["cultRetry"]["cultivation"]
        bad, good = c["attempts"]
        self.assertEqual(bad["faults"], [[8, 22, "Z"]])
        self.assertEqual(int(c["gates"][8][22], 36), 24)
        self.assertEqual(sorted(c["detectors"][j][0] for j in bad["fired"]),
                         [28, 34, 44, 44, 49, 51, 52])
        self.assertEqual((bad["accepted"], good["accepted"], good["stop"]), (False, True, 256))

    def test_stale_mask_and_misplaced_pulse(self):
        for field, replacement in (("residual", []), ("faults", [[75, 218, "Y"]]),
                                   ("fired", [32]), ("reports", "0" * 304)):
            r = deepcopy(self.runs["cult"])
            r["cultivation"]["attempts"][0][field] = replacement
            with self.assertRaises(ValueError):
                validate_station(r)
        r = deepcopy(self.runs["cultRetry"])
        r["cultivation"]["gates"][8] = "0" * 256
        with self.assertRaisesRegex(ValueError, "gate schedule"):
            validate_station(r)

    @unittest.skipUnless(all(find_spec(m) for m in ("numpy", "stim", "pymatching")),
                         "walking dependencies")
    def test_fault_tap_preserves_draws(self):
        from php.walk_lake_cultivation_source import Source

        tapped, control = Source(17), Source(17)
        entries = []
        for strike, p in ((True, 0), (False, 0.001), (False, 0.1)):
            entries.clear()
            observed = tapped.sample(p, strike=strike, fault_tap=lambda *v: entries.append(v))
            self.assertEqual(observed, control.sample(p, strike=strike))
            self.assertEqual(observed.faults, len(entries))
