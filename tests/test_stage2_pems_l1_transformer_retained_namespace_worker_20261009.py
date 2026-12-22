"""Only new file-entry contracts; retained loading and inference are mocked."""

import io
import json
from types import SimpleNamespace

import numpy as np
import pytest

from scripts.revision import stage2_pems_l1_transformer_retained_namespace_worker_20261009 as worker
from scripts.revision import stage2_pems_l1_frozen_retained_input_20261008 as retained
from scripts.revision import stage2_pems_l1_future_retained_file_input_20261008 as file_input
from scripts.revision import stage2_pems_l1_frozen_transformer_20261008 as transformer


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
        if self.fs.fail_write == self.path: raise OSError("new write failed")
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
        if self.fs.fail_stat == self.path: raise OSError("new stat failed")
        return SimpleNamespace(st_size=len(self.fs.data[self.path]))


class CSR:
    def __init__(self):
        self.data = np.array([1., .5, 1.], dtype=np.float32)
        self.dtype, self.shape = np.dtype(np.float32), (935, 935)


@pytest.fixture
def case(monkeypatch):
    events = []
    coords = {"node_ids": list(range(1000, 1935)), "complete_ranking": list(range(934, -1, -1)),
              "k": 2, "selected_node_indices": [934, 933], "expected_timestamps_us": [10, 20]}
    settings = dict(history_steps=12, train_stride=1, d_model=64, n_heads=4, n_layers=3,
                    dim_feedforward=128, dropout=.1, batch_size=16, max_epochs=100,
                    early_stopping_patience=12, learning_rate=.001, weight_decay=.0001,
                    gradient_clip_norm=1., artificial_mask_fraction=.2, spectral_dim=16)
    model = dict(decoder_id="train_only_graph_support", settings=settings,
                 nominal_step_us=10, graph_operator_sha256="a" * 64)
    stats = [np.full(935, value, dtype=np.float64) for value in (.5, 1., 2.)]
    spectral, graph = np.full((935, 2), .1, dtype=np.float32), CSR()
    checkpoint_bytes = {seed: f"synthetic-checkpoint-{seed}".encode() for seed in range(5)}
    fs = SimpleNamespace(events=events, dirs=set(), fail_write=None, fail_stat=None, read_streams=[], data={
        worker.COORDINATES_PATH: json.dumps(coords).encode(), worker.MODEL_PATH: json.dumps(model).encode(),
        worker.SPECTRAL_PATH: npy(spectral),
        **{path: npy(values) for path, values in zip(worker.TRAINING_PATHS, stats)},
        **{path: checkpoint_bytes[seed] for seed, path in enumerate(worker.CHECKPOINT_PATHS)},
    })
    inputs = retained.RetainedModelInput(2, np.array([934, 933], dtype=np.int64),
                                        np.zeros((2, 2)), np.ones((2, 2), dtype=bool))
    ticks = np.array([10, 20], dtype=np.int64)
    predictions = {seed: np.full((2, 935), seed - .75, dtype=np.float64) for seed in range(5)}
    calls = SimpleNamespace(headers=[], graph=[], retained=[], predicted=[], retained_error=False, prediction_error=False)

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
        return graph
    def load_retained(preprocessing, files):
        events.append(("retained",))
        assert all(stream.closed for stream in fs.read_streams)
        calls.retained.append((preprocessing, files))
        if calls.retained_error: raise ValueError("existing retained loader hold")
        return inputs, ticks
    def predict(assets, frozen, checkpoints):
        events.append(("predict",))
        calls.predicted.append((assets, frozen, checkpoints))
        if calls.prediction_error: raise ValueError("existing frozen restore hold")
        return predictions
    np_proxy = SimpleNamespace(array=np.array, ndarray=np.ndarray, int64=np.int64, float32=np.float32,
                               float64=np.float64, dtype=np.dtype, unique=np.unique, sort=np.sort,
                               arange=np.arange, array_equal=np.array_equal, all=np.all, isfinite=np.isfinite,
                               load=load, save=np.save)
    file_proxy = SimpleNamespace(_check_header=check_header, MAX_HEADER_BYTES=65536,
                                 FutureRetainedFiles=file_input.FutureRetainedFiles, load_future_retained_input=load_retained)
    adapter = SimpleNamespace(FrozenTransformerAssets=transformer.FrozenTransformerAssets,
                              FrozenTransformerInput=transformer.FrozenTransformerInput, predict_frozen_transformer=predict)
    monkeypatch.setattr(worker, "assert_decoder_context", lambda: events.append(("guard",)) or "node007")
    monkeypatch.setattr(worker, "_runtime", lambda: events.append(("runtime",)) or (
        np_proxy, SimpleNamespace(csr_matrix=CSR, load_npz=load_graph), lambda path: Path(fs, path),
        retained, file_proxy, adapter,
    ))
    return SimpleNamespace(fs=fs, coords=coords, model=model, stats=stats, spectral=spectral, graph=graph,
                           inputs=inputs, ticks=ticks, predictions=predictions, checkpoints=checkpoint_bytes, calls=calls)


def test_fixed_assets_retained_files_and_single_unchanged_kernel(case):
    inventory = worker.run_namespace_transformer()
    assert case.fs.events[:2] == [("guard",), ("runtime",)]
    assert case.calls.headers == [((935,), "<f8")] * 3
    phases = [event[0] for event in case.fs.events]
    assert max(i for i, event in enumerate(phases) if event == "header") < phases.index("load")
    assert case.calls.graph == [worker.GRAPH_PATH]
    assert len(case.calls.retained) == len(case.calls.predicted) == 1
    prep, files = case.calls.retained[0]
    assert (files.flow_path, files.mask_path, files.timestamps_path) == worker.RETAINED_PATHS
    assert np.array_equal(prep.train_impute_log1p, case.stats[0])
    assets, frozen, checkpoints = case.calls.predicted[0]
    assert assets.decoder_id == case.model["decoder_id"] and assets.settings == case.model["settings"]
    assert assets.nominal_step_us == 10 and assets.graph_operator_sha256 == "a" * 64
    assert assets.graph_support is case.graph and np.array_equal(assets.spectral_node_features, case.spectral)
    assert np.array_equal(assets.training_center_transformed, case.stats[1])
    assert np.array_equal(assets.training_scale_transformed, case.stats[2])
    assert frozen.selected_model_input_z is case.inputs.selected_model_input_z
    assert frozen.selected_observation_mask is case.inputs.selected_observation_mask and frozen.timestamps_us is case.ticks
    assert checkpoints == case.checkpoints
    assert inventory["model_seeds"] == list(range(5)) and inventory["status"] == "PREDICTIONS_PUBLISHED_NOT_REVIEWED"
    reads = [event[1] for event in case.fs.events if event[0] == "read"]
    assert reads == [worker.COORDINATES_PATH, worker.MODEL_PATH, *worker.CHECKPOINT_PATHS]


@pytest.mark.parametrize("decoder,width", [("true_none", 0), ("spectral_only", 2)])
def test_graph_free_arms_never_read_graph(case, decoder, width):
    case.model.update(decoder_id=decoder, graph_operator_sha256=None)
    case.fs.data[worker.MODEL_PATH] = json.dumps(case.model).encode()
    case.fs.data[worker.SPECTRAL_PATH] = npy(np.zeros((935, width), dtype=np.float32))
    worker.run_namespace_transformer()
    assert not case.calls.graph
    assert case.calls.predicted[0][0].graph_support is None


def test_five_raw_original_unit_outputs_preserved_separately_inventory_last(case):
    inventory = worker.run_namespace_transformer()
    writes = [event for event in case.fs.events if event[0] == "open" and event[2] == "xb"]
    names = [f"prediction_seed{seed}_original.npy" for seed in range(5)] + ["timestamps_us.npy", "inventory.json"]
    assert [event[1].rsplit("/", 1)[1] for event in writes] == names
    for seed, record in enumerate(inventory["files"][:5]):
        assert record["model_seed"] == seed
        body = case.fs.data[worker.OUTPUT_DIRECTORY + "/" + record["path"]]
        assert np.array_equal(np.load(io.BytesIO(body), allow_pickle=False), case.predictions[seed])
        assert record["bytes"] == len(body)
    before_inventory = case.fs.events[:case.fs.events.index(writes[-1])]
    assert sum(event[0] == "close" and event[1].startswith(worker.OUTPUT_DIRECTORY) for event in before_inventory) == 6


def test_guard_denial_precedes_runtime_paths_and_arrays(case, monkeypatch):
    def deny(): raise worker.TransformerNamespaceError("identity hold")
    monkeypatch.setattr(worker, "assert_decoder_context", deny)
    with pytest.raises(worker.TransformerNamespaceError): worker.run_namespace_transformer()
    assert case.fs.events == []


@pytest.mark.parametrize("change", ["bool_k", "float_node", "prefix", "timestamps"])
def test_frozen_coordinates_hold_before_assets_or_retained(case, change):
    if change == "bool_k": case.coords["k"] = True
    elif change == "float_node": case.coords["node_ids"][0] = 1000.5
    elif change == "prefix": case.coords["selected_node_indices"] = [0, 1]
    else: case.coords["expected_timestamps_us"] = [20, 10]
    case.fs.data[worker.COORDINATES_PATH] = json.dumps(case.coords).encode()
    with pytest.raises(worker.TransformerNamespaceError): worker.run_namespace_transformer()
    assert not case.calls.headers and not case.calls.retained


@pytest.mark.parametrize("change", ["decoder", "setting", "bool_step", "graph_identity", "extra"])
def test_frozen_model_contract_hold_before_assets_or_retained(case, change):
    if change == "decoder": case.model["decoder_id"] = "new_arm"
    elif change == "setting": case.model["settings"].pop("history_steps")
    elif change == "bool_step": case.model["nominal_step_us"] = True
    elif change == "graph_identity": case.model["graph_operator_sha256"] = None
    else: case.model["future_truth"] = []
    case.fs.data[worker.MODEL_PATH] = json.dumps(case.model).encode()
    with pytest.raises(worker.TransformerNamespaceError): worker.run_namespace_transformer()
    assert not case.calls.headers and not case.calls.retained


@pytest.mark.parametrize("change", ["stats_nonfinite", "scale_zero", "spectral_dtype", "spectral_shape", "graph_dtype", "graph_nonfinite"])
def test_original_static_assets_hold_before_retained(case, change):
    if change in {"stats_nonfinite", "scale_zero"}:
        index = 0 if change == "stats_nonfinite" else 2
        values = case.stats[index].copy()
        values[0] = np.inf if change == "stats_nonfinite" else 0.
        case.fs.data[worker.TRAINING_PATHS[index]] = npy(values)
    elif change == "spectral_dtype": case.fs.data[worker.SPECTRAL_PATH] = npy(case.spectral.astype(np.float64))
    elif change == "spectral_shape": case.fs.data[worker.SPECTRAL_PATH] = npy(case.spectral[:-1])
    elif change == "graph_dtype": case.graph.dtype = np.dtype(np.float64)
    else: case.graph.data[0] = np.inf
    with pytest.raises(worker.TransformerNamespaceError): worker.run_namespace_transformer()
    assert not case.calls.retained and not case.calls.predicted and not case.fs.dirs


@pytest.mark.parametrize("change", ["missing", "empty"])
def test_all_five_checkpoint_bytes_required_before_retained(case, change):
    path = worker.CHECKPOINT_PATHS[4]
    if change == "missing": case.fs.data.pop(path)
    else: case.fs.data[path] = b""
    with pytest.raises((KeyError, worker.TransformerNamespaceError)): worker.run_namespace_transformer()
    assert not case.calls.retained and not case.fs.dirs


@pytest.mark.parametrize("failure", ["retained_error", "prediction_error"])
def test_existing_component_failure_propagates_without_retry_or_output(case, failure):
    setattr(case.calls, failure, True)
    with pytest.raises(ValueError): worker.run_namespace_transformer()
    assert not case.fs.dirs and len(case.calls.retained) == 1 and len(case.calls.predicted) <= 1


@pytest.mark.parametrize("change", ["seed", "dtype", "shape", "nonfinite"])
def test_malformed_kernel_output_cannot_publish(case, change):
    if change == "seed": case.predictions.pop(4)
    elif change == "dtype": case.predictions[4] = case.predictions[4].astype(np.float32)
    elif change == "shape": case.predictions[4] = case.predictions[4][:, :-1]
    else: case.predictions[4][0, 0] = np.nan
    with pytest.raises(worker.TransformerNamespaceError): worker.run_namespace_transformer()
    assert len(case.calls.predicted) == 1 and not case.fs.dirs


@pytest.mark.parametrize("failure", ["preexisting", "write", "stat"])
def test_exclusive_partial_publication_keeps_evidence_without_inventory(case, failure):
    first = worker.OUTPUT_DIRECTORY + "/prediction_seed0_original.npy"
    if failure == "preexisting": case.fs.dirs.add(worker.OUTPUT_DIRECTORY)
    elif failure == "write": case.fs.fail_write = first
    else: case.fs.fail_stat = first
    with pytest.raises(OSError): worker.run_namespace_transformer()
    assert worker.OUTPUT_DIRECTORY in case.fs.dirs
    assert worker.OUTPUT_DIRECTORY + "/inventory.json" not in case.fs.data
    if failure != "preexisting": assert first in case.fs.data
    assert len(case.calls.predicted) == 1


@pytest.mark.parametrize("change", ["valid", "platform", "uid", "euid", "gid", "egid", "groups", "node", "host"])
def test_exact_namespace_identity_and_matching_node007(monkeypatch, change):
    from scripts.revision import hpc_compute_guard
    monkeypatch.setattr(worker, "sys", SimpleNamespace(platform="win32" if change == "platform" else "linux"))
    monkeypatch.setattr(worker, "os", SimpleNamespace(
        getuid=lambda: 0 if change == "uid" else 1004, geteuid=lambda: 0 if change == "euid" else 1004,
        getgid=lambda: 0 if change == "gid" else 1008, getegid=lambda: 0 if change == "egid" else 1008,
        getgroups=lambda: [1008] if change == "groups" else [],
    ))
    monkeypatch.setattr(hpc_compute_guard, "assert_slurm_compute_context", lambda: "node004" if change == "node" else "node007")
    monkeypatch.setattr(worker.socket, "gethostname", lambda: "node004" if change == "host" else "node007.cluster")
    if change == "valid": assert worker.assert_decoder_context() == "node007"
    else:
        with pytest.raises(worker.TransformerNamespaceError): worker.assert_decoder_context()


def test_default_cli_no_action_and_explicit_run(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(worker, "run_namespace_transformer", lambda: calls.append(1) or {"status": "mock"})
    assert worker.main([]) == 0 and not calls and capsys.readouterr().out == ""
    assert worker.main(["--run"]) == 0 and calls == [1]
    assert json.loads(capsys.readouterr().out) == {"status": "mock"}
