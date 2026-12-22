"""Numerical sanity-check of Theorem 1 on a synthetic stochastic-block-model graph.

Generates r-bandlimited signals, samples k of N nodes under Gaussian
measurement noise via three strategies, and plots reconstruction RMSE vs k.
E-/D-optimal exploit better sigma_min of U_r[S, :] and therefore amplify
noise less than uniform random selection.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import networkx as nx
import numpy as np

from sensingcompress.selectors.gsp import d_optimal_selection, e_optimal_selection
from sensingcompress.selectors.random import random_selection
from sensingcompress.theory.gsp import (
    bandlimited_reconstruct,
    generate_bandlimited_signal,
    graph_laplacian,
    laplacian_spectrum,
)
from sensingcompress.viz.style import OKABE_ITO, WIDTH_SINGLE_COL, set_nature_style


def make_sbm(
    n_per_block: int = 70,
    n_blocks: int = 3,
    p_in: float = 0.2,
    p_out: float = 0.01,
    seed: int = 42,
) -> np.ndarray:
    sizes = [n_per_block] * n_blocks
    P = np.full((n_blocks, n_blocks), p_out)
    np.fill_diagonal(P, p_in)
    G = nx.stochastic_block_model(sizes, P, seed=seed)
    giant_nodes = max(nx.connected_components(G), key=len)
    G = G.subgraph(giant_nodes).copy()
    return nx.to_numpy_array(G)


def _rel_rmse(x: np.ndarray, x_hat: np.ndarray) -> float:
    return float(np.linalg.norm(x - x_hat) / np.linalg.norm(x))


def main(outdir: str = "figures/hello_gsp", noise_std: float = 0.05) -> None:
    set_nature_style()
    rng = np.random.default_rng(0)

    W = make_sbm()
    N = W.shape[0]
    L = graph_laplacian(W, normalized=True)
    _, U = laplacian_spectrum(L)
    r = 10
    U_r = U[:, :r]

    n_mc = 30
    signals = np.stack([generate_bandlimited_signal(U_r, rng=rng) for _ in range(n_mc)])

    ks = list(range(r, 80, 2))
    results: dict[str, list[np.ndarray]] = {"random": [], "e_optimal": [], "d_optimal": []}

    S_e_full = e_optimal_selection(U_r, max(ks))
    S_d_full = d_optimal_selection(U_r, max(ks))

    for k in ks:
        S_e = S_e_full[:k]
        S_d = S_d_full[:k]
        rnd_err, e_err, d_err = [], [], []
        for x in signals:
            S_r = random_selection(N, k, rng=rng)
            noise_r = noise_std * rng.standard_normal(k)
            noise_e = noise_std * rng.standard_normal(k)
            noise_d = noise_std * rng.standard_normal(k)
            rnd_err.append(_rel_rmse(x, bandlimited_reconstruct(x[S_r] + noise_r, S_r, U_r)))
            e_err.append(_rel_rmse(x, bandlimited_reconstruct(x[S_e] + noise_e, S_e, U_r)))
            d_err.append(_rel_rmse(x, bandlimited_reconstruct(x[S_d] + noise_d, S_d, U_r)))
        results["random"].append(np.asarray(rnd_err))
        results["e_optimal"].append(np.asarray(e_err))
        results["d_optimal"].append(np.asarray(d_err))

    ks_arr = np.asarray(ks)
    stats = {
        name: (
            np.array([arr.mean() for arr in curves]),
            np.array([arr.std() / np.sqrt(len(arr)) for arr in curves]),
        )
        for name, curves in results.items()
    }

    fig, ax = plt.subplots(figsize=(WIDTH_SINGLE_COL, WIDTH_SINGLE_COL * 0.75))
    for name, style, color in [
        ("random", ("o-", OKABE_ITO[6]), "Random"),
        ("d_optimal", ("s-", OKABE_ITO[1]), "D-optimal"),
        ("e_optimal", ("^-", OKABE_ITO[0]), "E-optimal"),
    ]:
        mean, sem = stats[name]
        marker, c = style
        ax.plot(ks_arr, mean, marker, color=c, label=color)
        ax.fill_between(ks_arr, mean - sem, mean + sem, color=c, alpha=0.15, linewidth=0)

    ax.axvline(r, color="k", linestyle=":", linewidth=0.5)
    ax.set_yscale("log")
    ax.set_xlabel("Number of samples $k$")
    ax.set_ylabel("Reconstruction relative RMSE")
    ax.set_title(
        f"Noisy bandlimited sampling on SBM "
        f"($N$={N}, $r$={r}, $\\sigma$={noise_std})"
    )
    ax.legend(loc="upper right")
    ylim = ax.get_ylim()
    ax.text(r + 0.5, ylim[0] * 3, "Thm 1 bound\n$k^* \\geq r$", fontsize=5.5)

    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / "hello_gsp.pdf")
    fig.savefig(out / "hello_gsp.png")
    plt.close(fig)

    print(f"Figure saved to {out.resolve()}")
    i0 = 0
    print(f"\nSanity check at k = r = {ks[i0]} (noise_std = {noise_std}):")
    print(f"  Random     rel RMSE = {stats['random'][0][i0]:.4e}")
    print(f"  D-optimal  rel RMSE = {stats['d_optimal'][0][i0]:.4e}")
    print(f"  E-optimal  rel RMSE = {stats['e_optimal'][0][i0]:.4e}")
    print("\nUnder noise, E-/D-optimal should outperform random at k ≈ r by")
    print("exploiting larger sigma_min(U_r[S]) and thus less noise amplification.")


if __name__ == "__main__":
    main()
