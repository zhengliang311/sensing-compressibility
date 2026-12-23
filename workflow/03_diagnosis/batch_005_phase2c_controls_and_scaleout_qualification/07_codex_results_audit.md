# Tier-L Forensic Audit — Phase 2C `batch_005`

**Overall verdict: FAIL — one repository-wide P0 finding.**

The seven real-data control panels passed the receipt-integrity, numerical-consistency, placement and leakage checks supported by the locally available artifacts. The offline synthetic tests also passed. However, tracked historical files contain plaintext credentials, and the scientific summary contains several material numerical and interpretive discrepancies.

No files were modified.

## 1. Verification results

The following paths are relative to the repository root.

- **B** = `workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/`
- **R** = `B/results/`
- **S** = `B/phase2c_l0_controls_summary.md`

### Receipt integrity

| Verification | USGS | LamaH | FeederBW | Total |
|---|---:|---:|---:|---:|
| Locally available Stage A SHA-256 digests | 7/7 | 7/7 | 7/7 | **21/21** |
| Stage B SHA-256 digests | 2/2 | 2/2 | 2/2 | **6/6** |
| Stage B receipt sidecars | 1/1 | 1/1 | 1/1 | **3/3** |
| Remote-only state digests | 1 | 2 | 4 | 7 excluded |
| Restart changed scientific fields | 0 | 0 | 0 | **0** |
| Consistent panel identities | 1/1 | 2/2 | 4/4 | **7/7** |

**30/30 locally verifiable SHA-256 comparisons passed. Zero digest mismatches.**

All three pulled manifests matched their sealed digests. The seven metadata digest references also matched the manifests. The 23 remote NPZ files, one remote weather-graph JSON and seven remote pickle states were unavailable for independent byte-level verification.

The aggregate results, provenance summaries, restart records and benchmark JSONs are outside the receipt digest chain. Their numerical contents were checked separately.

### Scientific consistency and anti-cheating

| Python verification | Result |
|---|---:|
| Result JSON files parsed | 47/47 |
| Numeric values scanned | 436,891 |
| NaN or Inf values | **0** |
| Sentinel rotations | 21/21 |
| Budget records | 126/126 |
| Placement orders examined | 669/669 |
| Retained indices examined | 230,856 |
| Sentinel overlap, duplicate or capacity violations | **0** |
| RMSE recomputed from SSE and cell counts | 5,310/5,310 |
| Rotation summaries reproduced | 1,416/1,416 |
| Jaccard values reproduced | 1,260/1,260 |
| Target-aware labels on scored rows | 4,248/4,248 |
| Target-aware labels on summaries | 1,416/1,416 |
| Random-seed summaries | 126/126 |
| Sealed Q3 decisions reconstructed | 4,200/4,200 |
| Q3 point forecasts | 350/350 |
| Layout-selection and sufficiency records | 252/252 |

The scored fields in `stage_b_scores.json` agree with `phase2c_results.json` across all seven panels.

The target-aware placements are correctly identified. No evidence of sentinel-input leakage or score substitution was found.

### Cutoff and replay verification

- **FeederBW:** 4/4 channels use `origin_specific_strict`. All 28 warm-up and replay windows have matching weather and fitting cutoffs.
- **Voltage grouping:** The exclusive boundary is `2023-07-24T06:00:00` UTC. The latest eligible 15-minute sample is `05:45:00`. Confirmed in `scripts/v2/materialize_phase2c_controls.py:43,118–120`.
- **LamaH:** 230/230 dated gap records explicitly report `post_cutoff_payload_parsed=false`. Another 75 appendix entries omit this field. See P2-01.
- **Locked windows:** No post-cutoff observations were identified in the reviewed scientific outputs. The existing FeederBW November 2024–March 2025 `DEV_ONLY` classification remains appropriate.

## 2. Benchmark verification

| Check | FeederBW-P | LamaH-CE |
|---|---:|---:|
| D4 variants × seeds | 18/18 | 18/18 |
| RMSE recomputation | 18/18 | 18/18 |
| Retained / sentinel sites | 40 / 20 | 175 / 88 |
| Overlap | 0 | 0 |
| Training / early-stopping rows | 9,319 / 1,645 | 1,238 / 219 |
| Constrained-target fraction | 1.000000 | 0.760870 |
| Mean allowed fraction | 0.120500 | 0.251971 |
| Null GPU projection values | 2/2 | 2/2 |

Chronological early stopping is implemented correctly in `sensingcompress/v2/transformer_d4.py:154–191`. Across the 36 fits, 32 terminated through patience and four reached the epoch limit.

The early-stopping suffix participates in full-training normalization and placement preparation. External validation data are loaded after fitting, as shown in `scripts/v2/benchmark_phase2c_d4_and_l2.py:63–105`.

The literal requirement that `projected_gpu_hours` itself be JSON `null` fails in both files. The numerical GPU projection values are correctly absent.

**L2 benchmark:** All four requested sizes and all 24 recorded operation stages passed. The 10,000-node run recorded 450.805824 seconds, 3,203.601563 MiB peak RSS and maximum eigenvalue error `3.885780586188048e-15`.

## 3. Numerical ledger — Sections 1–8

Python parsed all eight tables and examined their 96 data rows, containing 769 body cells. The numerical comparison separated identifiers, repeated quantities, unavailable measurements and derived statistics.

| Section | Comparable numerical entries | Discrepancies |
|---|---:|---:|
| 1. Representation | 91 | 0 |
| 2. Continuous objective | 231 | 0 |
| 3. Matched rewiring | 79 | 0 |
| 4. Directed operators | 67 | 1 |
| 5. Placement and QC | 82 | 0 |
| 6. Decision calibration | 132 | 1 |
| 7. Measured L2 benchmarks | 52 | 0 |
| 8. D4 canaries | 112 | 0 |
| **Total** | **846/846** | **2** |

**844/846 numerical table entries agree at the displayed precision.**

A further **260 numerical prose comparisons** identified six discrepancies involving rounding, ranges, units or the population described. Additional unsupported interpretations and unavailable measurements are classified below.

The two exact table errors are:

| Summary line | Reported | Recomputed | Correct display |
|---|---:|---:|---:|
| S:113 | +0.0454 | +0.0453473931 | **+0.0453** |
| S:165 | 22.35 | 22.3448275862 | **22.34** |

Two rounding ties were accepted because the document does not prescribe a unique convention. These are `189.25 → 189.3` at S:190 and `0.1205 → 0.120` at S:214.

The reported rewiring statistics, empirical probabilities, directed-operator RMSE comparisons, random-seed ranges, D4 baseline improvements and measured CPU projections otherwise reproduce correctly.

## 4. Findings by severity

### P0 — Critical

**P0-01. Plaintext credentials in tracked historical files**

Confirmed in:

- `imported_history_and_designs/original_designs_and_logs/research_log/2026-04-25_phase2_loaders.md:18,21,29,31`
- `imported_history_and_designs/codex_chats/01_2026-05-14_Nature_SensorCompress.md:397,484,4107,4135`

These files contain a PeMS password and an EPA AQS API key. Matching literals occur across the tracked records.

Their present validity is unknown. No credential was displayed or used.

This finding violates the requested repository-wide no-secret criterion. It is independent of the Phase 2C scientific receipts.

**No scientific P0 was identified in the seven control panels.**

### P1 — Material scientific or numerical discrepancies

**P1-01. FeederBW dimensionality decomposition and leakage attribution**

**S:32–39**

- `2,170,405` represents valid **feeder-hours per channel** after hourly aggregation.
- Rectification contributes **109.13% of the net dimensionality increase** from signed active power to apparent power. Subsequent within-hour aggregation offsets part of that increase.
- The reported `+73.67%`, `−3.56%` and `+0.01%` sequential changes are correct.
- The `+5.20%` grouped-versus-ungrouped RMSE difference is correct. Attribution of the entire difference to hidden substation leakage is unsupported.

The earlier experiment used a different placement covariance. Sentinel sizes also changed from `20/20/20` to `28/18/18`, with only `2/3/2` shared sentinel sites between corresponding rotations.

Evidence:

- `R/feederbw_4ch/phase2c_results.json:32–36,1269,15789,30129,44469`
- `R/feederbw_4ch/meta_provenance_summary.json:33,85,137,189`
- `workflow/03_diagnosis/batch_004_phase2b_pre2b_polish_and_real_power_hydrology/results/feederbw_L0/phase2b_results.json:17–21,6671,6773`
- `scripts/v2/materialize_phase2c_controls.py:49–53,64–85`

The 121 voltage groups are inferred groups. Actual substation identities remain unverified.

**P1-02. Universal intermediate-\(\alpha\) dominance is contradicted by the scores**

**S:46,80–82**

| Criterion | Panels satisfying it |
|---|---:|
| Intermediate \(\alpha\) beats both endpoints on achieved-width physical RMSE | 6/7 |
| Intermediate \(\alpha\) beats both on physical and standardized RMSE simultaneously | **4/7** |
| Hydrological panels satisfying joint dominance | **0/3** |
| FeederBW panels satisfying joint dominance | **4/4** |

The strict LamaH panel has a physical optimum at \(\alpha=1\), with `5.877394`, compared with `5.878607` at \(\alpha=0.75\).

At \(\alpha=0.25\), standardized RMSE increases by **8.79%** on LamaH as published and **7.50%** under strict QC.

The reported 76%–80% disjointness is Jaccard distance. The average proportion of each endpoint sensor set replaced is approximately **64.66%, 70.18% and 67.46%**.

Evidence is in `alpha_sweep`:

- `R/usgs_det/phase2c_results.json:2146–4037`
- `R/lamah_qc/phase2c_results.json:2822–4713,30709–32600`
- `R/feederbw_4ch/phase2c_results.json:1272,15792,30132,44472`

**P1-03. The USGS network is incorrectly described as connected**

**S:106,123–126**

The USGS graph has 617 vertices and 609 directed edges. Even after ignoring direction, a connected graph requires at least 616 edges. There are at least eight weakly connected components.

The forward-operator RMSE improvement is genuine. The static graph comparisons do not establish causal advection or measured travel times.

Evidence:

- `R/usgs_det/meta_provenance_summary.json:7,16,21,23,26`
- `sensingcompress/v2/phase2c_controls.py:509–526`
- `sensingcompress/v2/representation.py:34–48`

**P1-04. LamaH flag totals are incorrectly presented as removed evaluation cells**

**S:150**

| Population | Training | Validation |
|---|---:|---:|
| Flags across 882 raw gauges | 12,890 | 4,176 |
| Flags across 874 retained gauges | 9,552 | 3,572 |
| Finite observations actually removed | **9,102** | Unavailable globally |

The training difference is directly established by `1,275,361 − 1,266,259`.

The reported matched-validation RMSE difference of approximately 0.4% is correct.

Evidence:

- `R/lamah_qc/lamah_qc_audit.json:3527–3537,14125–14138`, `global_counts`, `cohort_counts`
- `R/lamah_qc/meta_provenance_summary.json:32,70`, `metadata.train_valid`
- `scripts/v2/materialize_phase2c_controls.py:330–348`

**P1-05. Option B does not uniformly dominate the other calibration policies**

**S:157,179**

Concrete counterexamples in `q3.budget_sufficiency`:

| Comparison | Average excess sensors |
|---|---:|
| LamaH as-published replay, pooled → B | 28.23 → **35.26** |
| LamaH strict graph posterior, pooled → B | 27.48 → **32.42** |
| FeederBW absolute hourly mean replay, A → B | 30.00 → **32.22** |
| FeederBW apparent power graph posterior, A → B | 38.33 → **44.44** |

For USGS, pooled false-feasible counts range from **4–7**, not 5–7. Option B does eliminate them across all five predictors.

FeederBW apparent-power adaptive layout regret reaches **0.023923**, exceeding the stated upper bound of `0.016`. Including fixed-layout comparators increases the maximum to `0.052093`.

Evidence:

- `R/usgs_det/stage_b_scores.json:12312,12504,12696,12888,13080`
- `R/lamah_qc/stage_b_scores.json:13085,13213,32197,32325`
- `R/feederbw_4ch/stage_b_scores.json:21101,21165,41172,41422,41503,41567`

The project-defined `wNRMSE = wMAE / rms_train` was reproduced for all 350 point forecasts.

**P1-06. The 17,000-node OOM attribution is unverified**

**S:193,196–197**

Local Scheduleurm records establish the following.

| Task | Status | Exit |
|---|---|---:|
| `t47221` | Failed, `BrokenProcessPool` | 1 |
| `t47222` | Failed, `BrokenProcessPool` | 1 |
| `t47223` | Completed through N=10,000 | 0 |

Both failed tasks have `failure_category=UNKNOWN`. Their recorded exceptions establish abrupt worker termination. Neither identifies the failed numerical operation or confirms an OOM kill.

`--max-ram-gb 20` is a pre-execution workspace check. It does not enforce a 20 GB process memory ceiling.

The measured 10,000-node peak is **3.359 GB**, equivalent to **3.129 GiB**. The stated 3.2 GB uses inconsistent units. The reported 5.7× RSS ratio compares cumulative process high-water marks.

Evidence:

- `R/benchmarks/l2_memory_benchmark.json:4–157`, particularly `120–155`
- `scripts/v2/benchmark_phase2c_d4_and_l2.py:179–241`
- `sensingcompress/v2/receipts.py:100–105`
- `C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json:1`, task fields `exit_code`, `failure_category`, `_diagnosis.tail`

The 17,000-node memory, timing and failure-stage claims cannot be certified from these records.

**P1-07. D4 mechanism and resource conclusions exceed the benchmark evidence**

**S:213,218–224**

The spatial-only model retains the learned token transformation and additive graph bias. The experiment does not isolate nonnegative softmax as the sole cause of the hydrological improvement.

The topology-constrained variant also uses softmax. Including it changes the FeederBW softmax range to **5.0826–6.5241**.

The reported topology penalties of `+29.0%` and `+71.3%` are correct against D1. Against the otherwise corresponding D4 full variant, they are **+28.36%** and **+80.49%**.

The 180-fit and 540-fit CPU projections reproduce correctly. The four-domain upper-bound and CUDA-minute claims remain unmeasured.

Evidence:

- `sensingcompress/v2/transformer_d4.py:41–66,75–105`
- `R/benchmarks/d4_canary_cpu_feederbw_p.json:82–89,515–570`
- `R/benchmarks/d4_canary_cpu_lamah.json:285–292,718–773`
- `scripts/v2/benchmark_phase2c_d4_and_l2.py:122–132`

### P2 — Reporting and receipt-schema discrepancies

| Finding | Exact evidence |
|---|---|
| **P2-01.** Only 230/305 LamaH entries explicitly contain `post_cutoff_payload_parsed=false`. The remaining 75 are inventory-only entries. Zero true values. | `R/lamah_qc/lamah_qc_audit.json:5–3225,3226–3525` |
| **P2-02.** Both CPU `projected_gpu_hours` fields contain `{"180":null,"540":null}`. The literal parent-null requirement fails **0/2 passed**, while all **4/4 projected values** are null. | `R/benchmarks/d4_canary_cpu_feederbw_p.json:86–89`, `d4_canary_cpu_lamah.json:289–292`, `tests/test_v2_phase2c_d4_and_materials.py:515` |
| **P2-03.** USGS directed retention gain should be `+0.0453` at S:113 and S:124. | `R/usgs_det/phase2c_results.json:4067,5492`, `directed_operators.*.retention` |
| **P2-04.** USGS Option B excess should be `22.34` at S:165. | `R/usgs_det/stage_b_scores.json:12445,12637,12829`, `avg_excess_sensors` |
| **P2-05.** The FeederBW concentration maximum at S:19 rounds directly to `0.065`, from `0.0654584533`. | `R/feederbw_4ch/phase2c_results.json:728`, `variance_concentration.c_sigma` |
| **P2-06.** S:142 omits available QC-clean `MI_indep_std` values of `82.6617` and `7.8438`. | `R/usgs_det/phase2c_results.json:26900`, `R/lamah_qc/phase2c_results.json:27576` |
| **P2-07.** S:132 overstates equal tuning budgets. Tuned methods use six non-ablation candidates. `top_var`, `top_area` and random placements are untuned. | `sensingcompress/v2/phase2c_controls.py:582–628,631–651` |
| **P2-08.** S:157's 36 queries apply to adaptive policies. Fixed-layout comparators use 12. | `R/usgs_det/stage_b_scores.json:12309,13333` |

## 5. Offline pytest and repository hygiene

The offline synthetic suite completed with **exit code 0**.

| Test group | Passed |
|---|---:|
| Vertical pilot | 29 |
| Round 2 hardening | 37 |
| Phase 2A | 12 |
| Phase 2B | 44 |
| Phase 2C | 42 |
| **Total** | **164** |

**164 passed, 0 failed, 0 skipped, 17 real-data cases deselected.** Runtime was 46.07 seconds.

Python 3.13.12, pytest 9.0.3, cached PyArrow 23.0.1 and PyTorch 2.11.0+cpu were used. Temporary fixtures and checkpoint exchanges ran in memory to preserve the read-only requirement. Native temporary-file behavior was therefore outside this test execution.

| Repository hygiene check | Result |
|---|---|
| Git-tracked files | 4,846 |
| Additional nonignored files | 53 |
| Git-visible files ≥10,000,000 bytes | **0/4,899** |
| Batch files ≥10,000,000 bytes | **0/65** |
| Confirmed plaintext credentials in batch | 0 |
| Confirmed historical repository credential exposures | **Present — P0** |
| Confirmed locked-window leakage into Phase 2C scores | 0 |

Ignored local assets include a 40,980,480-byte installer and 23 large files under `data/v2_splits/`. These are outside the Git-visible inventory.

## 6. Verification limitations

Remote states and raw split arrays were intentionally left on the server. Consequently, the audit establishes local receipt consistency and reconstructible scientific calculations, without independently regenerating the real-data experiments.

The Scheduleurm MCP inspection was unavailable because interactive approval was unavailable. Existing local scheduler records supplied the supplementary task evidence. No jobs were submitted or restarted.

The 75 inventory-only gap entries, missing per-feeder voltage-group vector, unrecorded 17,000-node stage measurements and historical hardware-utilization claims prevent unconditional certification of every narrative assertion.

**Final assessment:** The Phase 2C scientific outputs exhibit strong internal numerical consistency. The manuscript summary requires correction before it can serve as a reliable numerical ledger. The repository-wide credential exposure independently determines the requested overall verdict.

AUDIT_VERDICT: FAIL_P0_FOUND

