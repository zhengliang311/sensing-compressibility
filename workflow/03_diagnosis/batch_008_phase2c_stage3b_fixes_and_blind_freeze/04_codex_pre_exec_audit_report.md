# Round 8 Tier-L Pre-Execution Forensic Audit

**Verdict — FAIL_BLOCKER.** I found **1 P0 and 5 P1 defects**. The individual stream implementations pass most prescribed adversarial challenges, but their integration does not yet support a scientifically valid blind prediction freeze or Stage 3C evaluation.

Keep the definitive Stage 3B freeze and Stage 3C execution on hold. Preserve the accepted Round 7 evidence.

## 1. Audit scope and offline verification

| Item | Verified result |
|---|---|
| Branch | `main` |
| HEAD | `1b25843a5ba9de6e7c11b36741cc98e09f9e2e6b` |
| Reviewed diff | `9dd524a3..HEAD` |
| Merge coverage | Streams 8A, 8B and 8C |
| Changed files | 13 |
| Diff size | 2,090 insertions, 195 deletions |
| Python | 3.13.12 |
| NumPy / SciPy | 2.4.3 / 1.17.1 |
| PyArrow | 23.0.1, specified local cache |
| BLAS | Single-threaded |
| Offline synthetic suite | **534 passed, 18 deselected, 0 failed, 0 skipped** |
| Final suite exit | **0**, 136.48 seconds |

The complete 13-module suite passed using `python -B -m pytest -p no:cacheprovider -q -rs --tb=short -k "not real"` with the expanded module list.

An initial stdin-based invocation produced four Windows multiprocessing bootstrap failures. The normal module invocation resolved all four without changing repository code.

## 2. P0 — Execution blocker

### P0-01 — Stage 3C validation access bypasses the development allowlist and external freeze

**Locations**

- [run_phase2c_prescale_diagnostics.py:54–60](scripts/v2/run_phase2c_prescale_diagnostics.py#L54)
- [run_phase2c_prescale_diagnostics.py:210–217,268](scripts/v2/run_phase2c_prescale_diagnostics.py#L210)
- [run_phase2c_l0_controls.py:51–55](scripts/v2/run_phase2c_l0_controls.py#L51)
- [exposure_ledger.py:307–332](sensingcompress/v2/exposure_ledger.py#L307)

The standalone `check_stage3c_dev_eligibility()` function correctly rejected every tested sealed status, unregistered panel and mismatched window or role.

**The production runner never calls it.**

An independent synthetic `option-a-d4` execution used an L2 panel carrying `STRICT_BLIND_SEALED`.

| Challenge | Observed behavior |
|---|---|
| Without `--allow-l2` | Rejected |
| With `--allow-l2` | Reached intercepted `_validation()` |
| Development eligibility calls | **0** |
| External freeze verification before validation | **Absent** |

The mechanistic entry point has the same access-control gap.

This contradicts Round 7's explicit Stage 3C release requirement that `--allow-l2` alone is insufficient. The synthetic interception establishes a reachable execution defect. No actual protected observations were accessed.

**Required correction.** Require the approved development roster, eligibility decision and independently retained prediction commitment before either L2 validation path opens its outcome partition.

## 3. P1 — Scientific validity and integration defects

### P1-01 — The production evaluator discards committed novel sentinel assignments

[build_stage3b_roster_and_crosswalk.py:146–168](scripts/v2/build_stage3b_roster_and_crosswalk.py#L146)  
[phase2c_controls.py:1190–1198,1244–1246](sensingcompress/v2/phase2c_controls.py#L1190)

The roster builder correctly constructs novel targets. The production evaluator independently regenerates ordinary sentinel rotations through `selection_cohort()`.

The 725-node synthetic EEA challenge produced the following results.

| Rotation | Committed novel draw overlapping L0/L1 | Production-generated draw overlapping L0/L1 |
|---|---:|---:|
| 0 | 0 | 37 |
| 1 | 0 | 38 |
| 2 | 0 | 36 |
| **Total** | **0** | **111** |

The production scoring path would therefore evaluate previously exposed station-years while the descriptor freeze represents novel station-years.

An additional 12→24-site challenge confirmed that all three regenerated training baselines differed from the committed descriptor baselines.

**Required correction.** Consume the committed held identities, supported candidate pools and placement prefixes during evaluation. Verify that the evaluated population matches the frozen population before accessing outcomes.

### P1-02 — Stream 8C descriptors cannot directly enter Stream 8B's freeze

[export_stage3b_descriptors.py:79–110](scripts/v2/export_stage3b_descriptors.py#L79)  
[scaling_protocol.py:573–596,826–891,912–964](sensingcompress/v2/scaling_protocol.py#L573)

I ran the actual roster and descriptor entry points on synthetic Stage 3A-shaped inputs, then passed their emitted rotation records directly to `export_frozen_predictions()`.

| Input supplied | Actual result |
|---|---|
| Unmodified exported records | `Expected explicit boolean is_l2_derived_thinning` |
| Add thinning provenance | `Expected L0/L1 training rows and L2 targets` |
| Also add level | `Unresolved physical overlap within parent_group` |
| Also supply held physical membership | Freeze succeeds |
| Score those predictions | `Scoring errors requires a frozen eps_abs` |
| Additionally specify service, placement and epsilon | Freeze and scoring succeed |

The exporter never emits thinning provenance. Actual Stage 3A metadata also lacks an explicit level, and `held_site_ids` does not participate in the existing physical-overlap membership check.

Furthermore, after supplying the missing fields, scoring accepted independently altered `role`, `candidate_site_ids`, `original_embargo_status` and `roster_sha256` under the original expected digest.

**Required correction.** Complete the producer-to-freeze record construction, preserve physical held membership and roster identity, and generate explicit service/placement/threshold records. Add an end-to-end test using the actual exporter output.

### P1-03 — Dual-service training and canonical-curve integration remain inconsistent

[phase2c_controls.py:1337–1343](sensingcompress/v2/phase2c_controls.py#L1337)  
[scaling_protocol.py:105–142,934–970](sensingcompress/v2/scaling_protocol.py#L105)

The mechanistic producer emits `errors=physical_errors` alongside `standardized_errors`.

An actual synthetic mechanistic run returned 11 canonical curves.

| Projection | Successful |
|---|---:|
| Physical | 11/11 |
| Equal-site standardized | **0/11** |

Every standardized projection raised `Conflicting errors and standardized_errors`.

More importantly, the freeze fits a shared training model without enforcing alignment between training and target services.

In a separate synthetic challenge with deliberately divergent physical and standardized first-hit outcomes, the same standardized target received:

| Training service | Path A probability at budget 1 |
|---|---:|
| Unlabelled canonical physical alias | 0.997813 |
| Explicit physical | 0.997813 |
| Correctly projected standardized | 0 |

All three calls completed successfully.

**Required correction.** Split canonical curves into explicit service records before fitting. Freeze separately by metric, epsilon and placement, or explicitly condition the model on those quantities. Preserve the existing conflict rejection during scoring.

### P1-04 — `c_sigma` has incompatible mathematical definitions across streams

[export_stage3b_descriptors.py:86–88](scripts/v2/export_stage3b_descriptors.py#L86)  
[phase2c_controls.py:21–36](sensingcompress/v2/phase2c_controls.py#L21)  
[scaling_protocol.py:189–190](sensingcompress/v2/scaling_protocol.py#L189)

The preregistered scaling protocol defines variance concentration as

\[
C_\sigma=1-\frac{-\sum_i p_i\log p_i}{\log N_{\mathrm{supported}}},
\qquad
p_i=\frac{\sigma_i^2}{\sum_j\sigma_j^2}.
\]

The new exporter instead computes the coefficient of variation of the training standard deviations.

The Stream 8C prompt explicitly requested that coefficient of variation, creating a specification conflict with the existing scientific protocol. The new unit test reproduces the conflict.

On exactly the same synthetic training matrix:

| Quantity | Existing controls | New exporter |
|---|---:|---:|
| `c_sigma` | 0.387121 | 1.161995 |
| \(N_{\mathrm{supported}}^{-C_\sigma}\) | 0.297062 | 0.026162 |
| `d_eff` | 19.804602 | 19.804602 |

The exported concentration exceeds the registered \([0,1]\) range and changes the effective variance-support sensitivity by more than an order of magnitude.

**Required correction.** Reuse `variance_concentration()` for the registered `c_sigma`. Retain the scale coefficient of variation under a distinct name if scientifically useful.

### P1-05 — Common-prior attribution remains unmatched on censored folds

[scaling_protocol.py:317–318,454–473,544–550,599–608](sensingcompress/v2/scaling_protocol.py#L454)

The prescribed alternating-missingness challenge passes. A remaining issue appears on one-sided and constant-size folds, where the automatic size-only comparator and forced common-prior hazard use different regularization.

I tested eight entirely right-censored training observations with **only `log_n`**, excluding every structural predictor.

| Frozen hazard | Predicted achievability at \(C=9000\) |
|---|---:|
| Automatic size-only | 0.192697 |
| Generic-ridge size-only | 0.015482 |
| Forced common-size prior | **1.000000** |

The common-prior model reports `matches_size_only_null=True`, yet neither exported hazard null reproduces its prior in this case.

This permits substantial apparent performance differences even when the structural feature set is empty.

**Required correction.** Include an explicitly common-prior size-only hazard comparator for the applicable sensitivity, or exclude unmatched comparisons from structural attribution.

## 4. Mandatory adversarial verification results

### R7-P1-01 — USGS OGC

**Stage 3A multi-HUC acquisition passed the prescribed challenges.**

| Challenge | Result |
|---|---|
| 2023-01-01 CSV followed by valid 2018 JSON | `_ObservationContractError`, no recovery |
| Excluded CSV with `limit=1` | `_ObservationContractError` |
| Missing/wrong unit | Rejected |
| Wrong station | Rejected |
| Wrong parameter/statistic | Rejected |
| Fresh CSV, fresh JSON and resumed caches | 24/24 additional invalid cases rejected |
| Excluded measurement disclosure | Zero observed |
| Valid full-page CSV → JSON | `pages=2` |
| Valid CSV without fallback | `pages=1` |
| Valid resumed cache | `pages=0` |

Two lower-priority issues remain. The standalone Phase 2B L0 cache audit still counts missing-unit, wrong-unit and excluded-date records as valid days at [acquire_phase2b_usgs_l0.py:449–468,563–568](scripts/v2/acquire_phase2b_usgs_l0.py#L449). The Stage 3A receipt also retains response pages while discarding the separately counted connection-attempt total at [acquire_stage3a_hydrology.py:682–689](scripts/v2/acquire_stage3a_hydrology.py#L682).

### R7-P1-02 — Roster, ancestry and development eligibility

| Synthetic challenge | Result |
|---|---:|
| Raw EEA roster | 1,960 |
| Eligible L2 sites | 725 |
| Previously used sites | 368 |
| Novel targets | **357** |
| Held sites per rotation | 73 |
| Distinct novel sentinels | **219** |
| Prior overlap | **0** |
| Installation candidates per rotation | 652 |
| Candidate union | 725 |
| Sealed-status/field combinations rejected | 16/16 |
| Unregistered panels | Rejected |
| Training-only power duplicate detection | Passed |
| Roster builder validation-file opens | **0** |
| Descriptor exporter validation-file opens | **0** |

The ancestry audit identified three exact and three near-duplicate profile pairs, including cross-calendar positive affine copies. Its documented sampling maximum is 512 buses per panel.

The standalone results are correct. The production integration defects remain open.

### R7-P1-03 — Freeze identity and blindness

The original `Round7_TierW_Probes.py::protocol()` challenge and additional adversarial checks confirmed:

- Metric preservation and canonical normalization.
- Duplicate `[t,t]` rejection.
- Physical-as-standardized substitution rejection on dual curves.
- Byte-identical predictions following hidden-response perturbation.
- Rejection of an internally consistent replacement with a mismatched external commitment.
- Rejection of conflicting explicit `log_n` under both size bases.
- Rejection of altered installation orders, held identities and partition commitments.

The original standardized positive-control fixture lacks `standardized_baseline_scale` and now raises an exception. Supplying both scales restored correct scoring.

The blind exporter independently produced distinct raw, nominal, supported and installation counts of **34, 24, 23 and 21**, respectively, with a correct missingness denominator of \(23\times80\).

### R7-P1-04 — Hazard regularization

| Model | \(P(b^*=1800)\) |
|---|---:|
| Registered Path A, alternating missingness | \(5.599\times10^{-13}\) |
| Common-size-prior Path A | **0.999999999886** |
| Automatic size-only hazard | 0.999740811 |
| Matched generic-ridge null | \(6.370\times10^{-24}\) |
| Independent `GenericRidge` | \(6.370\times10^{-24}\) |

The matched comparator was bit-identical to the independent reference. All nine frozen model records preserved `prior_mode` and `size_field`.

Eight edge-case scenarios completed with finite predictions and scores, including near-boundary, censored, single-parent and missing-feature configurations. The unmatched common-prior comparison remains the scientific issue.

### R7-P1-05 — Spectral guard

**Passed.**

| Challenge | Result |
|---|---|
| 24-node complete graph, requested three eigenpairs, returned one | Verified `evd` fallback |
| Returned basis | \(24\times24\) |
| Residual norm | \(3.20\times10^{-15}\) |
| `IndexError` | 0 |
| Actual \(N=2049\), above fallback maximum | Clean `RuntimeError` |
| Six-tributary tree, `k_max=5` | Split eigenspace rejected |
| Same tree, `k_max=6` | Six modes returned, energy \(6/61\) |

Production callers retain `k_max=None`.

## 5. P2 production readiness

| Item | Assessment |
|---|---|
| P2-01 Q3 denominators | Arithmetic passed across all 28 synthetic policy rows. Season and horizon-match diagnostics remain absent. |
| P2-02 Placement | Canonical MI and random remain limited to rotation zero. Matched comparisons are required. |
| P2-03 Representation | Effective rank agreed across paths. The `c_sigma` inconsistency blocks comparable structural forecasts. |
| P2-04 D4 | Four-anchor synthetic CPU enumeration passed. All 756 one-epoch fits and 36 aligned subset comparisons completed. |

The D4 rehearsal verified 252 fits per rotation, seven nonlinear heads, three budgets, three seeds and aligned D1/D3 controls. Each subset comparison contained 23 scores.

One additional Q3 reporting issue remains. A nonmonotone curve with errors `[0.30, 0.45]`, budgets `[1,3]`, threshold `0.40` and declared budget `3` reports both `underbudget_errors=1` and `earlier_only_errors=1`. No larger budget succeeds. Strict underbudget reporting must distinguish these reversals.

## 6. Execution recommendation

| Activity | Decision |
|---|---|
| Preserve accepted Round 7 results | **ACCEPT** |
| Patched Stage 3A multi-HUC OGC contract | **PASS** |
| Spectral short-return correction | **PASS** |
| Controlled lower-panel diagnostics | **BOUNDED GO**, subject to the existing approved scope |
| Definitive Stage 3B prediction freeze | **HOLD** |
| Stage 3C fresh L2 evaluation | **HOLD** |
| Production Option A CUDA sweep | **HOLD** |
| Phase 2D | **REMAIN SEALED** |

The decisive next verification is a synthetic end-to-end rehearsal through the actual producer, roster, descriptor, freeze and scoring entry points, demonstrating that the same approved station population, service definition, structural predictors and installation orders survive the complete sequence.

**Audit limitations.** All execution was offline and synthetic. No repository files were modified. The pre-existing workflow changes remained untouched. No network, SSH, scheduler, real sealed observations or production CUDA execution was used.

---

AUDIT_VERDICT: FAIL_BLOCKER  
OPEN_P0_COUNT: 1  
OPEN_P1_COUNT: 5