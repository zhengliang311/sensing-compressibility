## 1. SHOWSTOPPERS

- **Your âcompressibility ratioâ is not a valid cross-model comparison metric as defined.**  
  In Â§1.1 you define  
  \[
  \rho_\omega(\varepsilon)=1-\frac{r^\ast_\omega(\varepsilon)}{NL},
  \qquad
  \rho_\ell(\varepsilon)=1-\frac{r^\ast_\ell(\varepsilon)}{N}.
  \]
  These are ratios over different ambient dimensions. That makes every comparison of âmultilayer vs single-layer compressibilityâ mathematically polluted by the factor \(L\). In particular, even if Theorem 1 only gives \(r^\ast_\omega = r^\ast_{\bar L}\), you automatically get \(\rho_\omega > \rho_{\bar L}\) for any \(L>1\). So the paper can manufacture âmultilayer gainsâ from normalization alone. This is a **fundamental framing error**.

- **Theorem 1(a) is not proved, and the proof as written is wrong.**  
  In the proof of (T1-a) you say âCauchy interlacing applied to the principal submatrix \(\bar L\) of \(\mathcal L_\omega\).â That is false. \(\bar L\) is a **compression to \(V_c\)** after an orthogonal change of basis, not a principal submatrix in the standard coordinate sense. Interlacing does not apply here.  
  Also, you compare eigenvalues of operators on different dimensions (\(N\) vs \(NL\)) without specifying which \(NL\) eigenvalues of \(\mathcal L_\omega\) you mean. The statement is not even well-posed as written.

- **Theorem 1(b) / (c) are internally inconsistent.**  
  You claim in (T1-c) that the bound tends to zero as \(\omega\to\infty\), but the displayed denominator is \(\min(G_{j_0},\gamma(\omega))\). Since \(G_{j_0}\) is fixed, this bound tends to a **nonzero constant**, not to zero.  
  So the proof contradicts the theorem. If you intended the denominator to be \(\gamma(\omega)\), then the displayed formula is wrong. If you intended \(\min(G_{j_0},\gamma(\omega))\), then the convergence claim is false.

- **The DavisâKahan application is not rigorous and the cluster stability claim is unjustified.**  
  You define the perturbed projector âby the same cluster boundary across the gap,â but you never prove that the cluster boundary survives under perturbation. If \(G_{j_0}\) is small, the cluster can merge or reorder. DavisâKahan does not let you wave this away. You need a contour-based projector or a bona fide separation condition.  
  As written, (T1-b) and especially (T1-d) are not valid.

- **The finite-step convergence statement (T1-d) does not follow from the given assumptions.**  
  Your margin condition on cumulative energy does not imply rank stability of the spectral projectors. You then invoke âprojectors close in operator norm must agree in rank,â which is only true under a **strict norm bound \(<1\)**, and you never derive that from the hypothesis of (T1-d).  
  So (T1-d) is not proved.

---

## 2. SUBSTANTIVE CONCERNS

- **Lemma 1 is basically correct, but the assumptions are under-specified.**  
  You are implicitly assuming every \(D_\ell\) is invertible so that \(D_\ell^{-1/2}\) exists. That requires every node to have positive degree in every layer, or an explicit convention for isolated vertices. State this.

- **Lemma 2 is consistent with your Kronecker convention, but the notation is sloppy.**  
  Your decomposition
  \[
  v=\sum_{k=1}^L \phi_k\otimes w_k
  \]
  is correct for \(L^{(c)}\otimes I_N\), and \(v\in V_c^\perp \iff w_1=0\) is fine.  
  But then \(\sigma_{\min}(\Pi_c^\perp \mathcal L_\omega \Pi_c^\perp)\) is not a literal matrix singular value unless you identify the restriction as an operator on \(V_c^\perp\). Say that explicitly.

- **Lemma 3âs bound \(\|B\|_{\mathrm{op}}\le 2\) is correct as an upper bound, but your wording is misleading.**  
  \(B\) is a compression \( \Pi_c \mathcal L_{\mathrm{intra}}\Pi_c^\perp\), not a âsubmatrixâ in the usual coordinate sense. The inequality
  \[
  \|B\|\le \|\mathcal L_{\mathrm{intra}}\|
  \]
  is fine. The danger is that readers may misread this as a claim about a literal block norm. Donât.

- **Theorem 1(a) implicitly assumes a specific eigenvalue matching that you never define.**  
  You write \(\lambda_i(\bar L)-\lambda_i(\mathcal L_\omega)\), but \(\mathcal L_\omega\) has \(NL\) eigenvalues. Which \(i\) are you matching? Bottom \(N\)? Bottom \(j_0\)? This needs to be explicit.

- **The â\(\gamma(\omega)>4\)â threshold is not tight and is presented as if it were meaningful.**  
  It is only a crude sufficient condition, and even then it is not used coherently in the proof. Donât sell it as anything more.

- **Corollary 1.1 is conceptually wrong in its current form.**  
  It compares \(\rho_\omega\) and \(\rho_\ell\), but these ratios are normalized by different ambient dimensions. The equivalence you state is not a meaningful theorem about âmultilayer advantage.â

- **Example B is fine mathematically, but the narrative is too loose.**  
  The actual gain there is in \(r^\ast\): from \(2\) down to \(1\). The \(\rho\)-gain is a derived consequence of your normalization choice, not the primary mathematical fact.

---

## 3. MATHEMATICAL CORRECTNESS

### Lemma 1: consensus restriction
- The calculation
  \[
  \tilde y^\top L_{\mathrm{intra}}\tilde y = \frac{1}{L}\sum_\ell y^\top L_\ell y = y^\top \bar L y
  \]
  is correct.
- The inter-layer term vanishes because \(L^{(c)}\mathbf 1_L=0\), also correct.
- The identification of the compressed operator with \(\bar L\) through the isometry \(y\mapsto \frac1{\sqrt L}\mathbf 1_L\otimes y\) is correct.
- Verdict: **correct**.

### Lemma 2: orthogonal-complement lower bound
- Your Kronecker ordering is consistent: with layer index first, \(L^{(c)}\otimes I_N\) acts as expected on \(\phi_k\otimes w_k\).
- For \(v\in V_c^\perp\), the condition \(w_1=0\) is correct.
- The bound
  \[
  v^\top(L^{(c)}\otimes I_N)v \ge \mu_\star^{(c)}\|v\|^2
  \]
  on \(V_c^\perp\) is correct.
- Since each \(L_\ell\succeq 0\), adding \(L_{\mathrm{intra}}\) preserves the lower bound.
- Verdict: **correct**, though the operator-restriction notation needs cleanup.

### Lemma 3: block-coupling norm
- The claim that the inter-layer block has zero off-diagonal coupling between \(V_c\) and \(V_c^\perp\) is correct because \(L_{\mathrm{inter}}\) annihilates \(V_c\).
- Hence
  \[
  B=\Pi_c L_{\mathrm{intra}}\Pi_c^\perp.
  \]
- The norm bound
  \[
  \|B\|_{\mathrm{op}}\le \|L_{\mathrm{intra}}\|_{\mathrm{op}}
  \]
  is fine by compression norm monotonicity.
- And since \(L_{\mathrm{intra}}\) is block diagonal in the original basis,
  \[
  \|L_{\mathrm{intra}}\|=\max_\ell \|L_\ell\|\le 2
  \]
  is correct for normalized Laplacians.
- Verdict: **correct as an inequality**, but do not call it a principal-submatrix argument.

### Theorem 1(a): eigenvalue stability
This is the weak point.

- **Wrong interlacing claim.**  
  \(\bar L\) is not a principal submatrix of \(\mathcal L_\omega\). Cauchy interlacing does not apply.

- **Indexing is undefined.**  
  \(\lambda_i(\bar L)\) and \(\lambda_i(\mathcal L_\omega)\) do not live in the same index space.

- **Schur complement step is mishandled.**  
  You write: âthis \(\lambda\) is an eigenvalue of \(S(\lambda)\).â  
  That is wrong. The correct statement is: \(\lambda\) is an eigenvalue of \(\mathcal L_\omega\) iff \(0\) is an eigenvalue of the Schur complement \(S(\lambda)\), provided the inverse exists. You cannot collapse that distinction.

- **The bound \(\|B(D-\lambda I)^{-1}B^\top\|\le \|B\|^2/\gamma(\omega)\) is plausible**, but the subsequent inference about individual eigenvalue shifts is not properly derived.

- Verdict: **proof invalid as written**. The estimate may be salvageable, but not from the argument shown.

### Theorem 1(b): projector stability
- The use of DavisâKahan in principle is reasonable, but the implementation is sloppy.
- The correct separation for the cluster projector of \(M_0\) is the actual spectral distance from the chosen cluster to the rest of \(\sigma(M_0)\). You substitute \(\min(G_{j_0},\gamma(\omega))\) without proving that this is the right gap.
- Worse, your statement that the perturbed projector is âdefined by the same cluster boundary across the gapâ is circular. That is exactly what must be proved.
- The condition \(\gamma(\omega)>4\) is not what DavisâKahan asks for. If you want rank preservation, you need a condition relative to \(\|E\|\), and you need to say so.
- Verdict: **not rigorous**.

### Theorem 1(c): energy convergence
- Your inequality
  \[
  |x^\top(P-Q)x|\le 2\|P-Q\|+\|P-Q\|^2
  \]
  is standard and fine.
- But plugging in your version of (T1-b) yields a bound with \(\min(G_{j_0},\gamma(\omega))\) in the denominator.
- Since \(G_{j_0}\) is fixed, this does **not** go to zero as \(\omega\to\infty\). So the sentence âthe right-hand side tends to zero as \(\omega\to\infty\)â is false.
- Verdict: **mathematically inconsistent**.

### Theorem 1(d): finite-step convergence
- The margin condition on cumulative energy does not by itself fix the rank of the relevant projector.
- The sentence âa projector continuous in operator norm is rank-continuousâ is too vague and, as used here, unsupported.
- You need an explicit condition such as \(\|P-Q\|<1\), and you need to derive it from the previous bound. You do not.
- Verdict: **unproved**.

### Sharpness Example B
- For \(L_1\) and \(L_2\) as two disjoint-edge graphs on four vertices, the normalized Laplacians do have spectrum
  \[
  \{0,0,2,2\}.
  \]
- The all-ones vector lies in both kernels, so \(r^\ast_\ell(\varepsilon)=2\) for any \(\varepsilon<1\). Hence
  \[
  \rho_\ell = 1-\frac{2}{4}=\frac12.
  \]
- The averaged Laplacian is the normalized Laplacian of a weighted \(K_{2,2}\) with edge weights \(1/2\), whose spectrum is
  \[
  \{0,1,1,2\}.
  \]
  So \(\dim\ker(\bar L)=1\), hence \(r^\ast_{\bar L}=1\) and
  \[
  \rho_{\bar L}=1-\frac14=\frac34.
  \]
- Verdict: **correct**.

---

## 4. PRESENTATION & FRAMING

- **Stop using âcompressibility ratioâ the way you do now.**  
  It is a bad metric for comparing operators on different ambient dimensions. Use \(r^\ast\) or the per-sensor-equivalent bandwidth \(k^\ast\) directly. If you insist on \(\rho\), then do not compare \(\rho\) across different \(L\).

- **The theorem title and narrative overpromise.**  
  âMultilayer compressibility theoremâ suggests a general structural result. What you actually have is a block-perturbation statement about a very specific lifted operator and its consensus restriction.

- **The supplement mixes operator theory with sampling-theory language too casually.**  
  You say the theorem is not a sensor-count recoverability theorem, which is correct. But elsewhere the surrounding prose still reads as if \(\rho\) implies recoverability. Tighten that separation.

- **Extended Data Fig. 1b: âuniformly well-conditionedâ is not justified by \(\lambda_{\max}\le 2\).**  
  Bounded spectral radius is not the same as good conditioning. You need a lower bound away from 0 on the nonzero spectrum if you want to make that claim.

- **Table S2âs âstrict gainâ labels are numerically flimsy.**  
  Differences of \(0.1\)â\(0.3\) percentage points are not meaningful at the tolerance level you admit. Do not call those âstrictâ wins.

- **The basis-invariance remark is good, but it exposes the weakness of the previous version.**  
  That should be presented as a correction of a prior error, not just as a convenience.

---

## 5. SUGGESTED REVISIONS

1. **Redefine the comparison metric.**
   - Compare \(r^\ast\) or \(k^\ast\), not \(\rho\), across different \(L\).
   - If you keep \(\rho\), define it only for fixed ambient dimension.

2. **Rewrite Theorem 1(a) completely.**
   - State exactly which \(N\) eigenvalues of \(\mathcal L_\omega\) are being compared.
   - Replace the Cauchy interlacing claim with a proper minâmax or Schur-complement perturbation argument.
   - Fix the eigenvalue-indexing mismatch.

3. **Replace the DavisâKahan argument in (b) with a contour-projection statement.**
   - Define the spectral projector by a contour enclosing the cluster.
   - State the exact spectral separation condition.
   - Do not use âsame cluster boundary across the gapâ unless you prove cluster persistence.

4. **Fix (T1-c).**
   - Either:
     - change the denominator to something that actually scales with \(\omega\), or
     - remove the claim that the bound tends to zero.
   - Right now the theorem contradicts itself.

5. **Rewrite (T1-d).**
   - Require an explicit operator-norm bound like \(\|P-Q\|<1\).
   - Prove that this implies rank stability.
   - Then derive equality of \(r^\ast\).

6. **Clean up Lemma 3 terminology.**
   - Say âcompressionâ instead of âsubmatrix.â
   - Clarify that the norm bound is on the compressed operator in an adapted orthonormal basis.

7. **Add the missing assumptions.**
   - Positive degrees in every layer.
   - Precise eigenvalue ordering conventions for \(\mathcal L_\omega\).
   - Explicit handling of multiplicities and degenerate eigenspaces.

8. **Tone down the empirical claims in the captions and tables.**
   - Replace âstrict multilayer gainâ with ânumerically larger under the chosen normalization,â unless you are actually comparing \(r^\ast\) or \(k^\ast\) directly.
   - Do not attribute tiny differences to theory unless they exceed solver tolerance by a comfortable margin.

If you want, I can also give you a line-by-line corrected proof of Lemma 3 and a replacement proof sketch for Theorem 1(a)â(d).