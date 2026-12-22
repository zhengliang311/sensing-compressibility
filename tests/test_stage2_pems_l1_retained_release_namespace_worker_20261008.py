"""Role-specific new release-worker contracts; no namespace or real data."""

import io
import json
from types import SimpleNamespace

import numpy as np
import pytest

from scripts.revision import hpc_compute_guard
from scripts.revision import stage2_pems_l1_retained_release_namespace_worker_20261008 as worker


def npy(values):
    stream = io.BytesIO()
    np.save(stream, values, allow_pickle=False)
    return stream.getvalue()


@pytest.fixture
def memory(monkeypatch):
    nodes = 1000 + 3 * np.arange(935, dtype=np.int64)
    ranking = np.arange(934, -1, -1, dtype=np.int64)
    ticks = np.array([101, 111], dtype=np.int64)
    coordinates = dict(node_ids=nodes.tolist(), complete_ranking=ranking.tolist(), k=2,
                       selected_node_indices=ranking[:2].tolist(), expected_timestamps_us=ticks.tolist())
    raw = np.full((2, 935), np.nan, dtype=np.float64)
    mask = np.zeros((2, 935), dtype=np.bool_)
    raw[:, [934, 933]] = [[5.0, np.nan], [0.0, 8.0]]
    mask[:, [934, 933]] = [[True, False], [True, True]]
    bodies = dict(zip(worker.PARTITION_PATHS, [npy(nodes), npy(ticks), npy(raw), npy(mask)], strict=True))
    state = SimpleNamespace(coordinates=coordinates, bodies=bodies, events=[], streams=[], calls=[], fail_load=None, fail_publish=False)
    original_load, original_header = np.load, worker.npy_input._check_header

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

        def read_bytes(self):
            assert self.name == worker.COORDINATES_PATH
            state.events.append(("coordinates", self.name))
            return json.dumps(state.coordinates).encode()

        def open(self, mode):
            assert mode == "rb" and self.name in worker.PARTITION_PATHS
            state.events.append(("open", self.name))
            stream = Stream(self.name, state.bodies[self.name])
            state.streams.append(stream)
            return stream

    def header(np_module, stream, axis, dtype, label):
        original_header(np_module, stream, axis, dtype, label)
        state.events.append(("header", stream.name))

    def load(stream, **kwargs):
        state.events.append(("load", stream.name))
        assert kwargs == dict(allow_pickle=False, max_header_size=65536)
        if state.fail_load == stream.name:
            raise ValueError("synthetic load failure")
        return original_load(stream, **kwargs)

    def publish(coords, partition, output):
        assert all(stream.closed for stream in state.streams)
        state.events.append(("publish",))
        state.calls.append((coords, partition, output))
        if state.fail_publish:
            raise OSError("synthetic publication failure")
        return {"status": "RETAINED_INPUT_FILES_PUBLISHED_NOT_REVIEWED", "k": 2}

    monkeypatch.setattr(worker, "assert_release_context", lambda: state.events.append(("guard",)) or "node004")
    monkeypatch.setattr(worker, "_runtime", lambda: state.events.append(("runtime",)) or (np, Path))
    monkeypatch.setattr(worker.npy_input, "_check_header", header)
    monkeypatch.setattr(np, "load", load)
    monkeypatch.setattr(worker.publisher, "publish_retained_files", publish)
    return state


def test_fixed_closure_all_headers_then_metadata_then_flow_single_publisher(memory):
    result = worker.run_namespace_release()
    assert memory.events[:3] == [("guard",), ("runtime",), ("coordinates", worker.COORDINATES_PATH)]
    assert [event for event in memory.events if event[0] in {"header", "load"}] == [
        *[("header", value) for value in worker.PARTITION_PATHS],
        *[("load", value) for value in worker.PARTITION_PATHS],
    ]
    assert [event[1] for event in memory.events if event[0] == "open"] == list(worker.PARTITION_PATHS)
    assert len(memory.calls) == 1 and memory.events[-1] == ("publish",)
    coords, partition, output = memory.calls[0]
    assert type(coords) is worker.release.FrozenReleaseCoordinates
    assert type(partition) is worker.release.FullFuturePartition and output == worker.OUTPUT_DIRECTORY
    np.testing.assert_array_equal(coords.selected_node_indices, [934, 933])
    np.testing.assert_array_equal(partition.node_ids, coords.node_ids)
    assert partition.target_flow.shape == partition.observation_mask.shape == (2, 935)
    assert result["status"] == "RETAINED_INPUT_FILES_PUBLISHED_NOT_REVIEWED"


def test_guard_denial_precedes_runtime_coordinates_paths_and_arrays(monkeypatch):
    def denied():
        raise RuntimeError("wrong role")

    monkeypatch.setattr(worker, "assert_release_context", denied)
    monkeypatch.setattr(worker, "_runtime", lambda: pytest.fail("runtime loaded before identity"))
    with pytest.raises(RuntimeError, match="wrong role"):
        worker.run_namespace_release()


def test_default_cli_has_no_action(monkeypatch, capsys):
    monkeypatch.setattr(worker, "run_namespace_release", lambda: pytest.fail("default CLI ran release"))
    assert worker.main([]) == 0 and capsys.readouterr().out == ""


def test_fixed_run_cli_calls_once_and_reports_only_inventory(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(worker, "run_namespace_release", lambda: calls.append(1) or {"status": "RETAINED_INPUT_FILES_PUBLISHED_NOT_REVIEWED"})
    assert worker.main(["--run"]) == 0 and calls == [1]
    assert json.loads(capsys.readouterr().out)["status"] == "RETAINED_INPUT_FILES_PUBLISHED_NOT_REVIEWED"


@pytest.mark.parametrize("fault", ["correct", "platform", "uid", "gid", "groups", "gpu", "hostname"])
def test_exact_linux_uid_gid_groups_and_matching_cpu_context(monkeypatch, fault):
    monkeypatch.setattr(worker.sys, "platform", "win32" if fault == "platform" else "linux")
    monkeypatch.setattr(worker.os, "getuid", lambda: 0 if fault == "uid" else 1004, raising=False)
    monkeypatch.setattr(worker.os, "geteuid", lambda: 1004, raising=False)
    monkeypatch.setattr(worker.os, "getgid", lambda: 0 if fault == "gid" else 1008, raising=False)
    monkeypatch.setattr(worker.os, "getegid", lambda: 1008, raising=False)
    monkeypatch.setattr(worker.os, "getgroups", lambda: [1008] if fault == "groups" else [], raising=False)
    monkeypatch.setattr(hpc_compute_guard, "assert_slurm_compute_context", lambda: "node007" if fault == "gpu" else "node004")
    monkeypatch.setattr(worker.socket, "gethostname", lambda: "node005" if fault == "hostname" else "node004.cluster")
    if fault == "correct":
        assert worker.assert_release_context() == "node004"
    else:
        with pytest.raises(worker.NamespaceRetainedReleaseError):
            worker.assert_release_context()


@pytest.mark.parametrize("fault", ["bool_k", "float_k", "float_nodes", "bool_prefix", "ranking", "prefix_order", "empty_ticks"])
def test_json_coordinate_mistypes_or_invalid_metadata_hold_before_file_open(memory, fault):
    if fault == "bool_k":
        memory.coordinates["k"] = True
    elif fault == "float_k":
        memory.coordinates["k"] = 2.0
    elif fault == "float_nodes":
        memory.coordinates["node_ids"][0] = 1000.5
    elif fault == "bool_prefix":
        memory.coordinates["selected_node_indices"][0] = True
    elif fault == "ranking":
        memory.coordinates["complete_ranking"][-1] = memory.coordinates["complete_ranking"][-2]
    elif fault == "prefix_order":
        memory.coordinates["selected_node_indices"].reverse()
    else:
        memory.coordinates["expected_timestamps_us"] = []
    with pytest.raises(worker.NamespaceRetainedReleaseError):
        worker.run_namespace_release()
    assert not memory.streams and not memory.calls


@pytest.mark.parametrize("index", [0, 1])
def test_loaded_detector_or_time_mismatch_blocks_observation_payloads(memory, index):
    values = np.array(memory.coordinates["node_ids"] if index == 0 else memory.coordinates["expected_timestamps_us"], dtype=np.int64)
    memory.bodies[worker.PARTITION_PATHS[index]] = npy(values[::-1].copy())
    with pytest.raises(worker.NamespaceRetainedReleaseError, match="original detector/time"):
        worker.run_namespace_release()
    assert [event[1] for event in memory.events if event[0] == "load"] == list(worker.PARTITION_PATHS[:2])
    assert not memory.calls and all(stream.closed for stream in memory.streams)


@pytest.mark.parametrize("index", [2, 3])
def test_bad_flow_or_mask_header_blocks_every_payload(memory, index):
    values = np.zeros((2, 2), dtype=np.float64) if index == 2 else np.zeros((2, 935), dtype=np.int64)
    memory.bodies[worker.PARTITION_PATHS[index]] = npy(values)
    with pytest.raises(worker.npy_input.FutureRetainedFileError):
        worker.run_namespace_release()
    assert not [event for event in memory.events if event[0] == "load"]
    assert not memory.calls and all(stream.closed for stream in memory.streams)


@pytest.mark.parametrize("fault", ["load", "publisher"])
def test_failure_propagates_without_retry_or_full_value_scan(memory, monkeypatch, fault):
    monkeypatch.setattr(np, "isfinite", lambda *_: pytest.fail("namespace worker scanned full flow"))
    monkeypatch.setattr(np, "isnan", lambda *_: pytest.fail("namespace worker scanned full flow"))
    if fault == "load":
        memory.fail_load = worker.PARTITION_PATHS[2]
        expected_error = ValueError
    else:
        memory.fail_publish = True
        expected_error = OSError
    with pytest.raises(expected_error):
        worker.run_namespace_release()
    assert len(memory.calls) == (0 if fault == "load" else 1)
    assert len([event for event in memory.events if event == ("load", worker.PARTITION_PATHS[2])]) == 1
    assert all(stream.closed for stream in memory.streams)
