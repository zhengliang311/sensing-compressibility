01_handoff(10).md文档05_plan_fidelity_and_integrity_audit(20261222-101411).md文档phase2a_summary.md文档

[Repository Context: Repo: [https://github.com/zhengliang311/sensing-compressibility](https://github.com/zhengliang311/sensing-compressibility) | branch: main | commit: 7f393d9ced723721506155301c78021702508f23 | verified: https://github.com/zhengliang311/sensing-compressibility/commit/7f393d9ced723721506155301c78021702508f23]

Phase 2A (batch_003_phase2a_real_canaries_and_decoupled_cv) real-data HPC qualification is complete and pushed to https://github.com/zhengliang311/sensing-compressibility.git (branch main, audited code commit 0849d3c8, summaries & Tier-L PASS_NO_P0 audit at HEAD 7f393d9ced72). Reusing our canonical thread continuity from Round 2, please review the 3 attached delta documents (01_handoff.md, 05_plan_fidelity_and_integrity_audit.md, phase2a_summary.md) and inspect sensingcompress/v2/, scripts/v2/*phase2a*.py, and batch_003 results on GitHub as needed. Please answer Q1 (Phase 2B Release Gate), Q2 (Pre-2B Pipeline Polish for signed power & heavy-tailed hydrology), and Q3 (Top 2-3 domain-specific traps to lock down for UKPN/NGED and USGS/LamaH-CE) concisely and rigorously in English, list any P0/P1/P2 findings, and end with an explicit verdict tag (VERDICT: milestone_passed / targeted_round4_recommended / fix_required).

# Phase 2A independent release review

**Decision: GO for Phase 2B acquisition and cutoff-only qualification.** No additional traffic-only round is warranted. Close the P1 findings below before comparative power and hydrology experiments.

I reviewed all three attachments against [HEAD 7f393d9ced72](https://github.com/zhengliang311/sensing-compressibility/commit/7f393d9ced723721506155301c78021702508f23), verified the code remained unchanged from 0849d3c8, and inspected the implementation and exported results.

## Q1. Phase 2B release gate

**PASS for engineering qualification.**

| Independent verification | Result |
| --- | --- |
| Synthetic tests | 78/78 passed |
| Public receipt digest comparisons | 30/30 matched |
| Stage C scientific fields reconstructed | 11,058/11,058 matched |
| Placement orders and budget prefixes | 49/49 and 294/294 passed |
| Sentinel intersections | 0 |
| Reported cold-restart drift | 0 |

The 2,291-site qualification at 1,629.6 MiB peak RSS is convincing. The private HPC checkpoints and splits were unavailable for independent replay. Restart verification covers scoring and aggregation from saved fits.

Two scientific qualifications remain important.

- **Risk forecasting.** Of 30 successful mismatched-risk declarations, 27 already satisfied the threshold at minimum budget. The mask-averaged alternative made identical decisions across all 36 cases. This establishes promising operational behavior, with limited evidence of superiority near feasibility boundaries.
- **Resilience.** On matched M25 rotation 0, P5 achieves lower outage RMSE than P2_phys (32.401 versus 37.002), but slightly greater degradation (+4.470 versus +4.232). Claim superior absolute outage service. A stronger resilience claim remains premature.

Release UKPN and NGED separately, followed by USGS–NHDPlus and LamaH-CE, then the broader European cohorts. Keep locked tests and NOAA GHCNh sealed.

## Q2. Pre-2B pipeline polish

**Retain Fix Cycle 1, with three P1 requirements.** The 5% rule is a useful minimum eligibility screen. It cannot independently establish reliable covariance estimation.

| Priority | Finding and required action |
| --- | --- |
| **P1-01** | Align fold-specific P2_std support and intersect finite masks throughout fitting and scoring. Evaluate placement selection against common sentinel targets alongside the current layout-dependent unretained loss. |
| **P1-02** | Separate numerical standardization fallback from physical target variance. In my synthetic three-site probe, converting MW to kW changed the first P2_phys selection from site 0 to site 1 because a constant site's fallback sd=1 enters physical weighting. Require unit-invariance tests and explicit cold-start treatment. |
| **P1-03** | Control stale carry-forward and temporal concentration. A synthetic station with 99 zeros, one spike and 1,900 subsequent missing observations passes 5% coverage. Its standardized second moment increases from **1.0 to 94.1**. Require temporal spread, gap-age limits, resolution-aware scale floors and missingness sensitivity. |

The third finding is particularly consequential. [Representation](https://github.com/zhengliang311/sensing-compressibility/blob/0849d3c8/sensingcompress/v2/representation.py) masks energy during weight selection, while [covariance fitting](https://github.com/zhengliang311/sensing-compressibility/blob/0849d3c8/sensingcompress/v2/placement.py) still consumes the filled matrix, which may have substantial nonzero means after observed-cell centering.

## Q3. Domain-specific traps to freeze before execution

### UKPN / NGED

1. **Polarity and measurement semantics.** Verify direction per transformer. UKPN explicitly documents inconsistent polarity, while NGED publishes both MW and MVA. Separate signed active-power and apparent-power tasks. Never infer direction from unsigned current. [Eastern Power Networks](https://ukpowernetworks.opendatasoft.com/explore/dataset/ukpn-primary-transformer-power-flow-historic-half-hourly-epn/information/?utm_source=chatgpt.com)
2. **Transformer-bank leakage.** Group parallel transformers and derived substation totals before sentinel assignment. Preserve switching histories and audit against duplicate or algebraically reconstructible targets.
3. **Reporting and calendar semantics.** Distinguish genuine zero, outage, redaction and report-by-exception blanks. Freeze UTC/DST handling, interval boundaries and coverage-weighted hourly aggregation. UKPN explicitly describes exception-based reporting. [Eastern Power Networks](https://ukpowernetworks.opendatasoft.com/explore/dataset/ukpn-primary-transformer-power-flow-historic-half-hourly-epn/information/?utm_source=chatgpt.com)

### USGS / LamaH-CE

1. **Observation provenance.** Normalize USGS discharge units and quality flags. LamaH-CE uses finite −999 missing codes and interpolates gaps up to six hours. Restore original gap masks before splitting, fitting and scoring. [water.usgs.gov](https://water.usgs.gov/osw/sediment/appendixA.html?utm_source=chatgpt.com)
2. **Directed topology and flow regimes.** Validate reach assignments, divergences, cycles and travel-time lags. Stratify regulated and tidal gauges before enforcing nonnegativity. The current engine consumes symmetric physical adjacency, so directed routing requires an explicit additional control. [U.S. Geological Survey](https://www.usgs.gov/ngp-standards-and-specifications/national-hydrography-dataset-nhd-data-dictionary-flowline-value?utm_source=chatgpt.com)
3. **Heavy-tailed evaluation.** Preserve raw m³/s service RMSE alongside equal-gauge standardized error, specific discharge and flood/low-flow performance. Evaluate train-fitted log1p or asinh sensitivities with appropriate back-transformation. Freeze the primary estimand before examining outcomes.

## Remaining findings and disposition

- **P0 — 0.** No blocking integrity defect identified.
- **P1 — 3.** Close the three pipeline findings before comparative execution.
- **P2 — 3.** Strengthen threshold-boundary evaluation, distinguish outage level from degradation, and restore achieved-budget integration as the primary curve summary. My recomputation gives obs100 MI **33.472** versus P2_std **33.501**, with the ranking reversing across rotations. Avoid mixed-unit cross-panel RMSE averages.

The independently tested reproduction script is available here — Phase2A_release_probes.py.

**Strategic judgment:** Phase 2A has earned expansion. The highest-value next experiment is genuine cross-domain transfer under frozen preprocessing and evaluation contracts. Further traffic-only tuning would increase the risk of development-set adaptation.

**VERDICT: milestone_passed**

Phase2A_release_probes.py

ChatGPT 可能会出错。请核查重要信息。
