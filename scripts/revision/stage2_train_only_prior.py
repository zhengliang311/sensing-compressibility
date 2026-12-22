"""Build leakage-safe, training-only multilayer graph artifacts for Stage 2.

Stage 1 remains a descriptive full-window analysis.  Any graph used to choose
sensor locations or fit a Stage 2 decoder, however, must be rebuilt using the
training partition only.  This module creates that immutable graph artifact:

L1  physical topology copied from the source cache;
L2  Pearson graph estimated on training observations;
L3  candidate-screened mutual information estimated on training observations;
L4  candidate-screened Granger graph estimated on training observations;
L5  temporal-slice Pearson graphs estimated on training observations.

The artifact name and metadata bind the source cache, split indices, graph
policy and physical graph.  Validation/test values therefore cannot affect the
graph prior or its selection checkpoint.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import pickle
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.sparse as sp


REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
for _path in (REPO_ROOT, SCRIPT_DIR):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import stage2_temporal_split as s2
from sensingcompress.graphs import correlation_pearson
from scripts.revision.webtris_12week_cache import (
    checkpointed_screened_granger,
    checkpointed_screened_mutual_information,
)


CONTRACT = "stage2_train_only_multilayer_v1"
DEFAULT_REGISTRY = REPO_ROOT / "configs" / "fullscale_systems_registry.csv"
DEFAULT_ARTIFACT_ROOT = REPO_ROOT / "data" / "stage2_train_only_graphs"
DEFAULT_TRAIN_REGISTRY = REPO_ROOT / "configs" / "stage2_train_only_systems_registry.csv"


@dataclass(frozen=True)
class GraphPolicy:
    layer_k: int
    pearson_screen_k: int = 100
    mi_neighbors: int = 5
    granger_lag: int = 2
    granger_alpha: float = 0.05
    layer5_period: str = "month"
    layer5_min_samples: int = 24


def policy_for_scale(scale_id: str, row: dict[str, str], cache: dict) -> GraphPolicy:
    """Return the preregistered graph policy for a system family."""
    system = str(row.get("system") or cache.get("meta", {}).get("system", "")).lower()
    if system == "traffic" or scale_id.startswith(("pems_", "webtris_")):
        return GraphPolicy(layer_k=8, layer5_period="week", layer5_min_samples=96)
    if scale_id.startswith("tamu_"):
        return GraphPolicy(layer_k=4, layer5_period="month", layer5_min_samples=24)
    if scale_id.startswith("simbench_"):
        return GraphPolicy(layer_k=8, layer5_period="month", layer5_min_samples=96)
    return GraphPolicy(layer_k=8, layer5_period="month", layer5_min_samples=24)


def _hash_array(values: np.ndarray) -> str:
    arr = np.ascontiguousarray(values)
    h = hashlib.sha256()
    h.update(str(arr.dtype).encode("ascii"))
    h.update(str(arr.shape).encode("ascii"))
    h.update(memoryview(arr).cast("B"))
    return h.hexdigest()


def _hash_sparse(W: sp.spmatrix | None) -> str:
    if W is None:
        return "missing"
    A = W.tocsr().astype(np.float64)
    h = hashlib.sha256()
    h.update(str(A.shape).encode("ascii"))
    for arr in (A.indptr.astype(np.int64), A.indices.astype(np.int64), A.data):
        h.update(memoryview(np.ascontiguousarray(arr)).cast("B"))
    return h.hexdigest()


def graph_artifact_fingerprint(
    scale_id: str,
    train_idx: np.ndarray,
    policy: GraphPolicy,
    cache: dict,
) -> str:
    payload = {
        "contract": CONTRACT,
        "scale_id": scale_id,
        "train_index_sha256": _hash_array(np.asarray(train_idx, dtype=np.int64)),
        "train_signal_sha256": _hash_array(
            np.asarray(cache["X"])[np.asarray(train_idx, dtype=np.int64)]
        ),
        "policy": asdict(policy),
        "W_road_sha256": _hash_sparse(cache.get("W_road")),
        "W_dist_sha256": _hash_sparse(cache.get("W_dist")),
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _date_groups(dates: pd.DatetimeIndex | pd.RangeIndex, period: str) -> list[np.ndarray]:
    if isinstance(dates, pd.RangeIndex):
        raise ValueError("training-only L5 requires dated observations")
    dti = pd.DatetimeIndex(dates)
    if period == "week":
        iso = dti.isocalendar()
        labels = np.asarray(iso.year, dtype=np.int64) * 100 + np.asarray(iso.week, dtype=np.int64)
    elif period == "month":
        labels = np.asarray(dti.year, dtype=np.int64) * 100 + np.asarray(dti.month, dtype=np.int64)
    else:
        raise ValueError(f"unsupported L5 period: {period}")
    return [np.flatnonzero(labels == label) for label in np.unique(labels)]


def build_layer5(
    X_train: np.ndarray,
    train_dates: pd.DatetimeIndex | pd.RangeIndex,
    policy: GraphPolicy,
) -> list[sp.csr_matrix]:
    layers: list[sp.csr_matrix] = []
    for idx in _date_groups(train_dates, policy.layer5_period):
        if len(idx) < policy.layer5_min_samples:
            continue
        layers.append(correlation_pearson(X_train[idx], k=policy.layer_k))
    if not layers:
        raise ValueError(
            f"no valid L5 slices for period={policy.layer5_period} "
            f"and min_samples={policy.layer5_min_samples}"
        )
    return layers


def artifact_path(
    artifact_root: Path,
    scale_id: str,
    fingerprint: str,
) -> Path:
    return artifact_root / scale_id / f"{scale_id}__train_graph__{fingerprint[:16]}.pkl"


def validate_artifact(cache: dict, *, fingerprint: str, train_idx: np.ndarray) -> None:
    meta = cache.get("meta", {})
    if meta.get("graph_contract") != CONTRACT:
        raise ValueError(f"unexpected graph contract: {meta.get('graph_contract')!r}")
    if meta.get("graph_fingerprint") != fingerprint:
        raise ValueError("training graph fingerprint mismatch")
    if meta.get("train_index_sha256") != _hash_array(np.asarray(train_idx, dtype=np.int64)):
        raise ValueError("training index digest mismatch")
    if meta.get("train_signal_sha256") != _hash_array(np.asarray(cache["X"])):
        raise ValueError("training signal digest mismatch")
    required = {"X", "W_corr", "W_mi", "W_gran", "W_layer5"}
    missing = sorted(required.difference(cache))
    if missing:
        raise ValueError(f"training graph artifact missing keys: {missing}")


def build_train_only_artifact(
    source_cache: dict,
    *,
    scale_id: str,
    source_cache_path: Path,
    train_idx: np.ndarray,
    train_dates: pd.DatetimeIndex | pd.RangeIndex,
    policy: GraphPolicy,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    n_jobs: int = 1,
    batch_size: int = 16,
    force: bool = False,
) -> Path:
    train_idx = np.asarray(train_idx, dtype=np.int64)
    fingerprint = graph_artifact_fingerprint(scale_id, train_idx, policy, source_cache)
    out_path = artifact_path(artifact_root, scale_id, fingerprint)
    if out_path.exists() and not force:
        with out_path.open("rb") as f:
            existing = pickle.load(f)
        validate_artifact(existing, fingerprint=fingerprint, train_idx=train_idx)
        return out_path

    X_all = np.asarray(source_cache["X"], dtype=np.float64)
    X_train = X_all[train_idx]
    work_dir = out_path.parent / f"work_{fingerprint[:16]}"
    work_dir.mkdir(parents=True, exist_ok=True)
    physical_graphs = [
        W for W in (source_cache.get("W_road"), source_cache.get("W_dist"))
        if W is not None
    ]
    if not physical_graphs:
        raise ValueError(f"{scale_id} has no physical graph for L1 or candidate screening")

    W_corr = correlation_pearson(X_train, k=policy.layer_k)
    W_mi = checkpointed_screened_mutual_information(
        X_train,
        work_dir,
        physical_graphs,
        pearson_screen_k=policy.pearson_screen_k,
        k_neighbors=policy.mi_neighbors,
        k=policy.layer_k,
        n_jobs=n_jobs,
        batch_size=batch_size,
    )
    W_gran = checkpointed_screened_granger(
        X_train,
        work_dir,
        physical_graphs,
        pearson_screen_k=policy.pearson_screen_k,
        max_lag=policy.granger_lag,
        alpha=policy.granger_alpha,
        n_jobs=n_jobs,
        batch_size=batch_size,
    )
    W_layer5 = build_layer5(X_train, train_dates, policy)

    source_meta = dict(source_cache.get("meta", {}))
    meta = {
        **source_meta,
        "graph_contract": CONTRACT,
        "graph_fingerprint": fingerprint,
        "train_index_sha256": _hash_array(train_idx),
        "train_signal_sha256": _hash_array(X_train),
        "source_cache": str(source_cache_path),
        "source_T": int(X_all.shape[0]),
        "T": int(X_train.shape[0]),
        "N": int(X_train.shape[1]),
        "graph_policy": asdict(policy),
        "graph_fit_scope": "training_partition_only",
    }
    artifact = {
        "X": X_train,
        "dates": train_dates,
        "W_road": source_cache.get("W_road"),
        "W_dist": source_cache.get("W_dist"),
        "W_corr": W_corr,
        "W_mi": W_mi,
        "W_gran": W_gran,
        "W_layer5": W_layer5,
        "meta": meta,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    with tmp.open("wb") as f:
        pickle.dump(artifact, f, protocol=pickle.HIGHEST_PROTOCOL)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(out_path)
    validate_artifact(artifact, fingerprint=fingerprint, train_idx=train_idx)
    return out_path


def _read_registry(path: Path) -> tuple[list[dict[str, str]], list[str]]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        return list(reader), list(reader.fieldnames or [])


def update_train_registry(
    source_registry: Path,
    out_registry: Path,
    source_row: dict[str, str],
    artifact: Path,
    T_train: int,
) -> None:
    rows, fields = _read_registry(source_registry)
    del rows
    row = dict(source_row)
    row["cache_path"] = str(artifact.relative_to(REPO_ROOT)).replace("\\", "/")
    row["temporal_scope"] = "Stage2 training partition only"
    if "T" in row:
        row["T"] = str(int(T_train))
    existing: list[dict[str, str]] = []
    if out_registry.exists():
        existing, old_fields = _read_registry(out_registry)
        fields = list(dict.fromkeys([*old_fields, *fields]))
    by_scale = {r["scale_id"]: r for r in existing}
    by_scale[row["scale_id"]] = row
    out_registry.parent.mkdir(parents=True, exist_ok=True)
    with out_registry.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(by_scale[k] for k in sorted(by_scale))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scale-id", action="append", required=True)
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    parser.add_argument("--train-registry", type=Path, default=DEFAULT_TRAIN_REGISTRY)
    parser.add_argument("--n-jobs", type=int, default=1)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    rows, _ = _read_registry(args.registry)
    registry = {row["scale_id"]: row for row in rows}
    # Imported lazily to avoid a circular import when Stage 2 loads this module.
    import stage2_graph_regularized_reconstruction as gr

    for scale_id in args.scale_id:
        if scale_id not in registry:
            raise KeyError(f"unknown scale_id: {scale_id}")
        row = registry[scale_id]
        source_path = REPO_ROOT / row["cache_path"]
        cache = s2.load_cache(source_path)
        X = np.asarray(cache["X"])
        raw_dates = cache.get("dates", pd.RangeIndex(X.shape[0]))
        dates = pd.DatetimeIndex(raw_dates) if not isinstance(raw_dates, pd.RangeIndex) else raw_dates
        split = gr.split_threeway(scale_id, dates, X.shape[0])
        policy = policy_for_scale(scale_id, row, cache)
        out_path = build_train_only_artifact(
            cache,
            scale_id=scale_id,
            source_cache_path=source_path,
            train_idx=split.train,
            train_dates=dates[split.train],
            policy=policy,
            artifact_root=args.artifact_root,
            n_jobs=args.n_jobs,
            batch_size=args.batch_size,
            force=args.force,
        )
        update_train_registry(args.registry, args.train_registry, row, out_path, len(split.train))
        print(f"{scale_id}: {out_path}", flush=True)


if __name__ == "__main__":
    main()
