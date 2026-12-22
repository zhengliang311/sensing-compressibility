"""Read the pilot's physically separate local training and validation files."""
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
SPECS = (M25, TAMU, EPA, PEMS)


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


def causal_fill(Y_raw, mask, init_mean):
    """Carry the last observed vector, using the fit mean before first sighting."""
    out = np.empty(Y_raw.shape, dtype=float)
    last = np.array(init_mean, dtype=float, copy=True)
    for t, (row, valid) in enumerate(zip(Y_raw, mask, strict=True)):
        np.copyto(last, row, where=valid)
        out[t] = last
    return out


def fit_window(Y, mask):
    counts = mask.sum(0)
    mean = np.where(mask, Y, 0.).sum(0) / counts.clip(min=1)
    filled = causal_fill(Y, mask, mean)
    scale = filled.std(axis=0)
    return filled, filled.mean(axis=0), np.where(scale > 0, scale, 1.)


def _panel(scale_id):
    if scale_id not in SPECS:
        raise KeyError(scale_id)
    return SPLITS / scale_id


def load_training(scale_id):
    root = _panel(scale_id)
    with np.load(root / "meta.npz", allow_pickle=False) as meta, \
            np.load(root / "train.npz", allow_pickle=False) as train:
        W = csr_matrix((meta["W_phys_data"], meta["W_phys_indices"], meta["W_phys_indptr"]),
                       shape=tuple(meta["W_phys_shape"]))
        return Training(
            train["Y_train_raw"], train["mask_train"],
            pd.DatetimeIndex(train["dates_train_ns"].view("datetime64[ns]")),
            W, meta["coords"] if "coords" in meta else None,
            meta["domain"].item(), meta["unit"].item(), meta["nonnegative"].item(),
            meta["n_test_locked"].item(), json.loads(meta["metadata_json"].item()),
        )


def load_validation(scale_id):
    with np.load(_panel(scale_id) / "val.npz", allow_pickle=False) as val:
        return Window(val["Y_val_raw"], val["mask_val"],
                      pd.DatetimeIndex(val["dates_val_ns"].view("datetime64[ns]")))


def load_dataset(scale_id, training):
    """Attach validation only after fitting and forecasting are complete."""
    val = load_validation(scale_id)
    return DatasetSplit(scale_id, training.domain, training.unit, training.nonnegative,
                        training.y, training.mask, val.y, val.mask, training.n_test_locked,
                        training.W_phys, training.coords, training.dates, val.dates, training.metadata)
