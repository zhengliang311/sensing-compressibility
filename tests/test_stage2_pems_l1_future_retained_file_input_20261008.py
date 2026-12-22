from __future__ import annotations

import ast
import inspect
import io
import struct
from dataclasses import fields, replace

import numpy as np
import pytest

from scripts.revision import stage2_pems_l1_future_retained_file_input_20261008 as api


def npy(array, *, version=None):
    stream = io.BytesIO()
    if version is None:
        np.save(stream, array, allow_pickle=False)
    else:
        np.lib.format.write_array(stream, array, version=version, allow_pickle=False)
    return stream.getvalue()


def case():
    preprocessing = api.retained.FrozenPreprocessing(
        np.arange(935, dtype=np.int64), np.arange(934, -1, -1, dtype=np.int64),
        np.zeros(935, dtype=np.float64), np.ones(935, dtype=np.float64), np.ones(935, dtype=np.float64),
    )
    files = api.FutureRetainedFiles(
        2, np.array([934, 933], dtype=np.int64), np.array([100, 110], dtype=np.int64),
        "flow", "mask", "ticks",
    )
    bodies = {
        "flow": npy(np.array([[1.0, np.nan], [2.0, 3.0]], dtype=np.float64)),
        "mask": npy(np.array([[True, False], [True, True]], dtype=np.bool_)),
        "ticks": npy(files.expected_timestamps_us),
    }
    return preprocessing, files, bodies


@pytest.fixture
def memory_files(monkeypatch):
    events, transform_calls, bodies = [], [], {}

    class Stream(io.BytesIO):
        def __init__(self, body, name):
            super().__init__(body)
            self.name = name

        def close(self):
            events.append(("close", self.name))
            super().close()

    class Path:
        def __init__(self, name):
            self.name = name

        def open(self, mode):
            assert mode == "rb"
            events.append(("open", self.name))
            if self.name not in bodies:
                raise OSError("retained file unavailable")
            return Stream(bodies[self.name], self.name)

    original_header = api._check_header
    original_load = np.load

    def header(*args):
        original_header(*args)
        events.append(("header", args[1].name))

    def load(stream, **kwargs):
        assert kwargs == {"allow_pickle": False, "max_header_size": 65536}
        events.append(("load", stream.name))
        return original_load(stream, **kwargs)

    def transform(preprocessing, inputs):
        transform_calls.append((preprocessing, inputs))
        prefix, mask = inputs.selected_node_indices.copy(), inputs.selected_observation_mask.copy()
        z = np.zeros(inputs.selected_flow.shape, dtype=np.float64)
        for values in (prefix, mask, z): values.setflags(write=False)
        return api.retained.RetainedModelInput(inputs.k, prefix, z, mask)

    monkeypatch.setattr(api.retained, "assert_compute_context", lambda: "node004")
    monkeypatch.setattr(api, "_runtime", lambda: (np, Path))
    monkeypatch.setattr(api, "_check_header", header)
    monkeypatch.setattr(np, "load", load)
    monkeypatch.setattr(api.retained, "transform_retained_flow", transform)
    return bodies, events, transform_calls


def test_all_three_headers_then_timestamps_then_observations(memory_files):
    store, events, transforms = memory_files
    preprocessing, files, bodies = case()
    store.update(bodies)
    output, timestamps = api.load_future_retained_input(preprocessing, files)
    assert [event for event in events if event[0] in {"header", "load"}] == [
        ("header", "flow"), ("header", "mask"), ("header", "ticks"),
        ("load", "ticks"), ("load", "flow"), ("load", "mask"),
    ]
    assert len(transforms) == 1 and transforms[0][0] is preprocessing
    assert transforms[0][1].k == files.k
    assert np.array_equal(transforms[0][1].selected_node_indices, files.selected_node_indices)
    assert np.isnan(transforms[0][1].selected_flow[0, 1])
    assert not output.selected_observation_mask[0, 1]
    assert np.array_equal(timestamps, files.expected_timestamps_us)
    assert {event[1] for event in events if event[0] == "close"} == {"flow", "mask", "ticks"}


def test_wrong_timestamps_hold_before_loading_measurements(memory_files):
    store, events, transforms = memory_files
    preprocessing, files, bodies = case()
    store.update(bodies)
    store["ticks"] = npy(np.array([100, 120], dtype=np.int64))
    with pytest.raises(api.FutureRetainedFileError, match="sealed expected"):
        api.load_future_retained_input(preprocessing, files)
    assert [event for event in events if event[0] == "load"] == [("load", "ticks")]
    assert transforms == []


def test_frozen_prefix_mismatch_precedes_io(memory_files):
    _, events, transforms = memory_files
    preprocessing, files, _ = case()
    with pytest.raises(api.FutureRetainedFileError, match="frozen ranking"):
        api.load_future_retained_input(preprocessing, replace(files, selected_node_indices=np.array([933, 934], dtype=np.int64)))
    assert events == [] and transforms == []


def test_guard_precedes_runtime_path_and_array_inspection(monkeypatch):
    monkeypatch.setattr(api.retained, "assert_compute_context", lambda: (_ for _ in ()).throw(RuntimeError("outside Slurm")))
    monkeypatch.setattr(api, "_runtime", lambda: pytest.fail("runtime/Path access before guard"))
    with pytest.raises(RuntimeError, match="outside Slurm"):
        api.load_future_retained_input(object(), object())


def test_no_input_mutation_and_readonly_contiguous_time_output(memory_files):
    store, _, _ = memory_files
    preprocessing, files, bodies = case()
    store.update(bodies)
    expected_before, prefix_before = files.expected_timestamps_us.copy(), files.selected_node_indices.copy()
    output, timestamps = api.load_future_retained_input(preprocessing, files)
    assert np.array_equal(files.expected_timestamps_us, expected_before) and files.expected_timestamps_us.flags.writeable
    assert np.array_equal(files.selected_node_indices, prefix_before) and files.selected_node_indices.flags.writeable
    for value in (timestamps, output.selected_node_indices, output.selected_model_input_z, output.selected_observation_mask):
        assert value.flags.c_contiguous and not value.flags.writeable
    assert not np.shares_memory(timestamps, files.expected_timestamps_us)


def test_file_error_propagates_without_payload_or_transform(memory_files):
    store, events, transforms = memory_files
    preprocessing, files, bodies = case()
    store.update(bodies)
    store.pop("mask")
    with pytest.raises(OSError, match="unavailable"):
        api.load_future_retained_input(preprocessing, files)
    assert not any(event[0] == "load" for event in events) and transforms == []
    assert ("close", "flow") in events


def test_standard_npy_version_two(memory_files):
    store, _, transforms = memory_files
    preprocessing, files, _ = case()
    store.update({
        "flow": npy(np.array([[1.0, np.nan], [2.0, 3.0]], dtype=np.float64), version=(2, 0)),
        "mask": npy(np.array([[True, False], [True, True]], dtype=np.bool_), version=(2, 0)),
        "ticks": npy(files.expected_timestamps_us, version=(2, 0)),
    })
    api.load_future_retained_input(preprocessing, files)
    assert len(transforms) == 1


@pytest.mark.parametrize("mutation", [
    "full_node_flow", "flow_dtype", "mask_shape", "mask_dtype", "ticks_shape", "ticks_dtype",
    "fortran_flow", "truncated_flow", "trailing_mask", "oversized_header", "unsupported_version",
])
def test_wrong_file_closure_holds_before_any_np_load(memory_files, mutation):
    store, events, transforms = memory_files
    preprocessing, files, bodies = case()
    store.update(bodies)
    if mutation == "full_node_flow": store["flow"] = npy(np.zeros((2, 935), dtype=np.float64))
    elif mutation == "flow_dtype": store["flow"] = npy(np.zeros((2, 2), dtype=np.float32))
    elif mutation == "mask_shape": store["mask"] = npy(np.ones((2, 935), dtype=np.bool_))
    elif mutation == "mask_dtype": store["mask"] = npy(np.ones((2, 2), dtype=np.int64))
    elif mutation == "ticks_shape": store["ticks"] = npy(np.array([100], dtype=np.int64))
    elif mutation == "ticks_dtype": store["ticks"] = npy(np.array([100, 110], dtype=np.float64))
    elif mutation == "fortran_flow": store["flow"] = npy(np.asfortranarray(np.ones((2, 2), dtype=np.float64)))
    elif mutation == "truncated_flow": store["flow"] = store["flow"][:-1]
    elif mutation == "trailing_mask": store["mask"] += b"x"
    elif mutation == "oversized_header": store["flow"] = b"\x93NUMPY\x02\x00" + struct.pack("<L", 65537)
    else: store["flow"] = b"\x93NUMPY\x03\x00" + struct.pack("<L", 128)
    with pytest.raises(api.FutureRetainedFileError):
        api.load_future_retained_input(preprocessing, files)
    assert not any(event[0] == "load" for event in events) and transforms == []


@pytest.mark.parametrize("mutation", ["prefix_dtype", "expected_dtype", "expected_empty", "selected_k"])
def test_bad_public_expected_coordinates_hold_before_io(memory_files, mutation):
    _, events, transforms = memory_files
    preprocessing, files, _ = case()
    if mutation == "prefix_dtype": files = replace(files, selected_node_indices=files.selected_node_indices.astype(np.int32))
    elif mutation == "expected_dtype": files = replace(files, expected_timestamps_us=files.expected_timestamps_us.astype(np.float64))
    elif mutation == "expected_empty": files = replace(files, expected_timestamps_us=np.array([], dtype=np.int64))
    else: files = replace(files, k=True)
    with pytest.raises(api.FutureRetainedFileError):
        api.load_future_retained_input(preprocessing, files)
    assert events == [] and transforms == []


def test_record_construction_and_module_import_have_no_io_or_numerics():
    sentinel = object()
    files = api.FutureRetainedFiles(2, sentinel, sentinel, sentinel, sentinel, sentinel)
    assert files.flow_path is sentinel
    assert {field.name for field in fields(api.FutureRetainedFiles)} == {
        "k", "selected_node_indices", "expected_timestamps_us", "flow_path", "mask_path", "timestamps_path"
    }
    tree = ast.parse(inspect.getsource(api))
    imports = [ast.unparse(node) for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
    assert not any(token in value for value in imports for token in ("numpy", "pathlib", "materializer", "file_driver", "hashlib"))
