"""New privileged file-worker contracts using synthetic NPY bytes only."""

import io
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from scripts.revision import stage2_pems_l1_retained_release_file_worker_20261008 as worker


def npy(values):
    stream = io.BytesIO()
    np.save(stream, values, allow_pickle=False)
    return stream.getvalue()


def case():
    nodes = 1000 + 3 * np.arange(935, dtype=np.int64)
    ranking = np.arange(934, -1, -1, dtype=np.int64)
    ticks = np.array([101, 111], dtype=np.int64)
    coordinates = worker.release.FrozenReleaseCoordinates(nodes, ranking, 2, ranking[:2].copy(), ticks)
    files = worker.FuturePartitionFiles("detector_ids.npy", "future_timestamps_us.npy", "future_target_flow.npy", "future_observation_mask.npy")
    raw = np.full((2, 935), np.nan, dtype=np.float64)
    mask = np.zeros((2, 935), dtype=np.bool_)
    raw[:, [934, 933]] = [[5.0, np.nan], [0.0, 8.0]]
    mask[:, [934, 933]] = [[True, False], [True, True]]
    bodies = {
        files.detector_ids_path: npy(nodes), files.timestamps_path: npy(ticks),
        files.flow_path: npy(raw), files.mask_path: npy(mask),
    }
    return coordinates, files, bodies


@pytest.fixture
def memory(monkeypatch):
    coordinates, files, bodies = case()
    state = SimpleNamespace(coordinates=coordinates, files=files, bodies=bodies, events=[], streams=[], calls=[], fail_load=None, fail_publish=False)
    original_load = np.load
    original_header = worker.npy_input._check_header

    class Stream(io.BytesIO):
        def __init__(self, name, body):
            super().__init__(body)
            self.name = name

        def close(self):
            if not self.closed:
                state.events.append(("close", self.name))
            super().close()

    class Path:
        def __init__(self, name):
            self.name = name

        def open(self, mode):
            assert mode == "rb"
            state.events.append(("open", self.name))
            stream = Stream(self.name, state.bodies[self.name])
            state.streams.append(stream)
            return stream

    def header(np_module, stream, axis, dtype, label):
        original_header(np_module, stream, axis, dtype, label)
        state.events.append(("header", stream.name))

    def load(stream, **kwargs):
        state.events.append(("load", stream.name))
        assert kwargs == {"allow_pickle": False, "max_header_size": 65536}
        if state.fail_load == stream.name:
            raise ValueError("synthetic payload failure")
        return original_load(stream, **kwargs)

    def publish(coords, partition, output):
        assert all(stream.closed for stream in state.streams)
        state.events.append(("publish",))
        state.calls.append((coords, partition, output))
        if state.fail_publish:
            raise OSError("synthetic publisher failure")
        return {"status": "RETAINED_INPUT_FILES_PUBLISHED_NOT_REVIEWED", "k": 2}

    monkeypatch.setattr(worker, "_assert_release_context", lambda: state.events.append(("root_guard",)) or "node004")
    monkeypatch.setattr(worker, "_runtime", lambda: state.events.append(("runtime",)) or (np, Path))
    monkeypatch.setattr(worker.npy_input, "_check_header", header)
    monkeypatch.setattr(np, "load", load)
    monkeypatch.setattr(worker.publisher, "publish_retained_files", publish)
    return state


def run(state):
    return worker.publish_retained_partition_files(state.coordinates, state.files, "explicit-new-output")


def test_all_headers_then_metadata_then_observations_then_single_unchanged_handoff(memory):
    result = run(memory)
    assert memory.events[:2] == [("root_guard",), ("runtime",)]
    paths = [memory.files.detector_ids_path, memory.files.timestamps_path, memory.files.flow_path, memory.files.mask_path]
    assert [event for event in memory.events if event[0] in {"header", "load"}] == [
        *[("header", path) for path in paths], *[("load", path) for path in paths],
    ]
    assert [event[1] for event in memory.events if event[0] == "open"] == paths
    assert memory.events[-1] == ("publish",)
    assert len(memory.calls) == 1
    coords, partition, output = memory.calls[0]
    assert coords is memory.coordinates and output == "explicit-new-output"
    assert type(partition) is worker.release.FullFuturePartition
    np.testing.assert_array_equal(partition.node_ids, memory.coordinates.node_ids)
    np.testing.assert_array_equal(partition.timestamps_us, memory.coordinates.expected_timestamps_us)
    assert partition.target_flow.shape == partition.observation_mask.shape == (2, 935)
    assert partition.target_flow.dtype == np.dtype(np.float64)
    assert partition.observation_mask.dtype == np.dtype(np.bool_)
    assert result == {"status": "RETAINED_INPUT_FILES_PUBLISHED_NOT_REVIEWED", "k": 2}


def test_root_guard_denial_precedes_runtime_path_or_input_inspection(monkeypatch):
    def denied():
        raise RuntimeError("no allocation-local root")

    monkeypatch.setattr(worker, "_assert_release_context", denied)
    monkeypatch.setattr(worker, "_runtime", lambda: pytest.fail("runtime loaded before root guard"))
    with pytest.raises(RuntimeError, match="allocation-local root"):
        worker.publish_retained_partition_files(object(), object(), object())


@pytest.mark.parametrize("fault", ["detector_order", "time_values"])
def test_loaded_metadata_mismatch_holds_before_observation_payloads(memory, fault):
    if fault == "detector_order":
        memory.bodies[memory.files.detector_ids_path] = npy(memory.coordinates.node_ids[::-1].copy())
    else:
        memory.bodies[memory.files.timestamps_path] = npy(memory.coordinates.expected_timestamps_us + 1)
    with pytest.raises(worker.RetainedReleaseFileError, match="original detector/time"):
        run(memory)
    assert [event[1] for event in memory.events if event[0] == "load"] == [memory.files.detector_ids_path, memory.files.timestamps_path]
    assert not memory.calls and all(stream.closed for stream in memory.streams)


@pytest.mark.parametrize("fault", ["duplicate_nodes", "ranking_not_permutation", "prefix_order", "k_bool", "ticks_dtype", "empty_ticks", "unordered_ticks"])
def test_wrong_frozen_metadata_holds_before_any_file_open(memory, fault):
    coords = memory.coordinates
    if fault == "duplicate_nodes":
        nodes = coords.node_ids.copy()
        nodes[1] = nodes[0]
        coords = replace(coords, node_ids=nodes)
    elif fault == "ranking_not_permutation":
        ranking = coords.complete_ranking.copy()
        ranking[-1] = ranking[-2]
        coords = replace(coords, complete_ranking=ranking)
    elif fault == "prefix_order":
        coords = replace(coords, selected_node_indices=coords.selected_node_indices[::-1].copy())
    elif fault == "k_bool":
        coords = replace(coords, k=True)
    elif fault == "ticks_dtype":
        coords = replace(coords, expected_timestamps_us=coords.expected_timestamps_us.astype(np.float64))
    elif fault == "empty_ticks":
        coords = replace(coords, expected_timestamps_us=np.empty(0, dtype=np.int64))
    else:
        coords = replace(coords, expected_timestamps_us=coords.expected_timestamps_us[::-1].copy())
    memory.coordinates = coords
    with pytest.raises(worker.RetainedReleaseFileError):
        run(memory)
    assert memory.events == [("root_guard",), ("runtime",)]
    assert not memory.calls


@pytest.mark.parametrize("fault", ["detector_header", "ticks_header", "flow_header", "mask_header", "flow_truncated", "mask_fortran"])
def test_wrong_original_file_header_holds_before_any_payload(memory, fault):
    if fault == "detector_header":
        memory.bodies[memory.files.detector_ids_path] = npy(memory.coordinates.node_ids.astype(np.int32))
    elif fault == "ticks_header":
        memory.bodies[memory.files.timestamps_path] = npy(np.array([101], dtype=np.int64))
    elif fault == "flow_header":
        memory.bodies[memory.files.flow_path] = npy(np.zeros((2, 2), dtype=np.float64))
    elif fault == "mask_header":
        memory.bodies[memory.files.mask_path] = npy(np.zeros((2, 935), dtype=np.int64))
    elif fault == "flow_truncated":
        memory.bodies[memory.files.flow_path] = memory.bodies[memory.files.flow_path][:-1]
    else:
        memory.bodies[memory.files.mask_path] = npy(np.asfortranarray(np.zeros((2, 935), dtype=np.bool_)))
    with pytest.raises(worker.npy_input.FutureRetainedFileError):
        run(memory)
    assert not [event for event in memory.events if event[0] == "load"]
    assert not memory.calls and all(stream.closed for stream in memory.streams)


@pytest.mark.parametrize("payload", ["future_timestamps_us.npy", "future_target_flow.npy", "future_observation_mask.npy"])
def test_payload_failure_propagates_without_publisher_or_retry(memory, payload):
    memory.fail_load = payload
    with pytest.raises(ValueError, match="synthetic payload failure"):
        run(memory)
    assert len([event for event in memory.events if event == ("load", payload)]) == 1
    assert not memory.calls and all(stream.closed for stream in memory.streams)


def test_publisher_failure_propagates_after_closed_inputs_without_retry(memory):
    memory.fail_publish = True
    with pytest.raises(OSError, match="synthetic publisher failure"):
        run(memory)
    assert len(memory.calls) == 1 and all(stream.closed for stream in memory.streams)


def test_no_full_value_checks_copies_or_unrelated_file_access(memory, monkeypatch):
    def forbidden(*_args, **_kwargs):
        pytest.fail("file worker inspected full observation values")

    monkeypatch.setattr(np, "isfinite", forbidden)
    monkeypatch.setattr(np, "isnan", forbidden)
    run(memory)
    assert len(memory.streams) == 4
    assert not any(any(part in str(event) for part in ("percent_observed", "model_input_z", "checkpoint", "audit")) for event in memory.events)


def test_file_record_construction_is_reference_only():
    value = object()
    files = worker.FuturePartitionFiles(value, value, value, value)
    assert files.detector_ids_path is value and files.mask_path is value
