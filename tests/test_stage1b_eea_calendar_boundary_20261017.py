"""New synthetic EEA adapter cases; no real source files or remote requests."""
import io
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import stage1b_eea_calendar_boundary_adapter_20261017 as adapter
import stage1b_epa_calendar_boundary_core_20261017 as core


def row(station, sampling, latitude=1, longitude=2):
    return {"AirQualityStationEoICode": station, "SamplingPoint": sampling,
            "Latitude": str(latitude), "Longitude": str(longitude),
            "UnitOfAirpollutionLevel": "ug/m3", "observationFrequency": "hour",
            "series_status": "cached", "series_path": str(adapter.SERIES_RELATIVE / (sampling + ".npz")),
            "series_completeness": "0", "series_valid_hours": "0"}


def npy(values):
    stream = io.BytesIO()
    np.save(stream, values, allow_pickle=False)
    return stream.getvalue()


class TrainingOnlyStream(io.BytesIO):
    def __init__(self, body, allowed):
        super().__init__(body)
        self.allowed = allowed

    def read(self, size=-1):
        if size < 0 or self.tell() + size > self.allowed:
            raise AssertionError("attempted to read/decode a validation or future byte")
        return super().read(size)


def test_fixed_npy_reader_stops_exactly_at_training_boundary():
    values = np.arange(adapter.SOURCE_ROWS, dtype="<f4")
    values[adapter.TRAINING_ROWS:] = np.inf
    body = npy(values)
    header_size = int.from_bytes(body[8:10], "little")
    allowed = 10 + header_size + adapter.TRAINING_ROWS * 4
    stream = TrainingOnlyStream(body, allowed)
    decoded = adapter.decode_training_prefix(stream)
    np.testing.assert_array_equal(decoded, values[:adapter.TRAINING_ROWS])
    assert stream.tell() == allowed


def test_member_reader_opens_only_values_not_whole_window_scalars():
    body = npy(np.ones(adapter.SOURCE_ROWS, dtype="<f4"))

    class Archive:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def open(self, name):
            assert name == "values.npy"
            return io.BytesIO(body)

    with patch.object(adapter.zipfile, "ZipFile", return_value=Archive()):
        assert adapter.read_training_prefix(Path("synthetic.npz")).shape == (35064,)


@pytest.mark.parametrize("values", [np.ones(adapter.SOURCE_ROWS - 1, dtype="<f4"),
                                    np.ones(adapter.SOURCE_ROWS, dtype="<f8")])
def test_different_observed_source_shape_or_dtype_is_not_silently_used(values):
    with pytest.raises(ValueError, match="61368-hour"):
        adapter.decode_training_prefix(io.BytesIO(npy(values)))


def test_sampling_dedup_and_simultaneously_available_station_mean():
    a, b, c = row("DE_A", "s_a"), row("DE_A", "s_b"), row("DE_B", "s_c", 3, 4)
    groups, duplicates = adapter.group_sampling_rows([c, a, dict(a), b])
    sampling_values = {"s_a": np.full(35064, 2.0), "s_b": np.full(35064, 6.0),
                       "s_c": np.full(35064, 9.0)}
    sampling_values["s_a"][:3] = [np.nan, 2.0, np.nan]
    sampling_values["s_b"][:3] = [6.0, np.nan, np.nan]
    with patch.object(adapter, "read_training_prefix",
                      side_effect=lambda path: sampling_values[path.stem]):
        values, ids, coordinates = adapter.station_training_means(groups, Path("synthetic"))
    assert duplicates == 1
    assert ids.tolist() == ["DE_A", "DE_B"]
    np.testing.assert_array_equal(coordinates, [[1, 2], [3, 4]])
    np.testing.assert_array_equal(values[:4, 0], [6, 2, np.nan, 4])
    # The duplicate s_a must not turn the fully observed mean into 10/3.
    assert values[4, 0] == 4


@pytest.mark.parametrize("field,value", [("Longitude", "9"),
                                          ("UnitOfAirpollutionLevel", "mg/m3")])
def test_station_metadata_conflict_stops_before_values(field, value):
    a, b = row("DE_A", "s_a"), row("DE_A", "s_b")
    b[field] = value
    with pytest.raises(ValueError):
        adapter.group_sampling_rows([a, b])


def test_eea_adapter_produces_four_views_using_unchanged_core_and_training_only_fit():
    groups, _ = adapter.group_sampling_rows([row("DE_A", "s_a"), row("DE_B", "s_b", 3, 4)])
    original = np.arange(35064, dtype=np.float64)
    with patch.object(adapter, "read_training_prefix", side_effect=lambda path: original + (path.stem == "s_b")):
        values, ids, coordinates = adapter.station_training_means(groups, Path("synthetic"))
    dates = np.arange(np.datetime64(core.START), np.datetime64(core.TRAIN_STOP), np.timedelta64(1, "h"))
    views = core.prepare_training_views(values, dates, ids, coordinates)
    assert core.SCHEMA == "stage1b_epa_california_calendar_boundary_20261017_r1"
    assert adapter.SCHEMA == "stage1b_eea_germany_calendar_boundary_20261017_r1"
    assert [view.summary["train_rows"] for view in views.values()] == [35064, 8760, 17520, 26304]
    np.testing.assert_array_equal(views["full_training"].arrays["coordinates_lat_lon.npy"], [[1, 2], [3, 4]])
    assert views[core.FOLDS[0][0]].arrays["train_center_pm25.npy"][0] == 4379.5
    assert adapter.SOURCE_FILTER["precise_original_validity_and_value_filter_arguments_observed"] is False
