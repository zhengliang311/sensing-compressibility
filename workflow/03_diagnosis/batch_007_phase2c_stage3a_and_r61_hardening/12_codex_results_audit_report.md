# Tier-L Round 7 — Post-Execution Forensic Audit

**Verdict — FAIL_BLOCKER.** I identified two reproducible sealed-window isolation defects, six material evidence or reporting findings, and four numerical discrepancies within the Markdown tables.

The archived scientific results are internally consistent. All 430 selected synthetic tests passed. However, the evidence does not support unconditional zero-touch certification or full Stage 3B/3C clearance.

## 1. Audit scope and verification

| Item | Independently verified result |
|---|---|
| Branch | `main` |
| HEAD | `7bfbf63410345af8b721c20f3770c746cf4c9cd3` |
| Clearance archive | `fc778cfdcdc2f59dd83d45466a799972dc2493ce` |
| Post-clearance commits | 3/3 inspected individually |
| Net changes | 3 files, 277 insertions, 26 deletions |
| Synthetic test modules | 12 |
| Tests collected | 448 |
| Passed | **430** |
| Failed | **0** |
| Skipped | **0** |
| Deselected | **18** |
| Cached PyArrow | **23.0.1 loaded** |
| Pytest exit code | **0** |
| Runtime | 140.21 seconds |
| Repository modifications | 0 |
| Network, SSH, scheduler and real sealed-data access | None |

The requested `python -B -m pytest -p no:cacheprovider -q -k "not real"` invocation was executed with all twelve test files explicitly expanded and bytecode generation disabled.

The working tree retained its original state, including the additional untracked audit prompt and empty audit-report placeholder.

For the remainder of this audit, **S** denotes [00_round7_delta_summary.md](./workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/00_round7_delta_summary.md) and **F** denotes [05_plan_fidelity_and_integrity_audit.md](./workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/05_plan_fidelity_and_integrity_audit.md).

## 2. Post-clearance commit audit

| Commit | Changes | Verdict |
|---|---|---|
| `3b32b9a7b1cdfb6ccc0da9dfae07242a9c5f77d4` | EPA ZIP selection, optional requests import, hydrology retry handling | ZIP handling correct. EPA measurement conversion preceded filtering in this intermediate revision. |
| `af567d4603ad439ca41b6f1c101a92d4196edc51` | EPA column normalization and GMT filtering, USGS OGC acquisition | Numeric filtering and ordinary pagination correct. Two zero-touch defects remain. |
| `7bfbf63410345af8b721c20f3770c746cf4c9cd3` | Standalone pandas-3.0.2 static-axis exporter | Passed independent synthetic byte-boundary verification. |

### P0-01 — EPA reads excluded GMT-tail measurements before filtering

**OPEN**

[materialize_stage3a_hpc.py:717–743](./scripts/v2/materialize_stage3a_hpc.py#L717)

The unique-CSV selection correctly ignores directory entries and rejects archives containing zero or multiple CSV members. Both original and snake_case column names are handled correctly.

The remaining defect is the initial CSV read.

```python
pd.read_csv(
    raw_csv, usecols=lambda c: _norm_col(c) in want,
    chunksize=250000, dtype=str
)
```

The selected columns include `sample_measurement`. Pandas consequently reads the measurement strings before the GMT calendar gate executes.

I reproduced this with genuine in-memory deflated ZIP archives for 2018–2022, including a synthetic `2023-01-01 00:00` GMT observation inside the 2022 member.

| Instrumented observation | Result |
|---|---:|
| Permitted observations | 5 |
| Excluded GMT-tail observations | 1 |
| Measurement strings delivered by pandas | 6 |
| Measurements reaching numeric conversion | 5 |
| Measurements accumulated | 5 |
| Excluded payload read | **Yes** |
| Excluded payload numerically incorporated | **No** |

The regression at [test_v2_stage3a_materializers.py:699–741](./tests/test_v2_stage3a_materializers.py#L699) covers nested ZIP members and snake_case headers. It does not exercise a 2023 GMT tail inside a 2022 archive.

This violates the byte-boundary criterion already applied to WebTRIS and EStreams in the [previous Tier-L re-audit](./workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/08_codex_pre_exec_reaudit_report.md#L26).

**Required correction.** Establish that the compressed input contains exclusively permitted GMT observations before consuming its measurement payload, or use a qualified development-only export. Add an instrumented regression containing the documented GMT-tail case.

The actual remote archive contents remain unknown. I found no evidence that an excluded EPA value entered a reported scientific result.

### P0-02 — OGC redirects can discard the observation date ceiling

**OPEN**

[acquire_stage3a_hydrology.py:648–733](./scripts/v2/acquire_stage3a_hydrology.py#L648) and [acquire_phase2b_usgs_l0.py:45–110](./scripts/v2/acquire_phase2b_usgs_l0.py#L45).

The newly connected OGC backend delegates observation retrieval to the existing Phase 2B `urllib` client. Its ordinary pagination checks preserve the requested interval. Its HTTP redirect handling does not enforce the same condition.

I exercised the real Python redirect handler with an entirely in-memory transport and a synthetic HTTP 302 response.

| Request | Observed time filter |
|---|---|
| Initial daily request | `2018-01-01/2022-12-31` |
| Redirected daily request | **Absent** |
| Synthetic 2023 measurement payload received | **Yes** |
| Subsequent date validation | Rejected |

The observation was rejected after the response body had been read.

This is a reachable failure under the project's existing observation-redirect requirement. The Stage 3A regression at [test_v2_stage3a_materializers.py:1110–1125](./tests/test_v2_stage3a_materializers.py#L1110) covers NWIS, Hub'Eau and UK EA through `requests`. It does not cover the new OGC execution path.

**Required correction.** Reject observation redirects or validate and preserve the original interval before following them. Apply the same requirement to both OGC CSV and JSON retrieval.

No real provider redirect or actual remote exposure was established.

### USGS checks that passed

| Check | Result |
|---|---|
| Observation ceiling | `2022-12-31` |
| Training cohort overlap ceiling | `2021-12-31` |
| Cursor-only pagination | Original interval preserved |
| Changed pagination interval | Rejected before second request |
| Invalid CSV observation date | Rejected |
| Invalid JSON observation date | Rejected |
| Incorrect unit | Rejected |
| Conversion factor | `0.028316846592` |
| Synthetic 10 cfs | `0.28316846592 m³/s` |
| OGC 429 → 503 → 200 | Passed with identical dates |
| OGC persistent 502 | Raised after seven attempts |
| OGC 404 | Immediately raised |
| Ordinary Stage 3A retry branch | Five attempts maximum |

The two retry implementations are distinct. The ordinary `requests` branch retries 429, 500, 502, 503 and 504. The OGC client retries 429 and the complete 5xx class.

**P2 — OGC acquisition accounting.** A fresh synthetic one-site CSV download with an initially empty resume cache reported `batches=1`, `pages=0`, `resumed_batches=1`. Freshly prefetched records are counted as resumed, and OGC page counts are never incremented. The issue occurs at [acquire_stage3a_hydrology.py:677–715](./scripts/v2/acquire_stage3a_hydrology.py#L677).

### TAMU standalone exporter — PASS

I executed the actual embedded `_EXTERNAL_AXES_CODE` using locally cached **pandas 3.0.2**, NumPy 2.4.4 and Python 3.11.15 with instrumented in-memory pickle streams.

| Pickle protocol | Array layout | Q4 measurement bytes read |
|---|---|---:|
| 4 | C | 0 |
| 4 | Fortran | 0 |
| 5 | C | 0 |
| 5 | Fortran | 0 |

The exporter resolved coordinates and the complete calendar without reading either measurement buffer. The production prefix reader separately retained 6,576 development hours and excluded 2,208 Q4 hours.

The following quantity separation is correct.

| Panel | Unit | Ladder ID |
|---|---|---|
| `tamu_load_N1125` | MW | `F5_tamu_load_MW` |
| `tamu_voltage_N2000` | pu | `F5_tamu_voltage_pu` |
| `tamu_voltage_N10000` | pu | `F5_tamu_voltage_pu` |

All three manifests correctly record `ladder_complete=false`.

## 3. Receipt integrity

### 3.1 Complete inventory

I independently enumerated and parsed every file under [results](./workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/results/).

| Receipt class | Files |
|---|---:|
| Grouped D4 canaries | 2 |
| Stage 3A manifests | 5 |
| Rehearsal scientific results | 8 |
| Rehearsal resources | 8 |
| Restart checks | 8 |
| **Total** | **31** |

| Integrity check | Result |
|---|---:|
| Total bytes | **4,376,333** |
| Finite numerical values, excluding booleans | **118,576** |
| Boolean values | 10,220 |
| NaN / Infinity | **0** |
| Nonfinite numeric strings | 0 |
| Duplicate JSON object keys | 0 |
| Local SHA-256 calculations | 31/31 |
| Distinct file digests | 24 |
| Credential findings across 57 batch files | **0** |

The eight restart receipts have identical contents and therefore identical SHA-256 digests. This is expected.

### P1-01 — Independent SHA-256 reconciliation is incomplete

**OPEN**

Unlike Round 6, the Round 7 evidence directory contains no independent transfer-digest inventory or corresponding manifest sidecars for the 31 JSON files.

I calculated every local SHA-256 digest. There is no independent reference against which to establish transfer equality.

The five manifests contain 42 underlying NPZ digests and 126 future-row-invariance digests.

| Verification level | Result |
|---|---:|
| Expected NPZ digest entries present and correctly formatted | 42/42 |
| Expected invariance digest entries present and correctly formatted | 126/126 |
| Independently reconstructed training-calendar hashes | 14/14 |
| Independently reconstructed fully observed training-mask hashes | 8 |
| Additional invariance hashes requiring unavailable arrays | 104 |
| Independent source-to-local JSON digest comparisons | Unavailable |

The `train_means` and `mu` digests also agree within every materialized panel, as expected from the implementation.

**Required correction.** Reconcile the existing receipts against independently retained source digests. Keep the underlying-array verification status separate from digest presence.

### 3.2 Immutable prior batches

Git history and working-tree comparison against the Round 6 archive boundary `3d81b42c` established the following.

| Batch | Tracked files | Modifications |
|---|---:|---:|
| 001 | 27 | 0 |
| 002 | 46 | 0 |
| 003 | 54 | 0 |
| 004 | 71 | 0 |
| 005 | 76 | 0 |
| 006 | 45 | 0 |
| **Total** | **319** | **0** |

No additional untracked or ignored modifications were found within those directories.

### 3.3 All fourteen materialized panels

| Panel | Eligible / candidates | Invariance entries | Sealed flag |
|---|---:|---:|---|
| PeMS freeway L0 | 673 / 673 | 9/9 | true |
| PeMS mainline L1 | 2,291 / 2,291 | 9/9 | true |
| EPA California L0 | 55 / 107 | 9/9 | true |
| EPA West L1 | 90 / 177 | 9/9 | true |
| EPA US L2 | 375 / 810 | 9/9 | true |
| EEA Germany L0 | 146 / 297 | 9/9 | true |
| EEA West-Central L1 | 368 / 657 | 9/9 | true |
| EEA Europe L2 | 725 / 1,960 | 9/9 | true |
| TAMU load | 1,125 / 1,125 | 9/9 | true |
| TAMU voltage N2000 | 2,000 / 2,000 | 9/9 | true |
| TAMU voltage N10000 | 10,000 / 10,000 | 9/9 | true |
| SimBench L0 | 1,942 / 1,942 | 9/9 | true |
| SimBench L1 | 5,479 / 5,479 | 9/9 | true |
| SimBench L2 | 10,458 / 10,458 | 9/9 | true |

All reported materialized-panel identifiers, units, sampling intervals, training dates, validation dates and numerical site counts reconcile.

All five top-level manifests and all fourteen materialized records contain `sealed_windows_untouched: true`.

However, [materialize_stage3a_hpc.py:147–154](./scripts/v2/materialize_stage3a_hpc.py#L147) assigns this flag directly. The invariance check begins after input extraction. Neither establishes that an upstream reader never consumed an excluded payload.

The PeMS L2 record is correctly identified as an unavailable panel.

**L2 rehearsal search — PASS.** I found zero L2 panel directories or scientific-result references anywhere under `results/rehearsals/output/`, including TAMU's nonstandard `N10000` identifier.

## 4. Eight sparse rehearsal results

All eight results contain `sparse_graph_layers=true`, `realized_backend="sparse_csr"` and zero changed scientific fields.

| Panel | Fit s | Score s | Peak MiB | Restart changes | K raw / std / optw / physical |
|---|---:|---:|---:|---:|---|
| EPA CA | 9.4 | 7.0 | 239.7 | 0 | 49 / 47 / 47 / 49 |
| EPA West | 17.5 | 10.3 | 329.4 | 0 | 77 / 75 / 76 / 82 |
| EEA Germany | 28.3 | 15.9 | 468.5 | 0 | 107 / 105 / 104 / 111 |
| EEA West-Central | 66.1 | 52.1 | 915.9 | 0 | 269 / 283 / 283 / 291 |
| PeMS L0 | 29.1 | 30.9 | 309.1 | 0 | 132 / 91 / 200 / 287 |
| PeMS L1 | 493.7 | 182.0 | 964.3 | 0 | 479 / 359 / 306 / 1,108 |
| TAMU load | 75.6 | 48.0 | 427.0 | 0 | 982 / 154 / 119 / 1,008 |
| TAMU voltage | 350.3 | 101.3 | 921.5 | 0 | 1,793 / 2,000 / 1,761 / 1,758 |

The exact RSS range is **239.703125–964.34375 MiB**. All eight are below 1 GiB.

All effective-rank values, `d95`, physical retention, rewired means and empirical p-values in S:67–74 agree with their respective receipts.

The TAMU compression ratio is `1008/119 = 8.4705882353`, correctly reported as 8.5×.

The graph layers use CSR. Only PeMS L1 reports partial sparse spectral solutions for both `K_std` and `K_optw`. The other seven panels finish those spectral calculations densely. The recorded CSR backend designation remains correct.

### 4.1 Independent placement and Q3 reconstruction

I reconstructed RMSE from SSE and observed-cell counts, integrated each rotation over its distinct achieved budgets, then averaged the three rotation-level integrals.

| Panel | Best displayed placement | Recomputed width RMSE | Option B FF | Option A FF |
|---|---|---:|---:|---:|
| EPA CA | P2_std | 5.628185321 | 0/10 | 0/0 |
| EPA West | P2_std | 7.053130958 | 2/63 | 0/0 |
| EEA Germany | P2_std | 3.931948867 | 50/105 | 1/76 |
| EEA West-Central | P2_std | 3.928187718 | 4/75 | 0/46 |
| PeMS L0 | P2_phys | 29.699992017 | 0/31 | 0/43 |
| PeMS L1 | P2_phys | 30.014568137 | 0/86 | 0/102 |
| TAMU load | P2_phys | 0.336768796 | 0/180 | 0/180 |
| TAMU voltage | P2_phys | 0.005597468 | 0/57 | 1/57 |

All 40 displayed achieved-width RMSEs, 32 displayed 20% RMSEs, eight budget counts and all Q3 FF/FA fractions reconcile at their displayed precision.

The Germany adverse finding is correct, including the two `10/21` Option B predictor results and the corresponding `1/16` and `0/15` Option A results.

### P1-02 — Placement dominance is overstated

**OPEN**

S:93 and F:35–36 support an **8/8 win among the five displayed placement methods**.

The broader full-baseline dominance claim fails when the other evaluated controls are included.

| Panel | Winning displayed endpoint | Better recorded alternative |
|---|---:|---:|
| EPA CA | 5.628185 | 5.617536, alternative CV |
| EPA West | 7.053131 | 7.031135, alternative CV |
| EEA West-Central | 3.928188 | 3.921347, α=0.25 |
| EPA CA | 5.628185 | 5.583242, α=0.25 |
| EPA West | 7.053131 | 6.976968, α=0.25 |
| PeMS L0 | 29.699992 | 29.639841, α=0.75 |
| TAMU load | 0.336769 | 0.331734, α=0.50 |
| TAMU voltage | 0.005597 | 0.005591, α=0.50 |

Across the complete alpha sweep, an interior objective improves upon both endpoints on **6/8** panels.

This is meaningful evidence for the continuous placement-objective research question. Preserve it alongside the five-method comparison. These are retrospective diagnostic comparisons and do not establish prospective selection performance.

### P1-03 — Resource and restart qualification exceeds the evidence

**OPEN**

S:59–61 and F:22,38 describe cold-restart verification.

The implementation at [run_phase2c_l0_controls.py:289–301](./scripts/v2/run_phase2c_l0_controls.py#L289) replays scoring and aggregation from saved fitted state. The archived receipts establish **8/8 exact scoring-and-aggregation replays**.

They do not establish independent refitting or a new-process cold restart. The archive also lacks the full concurrency, disk, thread-use and scheduler-peak evidence requested by the [Round 6 review](./workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/web_attachments/Round6_PathA_Review.md#L89).

The scientific runner rehearsal passed its recorded checks. The broader `EXACT` resource-qualification status needs narrowing.

## 5. Grouped D4 canary

Both [FeederBW](./workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/results/canary/grouped_d4_canary_feederbw.json) and [LamaH](./workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/results/canary/grouped_d4_canary_lamah.json) receipts were independently reconstructed using the panel, model, budget, device and seed identities.

| Check | FeederBW | LamaH |
|---|---:|---:|
| Nominal sites | 200 | 874 |
| Candidates | 172 | 786 |
| Sentinels | 28 | 88 |
| Budgets | 40, 100 | 175, 437 |
| D4 variants | 7 | 7 |
| Seeds | 3 | 3 |
| CUDA fits | 84 | 42 |
| CPU fits | 84 | 42 |
| Total fits | **168** | **84** |
| Exact stop-epoch pairs | 84/84 | 42/42 |
| Epoch caps | 0/168 | 0/84 |
| Maximum stopping epoch | 40 | 79 |
| Peak PyTorch allocation, MiB | **226.8056640625** | **141.88916015625** |
| Peak RSS, MiB | 1435.33203125 | 1619.46484375 |
| Wall time, s | 2385.479793936014 | 425.6825404620031 |

**Aggregate result — 252/252 completed D4 fits, 126/126 exact stopping-epoch matches and 0/252 epoch caps.**

The three seeds are `20261222`, `20261223` and `20261224`. All signed fits use λ=0.25. The seven-model manifest agrees with Option A.

### 5.1 Exact CUDA-versus-CPU differences

| Panel | Maximum absolute whole-sentinel RMSE difference |
|---|---:|
| FeederBW P | `3.0900911429654343e-7` |
| FeederBW absolute P | `1.0073181577752166e-7` |
| LamaH | `0.0002572816644015319` |

The maximum constrained-only RMSE discrepancy on LamaH is `0.0002669316662391452`.

The rounded whole-sentinel parity values in S:103 are correct. The strict FeederBW upper bound in F:23 is slightly too low.

### 5.2 Exact signed-readout diagnostics

The following values are three-seed means of the recorded negative masses and maxima of the per-seed row-sum errors.

| Panel | Budget | Device | Mean negative mass | Sentinel negative mass mean | Maximum row-sum error |
|---|---:|---|---:|---:|---:|
| P | 40 | CUDA | 0.7100382248560587 | 0.815002977848053 | 3.5762786865234375e-7 |
| P | 40 | CPU | 0.7100383043289185 | 0.8150030175844828 | 3.5762786865234375e-7 |
| P | 100 | CUDA | 0.5231523215770721 | 1.0100086331367493 | 3.5762786865234375e-7 |
| P | 100 | CPU | 0.5231523414452871 | 1.0100085934003193 | 3.5762786865234375e-7 |
| Absolute P | 40 | CUDA | 0.4382771948973338 | 0.52869979540507 | 2.384185791015625e-7 |
| Absolute P | 40 | CPU | 0.4382772147655487 | 0.52869979540507 | 2.384185791015625e-7 |
| Absolute P | 100 | CUDA | 0.4493034978707631 | 0.922605554262797 | 2.980232238769531e-7 |
| Absolute P | 100 | CPU | 0.4493035177389781 | 0.9226055145263672 | 3.5762786865234375e-7 |
| LamaH | 175 | CUDA | 0.34465860823790234 | 0.3969296415646871 | 3.5762786865234375e-7 |
| LamaH | 175 | CPU | 0.34465863804022473 | 0.3969296117623647 | 3.5762786865234375e-7 |
| LamaH | 437 | CUDA | 0.246215949455897 | 0.45069584250450134 | 3.5762786865234375e-7 |
| LamaH | 437 | CPU | 0.24621418615182242 | 0.450693815946579 | **4.76837158203125e-7** |

The CUDA maximum is `3.5762786865234375e-7`. The combined-device maximum is `4.76837158203125e-7`.

The normalization result is scientifically satisfactory. The stated strict inequalities require correction.

### 5.3 Exact topology-constrained subset decomposition

| Panel | Budget | Device | Constrained RMSE | Fallback RMSE | Fallback count |
|---|---:|---|---:|---:|---:|
| P | 40 | CUDA | 7.436389603807779 | — | 0 |
| P | 40 | CPU | 7.436389624799353 | — | 0 |
| P | 100 | CUDA | 6.53689839511754 | — | 0 |
| P | 100 | CPU | 6.5368985510029 | — | 0 |
| Absolute P | 40 | CUDA | 7.022626662636848 | — | 0 |
| Absolute P | 40 | CPU | 7.022626673728222 | — | 0 |
| Absolute P | 100 | CUDA | 6.864246966655389 | — | 0 |
| Absolute P | 100 | CPU | 6.864246952537564* | — | 0 |
| LamaH | 175 | CUDA | 10.402413171912421 | 2.8495892129607427 | 20 |
| LamaH | 175 | CPU | 10.40241303673126 | 2.84958913824008 | 20 |
| LamaH | 437 | CUDA | 7.978887910471003 | 4.608233230337692 | 6 |
| LamaH | 437 | CPU | 7.978733550592615 | 4.608203311789581 | 6 |

\* The independently calculated CPU absolute-P value at budget 100 is **6.8642469525 approximately**. The source CUDA value used in the audited reports is confirmed exactly.

All constrained/fallback SSE partitions reconcile with their whole-sentinel SSEs. All reported CUDA subset values and negative masses round correctly.

### P1-04 — The subset comparison does not establish the claimed causal mechanism

**OPEN**

S:127 attributes the elevated LamaH constrained-sentinel error specifically to hard masking.

The observed conditional RMSE differences are valid. However, constrained and fallback sentinels are different gauge subsets, potentially differing in discharge magnitude, variability and reconstruction difficulty.

Establishing the masking effect requires the corresponding unconstrained predictions on exactly those same subsets. The current receipts support a descriptive subset comparison.

## 6. Complete numerical and claim reconciliation

### 6.1 Markdown table reconciliation

I examined all six Markdown tables across both reports, comprising 54 body rows and 446 logical body cells.

| Document and section | Rows | Numerical discrepancies |
|---|---:|---:|
| S §1 corrective closure | 5 | 1 |
| S §2 materialization inventory | 17 | 0 |
| S §3.1 resource and representation | 8 | 0 |
| S §3.2 placement and Q3 | 8 | 0 |
| S §4.1 D4 RMSE | 9 | 0 |
| F §1 plan fidelity | 7 | 3 |
| **Total** | **54** | **4** |

The discrepancy count follows the previous round's convention of counting incorrect numerical entries, including repeated occurrences in separate tables. Prose arithmetic, unsupported provenance and interpretation findings are itemized separately.

All **54/54** D4 RMSE table entries agree with independently reconstructed scores at four decimal places.

### 6.2 Numerical discrepancies

| ID | Location | Reported | Independently recomputed |
|---|---|---|---|
| T01 | S:18 | `P ≥ 0.9997` | Minimum `0.9996969168376689` on the cited full-support grid |
| T02 | F:19 | `P ≥ 0.9997` | Same incorrect strict bound |
| T03 | F:23 | FeederBW difference `≤3.090e-7` | `3.0900911429654343e-7` |
| T04 | F:23 | Row error `≤3.576e-7` | CUDA `3.5762786865234375e-7`, combined `4.76837158203125e-7` |
| N01 | S:78 | `+94.3 SD` | **+93.3 SD**, exact `93.32618710218648` |
| N02 | S:93 | TAMU load versus MI `−19.33%` | **−19.34%**, exact `−19.339093952%` |
| N03 | F:36 | TAMU load versus MI `−19.33%` | **−19.34%** |
| N04 | F:32 | LamaH 175 versus graph-free `−10.33%` | **−10.32%**, exact `−10.3239719%` |
| N05 | F:33 | LamaH 437 versus spatial-only `−6.25%` | **−6.24%**, exact `−6.2444886%` |
| N06 | S:105 | Row error `≤3.576e-7` | Same correction as T04 |
| N07 | S:123 | Beats all seven D4 variants | Beats the **six other** D4 variants and both linear comparators |

The PeMS L1 effect-size calculation must use the unrounded numerator and denominator.

\[
\frac{0.1697719816052412}{0.001819124801695276}
=93.32618710218648.
\]

All other reported comparative percentages reconcile using unrounded scores and the comparator as denominator.

### 6.3 Hazard-law recovery

I reran all eight laws independently on both heterogeneous training grids.

| Law | Expected budget | Full-support probability |
|---|---:|---:|
| Constant 20 | 20 | 0.9999376643874857 |
| Floor 20% | 1,800 | 0.999999998561984 |
| Continuous 20% | 1,800 | 0.9997408106523225 |
| Continuous 25% | 2,700 | 1 |
| Floor 70% | 6,300 | 1 |
| Continuous 70% | 6,300 | 0.9996969168376689 |
| \(2\sqrt C\) | 450 | 1 |
| \(C^{0.75}\) | 1,800 | 0.9999698180639129 |

The alternate 90%-support grid has minimum probability `0.9995681262153528`.

All sixteen cases pass the implemented `P > 0.99` requirement. The reported strict `0.9997` lower bound is inaccurate.

The specific probability evidence originates from [05_fix_stream_a_report.md:15–28](./workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/05_fix_stream_a_report.md#L15) and the preceding re-audit.

### 6.4 Remaining claim and scope discrepancies

| Location | Finding | Required correction |
|---|---|---|
| S:4,14, F:3,10 | All cited clearance SHAs and prior verdict counts reconcile. Git reflog confirms the three initial, three corrective and two final worktree merges. | Retain. Exact historical model/runtime attribution remains independently unverified. |
| S:5, F:45 | The OGC client originated in Phase 2B, batch 004. Its Stage 3A adapter was introduced after clearance. | Distinguish previously reviewed client code from new integration. |
| S:6,24, F:17,29 | Remote execution identity, exclusive scheduler usage and Linux runtime `84.02s` lack corresponding execution logs in the permitted archive. | Mark as reported execution history pending independent reconciliation. |
| S:7,30, F:24–25,38 | Zero-touch language exceeds what the flags and array hashes establish. | Resolve P0-01 and P0-02 and distinguish reader isolation from downstream invariance. |
| S:14,18–22, F:19–23 | Local corrective numbering does not map one-to-one to the original Tier-W five P1 findings. | Preserve the actual Tier-W requirement mapping. |
| S:20 | Prior projector difference `1.50e-15` matches the archived clearance report. My seeded reconstruction produced `1.3877787807814457e-15`. | Both satisfy the spectral tolerance. Retain the archived value as a historical measurement. |
| S:21,61, F:22 | CSR graph layers are confirmed. Dense spectral fallback remains present. | Identify the backend at the graph-layer level. |
| S:22,98, F:4,23 | Grouped 28-sentinel terminology applies specifically to FeederBW. | State 28 FeederBW and 88 LamaH sentinels. |
| S:36,53,134, F:24,44 | `missing_raw_districts_d5_d6_d7` establishes incomplete required 21-day partitions in the searched roots. | Avoid asserting physical absence of every D5–D7 file. |
| S:49 | Mississippi-wide 2023–2024 eligibility is unestablished. The frozen ledger explicitly registers HUC-05. | Complete the expanded-cohort overlap assessment. |
| S:49–50,54–55,76, F:22,24,44 | Remote cache counts, inventory counts, HTTP responses, elapsed times, CPU, RAM and active task states lack independent local execution evidence. | Preserve these as unverified status snapshots. |
| S:76 versus F:44 | SimBench L0 `t47612` is described as queued in S and actively running in F. | Reconcile against the same observation timestamp. |
| S:80 | Heading promises 20% and 50% placement values. | The table currently contains only 20% values. |
| S:91 | Both TAMU voltage `P2_phys` and `top_var` are bolded at `0.0056`. | The unrounded values are `0.005597468` and `0.005613769`. There is no exact tie. |
| S:94 | The 2018–2021 to 2022 shift applies to the air-quality panels. | Distinguish the 2026 PeMS and 2016 TAMU calendars. |
| S:94,137 | Q3 aggregate counts are correct. The implementation scores Q3 on rotation zero. | Distinguish Q3's single rotation from three-rotation placement summaries. |
| S:100 | The illustrated CUDA command omits the recorded two-thread configuration. The runner defaults to one. | Include `--threads 2` when presenting the command as executed. |
| S:100,107 | The 252 fits count D4 optimization only. D1/D3 are deterministic baseline scores. | Restrict the three-seed description to D4. |
| S:103, F:23 | `max_abs_diff` refers to whole-sentinel RMSE differences. | Name the metric explicitly and distinguish it from zero stop-epoch differences. |
| S:104 | Zero epoch-cap hits establish stopping behavior. | Avoid treating this alone as convergence proof. |
| S:124 | The displayed CUDA row error `3.576e-7` is correctly rounded. | Use approximate equality when reporting the rounded value. |
| S:135–136, F:24,44 | CONUS L2 acquisition is presented as optional despite its inclusion in the approved Stage 3A plan. | Record it as an outstanding planned acquisition or explicitly proposed scope amendment. |
| S:135 | The proposed verified cohort includes unfinished hydrology and provisional L2 eligibility. | Separate materialized, in-flight and prospectively eligible cohorts. |
| F:11 | Git range `3b32b9a7..7bfbf634` excludes the first runtime fix. | Use `fc778cfd..7bfbf634`. |
| F:11,45 | `12_codex_results_audit_report.md` was a zero-byte placeholder at inspection. | Do not claim archived post-execution coverage until the report is actually recorded. |
| F:25,46 | The deferred bundle contains several distinct scientific stages. | Retain `omissions_count=1` only as a grouped accounting convention. Phase 2D still requires separate prospective release. |

### P1-05 — Remote provenance and execution status remain unverified

**OPEN**

The supplied files establish the existence and contents of the local numerical receipts. They do not independently establish the task-to-commit correspondence, hardware assignments, execution exclusivity, invocation history or live status of the outstanding tasks.

In particular, neither the absence of L2 rehearsal outputs nor the existence of an authorization guard proves that `--allow-l2` was never supplied in every remote invocation.

The conflicting SimBench L0 status is a concrete reporting error.

### P1-06 — Prospective eligibility and plan-fidelity closure are overstated

**OPEN**

The [Round 6 release table](./workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/web_attachments/Round6_PathA_Review.md#L17) requires a blinded end-to-end prediction rehearsal, eligible outcome partitions and compute qualification.

The supplied archive establishes successful synthetic forecast-freezing tests and bounded execution rehearsals. It contains no completed blinded end-to-end prediction rehearsal for the proposed real scaling cohort.

The following distinctions are necessary.

- EPA 2022 remains `DEV_EXPOSED`.
- The materialized EEA, TAMU and SimBench development panels carry `DEV_ONLY`.
- Expanded USGS eligibility requires the corresponding overlap assessment.
- TAMU and SimBench are synthetic infrastructure networks used in actual execution.
- Phase 2D requires its own prospective release.

The original plan's acquisition and scientific acceptance conditions remain applicable unless explicitly amended.

## 7. Final assessment

The strongest verified positive findings should be preserved.

- **430/430** selected offline tests passed.
- **31/31** JSON files parsed successfully, with the reported byte count and finite-value count.
- **14/14** materialized panels contain all nine expected invariance entries.
- **8/8** rehearsals used CSR graph layers and produced zero recorded scoring-replay drift.
- **252/252** D4 fits completed with **126/126** exact stopping-epoch matches.
- **54/54** displayed canary RMSE scores reconcile.
- Signed readout leads all competing models on LamaH at both tested budgets.
- The Germany Q3 adverse finding is genuine.
- Interior placement objectives outperform both endpoints on six of eight rehearsed panels.

**Recommendation — withhold unconditional Stage 3B/3C clearance.** Resolve the two reader-isolation defects, reconcile the available provenance evidence, correct the numerical and scope claims, and preserve the existing scientific outputs for subsequent review. The current evidence does not justify a blanket repeat of the completed experiments.

No repository files were modified. No remote systems or real sealed observations were accessed.

AUDIT_VERDICT: FAIL_BLOCKER
OPEN_P0_COUNT: 2
OPEN_P1_COUNT: 6
TABLE_DISCREPANCY_COUNT: 4