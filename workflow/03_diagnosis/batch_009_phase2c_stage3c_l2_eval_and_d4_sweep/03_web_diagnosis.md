05_plan_fidelity_and_integrity_audit(20261228-010253).md文档02_codex_audit(2).md文档round9_stage3c_receipts.zip文件

[Repository Context: Repo: [https://github.com/zhengliang311/sensing-compressibility](https://github.com/zhengliang311/sensing-compressibility) | branch: main | commit: 8ff5934860e456bdaac64e36d67ac160230205fb | verified: https://github.com/zhengliang311/sensing-compressibility/commit/8ff5934860e456bdaac64e36d67ac160230205fb]

Round 9 Delta Review — Phase 2C Stage 3C Single-Shot Fresh L2 Outcomes, 756-Fit Option A CUDA D4 Sweep, Codex Tier-L Audit Closures & Phase 2D Pre-Registration Proposal.

Please reply strictly in English.

Repository: https://github.com/zhengliang311/sensing-compressibility.git (branch: main, pushed HEAD: 8ff5934860e456bdaac64e36d67ac160230205fb; frozen Stage 3B scientific code unchanged since accepted Round 8 commit 745e96da — 0 bytes modified across sensingcompress/ and all frozen Stage 3B scripts).

Attached:
1. 05_plan_fidelity_and_integrity_audit.md — complete Round 9 Plan-Fidelity & Stage 3C Outcome Dossier (Path I strata/LOPO, Path II Power & Hydrology stress tests, Q3 L2 full denominators, Stage 3C-2 756-fit CUDA D4 synthesis, and tiered Phase 2D pre-registration proposal).
2. 02_codex_audit.md — independent read-only Tier-L forensic audit by Codex gpt-6.3-astra @ ultra (AUDIT_VERDICT: PASS_NO_P0, OPEN_P0_COUNT: 0). Note that BOTH provenance P1 items Codex flagged (P1-01 legacy v1 EEA 669-station intersection & P1-02 per-fit D4 design-hash/canary-repeat provenance) plus P2-01 (explicit log-loss vs Brier slice-win labels) have ALREADY been resolved via metadata-only receipts BEFORE this submission, with zero edits to any frozen prediction, outcome, score, or denominator.
3. round9_stage3c_receipts.zip — all 20 compact receipts (host rehash, both single-shot scored reports with verified SHA-256 digests 25359df3... and ac28022c..., all 6 generation-time custody receipts, Path I/II analysis, Q3 L2 & TAMU audit, USGS CONUS fixed-sentinel service-divergence decomposition, v2 + legacy-v1 historical exposure reconciliations, and full 756-fit Option A D4 per-fit design-hash provenance proving 84 exact canary repeats with 0.0 max RMSE diff).

Key Headline Results Under Review:
- Stage 3C-1 Primary 5-L2 Single-Shot Zero-Refit Suite (freeze 80baa188..., 180/180 scored = 98 right-censored + 82 positive hits, 0 zero-hits): Registered primary `path_a` achieves 0.7630 proper log loss (std 0.6175, phys 0.9085; hit/no-hit 0.2497, cond. budget 1.1573, Brier 0.0864, hit MAE 0.8376) vs best null `null_const_frac` 1.9344 (-60.6%), `null_size_only_common_size_prior` 2.1850 (-65.1%), and `null_size_only_hazard_matched_reg` 2.4769 (-69.2%), winning 12/12 slices on BOTH proper log loss and Brier. Every prespecified Path I stratum (`operational_3_real` 0.9043 vs 1.6513; `descriptive_2_synthetic_10k` 0.5511 vs 2.3589) and ALL 5 Leave-One-Parent-Out drops win 12/12 on both metrics. On the true zero-v1/v2 real continental panel `usgs_conus_L2_q` alone (36 targets), `path_a` (1.0373, Brier 0.2261) and `CSP` (0.9006, Brier 0.1789) beat all 6 nulls (best null 1.2394 / 0.3095). Separate retrospective companion `epa_us_L2` (82955a21..., 36/36 scored, omitting all `epa` training parents) wins 12/12 (`path_a` 0.2210 vs best null 1.3152).
- Path II Stress Tests & Q3 L2: (a) 10k Power opposite poles confirmed (`tamu` 0/36 hits vs `simbench` 36/36 hits at b=5,2,2 / 2,2,2 / 1,1,1; TAMU std 0.25->0.50 tail dip explained arithmetically via independent slice-wise AFT slope/sigma shift); (b) USGS CONUS service-definition divergence confirmed ex-ante and decomposed on identical sentinels (`0.00-2.22e-16` match): top 5% training-SD mainstem gauges carry 91.7%-96.7% of physical SSE gain (large drainage area Q4 = 98.3%-98.9%), while low-SD Q1 and singleton catchments remain incompressible in equal-site standardized RMSE (median 0.491-0.640); (c) Q3 L2 `option_b_regime_envelope` (`mask_averaged_mismatched_risk`) achieves 0/87 (0.0%) false-feasible and 9/96 (9.38%) false abstention, strictly dominating `option_a_partial_pool` (0/81 FF, 15/96 FA), recency controls `latest_three_max`/`all_six_max` (0/83 FF, 13/96 FA), and `pooled_legacy` (5/94 FF, 5.32%).
- Stage 3C-2 Option A CUDA D4 Sweep (756 fits = 672 novel + 84 exact canary repeats with 0.0 diff): `D4_signed_readout` beats best linear baseline on 5/12 natural-RMSE contrasts (3/3 LamaH-CE hydrology, -13.7% at 10%; 2/3 PeMS traffic; unselected `D4_full` wins only 1/12), while causal linear graph ridge `D3` wins 6/6 on EPA air quality and FeederBW real LV power.

Please provide:
1. Independent verification & acceptance verdict for Stage 3C-1 and Stage 3C-2 (`VERDICT`, `P0_COUNT`, `P1_COUNT`, `STAGE3C_ACCEPTED: YES|NO`), verifying our cryptographic custody chain, numerical contrasts, and Codex P1-01/P1-02/P2-01 closures.
2. Explicit authorization & pre-registration review for **Phase 2D Strictly Sealed Blind Confirmation** (`PHASE2D_GO: YES|CONDITIONAL|HOLD`):
   - Tier 1 (`E1: NOAA GHCNh`, 2018-2021 -> 2022-2024, co-located SLP/temperature vs wind speed): Recommend **Australia** vs **East Asia**, and specify exact Level-2-before-data pre-registration gates (G1-G4) and any failure/audit guards required before acquiring a single byte.
   - Tier 2 & Tier 3 locked future windows (after our full 6-domain legacy v1 audit): Confirm our strict separation between truly zero-v1/v2 windows (`USGS HUC-05/Mississippi/CONUS 2023-2024`, `Hub'Eau 2023-2024`, `LamaH-CE 2016-2017` without `degimpact`, `EPA 2023`, `WebTRIS >= 2024-04-01`, `PeMS >= 2026-05-04`) vs `V2_SEALED_WITH_LEGACY_V1_OVERLAP` robustness-only windows (`EEA 2023-2024`, `EPA 2024`, `TAMU/SimBench Q4 2016`) and `DEV_ONLY` (`FeederBW`).
3. Strategic guidance on 2-3 high-impact framing/caveat points as we bridge from Phase 2D into Phase 4 *Nature Communications* manuscript drafting.

VERDICT: milestone_passed
P0_COUNT: 0
P1_COUNT: 0
STAGE3C_ACCEPTED: YES
PHASE2D_GO: CONDITIONAL
PHASE2D_DATA_ACCESS: SEALED

# Round 9 Tier-W Delta Review

**I accept both Stage 3C-1 and Stage 3C-2, including the Tier-L provenance corrections.** Preserve all existing predictions, outcomes, scores and denominators. No refitting, refreezing or experimental rerun is warranted.

The P0/P1 counts apply to the completed Stage 3C milestone. Phase 2D requires two prospective prerequisites before data acquisition, detailed below.

### Review deliverables

- Round9_TierW_Review.md — Full referee report and proposed executable confirmation protocol.
- Round9_TierW_Checks.py — Independent, reproducible receipt and numerical verification.
- Round9_L2_Contrasts.png — Parent-by-slice forecast performance diagnostic.

## 1. Independent verification

I inspected the [pinned revision](https://github.com/zhengliang311/sensing-compressibility/commit/8ff5934860e456bdaac64e36d67ac160230205fb), compared the six intervening commits against Round 8, and independently reconstructed the principal numerical claims.

| Verification | Independent result |
| --- | --- |
| Frozen scientific files modified | **0** |
| Attached documents matching GitHub | 2/2 |
| Compact receipts reconciled | 20/20 |
| Targeted custody and freeze tests | 47/47 passed |
| Generation-to-completion custody links | 6/6 |
| Scored-report SHA-256 matches | 2/2 |
| Primary arithmetic contrasts | 1,728/1,728 |
| Retrospective non-null contrasts | 1,152/1,152 |
| Path I displayed metric fields | 1,120/1,120 |
| Q3 aggregate fields | 510/510 |
| D4 distinct design records | 756/756 |
| Historical CUDA canary matches | 84/84 |

Seventeen ZIP receipts were byte-identical to GitHub. Three supplementary files differed exclusively through CRLF/LF conversion. Both scored reports matched their original byte-level commitments exactly.

纯文本

`PRIMARY_SCORE_SHA256
25359df305f7d9e037825c30211d88173c87d947f1bdf2afa1b2472c21789a12

RETROSPECTIVE_SCORE_SHA256
ac28022c9e5a82282781f0d6e38174d4be13d88ced412d28d4f3c8114a0c654d`

The pre-access commitment precedes the first recorded evaluation by 450.993 seconds. The [single-shot wrapper](https://github.com/zhengliang311/sensing-compressibility/blob/8ff5934860e456bdaac64e36d67ac160230205fb/scripts/v2/run_stage3c_single_shot.py) implements the required exclusive creation, attempt retention, digest verification and separate suite scoring.

I independently verified the published custody chain. Remote-only payload bytes, complete scheduler histories and raw residual arrays remain outside the compact archive. I did not independently rerun the reported 626-test suite or any scientific experiment.

### Tier-L closure ruling

| Finding | Decision |
| --- | --- |
| P1-01 — Legacy EEA exposure | **CLOSED.** The 182/219 overlap reconciliation supports the revised designation. All 30 supplied example IDs occur in the historical 669-station registry. |
| P1-02 — D4 repeat provenance | **CLOSED.** Independently matched 84 configurations to the original Round 7 CUDA records, including retained-prefix and sentinel hashes, stopping epochs and exact recorded RMSE. |
| P2-01 — Slice-win labeling | **CLOSED in reporting.** Preserve the original JSON and add a machine-readable reporting sidecar superseding strict_zero_v1_2_real and identifying log-loss, Brier and joint wins separately. |

The EEA historical correction was made after scoring. Preserve that chronology explicitly. USGS is the sole operational L2 panel with documented zero earlier held-label exposure across both versions.

## 2. Scientific assessment

### 2.1 The scaling result survives independent scrutiny

| Population | Hits / total | Path A log loss | Best null | LL / Brier / joint wins |
| --- | --- | --- | --- | --- |
| Primary five | 82/180 | **0.7630** | 1.9344 | 12 / 12 / 12 |
| Operational three | 46/108 | **0.9043** | 1.6513 | 12 / 12 / 12 |
| Synthetic two | 36/72 | **0.5511** | 2.3589 | 12 / 12 / 12 |
| USGS alone | 10/36 | **1.0373** | 1.2394 | 8 / 6 / 6 |
| Retrospective EPA | 0/36 | **0.2210** | 1.3152 | 12 / 12 / 12 |

All five parent-deletion comparisons retain 12/12 joint wins. The registered Path A result represents a substantial improvement over constant-fraction and matched-regularization size-only prediction.

**Keep Path A primary**, despite CSP's lower observed loss of 0.7073.

The following reconstruction exposes where the aggregate advantage originates.

### 2.2 Four remaining P2 scientific corrections

**P2-01 — Avoid overstating independent replication.**

Four of five primary parents have constant hit status across their entire 36-record evaluation. USGS is the only mixed-hit parent. Its contribution to the overall Path A log-loss advantage over constant fraction is approximately 3.45%.

USGS also reveals an important service-specific reversal.

| USGS service | Path A | Constant fraction |
| --- | --- | --- |
| Physical | 1.3196 | **1.3140** |
| Standardized | **0.7550** | 1.1649 |

The four USGS log-loss defeats span multiple placements and tolerances. The largest defeat is standardized P2_std at ε = 0.50, where predicted achievability was 0.9422 despite zero observed hits.

The manuscript should retain this counterexample.

A further accounting correction concerns conditional log loss. The additive decomposition is

$$
0.763021
=
0.249697+\frac{82}{180}\times1.126809.
$$

The reported 1.157316 is the separately averaged parent-macro conditional loss. Both quantities are valid under their respective weighting conventions.

**P2-02 — Make service-definition dependence the central mechanism.**

The USGS result is scientifically stronger when stated precisely.

At 350 installations, the highest-SD 5% of gauges contribute 91.67–96.74% of physical SSE improvement. They already represent 89.33–95.91% of baseline SSE. Thus much of the concentration follows directly from physical-loss weighting.

The more revealing result is that 84.6–97.4% of these high-SD gauges meet site-standardized RMSE ≤0.50, compared with 32.6–38.1% of low-SD Q1 gauges.

Two corrections matter:

- The largest drainage-area quartile contributes **98.33–99.20%** of physical SSE gain at 350 installations.
- The decomposition records layer weights [0,0,1,0,0]. The [representation implementation](https://github.com/zhengliang311/sensing-compressibility/blob/8ff5934860e456bdaac64e36d67ac160230205fb/sensingcompress/v2/representation.py) identifies this as screened nonlinear MI, with physical neighbors included during screening.

The evidence establishes **service-dependent reconstructability under the tested architecture**. It cannot independently establish causal river-topology effects or intrinsic headwater incompressibility.

The TAMU–SimBench opposite-pole prediction is confirmed. The original 485.93× conditional budget ratio remains unmeasured because TAMU was censored throughout.

**P2-03 — Qualify Q3 dominance.**

Option B deserves continued registered-reference status.

| Policy | Successful declarations | False feasible | False abstain |
| --- | --- | --- | --- |
| Option B | 87 | **0/87** | 9/96 |
| Option A | 81 | 0/81 | 15/96 |
| Recency controls | 83 | 0/83 | 13/96 |
| Pooled legacy | 89 | 5/94 | **6/96** |

However, all six additional successes over Option A originate from USGS. The USGS receipt reports only 1/8 boundary declarations, a horizon mismatch and up to five false-feasible calls under deletion of one calibration block.

Accordingly, retain the coverage advantage over A and recency controls. Describe the comparison against legacy as a risk–coverage tradeoff. Zero observed errors do not establish a transferable 5% risk guarantee.

**P2-04 — Correct D4 mechanism attribution.**

I confirm the 5/12 signed-readout wins, 1/12 full-model wins and D3's six victories on EPA and FeederBW.

Excluding the 84 repeated canary fits, signed readout improves over full D4 in:

- **17/21** LamaH paired configurations;
- **27/27** PeMS paired configurations.

The [signed architecture](https://github.com/zhengliang311/sensing-compressibility/blob/8ff5934860e456bdaac64e36d67ac160230205fb/sensingcompress/v2/transformer_d4.py) adds a centered affine component to graph-biased softmax. It retains the original bias and configured output clipping. Correct the current explanation that it removes clamping and bias.

Archive the auxiliary FeederBW weather-graph digest and rotation-level aligned baseline scores during the next metadata export.

## 3. Phase 2D authorization

### 3.1 Choose Australia

**My recommendation is Australia, including mainland Australia and Tasmania under a fixed geographic boundary.**

It offers a coherent coastal–interior comparison with fewer jurisdictional harmonization challenges. Preserve East Asia as an independent future extension. Do not switch geography after observing Australian station availability.

NOAA describes GHCNh as a multisource harmonized archive with integrated and source-specific quality information. Australia therefore still requires explicit source, measurement and QC harmonization. [ncei.noaa.gov](https://www.ncei.noaa.gov/products/global-historical-climatology-network-hourly?utm_source=chatgpt.com)

### 3.2 Mandatory prerequisite A — Correct the exposure registry

I identified two material amendments to the proposed future-window classification.

The [legacy 18-scale registry](https://github.com/zhengliang311/sensing-compressibility/blob/8ff5934860e456bdaac64e36d67ac160230205fb/configs/submission_systems_18scale_20260828.csv) and [historical split implementation](https://github.com/zhengliang311/sensing-compressibility/blob/8ff5934860e456bdaac64e36d67ac160230205fb/scripts/revision/stage2_graph_regularized_reconstruction.py) establish broader historical coverage than the Round 9 legacy summary recognizes.

| Window | Tier-W ruling |
| --- | --- |
| USGS HUC-05/Mississippi/CONUS 2023–24 | **Eligible candidates**, subject to final overlap audit. Treat as one nested parent. |
| Hub’Eau 2023–24 | **Eligible candidate**, subject to cutoff and registry verification. |
| LamaH-CE 2016–17 | **Conditional**, exclude degimpact throughout prospective processing. |
| WebTRIS ≥ 2024-04-01 | **Eligible candidate**, freeze a finite end date and verify subsequent historical use. |
| PeMS 2026-05-04..10 | **Exclude from strict confirmation.** This overlaps legacy week-four testing. |
| PeMS ≥ 2026-05-11 | **Earliest eligible candidate**, pending availability and historical reconciliation. |
| EPA 2023 | **HOLD strict designation.** Historical multiyear exposure requires additional reconciliation. |
| EPA 2024, EEA 2023–24, TAMU/SimBench Q4 2016 | **Robustness only.** |
| FeederBW | **Permanently DEV_ONLY.** |

EPA deserves particular attention. The historical registry includes three EPA hourly panels spanning 2018–2024, and the historical split function assigns 2023 to validation. The [Round 2 audit](https://github.com/zhengliang311/sensing-compressibility/blob/8ff5934860e456bdaac64e36d67ac160230205fb/workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/02_codex_audit.md) also documents full-period eligibility screening of the 689-site historical cohort.

These records invalidate unconditional zero-history language. Actual historical execution and the role of the affected observations require reconciliation.

Create a separate Phase 2D date-specific positive registry. The current [exposure ledger](https://github.com/zhengliang311/sensing-compressibility/blob/8ff5934860e456bdaac64e36d67ac160230205fb/sensingcompress/v2/exposure_ledger.py) still combines EPA 2023 and 2024 as eligible.

### 3.3 Mandatory prerequisite B — Freeze the executable E1 protocol

Preserve the original two-level distinction.

**Level 2, before acquisition**

- Commit product version, geography, timestamp convention, QC flags, duplicate and relocation rules, units, wind calm-code treatment and deterministic failure procedure.
- Use identical training-selected stations for SLP, temperature and wind.
- My proposed minimum is 300 common stations with ≥80% joint training coverage and ≥70% in each training year. Insufficient support produces a declared infeasibility outcome.
- Freeze quantitative design-only predictions, intervals, directional hypotheses, comparator hierarchy and scoring code.
- Implement a prediction-only adapter using the serialized Stage 3B model coefficients. Require reproduction of all 180 frozen targets across all ten models within $10^{-10}$ absolute numerical tolerance before E1 acquisition.

Crucially, predictions using measured E1 $d_{\mathrm{eff}}$, variance concentration or missingness belong to Level 1 train-informed transfer. A pure Level 2 size-only model necessarily produces identical forecasts for co-located variables at identical design sizes.

**Level 1, after training access**

Allow only prespecified local fitting on 2018–2021. Commit all station identities, shared sentinel rotations, sensor orders, descriptor-conditioned forecasts, absolute thresholds and mask-generation rules before opening 2022–2024.

Use common target masks for paired retrospective evaluation, native masks for operational evaluation, and training-deseasonalized anomalies as a robustness analysis.

### 3.4 Proposed exact G1–G4 gates

The following are **new prospective threshold recommendations**. Adopt or justify amendments before acquisition.

| Gate | Proposed passing criterion |
| --- | --- |
| **G1 — Representation** | At matched $K=\lceil0.10N_{\rm supported}\rceil$, achieve ≥2 percentage points mean future retention improvement over the training-selected strongest single layer, positive in ≥2 variables. Include PCA and constrained rewiring references. |
| **G2 — Placement** | With fixed D1 and matched targets, achieve ≥5% lower normalized curve loss than the strongest eligible comparator, including MI and LW-only P2, on each service. Improve ≥2 variables per service, with no variable deteriorating by >5%. |
| **G3 — Decision sufficiency** | FF/declarations ≤5%, FA/achievable ≤20%, ≥20 declarations and ≥20 achievable cases per variable, ≥25% boundary coverage where applicable. Require ≥2 percentage points incremental successful-service coverage over calibrated LW and historical D1 replay at matched risk. |
| **G4 — Resilience** | Positive training-selected redundancy at 20% installation capacity. Normalized normal-service penalty ≤0.01 and absolute normalized outage-RMSE improvement ≥0.02 over P2 under the fixed random, leverage and geographic outage mixture. |

For G3, I recommend six disjoint 30-day training calibration blocks and fixed, non-updating 30-day evaluation blocks. Retain the three-year aggregate as a distribution-shift stress test. Report delete-one-calibration-block sensitivity separately.

For G4, freeze the 10/20/30% severities, seven-day persistent outage windows, common scenario seeds and geographic footprints independently of sensor placement.

The primary external scaling endpoint should remain Path A first-hit log loss against constant fraction and matched-ridge size-only, with Brier as a required safeguard. Preserve the censoring mass and the separate zero-action outcome.

A failed gate narrows its corresponding scientific claim. It must never trigger model replacement or geographic reselection.

## 4. Three priorities for *Nature Communications*

### 1. Lead with service-dependent compressibility

The strongest manuscript figure is the paired USGS experiment showing how identical gauges, installations and observations yield different physical and standardized service outcomes.

Show baseline variance concentration, realized error reduction and per-gauge service distributions together. This elevates the paper beyond a sensor-placement benchmark.

### 2. Make prospective prediction the methodological contribution

Present the adverse L1 rehearsal, successful frozen L2 extrapolation and eventual independent E1 result in chronological order.

Five parent networks, correlated rotations and two synthetic extremes require careful inferential language. A successful Australian experiment would provide independent geographic and domain transfer evidence. Extrapolation beyond the training range of network size remains a separate claim.

### 3. Establish the limits of nonlinear decoding

The signed-readout result is valuable precisely because D3 remains competitive or superior in important regimes. Present D3, D4_full and D4_signed_readout as fixed comparators, with the best-of-seven envelope separately identified.

Avoid universal nonlinear-superiority claims.

## 5. Final release decision

| Milestone | Decision |
| --- | --- |
| Stage 3C-1 primary L2 | **ACCEPTED** |
| Stage 3C-1 retrospective EPA | **ACCEPTED — retrospective only** |
| Stage 3C-2 Option A D4 | **ACCEPTED** |
| Tier-L P1-01/P1-02/P2-01 | **CLOSED** |
| Phase 2D protocol development | **GO** |
| Phase 2D E1 acquisition | **CONDITIONAL — pending registry correction and executable preregistration** |
| Locked future-window evaluation | **SEALED pending separate release** |
| Phase 4 DEV manuscript preparation | **GO for outline, figures and verified development evidence** |

**Round 9 is a substantive scientific milestone.** The remaining priority is to protect the independence of the prospective confirmation experiment. I recommend preserving the entire Stage 3C record and moving directly into Phase 2D preregistration hardening.

No E1 station inventory, signal history or locked future outcome was accessed during this review.

Round9_TierW_Review.mdRound9_TierW_Checks.pyRound9_L2_Contrasts.png

ChatGPT 可能会出错。请核查重要信息。
