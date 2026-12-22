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


def causal_fill(Y_raw, mask, init_mean):
    """Carry the last observed vector, using the fit mean before first sighting."""
    out = np.empty(Y_raw.shape, dtype=float)
    last = np.array(init_mean, dtype=float, copy=True)
    for t, (row, valid) in enumerate(zip(Y_raw, mask, strict=True)):
        np.copyto(last, row, where=valid)
        out[t] = last
    return out


def window_stats(filled):
    """Return the training mean and scale, using unit scale for constant sites."""
    scale = filled.std(axis=0)
    return filled.mean(axis=0), np.where(scale > 0, scale, 1.)


def fit_window(Y, mask, *, observed_scale=False):
    counts = mask.sum(0)
    mean = np.where(mask, Y, 0.).sum(0) / counts.clip(min=1)
    filled = causal_fill(Y, mask, mean)
    if not observed_scale:
        return filled, *window_stats(filled)
    diff = np.where(mask, Y - mean, 0.)
    var = (diff * diff).sum(0) / counts.clip(min=1)
    sd = np.sqrt(var)
    sd = np.where((counts >= 2) & (sd > 1e-12), sd, 1.)
    return filled, mean, sd


def supported_inputs(Y_train, mask_train, min_obs=2, std_tol=1e-12, min_coverage=0.0) -> np.ndarray:
    """Identify sites with an estimable scale from actual training observations."""
    observed = mask_train & np.isfinite(Y_train)
    needed = max(int(min_obs), int(np.ceil(float(min_coverage) * len(Y_train))))
    supported = observed.sum(axis=0) >= needed
    for j in np.flatnonzero(supported):
        supported[j] = Y_train[observed[:, j], j].std(dtype=float) > std_tol
    return supported


def parse_panels(text):
    """Parse a nonempty, ordered subset of the Phase 2A panels."""
    panels = [name.strip() for name in text.split(",")]
    if len(set(panels)) != len(panels) or not set(panels).issubset(PHASE2A):
        raise ValueError(f"Choose distinct panels from {', '.join(PHASE2A)}")
    return panels


def phase2a_manifest(splits_root, manifest_path=None):
    return Path(manifest_path) if manifest_path is not None else Path(splits_root) / "manifest_phase2a.json"


def _panel(scale_id, splits_root):
    if scale_id not in (*SPECS, *PHASE2A, PEMS_OBS100, EPA_PROSPECTIVE):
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
