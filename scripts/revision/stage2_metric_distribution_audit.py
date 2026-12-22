"""Audit Stage 2 reconstruction metrics at node level.

This script recomputes complementary held-out metrics from saved Stage 2
outputs:

* mean per-node R2, median per-node R2, pooled R2;
* fraction of reconstructed nodes with R2 < 0;
* signal-space and original-space MAE/RMSE/MAPE;
* per-node R2 tables plus histogram/CDF figures.

It is intentionally read-only with respect to model training. Transformer rows
require saved checkpoints; linear/BLUE rows can be recomputed from the selected
sensor checkpoint and train covariance.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.sparse as sp
import torch

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
for p in (REPO_ROOT, SCRIPT_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import stage2_graph_regularized_reconstruction as gr
import stage2_masked_st_transformer as st
import stage2_temporal_split as s2

from sensingcompress.nn.masked_st_transformer import Stage1MaskedSTTransformer
from sensingcompress.selection.reconstruction import blue_reconstruct


DEFAULT_RESULTS = [
    REPO_ROOT / "figures" / "revision" / "stage2_masked_st_transformer" / "stage2_masked_st_transformer_current5_true_none.csv",
    REPO_ROOT / "figures" / "revision" / "stage2_masked_st_transformer" / "stage2_masked_st_transformer_pems_l5_decoder_ablation.csv",
    REPO_ROOT / "figures" / "revision" / "stage2_masked_st_transformer" / "stage2_masked_st_transformer_remaining4_unified.csv",
    REPO_ROOT / "figures" / "revision" / "stage2_masked_st_transformer" / "stage2_masked_st_transformer_webtris_l1.csv",
]

GENERAL_STAGE1_L5_SUMMARY = REPO_ROOT / "figures" / "revision" / "stage1_l5_ablation" / "stage1_l5_ablation_best_summary.csv"
GENERAL_STAGE1_L5_ALL_CONFIGS = REPO_ROOT / "figures" / "revision" / "stage1_l5_ablation" / "stage1_l5_ablation_all_configs.csv"


def clean_optional(value) -> str | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except TypeError:
        pass
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null", "na", "from_previous_5system_runs"}:
        return None
    return text


def numeric_optional(value) -> float | None:
    text = clean_optional(value)
    if text is None:
        return None
    return float(text)


def existing_candidates(*paths: Path | None) -> list[Path]:
    out: list[Path] = []
    seen: set[str] = set()
    for path in paths:
        if path is None:
            continue
        p = path if path.is_absolute() else REPO_ROOT / path
        key = str(p.resolve()) if p.exists() else str(p)
        if p.exists() and key not in seen:
            out.append(p)
            seen.add(key)
    return out


def csv_contains_scale(path: Path, scale_id: str) -> bool:
    try:
        df = pd.read_csv(path, usecols=["scale_id"])
    except Exception:
        return False
    return bool((df["scale_id"].astype(str) == scale_id).any())


def resolve_stage1_l5_paths(scale_id: str, args: argparse.Namespace) -> tuple[Path, Path]:
    summary_candidates = existing_candidates(
        args.stage1_l5_summary,
        GENERAL_STAGE1_L5_SUMMARY,
        gr.STAGE1_L5_SUMMARY,
    )
    all_config_candidates = existing_candidates(
        args.stage1_l5_all_configs,
        GENERAL_STAGE1_L5_ALL_CONFIGS,
        gr.STAGE1_L5_ALL_CONFIGS,
    )
    summary_path = next((p for p in summary_candidates if csv_contains_scale(p, scale_id)), None)
    all_configs_path = next((p for p in all_config_candidates if csv_contains_scale(p, scale_id)), None)
    if summary_path is None:
        tried = ", ".join(str(p) for p in summary_candidates) or "<none>"
        raise KeyError(f"Stage1 L5 summary for {scale_id} not found in: {tried}")
    if all_configs_path is None:
        tried = ", ".join(str(p) for p in all_config_candidates) or "<none>"
        raise KeyError(f"Stage1 L5 all-configs for {scale_id} not found in: {tried}")
    return summary_path, all_configs_path


def read_results(paths: list[Path]) -> pd.DataFrame:
    frames = []
    for path in paths:
        if not path.exists() or path.stat().st_size == 0:
            print(f"skip missing/empty result file: {path}", flush=True)
            continue
        df = pd.read_csv(path)
        df["result_file"] = str(path.relative_to(REPO_ROOT) if path.is_relative_to(REPO_ROOT) else path)
        frames.append(df)
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True, sort=False)


def method_label(row: pd.Series, *, linear: bool = False) -> str:
    if linear:
        return "Linear/BLUE"
    graph_mode = str(row.get("graph_mode", ""))
    node_dim = int(float(row.get("node_embedding_dim", 0) or 0))
    if graph_mode == "stage1":
        return "Transformer + Stage1 graph"
    if graph_mode == "none" and node_dim > 0:
        return "Transformer spectral-only"
    if graph_mode == "none":
        return "Transformer true-none"
    return f"Transformer {graph_mode} node{node_dim}"


def original_transform_name(cache: dict) -> str:
    return st.inverse_transform_name(cache.get("meta", {}))


def to_original(X_signal: np.ndarray, transform: str) -> np.ndarray:
    X = st.inverse_transform_signal(X_signal, transform)
    if X is None:
        return X_signal
    return X


def node_metric_table(
    true_signal: np.ndarray,
    pred_signal: np.ndarray,
    mean_signal: np.ndarray,
    train_signal: np.ndarray,
    selected: np.ndarray,
    *,
    original_transform: str,
    scale_id: str,
    method: str,
    seed: int | str,
    k: int,
) -> tuple[pd.DataFrame, dict[str, float]]:
    N = true_signal.shape[1]
    S = np.asarray(selected, dtype=int)
    notS = np.setdiff1d(np.arange(N), S)
    Xt = true_signal[:, notS] - mean_signal[:, notS]
    Ht = pred_signal[:, notS] - mean_signal[:, notS]
    ss_res = ((Xt - Ht) ** 2).sum(axis=0)
    ss_tot = (Xt ** 2).sum(axis=0) + 1e-12
    r2 = 1.0 - ss_res / ss_tot

    err_signal = pred_signal[:, notS] - true_signal[:, notS]
    true_original = to_original(true_signal[:, notS], original_transform)
    pred_original = to_original(pred_signal[:, notS], original_transform)
    train_original_mean = to_original(train_signal, original_transform).mean(axis=0, keepdims=True)
    Ot = true_original - train_original_mean[:, notS]
    Oh = pred_original - train_original_mean[:, notS]
    ss_res_original = ((Ot - Oh) ** 2).sum(axis=0)
    ss_tot_original = (Ot ** 2).sum(axis=0) + 1e-12
    r2_original = 1.0 - ss_res_original / ss_tot_original
    err_original = pred_original - true_original
    denom_original = np.maximum(np.abs(true_original), 1e-6)

    node_df = pd.DataFrame({
        "scale_id": scale_id,
        "method": method,
        "seed": seed,
        "k": int(k),
        "node_index": notS.astype(int),
        "r2_node": r2.astype(float),
        "r2_signal_node": r2.astype(float),
        "r2_original_node": r2_original.astype(float),
        "ss_res": ss_res.astype(float),
        "ss_tot": ss_tot.astype(float),
        "ss_res_original": ss_res_original.astype(float),
        "ss_tot_original": ss_tot_original.astype(float),
        "mae_signal_node": np.mean(np.abs(err_signal), axis=0),
        "rmse_signal_node": np.sqrt(np.mean(err_signal ** 2, axis=0)),
        "mae_original_node": np.mean(np.abs(err_original), axis=0),
        "rmse_original_node": np.sqrt(np.mean(err_original ** 2, axis=0)),
    })
    pooled = 1.0 - float(ss_res.sum()) / float(ss_tot.sum())
    pooled_original = 1.0 - float(ss_res_original.sum()) / float(ss_tot_original.sum())
    summary = {
        "scale_id": scale_id,
        "method": method,
        "seed": seed,
        "k": int(k),
        "n_reconstructed": int(len(notS)),
        "r2_mean_per_node": float(np.mean(r2)),
        "r2_median_node": float(np.median(r2)),
        "r2_pooled": float(pooled),
        "frac_r2_negative": float(np.mean(r2 < 0.0)),
        "r2_signal_mean_per_node": float(np.mean(r2)),
        "r2_signal_median_node": float(np.median(r2)),
        "r2_signal_pooled": float(pooled),
        "frac_r2_signal_negative": float(np.mean(r2 < 0.0)),
        "r2_original_mean_per_node": float(np.mean(r2_original)),
        "r2_original_median_node": float(np.median(r2_original)),
        "r2_original_pooled": float(pooled_original),
        "frac_r2_original_negative": float(np.mean(r2_original < 0.0)),
        "r2_q01": float(np.quantile(r2, 0.01)),
        "r2_q05": float(np.quantile(r2, 0.05)),
        "r2_q25": float(np.quantile(r2, 0.25)),
        "r2_q75": float(np.quantile(r2, 0.75)),
        "r2_q95": float(np.quantile(r2, 0.95)),
        "r2_q99": float(np.quantile(r2, 0.99)),
        "r2_original_q01": float(np.quantile(r2_original, 0.01)),
        "r2_original_q05": float(np.quantile(r2_original, 0.05)),
        "r2_original_q25": float(np.quantile(r2_original, 0.25)),
        "r2_original_q75": float(np.quantile(r2_original, 0.75)),
        "r2_original_q95": float(np.quantile(r2_original, 0.95)),
        "r2_original_q99": float(np.quantile(r2_original, 0.99)),
        "mae_signal": float(np.mean(np.abs(err_signal))),
        "rmse_signal": float(np.sqrt(np.mean(err_signal ** 2))),
        "mae_original": float(np.mean(np.abs(err_original))),
        "rmse_original": float(np.sqrt(np.mean(err_original ** 2))),
        "mape_original": float(np.mean(np.abs(err_original) / denom_original)),
        "original_transform": original_transform or "identity_signal",
    }
    return node_df, summary


def plot_distribution(node_df: pd.DataFrame, out_dir: Path, *, r2_min: float, r2_max: float) -> None:
    import matplotlib.pyplot as plt

    try:
        from scipy.stats import gaussian_kde
    except Exception:  # pragma: no cover - optional diagnostic fit
        gaussian_kde = None

    out_dir.mkdir(parents=True, exist_ok=True)
    for (scale_id, method), sub in node_df.groupby(["scale_id", "method"], sort=True):
        safe_method = "".join(ch if ch.isalnum() else "_" for ch in method).strip("_")
        safe_scale = "".join(ch if ch.isalnum() else "_" for ch in scale_id).strip("_")
        for space, column in (("signal", "r2_signal_node"), ("original", "r2_original_node")):
            if column not in sub.columns:
                continue
            values = sub[column].to_numpy(dtype=float)
            values = values[np.isfinite(values)]
            if values.size == 0:
                continue
            clipped = np.clip(values, r2_min, r2_max)
            xs = np.linspace(r2_min, r2_max, 400)

            fig, ax = plt.subplots(figsize=(5.2, 3.4))
            ax.hist(clipped, bins=60, density=True, alpha=0.45, color="#4c78a8", label="Empirical histogram")
            if gaussian_kde is not None and np.unique(clipped).size > 3:
                kde = gaussian_kde(clipped)
                ax.plot(xs, kde(xs), color="#d62728", lw=1.8, label="KDE fit")
            ax.axvline(0, color="#333333", lw=1.0, ls="--")
            ax.set_xlabel(f"Per-node R2 ({space} space)")
            ax.set_ylabel("Density")
            ax.set_title(f"{scale_id} | {method}")
            ax.legend(frameon=False, fontsize=8)
            fig.tight_layout()
            fig.savefig(out_dir / f"{safe_scale}__{safe_method}__{space}_r2_hist.png", dpi=240)
            plt.close(fig)

            sorted_vals = np.sort(clipped)
            ecdf = np.arange(1, len(sorted_vals) + 1) / len(sorted_vals)
            fig, ax = plt.subplots(figsize=(5.2, 3.4))
            ax.plot(sorted_vals, ecdf, color="#4c78a8", lw=1.8, label="Empirical CDF")
            if gaussian_kde is not None and np.unique(clipped).size > 3:
                kde = gaussian_kde(clipped)
                pdf = kde(xs)
                cdf = np.cumsum(pdf)
                cdf = cdf / cdf[-1]
                ax.plot(xs, cdf, color="#d62728", lw=1.6, label="KDE-implied CDF")
            ax.axvline(0, color="#333333", lw=1.0, ls="--")
            ax.set_xlabel(f"Per-node R2 ({space} space)")
            ax.set_ylabel("Cumulative probability")
            ax.set_title(f"{scale_id} | {method}")
            ax.legend(frameon=False, fontsize=8)
            fig.tight_layout()
            fig.savefig(out_dir / f"{safe_scale}__{safe_method}__{space}_r2_cdf.png", dpi=240)
            plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, nargs="*", default=DEFAULT_RESULTS)
    parser.add_argument("--scale-id", action="append", default=None)
    parser.add_argument("--include-linear", action="store_true")
    parser.add_argument("--include-transformer", action="store_true")
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "figures" / "revision" / "stage2_metric_diagnostics")
    parser.add_argument("--stage1-l5-summary", type=Path, default=None)
    parser.add_argument("--stage1-l5-all-configs", type=Path, default=None)
    parser.add_argument("--stage1-subset-override", default=None)
    parser.add_argument("--stage1-omega-override", type=float, default=None)
    parser.add_argument("--r2-plot-min", type=float, default=-5.0)
    parser.add_argument("--r2-plot-max", type=float, default=1.05)
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args()

    if not args.include_linear and not args.include_transformer:
        args.include_linear = True
        args.include_transformer = True

    df = read_results([p if p.is_absolute() else REPO_ROOT / p for p in args.results])
    if df.empty:
        print("no result rows found", flush=True)
        return 1
    if args.scale_id:
        df = df[df["scale_id"].isin(args.scale_id)].copy()
    if "selection_path" not in df.columns:
        raise ValueError("result rows need selection_path; use raw Stage2 CSVs rather than condensed summary tables")

    registry = st.read_registry()
    node_frames: list[pd.DataFrame] = []
    summaries: list[dict[str, float]] = []
    device = torch.device(args.device)

    for _, row in df.iterrows():
        scale_id = str(row["scale_id"])
        cache_path = st.cache_for_scale(scale_id, registry)
        cache = s2.load_cache(cache_path)
        signal_key = "X_raw" if "X_raw" in cache else "X"
        X_all = np.asarray(cache[signal_key], dtype=np.float64)
        dates_raw = cache.get("dates", pd.RangeIndex(X_all.shape[0]))
        dates = pd.DatetimeIndex(dates_raw) if not isinstance(dates_raw, pd.RangeIndex) else dates_raw
        split = gr.split_threeway(scale_id, dates, X_all.shape[0])
        X_train = X_all[split.train]
        X_test = X_all[split.test]
        mean = X_train.mean(axis=0, keepdims=True)
        std = np.maximum(X_train.std(axis=0, keepdims=True), 1e-6)
        X_train_std = ((X_train - mean) / std).astype(np.float32)
        X_test_std = ((X_test - mean) / std).astype(np.float32)
        Sigma_train = s2.train_covariance(X_train_std, ridge=0.0)
        S_full = np.load(REPO_ROOT / str(row["selection_path"]), allow_pickle=True)["S_full"].astype(int)
        k = int(row["k"])
        S = S_full[:k]
        transform = original_transform_name(cache)

        if args.include_linear:
            linear_pred_std = blue_reconstruct(X_test_std, S, Sigma=Sigma_train, ridge=1e-6)
            linear_pred_signal = linear_pred_std * std + mean
            node_df, summary = node_metric_table(
                X_test, linear_pred_signal, mean, X_train, S,
                original_transform=transform, scale_id=scale_id,
                method="Linear/BLUE", seed=int(row.get("seed", 0)), k=k,
            )
            node_frames.append(node_df)
            summaries.append(summary)

        if args.include_transformer:
            ckpt = REPO_ROOT / str(row.get("checkpoint_path", ""))
            if not ckpt.exists():
                print(f"skip transformer missing checkpoint: {ckpt}", flush=True)
                continue
            graph_mode = str(row.get("graph_mode", ""))
            node_dim = int(float(row.get("node_embedding_dim", 0) or 0))
            summary_path, all_configs_path = resolve_stage1_l5_paths(scale_id, args)
            subset_override = clean_optional(args.stage1_subset_override) or clean_optional(row.get("stage1_subset"))
            omega_override = args.stage1_omega_override
            if omega_override is None:
                omega_override = numeric_optional(row.get("stage1_omega"))
            prior_args = argparse.Namespace(
                stage1_l5_summary=summary_path,
                stage1_l5_all_configs=all_configs_path,
                stage1_epsilon=float(row.get("stage1_epsilon", 0.05) or 0.05),
                layer5_collapse="stable",
                stage1_subset_override=subset_override,
                stage1_omega_override=omega_override,
                min_bandwidth=32,
            )
            prior = gr.load_stage1_prior(cache, scale_id, prior_args)
            node_feat_np = st.spectral_node_features(prior.L, node_dim, max_n=6000)
            support = None
            if graph_mode == "stage1":
                support = st.stage1_support_from_laplacian(prior.L, topk=int(row.get("graph_topk", 12) or 12))
            node_feat = torch.tensor(node_feat_np, dtype=torch.float32, device=device)
            support_t = None if support is None else st.scipy_to_torch_sparse(support.astype(np.float32), device)
            time_all = st.time_features(dates, X_all.shape[0])
            time_test = time_all[split.test]
            model = Stage1MaskedSTTransformer(
                time_dim=time_test.shape[1],
                node_dim=node_dim,
                d_model=int(row.get("d_model", 64) or 64),
                n_heads=int(row.get("n_heads", 4) or 4),
                n_layers=int(row.get("n_layers", 2) or 2),
                d_ff=128,
                dropout=0.1,
                use_graph=(graph_mode == "stage1"),
            ).to(device)
            saved = torch.load(ckpt, map_location=device)
            if "node_feat_np" in saved:
                saved_node_feat = np.asarray(saved["node_feat_np"], dtype=np.float32)
                if saved_node_feat.shape[1] != node_dim:
                    raise ValueError(
                        f"checkpoint node feature dim {saved_node_feat.shape[1]} "
                        f"does not match result row dim {node_dim}: {ckpt}"
                    )
                node_feat = torch.tensor(saved_node_feat, dtype=torch.float32, device=device)
            if "graph_support_csr" in saved:
                saved_support = st.unpack_csr(saved.get("graph_support_csr"))
                support_t = None if saved_support is None else st.scipy_to_torch_sparse(
                    saved_support.astype(np.float32), device
                )
            model.load_state_dict(saved["model_state"])
            pred_std, _ = st.predict_full(
                model, X_test_std, time_test, S, node_feat, support_t,
                window=int(row.get("window", 48) or 48),
                stride=int(row.get("eval_stride", 48) or 48),
                batch_size=2,
                device=device,
            )
            pred_signal = pred_std * std + mean
            node_df, summary = node_metric_table(
                X_test, pred_signal, mean, X_train, S,
                original_transform=transform, scale_id=scale_id,
                method=method_label(row), seed=int(row.get("seed", 0)), k=k,
            )
            node_frames.append(node_df)
            summaries.append(summary)

    if not summaries:
        print("no audit rows produced", flush=True)
        return 1

    args.out_dir.mkdir(parents=True, exist_ok=True)
    summary_df = pd.DataFrame(summaries).drop_duplicates()
    node_df = pd.concat(node_frames, ignore_index=True, sort=False).drop_duplicates()
    summary_path = args.out_dir / "stage2_metric_distribution_summary.csv"
    node_path = args.out_dir / "stage2_metric_distribution_nodes.csv"
    summary_df.to_csv(summary_path, index=False)
    node_df.to_csv(node_path, index=False)
    print(f"wrote {summary_path} rows={len(summary_df)}", flush=True)
    print(f"wrote {node_path} rows={len(node_df)}", flush=True)
    if not args.no_plots:
        plot_distribution(node_df, args.out_dir / "plots", r2_min=args.r2_plot_min, r2_max=args.r2_plot_max)
        print(f"wrote plots to {args.out_dir / 'plots'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
