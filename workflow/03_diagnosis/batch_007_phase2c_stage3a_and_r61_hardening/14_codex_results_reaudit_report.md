# Tier-L Round 7 — Independent Post-Execution Re-Audit

**Verdict — PASS_NO_P0.** Both reader-isolation defects are closed on `8a5620a6`. All 462 selected offline tests passed, and all 37 scientific receipts match their recorded remote digests.

**Two P1 reporting findings remain partially open, with one numerical table discrepancy.** Neither changes the reconstructed scientific results.

The audit was read-only. No repository files were modified. No network, SSH, scheduler operations or real sealed-data access occurred.

## 1. Independent verification

| Check | Verified result |
|---|---|
| Branch | `main` |
| HEAD | `8a5620a68ab3c3ea37de7cd6d7e64ebb4aba55e6` |
| Diff against `7bfbf634` | 4 files, 342 insertions, 57 deletions |
| Test modules | 12 |
| Collected | 480 |
| Passed | **462** |
| Failed | **0** |
| Skipped | **0** |
| Deselected | **18** |
| Cached PyArrow | 23.0.1 loaded |
| Pytest exit code | 0 |
| Runtime | 144.68 seconds |

The two audited Markdown documents and `results/` remain untracked local evidence. Their contents were inspected alongside the committed source.

### P0-01 — EPA GMT-tail isolation — CLOSED

Independent synthetic DEFLATE and CSV probes confirmed the requested behavior in [materialize_stage3a_hpc.py](scripts/v2/materialize_stage3a_hpc.py#L717).

| Adversarial input | Result |
|---|---|
| Uncertified ZIP | 0 decompressed bytes |
| Missing certification entry | 0 decompressed bytes |
| Missing exclusion declaration | 0 decompressed bytes |
| Invalid certification date | 0 decompressed bytes |
| Tampered ZIP | 0 decompressed bytes |
| Correct digest with hidden `2023-01-01 00:00` row | `ValueError`, zero excluded numeric conversions |
| Plain CSV, unquoted excluded date | Stopped at byte 190/217 |
| Plain CSV, quoted excluded date | Stopped at byte 191/219 |

Both plain CSV probes stopped precisely at the final excluded date digit, before the measurement payload.

The compressed-input guarantee depends on truthful development-partition certification. A falsely certified archive is detected after decompression, as specified.

### P0-02 — OGC redirect isolation — CLOSED

I exercised the genuine Python `urllib` status and redirect machinery with an in-memory HTTP transport.

| HTTP status | JSON `_daily` | CSV `_daily_batch_csv` | Redirected requests | Redirected bytes |
|---|---|---|---:|---:|
| 301 | Rejected | Rejected | 0 | 0 |
| 302 | Rejected | Rejected | 0 | 0 |
| 303 | Rejected | Rejected | 0 | 0 |
| 307 | Rejected | Rejected | 0 | 0 |
| 308 | Rejected | Rejected | 0 | 0 |

Both missing-filter and changed-interval targets were exercised. The Phase 2B and Stage 3A CSV acquisition paths propagated redirect refusal without silently falling back to JSON.

### P2 — OGC accounting

The originally reported defect is closed.

| Run | Batches | Resumed batches | Pages |
|---|---:|---:|---:|
| Fresh one-site CSV | 1 | 0 | 1 |
| Resumed one-site CSV | 1 | 1 | 0 |

**Residual nonblocking accounting issue.** A successfully downloaded CSV containing an invalid site triggers JSON fallback. My synthetic run retrieved two HTTP pages but reported `pages=1`. The exception branch at [acquire_stage3a_hydrology.py:689](scripts/v2/acquire_stage3a_hydrology.py#L689) discards the already-retrieved CSV page count.

## 2. Receipt integrity and provenance

| Audit item | Independently verified |
|---|---:|
| Scientific and manifest receipts | 37 |
| Provenance files | 2 |
| Total JSON files | **39** |
| Scientific receipt bytes | **5,611,010** |
| Finite numerical values, excluding booleans | **160,904** |
| Boolean values | 12,712 |
| NaN / Infinity | 0 |
| Duplicate JSON keys | 0 |
| Credential findings across 69 batch files | 0 |
| SHA-256 matches | **37/37** |
| SHA-256 mismatches | **0** |
| Immutable prior-batch files | 319 |
| Prior-batch modifications | **0** |

All 28 HPC NFS receipts and nine GPU2 receipts match [remote_receipt_sha256.json](workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/results/provenance/remote_receipt_sha256.json).

The five manifests contain all 42 expected NPZ digest entries and all 126 invariance entries across 14 materialized panels. I independently reconstructed all 14 training-calendar digests and eight fully observed training-mask digests. The remaining 104 array-dependent digests require the underlying remote arrays.

### Task provenance

The [15-task export](workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/results/provenance/scheduleurm_tasks_r7.json) contains:

- 12 completed tasks, including 11 explicit zero exits.
- One failed task, `t47578`, with exit code 1.
- Two tasks recorded as running, `t47594` and `t47604`.
- Seven rehearsal commands covering ten L0/L1 panels.
- **Zero L2 evaluation invocations and zero L2 rehearsal outputs**, including `tamu_voltage_N10000`.

The SimBench L2 materialization is correctly distinguished from L2 scientific evaluation.

## 3. Independent SimBench reconstruction

Both newly added rehearsals satisfy every requested backend and replay condition.

| Metric | SimBench L0 | SimBench L1 |
|---|---:|---:|
| Supported sites | 1,930 | 5,477 |
| Training rows | 17,472 | 17,472 |
| `sparse_graph_layers` | True | True |
| `realized_backend` | `sparse_csr` | `sparse_csr` |
| `K_std.used_sparse` | True | True |
| `K_optw.used_sparse` | True | True |
| Changed scientific fields | 0 | 0 |
| Fit seconds | 312.494428 | 4,211.820722 |
| Score seconds | 114.540363 | 431.750359 |
| Peak RSS, MiB | 1,790.152344 | 5,200.445313 |
| K raw / std / optw / physical | 69 / 63 / 17 / 610 | 83 / 50 / 28 / 88 |

### Achieved-width RMSE

Reconstructed from per-rotation SSE, observed-cell counts and achieved-budget integration.

| Placement | SimBench L0 | SimBench L1 |
|---|---:|---:|
| P2_phys | 9.1840827581e−6 | 3.1672255647e−6 |
| **P2_std** | **7.2577233600e−6** | **2.7267773507e−6** |
| MI | 7.8258691004e−6 | 2.9164653995e−6 |
| Random | 1.8984337142e−5 | 3.4303759721e−6 |
| Top variance | 9.0206629978e−5 | 6.6991474659e−5 |

### Rewiring and Q3

| Metric | SimBench L0 | SimBench L1 |
|---|---:|---:|
| Physical retention | 0.1352552387182066 | 0.3334377565169105 |
| Rewired mean | 0.13433138699876102 | 0.3298195859860032 |
| Rewired SD | 6.140539565220218e−5 | 9.189276058973588e−5 |
| Standardized effect | +15.0451228208 | +39.3738364991 |
| Empirical p-value | 0.03846153846 | 0.03846153846 |
| Option B FF / FA | 0/180 / 0/180 | 0/180 / 0/180 |
| Option A FF / FA | 0/180 / 0/180 | 0/180 / 0/180 |

All displayed scientific-notation values reconcile.

## 4. Complete numerical reconciliation

The audited documents are [00_round7_delta_summary.md](workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/00_round7_delta_summary.md), designated **S**, and [05_plan_fidelity_and_integrity_audit.md](workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/05_plan_fidelity_and_integrity_audit.md), designated **F**.

| Table | Body rows | Logical cells | Numerical discrepancies |
|---|---:|---:|---:|
| S §1 corrective closure | 5 | 20 | 0 |
| S §2.1 materialization | 14 | 126 | 0 |
| S §3.1 resources and representation | 10 | 150 | 0 |
| S §3.2 placement and Q3 | 10 | 100 | 0 |
| S §4.1 D4 RMSE | 9 | 63 | 0 |
| F §1 plan fidelity | 6 | 30 | **1** |
| **Total** | **54** | **489** | **1** |

All 50 achieved-width RMSEs, 80 fixed-budget RMSEs, 20 budget counts, 40 Q3 fractions, ten rewiring effects and 54 canary RMSE cells reconcile at their displayed precision.

All comparative percentages reconcile using unrounded scores.

### Previous numerical findings

| Finding | Verified correction | Status |
|---|---|---|
| T01–T02 | Hazard minima 0.9996969168376689 and 0.9995681262153528 | Closed |
| T03 | FeederBW maximum difference 3.0900911429654343e−7 | Closed |
| T04 | CUDA/combined row errors 3.5762786865e−7 / 4.7683715820e−7 | Closed |
| N01 | PeMS L1 +93.3261871022 SD | Closed |
| N02–N03 | TAMU load −19.339093952% | Closed |
| N04 | LamaH 175 −10.3239719% | Closed |
| N05 | LamaH 437 −6.2444886% | Closed |
| N06 | Separate CUDA and combined row errors | Closed |
| N07 | Six competing D4 variants plus two linear baselines | Closed |

All 16 hazard-law recovery cases exceed 0.99. The six-tributary spectral reconstruction also reproduces multiplicity five, `K95=6`, projector difference `1.3877787807814457e−15` and CSR residual `6.236520289623835e−16`.

### Canary and scientific conclusions

The following conclusions are supported.

- **252/252** D4 fits completed, with **126/126** exact CPU/CUDA stopping-epoch matches and zero epoch-cap hits.
- The signed readout leads all eight competing methods on LamaH at both budgets.
- The signed readout leads the nonlinear alternatives on FeederBW-P at 50% retention. Both linear comparators remain better.
- P2 endpoints win **10/10** five-method placement comparisons.
- Interior alpha objectives improve both endpoints on **6/10** panels.
- Germany's adverse Q3 result remains **50/105 versus 1/76**.
- The LamaH constrained/fallback decomposition is correctly presented as descriptive.

## 5. Remaining findings and scope qualifications

### P1-03 — Resource accounting remains partially open

**S:93, F:23, F:45**

The reported SimBench L1 completion time includes only fitting and initial scoring.

| Quantity | Verified duration |
|---|---:|
| Fit | 4,211.820722 s |
| Initial score | 431.750359 s |
| Fit plus initial score | **4,643.571081 s — 77.39 min** |
| Initial aggregation | 0.275539 s |
| Full task `t47599` elapsed | **5,077.222781 s — 84.62 min** |

The [resource receipt](workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/results/rehearsals/output/r7_stage3a/rehearsal_simbench_l1/phase2c_resources.json) is written before [restart replay](scripts/v2/run_phase2c_l0_controls.py#L289).

Consequently, the 77.4-minute complete-rehearsal attribution in F:23 constitutes **one numerical table discrepancy**. S:93 and F:45 repeat the issue in prose.

Additionally, the canary's 226.81/141.89 MiB figures measure PyTorch allocation. The recorded scheduler peak for `t47576` is 690 MB.

The revised saved-state replay qualification is otherwise correct.

### P1-05 — Historical execution provenance remains partially open

| Location | Remaining issue |
|---|---|
| S:15,76 | `t47610` has no `exit_code` key. Its status is `done`, and all three receipts match. |
| S:18, F:19,43 | Task chronology supports the reported revisions, but exported metadata contains no deployed commit SHA or file-access trace. |
| S:18 | Historical blanket zero-touch assurance exceeds the available evidence. |
| S:60 | The exact failing step of `t47578` is plausible from command ordering and subsequent receipts. Its aggregate exit code alone cannot establish that step. |
| S:120 | The RTX 3080 Ti designation is absent from the supplied task and scientific receipts. |
| F:3 | `3b32b9a7..7bfbf634` excludes the first runtime fix. The correct three-commit range is `fc778cfd..7bfbf634`. |
| F:43 | HTTP probe results and live acquisition status remain historical operational observations. |

All referenced commit SHAs resolve correctly. The four-commit range `fc778cfd..8a5620a6` is correct.

No evidence establishes actual historical incorporation of a sealed measurement into the reported scientific results.

### Additional nonblocking corrections

- **S:94.** Shared feeder load/PV profiles are a plausible explanation for SimBench's low rank. The archived experiments do not isolate that mechanism.
- **S:95.** `93.33 SD` is correctly rounded. Its exact value is `93.32618710218648`.
- **S:113, F:35.** Alternative CV also improves SimBench L0 to `7.189677659656992e−6`. The stated EPA improvements and five-method comparison remain correct.
- The previously disclosed diagnostic `k_max=5` truncation issue remains outside the audited production paths.

## 6. Closure assessment

| Previous finding | Re-audit status |
|---|---|
| P0-01 EPA isolation | **Closed** |
| P0-02 OGC redirects | **Closed** |
| P1-01 Receipt digest reconciliation | **Closed** |
| P1-02 Placement dominance qualification | **Closed** |
| P1-03 Resource and restart qualification | **Partially open** |
| P1-04 Conditional subset interpretation | **Closed** |
| P1-05 Remote execution provenance | **Partially open** |
| P1-06 Prospective eligibility reporting | **Closed for reporting scope** |
| Original P2 fresh/resumed accounting | **Closed**, with residual fallback undercount |
| T01–T04 | **4/4 closed** |
| N01–N07 | **7/7 closed** |
| Previous §6.4 scope notes | Partially closed |

## 7. Release assessment

**The completed scientific evidence is suitable for Tier-W review after the remaining reporting corrections.** The audit provides no justification for repeating the completed scientific experiments.

The existing release conditions remain applicable. Definitive Stage 3B fitting requires the blinded end-to-end rehearsal and resolved cohort eligibility. Stage 3C requires verified prediction freezing, eligible outcome partitions and compute qualification. Phase 2D remains separately sealed.

AUDIT_VERDICT: PASS_NO_P0
OPEN_P0_COUNT: 0
OPEN_P1_COUNT: 2
TABLE_DISCREPANCY_COUNT: 1

