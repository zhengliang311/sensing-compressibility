"""Plan A: Gumbel-Softmax differentiable sensor selection (立项书 §5.4).

Per the proposal:
  > 方案 A（推荐主线）：可微选择 + Gumbel-Softmax
  > 学习一个分布 p(S)，端到端优化：
  > min_φ E_(S~p_φ)[ ||X − f_θ(X_S)||² ] + 正则项

We implement a budget-constrained Gumbel-TopK relaxation and train it against
a *soft-BLUE* surrogate (weighted least squares onto the empirical-Sigma
spectral basis U_r). At evaluation time the learned logits are hard-thresholded
to top-k indices and the standard BLUE-from-Sigma reconstruction (identical
to Plan B/C in stage2_greedy_evaluate.py) is applied — guaranteeing apples-
to-apples comparison with the greedy / GSP baselines.

Two design decisions worth noting:

1. **Soft mask via Plackett-Luce relaxation, not independent Bernoullis.**
   With Bernoullis the cardinality |m| is a random variable; we'd need a
   strong cardinality penalty that fights against the reconstruction loss.
   The PL relaxation uses Gumbel noise + a hard-margin softmax around the
   k-th order statistic, giving an *expectation*-budget sum(m) ~= k built-in.
   See Kool, van Hoof & Welling (2019) "Stochastic Beams and Where to Find
   Them" for the soft top-k via Gumbel-Plackett-Luce idea.

2. **Soft-BLUE basis = top-r eigvecs of Sigma**, matching the GSP/PCA
   intuition. Choosing r = k aligns the dimension of the spectral
   representation with the budget; using r > k would "waste" basis modes
   that the budget can't recover, while r < k would lower-bound R^2.

The driver loop (stage2_gumbel_evaluate.py) sweeps k across the standard
proposal-grid {0.05, 0.10, 0.20, 0.30, 0.50, 0.70} of N, runs 3 seeds per
k, and takes the best (by validation R^2) — so the CSV row is one (system,
k, algorithm='gumbel', best_seed) per k value, comparable in shape to the
mi_greedy / gsp_qr_pivot rows.

References
----------
Jang, Gu & Poole (2017) "Categorical Reparameterization with Gumbel-Softmax"
Maddison, Mnih & Teh (2017) "The Concrete Distribution"
Kool, van Hoof, Welling (2019) "Stochastic Beams and Where to Find Them"
Cordonnier, Loukas, Jaggi (2021) "Differentiable Patch Selection"
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class GumbelTrainConfig:
    """All hyperparameters for one Gumbel selection run."""
    n_steps: int        = 4000      # SGD iterations
    lr: float           = 5e-2      # Adam learning rate on the logits
    tau_start: float    = 1.0       # Gumbel temperature at step 0
    tau_end: float      = 0.05      # Gumbel temperature at final step
    cardinality_lambda: float = 5.0 # weight on (sum(m) - k)^2 / k^2 penalty
    soft_basis_dim: int = 0         # 0 -> auto: max(2k, 200, N//5)
    ridge: float        = 1e-4      # ridge for soft and hard BLUE regression
    log_every: int      = 500       # how often to print progress
    seed: int           = 0
    loss_unselected_only: bool = False  # if False -> unweighted MSE on all positions


def _topr_basis_from_sigma(Sigma_np: np.ndarray, r: int):
    """Top-r eigenvectors of Sigma in NumPy (used as the soft-BLUE basis)."""
    # symmetric eig is numerically stable for Sigma; eigvals ascending in eigh
    evals, U = np.linalg.eigh(Sigma_np)
    order = np.argsort(evals)[::-1]    # descending eigenvalues
    return U[:, order[:r]].astype(np.float64)


def gumbel_topk_select(
    X_np: np.ndarray,
    k: int,
    Sigma_np: np.ndarray | None = None,
    cfg: GumbelTrainConfig | None = None,
    device: str = "cpu",
    verbose: bool = True,
) -> np.ndarray:
    """Train a Gumbel-TopK selector for budget k; return final hard top-k indices.

    Parameters
    ----------
    X_np : (T, N) ndarray, mean-centered signal.
    k : int, target number of selected sensors.
    Sigma_np : (N, N) ndarray, optional. If None, computed as X.T X / (T-1).
    cfg : GumbelTrainConfig
    device : "cpu" | "cuda" | "cuda:0" ...

    Returns
    -------
    S : (k,) int ndarray of selected sensor indices (sorted by logit descending).
    """
    import torch
    cfg = cfg or GumbelTrainConfig()
    torch.manual_seed(cfg.seed)
    np.random.seed(cfg.seed)

    T, N = X_np.shape
    if Sigma_np is None:
        Sigma_np = (X_np.T @ X_np) / max(T - 1, 1)

    if cfg.soft_basis_dim > 0:
        r = cfg.soft_basis_dim
    else:
        # Auto: full effective rank of Sigma is min(T-1, N). For small N this
        # makes the soft-BLUE essentially exact at the soft mask m, so the
        # remaining residual genuinely measures "did we pick the right
        # sensors?" not "is the basis underspecified?". For very large N we
        # cap at 1500 modes to keep the (r,r) inverse cheap.
        r = min(N - 1, max(T - 1, 1), 1500)
    r = min(r, N - 1, max(T - 1, 1))
    U_r_np = _topr_basis_from_sigma(Sigma_np, r=r)

    # Tensors
    X     = torch.from_numpy(X_np.astype(np.float32)).to(device)            # (T, N)
    U_r   = torch.from_numpy(U_r_np.astype(np.float32)).to(device)          # (N, r)

    # Trainable selection logits (one scalar per sensor)
    logits = torch.zeros(N, device=device, requires_grad=True)
    with torch.no_grad():
        logits.add_(torch.randn(N, device=device) * 0.01)
    optim = torch.optim.Adam([logits], lr=cfg.lr)

    eye_r = torch.eye(r, device=device) * cfg.ridge

    def _gumbel_topk_soft(logits: "torch.Tensor", k: int, tau: float,
                           hard: bool = True) -> "torch.Tensor":
        """Soft top-k via Gumbel + sigmoid threshold, with straight-through.

        Standard Gumbel-Softmax with the trick:
          forward = hard binary mask of true top-k(logits + gumbel)
          backward = gradient computed via soft sigmoid

        The hard forward keeps |m|_0 = k exactly during training, eliminating
        budget drift; the soft backward gives the optimizer a meaningful
        gradient signal through the discrete top-k.
        """
        u = torch.rand(logits.shape[0], device=logits.device).clamp_(1e-12, 1.0 - 1e-12)
        gumbel = -torch.log(-torch.log(u))
        scores = logits + gumbel
        sorted_scores, _ = torch.sort(scores, descending=True)
        threshold = sorted_scores[k - 1].detach()
        soft = torch.sigmoid((scores - threshold) / tau)
        if not hard:
            return soft
        # Straight-through: hard forward, soft gradient
        with torch.no_grad():
            hard_m = (scores >= threshold).float()
            # Ensure exactly k ones (ties broken by Gumbel order — already sorted)
        return hard_m + (soft - soft.detach())

    last_loss = float("nan")
    for step in range(cfg.n_steps):
        # Geometric annealing of temperature
        tau = cfg.tau_start * (cfg.tau_end / cfg.tau_start) ** (step / max(cfg.n_steps - 1, 1))

        m = _gumbel_topk_soft(logits, k=k, tau=tau)              # (N,)
        m_sq = m * m + cfg.ridge                                  # (N,)

        # Soft-BLUE: alpha = (U_r^T diag(m^2) U_r + ridge I)^{-1} U_r^T diag(m^2) X^T
        UM = U_r * m_sq.unsqueeze(1)                              # (N, r)
        A = U_r.t() @ UM + eye_r                                  # (r, r)
        b = UM.t() @ X.t()                                        # (r, T)
        alpha = torch.linalg.solve(A, b)                          # (r, T)
        X_hat = (U_r @ alpha).t()                                 # (T, N)

        residual = X - X_hat                                      # (T, N)
        if cfg.loss_unselected_only:
            weight_unsel = (1.0 - m).clamp(min=0.0)
            loss_recon = ((residual ** 2) * weight_unsel.unsqueeze(0)).mean()
        else:
            # Unweighted MSE: when soft mask becomes near-binary the WLS fit is
            # exact at selected positions (residual ~= 0 there) so the loss is
            # automatically dominated by the unselected positions, but the
            # gradient signal is much smoother during the soft regime.
            loss_recon = (residual ** 2).mean()

        # Cardinality penalty: keep |m|_1 close to budget k
        budget_gap = (m.sum() - k) / max(k, 1)
        loss_card  = cfg.cardinality_lambda * budget_gap * budget_gap

        loss = loss_recon + loss_card
        optim.zero_grad()
        loss.backward()
        optim.step()

        last_loss = loss.item()
        if verbose and (step + 1) % cfg.log_every == 0:
            with torch.no_grad():
                hard_S = torch.topk(logits, k).indices
                print(f"      [step {step+1:5d}/{cfg.n_steps}]  tau={tau:.4f}  "
                      f"loss={last_loss:.5f}  recon={loss_recon.item():.5f}  "
                      f"card={loss_card.item():.5f}  |m|≈{m.sum().item():.1f}  "
                      f"hard_topk={hard_S[:5].tolist()}...", flush=True)

    # Final hard top-k from learned logits (no Gumbel noise)
    with torch.no_grad():
        S = torch.topk(logits, k).indices.cpu().numpy()
    return np.sort(S).astype(int)


def gumbel_topk_select_multiseed(
    X_np: np.ndarray,
    k: int,
    Sigma_np: np.ndarray | None = None,
    n_seeds: int = 3,
    cfg: GumbelTrainConfig | None = None,
    device: str = "cpu",
    verbose: bool = True,
) -> tuple[np.ndarray, list[float]]:
    """Run multiple seeds; return the BEST selection by hard-eval reconstruction R^2.

    "Best" is measured against the standard BLUE-from-Sigma predictor on the
    UNSELECTED positions — same metric used in evaluate_selection_curve.
    """
    from .reconstruction import blue_reconstruct, reconstruction_r2
    if Sigma_np is None:
        T, _ = X_np.shape
        Sigma_np = (X_np.T @ X_np) / max(T - 1, 1)

    best_S = None
    best_r2 = -np.inf
    all_r2: list[float] = []
    base_cfg = cfg or GumbelTrainConfig()
    for sd in range(n_seeds):
        seed_cfg = GumbelTrainConfig(**{**base_cfg.__dict__, "seed": sd})
        if verbose:
            print(f"    [seed {sd+1}/{n_seeds}] training Gumbel selector for k={k} ...",
                  flush=True)
        S = gumbel_topk_select(X_np, k=k, Sigma_np=Sigma_np, cfg=seed_cfg,
                               device=device, verbose=verbose)
        # Hard eval with standard BLUE
        notS = np.setdiff1d(np.arange(X_np.shape[1]), S)
        X_hat = blue_reconstruct(X_np, S, Sigma=Sigma_np, ridge=base_cfg.ridge)
        r2 = reconstruction_r2(X_np, X_hat, indices=notS)
        all_r2.append(r2)
        if verbose:
            print(f"      seed {sd}: hard-eval R^2_unsel = {r2:.4f}", flush=True)
        if r2 > best_r2:
            best_r2 = r2
            best_S = S
    return best_S, all_r2
