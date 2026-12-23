"""Required walking processor RTL regressions. Run from the checkout root.

    python -m tests.check_walk_lake_rtl

Install requirements-walk.txt and put Icarus Verilog (iverilog and vvp)
on PATH. Each hardware test builds its own ROMs and simulation inputs.
"""

import unittest
from importlib.util import find_spec
from shutil import which

# The full device, accelerated controller bench and individual report
# adapter have different interfaces. Exercise each of them explicitly.
CHECKS = (
    "test_walk_lake_interlock",
    "test_walk_lake_protected",
    "test_walk_lake_emission",
    "test_walk_lake_device_replay",
    "test_walk_lake_direct_rtl",
    "test_walk_lake_cultivator",
    "test_walk_lake_cultivation_rtl",
    "test_walk_lake_data_phase",
    "test_walk_lake_pipeline.StationTests",
    "test_walk_lake_pipeline_control",
    "test_walk_lake_pipeline_decoder",
    "test_walk_lake_pipeline_rtl",
    "test_walk_lake_buffer_bound.ProtectedStationTests",
    "test_walk_lake_reader_witness.ProtectedReaderWitness",
    "test_walk_lake_seam",
    "test_walk_lake_lane",
    "test_walk_lake_fast_factory",
    "test_walk_lake_timing_rtl",
    "test_walk_lake_flyby_control",
    "test_walk_lake_flyby_physical",
    "test_walk_lake_flyby_spatial",
    "test_walk_lake_flyby_archive",
    "test_walk_lake_strips_rom",
    "test_walk_lake_strip_grid",
    "test_walk_lake_strip_grid_integration",
    "test_walk_lake_strip_pins",
    "test_walk_lake_turnout_control",
    "test_walk_lake_turnout_pins",
    "test_walk_lake_turnout_grid",
    "test_walk_lake_turnout_spatial",
    "test_walk_lake_gate_grid",
    "test_walk_lake_station_gates",
    "test_walk_lake_pins",
    "test_walk_lake_readout",
    "test_walk_lake_measured",
    "test_walk_lake_delivery",
    "test_walk_lake_gate_archive",
)


def main():
    if not __debug__:
        raise SystemExit("RTL checks require Python assertions enabled.")
    tools = [name for name in ("iverilog", "vvp") if not which(name)]
    if tools:
        raise SystemExit(f"Missing Icarus tools on PATH ({', '.join(tools)}).")
    packages = ("numpy", "stim", "pymatching", "networkx")
    missing = [name for name in packages if find_spec(name) is None]
    if missing:
        raise SystemExit(
            f"Missing {', '.join(missing)}. Install requirements-walk.txt and rerun."
        )

    suite = unittest.TestSuite()
    for name in CHECKS:
        checks = unittest.defaultTestLoader.loadTestsFromName("tests." + name)
        if not checks.countTestCases():
            raise SystemExit(f"Missing RTL checks in {name}")
        suite.addTests(checks)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    if result.skipped:
        raise SystemExit("Incomplete RTL checks. Resolve the skips above and rerun.")


if __name__ == "__main__":
    main()
