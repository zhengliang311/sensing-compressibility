"""Load physically separate training and validation windows for the pilot and canaries."""
from dataclasses import dataclass
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix

DATA = Path(__file__).resolve().parents[2] / "data"
SPLITS = DATA / "v2_splits"
M25, TAMU, EPA, PEMS = ("webtris_m25_L0", "tamu_load_N1125",
                       "epa_us_multiyear_N689", "pems_d4_fwy101_L0")
PHASE2A = ("webtris_m25_L0_cutoff_w6", "pems_d4_L1_cutoff_aspub",
           "pems_d4_L1_cutoff_obs100")
PHASE2B = ("usgs_huc05_L0_q", "lamah_ce_L0_q", "feederbw_L0_p", "feederbw_L0_s")
SPECS = (M25, TAMU, EPA, PEMS)
PEMS_OBS100 = PEMS + "_obs100"
EPA_PROSPECTIVE = "epa_us_cutoff2021_prospective"


@dataclass
class Window:
    y: np.ndarray
    mask: np.ndarray
    dates: pd.DatetimeIndex


@dataclass
class Training(Window):
    W_phys: csr_matrix
    coords: np.ndarray | None
    domain: str
    unit: str
    nonnegative: bool
    n_test_locked: int
    metadata: dict
    W_phys_directed: csr_matrix
    site_ids: np.ndarray

    @property
    def W_phys_sym(self):
        return self.W_phys


@dataclass
class DatasetSplit:
    scale_id: str
    domain: str
    unit: str
    nonnegative: bool
    Y_train_raw: np.ndarray
    mask_train: np.ndarray
    Y_val_raw: np.ndarray
    mask_val: np.ndarray
    n_test_locked: int
    W_phys: csr_matrix
    coords: np.ndarray | None
    dates_train: pd.DatetimeIndex
    dates_val: pd.DatetimeIndex
    metadata: dict
    W_phys_directed: csr_matrix
    site_ids: np.ndarray

    @property
    def W_phys_sym(self):
        return self.W_phys


def trailing_gaps(valid, max_gap_steps):
    """Count trailing missing steps up to the carry limit at a window boundary."""
    missing = ~valid[::-1][:max_gap_steps]
    return np.logical_and.accumulate(missing, axis=0).sum(0)


def causal_fill(Y_raw, mask, init_mean, max_gap_steps: int | None = None, *,
                initial_last=None, initial_gap_age=None):
    """Carry finite readings for at most max_gap_steps, then use the fit mean.

    Supply the last filled values and gap ages to continue across a window boundary.
    With no limit the last reading persists until the next observation.
    """
    out = np.empty(Y_raw.shape, dtype=float)
    last = np.array(init_mean if initial_last is None else initial_last, dtype=float, copy=True)
    if max_gap_steps is not None:
        if max_gap_steps < 0:
            raise ValueError("max_gap_steps must be nonnegative")
        gap_age = (np.zeros(last.shape, dtype=int) if initial_gap_age is None
                   else np.array(initial_gap_age, dtype=int, copy=True))
    observed = np.asarray(mask, dtype=bool) & np.isfinite(Y_raw)
    for t, (row, valid) in enumerate(zip(Y_raw, observed, strict=True)):
        np.copyto(last, row, where=valid)
        if max_gap_steps is not None:
            gap_age += 1
            gap_age[valid] = 0
            np.copyto(last, init_mean, where=gap_age > max_gap_steps)
        out[t] = last
    return out


def _column_blocks(y):
    """Bound training temporaries, keeping each column's full time axis together."""
    n = y.shape[1]
    if y.size < 1_000_000:
        yield slice(None)
        return
    # Balance the last block to avoid a one-column tail changing NumPy's reduction order.
    blocks = (n + 511) // 512
    for i in range(blocks):
        yield slice(n * i // blocks, n * (i + 1) // blocks)


def window_stats(filled):
    """Return the training mean and scale, using unit scale for constant sites."""
    means, scales = [], []
    for cols in _column_blocks(filled):
        block = filled[:, cols]
        means.append(block.mean(axis=0))
        scales.append(block.std(axis=0))
    scale = np.concatenate(scales)
    return np.concatenate(means), np.where(scale > 0, scale, 1.)


def _observed_mean(Y, valid):
    counts = valid.sum(0)
    sums = np.empty(Y.shape[1])
    for cols in _column_blocks(Y):
        np.sum(Y[:, cols], axis=0, dtype=float, where=valid[:, cols], out=sums[cols])
    return counts, sums / counts.clip(min=1)


def _observed_sd(Y, valid, counts, mean, std_tol=1e-12):
    """Resolve variation above both std_tol in input units and 1e-12 of the mean."""
    ss = np.empty(Y.shape[1])
    for cols in _column_blocks(Y):
        diff = np.zeros_like(Y[:, cols], dtype=float)
        np.subtract(Y[:, cols], mean[cols], out=diff, where=valid[:, cols])
        ss[cols] = np.einsum("ij,ij->j", diff, diff)
        del diff
    sd = np.sqrt(ss / counts.clip(min=1))
    return np.where(sd > np.maximum(std_tol, 1e-12 * np.abs(mean)), sd, 0.)


def fit_window(Y, mask, *, observed_scale=False, max_gap_steps: int | None = None):
    valid = np.asarray(mask, dtype=bool) & np.isfinite(Y)
    counts, mean = _observed_mean(Y, valid)
    filled = causal_fill(Y, valid, mean, max_gap_steps)
    if not observed_scale:
        return filled, *window_stats(filled)
    sd = _observed_sd(Y, valid, counts, mean)
    return filled, mean, np.where(sd > 0., sd, 1.)


def supported_inputs(Y_train, mask_train, min_obs=2, std_tol=1e-12, min_coverage=0.0,
                     min_active_blocks: int = 1, n_blocks: int = 5) -> np.ndarray:
    """Require resolved variation, coverage and observations across time blocks."""
    observed = np.asarray(mask_train, dtype=bool) & np.isfinite(Y_train)
    counts, mean = _observed_mean(Y_train, observed)
    needed = max(int(min_obs), int(np.ceil(float(min_coverage) * len(Y_train))))
    supported = (counts >= needed) & (_observed_sd(Y_train, observed, counts, mean, std_tol) > 0.)
    if min_active_blocks > 1:
        active = sum(block.any(axis=0) for block in np.array_split(observed, n_blocks))
        supported &= active >= min_active_blocks
    return supported


def parse_panels(text):
    """Parse a nonempty, ordered subset of the Phase 2A panels."""
    panels = [name.strip() for name in text.split(",")]
    if len(set(panels)) != len(panels) or not set(panels).issubset(PHASE2A):
        raise ValueError(f"Choose distinct panels from {', '.join(PHASE2A)}")
    return panels


def phase2a_manifest(splits_root, manifest_path=None):
    return Path(manifest_path) if manifest_path is not None else Path(splits_root) / "manifest_phase2a.json"


def parse_phase2b_panels(text):
    """Parse a nonempty, ordered subset of the Phase 2B panels."""
    panels = [name.strip() for name in text.split(",")]
    if len(set(panels)) != len(panels) or not set(panels).issubset(PHASE2B):
        raise ValueError(f"Choose distinct panels from {', '.join(PHASE2B)}")
    return panels


def phase2b_manifest(splits_root, manifest_path=None):
    return Path(manifest_path) if manifest_path is not None else Path(splits_root) / "manifest_phase2b.json"


def _panel(scale_id, splits_root):
    if scale_id not in (*SPECS, *PHASE2A, *PHASE2B, PEMS_OBS100, EPA_PROSPECTIVE):
        raise KeyError(scale_id)
    return (SPLITS if splits_root is None else Path(splits_root)) / scale_id


def load_training(scale_id, splits_root=None):
    root = _panel(scale_id, splits_root)
    with np.load(root / "meta.npz", allow_pickle=False) as meta, \
            np.load(root / "train.npz", allow_pickle=False) as train:
        def physical(name):
            return csr_matrix((meta[name + "_data"], meta[name + "_indices"],
                               meta[name + "_indptr"]), shape=tuple(meta[name + "_shape"]))

        return Training(
            train["Y_train_raw"], train["mask_train"],
            pd.DatetimeIndex(train["dates_train_ns"].view("datetime64[ns]")),
            physical("W_phys_sym"), meta["coords"] if "coords" in meta else None,
            meta["domain"].item(), meta["unit"].item(), meta["nonnegative"].item(),
            meta["n_test_locked"].item(), json.loads(meta["metadata_json"].item()),
            physical("W_phys_directed"), meta["site_ids"],
        )


def load_validation(scale_id, splits_root=None):
    with np.load(_panel(scale_id, splits_root) / "val.npz", allow_pickle=False) as val:
        return Window(val["Y_val_raw"], val["mask_val"],
                      pd.DatetimeIndex(val["dates_val_ns"].view("datetime64[ns]")))


def load_dataset(scale_id, training):
    """Attach validation only after fitting and forecasting are complete."""
    val = load_validation(scale_id)
    return DatasetSplit(scale_id, training.domain, training.unit, training.nonnegative,
                        training.y, training.mask, val.y, val.mask, training.n_test_locked,
                        training.W_phys, training.coords, training.dates, val.dates, training.metadata,
                        training.W_phys_directed, training.site_ids)
