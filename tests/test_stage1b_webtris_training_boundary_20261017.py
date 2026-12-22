"""First controlled WebTRIS inputs only; no real report or metadata payloads."""
import ast
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import stage1b_webtris_training_boundary_adapter_20261017 as adapter


def row(date, interval, volume, site="a"):
    return {"site_id": site, "Report Date": date, "Time Interval": str(interval), "Total Volume": volume}


def metadata():
    return {"node_ids.npy": np.asarray(["a", "b"]), "coordinates_lat_lon.npy": np.asarray([[1, 2], [3, 4]]),
            "route.npy": np.asarray(["M25", "M25"]), "direction.npy": np.asarray(["CW", "ACW"]),
            "chain_pos.npy": np.asarray([1., 2.])}


class ForbiddenVolume(dict):
    def __getitem__(self, key):
        if key == "Total Volume":
            raise AssertionError("a non-training volume cell was accessed")
        return super().__getitem__(key)


def test_stream_parser_keeps_raw_counts_sums_duplicates_and_never_accesses_nontraining_volume():
    rows = [row("2024-01-01T00:00:00", 0, "10"),
            ForbiddenVolume(row("2024-02-12T00:00:00", 0, "forbidden")),
            row("2024-01-01T00:00:00", 0, "20"), row("2024-01-01T00:00:00", 1, ""),
            ForbiddenVolume(row("2024-03-04T00:00:00", 0, "forbidden"))]
    values, facts = adapter.parse_training_rows(iter(rows), "a")
    assert values.shape == (4032,) and values[0] == 30 and np.isnan(values[1])
    assert facts["duplicate_observed_training_records_summed"] == 1
    assert facts["nontraining_date_rows_ignored"] == 2


def test_wrong_source_physical_site_cannot_be_joined_into_another_column():
    with pytest.raises(ValueError, match="physical source site_id"):
        adapter.parse_training_rows([row("2024-01-01", 0, "3", "other")], "a")


def test_negative_training_count_is_held_not_clipped_or_counted_as_missing():
    with pytest.raises(ValueError, match="source interpretation required"):
        adapter.parse_training_rows([row("2024-01-01", 0, "-1")], "a")


def test_original_static_m25_filter_and_physical_coordinate_alignment():
    rows = [dict(site_id="b", status="Active", route="M25", latitude="3", longitude="4", direction="CW", chain_pos="2"),
            dict(site_id="a", status="active", route="M25", latitude="1", longitude="2", direction="CW", chain_pos="1"),
            dict(site_id="other", status="active", route="M1", latitude="5", longitude="6", direction="CW", chain_pos="0")]
    selected = adapter.metadata_candidates(rows)
    assert [item["site_id"] for item in selected] == ["a", "b"]
    assert [(item["latitude"], item["longitude"]) for item in selected] == [(1, 2), (3, 4)]


def test_exact_70_percent_qualification_uses_fitting_block_not_later_values():
    dates = np.arange(np.datetime64("2024-01-01T00:00"), np.datetime64("2024-01-01T05:00"), np.timedelta64(15, "m"))
    values = np.tile(np.arange(20, dtype=float)[:, None], (1, 2))
    values[:3, 0] = np.nan  # 7/10 observed qualifies, no copied EPA gap rule.
    before = adapter.prepare_view(values, dates, metadata(), train_stop=10, held_stop=20, name="synthetic")
    values[10:] = 100000
    changed = adapter.prepare_view(values, dates, metadata(), train_stop=10, held_stop=20, name="synthetic")
    assert before.summary["retained_stations"] == 2 and before.summary["maximum_gap_eligibility_rule"] is None
    np.testing.assert_array_equal(before.arrays["train_center_log1p_volume.npy"], changed.arrays["train_center_log1p_volume.npy"])
    np.testing.assert_array_equal(before.arrays["train_model_input_centered_log1p.npy"], changed.arrays["train_model_input_centered_log1p.npy"])


def test_log_center_and_held_fill_are_causal_without_hourly_unit_conversion():
    values = np.asarray([[0, 3], [3, 3], [3, 3], [3, 3], [np.nan, np.nan], [15, 3]], dtype=float)
    dates = np.arange(np.datetime64("2024-01-01T00:00"), np.datetime64("2024-01-01T01:30"), np.timedelta64(15, "m"))
    view = adapter.prepare_view(values, dates, metadata(), train_stop=4, held_stop=6, name="synthetic")
    assert view.arrays["train_volume.npy"][1, 0] == 3
    center = view.arrays["train_center_log1p_volume.npy"][0]
    assert center == pytest.approx(np.log(4) * 3 / 4)
    assert view.arrays["held_training_model_input_centered_log1p.npy"][0, 0] == pytest.approx(np.log(4) - center)
    assert view.arrays["held_training_model_input_centered_log1p.npy"][1, 0] == pytest.approx(np.log(16) - center)


def test_frozen_six_three_three_calendar_and_only_two_training_internal_folds():
    roles = adapter.calendar_roles()
    assert [item["count"] for item in roles.values()] == [4032, 2016, 2016]
    views = adapter.prepare_training_views(np.ones((4032, 2)), metadata())
    assert list(views) == ["full_training", "train2w_hold2w", "train4w_hold2w"]
    assert [view.summary["train_rows"] for view in views.values()] == [4032, 1344, 2688]
    assert [views[name].summary["held_rows"] for name, _, _ in adapter.FOLDS] == [1344, 1344]


def test_new_worker_parses_without_running_or_reading_any_source_payload():
    path = Path(__file__).resolve().parents[1] / "scripts/revision/run_stage1b_webtris_training_boundary_20261017.py"
    ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 10))
