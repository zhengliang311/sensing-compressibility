# Round 8 Tier-L forensic re-audit

**Verdict — FAIL_BLOCKER.** Cycle 1 substantially improves the integration. The complete offline suite passes, and the 725-site rehearsal succeeds. However, I confirmed **1 P0, 2 P1 and 1 P2** remaining defects.

Keep the definitive Stage 3B prediction freeze and Stage 3C evaluation on hold.

## 1. Independent offline verification

| Item | Verified result |
|---|---|
| Branch | `main` |
| HEAD | `df019e0b371c25f54fa008fa5971da6efe1acf9c` |
| Remediation parent | `1b25843a` |
| Reviewed diff | `9dd524a3..HEAD` |
| Changed files | 15 |
| Diff size | 3,129 insertions, 268 deletions |
| Python / PyArrow | 3.13.12 / 23.0.1 |
| BLAS | Single-threaded |
| Complete 13-module pytest suite | **551 passed, 18 deselected, 0 failed, 0 skipped** |
| Suite exit / runtime | **0 / 133.59 seconds** |
| Round 7 Tier-W probes | **Exit 0** |
| `git diff --check` | Exit 0 |

The prescribed normal pytest invocation was used with the specified cached PyArrow installation.

## 2. P0 — Execution blocker

### P0-01 — Prescale evaluation accepts an unverified or withdrawn validation partition

[run_phase2c_prescale_diagnostics.py:58–99](scripts/v2/run_phase2c_prescale_diagnostics.py#L58)  
[run_phase2c_prescale_diagnostics.py:234–250,347](scripts/v2/run_phase2c_prescale_diagnostics.py#L234)  
[materialize_stage3a_hpc.py:968–980](scripts/v2/materialize_stage3a_hpc.py#L968)

The new authorization checks correctly validate the roster, allowlist, external freeze and training-derived design. The remaining defect concerns the actual validation archive.

The prescale runner compares recorded partition commitments when available. It subsequently loads `val.npz` without verifying its contents against that commitment.

I froze an authorized synthetic 2022 L2 panel, then replaced only its validation archive with 2023 observations at seven times the original scale. The independently retained freeze remained unchanged.

| Entry point | Replacement archive |
|---|---|
| `mechanistic` | **Accepted** |
| `option-a-d4` | **Accepted** |
| `grouped-d4-canary` | **Accepted** |
| `d4-diagnostics` | **Accepted** |
| Controls `--stage score` | Correctly rejected |

The mechanistic zero-budget RMSE changed from **2.752186 to 19.498688**. All 12 slices nevertheless scored successfully under the original commitment, retaining the 2022 window identity.

I also reproduced acceptance after the current manifest withdrew the panel and removed its split commitments. This state is reachable through the Stage 3A materializer when previously available PeMS districts become unavailable.

**Required correction.** Require an active matching split manifest before validation access. After eligibility and design authorization, verify the actual partition against the existing committed digest before consuming observations. Apply the same procedure to all four prescale modes.

The controls runner already provides the relevant implementation pattern at [lines 343–357](scripts/v2/run_phase2c_l0_controls.py#L343).

## 3. P1 — Scientific validity and scoring

### P1-01 — Reprojecting a physical-only record silently produces a standardized record

[scaling_protocol.py:119–154](sensingcompress/v2/scaling_protocol.py#L119)  
[scaling_protocol.py:922–952](sensingcompress/v2/scaling_protocol.py#L922)

The original dual-service challenge now passes. A remaining defect appears when a previously projected record enters the public projection helper again.

I used physical errors `[1, 0.25, 0.18]`, standardized errors `[1, 0.8, 0.6]`, equal unit baselines and threshold `0.5`.

| Outcome construction | Standardized Path A hits |
|---|---:|
| Direct standardized projection | 0 |
| Physical projection followed by standardized reprojection | **1** |

Both outcomes scored under the same externally committed standardized freeze.

An independent production-generated challenge with unequal baselines also accepted all six standardized training slices after physical-only records were reprojected.

**Required correction.** Reject cross-service projection of an already labelled single-service record unless the requested service's original errors and training scale are available. Preserve the successful unlabelled dual-curve projection.

### P1-02 — An unobserved sentinel rotation aborts the complete scoring suite

[phase2c_controls.py:1488–1498](sensingcompress/v2/phase2c_controls.py#L1488)  
[scaling_protocol.py:137–139](sensingcompress/v2/scaling_protocol.py#L137)  
[scaling_protocol.py:976–993](sensingcompress/v2/scaling_protocol.py#L976)

I constructed a fully committed synthetic panel in which one rotation had no observed validation sentinel cells.

| Rotation | Observed cells | Zero-budget RMSE |
|---|---:|---:|
| 0 | 36 | 2.752186 |
| 1 | 0 | `None` |
| 2 | 36 | 2.466121 |

`mechanistic()` completed. `build_outcome_records()` subsequently failed inside `np.allclose()`.

```text
TypeError: unsupported operand type(s) for -: 'NoneType' and 'NoneType'
```

This is reachable because site eligibility is determined using training observations. Future availability remains unknown during freezing.

The failure prevents scoring the other two estimable rotations.

**Required correction.** Preserve the frozen target identity, explicitly classify missing service as unestimable, and exclude it from numerical scoring with a reported denominator. Retain the estimable rotations. Never classify an unavailable service as a right-censored observation.

## 4. P2 — Production regression

### P2-01 — Authorized D4 rejects valid ordinary rotations with nonlexicographic site ordering

[placement.py:353–378](sensingcompress/v2/placement.py#L353)  
[run_phase2c_prescale_diagnostics.py:278–286,318–322](scripts/v2/run_phase2c_prescale_diagnostics.py#L278)

Ordinary retrospective and descriptive rotations preserve lexicographic station ordering. D4 reconstructs candidates in matrix-index order and requires exact list equality.

Using native TAMU-style bus identifiers, the committed candidate list began with `bus_0, bus_10, bus_11`, while D4 reconstructed `bus_0, bus_2, bus_3`.

The candidate sets were identical.

| Authorized execution | Result |
|---|---|
| Mechanistic evaluation and scoring | 12/12 slices passed |
| Option A rotations 0, 1, 2 | **3/3 rejected** |
| Grouped D4 canary | Rejected |
| D4 diagnostics | Rejected |
| Validation opens during rejection | 0 |

Consume the committed candidate ordering or compare candidate membership while preserving the exact installation prefix.

This affects ordinary descriptive draws. The novel EEA rotations passed.

## 5. Cycle 1 remediation verification

### P0-01 — Standard authorization matrix

All **105 standard authorization and design challenges** across seven entry points produced **zero validation-file opens**.

| Challenge | Result |
|---|---|
| `STRICT_BLIND_SEALED` | Rejected |
| `SEALED_ELIGIBLE` | Rejected |
| Unregistered panel | Rejected |
| Missing individual authorization inputs | Rejected |
| Wrong external digest | Rejected |
| Invalid roster commitment | Rejected |
| Altered supported, held or candidate identities | Rejected |
| Altered installation order | Rejected |
| Changed training values | Rejected before validation |
| Authorized normal execution | Passed |
| Controls restart | 0 changed scientific fields |

The isolated `--stage fit --allow-l2` compatibility path remains available without authorization. It opened zero validation files, and its uncommitted design could not subsequently be scored.

The separate partition-integrity failure in §2 keeps P0-01 open.

### P1-01 and P1-02 — Full 725-node producer-to-scoring rehearsal

**Passed.** I independently executed the actual lower-panel mechanistic producer, roster builder, blind descriptor exporter, target expansion, multi-slice freeze, authorized production evaluator and externally committed scoring functions.

| Quantity | Verified |
|---|---:|
| Raw roster | 1,960 |
| L0 / L1 / L2 | 146 / 368 / 725 |
| Prior-used sites | 368 |
| Novel targets | 357 |
| Held sites per rotation | 73 |
| Candidates per rotation | 652 |
| Distinct evaluated sentinels | 219 |
| Prior overlap | **0/219** |
| Blind-stage validation opens | **0** |
| Canonical curves | 15 |
| Prediction slices | 12 |
| Frozen target records | 36 |
| Models per slice | 10 |
| Matching descriptor, prediction and evaluation identities | **36/36** |
| Successful scoring slices | **12/12** |

All three rotations contained `P2_phys`, `P2_std`, `MI`, deterministic `random` and the independently tuned standardized placement. The installation orders matched the committed descriptors. Scoring completed without refitting.

All eight requested post-freeze alterations were rejected under the original external digest.

| Altered field | Result |
|---|---|
| `role` | Rejected |
| `candidate_site_ids` | Rejected |
| `original_embargo_status` | Rejected |
| `roster_sha256` | Rejected |
| `is_l2_derived_thinning` | Rejected |
| `held_site_ids` | Rejected |
| `installation_order` | Rejected |
| `partition_commitment_sha256` | Rejected |

The distinction between changing the recorded partition identity and changing the archive itself is decisive. The former is protected. The latter remains open in prescale evaluation.

### P1-03 — Dual-service alignment

| Challenge | Result |
|---|---|
| Physical canonical projection | **15/15** |
| Equal-site standardized projection | **15/15** |
| Labelled dual-curve physical substitution | Rejected |
| Unlabelled physical training versus standardized target | Rejected |
| Explicit physical training versus standardized target | Rejected |
| Mismatched `eps_ratio` | Rejected |
| Mismatched placement | Rejected |
| Physical-only record reprojected as standardized | **Incorrectly accepted** |

The original direct alignment checks are correct. The public reprojection path remains open.

### P1-04 — Variance concentration

**Closed.**

| Quantity | Independent 725-site result |
|---|---:|
| Exported `c_sigma` | 0.16153641247035 |
| Registered `variance_concentration()` | 0.16153641247035 |
| Maximum absolute difference | **0.0** |
| Separate `scale_cv` | 1.020484752468767 |

The registered concentration is within `[0,1]` and agrees exactly across rotations.

### P1-05 — Matched common-size-prior comparator

**Closed.** The eight-row all-right-censored `log_n`-only challenge retained all ten models.

| Compared output | Maximum absolute difference |
|---|---:|
| Positive-budget probabilities | **0.0** |
| No-hit probability | **0.0** |
| Log probabilities | **0.0** |
| Achievability | **0.0** |
| Expected log budget | **0.0** |

The common-prior Path A and corresponding size-only null produced byte-identical prediction records.

### §4 and §5 — Audit cleanups

**Passed.**

| Challenge | Verified result |
|---|---|
| Q3 reversal `[0.30, 0.45]`, declared budget 3 | Infeasible 0, underbudget 0, earlier-only 1, false feasible 1 |
| Training-only season diagnostics | Preserved across all 28 policy rows |
| Horizon-width diagnostics | Correctly detected unequal calibration widths |
| Validation-response perturbation | No change to pre-issue diagnostics |
| Phase 2B missing unit | Rejected |
| Phase 2B wrong unit | Rejected |
| Phase 2B excluded dates | Rejected |
| Stage 3A OGC retry receipt | `pages=2`, `attempts=3` |
| Spectral fallback and tied eigenspaces | Passed |

## 6. Execution recommendation

| Activity | Decision |
|---|---|
| Accepted Round 7 evidence | Preserve |
| Patched F7 `usgs-l2` CONUS OGC acquisition | **Bounded GO** under existing cutoff and acquisition conditions |
| F2 WebTRIS development crawl | **Bounded GO** within the existing authorized window and resource limits |
| Stage 3B approved lower-scale mechanistic extraction | **Bounded GO** |
| Roster/crosswalk preparation and blind descriptor export | **Bounded GO** |
| Definitive roster lock and real-cohort blinded rehearsal | **HOLD** pending scoring corrections |
| Definitive L2 SHA-256 prediction freeze | **HOLD** |
| Stage 3C L2 evaluation | **HOLD** pending remediation, external commitment and Tier-W delta verification |
| Production Option A CUDA sweep | **HOLD** |
| Phase 2D | **REMAIN STRICTLY SEALED** |

The next remediation cycle can remain narrowly focused on partition verification, service reprojection, unestimable outcomes and ordinary D4 candidate ordering. The successful 725-site rehearsal and matched-prior results should be retained.

**Audit limitations.** All execution was offline. Synthetic fixtures were confined to disposable Windows temporary directories outside the checkout. No repository files were modified, no commits were created, and no network, SSH, scheduler, real sealed observations or production CUDA resources were accessed. The pre-existing workflow changes remain untouched.

---

AUDIT_VERDICT: FAIL_BLOCKER
OPEN_P0_COUNT: 1
OPEN_P1_COUNT: 2