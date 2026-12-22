## 1. SHOWSTOPPERS

- **The manuscript cannot keep the dataset count straight.**  
  You repeatedly claim **ânine sensor systemsâ** in the abstract, introduction, results, figure captions, and bootstrap slope analysis, but the Methods/Results actually enumerate **10 distinct systems**:
  - 4 PeMS districts: D4, D5, D6, D7
  - 3 TAMU systems: load, voltage 2k, voltage 10k
  - 3 EPA systems: California, US 2024, US 2018â2024  
  That is 10, not 9. This is not a cosmetic typo. It directly breaks:
  - the bootstrap CI over â9 systems,â
  - the slope fit in Fig. 1c,
  - the âfive of nine systemsâ claim,
  - every denominator used in the summary statistics.  
  This alone is enough for major revision.

- **You have blatant temporal leakage and no true held-out evaluation.**  
  In Methods you explicitly say:  
  > âTrain/test temporal splitting was not enforced separately for graph construction and reconstruction â the same time window was used for both.â  
  That is fatal for the reconstruction claims. You are building Pearson/MI/Granger layers from the same data used to evaluate selection and reconstruction. The graph and covariance are being fit on the evaluation window. Calling this âheld-out reconstructionâ is misleading. It is not held out in any meaningful sense.  
  This invalidates the strength of essentially every performance claim in Results, including:
  - the MI-greedy vs GSP-QR comparison,
  - the transfer results,
  - the âbasis mismatchâ diagnosis,
  - the robustness experiments.

- **The cost-savings section is not defensible as written.**  
  You extrapolate from a few synthetic/observational systems to national-scale savings by multiplying compressibility ratios with deployment counts and unit costs. That is not a defensible engineering estimate. The selected fractions come from:
  - small PeMS districts,
  - synthetic TAMU grids,
  - EPA monitor snapshots,  
  yet you scale them to â50,000 loops,â â4,000 PMUs,â and â4,600 EPA monitorsâ as if the same redundancy structure held nationwide. It does not.  
  These numbers are scenario illustrations at best, not publishable savings estimates.

- **The âmultiple equivalent sparse representationsâ claim is overreaching and not actually established.**  
  Your evidence is:
  - mean Jaccard overlap of 0.16 across method pairs,
  - MI-greedy vs GSP-QR overlap of 0.109,
  - similar \(R^2\) under the same linear decoder.  
  That does **not** demonstrate a new sparse-representation phenomenon. It demonstrates that two different heuristics on a redundant system can pick different sensors and still work. That is mundane, not a new representation theorem.  
  The D7 overlap of 0.001 is an outlier so extreme that it should trigger a code audit, not a broad conceptual claim.

- **Your âcross-grid transferâ result is weak and likely unsurprising because the grids are synthetic and generated under a common pipeline.**  
  ACTIVSg2000 â ACTIVSg10k transfer within 1â2 percentage points is not strong evidence of generalizable transfer across power grids. It is transfer across two related synthetic test cases produced by the same modeling assumptions, same feature design, and same simulator family. That is much weaker than what the prose implies.

---

## 2. SUBSTANTIVE CONCERNS

- **The abstract is overloaded with numbers that are not all supported cleanly in the manuscript.**  
  Examples:
  - âstrictly greater spectral compressibility in five of nine systemsâ  
  - âlargest gain +87.5 percentage points at \(\varepsilon = 0.05\)â  
  - âwithin 1 percentage point on six of nine systemsâ  
  - â11% overlap on averageâ  
  - â1.1 pp of native selectionâ  
  - âcold-start within 2.5 ppâ  
  - âTAMU V 2k \(\rho(0.20)=0.93\)â  
  These are presented as if they are all robust headline findings, but many depend on arbitrary thresholds, on the same data used for graph construction, and on a search over 45 multilayer configurations. The abstract reads like a results dump, not a controlled summary.

- **Your multilayer improvement claim is inflated by asymmetric model search.**  
  You search over:
  - 15 non-empty layer subsets,
  - 3 values of \(\omega\),  
  for 45 multilayer configurations per system and \(\varepsilon\), then compare against a best single-layer baseline.  
  That is not a fair comparison unless you correct for the much larger multilayer search space. Otherwise the multilayer result is partly a max-over-many artifact.

- **The âbest single-layer baselineâ comparison is also numerically inconsistent.**  
  You state the multilayer search includes singleton subsets, so the multilayer optimum should be at least as good as the best single-layer baseline. Then you report a \(-1\) pp gap for EPA California and explain it away as eigensolver tolerance. That is not rigorous. If the search includes the singleton subsets, the only honest statement is that the observed gap is a numerical artifact or a pipeline inconsistency. Do not convert a tolerance issue into a substantive result.

- **The Jaccard baseline is presented too confidently.**  
  You claim the expected overlap of two random size-\(k\) subsets is  
  \[
  \frac{k}{2N-k}.
  \]  
  That is not the exact expected Jaccard index; it is a heuristic obtained by plugging the expected intersection into the ratio. The expectation of a ratio is not the ratio of expectations.  
  If you want a null benchmark, simulate it.

- **The transfer classifier is just imitation of MI-greedy, not discovery of a portable law.**  
  You train logistic regression to predict whether a sensor belongs to the MI-greedy set on other districts. That means you are learning to mimic one heuristic using metadata. It is not a principled transfer theory.  
  To make this meaningful, you would need baselines like:
  - simple geographic heuristics,
  - degree/centrality,
  - traffic volume ranking,
  - random-feature logistic regression,
  - a direct comparison to native selection with proper temporal holdout.

- **The Granger layer is statistically under-justified.**  
  Pairwise OLS Granger with max lag 3, BH correction, and top-\(K\) restriction for \(N \ge 5000\) is not enough to justify a causal layer in these nonstationary infrastructure systems. There is no stationarity check, no residual diagnostics, no sensitivity analysis to lag choice, and no guarantee the restricted candidate set does not bias the graph structure.

- **The paper conflates structural redundancy with reconstruction quality.**  
  High spectral compressibility does not automatically imply high deployable reconstruction quality under empirical covariance MMSE. You repeatedly imply that it should, then treat exceptions as âbasis mismatch.â That is too convenient. The gap could come from:
  - non-Gaussianity,
  - nonstationarity,
  - covariance estimation error,
  - temporal leakage,
  - decoder misspecification,
  - selection bias.  
  You do not isolate any of these.

- **The discussion of TAMU V 2k is too deterministic.**  
  You present the \(\rho(0.20)=0.93\) vs \(R^2=0.48\) mismatch as if the covariance rank âexplainsâ the failure. It does not. At best it is one heuristic diagnostic. You have not shown that effective covariance rank is the operative bottleneck. You have only shown that one chosen linear decoder performs poorly.

- **The robustness analysis is not really robust enough to support the language used.**  
  You test only three failure modes, and two of them are tied to the same covariance estimate that already underlies the reconstruction. The âspectral-ceiling decompositionâ is heuristic, not a theorem. Calling the residual âalgorithmic fragilityâ is too strong.

- **The two methods having similar \(R^2\) does not imply they sample the same low-frequency subspace.**  
  Similar decoder performance under the same reconstructor only means both selected sets are adequate for that decoder. It does not imply equivalence of sparse representations, nor that the methods are drawing from the same spectral geometry.

- **The cost and CO\(_2\) figures are under-grounded.**  
  You cite:
  - unit costs,
  - counts,
  - lifecycle CO\(_2\) per sensor,  
  but the reduction fractions come from unrelated datasets and synthetic settings. The resulting dollar and carbon totals are not credible as policy numbers. They are scenario sketches.

- **The manuscript claims âreal PMU streams are beyond data-access scope,â but then still leans on power-grid operational conclusions.**  
  That is too much inference from synthetic data. You should sharply limit the claims about power-grid deployment.

---

## 3. MATHEMATICAL CORRECTNESS

- **Theorem 1 / Note S1 is not auditable here.**  
  The manuscript repeatedly refers to:
  - âTheorem 1,â
  - âTheorem 1â²,â
  - Schur-complement and DavisâKahan bounds,
  - convergence to an averaged Laplacian as \(\omega \to \infty\).  
  But the proof is not present in the main text. As a reviewer, I cannot verify any of it. Since the main claims depend on this theorem, that is a problem.

- **Your convergence claim needs explicit eigengap assumptions.**  
  The statement  
  > âas \(\omega \to \infty\) the multilayer ratio converges to that of an averaged Laplacianâ  
  is not automatic. To make it true, you need:
  - a precise invariant subspace statement,
  - control of the eigengap separating the consensus subspace from the orthogonal complement,
  - a proof that the energy threshold \((1-\varepsilon)\) does not cross eigenvalue degeneracies under perturbation.  
  Without those assumptions, the spectral-projector definition of \(\rho(\varepsilon)\) can jump discontinuously.

- **The normalization \(k^\ast = r^\ast/L\) is ad hoc unless you prove it is the right invariant quantity.**  
  You define
  \[
  \rho_\omega(\varepsilon)=1-\frac{r^\ast_\omega(\varepsilon)}{NL}.
  \]
  This assumes the effective dimension scales linearly with layer count in a way that makes per-sensor bandwidth comparable across different \(L\). That is not obvious.  
  If the lifted signal is \(\mathbf 1_L \otimes \mathbf x\), then energy is duplicated across layers. You need to justify why dividing the invariant-subspace dimension by \(L\) is the right normalization rather than a post hoc rescaling.

- **Your claim that \(k\) must âapproximately reachâ the effective rank for linear-MMSE success is not a theorem.**  
  It is an informal heuristic. Effective rank of \(\widehat\Sigma\) does not by itself determine recoverability from a subset of sensors. Recoverability depends on:
  - alignment of principal components with selected coordinates,
  - conditioning of \(\widehat\Sigma_{S,S}\),
  - noise structure,
  - temporal dependence.  
  You cannot use effective rank as a sufficient explanation for \(R^2=0.48\).

- **The statement âno linear reconstruction can recover better than residual energy \(1-r^\ast/N\)â is wrong as written.**  
  \(r^\ast\) is a spectral-compressibility quantity from the multilayer Laplacian. It is not a bound on the performance of covariance-based MMSE reconstruction. Those are different operators on different spaces.  
  This is exactly the kind of statement that needs a proof and, as written, does not have one.

- **The âspectral-ceiling decompositionâ is not mathematically grounded.**  
  You write:
  \[
  \alpha_{\mathrm{actual}} = \alpha_{\mathrm{ceiling}} + \alpha_{\mathrm{residual}}.
  \]
  But \(\alpha_{\mathrm{ceiling}}\) is itself a heuristic interpolation from \(\rho_\omega(\varepsilon)\). This is not a decomposition in any rigorous sense. It is a narrative partition of a fitted slope.

- **Your random-subset Jaccard benchmark is not exact.**  
  The formula \(k/(2N-k)\) is not the expected Jaccard similarity of two random size-\(k\) subsets. It is at best an approximation based on expected intersection size. If you use it as a baseline, that baseline should be simulated, not asserted as exact.

- **The conditional-variance score is correctly named, but the text around it is sloppy.**  
  You correctly say it is not the standard leverage score. Good. But then you use it as a âworst-case removalâ proxy without proving any approximation guarantee in your setting. That should be stated much more cautiously.

- **The reconstruction formula is only conditional-mean MMSE under strong assumptions.**  
  You present
  \[
  \widehat X_{V\setminus S} = \widehat\Sigma_{V\setminus S,S}\widehat\Sigma_{S,S}^{-1}X_S
  \]
  as âlinear minimum-MSE reconstruction,â but that is only the conditional mean under joint Gaussianity with the true covariance. Here you use an empirical covariance estimated from the same data window and add a ridge. That is a plug-in estimator, not exact MMSE and not BLUE in any classical sense.

- **Calling the predictor âBLUEâ or implying BLUE behavior is wrong.**  
  You mention âBLUE failureâ in the focus note, but the manuscript does not actually satisfy the assumptions for BLUE:
  - no explicit linear observation model,
  - no stated noise covariance,
  - covariance estimated from data rather than known,
  - ridge regularization added ad hoc.  
  If you use âBLUEâ anywhere, that needs to be removed or carefully qualified.

- **The theorem needs to handle degeneracy correctly.**  
  You emphasize basis-invariance under degenerate eigenspaces, which is good, but then you still rely on eigenvalue ordering and low-frequency projectors. If the threshold lands inside a degenerate eigenspace, the projector is not uniquely defined unless you group eigenvalues by spectral clusters exactly. That proof must be explicit.

---

## 4. PRESENTATION & FRAMING

- **The abstract is too crowded and too self-congratulatory.**  
  It reads like a compressed results table. Nature Communications abstracts should state:
  - the problem,
  - the method,
  - the key result,
  - the main implication.  
  Yours dumps every threshold, percentage point, and outlier into one paragraph.

- **You use jargon that is not defined cleanly enough for a general readership.**  
  Examples:
  - âbasis-invariant compressibility ratioâ
  - âbasis overlap diagnosticâ
  - âspectral-ceiling referenceâ
  - âequivalent sparse representationsâ
  - âoperational reach of linear reconstructionâ  
  These phrases are catchy but vague. Several are not yet justified mathematically.

- **Figure narrative is repetitive and not sharp enough.**  
  Figures 1â5 repeatedly repackage the same story:
  - compressibility,
  - reconstruction,
  - transfer,
  - overlap.  
  You need a cleaner causal narrative and fewer reruns of the same point.

- **Figure captions overclaim.**  
  For example:
  - âpractical utility lineâ
  - âidentifying the boundary of linear reconstructionâ
  - âsupports rule-based transferâ  
  These are not established by the data shown.

- **The paper oscillates between cautious and inflated language.**  
  In one paragraph you say you do not claim a scaling law. In the next, you imply a general transferable sparse representation principle. Pick one. Right now the framing is inconsistent.

- **The cross-city transfer story needs a much stronger null.**  
  If you want to claim transfer, compare against:
  - hand-engineered heuristics,
  - district-level centrality,
  - random forest,
  - a trivial traffic-density baseline,  
  not just ânative MI-greedy.â

- **The cost section should be moved to Supplementary Discussion or cut down sharply.**  
  It is too speculative for the main narrative and distracts from the technical contribution.

---

## 5. SUGGESTED REVISIONS

1. **Fix the dataset accounting immediately.**  
   Reconcile whether the study has 9 or 10 systems. Every table, figure, bootstrap, and percentage should use the same denominator.

2. **Enforce proper temporal holdout.**  
   - Build graphs on a training window.
   - Fit selectors on training data only.
   - Evaluate \(R^2\) on a disjoint test window.  
   If you cannot do this, stop calling the results âheld-outâ or âdeployable.â

3. **Remove or radically soften the cost/CO\(_2\) extrapolations.**  
   Present them only as illustrative scenario calculations, not as deployment savings. State explicitly that they are not validated national estimates.

4. **Replace the Jaccard-null formula with a Monte Carlo baseline.**  
   Report the full null distribution, not a heuristic expression.

5. **Tone down the âmultiple equivalent sparse representationsâ claim.**  
   Rephrase as:  
   > âTwo different principled selectors often choose different but functionally similar subsets under the same decoder.â  
   Do not imply a new sparse-representation principle unless you prove it.

6. **Stop treating the spectral effective rank as a theorem-level predictor of MMSE success.**  
   Present it as a diagnostic heuristic only. Do not state âno linear reconstruction can do better thanâ¦â unless you prove it.

7. **Clarify the selection objectives.**  
   The MI-greedy objective as written is confusing and possibly incorrect. Rewrite it carefully in standard submodular-entropy form.

8. **Add a rigorous theorem statement and proof for the \(\omega \to \infty\) limit.**  
   The theorem must specify:
   - assumptions on eigengaps,
   - conditions on layer alignment,
   - how spectral projectors are grouped,
   - what norm the perturbation bound uses,
   - what happens at degeneracies.

9. **Treat the synthetic-grid transfer result as a pilot, not a finding.**  
   Say explicitly that ACTIVSg2000 â ACTIVSg10k transfer is within-pipeline transfer, not evidence of inter-grid generalization.

10. **Cut the number of headline percentages in the abstract.**  
    Keep one compressibility result, one reconstruction result, one transfer result. The rest belongs in the Results.

11. **Remove âBLUEâ unless you actually prove a BLUE setting.**  
    Right now that terminology is unjustified.

12. **Add stronger baselines.**  
    For transfer and selection, compare against simple heuristics and standard alternatives. Otherwise the performance claims are too easy to dismiss.

13. **Correct the presentation of the 0.001 Jaccard outlier.**  
    Do not present it as a compelling discovery until you have ruled out indexing, set-size, and pipeline issues with an explicit audit.

14. **If you keep the bootstrap slope analysis, stop implying it means anything substantive.**  
    Nine or ten heterogeneous systems are nowhere near enough for a meaningful scaling exponent. Your own CI is so wide that the fit is effectively uninformative.

15. **Make the scope of the paper narrower.**  
    The strongest defensible contribution here is:  
    - a multilayer graph construction,
    - a compressibility diagnostic,
    - a comparison of two selectors.  
    The weakest claims are the ones about transfer generality, economic savings, and multiple equivalent sparse representations. Trim those aggressively.