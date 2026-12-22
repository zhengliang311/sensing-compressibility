"""Extended Data Figure 1 — Five-layer cache diagnostics.

Documents the per-layer adjacency-matrix sparsity and Laplacian eigenvalue
spectrum across all nine systems × five layers.  Establishes that the
five-layer construction yields well-conditioned, distinct graphs.

3 panels (double column, 180 x 110 mm):
  a  sparsity heatmap (9 systems x 5 layers)
  b  max eigenvalue heatmap (proxy for layer "energy")
  c  Laplacian eigenvalue spectra for one representative system, all 5 layers
"""
from __future__ import annotations
import pickle
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib import gridspec
from matplotlib.colors import LogNorm

from sensingcompress.theory.gsp import graph_laplacian

REPO_ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache"
OUT_DIR   = REPO_ROOT / "manuscript" / "extended_data"
OUT_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "Arial", "font.size": 7,
    "axes.labelsize": 8, "axes.titlesize": 9,
    "xtick.labelsize": 7, "ytick.labelsize": 7,
    "legend.fontsize": 6, "axes.linewidth": 0.7, "lines.linewidth": 1.0,
})

SYSTEMS = [
    ("EPA CA",            "epa_ca_2024_N103.pkl",          103),
    ("EPA US 2024",       "epa_us_2024_N807.pkl",          807),
    ("EPA US 18-24",      "epa_us_multiyear_N689.pkl",     689),
    ("PeMS L0 (101)",     "pems_fwy101_N673.pkl",          673),
    ("PeMS D4 (L1)",      "pems_d4_L1_N2291.pkl",         2291),
    ("PeMS D4-D7 (L2)",   "pems_l2_d4567_N5295.pkl",      5295),
    ("TAMU load",         "tamu_2016_N1125.pkl",          1125),
    ("TAMU V 2k",         "tamu_voltage_2016_N2000.pkl",  2000),
    ("TAMU V 10k",        "tamu_voltage_2016_N10000.pkl",10000),
]

LAYERS = [
    ("topology", "W_road",  "W_dist"),  # PeMS uses road; others use distance
    ("Pearson",  "W_corr",  None),
    ("MI",       "W_mi",    None),
    ("Granger",  "W_gran",  None),
    ("temporal", "W_layer5", None),
]


def _mat(W):
    if W is None: return None
    return W.toarray() if hasattr(W, "toarray") else np.asarray(W)


def _layer_sparsity(W):
    A = _mat(W)
    if A is None or A.size == 0: return np.nan
    N = A.shape[0]
    nnz = (np.abs(A) > 1e-12).sum() - (np.abs(np.diag(A)) > 1e-12).sum()
    return nnz / max(1, N * (N - 1))


def _layer_max_eig(W):
    A = _mat(W)
    if A is None or A.size == 0: return np.nan
    L = graph_laplacian(A, normalized=True)
    import scipy.sparse as sp, scipy.sparse.linalg as spla
    try:
        return float(spla.eigsh(sp.csr_matrix(L), k=1, which="LM",
                                return_eigenvectors=False,
                                maxiter=2000, tol=1e-4)[0])
    except Exception:
        n = L.shape[0]
        if n <= 800:
            try:
                return float(np.linalg.eigvalsh(L).max())
            except Exception:
                pass
        return np.nan


def _layer_eig_spectrum(W, k=100):
    A = _mat(W)
    if A is None or A.size == 0: return None
    L = graph_laplacian(A, normalized=True)
    import scipy.sparse as sp, scipy.sparse.linalg as spla
    try:
        ev_sm = np.sort(spla.eigsh(sp.csr_matrix(L), k=min(k, L.shape[0]-2),
                                    which="SM", return_eigenvectors=False,
                                    maxiter=3000, tol=1e-4))
        return ev_sm[: min(k, len(ev_sm))]
    except Exception:
        n = L.shape[0]
        if n <= 800:
            try:
                ev = np.sort(np.linalg.eigvalsh(L))
                return ev[: min(k, len(ev))]
            except Exception:
                pass
        return None


def _resolve_topology(cache, system_label):
    """PeMS systems have W_road; non-PeMS use W_dist as 'topology'."""
    if "W_road" in cache and cache["W_road"] is not None:
        return cache["W_road"]
    return cache.get("W_dist", None)


def _resolve_layer5(cache):
    """L5 is a list of temporal-slice graphs; collapse to mean adjacency."""
    L5 = cache.get("W_layer5", None)
    if L5 is None: return None
    if isinstance(L5, list) and len(L5) > 0:
        mats = [_mat(W) for W in L5 if W is not None]
        if not mats: return None
        return np.mean(np.stack(mats, axis=0), axis=0)
    return _mat(L5)


def compute_metrics():
    sparsity = np.full((len(SYSTEMS), len(LAYERS)), np.nan)
    max_eig  = np.full((len(SYSTEMS), len(LAYERS)), np.nan)
    spectra_repr = None  # for panel c
    repr_label = "TAMU V 2k"  # mid-size, all 5 layers present

    for si, (label, cname, N) in enumerate(SYSTEMS):
        cpath = CACHE_DIR / cname
        if not cpath.exists():
            print(f"  missing cache: {cname}")
            continue
        print(f"  loading {label}  N={N}")
        with open(cpath, "rb") as f: cache = pickle.load(f)

        layer_mats = [
            ("topology", _resolve_topology(cache, label)),
            ("Pearson",  cache.get("W_corr")),
            ("MI",       cache.get("W_mi")),
            ("Granger",  cache.get("W_gran")),
            ("temporal", _resolve_layer5(cache)),
        ]
        for li, (lname, W) in enumerate(layer_mats):
            sparsity[si, li] = _layer_sparsity(W)
            max_eig[si, li]  = _layer_max_eig(W)
            if label == repr_label and W is not None:
                if spectra_repr is None:
                    spectra_repr = {}
                spectra_repr[lname] = _layer_eig_spectrum(W, k=120)

    return sparsity, max_eig, spectra_repr, repr_label


def panel_a_sparsity(ax, M):
    im = ax.imshow(M, aspect="auto", cmap="viridis",
                    norm=LogNorm(vmin=max(1e-4, np.nanmin(M[M > 0])), vmax=1))
    ax.set_xticks(range(len(LAYERS)))
    ax.set_xticklabels([l[0] for l in LAYERS], fontsize=6.5, rotation=18)
    ax.set_yticks(range(len(SYSTEMS)))
    ax.set_yticklabels([s[0] for s in SYSTEMS], fontsize=6.5)
    for si in range(M.shape[0]):
        for li in range(M.shape[1]):
            v = M[si, li]
            if np.isnan(v): continue
            txt = f"{v:.3f}" if v >= 0.001 else f"{v:.0e}"
            ax.text(li, si, txt, ha="center", va="center",
                     color="white" if v < 0.05 else "black", fontsize=5.5)
    ax.set_title("a   adjacency sparsity (off-diag fraction non-zero)",
                  fontsize=7.5, pad=2)
    cb = plt.colorbar(im, ax=ax, shrink=0.7, pad=0.02)
    cb.ax.tick_params(labelsize=5.5)


def panel_b_eig(ax, M):
    im = ax.imshow(M, aspect="auto", cmap="plasma", vmin=0, vmax=2.0)
    ax.set_xticks(range(len(LAYERS)))
    ax.set_xticklabels([l[0] for l in LAYERS], fontsize=6.5, rotation=18)
    ax.set_yticks(range(len(SYSTEMS)))
    ax.set_yticklabels([s[0] for s in SYSTEMS], fontsize=6.5)
    for si in range(M.shape[0]):
        for li in range(M.shape[1]):
            v = M[si, li]
            if np.isnan(v): continue
            ax.text(li, si, f"{v:.2f}", ha="center", va="center",
                     color="white" if v < 1.0 else "black", fontsize=5.5)
    ax.set_title(r"b   max $\lambda$ of normalised Laplacian (layer energy)",
                  fontsize=7.5, pad=2)
    cb = plt.colorbar(im, ax=ax, shrink=0.7, pad=0.02)
    cb.ax.tick_params(labelsize=5.5)


def panel_c_spectra(ax, spectra, repr_label):
    colors = {"topology": "#0072B2", "Pearson": "#D55E00",
              "MI": "#009E73", "Granger": "#CC79A7", "temporal": "#56B4E9"}
    if spectra is None:
        ax.text(0.5, 0.5, "no representative spectra", ha="center", va="center",
                 transform=ax.transAxes)
        return
    for lname, ev in spectra.items():
        if ev is None or len(ev) == 0: continue
        x = np.arange(1, len(ev) + 1)
        ax.plot(x, ev, "-", color=colors.get(lname, "k"), lw=1.0, label=lname)
    ax.set_xscale("log")
    ax.set_xlim(1, 200); ax.set_ylim(0, 2.05)
    ax.set_xlabel("eigenvalue rank (smallest first)", labelpad=1)
    ax.set_ylabel(r"$\lambda$ (normalised)", labelpad=1)
    ax.grid(alpha=0.25, which="both")
    ax.legend(loc="lower right", fontsize=6, frameon=True, framealpha=0.9)
    ax.set_title(f"c   Laplacian spectra,  {repr_label}",
                  fontsize=7.5, pad=2)


def main():
    print("=== ED Fig 1: cache diagnostics ===")
    sparsity, max_eig, spectra, repr_label = compute_metrics()

    fig = plt.figure(figsize=(7.08, 4.4), dpi=300)
    gs = gridspec.GridSpec(1, 3, figure=fig, wspace=0.45,
                            left=0.10, right=0.97, top=0.92, bottom=0.14,
                            width_ratios=[1.1, 1.1, 1.0])
    ax_a = fig.add_subplot(gs[0, 0])
    ax_b = fig.add_subplot(gs[0, 1])
    ax_c = fig.add_subplot(gs[0, 2])

    panel_a_sparsity(ax_a, sparsity)
    panel_b_eig(ax_b, max_eig)
    panel_c_spectra(ax_c, spectra, repr_label)

    pdf = OUT_DIR / "ED_Figure_1_cache_diagnostics.pdf"
    png = OUT_DIR / "ED_Figure_1_cache_diagnostics.png"
    fig.savefig(pdf, dpi=300, bbox_inches="tight")
    fig.savefig(png, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"saved: {pdf}\nsaved: {png}")


if __name__ == "__main__":
    main()
