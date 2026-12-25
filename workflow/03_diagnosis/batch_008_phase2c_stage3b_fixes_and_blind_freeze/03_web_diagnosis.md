01_handoff(20261225-120336).md文档05_plan_fidelity_and_integrity_audit(20261225-120337).md文档14_post_freeze_tierL_audit_report.md文档round8_stage3b_receipts.zip文件

[Repository Context: Repo: [https://github.com/zhengliang311/sensing-compressibility](https://github.com/zhengliang311/sensing-compressibility) | branch: main | commit: 745e96dacd0778739291760e41f2fd0be4f14823 | verified: https://github.com/zhengliang311/sensing-compressibility/commit/745e96dacd0778739291760e41f2fd0be4f14823]

Round 8 Delta Review (reusing canonical Code Hub thread; Rounds 1-7 remain closed and immutable).

Repository: https://github.com/zhengliang311/sensing-compressibility (branch: main, pushed HEAD: 745e96dacd0778739291760e41f2fd0be4f14823; external Stage 3B SHA-256 freeze receipts pushed at 1789e8fb / b74d85f3, followed by 6-line Tier-L P1-01 closure on 745e96da).

Attached:
1. `01_handoff.md` — concise Round 8 delta summary and Stage 3C release request.
2. `05_plan_fidelity_and_integrity_audit.md` — itemized Plan-vs-Implementation fidelity audit (R7-P1-01..R7-P1-05, Stage 3A remote acquisitions, 20/20 L0-L1 mechanistic panels, real-cohort blinded rehearsal, and definitive 6-L2 external SHA-256 freeze with zero L2 val.npz opened).
3. `14_post_freeze_tierL_audit_report.md` — independent read-only Codex gpt-6.3-astra @ ultra post-freeze forensic audit (`PASS_NO_P0`, `OPEN_P0_COUNT=0`; `P1-01` now closed & verified on HEAD `745e96da`; `P1-02` documented as intentional preservation of `subset_by_index` `evr` for connected N=10k grids while bounding full-spectrum `evd` fallback at `DENSE_FALLBACK_MAX_N = 6144`).
4. `round8_stage3b_receipts.zip` — all 14 compact Stage 3A/3B manifest, rehearsal, crosswalk, allowlist, and external SHA-256 freeze receipts.

Please perform a focused Round 8 delta audit and reply in English with:
1. Machine-readable verdict headers at the top: `VERDICT`, `P0_COUNT`, `P1_COUNT`, `STAGE3C_L2_GO`, `OPTION_A_D4_GO`, `PHASE2D_STATUS`.
2. Concrete verification of whether R7-P1-01..R7-P1-05 and Stage 3B external freeze integrity (`freeze_sha256=80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde`, `retro_freeze_sha256=82955a211274c9f91edd2c55171c0c39bc2a136d5006d2e5f4604870b1a434bc`, `val_files_opened=0`) are satisfied for:
   - **Stage 3C-1**: Authorized fresh L2 evaluation (`--allow-l2` + roster/allowlist/freeze digest verification + single-shot zero-refit `run_stage3b_blind_freeze.py score`) strictly on the 6 allowlisted DEV L2 panels (`eea_europe_L2`, `webtris_all_active_L2`, `usgs_conus_L2_q`, `tamu_voltage_N10000`, `simbench_L2`, and separately retrospective `epa_us_L2`).
   - **Stage 3C-2**: Option A 7-variant CUDA `D4` production sweep (`756` fits across 4 L0 anchors `pems_d4_fwy101_L0`, `epa_ca_L0`, `feederbw_4ch_p_mean`, `lamah_ce_L0_q_aspub`, plus `D1`/`D3` & subset-aligned comparison).
3. Any genuine P0/P1 blockers or compromises we should watch out for before running Stage 3C.
4. At least 2 concrete analytical/reporting paths for interpreting Stage 3C L2 outcomes cleanly (especially given the 485x fixed-N prediction spread between `tamu_voltage_N10000` and `simbench_L2`, and the physical-vs-standardized divergence on `usgs_conus_L2_q`) while keeping Phase 2D (`NOAA GHCNh E1` + locked future windows) strictly sealed for its own separate prospective release.

VERDICT: targeted_fixes_recommended
P0_COUNT: 0
P1_COUNT: 2
STAGE3C_L2_GO: NO
OPTION_A_D4_GO: YES
PHASE2D_STATUS: STRICTLY_SEALED

# Round 8 Tier-W Delta Review

**Accept the Stage 3B scientific freeze unchanged.** Two narrowly scoped P1 controls remain before the first Stage 3C-1 validation read. Once both are documented, I recommend proceeding immediately under the existing SHA-256 commitments, without another scientific review or refreeze.

The independent Stage 3C-2 Option A D4 sweep may proceed.

- Round8_TierW_Review.md — Full referee report and release checklist.
- Round8_TierW_Checks.py — Reproducible receipt verification, statistical reconciliation, synthetic probes and optional host-side verification.

## 1. Independent verification

I inspected the pinned [745e96da revision](https://github.com/zhengliang311/sensing-compressibility/commit/745e96dacd0778739291760e41f2fd0be4f14823), including the implementation, regression tests and archived evidence.

| Verification | Independent result |
| --- | --- |
| Attached documents matching GitHub | 3/3 |
| ZIP receipts matching GitHub byte-for-byte | 14/14 |
| Locally available remote-ledger hashes | 4/4 |
| L2 validation commitments matching source manifests | 6/6 |
| Rehearsal model-versus-null arithmetic contrasts | 1,728/1,728 |
| Offline synthetic tests | 585 passed, 18 real-data deselected |
| Primary / retrospective fitted rows per slice | 51/51 and 45/45 |

Both published canonical commitments agree across the available evidence.

纯文本

`freeze_sha256=80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde
retro_freeze_sha256=82955a211274c9f91edd2c55171c0c39bc2a136d5006d2e5f4604870b1a434bc`

I accept val_files_opened=0 as supported by the staging evidence, blind-phase audit hook and implementation. Independent reconstruction of the complete remote access history remains unavailable. The four large payloads also require host-side rehashing.

### R7-P1 closure assessment

| Item | Ruling | Qualification |
| --- | --- | --- |
| R7-P1-01 | PASS | USGS semantic validation and 14,934,532-row cache reconciliation hold. |
| R7-P1-02 | PARTIAL | Correct current crosswalk and allowlist. Historical exposure completeness requires P1-02 below. |
| R7-P1-03 | PASS | Dual-service identity, external commitment and zero-refit scoring logic verified. |
| R7-P1-04 | PASS | Matched regularization and common-prior comparisons implemented. |
| R7-P1-05 | PASS | Short-return defect addressed. Dense-memory qualification remains necessary. |

## 2. Remaining release findings

### P0 — None established

I found no demonstrated L2 contamination, corrupted forecast commitment or invalidating scientific defect.

### P1-01 — Enforce single-shot scoring and outcome provenance

The [freeze and score runner](https://github.com/zhengliang311/sensing-compressibility/blob/745e96dacd0778739291760e41f2fd0be4f14823/scripts/v2/run_stage3b_blind_freeze.py) validates forecast identities and digests. However, the single-shot requirement is currently procedural.

My independent synthetic probe produced the following result under an unchanged forecast commitment.

| Invocation | Positive-grid records scored | Zero-budget hits |
| --- | --- | --- |
| Original mechanistic results | 36 | 0 |
| Repeated scoring with changed error arrays | 0 | 36 |

The second invocation successfully overwrote the first report. This demonstrates a missing outcome-custody control. There is no evidence that such substitution occurred historically.

**Required closure**

1. Verify all eight remote file hashes, four canonical commitments and 24 slice digests against the externally committed ledger.
2. Reserve one immutable execution identifier per suite.
3. Commit mechanistic outcome hashes immediately after generation and verify them before scoring.
4. Enforce write-once score destinations and reject repeated completed attempts.
5. Score the five-panel primary suite and EPA retrospective companion separately.

A scheduler wrapper is sufficient. Preserve the frozen scientific code and predictions.

### P1-02 — Reconcile historical WebTRIS exposure

The [roster builder](https://github.com/zhengliang311/sensing-compressibility/blob/745e96dacd0778739291760e41f2fd0be4f14823/scripts/v2/build_stage3b_roster_and_crosswalk.py) constructs prior use from the 17 selected lower training panels.

The 20-panel diagnostic archive additionally contains webtris_m25_L0_cutoff_w6, with **743 previously evaluated sites**, compared with 728 in the rebuilt M25 cohort. Both cover the same February–March 2024 validation window.

Different coverage thresholds may explain the entire discrepancy. The available receipts cannot establish whether earlier sites intersect the 1,824 frozen WebTRIS sentinels.

**Required closure:** perform a metadata-only historical site/variable/window intersection, including the earlier 735-site and 743-site cohorts. Extend the check to earlier EEA and USGS exposure.

If conflicts remain unresolved, retain the existing frozen predictions and score, while classifying the affected comparison as descriptive in the reporting layer. No sentinel redraw or refitting is permissible.

## 3. Stage 3C-2 Option A D4 — GO

Retain all seven variants and the proposed production configuration.

纯文本

`--mode option-a-d4 --device cuda
--rotations 0,1,2
--budget-fracs 0.10,0.20,0.50
--seeds 3`

Independent one-epoch synthetic CPU dispatch verified:

- **756 D4 fits**
- **72 D1/D3 baseline scores**
- **36 subset-aligned comparison groups**, each containing 23 scores

This establishes dispatch and accounting correctness. CUDA production performance remains to be measured.

Require external input-hash verification for the four L0 anchors because the default no-roster invocation does not enforce those checks. Preserve FeederBW voltage grouping, identical evaluation subsets and the existing stopping policy. Identify up to 84 potentially repeated CUDA canary configurations.

Keep D4_matched_random_mask separately budgeted before making causal claims about topology-constrained attention.

## 4. Scientific interpretation — an important correction

The rehearsal's **9/12 slice victories are genuine**, but the accompanying interpretation overstates the evidence.

My equal-weight recomputation across the 12 slices gives the following results. Lower is better.

| Model | Standardized log loss | Physical log loss | Overall log loss | Brier |
| --- | --- | --- | --- | --- |
| Registered Path A | 5.793 | 8.239 | 7.016 | 0.335 |
| Common-prior Path A | **0.998** | 4.077 | 2.5375 | **0.177** |
| Common-prior size only | 2.743 | 2.960 | 2.8515 | 0.330 |
| Constant fraction | 2.315 | **2.470** | **2.3922** | 0.243 |

Three implications follow.

- The common-prior structural model demonstrates promising standardized-service prediction.
- Its overall log loss remains worse than constant fraction despite winning nine slices.
- The statement attributing 100% of the loose physical failures to TAMU should be withdrawn. Hub’Eau contributes positive log-loss penalties of **+1.263, +1.891 and +1.011** against constant fraction across the three placements.

Preserve the registered model hierarchy. The rehearsal supports further prospective evaluation, without establishing universal structural superiority.

## 5. Recommended Stage 3C analytical paths

### Path A — Parent-stratified predictive validation

Preserve the complete frozen suite and publish three separate evidence strata.

| Stratum | Panels | Frozen target records per model |
| --- | --- | --- |
| Operational, subject to historical exposure clearance | EEA, WebTRIS, USGS | 108 |
| Descriptive synthetic | TAMU, SimBench | 72 |
| Retrospective | EPA | 36 |

Report zero-budget hits, positive-grid hits, right-censored outcomes and unestimable services separately.

Decompose predictive performance into achievability Brier score, hit/no-hit log loss and conditional first-hit budget loss. Include paired parent-level contrasts and leave-one-parent influence.

The 216 target records are dependent repeated designs. They cannot support an effective sample size of 216 independent infrastructure systems.

### Path B — Paired mechanistic falsification

**Power grids.** At P2_phys, physical ε = 0.25, the frozen common-prior predictions are:

| Panel | Hit probability | Conditional geometric budget |
| --- | --- | --- |
| TAMU Voltage | 0.00006546 | 3,255.53 |
| SimBench | 0.999750 | 6.70 |

The **485.93× ratio is conditional on achieving a hit**. Its interpretation as deployable sensor savings would be misleading.

The strongest falsification test is whether the opposite achievability predictions survive at approximately matched network sizes. TAMU's effective rank of 1,082 also lies approximately 14.7× beyond the training maximum. Explicitly label this extrapolation.

**Hydrology.** USGS's physical versus standardized hit predictions of **0.8442 versus 0.00497** provide a particularly valuable mechanistic test.

Hold sentinel identities, masks, installation prefixes and rotations fixed. Decompose physical squared-error improvement by training variability, drainage area, missingness and river component. Test whether high-variance gauges dominate aggregate physical improvement while typical standardized gauges remain difficult to reconstruct.

This could support a substantive scientific finding about the dependence of sensing compressibility on the service definition.

## 6. Remaining P2 qualifications

- **P2-01.** The HEAD correction rejects changed L1 validation archives when the manifest digest exists. Missing digest fields still bypass the optional non-L2 verification. Require complete manifests.
- **P2-02.** The 6,144-node fallback bound does not cover every dense solver path. Synthetic interception confirmed that adaptive 10k connected systems can request full dense EVD. Qualify memory and concurrency accordingly.
- **P2-03.** Preserve the Hub’Eau/LamaH registry limitation and sampled nature of power-profile ancestry comparisons.
- **P2-04.** Q3's 0/375 applies to mismatched_graph_under_lw. Option A also incurs 124/499 false abstentions versus 67/499 for B. Preserve the registered Q3 predictor, parallel policies and full coverage denominators.

## 7. Final release table

| Stage | Decision | Exit condition |
| --- | --- | --- |
| Stage 3B | **ACCEPT** | Preserve all commitments unchanged |
| Stage 3C-1 — primary five L2 panels | **HOLD → GO** | Close P1-01 and P1-02 |
| Stage 3C-1 — retrospective EPA | **HOLD → GO** | P1-01 and separate companion scoring |
| Stage 3C-2 — Option A D4 | **GO** | Four-anchor input verification and fixed comparison protocol |
| Phase 2D | **STRICTLY SEALED** | Separate prospective authorization after immutable Stage 3C reporting |

**No Round 1–7 results should be reopened. No Stage 3B refreeze is warranted.** The remaining work is limited to outcome custody and historical exposure qualification.

NOAA GHCNh E1 and all locked future windows remain untouched. FeederBW November 2024–March 2025 remains permanently DEV_ONLY.

Round8_TierW_Review.mdRound8_TierW_Checks.py

ChatGPT 可能会出错。请核查重要信息。
