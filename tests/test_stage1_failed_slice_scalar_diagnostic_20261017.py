"""New synthetic scalar diagnostics only; no actual result-array reads."""

import json

import pytest

from scripts.revision.stage1_failed_slice_scalar_diagnostic_20261017 import (
    summarize_slice_scalars,
)


def test_zero_bad_modes_keeps_unchanged_threshold_and_no_acceptance():
    result = summarize_slice_scalars([0.96, 0.961], [1e-7, 1e-9], [2, 3],
                                     [0.95625, 0.9625], 10)
    assert result["offending_mode_count"] == 0
    assert result["worst_offending_modes"] == []
    assert result["offending_modal_energy"]["fraction_of_total"] == 0
    assert result["relative_residual_threshold_unchanged"] == 1e-7
    assert result["scientific_acceptance_or_merge_performed"] is False
    json.dumps(result, allow_nan=False)


def test_clustered_bad_modes_report_observed_gaps_and_descriptive_energy():
    values = [0.96, 0.96000001, 0.961]
    result = summarize_slice_scalars(values, [1e-9, 3e-7, 2e-7], [1, 2, 3],
                                     [0.95625, 0.9625], 20)
    assert result["offending_mode_count"] == 2
    first, second = result["worst_offending_modes"]
    assert first["index_zero_based"] == 1
    assert first["observed_left_gap"] == pytest.approx(1e-8)
    assert first["observed_right_gap"] == pytest.approx(0.00099999)
    assert second["observed_right_gap"] is None
    assert first["abs_residual_per_unit_vector_norm"] == pytest.approx(values[1] * 3e-7)
    energy = result["offending_modal_energy"]
    assert energy["interpretation"] == "DIAGNOSTIC_NOT_ERROR_BOUND"
    assert energy["fraction_of_total"] == 0.25
    assert result["projector_orthogonality_or_modal_error_bound_assessed"] is False


def test_endpoint_crossing_includes_good_mode_and_edge_gap_is_unavailable():
    result = summarize_slice_scalars([0.95625001, 0.9624999], [2e-8, 2e-7],
                                     [1, 2], [0.95625, 0.9625], 10)
    endpoints = result["endpoint_residual_enclosure_diagnostic"]
    assert endpoints["lower"]["first_indices_zero_based"] == [0]
    assert endpoints["upper"]["first_indices_zero_based"] == [1]
    assert result["offending_mode_count"] == 1
    assert result["worst_offending_modes"][0]["observed_right_gap"] is None
    one = summarize_slice_scalars([0.96], [2e-7], [1], [0.95625, 0.9625], 10)
    assert one["worst_offending_modes"][0]["observed_left_gap"] is None
    assert one["worst_offending_modes"][0]["observed_right_gap"] is None


def test_report_is_bounded_with_actual_logged_max_as_synthetic_input():
    # Only the already logged scalar maximum is reused; these are not t4124 arrays.
    actual_logged_max = 3.4260541076948427e-7
    residuals = [2e-7] * 13 + [actual_logged_max]
    result = summarize_slice_scalars([0.96 + index * 1e-5 for index in range(14)],
                                     residuals, [1] * 14, [0.95625, 0.9625], 100)
    assert result["relative_residual_max"] == actual_logged_max
    assert result["offending_mode_count"] == 14
    assert len(result["worst_offending_modes"]) == 10
    assert result["worst_modes_truncated"] is True
    assert result["worst_offending_modes"][0]["index_zero_based"] == 13
    json.dumps(result, allow_nan=False)


def test_adjacent_overlap_uses_good_modes_and_keeps_pair_report_bounded():
    values = [0.96 + index * 1e-9 for index in range(12)] + [0.961]
    result = summarize_slice_scalars(values, [2e-8] * 13, [1] * 13,
                                     [0.95625, 0.9625], 100)
    assert result["offending_mode_count"] == 0
    overlap = result["adjacent_residual_enclosure_overlap"]
    assert overlap["overlap_or_touch_count"] == 11
    assert len(overlap["first_index_pairs_zero_based"]) == 10
    assert overlap["first_index_pairs_zero_based"][0] == [0, 1]
    assert overlap["pairs_truncated"] is True
    assert overlap["interpretation"] == "DESCRIPTIVE_ONLY_NOT_DISTINCT_MODE_CERTIFICATION"


@pytest.mark.parametrize("residuals,expected", [
    ([0.25, 1 / 6], [[0, 1]]),  # Enclosures touch at 1.25.
    ([0.3, 0.2], [[0, 1]]),
    ([0.1, 0.1], []),
])
def test_adjacent_enclosures_touch_overlap_or_remain_disjoint(residuals, expected):
    result = summarize_slice_scalars([1, 1.5], residuals, [1, 1], [0.5, 2], 10)
    overlap = result["adjacent_residual_enclosure_overlap"]
    assert overlap["first_index_pairs_zero_based"] == expected
    assert overlap["overlap_or_touch_count"] == len(expected)


@pytest.mark.parametrize("values,residuals,energy", [
    ([0.96], [], [1]),
    ([0.961, 0.96], [1e-8, 1e-8], [1, 1]),
    ([0.96], [float("nan")], [1]),
    ([0.96], [1e-8], [-1]),
])
def test_invalid_scalar_records_are_not_summarized(values, residuals, energy):
    with pytest.raises(ValueError):
        summarize_slice_scalars(values, residuals, energy, [0.95625, 0.9625], 10)
