"""New Tikhonov file-entry mapping only; tiny files and predictor are mocked."""

import io
import json
from types import SimpleNamespace

import numpy as np
import pytest

from scripts.revision import stage2_pems_l1_tikhonov_retained_namespace_worker_20261008 as worker
from scripts.revision import stage2_pems_l1_frozen_retained_input_20261008 as retained
from scripts.revision import stage2_pems_l1_future_retained_file_input_20261008 as file_input
from scripts.revision import stage2_pems_l1_frozen_tikhonov_20261008 as tikhonov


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
            if self.writing: self.fs.data[self.path] = self.getvalue()
            self.fs.events.append(("close", self.path))
        super().close()
    def write(self, body):
        if self.fs.fail_write == self.path: raise OSError("new output write failed")
        return super().write(body)


class Path:
    def __init__(self, fs, path): self.fs, self.path = fs, str(path)
    def __str__(self): return self.path
    def __truediv__(self, name): return Path(self.fs, self.path + "/" + name)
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
        if self.path in self.fs.data: raise FileExistsError(self.path)
        self.fs.data[self.path] = b""
        return Stream(self.fs, self.path, b"", True)
    def mkdir(self, *, parents, exist_ok):
        self.fs.events.append(("mkdir", self.path, parents, exist_ok))
        assert parents is exist_ok is False
        if self.path in self.fs.dirs: raise FileExistsError(self.path)
        self.fs.dirs.add(self.path)
    def stat(self):
        self.fs.events.append(("stat", self.path))
        if self.fs.fail_stat == self.path: raise OSError("new output stat failed")
        return SimpleNamespace(st_size=len(self.fs.data[self.path]))


class CSR:
    def __init__(self):
        self.data = np.array([1., -.5, 1.], dtype=np.float64)
        self.dtype, self.shape = np.dtype(np.float64), (935, 935)


@pytest.fixture
def case(monkeypatch):
    events = []
    coords = {"node_ids": list(range(1000, 1935)), "complete_ranking": list(range(934, -1, -1)),
              "k": 2, "selected_node_indices": [934, 933], "expected_timestamps_us": [10, 20]}
    original = {"schema": worker.FILE_DIAGNOSTICS_SCHEMA, "k": 2,
                "core_diagnostics": {"schema": worker.CORE_DIAGNOSTICS_SCHEMA, "k": 2,
                                     "tikhonov_selection_partition": "training_only", "chosen_tikhonov_lambda": .01}}
    stats = [np.full(935, value, dtype=np.float64) for value in (.5, 1., 2.)]
    fs = SimpleNamespace(events=events, dirs=set(), fail_write=None, fail_stat=None, read_streams=[], data={
        worker.COORDINATES_PATH: json.dumps(coords).encode(), worker.LAMBDA_PATH: json.dumps(original).encode(),
        **{path: npy(values) for path, values in zip(worker.TRAINING_PATHS, stats)},
    })
    graph = CSR()
    inputs = retained.RetainedModelInput(2, np.array([934, 933], dtype=np.int64), np.zeros((2, 2)), np.ones((2, 2), dtype=bool))
    ticks, prediction = np.array([10, 20], dtype=np.int64), np.full((2, 935), -.75, dtype=np.float64)
    diagnostics = {"maximum_backward_error": 0., "retained_truth_substitution_performed": False}
    calls = SimpleNamespace(headers=[], graph=[], retained=[], predicted=[], graph_error=False, retained_error=False, prediction_error=False)

    def check_header(module, stream, shape, dtype, label):
        events.append(("header", stream.path))
        calls.headers.append((shape, dtype))
    def load(stream, **kwargs):
        events.append(("load", stream.path))
        assert kwargs == {"allow_pickle": False, "max_header_size": 65536}
        return np.load(stream, **kwargs)
    def load_graph(path):
        events.append(("graph", str(path)))
        calls.graph.append(str(path))
        if calls.graph_error: raise OSError("published graph unavailable")
        return graph
    def load_retained(preprocessing, files):
        events.append(("retained",))
        assert all(stream.closed for stream in fs.read_streams)
        calls.retained.append((preprocessing, files))
        if calls.retained_error: raise ValueError("retained time/measurement hold")
        return inputs, ticks
    def predict(context, frozen_input):
        events.append(("predict",))
        calls.predicted.append((context, frozen_input))
        if calls.prediction_error: raise ValueError("unchanged numerical gate")
        return prediction, diagnostics
    np_proxy = SimpleNamespace(array=np.array, int64=np.int64, float64=np.float64, dtype=np.dtype,
                               unique=np.unique, sort=np.sort, arange=np.arange, array_equal=np.array_equal,
                               all=np.all, isfinite=np.isfinite, load=load, save=np.save)
    sp_proxy = SimpleNamespace(csr_matrix=CSR, load_npz=load_graph)
    file_proxy = SimpleNamespace(_check_header=check_header, MAX_HEADER_BYTES=65536,
                                 FutureRetainedFiles=file_input.FutureRetainedFiles, load_future_retained_input=load_retained)
    adapter = SimpleNamespace(FrozenTikhonovContext=tikhonov.FrozenTikhonovContext,
                              FrozenTikhonovInput=tikhonov.FrozenTikhonovInput, predict_frozen_tikhonov=predict)
    monkeypatch.setattr(worker, "assert_decoder_context", lambda: events.append(("guard",)) or "node004")
    monkeypatch.setattr(worker, "_runtime", lambda: events.append(("runtime",)) or
                        (np_proxy, sp_proxy, lambda path: Path(fs, path), retained, file_proxy, adapter))
    return SimpleNamespace(fs=fs, coords=coords, original=original, stats=stats, graph=graph, inputs=inputs,
                           ticks=ticks, prediction=prediction, diagnostics=diagnostics, calls=calls)


def test_static_original_assets_and_single_unchanged_adapter_mapping(case):
    inventory = worker.run_namespace_tikhonov()
    assert case.fs.events[:2] == [("guard",), ("runtime",)]
    assert case.calls.graph == [worker.GRAPH_PATH] and len(case.calls.retained) == len(case.calls.predicted) == 1
    prep, files = case.calls.retained[0]
    assert (files.flow_path, files.mask_path, files.timestamps_path) == worker.RETAINED_PATHS
    assert np.array_equal(prep.train_impute_log1p, case.stats[0])
    context, frozen = case.calls.predicted[0]
    assert context.laplacian is case.graph and context.inverse_transform == "expm1"
    assert np.array_equal(context.training_center_transformed, case.stats[1])
    assert np.array_equal(context.training_scale_transformed, case.stats[2])
    assert frozen.chosen_tikhonov_lambda == .01 and frozen.k == 2
    assert frozen.selected_model_input_z is case.inputs.selected_model_input_z
    assert frozen.selected_observation_mask is case.inputs.selected_observation_mask
    assert inventory["diagnostics"] is case.diagnostics and inventory["model_run_coordinate"] == 0
    assert inventory["decoder_id"] == "train_only_laplacian_tikhonov"
    phases = [event[0] for event in case.fs.events]
    assert max(i for i, phase in enumerate(phases) if phase == "header") < phases.index("load")
    assert case.calls.headers == [((935,), "<f8")] * 3
    lambda_read = case.fs.events.index(("read", worker.LAMBDA_PATH))
    assert phases.index("graph") < lambda_read < phases.index("retained")
    assert not any("future_target" in str(event) or "physical_topology" in str(event) for event in case.fs.events)


def test_original_outputs_not_clipped_and_inventory_last(case):
    inventory = worker.run_namespace_tikhonov()
    writes = [event for event in case.fs.events if event[0] == "open" and event[2] == "xb"]
    assert [event[1].rsplit("/", 1)[1] for event in writes] == ["prediction_original.npy", "timestamps_us.npy", "inventory.json"]
    for record, expected in zip(inventory["files"], (case.prediction, case.ticks)):
        body = case.fs.data[worker.OUTPUT_DIRECTORY + "/" + record["path"]]
        assert np.array_equal(np.load(io.BytesIO(body), allow_pickle=False), expected)
        assert record["bytes"] == len(body)
    assert sum(event[0] == "close" and event[1].startswith(worker.OUTPUT_DIRECTORY)
               for event in case.fs.events[:case.fs.events.index(writes[-1])]) == 2


def test_guard_denial_before_runtime_path_or_arrays(case, monkeypatch):
    def deny(): raise worker.TikhonovNamespaceError("identity hold")
    monkeypatch.setattr(worker, "assert_decoder_context", deny)
    with pytest.raises(worker.TikhonovNamespaceError): worker.run_namespace_tikhonov()
    assert case.fs.events == []


@pytest.mark.parametrize("change", ["bool_k", "float_node", "ranking", "prefix"])
def test_frozen_coordinate_mismatch_holds_before_static_or_future_read(case, change):
    if change == "bool_k": case.coords["k"] = True
    elif change == "float_node": case.coords["node_ids"][0] = 1000.5
    elif change == "ranking": case.coords["complete_ranking"][0] = 0
    else: case.coords["selected_node_indices"] = [0, 1]
    case.fs.data[worker.COORDINATES_PATH] = json.dumps(case.coords).encode()
    with pytest.raises(worker.TikhonovNamespaceError): worker.run_namespace_tikhonov()
    assert not case.calls.headers and not case.calls.graph and not case.calls.retained


@pytest.mark.parametrize("change", ["stats_nonfinite", "scale_zero", "dtype", "shape", "finite", "wrong_type", "unavailable"])
def test_static_preprocessing_and_original_csr_hold_before_retained(case, change):
    if change.startswith("stats") or change == "scale_zero":
        index = 0 if change == "stats_nonfinite" else 2
        values = case.stats[index].copy()
        values[0] = np.inf if change == "stats_nonfinite" else 0.
        case.fs.data[worker.TRAINING_PATHS[index]] = npy(values)
    elif change == "dtype": case.graph.dtype = np.dtype(np.float32)
    elif change == "shape": case.graph.shape = (934, 934)
    elif change == "finite": case.graph.data[0] = np.inf
    elif change == "wrong_type": case.graph.__class__ = type("WrongCSR", (CSR,), {})
    else: case.calls.graph_error = True
    with pytest.raises((worker.TikhonovNamespaceError, OSError)): worker.run_namespace_tikhonov()
    assert not case.calls.retained and not case.calls.predicted and not case.fs.dirs


@pytest.mark.parametrize("change", ["top_schema", "top_k_bool", "top_k", "core_schema", "core_k_bool", "core_k", "partition", "lambda_bool", "lambda_nan", "lambda_missing"])
def test_only_original_selected_training_lambda_can_precede_future(case, change):
    top, core = case.original, case.original["core_diagnostics"]
    if change == "top_schema": top["schema"] = "other"
    elif change == "top_k_bool": top["k"] = True
    elif change == "top_k": top["k"] = 3
    elif change == "core_schema": core["schema"] = "other"
    elif change == "core_k_bool": core["k"] = True
    elif change == "core_k": core["k"] = 3
    elif change == "partition": core["tikhonov_selection_partition"] = "validation"
    elif change == "lambda_bool": core["chosen_tikhonov_lambda"] = True
    elif change == "lambda_nan": core["chosen_tikhonov_lambda"] = float("nan")
    else: core.pop("chosen_tikhonov_lambda")
    case.fs.data[worker.LAMBDA_PATH] = json.dumps(top).encode()
    with pytest.raises(worker.TikhonovNamespaceError): worker.run_namespace_tikhonov()
    assert not case.calls.retained and not case.calls.predicted and not case.fs.dirs


@pytest.mark.parametrize("failure", ["retained_error", "prediction_error"])
def test_existing_component_error_propagates_without_output_or_retry(case, failure):
    setattr(case.calls, failure, True)
    with pytest.raises(ValueError): worker.run_namespace_tikhonov()
    assert not case.fs.dirs and len(case.calls.retained) == 1 and len(case.calls.predicted) <= 1


@pytest.mark.parametrize("failure", ["preexisting", "write", "stat"])
def test_partial_output_preserved_without_inventory_or_retry(case, failure):
    first = worker.OUTPUT_DIRECTORY + "/prediction_original.npy"
    if failure == "preexisting": case.fs.dirs.add(worker.OUTPUT_DIRECTORY)
    elif failure == "write": case.fs.fail_write = first
    else: case.fs.fail_stat = first
    with pytest.raises(OSError): worker.run_namespace_tikhonov()
    assert worker.OUTPUT_DIRECTORY in case.fs.dirs
    assert worker.OUTPUT_DIRECTORY + "/inventory.json" not in case.fs.data
    if failure != "preexisting": assert first in case.fs.data
    assert len(case.calls.predicted) == 1


@pytest.mark.parametrize("change", ["valid", "platform", "uid", "groups", "node", "host"])
def test_exact_namespace_identity_and_matching_cpu(monkeypatch, change):
    from scripts.revision import hpc_compute_guard
    monkeypatch.setattr(worker, "sys", SimpleNamespace(platform="win32" if change == "platform" else "linux"))
    monkeypatch.setattr(worker, "os", SimpleNamespace(getuid=lambda: 0 if change == "uid" else 1004,
        geteuid=lambda: 1004, getgid=lambda: 1008, getegid=lambda: 1008, getgroups=lambda: [1008] if change == "groups" else []))
    monkeypatch.setattr(hpc_compute_guard, "assert_slurm_compute_context", lambda: "node007" if change == "node" else "node004")
    monkeypatch.setattr(worker.socket, "gethostname", lambda: "node005" if change == "host" else "node004.cluster")
    if change == "valid": assert worker.assert_decoder_context() == "node004"
    else:
        with pytest.raises(worker.TikhonovNamespaceError): worker.assert_decoder_context()


def test_default_cli_no_action_and_fixed_run(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(worker, "run_namespace_tikhonov", lambda: calls.append(1) or {"status": "mock"})
    assert worker.main([]) == 0 and not calls and capsys.readouterr().out == ""
    assert worker.main(["--run"]) == 0 and calls == [1]
    assert json.loads(capsys.readouterr().out) == {"status": "mock"}
