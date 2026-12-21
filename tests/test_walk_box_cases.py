"""Check the RTL fixtures against physical channels and traced graph lifts."""
from importlib.util import find_spec
import unittest

from php.walk_box_cases import physical_cases
from php.walk_box_decoder import Boxes


HAVE = all(find_spec(x) for x in ("stim", "numpy", "pymatching"))


@unittest.skipUnless(HAVE, "walking dependencies")
class PhysicalCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {c.name: c for c in physical_cases()}

    def test_lifts(self):
        expected = {
            "route": {"three_resets": 0},
            "promote": {"promoted": 32},
            "retire": {"retire_reset": 64 ^ 128, "same_bin": 64},
            "wedge": {"selector_reset": 1024, "selector_report": 1024,
                      "report_and_top_z": 1536, **{f"top_z_{i}": 512 for i in range(1,4)}},
            "y_s": {"y_report": 8192, "y_and_s": 8192 ^ (1024 << 14)},
        }
        self.assertEqual(self.cases.keys(), expected.keys())
        for name, case in self.cases.items():
            self.assertEqual(set(case.pins), {u for h in case.vectors.values() for u in h})
            self.assertEqual(len(set(case.vectors.values())), len(case.vectors))
            self.assertTrue(expected[name].keys() <= case.vectors.keys())
            boxes = Boxes(case.pos, case.edges, period=case.period, trace=True)
            for key, hits in case.vectors.items():
                with self.subTest(case=name, vector=key):
                    word, pending, stages = boxes.decode(hits, case.scales)
                    self.assertEqual(bool(pending), key == "unresolved")
                    if key in expected[name]:
                        self.assertEqual(word, expected[name][key])
                    if key == "three_resets":
                        self.assertEqual(hits, (2352, 3240))
                        self.assertEqual(stages[0]["winners"], [(10, 8, 0)])
                    if key == "promoted":
                        self.assertEqual([s["remaining"] for s in stages], [3, 0])
                        self.assertEqual([s["cumulative"] for s in stages], [0, 32])
                    if key == "same_bin":
                        self.assertEqual(stages[0]["input_cells"], 1)
                    if key == "y_and_s":
                        self.assertEqual([case.pos[u][0] for u in hits], [111, 112, 113])
                        self.assertEqual(len(stages[0]["winners"]), 1)

    def check_channels(self, circuit, probes):
        """Ask Stim for intact physical mechanisms with each signed syndrome."""
        import stim

        query = stim.DetectorErrorModel("\n".join("error(1) " + s for s in probes))
        found = {}
        for err in circuit.explain_detector_error_model_errors(dem_filter=query):
            signature = " ".join(str(t.dem_target) for t in err.dem_error_terms)
            found[signature] = {
                (loc.tick_offset, loc.instruction_targets.gate, t.gate_target.value)
                for loc in err.circuit_error_locations
                for t in loc.instruction_targets.targets_in_range
            }
        for signature, locations in probes.items():
            for loc in locations:
                self.assertIn(loc, found[signature], signature)

    def test_narrow_faults(self):
        from php.walk_faults import slab

        self.check_channels(slab(7, ("NARROW", False, ""), .001, .0001), {
            "D2352 D2648": [(49, "X_ERROR", 8)],
            "D2648 D2944": [(55, "X_ERROR", 64)],
            "D2944 D3240": [(61, "X_ERROR", 9)],
            # Three additional faults give a singleton at the first pin.
            "D2352 D2359": [(43, "X_ERROR", 64)],
            "D2078 D2359": [(48, "M", 121)],
            "D2078 L4": [(42, "M", 65)],
            "D1496 L5": [(30, "DEPOLARIZE1", 123)],
            "D2088 L5": [(43, "Z_ERROR", 123)],
            "D2663 L5": [(54, "DEPOLARIZE1", 122)],
            "D3537 L5": [(72, "MX", 122)],
            "D8434": [(168, "M", 256)],
            "D8598 L6": [(168, "MX", 88)],
            "D8752 L7": [(169, "Z_ERROR", 88)],
            "D9045 L7": [(174, "DEPOLARIZE1", 144)],
        })

    def test_wedge_and_handoff_faults(self):
        from php.walk_faults import slab
        from php.walk_tip_audit import _groups, physical

        source = physical(7, True, "inclusive")
        self.check_channels(source, {
            "D241 L10": [(1, "X_ERROR", 548)],
            "D243 L9": [(1, "Z_ERROR", 101), (1, "Z_ERROR", 102)],
            "D249 L9": [(1, "Z_ERROR", 103), (1, "Z_ERROR", 104)],
            "D255 L9": [(1, "Z_ERROR", 105), (1, "Z_ERROR", 106)],
            "D2289 D2568 L10": [(54, "M", 205)],
            "D27818 D28104 L13": [(671, "M", 152)],
            "D28104 L13": [(672, "DEPOLARIZE1", 96)],
        })
        _, ambiguous = _groups(source)
        wedge = self.cases["wedge"]
        for key in ("selector_reset", "selector_report"):
            self.assertNotIn(wedge.vectors[key], ambiguous)
        self.assertIn(wedge.vectors["top_z_1"], ambiguous)
        self.check_channels(slab(7, ("S", False, ""), .001, .0001), {
            "D340 L10": [(6, "M", 40)],
            "D341 L9": [(6, "DEPOLARIZE1", 152)],
        })
        joined = self.cases["y_s"]
        self.assertEqual(joined.pins, (27818, 28104, 28204, 28205))
        self.assertEqual([e.label for e in joined.edges if e.detectors == {28104}],
                         [8192, 512 << 14])


@unittest.skipUnless(HAVE, "walking dependencies")
class RouteFaultTests(unittest.TestCase):
    def test_physical_report_deltas(self):
        from php.walk_box_route_fault import route_fault
        from php.walk_faults import slab
        from php.walk_port_rank import layout
        from php.walk_syndrome import _plan
        from php.walk_tip_audit import physical

        # Read the detector annotations directly, including the revised
        # wedge comparisons. Place zeros at the auxiliary probe records.
        def detectors(key, name, circuit):
            first, last, _ = layout(7, name)
            rounds = _plan(7, *key).rounds
            count, terms = 0, []
            for op in circuit:
                count += op.num_measurements
                if op.name == "DETECTOR":
                    terms.append([count + q.value for q in op.targets_copy()])

            def read(lap):
                record = ([0]*len(first) +
                          [w >> i & 1 for w, g in zip(lap["rows"], rounds, strict=True)
                           for i in range(g.stop-g.start)] + [0]*len(last))
                self.assertEqual(len(record), count)
                events = [sum(record[i] for i in row) % 2 for row in terms]
                return events[:-len(last)], events[-len(last):]
            return read

        key = ("NARROW", False, "")
        narrow = detectors(key, "NARROW", slab(7, key))
        source = detectors(("T", True, ""), "T+Y", physical(7, True, "inclusive"))
        blank = [dict(name=name, rows=[0]*112, raw=0, corrected=0, x=0, z=0)
                 for name in ("INIT", "NARROW", "T+Y")]
        for fault, hits, raw in (
                ("promoted", [1496, 2088, 2663], 32),
                ("unresolved", [1496, 2088, 2663, 3537], 0),
                ("retire_reset", [8598, 8752], 64)):
            with self.subTest(fault=fault):
                _, route, head = route_fault(blank, fault)
                events, carry = narrow(route)
                self.assertEqual([i for i, v in enumerate(events) if v], hits)
                following, outgoing = source(head)
                self.assertEqual(following[:len(carry)], carry)
                self.assertFalse(any(following[len(carry):] + outgoing))
                shift = 128 if fault == "retire_reset" else 0
                self.assertEqual((route["raw"], route["corrected"], route["z"]),
                                 (raw, shift, shift >> 5))
                self.assertEqual((head["raw"], head["corrected"], head["z"]), (shift, shift, 0))
                self.assertFalse(any(any(lap["rows"]) for lap in blank))
