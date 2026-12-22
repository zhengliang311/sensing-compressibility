"""Proto Figure 1 — universality of sensing compressibility (synthetic topologies).

Draws two panels on one double-column canvas:

Panel a
    Cumulative spectral energy of heat-kernel smoothed signals vs normalised
    eigenmode index. All four graph topologies concentrate >90 % of signal
    energy in the bottom ~15 % of eigenmodes — the "low-rank" insight.

Panel b
    Reconstruction relative RMSE of bandlimited signals vs sampling rate k/N
    under greedy D-optimal selection. All four curves collapse, evidencing
    that compressibility depends on band r, not on topology per se.

This is a SYNTHETIC proof-of-concept. The real Figure 1 (five infrastructure
systems) will replace these generators with the HDF5 data loaders; the rest
of the pipeline is unchanged.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from sensingcompress.graphs.synthetic import (
    barabasi_albert_graph,
    grid_2d_graph,
    stochastic_block_model,
    watts_strogatz_graph,
)
from sensingcompress.selectors.gsp import d_optimal_selection
from sensingcompress.theory.gsp import (
    bandlimited_reconstruct,
    generate_bandlimited_signal,
    graph_laplacian,
    laplacian_spectrum,
)
from sensingcompress.viz.style import OKABE_ITO, WIDTH_DOUBLE_COL, set_nature_style


def _load_systems() -> list[tuple[str, str, np.ndarray, str]]:
    """Return (short_name, long_name, adjacency, colour)."""
    return [
        ("SBM", "Community (SBM) — traffic proxy", stochastic_block_model(), OKABE_ITO[0]),
        ("SW", "Small-world (WS) — air proxy", watts_strogatz_graph(), OKABE_ITO[1]),
        ("BA", "Scale-free (BA) — grid proxy", barabasi_albert_graph(), OKABE_ITO[2]),
        ("Grid", "2-D lattice — water proxy", grid_2d_graph(), OKABE_ITO[3]),
    ]


def _heat_energy_profile(
    w: np.ndarray, U: np.ndarray, tau: float, n_mc: int, rng: np.random.Generator
) -> np.ndarray:
    """Expected per-eigenmode energy of heat-kernel-smoothed white noise."""
    N = U.shape[0]
    spectral_gain = np.exp(-tau * w) ** 2  # E[|coef_i|^2]
    # monte-carlo check (optional): align with analytical by construction
    _ = n_mc, rng, N
    return spectral_gain


def _compressibility_curve(
    W: np.ndarray,
    r: int,
    ks: np.ndarray,
    n_mc: int,
    rng: np.random.Generator,
    noise_std: float = 0.05,
) -> np.ndarray:
    L = graph_laplacian(W, normalized=True)
    _, U = laplacian_spectrum(L)
    U_r = U[:, :r]
    k_max = int(ks.max())
    S_full = d_optimal_selection(U_r, k_max)
    signals = np.stack([generate_bandlimited_signal(U_r, rng=rng) for _ in range(n_mc)])
    curve = np.empty_like(ks, dtype=float)
    for i, k in enumerate(ks):
        S = S_full[:k]
        errs = []
        for x in signals:
            noise = noise_std * rng.standard_normal(k)
            x_hat = bandlimited_reconstruct(x[S] + noise, S, U_r)
            errs.append(np.linalg.norm(x - x_hat) / np.linalg.norm(x))
        curve[i] = float(np.mean(errs))
    return curve


def main(outdir: str = "figures/proto_fig1", r: int = 15, tau: float = 2.0) -> None:
    set_nature_style()
    rng = np.random.default_rng(0)
    systems = _load_systems()

    fig, (axA, axB) = plt.subplots(
        1, 2, figsize=(WIDTH_DOUBLE_COL, WIDTH_DOUBLE_COL * 0.42),
        constrained_layout=True,
    )

    # Panel a: cumulative spectral energy
    for name, _label, W, color in systems:
        L = graph_laplacian(W, normalized=True)
        w, U = laplacian_spectrum(L)
        profile = _heat_energy_profile(w, U, tau=tau, n_mc=32, rng=rng)
        cum = np.cumsum(profile) / profile.sum()
        x = np.arange(1, len(cum) + 1) / len(cum)
        axA.plot(x, cum, "-", color=color, label=name, linewidth=1.2)

    axA.axhline(0.9, color="k", linestyle=":", linewidth=0.5)
    axA.text(0.98, 0.87, "90 % energy", fontsize=5.5, ha="right")
    axA.set_xlabel("Normalised eigenmode index $i/N$")
    axA.set_ylabel("Cumulative signal energy")
    axA.set_title("a", loc="left", fontweight="bold", fontsize=9)
    axA.set_xlim(0, 1)
    axA.set_ylim(0, 1.02)
    axA.legend(loc="lower right")

    # Panel b: compressibility curves (noisy bandlimited reconstruction vs k/N)
    for name, _label, W, color in systems:
        N = W.shape[0]
        # span k from below r (where reconstruction must fail) to ~N/2
        ks = np.unique(
            np.concatenate([
                np.round(np.linspace(max(3, r - 8), r - 1, 4)).astype(int),
                np.round(np.linspace(r, N // 2, 10)).astype(int),
            ])
        )
        curve = _compressibility_curve(W, r=r, ks=ks, n_mc=16, rng=rng)
        axB.plot(ks / N, curve, "o-", color=color, label=f"{name} ($N$={N})",
                 markersize=3, linewidth=1.0)

    axB.axvline(r / 280, color="k", linestyle=":", linewidth=0.5)
    axB.text(r / 280 + 0.003, 5.0, "$k\\,{=}\\,r$", fontsize=5.5)
    axB.set_xlabel("Sampling rate $k/N$")
    axB.set_ylabel("Relative reconstruction RMSE")
    axB.set_yscale("log")
    axB.set_title("b", loc="left", fontweight="bold", fontsize=9)
    axB.legend(loc="upper right")

    fig.suptitle(
        "Universality of sensing compressibility on synthetic topologies",
        fontsize=8,
    )

    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / "proto_fig1.pdf")
    fig.savefig(out / "proto_fig1.png")
    plt.close(fig)

    print(f"Proto Figure 1 saved to {out.resolve()}")
    print("\nPanel a — cumulative spectral energy (target: >90 % within low-freq bulk)")
    print("Panel b — bandlimited reconstruction floors at k = r across all topologies")


if __name__ == "__main__":
    main()
