# Tier-L Forensic Re-Audit — Phase 2C `batch_005`, Fix Cycle 1

**Overall verdict — FAIL.** One P0 finding remains open. All 15 requested P1 and P2 reporting corrections are closed.

The numerical ledger passes independently, with **846/846 original entries correct**, four additional entries correct, and **30/30 local SHA-256 comparisons passed**.

No files were modified.

## 1. P0 credential audit

**P0-01 — OPEN**

The repository-wide scan covered 4,846 tracked files and 55 additional nonignored files, including archive contents and extracted PDF text.

| Finding | Location | Status |
|---|---|---|
| Previously identified credentials in the research log | [2026-04-25_phase2_loaders.md](imported_history_and_designs/original_designs_and_logs/research_log/2026-04-25_phase2_loaders.md), lines 18, 21, 29, 31 | Corrected |
| Residual PeMS password fragment following a redaction marker | [01_2026-05-14_Nature_SensorCompress.md:216](imported_history_and_designs/codex_chats/01_2026-05-14_Nature_SensorCompress.md#L216) | **OPEN** |
| Plaintext historical EPA AQS API key in the third position of the documented key sequence | [01_2026-05-14_Nature_SensorCompress.md:4107](imported_history_and_designs/codex_chats/01_2026-05-14_Nature_SensorCompress.md#L4107) | **OPEN** |

The PeMS fragment matches the suffix of the original password. The remaining EPA key is distinct from the four literals removed during this fix cycle.

No additional confirmed NEON/JWT tokens, private keys or API credential exposures were identified by the scan. Credential validity was neither tested nor assumed.

Both edited historical files remain unstaged. The current working tree therefore fails the zero-credential requirement independently of Git history.

## 2. Finding-by-finding closure

All summary references below refer to [phase2c_l0_controls_summary.md](workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/phase2c_l0_controls_summary.md).

### P1 — Scientific and numerical findings

| ID | Status | Independent verification |
|---|---|---|
| P1-01 | **CLOSED** | 2,170,405 valid training feeder-hours per channel. Rectification accounts for 109.1304% of the net increase. The 121 inferred voltage groups and combined grouping, rotation and covariance qualification for +5.20% are correct. |
| P1-02 | **CLOSED** | Physical dominance 6/7, joint dominance 4/7, hydrology joint dominance 0/3. LamaH standardized changes +8.79%/+7.50%. Per-set replacement 64.66%/70.18%/67.46%. |
| P1-03 | **CLOSED** | USGS has 617 vertices, 609 directed edges, a DAG structure and at least eight weakly connected components. Static directed-operator framing is correct. |
| P1-04 | **CLOSED** | Raw flags 12,890/4,176, retained flags 9,552/3,572 and 9,102 finite training observations removed are correctly distinguished. |
| P1-05 | **CLOSED** | USGS pooled FF counts 4–7, all five Option B counts zero. All four excess-sensor counterexamples reproduce. FeederBW S maximum adaptive/fixed regret equals 0.023923/0.052093. |
| P1-06 | **CLOSED** | Three failed jobs independently confirmed with `BrokenProcessPool`, exit 1 and `failure_category=UNKNOWN`. Workspace precheck, memory conversions and cumulative RSS comparison are correct. |
| P1-07 | **CLOSED** | Spatial-only model retains learned token transformation and additive graph bias. Softmax range 5.0826–6.5241. Both topology penalty comparisons reproduce. Four-domain totals and CUDA runtimes remain explicitly unmeasured. |

### P2 — Reporting and schema findings

| ID | Status | Independent verification |
|---|---|---|
| P2-01 | **CLOSED** | 230/305 explicit `false`, 75 inventory-only, zero `true`. |
| P2-02 | **CLOSED** | Both CPU JSONs contain `{"180":null,"540":null}`. All four projection values are null. |
| P2-03 | **CLOSED** | `+0.0453473931` correctly displayed as `+0.0453`. |
| P2-04 | **CLOSED** | `22.3448275862` correctly displayed as `22.34`. |
| P2-05 | **CLOSED** | `0.0654584532756` correctly displayed as `0.065`. |
| P2-06 | **CLOSED** | QC-clean `MI_indep_std` values 82.6617 and 7.8438 restored. |
| P2-07 | **CLOSED** | Six non-ablation CV candidates verified across all seven panels. Untuned heuristics correctly distinguished. |
| P2-08 | **CLOSED** | All 112 adaptive records use 36 queries. All 14 fixed-layout records use 12. |

P2-02 is closed against the revised reporting requirement. The original literal parent-null requirement remains unsatisfied in both CPU JSONs.

## 3. Numerical ledger and receipt integrity

### Numerical tables

| Section | Original entries | Added entries | Discrepancies |
|---|---:|---:|---:|
| 1. Representation | 91 | 0 | 0 |
| 2. Continuous objective | 231 | 0 | 0 |
| 3. Matched rewiring | 79 | 0 | 0 |
| 4. Directed operators | 67 | 0 | 0 |
| 5. Placement and QC | 82 | 2 | 0 |
| 6. Decision calibration | 132 | 0 | 0 |
| 7. Measured L2 benchmarks | 52 | 0 | 0 |
| 8. D4 canaries | 112 | 2 | 0 |
| **Total** | **846** | **4** | **0** |

**850/850 current comparable numerical entries agree at displayed precision.**

The independent calculations included all 630 alpha-sweep records, placement-order intersections, achieved-width integration, 432 directed RMSE reconstructions and all 36 D4 seed-level RMSE calculations.

### SHA-256 receipts

| Verification | USGS | LamaH | FeederBW | Total |
|---|---:|---:|---:|---:|
| Stage A | 7/7 | 7/7 | 7/7 | 21/21 |
| Stage B | 2/2 | 2/2 | 2/2 | 6/6 |
| Receipt sidecars | 1/1 | 1/1 | 1/1 | 3/3 |
| Restart changed scientific fields | 0 | 0 | 0 | 0 |

**30/30 passed. Zero digest regressions.** All 47 result JSONs parsed successfully. All seven panel identities and metadata digest references agreed.

## 4. Additional findings and limitations

These observations are separate from the requested numerical corrections.

- **Summary lines 18 and 34.** The dimensionality decomposition is reproducible. The claimed solar-driven causal mechanism remains unisolated.
- **Line 152.** “Full robustness to QC flags” exceeds the evidence. Matched `P2_phys` changes by −0.43%, while `P2_std` and `MI` change by −6.30% and −5.96%, respectively.
- **Line 181.** Zero USGS layout regret applies to adaptive policies. Fixed `MI` records 31.8122. FeederBW P coverage of 17/21 versus 15/21 is predictor-specific.
- **Line 189.** Unescaped vertical bars in the eigenvalue-error column heading prevent the Section 7 table from rendering in the tested Markdown parser. Its numerical contents are correct.
- **Lines 199 and 222.** The benchmark does not establish 10,500 nodes as a necessary architectural threshold or prove the specific explanation for hard-mask degradation.

The three failed benchmark runs included 17,000 nodes. Their local scheduler records do not identify the active numerical stage, exact failing size or termination cause. Remote states and raw arrays were outside this local re-audit.

## 5. Final disposition

| Severity | Closed | Open |
|---|---:|---:|
| P0 | 0 | **1** |
| P1 | 7 | 0 |
| P2 | 8 | 0 |
| **Total** | **15** | **1** |

**Required Fix Cycle 2:** Remove the remaining EPA key at line 4107 and the residual PeMS password suffix at line 216, then repeat the repository-wide credential scan. No scientific experiment rerun is warranted by the numerical or receipt findings.

AUDIT_VERDICT: FAIL_P0_FOUND