01_handoff(9).md文档05_plan_fidelity_and_integrity_audit(20261222-083502).md文档round2_summary.md文档

Round 2 (batch_002_mechanism_and_engineering_hardening) is complete and pushed to https://github.com/zhengliang311/sensing-compressibility.git (branch main, commit a71ed3b3d315339876013468fc578fd5795b7b35). Following our reuse-first thread continuity, please review the three attached delta documents (01_handoff.md, 05_plan_fidelity_and_integrity_audit.md, round2_summary.md) and inspect sensingcompress/v2/ and scripts/v2/ as needed. Answer all 4 Phase 2 release questions in 01_handoff.md concisely and rigorously in English, list any remaining P0/P1/P2 findings, and end with an explicit verdict tag (milestone_passed / targeted_round3_recommended / fix_required).

# Round 2 — Independent Tier-W Release Review

**Decision: Approve Phase 2 qualification. Maintain the hold on unrestricted scale-out and final confirmation.**

I reviewed all three attachments against [commit a71ed3b3d315339876013468fc578fd5795b7b35](https://github.com/zhengliang311/sensing-compressibility/commit/a71ed3b3d315339876013468fc578fd5795b7b35), inspected the revised implementation and independently checked the exported results.

| Independent verification | Result |
| --- | --- |
| CSV–JSON reconciliation | 28/28 files |
| Rows and fields matched | 6,581 / 101,695 |
| Threshold decisions recomputed | 720/720 |
| Layout decisions verified | 360/360 |
| Independently executable tests | 66/66 passed |

The remaining 17 tests require private datasets. I could verify the 168-entry receipt inventory but could not independently reproduce every underlying artifact digest.

## Q1. Phase 2 release — GO

Round 2 satisfies its development milestone. **Another standalone local refinement round is unnecessary.**

The input-support guardrail, cutoff-derived EPA cohort, disconnected-component repair, crossed covariance experiment and restartable execution architecture materially strengthen the project.

The 933 MiB measurement qualifies the synthetic L1 computational kernels. Real observation masks, complete calibration workflows and GPU memory remain to be qualified.

## Q2. Default Phase 2 pipeline — Approve with modifications

| Component | Recommended decision |
| --- | --- |
| Placement | Freeze P2_phys and P2_std as objective-specific primary candidates. Retain MI, legacy QR, random, degree and spatial controls. |
| Known targets | Retain P2_target and MI_target as a separate information regime. |
| Geographic resilience | Retain P5 on applicable networks. Treat tail stabilization as exploratory. |
| Covariance | Implement separate placement and decoder selection through chronological inner CV. Include LW and Cov(0.50). |
| Precision normalization | Prefer raw precision as a candidate. Retain normalized precision as an ablation. |
| Q3 forecasting | Use mismatched risk as the primary decision candidate, with raw and calibrated variants, LW, mask-aware risk, replay and scale controls. |
| Input support | Mandate the proposed guardrail and capacity capping universally. Treat two observations as a numerical minimum, alongside domain-specific reliability requirements. |

### Three important qualifications

**First, the placement advantage is sensitive to aggregation.** I independently recovered 12/15 physical P2 wins against MI and 14/15 standardized P2 wins against MI across individual rotations. Pooling observed cells across rotations before integration reverses M25's physical ranking.

| M25 aggregation | P2_phys | MI |
| --- | --- | --- |
| Equal-weight rotation means | **31.404** | 31.897 |
| Pooled observed-cell RMSE | 35.225 | **35.049** |

Preserve the registered primary metric and report the pooled sensitivity.

**Second, the precision result is narrower than claimed.** The 17/18 finding concerns fixed-layout decoder comparisons. Mean normalization-induced RMSE deterioration falls from 0.1403 in 2020 to 0.0015 in 2022. The [current covariance tuner](https://github.com/zhengliang311/sensing-compressibility/blob/a71ed3b3d315339876013468fc578fd5795b7b35/sensingcompress/v2/placement.py#L74-L115) still uses shared covariance selection and stops at weight 0.40. Separate selection remains a Phase 2 implementation task.

**Third, Q3 reveals a genuine accuracy–decision tradeoff.**

| Mismatched-risk predictor | Raw | Calibrated |
| --- | --- | --- |
| False feasibility | 15/51 | **4/42** |
| Mean integrated absolute normalized error | **0.0397** | 0.1186 |

Calibration worsens curve RMSE on **11/15 panel–layout combinations**. Mismatch and LW also fail exactly the same four calibrated decisions. All three additional successful mismatch declarations occur at one observed-only PeMS threshold.

Accordingly, separate point forecasting from risk-sensitive budget selection. Historical replay is a conservative comparator with two observed violations, without a statistical safety guarantee.

## Q3. GPU D4 — Yes, approve the curated suite

Run M25, PeMS, EPA, UKPN and LamaH-CE with three matched seeds, sparse/intermediate/dense budgets and identical sentinel rotations.

The dense M25 result warrants investigation, although its attribution needs refinement.

| Decoder at $b=368$ | Physical RMSE | Standardized RMSE |
| --- | --- | --- |
| D1 | 53.318 | **0.2016** |
| Instantaneous ridge | 51.701 | 0.2075 |
| D4 graph-free | 49.347 | 0.2387 |
| D4 full | **49.091** | 0.2364 |

D4 improves physical RMSE by **5.05% against the strongest linear comparator**, but only **0.52% against graph-free D4**.

The [implemented architecture](https://github.com/zhengliang311/sensing-compressibility/blob/a71ed3b3d315339876013468fc578fd5795b7b35/sensingcompress/v2/transformer_d4.py#L37-L82) allows learned spatial logits to absorb the graph bias. Add a no-history spatial-attention control to isolate temporal gains. The smoke run used 128 timestamps and 36 optimizer updates.

## Q4. First Phase 2 canary — Confirmed

| Stage | Release ruling |
| --- | --- |
| **2A** | Proceed immediately with real PeMS L1 and cutoff-only M25. Measure complete runtime, peak memory, support, missing-pattern burden and restart consistency. |
| **2B** | Qualify UKPN and NGED separately, followed by USGS and LamaH-CE. Verify signed measurements, directed routing and observation provenance. |
| **2C** | Release the eight-family expansion and curated GPU suite after representative canaries pass. |
| **2D** | Freeze Level 2 functions and Level 1 procedures before GHCNh acquisition. Preserve all locked future windows. |

## Remaining findings

| Severity | Finding | Required action |
| --- | --- | --- |
| **P0** | No active blocker for Phase 2A development | Maintain confirmation restrictions. |
| **P1-1** | I reproduced a legacy QR singularity when candidate exclusion removes a basis mode. | Add numerical rank detection and deterministic fallback before mandatory sparse-network comparisons. |
| **P1-2** | Forecast receipts do not bind the complete split manifest, code configuration or independently hashed Stage B scores. | Extend receipt verification before confirmation. |
| **P1-3** | Unsupported sites contribute 99.69% of observed-only PeMS standardized validation energy. | Add a training-supported representation sensitivity while preserving physical targets. |
| **P1-4** | Calibration and placement conclusions depend on evaluation objectives. | Freeze aggregation, decision costs and crossed selection before broad execution. |
| **P2** | EPA source vintage, single random layout, overlapping geographic footprints and limited D4 attribution | Correct wording and expand controls during Phase 2. |

**Final assessment:** The project has earned progression to real-data qualification. Its strongest emerging scientific contribution is the separation of representation quality, reconstruction risk and operational decision reliability. Phase 2 should test how reliably that separation transfers across infrastructure systems.

**VERDICT: milestone_passed**
