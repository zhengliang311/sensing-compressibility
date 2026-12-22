"""Pilot Stage1-guided masked spatio-temporal transformer reconstruction.

This is the first nonlinear Route-B diagnostic. It deliberately implements a
small local model rather than importing a full external repository. The protocol
matches the current Stage 2 revision: train-only normalization, train/val/test
temporal holdout, fixed selected sensors, node-block missingness, validation
checkpointing, and test-once reporting.
"""

from __future__ import annotations

import argparse
import csv
import math
import random
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.sparse as sp
import scipy.sparse.linalg as spla
import torch
from torch.utils.data import DataLoader, Dataset

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
for p in (REPO_ROOT, SCRIPT_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import stage2_graph_regularized_reconstruction as gr
import stage2_temporal_split as s2

from sensingcompress.nn.masked_st_transformer import Stage1MaskedSTTransformer
from sensingcompress.selection.reconstruction import blue_reconstruct, reconstruction_r2


OUT_DIR = REPO_ROOT / "figures" / "revision" / "stage2_masked_st_transformer"
REGISTRY = gr.REGISTRY
STAGE1_L5_SUMMARY = gr.STAGE1_L5_SUMMARY
STAGE1_SELECTION_CHECKPOINT_DIR = gr.STAGE1_SELECTION_CHECKPOINT_DIR

RESULT_COLUMNS = [
    "cache", "system", "scale_id", "scope", "N", "T_total", "signal_key",
    "split_mode", "split_spec", "T_train", "T_val", "T_test",
    "selection_method", "seed", "k", "k_frac", "graph_mode",
    "stage1_source", "stage1_epsilon", "stage1_subset", "stage1_omega",
    "stage1_rho", "stage1_k_star", "node_embedding_dim", "graph_topk",
    "graph_prior_contract", "graph_fingerprint", "selection_fingerprint",
    "node_feature_mode", "selection_path", "metric_inverse_transform",
    "window", "train_stride", "eval_stride", "d_model", "n_layers",
    "n_heads", "epochs", "best_epoch", "best_val_r2_unsel",
    "test_r2_nonlinear_unsel", "test_r2_nonlinear_all",
    "test_r2_nonlinear_median_unsel", "test_r2_nonlinear_pooled_unsel",
    "test_frac_r2_negative_nonlinear_unsel",
    "test_r2_original_nonlinear_unsel", "test_r2_original_nonlinear_all",
    "test_r2_original_nonlinear_median_unsel", "test_r2_original_nonlinear_pooled_unsel",
    "test_frac_r2_original_negative_nonlinear_unsel",
    "test_mae_unsel", "test_rmse_unsel", "test_mape_unsel",
    "test_mae_physical_unsel", "test_rmse_physical_unsel", "test_mape_physical_unsel",
    "test_mae_original_unsel", "test_rmse_original_unsel", "test_mape_original_unsel",
    "original_metric_transform",
    "test_r2_linear_unsel", "test_r2_linear_all",
    "test_r2_linear_median_unsel", "test_r2_linear_pooled_unsel",
    "test_frac_r2_negative_linear_unsel",
    "test_r2_original_linear_unsel", "test_r2_original_linear_all",
    "test_r2_original_linear_median_unsel", "test_r2_original_linear_pooled_unsel",
    "test_frac_r2_original_negative_linear_unsel",
    "test_mae_linear_unsel", "test_rmse_linear_unsel", "test_mape_linear_unsel",
    "test_mae_linear_physical_unsel", "test_rmse_linear_physical_unsel", "test_mape_linear_physical_unsel",
    "test_mae_linear_original_unsel", "test_rmse_linear_original_unsel", "test_mape_linear_original_unsel",
    "delta_nonlinear_minus_linear",
    "train_seconds", "inference_seconds", "params", "checkpoint_path",
]

KEY_COLUMNS = [
    "cache", "scale_id", "selection_method", "seed", "k", "graph_mode",
    "node_embedding_dim", "stage1_subset", "graph_prior_contract", "graph_fingerprint",
    "selection_fingerprint",
]


class WindowDataset(Dataset):
    def __init__(self, X_std: np.ndarray, time_feat: np.ndarray, starts: np.ndarray, window: int):
        self.X_std = X_std.astype(np.float32, copy=False)
        self.time_feat = time_feat.astype(np.float32, copy=False)
        self.starts = np.asarray(starts, dtype=np.int64)
        self.window = int(window)

    def __len__(self) -> int:
        return int(len(self.starts))

    def __getitem__(self, idx: int):
        start = int(self.starts[idx])
        stop = start + self.window
        return self.X_std[start:stop], self.time_feat[start:stop], start


def append_rows(out_path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows)
    for col in RESULT_COLUMNS:
        if col not in df.columns:
            df[col] = ""
    df = df[RESULT_COLUMNS]
    if out_path.exists() and out_path.stat().st_size > 0:
        try:
            existing = pd.read_csv(out_path)
        except pd.errors.EmptyDataError:
            existing = pd.DataFrame(columns=RESULT_COLUMNS)
        if list(existing.columns) != RESULT_COLUMNS:
            raise RuntimeError(
                f"refusing to mix result schemas in {out_path}; use a new output directory "
                "for the training-only fingerprinted experiment"
            )
        df.to_csv(out_path, mode="a", header=False, index=False)
        return
    df.to_csv(out_path, index=False)


def existing_completed(out_path: Path) -> set[tuple[str, str, str, str, int, str, int, str, str, str, str]]:
    if not out_path.exists():
        return set()
    try:
        df = pd.read_csv(out_path)
    except pd.errors.EmptyDataError:
        return set()
    if not set(KEY_COLUMNS).issubset(df.columns):
        return set()
    done = set()
    for row in df[KEY_COLUMNS].itertuples(index=False):
        done.add((
            str(row.cache),
            str(row.scale_id),
            str(row.selection_method),
            s2.normalize_seed_key(row.seed),
            int(row.k),
            str(row.graph_mode),
            int(row.node_embedding_dim),
            str(row.stage1_subset),
            str(row.graph_prior_contract),
            str(row.graph_fingerprint),
            str(row.selection_fingerprint),
        ))
    return done


def read_registry(path: Path = REGISTRY) -> dict[str, dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    return {row["scale_id"]: row for row in rows}


def cache_for_scale(scale_id: str, registry: dict[str, dict[str, str]]) -> Path:
    return gr.cache_for_scale(scale_id, registry)


def date_label(dates, idx: np.ndarray) -> tuple[str, str]:
    return gr.date_label(dates, idx)


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def make_starts(T: int, window: int, stride: int) -> np.ndarray:
    if T < window:
        raise ValueError(f"time length {T} is shorter than window {window}")
    starts = list(range(0, T - window + 1, max(1, stride)))
    last = T - window
    if starts[-1] != last:
        starts.append(last)
    return np.asarray(sorted(set(starts)), dtype=np.int64)


def time_features(dates, T: int) -> np.ndarray:
    if isinstance(dates, pd.RangeIndex):
        x = np.arange(T, dtype=np.float64)
        day = 24.0
        return np.column_stack([
            np.sin(2 * np.pi * x / day),
            np.cos(2 * np.pi * x / day),
            np.sin(2 * np.pi * x / (7 * day)),
            np.cos(2 * np.pi * x / (7 * day)),
        ]).astype(np.float32)

    dti = pd.DatetimeIndex(dates)
    minute_of_day = dti.hour.to_numpy() * 60 + dti.minute.to_numpy()
    dow = dti.dayofweek.to_numpy()
    doy = dti.dayofyear.to_numpy()
    return np.column_stack([
        np.sin(2 * np.pi * minute_of_day / 1440.0),
        np.cos(2 * np.pi * minute_of_day / 1440.0),
        np.sin(2 * np.pi * dow / 7.0),
        np.cos(2 * np.pi * dow / 7.0),
        np.sin(2 * np.pi * doy / 366.0),
        np.cos(2 * np.pi * doy / 366.0),
    ]).astype(np.float32)


def stage1_support_from_laplacian(L: sp.csr_matrix, *, topk: int) -> sp.csr_matrix:
    N = L.shape[0]
    A = (sp.eye(N, format="csr") - L).tocsr()
    A.setdiag(0.0)
    A.eliminate_zeros()
    if A.nnz:
        A.data[A.data < 0] = 0.0
        A.eliminate_zeros()
    if topk > 0:
        A = keep_topk_per_row(A, topk)
    row_sum = np.asarray(A.sum(axis=1)).ravel()
    inv = np.divide(1.0, row_sum, out=np.zeros_like(row_sum), where=row_sum > 0)
    A = sp.diags(inv, format="csr") @ A
    return A.astype(np.float32).tocsr()


def keep_topk_per_row(A: sp.csr_matrix, k: int) -> sp.csr_matrix:
    A = A.tocsr()
    rows: list[np.ndarray] = []
    cols: list[np.ndarray] = []
    data: list[np.ndarray] = []
    for i in range(A.shape[0]):
        start, stop = A.indptr[i], A.indptr[i + 1]
        vals = A.data[start:stop]
        js = A.indices[start:stop]
        if len(vals) > k:
            keep = np.argpartition(vals, -k)[-k:]
            vals = vals[keep]
            js = js[keep]
        if len(vals):
            rows.append(np.full(len(vals), i, dtype=np.int32))
            cols.append(js.astype(np.int32, copy=False))
            data.append(vals.astype(np.float32, copy=False))
    if not data:
        return sp.csr_matrix(A.shape, dtype=np.float32)
    return sp.csr_matrix((np.concatenate(data), (np.concatenate(rows), np.concatenate(cols))), shape=A.shape)


def scipy_to_torch_sparse(A: sp.csr_matrix, device: torch.device) -> torch.Tensor:
    coo = A.tocoo()
    idx = torch.tensor(np.vstack([coo.row, coo.col]), dtype=torch.long, device=device)
    val = torch.tensor(coo.data, dtype=torch.float32, device=device)
    return torch.sparse_coo_tensor(idx, val, size=coo.shape, device=device).coalesce()


def pack_csr(A: sp.csr_matrix | None) -> dict | None:
    if A is None:
        return None
    W = A.tocsr().astype(np.float32)
    return {
        "data": W.data,
        "indices": W.indices,
        "indptr": W.indptr,
        "shape": W.shape,
    }


def unpack_csr(payload: dict | None) -> sp.csr_matrix | None:
    if payload is None:
        return None
    return sp.csr_matrix(
        (payload["data"], payload["indices"], payload["indptr"]),
        shape=tuple(payload["shape"]),
    )


def spectral_node_features(L: sp.csr_matrix, dim: int, *, max_n: int) -> np.ndarray:
    N = L.shape[0]
    if dim <= 0:
        return np.zeros((N, 0), dtype=np.float32)
    if N > max_n:
        return np.zeros((N, dim), dtype=np.float32)
    k = min(dim + 1, N - 1)
    try:
        vals, vecs = spla.eigsh(L.astype(np.float64), k=k, which="SM")
        order = np.argsort(vals)
        vecs = vecs[:, order]
        feat = vecs[:, 1:dim + 1] if vecs.shape[1] > dim else vecs[:, :dim]
    except Exception:
        feat = np.zeros((N, dim), dtype=np.float64)
    if feat.shape[1] < dim:
        feat = np.pad(feat, ((0, 0), (0, dim - feat.shape[1])))
    return feat.astype(np.float32)


def observed_mask_vector(N: int, S: np.ndarray) -> np.ndarray:
    mask = np.zeros(N, dtype=np.float32)
    mask[np.asarray(S, dtype=int)] = 1.0
    return mask


def batch_tensors(
    X_batch: torch.Tensor,
    time_batch: torch.Tensor,
    obs_vec: torch.Tensor,
    device: torch.device,
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    X_batch = X_batch.to(device=device, dtype=torch.float32)
    time_batch = time_batch.to(device=device, dtype=torch.float32)
    b, w, n = X_batch.shape
    obs = obs_vec.to(device=device, dtype=torch.float32)[None, None, :, None].expand(b, w, n, 1)
    x = X_batch[:, :, :, None]
    x_obs = x * obs
    return x_obs, obs, time_batch


def masked_loss(pred: torch.Tensor, target: torch.Tensor, obs: torch.Tensor) -> torch.Tensor:
    missing = 1.0 - obs
    target = target[:, :, :, None]
    denom = missing.sum().clamp_min(1.0)
    return (((pred - target) ** 2) * missing).sum() / denom


@torch.no_grad()
def predict_full(
    model: Stage1MaskedSTTransformer,
    X_std: np.ndarray,
    time_feat: np.ndarray,
    S: np.ndarray,
    node_feat: torch.Tensor,
    graph_support: torch.Tensor | None,
    *,
    window: int,
    stride: int,
    batch_size: int,
    device: torch.device,
) -> tuple[np.ndarray, float]:
    model.eval()
    starts = make_starts(X_std.shape[0], window, stride)
    loader = DataLoader(WindowDataset(X_std, time_feat, starts, window), batch_size=batch_size, shuffle=False)
    N = X_std.shape[1]
    obs_vec_np = observed_mask_vector(N, S)
    obs_vec = torch.tensor(obs_vec_np, dtype=torch.float32)
    accum = np.zeros_like(X_std, dtype=np.float64)
    counts = np.zeros((X_std.shape[0], 1), dtype=np.float64)
    t0 = time.time()
    for Xb, Tb, starts_b in loader:
        x_obs, obs, time_b = batch_tensors(Xb, Tb, obs_vec, device)
        pred = model(x_obs, obs, time_b, node_feat, graph_support).detach().cpu().numpy()[..., 0]
        for i, start in enumerate(starts_b.numpy()):
            stop = int(start) + window
            accum[int(start):stop] += pred[i]
            counts[int(start):stop] += 1.0
    counts[counts == 0] = 1.0
    return (accum / counts).astype(np.float32), time.time() - t0


def error_metrics(true: np.ndarray, pred: np.ndarray, indices: np.ndarray) -> dict[str, float]:
    err = pred[:, indices] - true[:, indices]
    denom = np.maximum(np.abs(true[:, indices]), 1e-6)
    return {
        "mae": float(np.mean(np.abs(err))),
        "rmse": float(np.sqrt(np.mean(err ** 2))),
        "mape": float(np.mean(np.abs(err) / denom)),
    }


def r2_profile_metrics(true_centered: np.ndarray, pred_centered: np.ndarray, indices: np.ndarray) -> dict[str, float]:
    """Return complementary R2 summaries over a held-out node set.

    The existing primary metric is the unweighted mean of per-node R2 values.
    Median, pooled R2, and the negative-node fraction expose whether a low mean
    is a global failure or a tail-node effect.
    """
    indices = np.asarray(indices, dtype=int)
    if len(indices) == 0:
        return {"mean": 1.0, "median": 1.0, "pooled": 1.0, "frac_negative": 0.0}
    Xt = true_centered[:, indices]
    Ht = pred_centered[:, indices]
    ss_res = ((Xt - Ht) ** 2).sum(axis=0)
    ss_tot = (Xt ** 2).sum(axis=0) + 1e-12
    per_node = 1.0 - ss_res / ss_tot
    pooled = 1.0 - float(ss_res.sum()) / float(ss_tot.sum())
    return {
        "mean": float(per_node.mean()),
        "median": float(np.median(per_node)),
        "pooled": float(pooled),
        "frac_negative": float(np.mean(per_node < 0.0)),
    }


def inverse_transform_name(meta: dict) -> str:
    signal = str(meta.get("signal", "")).lower()
    if bool(meta.get("log1p", False)) or "log1p" in signal:
        metric = str(meta.get("metric", meta.get("signal", "signal")))
        if metric.lower().startswith("log1p(") and metric.endswith(")"):
            metric = metric[6:-1]
        return f"expm1_{metric}"
    return ""


def inverse_transform_signal(X: np.ndarray, transform: str) -> np.ndarray | None:
    if transform.startswith("expm1_"):
        return np.expm1(X)
    return None


def original_space_arrays(
    true_signal: np.ndarray,
    pred_signal: np.ndarray,
    train_signal: np.ndarray,
    transform: str,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, str]:
    true_original = inverse_transform_signal(true_signal, transform)
    pred_original = inverse_transform_signal(pred_signal, transform)
    train_original = inverse_transform_signal(train_signal, transform)
    if true_original is None or pred_original is None or train_original is None:
        return true_signal, pred_signal, train_signal.mean(axis=0, keepdims=True), "identity_signal"
    return true_original, pred_original, train_original.mean(axis=0, keepdims=True), transform


def evaluate_prediction(
    X_raw: np.ndarray,
    X_std_pred: np.ndarray,
    mean: np.ndarray,
    std: np.ndarray,
    S: np.ndarray,
    *,
    X_train_raw: np.ndarray | None = None,
    inverse_transform: str = "",
) -> dict[str, float]:
    notS = np.setdiff1d(np.arange(X_raw.shape[1]), np.asarray(S, dtype=int))
    X_centered = X_raw - mean
    pred_centered = X_std_pred * std
    pred_raw = pred_centered + mean
    r2_profile = r2_profile_metrics(X_centered, pred_centered, notS)
    r2_all = reconstruction_r2(X_centered, pred_centered)
    err_main = error_metrics(X_raw, pred_raw, notS)
    physical_true = inverse_transform_signal(X_raw, inverse_transform)
    physical_pred = inverse_transform_signal(pred_raw, inverse_transform)
    if physical_true is not None and physical_pred is not None:
        err_physical = error_metrics(physical_true, physical_pred, notS)
        err_original = err_physical
        original_transform = inverse_transform
    else:
        err_physical = {"mae": np.nan, "rmse": np.nan, "mape": np.nan}
        err_original = err_main
        original_transform = "identity_signal"
    train_for_original = X_train_raw if X_train_raw is not None else mean
    true_original, pred_original, original_mean, _ = original_space_arrays(
        X_raw, pred_raw, train_for_original, inverse_transform
    )
    original_r2_profile = r2_profile_metrics(
        true_original - original_mean,
        pred_original - original_mean,
        notS,
    )
    original_r2_all = reconstruction_r2(true_original - original_mean, pred_original - original_mean)
    return {
        "r2_unsel": r2_profile["mean"],
        "r2_all": r2_all,
        "r2_median_unsel": r2_profile["median"],
        "r2_pooled_unsel": r2_profile["pooled"],
        "frac_r2_negative_unsel": r2_profile["frac_negative"],
        "r2_original_unsel": original_r2_profile["mean"],
        "r2_original_all": original_r2_all,
        "r2_original_median_unsel": original_r2_profile["median"],
        "r2_original_pooled_unsel": original_r2_profile["pooled"],
        "frac_r2_original_negative_unsel": original_r2_profile["frac_negative"],
        "mae": err_main["mae"],
        "rmse": err_main["rmse"],
        "mape": err_main["mape"],
        "mae_physical": float(err_physical["mae"]),
        "rmse_physical": float(err_physical["rmse"]),
        "mape_physical": float(err_physical["mape"]),
        "mae_original": float(err_original["mae"]),
        "rmse_original": float(err_original["rmse"]),
        "mape_original": float(err_original["mape"]),
        "original_transform": original_transform,
    }


def train_one(
    X_train_std: np.ndarray,
    X_val_raw: np.ndarray,
    X_val_std: np.ndarray,
    time_train: np.ndarray,
    time_val: np.ndarray,
    S: np.ndarray,
    node_feat_np: np.ndarray,
    support_np: sp.csr_matrix | None,
    mean: np.ndarray,
    std: np.ndarray,
    args: argparse.Namespace,
    ckpt_path: Path,
) -> tuple[Stage1MaskedSTTransformer, dict[str, float]]:
    device = torch.device(args.device)
    node_feat = torch.tensor(node_feat_np, dtype=torch.float32, device=device)
    graph_support = None
    if support_np is not None:
        graph_support = scipy_to_torch_sparse(support_np, device)

    model = Stage1MaskedSTTransformer(
        time_dim=time_train.shape[1],
        node_dim=node_feat_np.shape[1],
        d_model=args.d_model,
        n_heads=args.n_heads,
        n_layers=args.n_layers,
        d_ff=args.d_ff,
        dropout=args.dropout,
        use_graph=(support_np is not None),
    ).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    starts = make_starts(X_train_std.shape[0], args.window, args.train_stride)
    loader = DataLoader(
        WindowDataset(X_train_std, time_train, starts, args.window),
        batch_size=args.batch_size,
        shuffle=True,
        drop_last=False,
    )
    obs_vec = torch.tensor(observed_mask_vector(X_train_std.shape[1], S), dtype=torch.float32)
    best_val = -np.inf
    best_epoch = 0
    no_improve = 0
    ckpt_path.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    for epoch in range(1, args.epochs + 1):
        model.train()
        losses: list[float] = []
        for Xb, Tb, _ in loader:
            x_obs, obs, time_b = batch_tensors(Xb, Tb, obs_vec, device)
            target = Xb.to(device=device, dtype=torch.float32)
            pred = model(x_obs, obs, time_b, node_feat, graph_support)
            loss = masked_loss(pred, target, obs)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), args.grad_clip)
            opt.step()
            losses.append(float(loss.detach().cpu()))

        if epoch == 1 or epoch % args.val_every == 0 or epoch == args.epochs:
            val_pred, _ = predict_full(
                model, X_val_std, time_val, S, node_feat, graph_support,
                window=args.window,
                stride=args.eval_stride,
                batch_size=args.batch_size,
                device=device,
            )
            val_metrics = evaluate_prediction(X_val_raw, val_pred, mean, std, S)
            val_r2 = val_metrics["r2_unsel"]
            print(
                f"      epoch={epoch} train_loss={np.mean(losses):.5f} "
                f"val_r2_unsel={val_r2:.4f}",
                flush=True,
            )
            if val_r2 > best_val:
                best_val = float(val_r2)
                best_epoch = int(epoch)
                no_improve = 0
                torch.save({
                    "model_state": model.state_dict(),
                    "best_val_r2_unsel": best_val,
                    "best_epoch": best_epoch,
                    "node_feat_np": node_feat_np.astype(np.float32, copy=False),
                    "graph_support_csr": pack_csr(support_np),
                }, ckpt_path)
            else:
                no_improve += args.val_every
                if no_improve >= args.patience:
                    break

    if ckpt_path.exists():
        saved = torch.load(ckpt_path, map_location=device)
        model.load_state_dict(saved["model_state"])
    train_seconds = time.time() - t0
    params = sum(p.numel() for p in model.parameters())
    return model, {
        "best_val_r2_unsel": best_val,
        "best_epoch": best_epoch,
        "train_seconds": train_seconds,
        "params": int(params),
    }


def node_feature_mode(dim: int, N: int, max_n: int) -> str:
    if dim <= 0:
        return "none"
    if N > max_n:
        return "zero_large_n"
    return "stage1_spectral"


def safe_token(text: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in str(text)).strip("_") or "default"


def result_key(
    cache_name: str,
    scale_id: str,
    method: str,
    seed: int,
    k: int,
    graph_mode: str,
    node_dim: int,
    stage1_subset: str,
    graph_prior_contract: str,
    graph_fingerprint: str,
    selection_fingerprint: str,
) -> tuple[str, str, str, str, int, str, int, str, str, str, str]:
    return (
        cache_name, scale_id, method, s2.normalize_seed_key(seed), int(k),
        graph_mode, int(node_dim), str(stage1_subset), graph_prior_contract,
        graph_fingerprint, selection_fingerprint,
    )


def run_one_scale(scale_id: str, args: argparse.Namespace, out_path: Path, completed: set) -> list[dict]:
    registry = read_registry(args.registry)
    cache_path = cache_for_scale(scale_id, registry)
    cache = s2.load_cache(cache_path)
    signal_key = "X_raw" if "X_raw" in cache else "X"
    X_raw_all = np.asarray(cache[signal_key], dtype=np.float64)
    raw_dates = cache.get("dates", pd.RangeIndex(X_raw_all.shape[0]))
    dates = pd.DatetimeIndex(raw_dates) if not isinstance(raw_dates, pd.RangeIndex) else raw_dates
    meta = cache.get("meta", {})
    inverse_transform = inverse_transform_name(meta)
    T, N = X_raw_all.shape
    split = gr.split_threeway(scale_id, dates, T)

    X_train_raw = X_raw_all[split.train]
    mean = X_train_raw.mean(axis=0, keepdims=True)
    std = X_train_raw.std(axis=0, keepdims=True)
    std = np.maximum(std, 1e-6)
    X_train_std = ((X_train_raw - mean) / std).astype(np.float32)
    X_val_raw = X_raw_all[split.val]
    X_test_raw = X_raw_all[split.test]
    X_val_std = ((X_val_raw - mean) / std).astype(np.float32)
    X_test_std = ((X_test_raw - mean) / std).astype(np.float32)
    time_all = time_features(dates, T)
    time_train = time_all[split.train]
    time_val = time_all[split.val]
    time_test = time_all[split.test]

    Sigma_train = s2.train_covariance(X_train_std, ridge=0.0)
    prior = gr.load_stage1_prior(
        cache,
        cache_path,
        scale_id,
        split,
        dates,
        registry.get(scale_id, {}),
        args,
    )
    support_np = None if args.graph_mode == "none" else stage1_support_from_laplacian(prior.L, topk=args.graph_topk)
    node_feat_np = spectral_node_features(prior.L, args.node_embedding_dim, max_n=args.max_eig_n)
    k_grid = sorted(set(max(1, min(N - 1, int(round(N * f)))) for f in args.k_frac))
    k_max = max(k_grid)

    print(
        f"\n=== nonlinear pilot {scale_id} | {cache_path.name} ===\n"
        f"  shape: T={T}, N={N}; split={split.mode} {split.spec}; "
        f"train={len(split.train)}, val={len(split.val)}, test={len(split.test)}; "
        f"k_grid={k_grid}; method={args.selection_method}; graph_mode={args.graph_mode}; "
        f"prior={prior.subset}",
        flush=True,
    )

    rows: list[dict] = []
    for seed in args.seed:
        set_seed(int(seed))
        S_full, selection_ckpt, _elapsed = gr.select_or_resume(
            cache, cache_path, X_train_std, Sigma_train, split, prior, k_max,
            args.selection_method, str(seed), args
        )
        for k in k_grid:
            S = np.asarray(S_full[:k], dtype=int)
            selected_fingerprint = gr.selection_fingerprint(S)
            key = result_key(
                cache_path.name, scale_id, args.selection_method, int(seed), k,
                args.graph_mode, args.node_embedding_dim, prior.subset,
                prior.contract, prior.graph_fingerprint, selected_fingerprint,
            )
            if key in completed and not args.force:
                print(f"  skip completed seed={seed} k={k} graph_mode={args.graph_mode}", flush=True)
                continue
            ckpt_name = (
                f"{scale_id}__{args.selection_method}__k{k}__seed{seed}__"
                f"graph{args.graph_mode}__node{args.node_embedding_dim}__"
                f"prior{safe_token(prior.subset)}__w{args.window}__d{args.d_model}.pt"
            )
            ckpt_path = args.out_dir / "model_checkpoints" / ckpt_name
            print(f"  training seed={seed} k={k} graph_mode={args.graph_mode}", flush=True)
            model, info = train_one(
                X_train_std, X_val_raw, X_val_std, time_train, time_val, S,
                node_feat_np, support_np, mean, std, args, ckpt_path
            )
            device = torch.device(args.device)
            node_feat_t = torch.tensor(node_feat_np, dtype=torch.float32, device=device)
            support_t = None if support_np is None else scipy_to_torch_sparse(support_np, device)
            test_pred, inference_seconds = predict_full(
                model, X_test_std, time_test, S, node_feat_t, support_t,
                window=args.window,
                stride=args.eval_stride,
                batch_size=args.batch_size,
                device=device,
            )
            test_metrics = evaluate_prediction(
                X_test_raw, test_pred, mean, std, S,
                X_train_raw=X_train_raw,
                inverse_transform=inverse_transform,
            )

            X_linear_test = blue_reconstruct(X_test_std, S, Sigma=Sigma_train, ridge=args.linear_ridge)
            linear_metrics = evaluate_prediction(
                X_test_raw, X_linear_test, mean, std, S,
                X_train_raw=X_train_raw,
                inverse_transform=inverse_transform,
            )

            row = {
                "cache": cache_path.name,
                "system": meta.get("system", registry.get(scale_id, {}).get("system", "?")),
                "scale_id": scale_id,
                "scope": meta.get("scope", registry.get(scale_id, {}).get("spatial_scope", "-")),
                "N": N,
                "T_total": T,
                "signal_key": signal_key,
                "split_mode": split.mode,
                "split_spec": split.spec,
                "T_train": len(split.train),
                "T_val": len(split.val),
                "T_test": len(split.test),
                "selection_method": args.selection_method,
                "seed": int(seed),
                "k": int(k),
                "k_frac": k / N,
                "graph_mode": args.graph_mode,
                "stage1_source": prior.source,
                "stage1_epsilon": prior.epsilon,
                "stage1_subset": prior.subset,
                "stage1_omega": prior.omega,
                "stage1_rho": prior.rho,
                "stage1_k_star": prior.k_star,
                "graph_prior_contract": prior.contract,
                "graph_fingerprint": prior.graph_fingerprint,
                "selection_fingerprint": selected_fingerprint,
                "node_embedding_dim": args.node_embedding_dim,
                "graph_topk": args.graph_topk if support_np is not None else 0,
                "node_feature_mode": node_feature_mode(args.node_embedding_dim, N, args.max_eig_n),
                "selection_path": str(selection_ckpt.relative_to(REPO_ROOT)) if selection_ckpt.is_relative_to(REPO_ROOT) else str(selection_ckpt),
                "metric_inverse_transform": inverse_transform,
                "window": args.window,
                "train_stride": args.train_stride,
                "eval_stride": args.eval_stride,
                "d_model": args.d_model,
                "n_layers": args.n_layers,
                "n_heads": args.n_heads,
                "epochs": args.epochs,
                "best_epoch": info["best_epoch"],
                "best_val_r2_unsel": info["best_val_r2_unsel"],
                "test_r2_nonlinear_unsel": test_metrics["r2_unsel"],
                "test_r2_nonlinear_all": test_metrics["r2_all"],
                "test_r2_nonlinear_median_unsel": test_metrics["r2_median_unsel"],
                "test_r2_nonlinear_pooled_unsel": test_metrics["r2_pooled_unsel"],
                "test_frac_r2_negative_nonlinear_unsel": test_metrics["frac_r2_negative_unsel"],
                "test_r2_original_nonlinear_unsel": test_metrics["r2_original_unsel"],
                "test_r2_original_nonlinear_all": test_metrics["r2_original_all"],
                "test_r2_original_nonlinear_median_unsel": test_metrics["r2_original_median_unsel"],
                "test_r2_original_nonlinear_pooled_unsel": test_metrics["r2_original_pooled_unsel"],
                "test_frac_r2_original_negative_nonlinear_unsel": test_metrics["frac_r2_original_negative_unsel"],
                "test_mae_unsel": test_metrics["mae"],
                "test_rmse_unsel": test_metrics["rmse"],
                "test_mape_unsel": test_metrics["mape"],
                "test_mae_physical_unsel": test_metrics["mae_physical"],
                "test_rmse_physical_unsel": test_metrics["rmse_physical"],
                "test_mape_physical_unsel": test_metrics["mape_physical"],
                "test_mae_original_unsel": test_metrics["mae_original"],
                "test_rmse_original_unsel": test_metrics["rmse_original"],
                "test_mape_original_unsel": test_metrics["mape_original"],
                "original_metric_transform": test_metrics["original_transform"],
                "test_r2_linear_unsel": linear_metrics["r2_unsel"],
                "test_r2_linear_all": linear_metrics["r2_all"],
                "test_r2_linear_median_unsel": linear_metrics["r2_median_unsel"],
                "test_r2_linear_pooled_unsel": linear_metrics["r2_pooled_unsel"],
                "test_frac_r2_negative_linear_unsel": linear_metrics["frac_r2_negative_unsel"],
                "test_r2_original_linear_unsel": linear_metrics["r2_original_unsel"],
                "test_r2_original_linear_all": linear_metrics["r2_original_all"],
                "test_r2_original_linear_median_unsel": linear_metrics["r2_original_median_unsel"],
                "test_r2_original_linear_pooled_unsel": linear_metrics["r2_original_pooled_unsel"],
                "test_frac_r2_original_negative_linear_unsel": linear_metrics["frac_r2_original_negative_unsel"],
                "test_mae_linear_unsel": linear_metrics["mae"],
                "test_rmse_linear_unsel": linear_metrics["rmse"],
                "test_mape_linear_unsel": linear_metrics["mape"],
                "test_mae_linear_physical_unsel": linear_metrics["mae_physical"],
                "test_rmse_linear_physical_unsel": linear_metrics["rmse_physical"],
                "test_mape_linear_physical_unsel": linear_metrics["mape_physical"],
                "test_mae_linear_original_unsel": linear_metrics["mae_original"],
                "test_rmse_linear_original_unsel": linear_metrics["rmse_original"],
                "test_mape_linear_original_unsel": linear_metrics["mape_original"],
                "delta_nonlinear_minus_linear": test_metrics["r2_unsel"] - linear_metrics["r2_unsel"],
                "train_seconds": info["train_seconds"],
                "inference_seconds": inference_seconds,
                "params": info["params"],
                "checkpoint_path": str(ckpt_path.relative_to(REPO_ROOT)) if ckpt_path.is_relative_to(REPO_ROOT) else str(ckpt_path),
            }
            append_rows(out_path, [row])
            completed.add(key)
            rows.append(row)
            print(
                f"    saved seed={seed} k={k} val={info['best_val_r2_unsel']:.4f} "
                f"test_nonlinear={test_metrics['r2_unsel']:.4f} "
                f"test_linear={linear_metrics['r2_unsel']:.4f}",
                flush=True,
            )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scale-id", action="append", default=None)
    parser.add_argument("--selection-method", default="stage1_guided_gsp_qr", choices=["stage1_guided_gsp_qr", "gsp_qr", "mi_greedy", "random"])
    parser.add_argument("--k-frac", nargs="+", type=float, default=[0.20])
    parser.add_argument("--graph-mode", choices=["none", "stage1"], default="stage1")
    parser.add_argument("--seed", nargs="+", type=int, default=[0])
    parser.add_argument("--window", type=int, default=48)
    parser.add_argument("--train-stride", type=int, default=24)
    parser.add_argument("--eval-stride", type=int, default=48)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--patience", type=int, default=10)
    parser.add_argument("--val-every", type=int, default=1)
    parser.add_argument("--d-model", type=int, default=64)
    parser.add_argument("--n-layers", type=int, default=2)
    parser.add_argument("--n-heads", type=int, default=4)
    parser.add_argument("--d-ff", type=int, default=128)
    parser.add_argument("--dropout", type=float, default=0.1)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--weight-decay", type=float, default=1e-4)
    parser.add_argument("--grad-clip", type=float, default=1.0)
    parser.add_argument("--linear-ridge", type=float, default=1e-6)
    parser.add_argument("--stage1-epsilon", type=float, default=0.05)
    parser.add_argument("--stage1-k-factor", type=float, default=1.0)
    parser.add_argument("--layer5-collapse", choices=["stable", "mean", "persistence"], default="stable")
    parser.add_argument("--min-bandwidth", type=int, default=32)
    parser.add_argument("--gsp-graph-k", type=int, default=4)
    parser.add_argument("--node-embedding-dim", type=int, default=8)
    parser.add_argument("--max-eig-n", type=int, default=6000)
    parser.add_argument("--graph-topk", type=int, default=12)
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--out", default="stage2_masked_st_transformer_pilot.csv")
    parser.add_argument("--checkpoint-dir", type=Path, default=None)
    parser.add_argument("--stage1-selection-checkpoint-dir", type=Path, default=STAGE1_SELECTION_CHECKPOINT_DIR)
    parser.add_argument("--registry", type=Path, default=REGISTRY)
    parser.add_argument(
        "--graph-prior-contract",
        choices=["train_only_v1", "legacy_full_window"],
        default="train_only_v1",
    )
    parser.add_argument("--train-graph-dir", type=Path, default=gr.train_prior.DEFAULT_ARTIFACT_ROOT)
    parser.add_argument("--train-stage1-l5-summary", type=Path, default=gr.TRAIN_STAGE1_L5_SUMMARY)
    parser.add_argument("--train-stage1-l5-all-configs", type=Path, default=gr.TRAIN_STAGE1_L5_ALL_CONFIGS)
    parser.add_argument("--stage1-l5-summary", type=Path, default=STAGE1_L5_SUMMARY)
    parser.add_argument("--stage1-l5-all-configs", type=Path, default=gr.STAGE1_L5_ALL_CONFIGS)
    parser.add_argument("--stage1-subset-override", default=None)
    parser.add_argument("--stage1-omega-override", type=float, default=None)
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-tqdm", action="store_true")
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.checkpoint_dir is None:
        args.checkpoint_dir = args.out_dir / "selection_checkpoints"
    args.checkpoint_dir.mkdir(parents=True, exist_ok=True)
    out_path = args.out_dir / args.out
    completed = set() if args.force else existing_completed(out_path)
    scale_ids = args.scale_id or ["pems_d4_all_mainline_L1"]

    print(f"output: {out_path}", flush=True)
    print(f"completed rows: {len(completed)}", flush=True)
    print(f"scale_ids: {scale_ids}", flush=True)
    print(f"device: {args.device}", flush=True)
    if args.dry_run:
        print("dry-run only; no training will be launched", flush=True)

    all_rows: list[dict] = []
    for scale_id in scale_ids:
        if args.dry_run:
            registry = read_registry(args.registry)
            cache_path = cache_for_scale(scale_id, registry)
            cache = s2.load_cache(cache_path)
            N = np.asarray(cache["X_raw"] if "X_raw" in cache else cache["X"]).shape[1]
            k_grid = sorted(set(max(1, min(N - 1, int(round(N * f)))) for f in args.k_frac))
            print(f"  DRY RUN {scale_id}: N={N} k_grid={k_grid} graph_mode={args.graph_mode}", flush=True)
            continue
        all_rows.extend(run_one_scale(scale_id, args, out_path, completed))
    print(f"done; new rows this run: {len(all_rows)}; output={out_path}", flush=True)


if __name__ == "__main__":
    main()
