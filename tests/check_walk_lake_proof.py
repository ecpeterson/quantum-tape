"""Run the regression checks mapped in docs/walking-lake-proof-checks.md."""

import unittest

# Keep each proof dependency visible. Full discovery also includes older
# decoders, exploratory noise comparisons and optional resource fixtures.
CHECKS = (
    "test_walk_surgery_locality",
    "test_walk_lake_certificate",
    "test_walk_lake_signs",
    "test_walk_lake_compact",
    "test_walk_lake_live.CellTests",
    "test_walk_lake_erosion",
    "test_walk_lake_squeeze",
    "test_walk_lake_receiver",
    "test_walk_lake_patient",
    "test_walk_lake_patient_causes",
    "test_walk_lake_patient_witness",
    "test_walk_lake_microtrace",
    "test_walk_lake_proof",
    "test_walk_lake_channel_signed",
    # Adaptive schedules, source interfaces and feedback across live cuts.
    "test_walk_lake_rect",
    "test_walk_lake_parked",
    "test_walk_lake_turnout",
    "test_walk_lake_loop_bell",
    "test_walk_lake_turnout_connectivity",
    # Forward Bell aperture, timing controls and the separate reversing experiment.
    "test_walk_lake_flyby",
    "test_walk_lake_fast_timing",
    "test_walk_lake_cultivation",
    "test_walk_lake_cultivation_seed",
    "test_walk_lake_cultivation_prefix",
    "test_walk_lake_cultivation_masks",
    "test_walk_lake_cultivation_live",
    "test_walk_lake_fusion",
    "test_walk_lake_landing",
    "test_walk_lake_pipeline.PipelineTests",
    "test_walk_lake_fixed_y",
    "test_walk_lake_cultivation_port",
    "test_walk_lake_timing_witness",
    "test_walk_lake_compiler_timing",
    "test_walk_lake_flyby_decoder",
    "test_walk_lake_shuttle",
    "test_walk_lake_short",
    "test_walk_lake_short_time",
    "test_walk_lake_seam_time",
    "test_walk_lake_short_calendar",
    "test_walk_lake_machine",
    "test_walk_lake_flow_check",
    "test_walk_lake_chart",
    "test_walk_y_scaling",
    "test_walk_tip_audit",
    "test_walk_lake_sources",
    "test_walk_lake_adaptive",
    "test_walk_lake_pair",
    "test_walk_pair_program",
    "test_walk_pair_instrument",
    "test_walk_lake_program",
    "test_walk_lake_phase",
    "test_walk_lake_consumer",
    "test_walk_lake_prefetch",
    "test_walk_lake_evolution",
    "test_walk_lake_hadamard",
    "test_walk_lake_h_evolution",
    "test_walk_lake_mid_evolution",
    "test_walk_lake_parity",
    "test_walk_lake_y_read",
    "test_walk_lake_reader_certificate",
    "test_walk_lake_reader_witness.ReaderWitnesses",
    "test_walk_lake_direct",
    "test_walk_lake_universal.StandaloneTests",
    "test_walk_lake_universal.UniversalTests",
    "test_walk_lake_sequence",
    # Each review includes attacks on plausible weaker alternatives.
    "test_walk_lake_erosion_review",
    "test_walk_lake_launch_review",
    "test_walk_lake_source_certificate",
    "test_walk_lake_feedback_review",
)


def main():
    if not __debug__:
        raise SystemExit("The rectangle certificate needs Python assertions enabled.")
    suite = unittest.TestSuite()
    for name in CHECKS:
        checks = unittest.defaultTestLoader.loadTestsFromName("tests." + name)
        if not checks.countTestCases():
            raise SystemExit(f"Missing proof checks in {name}")
        suite.addTests(checks)
    result = unittest.TextTestRunner().run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    if result.skipped:
        raise SystemExit(
            "Incomplete proof checks. Install requirements-walk.txt and rerun."
        )


if __name__ == "__main__":
    main()
