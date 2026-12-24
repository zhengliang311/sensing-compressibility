# Round 6 Tier-L Forensic Audit

**Verdict — PASS_NO_P0, with material P1 findings.**

The archived results pass file integrity and numerical finiteness checks. The [Round 6 summary](./workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/phase2c_prescale_hardening_summary.md) contains **37 incorrect numerical entries across 11 table cells**. Its conclusion that all seven pre-scale blockers are empirically closed is unsupported.

I recommend retaining the execution results and withholding full-scale readiness approval pending correction of the P1 findings.

## 1. Integrity and execution provenance

| Verification | Result |
|---|---:|
| Result JSON files inventoried | 15/15 |
| Recomputed SHA-256 matches | 15/15 |
| Manifest byte-count matches | 15/15 |
| Total result bytes | 1,658,639 |
| HPC audit SHA-256 versus receipt | Exact match |
| Finite numeric values, excluding booleans | 46,306 |
| NaN / Inf values | **0** |
| Stage-progress files matching terminal benchmark records | 2/2 |
| Credentials or secret literals identified in 35 batch files | **0** |
| Modified files in batches 001–005 | **0** |

The [manifest](./workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/results/results_sha256_manifest.json) and independent HPC receipt both agree with the recomputed digest.

Local Scheduleurm records confirm successful terminal exits for `t47571`, `t47572`, `t47220`, `t47573`, `t47575` and the Round 5 CPU comparator `t47246`. The recorded node assignments and resource peaks agree with the summary.

Git confirms that `6eefc410` differs from the reviewed implementation commit `48ee1b08` only through two clearance documents. All 274 tracked files in batches 001–005 remain unchanged against the Round 5 baseline `6b938431`, with no additional working-tree changes in those directories.

## 2. Complete numerical reconciliation

I examined all eight tables, comprising 54 data rows and 305 logical body cells.

| Summary section | Numerical entries checked | Discrepancies |
|---|---:|---:|
| §1 Closure matrix | 143 | **8** |
| §2.1 Production L2 | 62 | 0 |
| §2.2 Sparse parity | 54 | 0 |
| §3.1 Mechanistic diagnostics | 149 | **28** |
| §3.2 Directed factorial | 57 | **1** |
| §3.3 Q3 decisions | 185 | 0 |
| §4.1 D4 diagnostics | 90 | 0 |
| §4.2 CUDA comparison | 28 | 0 |
| **Total** | **768** | **37** |

**731/768 numerical entries agree at displayed precision.** The discrepancy count includes repeated incorrect numbers in §1. Unit errors, incorrect field labels and unsupported interpretations are classified separately below.

## 3. P1 — Material findings

### P1-01. Incorrect true-standardized CV results

**Summary lines 66–70. Eight incorrect values.**

The reported means combine `P2_std` and `P2_std__true_std_cv` observations across six observations per panel. The requested true-standardized result requires the three rotations belonging exclusively to `P2_std__true_std_cv`.

| Panel | Reported RMSE / standardized RMSE | Correct RMSE / standardized RMSE |
|---|---:|---:|
| USGS | 116.0647 / 0.3604 | **121.0881 / 0.3557** |
| LamaH published | 9.2596 / 0.3365 | **9.2872 / 0.3347** |
| LamaH strict | 8.8413 / 0.3428 | **9.1213 / 0.3445** |
| FeederBW P | 5.4272 / 0.4826 | 5.4272 / 0.4826 |
| FeederBW S | 4.5231 / 0.5369 | **4.5161 / 0.5356** |

The FeederBW P values agree because both CV procedures selected the same covariance.

Evidence comes from `standardized_placement` in all five mechanistic JSON files and [phase2c_controls.py, lines 1139–1141](./sensingcompress/v2/phase2c_controls.py#L1139).

### P1-02. Canonical budget anchors shifted by one position

**Summary lines 18 and 66–70. Twenty-eight incorrect values.**

The `canonical_curves.errors` array includes the zero-sensor climatology result. The summary aligns that array with positive `effective_budgets`, shifting every displayed RMSE.

The correct rotation-zero sequences are:

| Panel | Positive budgets | Correct RMSE sequence |
|---|---|---|
| USGS | 5, 10, 20, 27 | 107.41 → 89.73 → 84.86 → 84.97 |
| LamaH published | 5, 10, 20, 39 | 24.30 → 16.17 → 9.29 → 6.68 |
| LamaH strict | 5, 10, 20, 39 | 24.56 → 16.40 → 9.40 → 6.88 |
| FeederBW P | 5, 8, 10, 17 | 6.44 → 6.05 → 5.88 → 5.61 |
| FeederBW S | 5, 8, 10, 17 | 6.02 → 5.23 → 5.15 → 4.95 |

All five legacy starting values are correct.

The producer explicitly prepends the climatology measurement in [phase2c_controls.py, lines 1187–1190](./sensingcompress/v2/phase2c_controls.py#L1187).

### P1-03. Floor-hit elimination and scaling closure are overstated

At the registered thresholds of 0.25, 0.35 and 0.50 times `baseline_scale`, my reconstruction gives:

| First-hit outcome | Legacy | Canonical |
|---|---:|---:|
| First positive budget already succeeds | 30/45 | **16/45** |
| No successful budget | 12/45 | 12/45 |

All nine USGS rotation-threshold combinations still succeed at the first positive canonical budget.

The synthetic constant-count slope reduction is correct. Independent reconstruction gives **0.86907684 → 0.02016166**.

The canonical grid reduces the artifact substantially. Residual floor hits remain. Furthermore, the archived standardized placement, Q3 and D4 diagnostics retain `round5_legacy_ceil_total`. The complete real-data scaling-model evaluation and cross-family sensitivity analysis are absent.

The §1 closure matrix also associates P1-03 with exposure auditing, although the [Round 5 triage decision](./workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/04_triage_decision.md#L18) assigns P1-03 to scaling identifiability and sensitivity analysis.

### P1-04. Directed-river mechanistic interpretation exceeds the experiment

All **42 factorial RMSE point estimates and all-budget means** reconcile.

The decoder-only share of the forward-versus-symmetric improvement at 20% is:

| Panel | Decoder-only share | Reversal penalty |
|---|---:|---:|
| USGS | 93.33% | 19.9063% |
| LamaH published | 99.84% | 23.6059% |
| LamaH strict | 100.95% | 24.4507% |

The greater-than-75% contrast is supported. Exclusive causal attribution to directional asymmetry or upstream smoothing remains unestablished.

The symmetric configuration is worst within the principal 2×2 comparison. Across all seven configurations, the published LamaH distance-weighted result is worse than symmetric, at 8.0500 versus 8.0281. Graph-free decoding remains best on USGS.

### P1-05. D4 qualification and projected suite scope

The numerical diagnostics are correct, including all 27 fits, population SDs, epoch sequences and percentage comparisons.

However, the CUDA canary and grouped diagnostic have different FeederBW designs.

| Property | CUDA/CPU canary | Grouped diagnostic |
|---|---:|---:|
| Sentinels | 20 | 28 |
| Scored observations | 58,960 | 81,537 |
| Epoch ceiling | 40 | 80 |
| Signed readout included | No | Yes |

The frozen [ROADMAP.md, line 101](./workflow/ROADMAP.md#L101) specifies 216 fits per rotation for six variants. Adding a seventh variant implies 252 fits. The 180-fit projection corresponds to five variants.

The topology-constrained and random masks both have 68/88 constrained sentinels, 20 unrestricted fallbacks and 42.090909 mean allowed sites. The constrained subset averages exactly three accessible sites. The observed 61.1% advantage establishes the value of topology at matched cardinality. It cannot independently identify support starvation as the sole cause of the remaining performance gap.

### P1-06. Alias and harmonization closure is incomplete

The [HPC audit](./workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/results/hpc_alias_exposure_audit.json) confirms the following results.

| Registry status | Count |
|---|---:|
| Paths found | 21/21 |
| Station registries resolved | **14/21** |
| `unreadable_pandas_compat` | 6 |
| `unresolved_requires_static_metadata` | **1** |

The summary omits the unresolved `F3_epa_hist_multiyear_N689` registry. All three historical EPA registries have unresolved exposure dates.

The TAMU harmonization check received only the readable L2 `pu` panel. Consequently, the mixed MW-versus-pu separation remains empirically unverified. The SimBench/FeederBW guard successfully rejected a constructed combined-family example.

### P1-07. Full-scale resource guarantees exceed measured evidence

The L2 qualification used synthetic signals, equal graph weights and fixed fusion. Its final spectral solve used the dense fallback, explicitly recorded as `used_sparse=false`.

The measured result supports feasibility of this configuration. Linear runtime scaling, comfortable execution of the full CV and rotation matrix, and universal feasibility across all eight families remain projections.

## 4. P2 — Rounding, terminology and reporting

| Summary location | Finding |
|---|---|
| Line 82 | Strict LamaH reversal penalty is 24.45065589%, which rounds to **24.5%**, correcting 24.4%. This accounts for the final numerical table discrepancy. |
| Lines 66–70 | The displayed `K_phys` values are actually `K_phys_only`. The separate legacy `K_phys` values are 306, 359, 360, 158 and 163. |
| Lines 22, 54–56 | Zero RMSE difference applies to selected weights. Equal-weight controls reach `3.331e-16`. The largest retention-curve difference at N=600 is `5.307e-14`, distinct from the reported terminal retention difference. |
| Lines 7, 21, 121–124 | PyTorch allocation measurements use MiB. The implementation divides bytes by `2**20`. |
| Line 150 | Both strict bounds fail. The actual maxima are **107.0078125 MiB** and **8.60723253e-8**, exceeding 107 and 8.6e-8 respectively. The CPU speed advantage was established at N=200 only. |
| Line 21 | Two unescaped absolute-value expressions split the four-column Markdown table into eight cells. |

## 5. Results confirmed correct

**Production L2.** All 33 stage timing and memory measurements across 11 stages reconcile. The five layer counts, spectral requests `[512, 768, 10458]`, resolved bandwidth 10,457, energy 97.5543%, validation statistics and state size of 878,843,318 bytes agree. The benchmark completed 7,321/7,321 steps with exact restart reproduction, 2,055.1253 seconds elapsed and 9,048.7070 MiB peak RSS.

**Sparse parity.** All three bandwidth triples, selected-weight placement orders, Jaccard scores, Laplacian and covariance differences agree. Direct comparison confirms 144/144 selected-weight Q3 decisions and another 144/144 equal-weight decisions.

**Variance and rewiring.** All reported permutation counts, percentage reductions, rewiring deltas, empirical probabilities, acceptance and turnover measurements reconcile. The three hydrological panels achieve 18/18 wins against permutation means at every positive tested variance weight.

**Q3.** All ten panel-predictor rows and 60 block deletions reconcile. Each predictor has 90/90 matching upper bounds, 180/180 decisions and 30/30 median layouts. Paired excess ranges from −115.57 to −6.67 sensors. Dropping USGS origin 3 produces the reported eight and nine false-feasible decisions.

**D4.** All 27 diagnostic fits and 72 CPU/CUDA comparison fits reconcile from per-seed SSE and observation counts. No diagnostic fit reached the 80-epoch ceiling. The reported GPU-hour projections are arithmetically correct for their respective assumed fit counts.

**EPA and cross-scale overlaps.**

| Family | L0 ∩ L1 | L0 ∩ L2 | L1 ∩ L2 |
|---|---:|---:|---:|
| WebTRIS | 733 | 735 | 3,229 |
| EPA | 67 | 67 | 152 |
| EEA | 167 | 167 | 359 |
| SimBench | 786 | 517 | 1,951 |

EPA prospective intersections independently reconcile to **23/67 = 34.3%, 108/152 = 71.1%, and 402/460 = 87.4%**.

PeMS invariance records agree on 21 files, 806,400 training rows, 1,400 developmental validation rows, 807,800 total rows, 4,032 training slots and 200 unique eligible stations.

## 6. Sealed-window verification and limitations

**Zero locked-window scoring or measurement access was identified** across the archived results, execution commands and reviewed data-loading paths.

| Protected window | Audit evidence |
|---|---|
| NOAA GHCNh E1 | No execution target or result |
| USGS 2023–2024 | Developmental validation ends 2022-12-31 |
| EPA 2023–2024 | Selective static metadata inspection, measurement buffers skipped |
| LamaH 2016–2017 | Developmental validation ends 2015-12-31 |

The isolation flags are assigned by the audit implementation. Independent remote file-access traces are absent. The archived JSON also omits complete station registries, individual rewiring draws and underlying Q3 query records, limiting independent reconstruction of those producer-level statistics. The remote pytest duration of 28.86 seconds lacks a separate local terminal transcript.

This audit used local read-only inspection exclusively. No files were edited, remote jobs launched, or locked confirmation payloads opened.

**Final disposition:** Preserve the Round 6 results. Correct the 37 numerical entries and resolve the scientific scope findings before accepting the full eight-family readiness conclusion.

AUDIT_VERDICT: PASS_NO_P0
TABLE_DISCREPANCY_COUNT: 37

