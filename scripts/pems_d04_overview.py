"""Render a Bay Area PeMS D04 station map (mainline only).

Two panels:
  (a) all 2.3k mainline stations colored by freeway,
  (b) the 5 dominant freeways isolated for clarity.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from sensingcompress.data.loaders import load_pems_metadata, pems_mainline_stations
from sensingcompress.viz.style import set_nature_style

REPO_ROOT = Path(__file__).resolve().parents[1]
META_PATH = REPO_ROOT / "data" / "pems" / "d04_text_meta_2026_04_08.txt"
OUT_DIR = REPO_ROOT / "figures" / "pems_d04_overview"
OUT_DIR.mkdir(parents=True, exist_ok=True)

TOP_FREEWAYS = [101, 80, 680, 880, 580]


def main() -> None:
    set_nature_style()
    meta = load_pems_metadata(META_PATH)
    ml = pems_mainline_stations(meta)

    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.4), constrained_layout=True)

    cmap = plt.get_cmap("tab20")
    fwys_all = sorted(ml["Fwy"].dropna().unique().tolist())
    color_map = {fwy: cmap(i % 20) for i, fwy in enumerate(fwys_all)}

    ax = axes[0]
    for fwy, sub in ml.groupby("Fwy", observed=True):
        ax.scatter(
            sub["Longitude"], sub["Latitude"],
            s=2, color=color_map[fwy], alpha=0.7, linewidths=0,
        )
    ax.set_title(f"All mainline detectors (n = {len(ml)})")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.set_aspect("equal", adjustable="datalim")

    ax = axes[1]
    palette = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#F0E442"]
    for fwy, color in zip(TOP_FREEWAYS, palette, strict=True):
        sub = ml[ml["Fwy"] == fwy]
        ax.scatter(
            sub["Longitude"], sub["Latitude"],
            s=4, color=color, alpha=0.85, linewidths=0,
            label=f"US/I-{fwy} (n={len(sub)})",
        )
    ax.set_title("Top 5 freeways by detector count")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.set_aspect("equal", adjustable="datalim")
    ax.legend(loc="lower left", fontsize=6, frameon=False)

    out_pdf = OUT_DIR / "pems_d04_overview.pdf"
    out_png = OUT_DIR / "pems_d04_overview.png"
    fig.savefig(out_pdf)
    fig.savefig(out_png, dpi=300)
    print(f"Saved: {out_pdf}")
    print(f"Saved: {out_png}")

    centroid = (ml["Latitude"].mean(), ml["Longitude"].mean())
    print(f"Mainline centroid: ({centroid[0]:.4f} N, {centroid[1]:.4f} W)")
    print(f"Bounding-box span: "
          f"{(ml['Latitude'].max() - ml['Latitude'].min()) * 69:.0f} mi N-S, "
          f"{(ml['Longitude'].max() - ml['Longitude'].min()) * 54:.0f} mi E-W "
          f"(approx, at this latitude)")
    print(f"Median nearest-neighbour gap (Haversine, km):", end=" ")

    lat_rad = np.deg2rad(ml["Latitude"].to_numpy())
    lon_rad = np.deg2rad(ml["Longitude"].to_numpy())
    n = len(ml)
    sample = min(n, 500)
    rng = np.random.default_rng(0)
    idx = rng.choice(n, size=sample, replace=False)
    sla, slo = lat_rad[idx], lon_rad[idx]
    nn = []
    for i in range(sample):
        d_lat = lat_rad - sla[i]
        d_lon = lon_rad - slo[i]
        a = np.sin(d_lat / 2) ** 2 + np.cos(sla[i]) * np.cos(lat_rad) * np.sin(d_lon / 2) ** 2
        d = 2 * 6371 * np.arcsin(np.sqrt(a))
        d[d == 0] = np.inf
        nn.append(d.min())
    print(f"{np.median(nn):.3f}")


if __name__ == "__main__":
    main()
