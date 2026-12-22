"""New file-entry mapping contracts only; no actual model or future files."""

import io
import json
from types import SimpleNamespace

import numpy as np
import pytest

from scripts.revision import stage2_pems_l1_lmmse_retained_namespace_worker_20261008 as worker
from scripts.revision import stage2_pems_l1_frozen_retained_input_20261008 as retained
from scripts.revision import stage2_pems_l1_future_retained_file_input_20261008 as file_input
from scripts.revision import stage2_sample_lmmse_fitted_state_20261008 as fitted_state
from scripts.revision import stage2_pems_l1_frozen_lmmse_20261008 as lmmse


def npy(values):
    stream = io.BytesIO()
    np.save(stream, values, allow_pickle=False)
    return stream.getvalue()


class Stream(io.BytesIO):
    def __init__(self, fs, path, body, writing=False):
        super().__init__(body)
        self.fs, self.path, self.writing = fs, path, writing

    def close(self):
        if not self.closed:
            if self.writing:
                self.fs.data[self.path] = self.getvalue()
            self.fs.events.append(("close", self.path))
        super().close()

    def write(self, body):
        if self.fs.fail_write == self.path:
            raise OSError("new output write failed")
        return super().write(body)


class Path:
    def __init__(self, fs, path):
        self.fs, self.path = fs, str(path)

    def __truediv__(self, name):
        return Path(self.fs, self.path + "/" + name)

    def read_bytes(self):
        self.fs.events.append(("read", self.path))
        return self.fs.data[self.path]

    def open(self, mode):
        self.fs.events.append(("open", self.path, mode))
        if mode == "rb":
            stream = Stream(self.fs, self.path, self.fs.data[self.path])
            self.fs.read_streams.append(stream)
            return stream
        assert mode == "xb"
        if self.path in self.fs.data:
            raise FileExistsError(self.path)
        self.fs.data[self.path] = b""
        return Stream(self.fs, self.path, b"", True)

    def mkdir(self, *, parents, exist_ok):
        self.fs.events.append(("mkdir", self.path, parents, exist_ok))
        assert parents is exist_ok is False
        if self.path in self.fs.dirs:
            raise FileExistsError(self.path)
        self.fs.dirs.add(self.path)

    def stat(self):
        self.fs.events.append(("stat", self.path))
        if self.fs.fail_stat == self.path:
            raise OSError("new output stat failed")
        return SimpleNamespace(st_size=len(self.fs.data[self.path]))


@pytest.fixture
def case(monkeypatch):
    events = []
    raw = {"node_ids": list(range(1000, 1935)), "complete_ranking": list(range(934, -1, -1)),
           "k": 2, "selected_node_indices": [934, 933], "expected_timestamps_us": [10, 20]}
    stats = [np.full(935, value, dtype=np.float64) for value in (.5, 1., 2.)]
    fs = SimpleNamespace(events=events, dirs=set(), fail_write=None, fail_stat=None, read_streams=[], data={
        worker.COORDINATES_PATH: json.dumps(raw).encode(),
        **{path: npy(values) for path, values in zip(worker.TRAINING_PATHS, stats)},
        worker.FIT_PATHS[0]: b"existing-fit-metadata", worker.FIT_PATHS[1]: b"existing-fit-payload",
    })
    fit = SimpleNamespace(mean_z=np.zeros(935, dtype=np.float64))
    input_record = retained.RetainedModelInput(2, np.array([934, 933], dtype=np.int64),
                                              np.zeros((2, 2)), np.ones((2, 2), dtype=bool))
    ticks = np.array([10, 20], dtype=np.int64)
    prediction = np.full((2, 935), -.5, dtype=np.float64)
    diagnostics = {"retained_truth_substitution_performed": False, "maximum_normalized_backward_error": 0.}
    calls = SimpleNamespace(headers=[], restored=[], loaded=[], predicted=[], fail_header=False,
                            fail_load=False, fail_restore=False, fail_retained=False, fail_predict=False)

    def check_header(module, stream, shape, dtype, label):
        events.append(("header", stream.path))
        calls.headers.append((stream.path, shape, dtype, label))
        if calls.fail_header:
            raise ValueError("header hold")

    def load(stream, **kwargs):
        events.append(("load", stream.path))
        assert kwargs == {"allow_pickle": False, "max_header_size": 65536}
        if calls.fail_load:
            raise ValueError("payload hold")
        return np.load(stream, **kwargs)

    def restore(state):
        events.append(("restore",))
        calls.restored.append(state)
        if calls.fail_restore:
            raise ValueError("missing or invalid accepted fit")
        return fit

    def load_retained(preprocessing, files):
        events.append(("retained",))
        assert all(stream.closed for stream in fs.read_streams)
        calls.loaded.append((preprocessing, files))
        if calls.fail_retained:
            raise ValueError("retained closure hold")
        return input_record, ticks

    def predict(context, passed_fit, inputs):
        events.append(("predict",))
        calls.predicted.append((context, passed_fit, inputs))
        if calls.fail_predict:
            raise ValueError("original numerical gate")
        return prediction, diagnostics

    numpy_proxy = SimpleNamespace(array=np.array, int64=np.int64, unique=np.unique, sort=np.sort,
                                  arange=np.arange, array_equal=np.array_equal, all=np.all, isfinite=np.isfinite, load=load, save=np.save)
    input_proxy = SimpleNamespace(_check_header=check_header, MAX_HEADER_BYTES=65536,
                                 FutureRetainedFiles=file_input.FutureRetainedFiles, load_future_retained_input=load_retained)
    state_proxy = SimpleNamespace(FittedStateBytes=fitted_state.FittedStateBytes, restore_fitted_state=restore)
    lmmse_proxy = SimpleNamespace(FrozenLmmseContext=lmmse.FrozenLmmseContext, predict_frozen_lmmse=predict)
    monkeypatch.setattr(worker, "assert_decoder_context", lambda: events.append(("guard",)) or "node004")
    monkeypatch.setattr(worker, "_runtime", lambda: events.append(("runtime",)) or (
        numpy_proxy, lambda path: Path(fs, path), retained, input_proxy, state_proxy, lmmse_proxy))
    return SimpleNamespace(fs=fs, raw=raw, stats=stats, fit=fit, inputs=input_record, ticks=ticks,
                           prediction=prediction, diagnostics=diagnostics, calls=calls)


def test_single_original_handoff_and_fixed_file_scope(case):
    inventory = worker.run_namespace_lmmse()
    assert case.fs.events[:2] == [("guard",), ("runtime",)]
    assert len(case.calls.restored) == len(case.calls.loaded) == len(case.calls.predicted) == 1
    state = case.calls.restored[0]
    assert state.metadata_bytes == b"existing-fit-metadata" and state.array_payload_bytes == b"existing-fit-payload"
    prep, files = case.calls.loaded[0]
    assert tuple((files.flow_path, files.mask_path, files.timestamps_path)) == worker.RETAINED_PATHS
    assert np.array_equal(prep.train_impute_log1p, case.stats[0])
    context, fit, inputs = case.calls.predicted[0]
    assert fit is case.fit and inputs is case.inputs and context.inverse_transform == "expm1"
    assert np.array_equal(context.training_center_transformed, case.stats[1])
    assert np.array_equal(context.training_scale_transformed, case.stats[2])
    assert inventory["diagnostics"] is case.diagnostics and inventory["status"] == "PREDICTIONS_PUBLISHED_NOT_REVIEWED"
    assert inventory["selected_node_indices"] == [934, 933]
    assert inventory["model_run_coordinate"] == 0
    opened = [event[1] for event in case.fs.events if event[0] in {"read", "open"}]
    assert not any("future_target" in path or "checkpoint" in path or "model_input_z" in path for path in opened)


def test_training_headers_before_payload_and_fit_before_retained(case):
    worker.run_namespace_lmmse()
    phases = [event[0] for event in case.fs.events]
    assert max(i for i, phase in enumerate(phases) if phase == "header") < phases.index("load")
    assert phases.index("restore") < phases.index("retained") < phases.index("predict")
    assert [(shape, dtype) for _, shape, dtype, _ in case.calls.headers] == [((935,), "<f8")] * 3


def test_original_output_no_clipping_and_inventory_last(case):
    inventory = worker.run_namespace_lmmse()
    writes = [event for event in case.fs.events if event[0] == "open" and event[2] == "xb"]
    assert [event[1].rsplit("/", 1)[1] for event in writes] == ["prediction_original.npy", "timestamps_us.npy", "inventory.json"]
    for record, expected in zip(inventory["files"], (case.prediction, case.ticks)):
        body = case.fs.data[worker.OUTPUT_DIRECTORY + "/" + record["path"]]
        assert np.array_equal(np.load(io.BytesIO(body), allow_pickle=False), expected)
        assert record["bytes"] == len(body) and record["shape"] == list(expected.shape)
    before_inventory = case.fs.events[:case.fs.events.index(writes[-1])]
    assert sum(event[0] == "close" and event[1].startswith(worker.OUTPUT_DIRECTORY) for event in before_inventory) == 2
    assert json.loads(case.fs.data[worker.OUTPUT_DIRECTORY + "/inventory.json"])["diagnostics"] == case.diagnostics


def test_guard_denied_before_runtime_or_io(case, monkeypatch):
    def deny():
        raise worker.LmmseNamespaceError("identity hold")
    monkeypatch.setattr(worker, "assert_decoder_context", deny)
    with pytest.raises(worker.LmmseNamespaceError):
        worker.run_namespace_lmmse()
    assert case.fs.events == []


@pytest.mark.parametrize("change", ["field", "k_bool", "k_float", "node_bool", "node_duplicate", "ranking", "prefix", "empty_ticks", "ticks_float", "ticks_order"])
def test_frozen_json_mismatch_before_training_reads(case, change):
    raw = case.raw
    if change == "field": raw["future_truth"] = []
    elif change == "k_bool": raw["k"] = True
    elif change == "k_float": raw["k"] = 2.5
    elif change == "node_bool": raw["node_ids"][0] = True
    elif change == "node_duplicate": raw["node_ids"][0] = raw["node_ids"][1]
    elif change == "ranking": raw["complete_ranking"][0] = 0
    elif change == "prefix": raw["selected_node_indices"] = [0, 1]
    elif change == "empty_ticks": raw["expected_timestamps_us"] = []
    elif change == "ticks_float": raw["expected_timestamps_us"][0] = 10.5
    else: raw["expected_timestamps_us"] = [20, 10]
    case.fs.data[worker.COORDINATES_PATH] = json.dumps(raw).encode()
    with pytest.raises(worker.LmmseNamespaceError): worker.run_namespace_lmmse()
    assert not case.calls.headers and not case.calls.restored and not case.calls.loaded


@pytest.mark.parametrize("failure", ["fail_header", "fail_load", "fail_restore", "fail_retained", "fail_predict"])
def test_existing_component_hold_propagates_without_publication_or_retry(case, failure):
    setattr(case.calls, failure, True)
    with pytest.raises(ValueError): worker.run_namespace_lmmse()
    assert not case.fs.dirs
    assert len(case.calls.restored) <= 1 and len(case.calls.loaded) <= 1 and len(case.calls.predicted) <= 1
    if failure == "fail_restore": assert not case.calls.loaded


@pytest.mark.parametrize("change", ["nonfinite", "zero_scale", "fit_axis"])
def test_static_asset_mismatch_before_retained_measurements(case, change):
    if change == "fit_axis": case.fit.mean_z = np.zeros(934, dtype=np.float64)
    else:
        index = 0 if change == "nonfinite" else 2
        values = case.stats[index].copy()
        values[0] = np.inf if change == "nonfinite" else 0.
        case.fs.data[worker.TRAINING_PATHS[index]] = npy(values)
    with pytest.raises(worker.LmmseNamespaceError): worker.run_namespace_lmmse()
    assert not case.calls.loaded and not case.calls.predicted and not case.fs.dirs


@pytest.mark.parametrize("failure", ["preexisting", "write", "stat"])
def test_partial_output_preserved_without_inventory_or_retry(case, failure):
    first = worker.OUTPUT_DIRECTORY + "/prediction_original.npy"
    if failure == "preexisting": case.fs.dirs.add(worker.OUTPUT_DIRECTORY)
    elif failure == "write": case.fs.fail_write = first
    else: case.fs.fail_stat = first
    with pytest.raises(OSError): worker.run_namespace_lmmse()
    assert worker.OUTPUT_DIRECTORY in case.fs.dirs
    assert worker.OUTPUT_DIRECTORY + "/inventory.json" not in case.fs.data
    if failure != "preexisting": assert first in case.fs.data
    assert len(case.calls.predicted) == 1


@pytest.mark.parametrize("change", ["valid", "platform", "uid", "euid", "gid", "egid", "groups", "node", "host"])
def test_exact_namespace_identity_and_cpu_node(monkeypatch, change):
    from scripts.revision import hpc_compute_guard
    values = {"uid": 1004, "euid": 1004, "gid": 1008, "egid": 1008, "groups": []}
    if change in values: values[change] = [1008] if change == "groups" else 0
    monkeypatch.setattr(worker, "os", SimpleNamespace(**{f"get{key}": (lambda value=value: value) for key, value in values.items()}))
    monkeypatch.setattr(worker, "sys", SimpleNamespace(platform="win32" if change == "platform" else "linux"))
    monkeypatch.setattr(hpc_compute_guard, "assert_slurm_compute_context", lambda: "node007" if change == "node" else "node004")
    monkeypatch.setattr(worker.socket, "gethostname", lambda: "node005" if change == "host" else "node004.cluster")
    if change == "valid": assert worker.assert_decoder_context() == "node004"
    else:
        with pytest.raises(worker.LmmseNamespaceError): worker.assert_decoder_context()


def test_default_cli_no_actions_and_fixed_run(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(worker, "run_namespace_lmmse", lambda: calls.append(1) or {"status": "mock"})
    assert worker.main([]) == 0 and calls == [] and capsys.readouterr().out == ""
    assert worker.main(["--run"]) == 0 and calls == [1]
    assert json.loads(capsys.readouterr().out) == {"status": "mock"}
