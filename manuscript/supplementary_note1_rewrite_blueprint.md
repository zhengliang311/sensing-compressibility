# Supplementary Note 1 Rewrite Blueprint

Purpose: replace the current over-strong theorem with a rigorous, conservative
operator-correspondence statement that can survive mathematical review.

## Current Risk

The current Note still contains several mathematically fragile claims:

- It describes the averaged Laplacian as a principal submatrix of the multilayer operator.
- It invokes Cauchy interlacing in a setting where the averaged operator is a compression, not a coordinate principal submatrix.
- The Davis-Kahan bound uses `min(G, gamma(omega))`, which does not tend to zero when `G` is fixed.
- The theorem language can be misread as a sensor-count recoverability theorem.
- The comparison of `rho` across `N` and `NL` spaces is vulnerable unless the primary quantity is `k*`.

## Revised Mathematical Target

State a strong-coupling correspondence, not a universal multilayer advantage theorem.

### Proposition 1: Consensus-Space Compression

Let

`L_omega = blockdiag(L_1, ..., L_m) + omega (L_c \otimes I_N)`

with each `L_i` symmetric PSD normalized Laplacian and `L_c` the path-graph
coupling Laplacian. Let `V_c = span{1_m / sqrt(m)} \otimes R^N` and let
`U_c: R^N -> V_c` be the consensus isometry. Then

`U_c^T L_omega U_c = (1/m) sum_i L_i = L_bar`.

This is exact for every `omega`; no asymptotic statement is needed.

### Proposition 2: Orthogonal-Complement Separation

On `V_c^perp`,

`L_omega >= omega * mu_2(L_c) I`.

Because `L_intra >= 0`, this gives a clean block separation between the
consensus band and the layer-disagreement band for large `omega`.

### Proposition 3: Low-Spectrum Projector Convergence

For any fixed spectral cluster of `L_bar` separated by a positive gap from the
rest of `sigma(L_bar)`, and for sufficiently large `omega`, the corresponding
low-spectrum spectral projector of `L_omega` converges in operator norm to the
lifted projector of `L_bar`.

Use a block-operator perturbation / Schur complement / contour projector
argument. Avoid Cauchy interlacing.

The bound should scale like `O(1/omega)` under explicit separation assumptions,
not `1 / min(G, gamma)`.

### Proposition 4: Energy-Capture Convergence

For a lifted signal `x_tilde = 1_m \otimes x`, cumulative projector energy of
low clusters of `L_omega` converges to cumulative projector energy of `L_bar`.

This justifies using the averaged operator as the strong-coupling limit of the
multilayer spectral diagnostic.

### Corollary: Effective Bandwidth Correspondence

If the target energy threshold is separated by a nonzero margin from all cluster
cumulative energies of `L_bar`, then the effective cluster bandwidth selected by
`L_omega` equals that of `L_bar` for sufficiently large `omega`.

Phrase carefully:

- This concerns spectral bandwidth of an operator-signal pair.
- It is not a theorem that `k*` sensors reconstruct the signal.
- Sampling/reconstruction requires an additional restricted-Fourier condition
  and a reconstruction model.

## Metric Language

Primary comparison quantity:

- `k*(epsilon)`: per-sensor-equivalent effective bandwidth.

Secondary display quantity:

- `rho = 1 - k*/N`, only after defining `k*`.

Avoid claiming that multilayer advantage follows from the theorem. The theorem
only relates the strong-coupling multilayer operator to `L_bar`. Whether `L_bar`
has lower `k*` than each layer is empirical and dataset-dependent.

## Manuscript Consequences

Replace:

- "Theorem 1 winner" -> "best multilayer configuration"
- "strictly greater compressibility" -> "lower effective bandwidth in the current sweep"
- "spectral ceiling" -> "spectral reference"
- "no linear reconstruction can" -> "below the graph-bandlimited identifiability count; consistent with lower R2"

## New Note Structure

1. Setting and notation.
2. Projector-based effective bandwidth.
3. Consensus compression lemma.
4. Orthogonal-complement separation lemma.
5. Strong-coupling projector correspondence proposition.
6. Energy-capture and effective-bandwidth corollary.
7. What the result does and does not say.
8. Finite-omega numerical check.
9. Relation to sampling and reconstruction.
