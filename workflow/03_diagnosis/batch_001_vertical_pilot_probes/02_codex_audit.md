# Independent forensic audit — Round 1

**Recommendation: Hold Tier-W and scale-out pending correction of the data-access isolation issues.**

The numerical pilot is substantially sound. The placement algorithms, decoder calculations, representation metrics and reported validation results withstand independent examination. However, the implementation does not satisfy the explicit requirement that locked-test data remain completely untouched.

I also found two scientifically consequential issues concerning covariance selection and the attribution of forecasting gains to multilayer graphs.

The audit was conducted read-only. No project files were modified, no remote tasks were launched, and no locked-test signals were evaluated.

## 1. P0 — Blockers

### P0-1. WebTRIS reads locked-test records during training

**Evidence:** `sensingcompress/v2/data_loading.py:135–170,220–222`, `scripts/v2/run_vertical_pilot_probes.py:310–316`, `tests/test_v2_vertical_pilot.py:195–204`.

`_webtris()` opens each complete twelve-week gzip file. `_volumes()` iterates through every line and subsequently rejects dates outside the requested window.

Consequently, the training pass reads and decompresses validation and locked-test records, including the bytes containing their sensor measurements.

The date filter correctly prevents those measurements from being converted into numerical training observations. I found no resulting contamination of fitted parameters. Nevertheless, the byte-level isolation requirement fails.

The existing test demonstrates that excluded volumes are never parsed. It does not establish that excluded records are never read.

**Required correction:** Provide physically separated training and validation inputs before development execution. Test the actual input boundary with a reader that rejects access to excluded records.

### P0-2. `_DevCache` reads full-period graph buffers before stopping

**Evidence:** `sensingcompress/v2/data_loading.py:63–119,173–181`, `tests/test_v2_vertical_pilot.py:153–185`, `D:\miniconda3\Lib\pickle.py:307–311,1279–1284`.

This is a previously undisclosed production access issue.

The signal-buffer seeking logic correctly skips the requested exclusions in the four current cache layouts. However, `_DevCache` inherits Python's eager pickle-frame loading. The complete frame enters memory before `_key()` encounters `W_corr` and raises `_Stop`.

I inspected the actual frame boundaries while skipping the signal and correlation payloads.

| Dataset | Bytes remaining in frame after `W_corr` key | First correlation buffer contained within frame |
|---|---:|---:|
| M25 | 36,738 | 33,680 |
| TAMU | 79,803 | 25,056 |
| EPA | 30,586 | 30,512 |
| PeMS | 97,672 | 31,608 |

An independent instrumented synthetic test also confirmed that all 28,800 bytes of a marked `W_corr` payload were fetched under each tested pickle layout, despite the returned dictionary excluding `W_corr`.

These legacy correlation graphs were constructed using full-period signals.

- `scripts/revision/webtris_12week_cache.py:644–675`
- `scripts/path_b_tamu_cache.py:123–139`
- `scripts/path_b_epa_multiyear_cache.py:137–150`
- `scripts/revision/pems_d4d7_multweek_cache.py:456–485`

The production estimator reconstructs its own training graphs correctly. The violation concerns access to future-derived graph information.

**Required correction:** Separate physical topology and development signals from full-period graph caches. Extend the guarded-reader test to include a nonempty protected graph payload.

### P0-3. EPA recovers a full-period statistic during training

**Evidence:** `sensingcompress/v2/data_loading.py:184–193,224–243`, `scripts/path_b_epa_multiyear_cache.py:54–55,109–138,167–173`.

The legacy EPA cache centers its interpolated signal using the entire 2018–2024 period.

The production loader subsequently computes:

\[
\operatorname{median}_{t\in\mathrm{train}}(Y_{it}-X_{it}).
\]

On observed training days, this recovers the full-period centering constant, which incorporates validation and locked-test observations.

The offset serves as an alignment check. The estimator receives the independently loaded daily observations, so I found no propagation of this offset into normalization, graph construction or decoding.

The strict future-statistic isolation requirement nevertheless fails.

**Required correction:** Construct EPA development inputs from the separate daily files and physical metadata. Remove the dependency on full-period centered signal values from the development execution path.

### P0-4. The disclosed TAMU exploratory access remains a protocol exception

**Evidence:** `astra_build_report.md:15`, `results/pilot_summary.md:81`, `neon_astra_harness_prompt.md:6,22–25,37`.

The builder explicitly disclosed deserializing the full-year aggregate load vector and cached graphs during preliminary inspection.

The production `_DevCache` correctly skips the unframed `total_load_mw` array. There is no evidence that the exploratory aggregate influenced the reported estimates.

The original session cannot retrospectively acquire an untouched-data certification. Preserve the disclosure and distinguish this pilot from subsequent strictly isolated confirmation.

---

## 2. Mathematical and implementation fidelity

### Q1–Q2 — Representation

**The implemented representation formulas are correct.**

`representation.py:10–83` constructs the prescribed five layers using physical connectivity, positive Pearson correlations, screened 16-bin mutual information, lag-one partial \(R^2\), and five-block edge persistence.

The normalization, training energy, effective rank and matched-dimensional validation projections agree with the harness.

`representation.py:103–163`

#### Proposition 1

Independent execution reproduced the white-noise experiment.

| Quantity | Recomputed |
|---|---:|
| Physical nodes | 60 |
| Layers | 5 |
| Coupling | 10 |
| Supra bandwidth | 58 |
| Physical bandwidth | 58 |
| Apparent supra compressibility | 0.806667 |
| Physical compressibility | 0.033333 |
| Structural floor | 0.800000 |

The experiment correctly illustrates the layer-division artifact.

`representation.py:166–180`, `results/pilot_results.json:2–10`

#### EPA bandwidth increase is genuine

I independently reconstructed the EPA training projections from the 2018–2021 daily observations.

| Representation | Energy immediately before threshold | Energy at threshold | \(K_{95}\) |
|---|---:|---:|---:|
| Raw equal-weight | 0.949866 | 0.950094 | 489 |
| Standardized equal-weight | 0.949704 | 0.950004 | 527 |
| Standardized adaptive | 0.949799 | 0.950196 | 553 |

At \(K=489\), standardization reduces captured energy from 94.0094% + 1 percentage point (95.0094%) to 93.9407%.

The mechanism is mathematically legitimate. Replacing \(C\) with \(D_\sigma^{-1}CD_\sigma^{-1}\) changes how much standardized variance lies in high-frequency modes. Standardization need not decrease graph bandwidth.

`representation.py:127–146`, `results/q1_q2_representation.csv:4`

### P1-1. Adaptive weights optimize a different objective from the reported transfer metric

| Dataset | Adaptive retention | Equal retention | Difference, percentage points |
|---|---:|---:|---:|
| M25 | 0.938863 | 0.931500 | +0.736 |
| TAMU | 0.966992 approximately | 0.967960 approximately | −0.097 |
| EPA | 0.9446 | 0.9460 | −0.144 |
| PeMS | 0.9301 | 0.9362 | −0.608 |

The reported **1/4** success count is correct.

The optimizer minimizes entropy-regularized Dirichlet energy. Its softmax solution is mathematically correct. Q2 instead measures cumulative energy inside a particular spectral cutoff.

Independent inner-training diagnostics already expose the difference.

| Dataset | Adaptive inner retention | Equal inner retention |
|---|---:|---:|
| TAMU | 0.955824 | 0.955589 |
| EPA | 0.946189 | 0.949874 |
| PeMS | 0.932707 | 0.936304 |

EPA and PeMS already lose on the projected-energy metric inside training. TAMU's small inner advantage reverses on validation.

**Round 2:** Compare the current objective with directly optimized, fixed-bandwidth roll-forward retention.

`representation.py:90–100,127–163`, `run_vertical_pilot_probes.py:48–55,64–65,327–330`, `results/q1_q2_representation.csv:2–5`

---

## 3. Q4 — Placement and covariance fusion

### Placement operators pass mathematical review

| Operator | Audit conclusion | Source |
|---|---|---|
| Sentinel exclusion | Correct fixed seed and candidate exclusion. Counts are 74, 113, 69 and 68. | `placement.py:13–16,204–221` |
| Legacy QR | Correct residual pivoting and frozen D-optimal tail. | `placement.py:128–158` |
| P1 | Correct full-basis energy-weighted pivoted QR. | `placement.py:208–216` |
| P2 | Correct physical-unit posterior trace reduction. | `placement.py:161–182,210–219` |
| P3 | Correct Gaussian MI conditional-variance ratio and complementary precision update. | `placement.py:185–201` |
| P4 | Correct fixed marginal observation-noise inflation and Schur update. | `placement.py:161–181,219` |

The legacy tail also agrees with the historical specification in `scripts/revision/stage2_stage1_guided_complete_ranking.py:7–13,240–267`.

### P1-2. The covariance grid materially affects TAMU's winner

The precision-fusion implementation follows the supplied formula:

\[
\widetilde\Sigma=
\operatorname{corr}\left(
[(1-\lambda)\widehat\Sigma_{\rm LW}^{-1}
+\lambda(\beta I+\bar L_w)]^{-1}
\right).
\]

There is no inversion or algebraic error.

The actual grid contains only \(\lambda\in\{0.1,0.5\}\) and \(\beta\in\{0.01,1\}\), plus pure LW.

| Training CV MSE | M25 | TAMU |
|---|---:|---:|
| Pure LW | **1936.918** | **5.19500** |
| Best tested precision fusion | 2096.774 | 5.40249 |
| Best tested covariance fusion | 2417.799 | 6.96990 |

Both recorded winners are valid within that grid.

However, an independent training-only TAMU diagnostic reproduced the nine original CV scores and found better omitted candidates.

| Additional TAMU candidate | Inner MSE |
|---|---:|
| Precision, \(\lambda=.01,\beta=.01\) | **5.14080** |
| Covariance, \(\lambda=.001,\beta=.01\) | 5.18276 |

The mean diagonal of TAMU's LW precision was approximately 332, compared with 1.01 for the graph precision. Equal numerical mixing weights therefore represent very different effective regularization strengths.

**Round 2:** Include weaker graph contributions and compare precision matrices on controlled scales. The current evidence supports an in-grid LW win on TAMU. It cannot establish that graph regularization provides no benefit.

`placement.py:19–31,41–99`, `results/pilot_results.json:23–84,260–321`

---

## 4. Q3 — Forecasting and graph attribution

The availability adjustment is implemented correctly:

\[
\Sigma_{SS}+
\operatorname{diag}\left(
\frac{m_j}{1-m_j}\Sigma_{jj}
\right).
\]

The triangular-factorization implementation reproduces the posterior variance formula. Drift calibration uses the internal training holdout, and the runner completes forecasting before constructing the validation dataset.

`prior_forecast.py:9–79`, `run_vertical_pilot_probes.py:44–73,310–318`

### P1-3. The apparent graph advantage depends on asymmetric calibration

**This is the most consequential scientific finding of the audit.**

The original P2 sentinel curves reproduce exactly.

| Dataset | Graph RMSE | Covariance RMSE | RMSE ratio | MAE ratio |
|---|---:|---:|---:|---:|
| M25 | 8.5013 | 8.5013 | 1.00× | 1.00× |
| TAMU | 0.4283 | 0.4283 | 1.00× | 1.00× |
| EPA | 0.1998 | 1.1307 | 5.66× | 6.46× |
| PeMS | 6.1764 | 13.9247 | 2.25× | 2.29× |

The 6.5× and 2.3× figures in the audit request correspond to MAE.

The implementation estimates one drift factor using the selected fused covariance's theoretical variance, then applies that factor to both priors.

This complies with the single-scalar harness specification. It also gives the graph-selected model a calibration advantage.

I performed a separate training-only sensitivity calculation, retaining the same inner D1 reconstruction errors, sensor prefixes, budgets and observed-cell weights while calibrating each theoretical variance denominator independently.

| Dataset | Original graph \(\kappa\) | Separate LW \(\kappa\) | Graph RMSE | Recalibrated LW RMSE |
|---|---:|---:|---:|---:|
| EPA | 0.729655 | 1.002665 | 0.1998 | **0.1952** |
| PeMS | 0.758001 | 1.536556 | 6.1764 | **5.8955** |

**Both rankings reverse.** These are new audit diagnostics. Neither calculation fits a parameter on validation outcomes.

The original graph prior increases mean predicted RMSE by 1.121 on EPA and 19.987 on PeMS relative to the shared-calibration covariance prior. This offsets systematic underprediction. The evidence for an intrinsically superior graph-derived forecast curve remains unresolved.

**Round 2:** Retain the original comparison and add independently calibrated priors as the decisive graph-attribution experiment.

`neon_astra_harness_prompt.md:101–108`, `run_vertical_pilot_probes.py:54–59,71`, `prior_forecast.py:34–46,57–66`, `results/q3_prior_forecast.csv:1730–1745,2306–2321`

---

## 5. Decoder causality and fault resilience

### D0–D3 pass the target-leakage review

`Service.score()` passes only selected sensor columns and their availability masks into each decoder. Full validation targets enter after prediction for error calculation.

`run_vertical_pilot_probes.py:76–102`

- **D0:** Correct spherical Ledoit–Wolf estimation, logarithmic transformation for traffic and unbounded inverse.
- **D1:** Correct conditional reconstruction, physical-unit mapping and nonnegative clamp.
- **D2:** Correct masked Tikhonov reconstruction and specified training grid.
- **D3:** Correct retained-only current features and causal lags \(t-1,t-2,t-4\). Missing lag values use accumulated past observations initialized from training history.

The masked feature-completion calculations agree with direct restricted-system solutions.

`decoders.py:8–57,63–159`, `tests/test_v2_vertical_pilot.py:94–131`

### P1-4. D3 provides limited temporal gains and has no explicit graph regularization

D3 beats D1 on only **4/29** fixed-placement sentinel comparisons.

| Dataset | D3 wins |
|---|---:|
| M25 | 3/11 |
| TAMU | 0/6 |
| EPA | 0/6 |
| PeMS | 1/6 |

Its ridge fit uses retained temporal features without an explicit graph penalty. EPA and PeMS both select the largest available ridge penalty, 1,000.

The implementation satisfies the specified lagged regression design. Its results support further temporal-model investigation, with a wider regularization range and a separately identifiable graph contribution.

`decoders.py:121–159`, `results/pilot_results.json:592–635,820–863`, `results/q4_decoder_comparison.csv:2–349`

### Fault targeting passes

For \(H=\Sigma_{SS}^{-1}\) and \(B=H\Sigma_{SV}\), removing retained sensor \(j\) increases posterior trace by

\[
\Delta_j=\frac{\|B_{j,:}\|_2^2}{H_{jj}}.
\]

The implementation computes this expression correctly from training covariance.

An independent numerical check matched direct leave-one-out posterior traces for all nine tested nonzero targeted outage selections.

Random outages use deterministic priorities. Geographic outages expand from the geographic medoid. Neither selection uses validation outcomes.

`run_vertical_pilot_probes.py:157–194`

### P1-5. P4 reduces degradation without establishing absolute resilience superiority

Recomputed 30% outage results:

| Scenario | P2 RMSE | P4 RMSE | P2 degradation | P4 degradation |
|---|---:|---:|---:|---:|
| Random | **57.086** | 57.978 | 1.588 | **0.768** |
| High leverage | **58.234** | 58.563 | 2.736 | **1.353** |
| Geographic | **67.217** | 68.632 | 11.720 | **11.422** |

The report correctly distinguishes the two effects.

P4's closed-form update is exact for the specified additive observation-noise model. The independent Bernoulli outage interpretation remains an approximation.

**Round 2:** Sweep the redundancy parameter under the existing matched outage protocol and examine the resulting accuracy–resilience frontier.

`placement.py:161–181`, `results/pilot_summary.md:58–73`, `results/q5_fault_resilience.csv:2–1189`

---

## 6. Additional P1 data limitations

### P1-6. Historical panel selection incorporates future availability

The prescribed panels inherit full-period eligibility screening.

- M25 retained 735 of 992 initially active sites using twelve-week completeness. `docs/webtris_12week_execution_log.md:51–55,115–122`
- EPA used 2018–2024 coverage and residual missingness after interpolation. `scripts/path_b_epa_multiyear_cache.py:54–55,119–138`
- TAMU selected buses using full-year nonzero activity. `scripts/path_b_tamu_cache.py:45–46,112–123`

The harness explicitly prescribes these panels. Accordingly, the current results describe performance conditional on their membership. A prospectively deployable analysis should establish eligibility using information available at the training cutoff.

### P1-7. PeMS availability represents published flow availability

Independent comparison of the PeMS development-period raw files established that all **4,070,304** published total-flow cells matched the cache, with maximum absolute difference \(4.55\times10^{-13}\).

However, the provider's percentage-observed field was zero for:

- **1,345,150 training cells (49.57%)**
- **446,457 validation cells (32.91%)**

The recorded missingness remains zero because provider-estimated flows are finite.

The pilot discloses the inclusion of provider estimates. The inferential limitation concerns physical detector availability and the unknown temporal information used by the provider's estimation procedure.

`sensingcompress/data/loaders/pems.py:80–93`, `data_loading.py:234–237`, `results/pilot_results.json:940–952`, `results/pilot_summary.md:78`

---

## 7. Raw ledger verification

I executed an independent in-memory Python verification against the JSON, all five CSVs and both Markdown reports.

| Ledger | Expected rows | Actual rows | Result |
|---|---:|---:|---|
| Q1–Q2 representation | 4 | 4 | Pass |
| Q3 forecasting | 2,520 | 2,520 | Pass |
| Q4 placement | 840 | 840 | Pass |
| Q4 decoders | 348 | 348 | Pass |
| Q5 resilience | 1,188 | 1,188 | Pass |
| **Total** | **4,900** | **4,900** | **Pass** |

Additional verification results:

- **85,248/85,248 CSV fields** match their JSON counterparts.
- **60,185 JSON numerical entries** are finite.
- **288/288 forecast curves** reproduce the reported MAE, RMSE, integrated normalized error and worst underestimate.
- All expected experimental keys are present exactly once.
- All 1,188 outage rows reproduce baseline RMSE, degradation, failure counts and Pareto classification.
- **316 independent report-field and numerical comparisons produced zero discrepancies.**

The reported scientific tables and headline comparisons are correctly rounded.

### Adverse findings preserved in the ledger

- P2 beats random on **32/35** sentinel budgets. Its losses occur on M25 at 221, 368 and 372 sensors.
- P2 beats degree on **34/35** sentinel budgets. Its loss occurs on EPA at 483 sensors.
- P2 beats both controls on **35/35** budgets in each of the full-network and unretained views.
- The largest M25 sentinel D0 RMSE is **7,161.85 at 74 sensors**, with maximum prediction **2,283,514**. D1 achieves **55.52** there.
- The historical 492/520 explosion does not recur at its former magnitude. D1 is stable, although its RMSE is not strictly monotonic.

`results/q4_placement_comparison.csv:17–23,182–188,503,599`, `results/q4_decoder_comparison.csv:26–35,86–131`, `astra_build_report.md:36–76`

### P2-1. Runtime and original terminal exit are incompletely evidenced

The JSON records **261.4765 seconds** of computation. The builder reports **261.769 seconds** end-to-end.

The runner measures these quantities before and after output serialization respectively, making the difference plausible. The supplied artifacts do not independently establish the exact original terminal runtime or exit code.

The recorded computation is below 300 seconds. The outage stage took 87.0471 seconds, and no separate profiling record was available in the audited artifacts.

`results/pilot_results.json:227–233,99202`, `run_vertical_pilot_probes.py:348–358`, `astra_build_report.md:7–10`

### P2-2. Seven broken relative links

All seven deliverable links repeat the report's containing directory. They should resolve through `./results/`.

`astra_build_report.md:80,82`

---

## 8. Independent pytest execution

Executed with bytecode and pytest caching disabled:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python -m pytest -v tests/test_v2_vertical_pilot.py -p no:cacheprovider
```

**Result: 20 passed in 1.20 seconds. Exit code 0.**

Python 3.13.12, pytest 9.0.3.

The tests perform substantial independent numerical validation, including direct posterior traces, determinant comparisons, masked regression solves, mutation invariance, synthetic extrapolation and protected signal-buffer reads.

The outstanding coverage gap is the complete source-access boundary. The validation mutation test passes only the training slice into `prepare()`, and the pickle fixture supplies an empty correlation graph. Neither detects the production access violations identified above.

`tests/test_v2_vertical_pilot.py:56–131,153–204,207–238`

## 9. Final decision

The strongest surviving scientific evidence supports **physical-unit A-optimal placement and stabilization of the legacy traffic decoder**. The EPA bandwidth increase and mixed adaptive-weight results are genuine.

The strongest revision to the scientific interpretation concerns Q3. The graph forecasting advantage disappears and reverses under independent training-only calibration in both originally favorable panels. That finding deserves priority in Round 2.

Before Tier-W, correct the production data-access boundaries and verify them with representative protected-input tests. Preserve the original pilot ledger, adverse evidence and TAMU disclosure.

**AUDIT_VERDICT: FIX_P0_REQUIRED**

