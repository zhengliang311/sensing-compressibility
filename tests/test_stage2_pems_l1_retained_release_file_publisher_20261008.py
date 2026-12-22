"""Publisher-only contracts with synthetic arrays and mock in-memory paths."""

import io
import json
from types import SimpleNamespace

import numpy as np
import pytest

from scripts.revision import stage2_pems_l1_retained_release_file_publisher_20261008 as publisher


def samples():
    arrays = publisher.release.RetainedReleaseArrays(
        2, np.array([934, 1], dtype=np.int64), np.array([101, 111], dtype=np.int64),
        np.array([[5.0, np.nan], [0.0, 8.0]], dtype=np.float64),
        np.array([[True, False], [True, True]], dtype=np.bool_),
    )
    for values in (arrays.selected_node_indices, arrays.timestamps_us, arrays.selected_flow, arrays.selected_observation_mask):
        values.setflags(write=False)
    return arrays


@pytest.fixture
def memory(monkeypatch):
    arrays = samples()
    state = SimpleNamespace(events=[], bodies={}, streams={}, mkdir_calls=[], failure=None, calls=[])

    class Stream(io.BytesIO):
        def __init__(self, name):
            super().__init__()
            self.name = name

        def write(self, body):
            if state.failure == ("write", self.name):
                super().write(body[:7])
                raise OSError("synthetic write failure")
            state.events.append(("write", self.name))
            return super().write(body)

        def close(self):
            if not self.closed:
                state.bodies[self.name] = self.getvalue()
                state.events.append(("close", self.name))
            super().close()

    class Path:
        def __init__(self, name):
            self.name = str(name)
            state.events.append(("path", self.name))

        def __truediv__(self, name):
            return Path(f"{self.name}/{name}")

        def mkdir(self, *, parents, exist_ok):
            state.events.append(("mkdir", self.name))
            state.mkdir_calls.append((parents, exist_ok))
            if state.failure == ("mkdir", self.name):
                raise FileExistsError("synthetic existing directory")

        def open(self, mode):
            state.events.append(("open", self.name, mode))
            assert mode == "xb"
            if self.name in state.streams or state.failure == ("open", self.name):
                raise FileExistsError("synthetic existing file")
            stream = Stream(self.name)
            state.streams[self.name] = stream
            return stream

        def stat(self):
            state.events.append(("stat", self.name))
            if state.failure == ("stat", self.name):
                raise OSError("synthetic stat failure")
            assert state.streams[self.name].closed
            return SimpleNamespace(st_size=len(state.bodies[self.name]))

    def extract(coordinates, partition):
        state.events.append(("extract",))
        state.calls.append((coordinates, partition))
        if state.failure == ("extract", None):
            raise publisher.release.RetainedReleaseError("synthetic bad axes")
        return arrays

    monkeypatch.setattr(publisher.retained, "assert_compute_context", lambda: state.events.append(("guard",)) or "node004")
    monkeypatch.setattr(publisher, "_runtime", lambda: state.events.append(("runtime",)) or (np, Path))
    monkeypatch.setattr(publisher.release, "extract_retained_arrays", extract)
    state.arrays = arrays
    return state


def publish():
    coordinates, partition = object(), object()
    return publisher.publish_retained_files(coordinates, partition, "unique"), coordinates, partition


def test_exact_exclusive_members_closed_before_inventory_last(memory):
    inventory, coordinates, partition = publish()
    assert memory.events[:3] == [("guard",), ("runtime",), ("extract",)]
    assert memory.calls == [(coordinates, partition)]
    assert memory.mkdir_calls == [(False, False)]
    opens = [event for event in memory.events if event[0] == "open"]
    names = ["selected_flow.npy", "selected_observation_mask.npy", "timestamps_us.npy", "inventory.json"]
    assert opens == [("open", f"unique/{name}", "xb") for name in names]
    inventory_open = memory.events.index(opens[-1])
    for name in names[:-1]:
        assert memory.events.index(("close", f"unique/{name}")) < inventory_open
        assert memory.events.index(("stat", f"unique/{name}")) < inventory_open
    assert memory.events[-1] == ("close", "unique/inventory.json")
    assert all(stream.closed for stream in memory.streams.values())
    assert json.loads(memory.bodies["unique/inventory.json"]) == inventory


def test_npy_payloads_keep_exact_retained_axes_dtype_values_and_missingness(memory):
    inventory, _, _ = publish()
    expected = (memory.arrays.selected_flow, memory.arrays.selected_observation_mask, memory.arrays.timestamps_us)
    for record, original in zip(inventory["files"], expected, strict=True):
        stream = io.BytesIO(memory.bodies[f"unique/{record['path']}"])
        assert np.lib.format.read_magic(stream) == (1, 0)
        shape, fortran, dtype = np.lib.format.read_array_header_1_0(stream, max_header_size=65536)
        assert list(shape) == record["shape"] == list(original.shape)
        assert fortran is False and dtype.str == record["dtype"] == original.dtype.str
        stream.seek(0)
        restored = np.load(stream, allow_pickle=False, max_header_size=65536)
        np.testing.assert_array_equal(restored, original)
        assert record["bytes"] == len(stream.getvalue())
    assert inventory["k"] == 2 and inventory["selected_node_indices"] == [934, 1]
    assert inventory["time_count"] == 2
    assert inventory["status"] == "RETAINED_INPUT_FILES_PUBLISHED_NOT_REVIEWED"
    assert inventory["inventory_published_last"] is True
    assert not any("accept" in key or "authorized" in key or "sha" in key for key in inventory)


def test_only_three_retained_payloads_pass_to_save(memory, monkeypatch):
    original = np.save
    seen = []

    def save(stream, values, **kwargs):
        assert kwargs == {"allow_pickle": False}
        seen.append((stream.name, values))
        return original(stream, values, **kwargs)

    monkeypatch.setattr(np, "save", save)
    publish()
    assert [values.shape for _, values in seen] == [(2, 2), (2, 2), (2,)]
    assert [values for _, values in seen] == [memory.arrays.selected_flow, memory.arrays.selected_observation_mask, memory.arrays.timestamps_us]


def test_guard_denial_precedes_runtime_extractor_path_and_input_inspection(monkeypatch):
    def denied():
        raise RuntimeError("outside allocation")

    def forbidden(*_):
        raise AssertionError("publisher continued before guard")

    monkeypatch.setattr(publisher.retained, "assert_compute_context", denied)
    monkeypatch.setattr(publisher, "_runtime", forbidden)
    monkeypatch.setattr(publisher.release, "extract_retained_arrays", forbidden)
    with pytest.raises(RuntimeError, match="outside allocation"):
        publisher.publish_retained_files(object(), object(), object())


def test_gpu_node_denied_before_runtime_extractor_or_path(monkeypatch):
    monkeypatch.setattr(publisher.retained, "assert_compute_context", lambda: "node007")
    monkeypatch.setattr(publisher, "_runtime", lambda: pytest.fail("GPU release loaded runtime"))
    monkeypatch.setattr(publisher.release, "extract_retained_arrays", lambda *_: pytest.fail("GPU release extracted"))
    with pytest.raises(publisher.retained.FrozenRetainedInputError, match="CPU node001-node006"):
        publisher.publish_retained_files(object(), object(), object())


@pytest.mark.parametrize("node", [f"node{i:03d}" for i in range(1, 7)])
def test_approved_cpu_nodes_reuse_same_publisher(memory, monkeypatch, node):
    monkeypatch.setattr(publisher.retained, "assert_compute_context", lambda: node)
    inventory, _, _ = publish()
    assert inventory["status"] == "RETAINED_INPUT_FILES_PUBLISHED_NOT_REVIEWED"


@pytest.mark.parametrize("kind,name", [
    ("mkdir", "unique"), ("extract", None),
    ("open", "unique/selected_flow.npy"), ("open", "unique/selected_observation_mask.npy"),
    ("write", "unique/selected_flow.npy"), ("write", "unique/selected_observation_mask.npy"),
    ("write", "unique/timestamps_us.npy"), ("stat", "unique/selected_flow.npy"),
    ("stat", "unique/timestamps_us.npy"),
])
def test_failure_preserves_partial_files_without_inventory_cleanup_or_retry(memory, kind, name):
    memory.failure = (kind, name)
    expected_error = publisher.release.RetainedReleaseError if kind == "extract" else OSError
    with pytest.raises(expected_error):
        publish()
    assert "unique/inventory.json" not in memory.streams
    assert all(stream.closed for stream in memory.streams.values())
    assert len(memory.calls) == 1
    assert len(memory.mkdir_calls) == (0 if kind == "extract" else 1)
    assert len([event for event in memory.events if event[0] == kind and len(event) > 1 and event[1] == name]) <= 1
    if kind == "write":
        assert memory.bodies[name] and len(memory.bodies[name]) == 7
    if name == "unique/selected_observation_mask.npy":
        assert memory.bodies["unique/selected_flow.npy"].startswith(b"\x93NUMPY")
    if kind == "stat":
        assert len(memory.bodies) == 3


def test_existing_directory_not_overwritten(memory):
    memory.bodies["unique/operator_note"] = b"preserve me"
    memory.failure = ("mkdir", "unique")
    with pytest.raises(FileExistsError):
        publish()
    assert memory.bodies == {"unique/operator_note": b"preserve me"}
    assert not memory.streams
