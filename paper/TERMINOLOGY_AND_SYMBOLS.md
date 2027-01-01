# Canonical Terminology and Symbol Table (`paper/TERMINOLOGY_AND_SYMBOLS.md`)

Updated for Round 1 cohesive revision (`main_round2.pdf`).

## 1. Mathematical Symbols (Zero Collisions)

| Symbol | Definition | Scope / Notes |
| :--- | :--- | :--- |
| $X \in \mathbb{R}^{T \times N}$ | Raw spatio-temporal observation matrix ($N$ physical sites, $T$ time steps) | Physical units |
| $M \in \{0,1\}^{T \times N}$ | Binary observation availability mask ($1$ observed, $0$ missing) | Distinct from second moment $\Omega$ |
| $\mu_i, \sigma_i > 0$ | Training-only site mean and standard deviation | Computed strictly on valid training entries |
| $Z \in \mathbb{R}^{T \times N}$ | Standardized signal $Z_{ti} = (X_{ti} - \mu_i)/\sigma_i$ | Missing entries zero-filled only for Gram/spectral/causal inputs |
| $G = T^{-1} Z_{\mathrm{tr}}^\top Z_{\mathrm{tr}}$ | Standardized training Gram matrix ($\lambda_k$ eigenvalues, $p_k = \lambda_k / \sum_j \lambda_j$) | Used for $d_{\mathrm{eff}}$ |
| $d_{\mathrm{eff}} \in [1, N]$ | Standardized effective rank $\exp(-\sum_{p_k>0} p_k \log p_k)$ | Signal compressibility |
| $c_\sigma \in [0, 1]$ | Normalized variance-entropy concentration $1 - H(\sigma^2)/\log N$ | Approaches $1$ iff $H(\sigma^2) = o(\log N)$ |
| $\mathcal{L}_\omega, L_\ell, L^c, \bar{L}_w$ | Supra-Laplacian, $L$ symmetric normalized layer Laplacians, inter-layer Laplacian, adaptive convex combination | Proposition 1 |
| $\varepsilon_{\mathrm{spec}} \in (0, 1)$ | Spectral energy truncation tolerance (distinct from service tolerance $\varepsilon$) | Default $0.05$ (95% energy) |
| $r^\ast_\omega(\varepsilon_{\mathrm{spec}})$ | Ascending supra-Laplacian mode count capturing $\ge (1-\varepsilon_{\mathrm{spec}})\|Jx\|_2^2$ | Proposition 1 |
| $K_{\mathrm{optw}}, K_{\mathrm{phys}}, K_{\mathrm{op}}$ | Adaptive multilayer, physical-only, and general operational graph bandwidths | Graph-mode alignment |
| $\hat{\Sigma}_{\mathrm{LW}}, \tilde{\Sigma}_{\mathrm{cov}}, \tilde{\Sigma}_{\mathrm{prec}}$ | Ledoit--Wolf shrinkage, covariance-fused, and precision-fused standardized covariances | Decoupled selection |
| $H_r, \mathcal{C}_r, C = |\mathcal{C}_r|$ | Disjoint 10% held target set, candidate installation set, and candidate pool cardinality | $r \in \{0,1,2\}$ |
| $\mathcal{B}(C) = \{b_1 < \dots < b_m\}$ | Canonical floor-of-capacity positive budget grid capped at $\lfloor 0.70 C \rfloor$ | $b = 0$ evaluated separately |
| $E_k = R(b_k, W)$ | Realized raw unsmoothed error at budget $b_k$ over window $W$ | Physical or equal-site standardized |
| $s_0 > 0$ | Training zero-sensor climatology reference scale ($\sqrt{\sum n_i^{\mathrm{tr}}\sigma_i^2/\sum n_i^{\mathrm{tr}}}$ phys; $1$ std) | Threshold $t = \varepsilon s_0$ or $r s_0$ |
| $K, F_k = \Pr(K \le k)$ | First passing budget index ($K = \infty$ if no-hit) and first-hit CDF | Proposition 2: $\Pr(E_k \le t) = F_k - \Pr(K<k, E_k>t)$ |
| $a_\varepsilon \in \{0.50, 0.20\}$ | Scale parameter for descriptive design-only survival prior | Distinct from grid size $m$ |
| $L_{\mathrm{dir}}(W), \Pi, P, T$ | Chung directed Laplacian from 0.85-damped PageRank walk on $W$ | Reversed uses $W^\top$ before walk construction |
| $Q_1$ | Positive-mode symmetric spatial topology retention vs 25 R1 matched rewired graphs | Minimum empirical rank $1/26$ |
| $\Omega, \hat{\Omega}, \Omega_m, Q_H, B_A, B_\Omega$ | Evaluation second moment, historical proxy $\hat{\Sigma}_{\mathrm{LW}}$, mask-conditional moment, variance weights, linear gains | Covariance-mismatched risk |
| $D, F, A, U, S$ | Declarations, failed declarations, achievable queries, false abstentions, successes ($S = D - F$) | Partition: $F_{\mathrm{alt}} = A - U - S$, $F_{\mathrm{none}} = D - A + U$ |

## 2. Preferred Plain-Language Terminology & Crosswalk

- Prefer **"graph-mode alignment"** over "spatial observability".
- Prefer **"failed recommendations"** / **"missed opportunities"** alongside exact `FF` / `FA` definitions.
- Prefer **"single-policy absolute eligibility screen"** (Table S4: `Abs. screen`) separate from **"preregistered comparative G3 gain"**.
- Keep binding `Round17_TierW_Ruling.md` phrases exact: `Level 1`, `M2`, `G3`, `Option B`, `Undefined (infeasible comparator)`, `post hoc`, and both verbatim custody quotes.
- Full plain-language-to-JSON identifier mapping lives in Supplementary Table S7.
