from __future__ import annotations

import copy
from argparse import Namespace

import numpy as np
import pandas as pd
import scipy.sparse as sp

from scripts.revision import stage2_train_only_prior as prior
from scripts.revision import stage2_graph_regularized_reconstruction as graph_recon


def toy_cache() -> dict:
    rng = np.random.default_rng(7)
    X = rng.normal(size=(72, 6))
    rows = np.arange(5)
    W = sp.csr_matrix(
        (np.ones(10), (np.r_[rows, rows + 1], np.r_[rows + 1, rows])),
        shape=(6, 6),
    )
    return {"X": X, "W_road": W, "W_dist": W.copy(), "meta": {"system": "pems"}}


def test_fingerprint_ignores_validation_and_test_values() -> None:
    cache = toy_cache()
    train = np.arange(48)
    policy = prior.GraphPolicy(layer_k=2, layer5_period="week", layer5_min_samples=2)
    baseline = prior.graph_artifact_fingerprint("toy", train, policy, cache)

    changed = copy.deepcopy(cache)
    changed["X"][48:] += 1_000.0
    assert prior.graph_artifact_fingerprint("toy", train, policy, changed) == baseline


def test_fingerprint_changes_when_training_values_change() -> None:
    cache = toy_cache()
    train = np.arange(48)
    policy = prior.GraphPolicy(layer_k=2, layer5_period="week", layer5_min_samples=2)
    baseline = prior.graph_artifact_fingerprint("toy", train, policy, cache)

    changed = copy.deepcopy(cache)
    changed["X"][0, 0] += 1.0
    assert prior.graph_artifact_fingerprint("toy", train, policy, changed) != baseline


def test_layer5_uses_only_supplied_training_rows() -> None:
    rng = np.random.default_rng(9)
    X = rng.normal(size=(24 * 14, 5))
    dates = pd.date_range("2024-01-01", periods=len(X), freq="h")
    policy = prior.GraphPolicy(layer_k=2, layer5_period="week", layer5_min_samples=24)
    layers = prior.build_layer5(X, dates, policy)
    assert len(layers) == 2
    assert all(W.shape == (5, 5) and W.nnz > 0 for W in layers)


def test_built_graphs_are_invariant_to_held_out_values(tmp_path) -> None:
    cache = toy_cache()
    train = np.arange(48)
    dates = pd.date_range("2024-01-01", periods=72, freq="h")
    policy = prior.GraphPolicy(
        layer_k=2,
        pearson_screen_k=3,
        mi_neighbors=3,
        granger_lag=1,
        layer5_period="week",
        layer5_min_samples=2,
    )
    first = prior.build_train_only_artifact(
        cache,
        scale_id="toy",
        source_cache_path=tmp_path / "source.pkl",
        train_idx=train,
        train_dates=dates[train],
        policy=policy,
        artifact_root=tmp_path / "a",
        n_jobs=1,
        batch_size=3,
    )

    changed = copy.deepcopy(cache)
    changed["X"][48:] = -10_000.0
    second = prior.build_train_only_artifact(
        changed,
        scale_id="toy",
        source_cache_path=tmp_path / "source_changed.pkl",
        train_idx=train,
        train_dates=dates[train],
        policy=policy,
        artifact_root=tmp_path / "b",
        n_jobs=1,
        batch_size=3,
    )

    import pickle

    with first.open("rb") as f:
        graph_a = pickle.load(f)
    with second.open("rb") as f:
        graph_b = pickle.load(f)
    for key in ("W_corr", "W_mi", "W_gran"):
        assert (graph_a[key] != graph_b[key]).nnz == 0
    assert len(graph_a["W_layer5"]) == len(graph_b["W_layer5"])
    for W_a, W_b in zip(graph_a["W_layer5"], graph_b["W_layer5"]):
        assert (W_a != W_b).nnz == 0


def test_stage2_loads_the_exact_training_only_artifact(tmp_path) -> None:
    cache = toy_cache()
    cache["X"] = np.random.default_rng(17).normal(size=(24 * 15, 6))
    train = np.arange(24 * 14)
    dates = pd.date_range("2024-01-01", periods=len(cache["X"]), freq="h")
    policy = prior.policy_for_scale("pems_toy", {"system": "traffic"}, cache)
    artifact = prior.build_train_only_artifact(
        cache,
        scale_id="pems_toy",
        source_cache_path=tmp_path / "source.pkl",
        train_idx=train,
        train_dates=dates[train],
        policy=policy,
        artifact_root=tmp_path / "graphs",
        n_jobs=1,
        batch_size=3,
    )
    fingerprint = prior.graph_artifact_fingerprint("pems_toy", train, policy, cache)
    summary = tmp_path / "summary.csv"
    pd.DataFrame([{
        "scale_id": "pems_toy",
        "epsilon": 0.05,
        "best_subset": "L1+L2+L3+L4+L5",
        "best_omega": 1.0,
        "best_rho": 0.5,
        "best_k_star": 3.0,
    }]).to_csv(summary, index=False)
    args = Namespace(
        graph_prior_contract="train_only_v1",
        train_graph_dir=tmp_path / "graphs",
        train_stage1_l5_summary=summary,
        train_stage1_l5_all_configs=tmp_path / "all.csv",
        stage1_l5_summary=summary,
        stage1_l5_all_configs=tmp_path / "all.csv",
        stage1_epsilon=0.05,
        stage1_subset_override=None,
        stage1_omega_override=None,
        layer5_collapse="stable",
    )
    split = graph_recon.Split3(
        train,
        np.arange(24 * 14, 24 * 14 + 12),
        np.arange(24 * 14 + 12, 24 * 15),
        "toy",
        "toy",
    )
    loaded = graph_recon.load_stage1_prior(
        cache,
        tmp_path / "source.pkl",
        "pems_toy",
        split,
        dates,
        {"system": "traffic"},
        args,
    )
    assert loaded.cache_path == artifact
    assert loaded.graph_fingerprint == fingerprint
    assert loaded.contract == prior.CONTRACT
    assert loaded.L.shape == (6, 6)
