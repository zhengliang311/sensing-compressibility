01_handoff(20261228-030425).md文档05_plan_fidelity_and_integrity_audit(20261228-030426).md文档round10_phase2d_prereg_receipts.zip文件

[Repository Context: Repo: [https://github.com/zhengliang311/sensing-compressibility](https://github.com/zhengliang311/sensing-compressibility) | branch: main | commit: 80c9343b3e878cb871d6542226aa4ebf6ac60e8a | verified: https://github.com/zhengliang311/sensing-compressibility/commit/80c9343b3e878cb871d6542226aa4ebf6ac60e8a]

Reply strictly in English.

We have completed Round 10 (`batch_010_phase2d_preregistration_and_exposure_registry`) on pushed commit `80c9343b3e878cb871d6542226aa4ebf6ac60e8a` (`https://github.com/zhengliang311/sensing-compressibility.git`, branch `main`), addressing BOTH mandatory Phase 2D prerequisites (`R10-P1-01` and `R10-P1-02`) from your Round 9 Tier-W review (`STAGE3C_ACCEPTED: YES`, `PHASE2D_GO: CONDITIONAL`).

Key verified facts (attached: `01_handoff.md`, `05_plan_fidelity_and_integrity_audit.md`, and `round10_phase2d_prereg_receipts.zip` with 12 audited artifacts):
1. **Zero-Refit / Zero-Refreeze Immutability**: `0` bytes changed across all 16 frozen Stage 3B scientific files (`745e96da..HEAD`) and all 471 tracked files in `batch_001`–`batch_009` (`283c62d4..HEAD`).
2. **Independent Tier-L Full Closure (`02_codex_audit.md` -> `04_codex_reaudit.md` -> `04b_codex_p1_closure.md`, Codex `gpt-6.3-astra @ ultra`, read-only)**: `AUDIT_VERDICT: PASS_NO_P0`, `OPEN_P0_COUNT: 0`, `OPEN_P1_COUNT: 0`, `OPEN_P2_COUNT: 0`, `FULL_FIX_CYCLE_CLOSURE: YES`, `PHASE2D_DATA_ACCESS: SEALED`.
3. **Prerequisite A (`R10-P1-01`)**: 15-entry positive date-specific exposure registry (`configs/phase2d_exposure_registry.json`, SHA `ea1c0265...`) reconciling `EPA 2023–2024` as `V2_SEALED_WITH_LEGACY_V1_OVERLAP` (`robustness_only`), enforcing strict UTC/local calendar rollover, transitive physical station alias checks, single nested `usgs` parent, `LamaH degimpact` ban, and immutable multi-host release-namespace lifecycle (`phase2d_e1_australia_v1`); plus `stage3c_reporting_sidecar.json` (`271b4bd7...`, closing `R9-P2-01..04`) and `stage3c2_auxiliary_metadata_export.json` (FeederBW weather graph SHA `b0bf2b00...` + 72 rotation baselines + 36 aligned groups).
4. **Prerequisite B (`R10-P1-02`)**:
   - Prediction-only `FrozenStage3BAdapter` (`fit/fit_models/refit` disabled; default primary binding `80baa188...`; tie-tolerant discrete 90% central intervals): remote `gpu2` `t49808` (`rc=0`) verified **bit-exact `0.0` max abs error across all `180 x 10 = 1,800` production model-target pairs and all 5 fields** (`is_production_primary_freeze: true`, `npz_access: "blocked"`, `npz_files_opened: 0`; cross-host `gpu1` `1.776e-15`).
   - Executable Level-2 E1 Australia protocol (`configs/phase2d_e1_australia_spec.json` `767c5c33...`, `docs/phase2d_e1_australia_preregistration_v1.md` `036ede2c...`, `phase2d_e1_harness.py`), pinned to **NOAA GHCNh Version 1.1.0 (Updated March 10, 2026)** via all 4 official documentation SHA-256 hashes (zero inventories or observations accessed!), enforcing FIPS `AS` (rejecting `AU`), `by-year/<YYYY>/parquet/` isolation, mainland+Tasmania polygons (`fallback: null`), `0.001 deg + ATOL` relocation reconciliation, Table 3 QC & Table 4 report priorities, calm-wind `"C"`, 3h UTC binning, `< 300` infeasibility stop, Level-1 108-target transfer, exact G1–G4 margins with canonical capacity-capped G3 budgets validated across final + all 6 calibration origins + 7-method risk-coverage frontiers, and 1,000-replicate stratified block bootstrap. Passed `321/321` tests on BOTH Windows Python 3.13 and remote `gpu2` Linux Python 3.10 (`t49809`, `rc=0`).
5. **Sealed Gate Intact**: Zero E1 Australia station inventories, observational files, or Phase 2D locked future outcomes downloaded or opened.

Please audit this Round 10 pre-registration release package and return an explicit machine-readable header (`VERDICT`, `P0_COUNT`, `P1_COUNT`, `R10_P1_01`, `R10_P1_02`, `PHASE2D_DATA_ACCESS: AUTHORIZED | SEALED`) together with:
1. Verification of Prerequisites A & B and whether any blocking defect remains before unsealing Phase 2D.
2. Explicit confirmation of our Phase 2D remote execution sequence (Tier 1 NOAA GHCNh Australia `2018–2021` train-only -> SHA-freeze -> single-shot `2022–2024` eval; Tier 2 zero-v1/v2 hydrology `USGS CONUS L2` primary + HUC-05/Mississippi nested sensitivities + `Hub'Eau L1` + conditional `LamaH-CE L0`; Tier 3 post-v1 traffic `WebTRIS 2024-04-01..06-30` & `PeMS 2026-05-11..31` after overlap/availability audits; keeping legacy-overlapped `EPA/EEA 2023–2024` strictly secondary/robustness-only).
3. Any concrete operational custody guardrails we must include in the remote `scheduleurm` Phase 2D runner before unsealing Tier 1.

纯文本

`VERDICT: targeted_fixes_recommended
P0_COUNT: 0
P1_COUNT: 5
R10_P1_01: OPEN
R10_P1_02: OPEN
PHASE2D_DATA_ACCESS: SEALED`

# Round 10 — Independent Tier-W Release Review

**Reviewed revision:** [80c9343b](https://github.com/zhengliang311/sensing-compressibility/commit/80c9343b3e878cb871d6542226aa4ebf6ac60e8a)

**Decision:** Preserve Stage 3C acceptance and both historical freezes. Authorize one targeted offline hardening cycle. Keep all Phase 2D data sealed, including Australian training inventories.

The decisive finding is that **two independently reproduced synthetic counterexamples reverse a scientific pass/fail decision while holding the relevant forecasts fixed.** Both occur downstream of the cases covered by the Tier-L closure.

## 1. Independent verification

| Audit component | Independent result |
| --- | --- |
| Frozen Stage 3B and historical archive | PASS — no changes to protected paths in the GitHub comparisons |
| Two attached Markdown documents | PASS — byte-identical |
| Twelve ZIP artifacts | PASS — ten byte-identical, two differing only in line endings |
| Registry, specification, document and sidecar digests | PASS — all four reproduced |
| Round 10 offline tests | **321/321 passed** independently on Linux Python 3.12.16 |
| Stage 3C regression tests | **43/43 passed** |
| Reporting sidecar | **180/180** win counts independently reconstructed |
| D4 auxiliary export | **72 baselines, 36 aligned groups, 279 aggregate means** reconciled |
| Frozen adapter architecture | PASS |
| Production parity receipts | PASS — documented maxima of 0.0 and 1.776 × 10⁻¹⁵ |
| Prospective release enforcement | **OPEN** |

I accept the Tier-L corrections concerning coordinate tolerance, discrete interval ties, primary digest binding and calibration-origin budget validation.

The 108 MB production freeze, remote execution environment and original NOAA documentation bytes were unavailable for independent replay or rehash. Their verification rests on the archived receipts. I accessed no E1 inventory, observations or locked outcomes.

## 2. Remaining findings

### P0 — None

I found no evidence of historical result modification, unauthorized exposure or scaling-law refitting.

### P1-01 — Release authorization remains insufficiently bound

The [registry implementation](https://github.com/zhengliang311/sensing-compressibility/blob/80c9343b3e878cb871d6542226aa4ebf6ac60e8a/sensingcompress/v2/phase2d_registry.py) correctly establishes the substantive exposure classifications. However, independent probes reproduced four weaknesses.

- A strict LamaH request can succeed with conditional opt-in, returning a conditional authorization.
- Two syntactic representations of one USGS station can evade duplicate detection.
- The registry checker accepts a modified calendar extending into 2030 and reports a different digest without rejecting it.
- The lifecycle validator accepts contradictory optional forecast hashes and training-completion chronology, while rejecting a train-only terminal record.

Require exact purpose equality, normalized physical identifiers, externally committed registry hashes and an authoritative cross-host lifecycle journal supporting separate experiment units and terminal infeasibility.

### P1-02 — Raw observation provenance can be silently lost

The [E1 harness](https://github.com/zhengliang311/sensing-compressibility/blob/80c9343b3e878cb871d6542226aa4ebf6ac60e8a/sensingcompress/v2/phase2d_e1_harness.py) accepts several contradictory synthetic records.

- Longitude=132 and LONGITUDE=145 on the same record.
- Missing wind measurement-code columns.
- Duplicate reports with different source-station identifiers.
- Conflicting raw temperatures that become indistinguishable after QC rejection.

Require complete schema validation, reconciliation of all co-present metadata aliases and canonical raw duplicate comparison before QC masking.

### P1-03 — Level 1 zero-anchor inconsistency reverses the primary verdict

At zero installations, identical held targets, masks and D1 preprocessing imply identical climatological predictions across placements.

The current evaluator permits placement-specific zero-anchor errors.

| Synthetic experiment | Scored | Path A log loss | Both nulls | Verdict |
| --- | --- | --- | --- | --- |
| Consistent zero anchors | 108 | 0.867036 | 0.693147 | FAIL |
| Three inconsistent zero anchors | 102 | 0.105361 | 0.693147 | PASS |

All positive-budget curves and frozen forecasts remained unchanged.

**Required fix:** Compute one shared zero-anchor result per variable, service and rotation. Bind actual evaluation-mask identities and reject inconsistent placement submissions.

### P1-04 — G3 realized-budget validation remains incomplete

The six calibration origins are correctly protected. The outcome evaluator still checks realized curves principally by array length.

Using the existing synthetic fixture with $N=300$, $C=270$, identical frozen decisions and the same underlying error function, I reproduced the following.

| Realized grid | Maximum budget | False feasible | G3 verdict |
| --- | --- | --- | --- |
| Correct capacity grid | 189 | 324/3,888 (8.33%) | FAIL |
| Incorrect total-site grid | 210 | 0/3,888 | PASS |

Even explicitly supplied contradictory observed budget labels were ignored.

**Required fix:** Validate actual budget vectors, installation-prefix identities, rotations, held-site identities and scale commitments for every full block, partial block and shift assessment.

### P1-05 — Mechanistic controls need final prospective specification

Two consequential scientific choices remain underdetermined.

- **Spatial coupling:** The registered hypothesis requires distance-constrained rewiring. The existing component-preserving rewire has no distance constraint. On a synthetic 40-site ring, it preserved degrees while increasing the longest edge from 2 to 20 site intervals. This can confound graph-specific coupling with ordinary spatial distance decay.
- **G4 resilience:** Freeze the training-risk functional, leverage dimension, selection scenarios, rotation aggregation and outage-week denominator. The current reducer accepts reported installed losses exceeding the number of failed candidates in a synthetic scenario.

Lock these choices before seeing Australian geography. Alternatively, prospectively remove the affected comparisons from confirmatory claims.

### P2 — Reporting refinements

1. Score the design-only Level 2 prior descriptively alongside the registered Level 1 comparisons.
2. Describe E1 as a prospectively registered historical transfer experiment using a specified modern product vintage. NOAA applies quality checks after source integration, so calendar isolation alone cannot establish historical as-issued QC availability. [ncei.noaa.gov](https://www.ncei.noaa.gov/products/global-historical-climatology-network-hourly?utm_source=chatgpt.com)

## 3. Phase 2D execution sequence

I endorse the proposed sequencing **after the five P1 closures**.

| Stage | Approved scientific scope | Current access |
| --- | --- | --- |
| Tier 1A | Australia 2018–2021 training only, 11,688 ticks, ≥300 eligible common sites | SEALED |
| Tier 1B | External SHA freeze of all 108 predictions, designs, policies and scoring rules | Pending |
| Tier 1C | Single-shot 2022–2024 evaluation, 8,768 ticks, G1–G4 and uncertainty analyses | SEALED |
| Tier 2 | USGS CONUS primary, HUC-05/Mississippi nested sensitivities, Hub’Eau, conditional LamaH-CE | SEALED |
| Tier 3 | WebTRIS 2024-04-01–06-30 and PeMS 2026-05-11–05-31 following overlap and availability audits | SEALED |
| Secondary | EPA/EEA 2023–2024 and other legacy-overlapped windows | Robustness only |
| Excluded | FeederBW and EPA 2022 | Permanently prohibited |

**EPA 2023 is correctly quarantined.** Preserve the single USGS parent, Hub’Eau unit conversion and LamaH degimpact exclusion.

The traffic dual-calendar rule also excludes the first BST hour of WebTRIS and the final eight Pacific-standard-time hours of PeMS. Freeze these resulting denominators explicitly.

## 4. Mandatory remote runner guardrails

Before authorizing Tier 1 training, require an offline rehearsal demonstrating:

1. **Atomic reservation** under phase2d_e1_australia_v1, with one authoritative journal across all scheduleurm hosts.
2. **Physical isolation** of training and evaluation permissions, storage, caches, network access and directory listings.
3. **External commitment verification** covering registry, code, environment, source provenance, predictions, policies and scenario identities.
4. **Enforced chronology** covering training completion, external freeze, attestation, first outcome access and scoring.
5. **Terminal infeasibility** at fewer than 300 eligible sites, without geographical fallback or access to evaluation files.
6. **Technical recovery only**, preserving failed attempts and affected outcomes, with byte-identical inputs and no completed-evaluation replay.

The first authorization following closure should grant **2018–2021 training access only**. Evaluation requires its own independently verified freeze transition.

## 5. Reproducible review package

- Round10_TierW_Review.md — complete referee report, evidence boundaries, scientific corrections and release checklist.
- Round10_TierW_Checks.py — tested offline reproducer covering pinned artifacts, historical arithmetic and the new counterexamples.

**Final recommendation:** One narrow offline fix cycle is warranted. No Stage 3B refit, Stage 3C rescore, historical archive modification or additional CUDA sweep is needed. Preserve the blind until the negative fixtures and custody rehearsal pass.

Round10_TierW_Review.mdRound10_TierW_Checks.py
