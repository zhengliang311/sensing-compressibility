# Round 15 — Independent Tier-L Forensic Audit

**Verdict — FAIL_HAS_P0**

All ten requested files were reviewed line-by-line against the seven binding Round 14 requirements, the exposure registry, the frozen adapter, the authorized DEV manifests and their producing implementations.

The primary scaling-transfer implementation and G3 accounting are substantially correct. The directed-mechanism inference and pre-discovery custody sequence contain blocking defects.

**Recommendation — Keep Tier 2 sealed. Correct the two P0 findings and resolve the seven P1 findings before Tier-W submission.**

## 1. Audit evidence and immutability

| Verification | Independent result |
|---|---|
| Current HEAD | `8a97776e` |
| Existing code, configuration, documentation and tests against `47bedea2` | 2,845 tracked files, **0 diff bytes** |
| Existing Stage 3B implementation against `745e96da` | No modifications |
| `phase2d_adapter.py` against `80c9343b` | **0 diff bytes** |
| Historical batches 001–014 | 593 tracked files, **0 diff bytes against HEAD** |
| Staged changes | None |
| Requested Round 15 additions | All ten present, currently untracked |
| Registry canonical digest | Exact match |
| Stage 3B canonical commitment | Exact match |
| Specification and document digests | Both exact matches |
| Five authorized DEV commitments | Passed |
| Saved LamaH report versus regenerated static inspection | Exact equality |
| Network, provider or sealed-data access during audit | None |

Two tracked workflow-state files have pre-existing changes, `workflow/loop_active.json` and `workflow/loop_state_code.json`. Neither belongs to the protected scientific implementation.

One historical distinction matters. The registry implementation and registry JSON received authorized changes between `80c9343b` and `47bedea2`. Their current versions match the latter baseline and the required registry digest. Round 15 has introduced no tracked changes to either.

The specification explicitly declares `access = sealed` and `release_id = phase2d_tier2_hydrology_v1`. No acquisition client or automatic provider request was found. Production evaluation has an explicitly granted staged-data reader, as required for future execution.

### Independent execution evidence

I executed the read-only specification checks, directly exercised the 26 test cases that require no filesystem fixtures, and ran the five-panel synthetic freeze/scoring computations in memory.

| Synthetic verification | Result |
|---|---:|
| Filesystem-independent test cases | 26/26 passed |
| Primary nominal/scored targets | 72/72 |
| Secondary nominal targets | 108 |
| G3 action rows | 3,780 |
| Escalated declarations | 181 |
| Complete-block queries | 90,720 |
| Usable synchronized bootstrap draws | 1,000/1,000 |
| Synthetic CONUS matched rewires | 25/25 |
| Entirely missing synthetic evaluation | Correct insufficient-support outcome |

The full pytest suite, filesystem-writing rehearsal, POSIX deployment and production archives were not executed under this read-only audit.

---

## 2. P0 — Blocking findings

### P0-01 — The Q1 empirical probability compares fundamentally different spectral operators

**Evidence:** [harness.py, lines 555–580, 623–641, 681–704](sensingcompress/v2/phase2d_tier2_hydrology_harness.py), [representation.py, lines 53–75, 267–276](sensingcompress/v2/representation.py), preregistration lines 55–59.

The downstream operator uses a Chung Laplacian with uniform restart probability 0.15 and complete restart at outlets. The matched rewires use ordinary symmetric normalized Laplacians without restart.

Consequently, the empirical rank measures changes in operator construction, stationary mass and connectivity alongside changes in routing.

**I reproduced this defect using the actual implementation.**

I extended the existing synthetic CONUS fixture by one isolated gauge and placed all standardized signal on that isolated gauge.

| Quantity | Result |
|---|---:|
| Minimum turnover across 25 rewires | 58.90% |
| Downstream Q1 | 0.023033 |
| Reversed Q1 | 0.017046 |
| Symmetric Q1 | 0 |
| All 25 matched-rewired Q1 values | 0 |
| Downstream empirical probability | **1/26** |
| Reversed empirical probability | **1/26** |

An isolated gauge has no physical propagation direction. Both orientations nevertheless satisfy the spectral significance criterion.

A second synthetic weighted forest with identical temporal signals at every gauge also produced \(p=1/26\) in both directions.

These experiments demonstrate failure of the Q1 inferential criterion. They do not establish that the entire directed-mechanism decision would pass.

#### The proposed CONUS zero-eigenspace collapse

The concern is scientifically justified, but the exact proposed collapse is not established.

The implementation assigns isolated vertices diagonal value 1. Therefore, with \(I\) isolated gauges, the undirected zero-eigenspace dimension is

\[
r=1127-I.
\]

The historical [CONUS DEV decomposition](workflow/03_diagnosis/batch_009_phase2c_stage3c_l2_eval_and_d4_sweep/results/stage3c_usgs_conus_service_divergence_decomposition.json), lines 162–163, 790–791 and 1418–1419, records 123, 102 and 108 singleton-component gauges across disjoint held rotations. Thus \(I\ge333\) and \(r\le794\).

| Condition | Consequence |
|---|---|
| \(I\le348\) | The zero-mode boundary forces the full-eigensolver fallback |
| \(I=349\) | Exactly 778 zero modes, without a forced zero-boundary tie |
| \(I\ge350\) | At least one positive mode enters the retained band |

Moreover, the DEV graph uses \(\exp(-d/50)\) weights. `_sparse_switch()` preserves ordinary degrees and the weight multiset, while individual weighted degrees can change. Consequently, the normalized zero-mode projectors can differ across seeds.

The assertion that all 25 seeds must produce identical Q1 values and 26 full eigensolves is unsupported.

**Required correction:** Use the same operator family, restart convention and spectral treatment for the observed graph and its matched null. Establish the actual nontrivial-component count from authorized DEV metadata. Preserve the existing 25-seed requirement and minimum turnover. Obtain a revised prospective ruling on the corrected Q1 comparison before discovery.

### P0-02 — Custody does not establish authorization before the custodian’s first outcome discovery

**Evidence:** [custody.py, lines 380–414](sensingcompress/v2/phase2d_tier2_hydrology_custody.py), [runner.py, lines 472–514 and 548–574](sensingcompress/v2/phase2d_tier2_hydrology_runner.py), preregistration lines 79–83.

The evaluation grant binds `authorized_inputs_ref` to a manifest already containing:

- Each panel’s outcome-file SHA-256.
- Complete station-level acquisition statuses.
- The staged observation-file identities.

Those quantities require the custodian to have discovered and acquired the outcomes already.

However, `first_outcome_access_at` is assigned when the scorer reserves its journal attempt. That timestamp necessarily follows preparation of the acquisition manifest.

The implementation therefore establishes the scorer’s first staged access. It cannot establish whether independent review, affirmative authorization and the complete joint freeze preceded the custodian’s earlier discovery.

Round 14 handled these activities separately through `t50283` and `t50297`.

**Required correction:** Bind an external pre-discovery authorization and custodian record to the completed joint freeze, approved roster and actual first discovery time. Require the resulting acquisition receipt before admitting evaluation. Provider acquisition should remain outside the offline scorer.

This is a prospective custody defect. I found no evidence that Round 15 actually accessed sealed observations.

---

## 3. P1 — Important corrections before submission

### P1-01 — Grant expiration can leave a readable evaluation without successful journal commitment

**Evidence:** `runner.py:574–583`, `custody.py:137–138,246–254,422–450`.

The scorer writes `evaluation.json`, changes it to `0444`, and only then calls `finish()`, where expiry is checked.

A long computation can produce a complete readable evaluation after grant expiry and subsequently receive a failed journal transition without a committed evaluation digest.

Enforce the publication deadline before exposing the output. Preserve any expired computation as a failed attempt pending independent review.

### P1-02 — LamaH redacted metadata lacks verified projection provenance

**Evidence:** `runner.py:287–322,498–513`, `tests:182–204`, [Batch 005 LamaH metadata provenance](workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/results/lamah_qc/meta_provenance_summary.json).

For LamaH, the runner replaces the staged metadata digest with the supplied `original_meta_sha256` before comparing against the DEV commitment.

The original digest and sanitized-file digest are individually checked, but the relationship between their contents is unverified.

The two historical QC variants have the same 874 gauges and contracted DAG, with different metadata and QC policies. The production-format test explicitly skips LamaH.

Require independent custodian verification that the sanitized projection preserves the original `aspub` roster order, graph, coordinates, drainage areas and remaining metadata, removing only `degimpact` and `degimpact_policy`.

The literal `degimpact` guard handles the project’s actual JSON and NumPy string representations correctly. The missing assurance concerns projection provenance.

### P1-03 — Product vintage and revision selection remain underspecified

**Evidence:** `spec.json:111–145`, `spec.py:323,339–340,372–385`, preregistration lines 29–35.

The product identifiers are fixed, but mutable USGS and Hub'Eau observation vintages lack a common prospective snapshot rule. Revision labels are counted without governing duplicate resolution.

I supplied equally ranked USGS observations of 10 and 30 ft³/s carrying different revision labels. The implementation returned **20 ft³/s equivalent**.

That median need not correspond to any published revision.

Freeze a provider snapshot or explicit revision-selection rule shared across overlapping USGS panels. Apply the existing quality-tier median within the selected vintage.

### P1-04 — CONUS basin assignments require an independently aligned DEV supplement

**Evidence:** `runner.py:51–63,306–308,368`, [acquire_stage3a_hydrology.py, lines 656–668 and 848–867](scripts/v2/acquire_stage3a_hydrology.py).

The DEV acquisition code obtains HUC metadata but omits it from the archived `meta.npz`. The preregistration correctly anticipates an external `huc2` supplement.

The runner checks its length and two-digit formatting. It cannot establish that each code belongs to the corresponding gauge. A reordered vector would silently alter spatial deletions.

Require a station-keyed DEV crosswalk and verify alignment before expensive model fitting. Also identify HUC-based reporting explicitly as geographic grouping when regulation classifications are unavailable.

### P1-05 — Missing training responses enter lag regressions as observed climatology

**Evidence:** `harness.py:445–468,504,526–547`, preregistration line 57.

`_standardized()` assigns zero to missing standardized observations. `_freeze_lags()` uses that same matrix for predictors and training responses.

For the lag-one regression, a missing response contributes zero to the numerator while its available predictor still contributes to the denominator.

The resulting slope is systematically pulled toward zero. The joint ridge has the analogous problem.

This is reachable. Batch 005 HUC05 records 897,329 valid training cells out of 901,437, leaving 4,108 missing cells.

Use observed-response masks in the training regressions, or prospectively specify and justify response imputation. The current document specifies zero imputation for missing features only.

### P1-06 — The last confirmed production runtime cannot import the new runner

**Evidence:** `runner.py:2,244–246`, CLI line 30, [Round 14 Scheduleurm receipt, line 31](workflow/03_diagnosis/batch_014_phase2d_tier1c_australia_eval/results/t50283_t50297_scheduleurm_summary.json).

The runner imports `hashlib.file_digest`, available from Python 3.11. The recorded GPU2 production environment used Python **3.10.14**.

Both CLI roles would fail at import on that environment.

The repository currently declares Python ≥3.11, so this is a deployment qualification gap. Reuse the existing streaming digest implementation in `receipts.py:37–42` or qualify the intended Python 3.11+ environment before granting access.

### P1-07 — CONUS-scale computational feasibility remains unqualified

**Evidence:** `harness.py:117–170,555–612`, `runner.py:328–369,383–450`, `placement.py:42–64`, `decoders.py:10–75`.

The synthetic rehearsal uses 26 gauges. Its execution success provides little information about the largest registered panel.

#### Directed evaluation cost

For CONUS, \(N=7780\), held count \(778\), and candidate capacity \(7002\).

| Operation | Count or size |
|---|---:|
| Directed-control budgets | 350, 700, 1,400, 2,100 |
| Operators after successful mixing | 29 |
| Dense graph-prior inversions | **28** |
| Initial spectral solves | 28 |
| Additional full spectral solves | Tie-dependent |
| D1 calls | 696 |
| One dense float64 matrix | 461.8 MiB |
| Frozen lag-gain matrices | Approximately 324 MiB |
| Archived LW and decoder matrices | Approximately 924 MiB |

The covariance-only control uses the existing LW matrix. It requires no graph-prior inversion.

The D1 implementation already contains an important exact optimization. It factors the selected covariance, groups missing patterns and solves missing-column Schur complements. It does **not** perform 696 × 731 independent full inversions.

I independently compared that implementation with direct observed-submatrix solves on a synthetic 110-input case containing mixed masks. Maximum absolute discrepancy was \(8.31\times10^{-14}\).

The approximate leading arithmetic is 37 TFLOP per full directed evaluation before additional full spectral fallbacks and missing-pattern costs. Twenty-six additional full eigensolves could increase that estimate to approximately 80 TFLOP. At an illustrative sustained 50 GFLOP/s, this corresponds to roughly 12–27 minutes before additional overhead. Different QC masks repeat the evaluation.

The numerical working set is several GiB. Operators are processed sequentially.

#### Freeze cost may dominate evaluation

G3 calibration executes seven prediction origins across three rotations and three layouts, using up to 25 empirical mask draws and a maximum budget of **4,901**.

With distinct, nearly complete masks, the mismatched-risk calculations alone can approach 315 TFLOP. The actual cost depends on mask duplication, covariance selection and hardware.

**Exact optimization opportunities**

- Compute symmetric graph inverses and spectra by weak component, merging eigenvalues globally with the registered fractional tie rule. The largest CONUS component has 2,253 gauges.
- Preserve the dense cross-component LW covariance contribution.
- Reuse graph operands across operational and QC evaluations.
- Reuse nested-prefix factorizations where the live-mask structure permits.

No available evidence establishes an inevitable out-of-memory failure. A representative DEV-scale timing and peak-memory qualification remains necessary before fixing the production grant duration.

---

## 4. P2 — Reporting and reproducibility

### P2-01 — Random placement uses a common seed across rotations

`runner.py:349–351` and `phase2a.py:127–139` initialize `default_rng(20261223)` separately for each candidate pool.

The same permutation positions are reused for equal-sized pools. The actual gauge orders differ because the held sets differ.

This is consistent with the existing placement routine and does not invalidate the comparison. Document the common-seed convention explicitly and avoid describing the three random layouts as independent seed replications.

### P2-02 — The historical Stage 3B byte anchor is not independently compared

`runner.py:525–528` verifies the granted staged archive digest. The untouched adapter separately enforces the exact canonical Stage 3B commitment.

The [Batch 008 archive ledger, line 15](workflow/03_diagnosis/batch_008_phase2c_stage3b_fixes_and_blind_freeze/results/stage3b_remote_artifact_sha256.txt) also records the original physical archive digest:

`26388a28c938c82a4a6ffb9af866bcf02bfd8e45a8485b7de642dffb89f2ade2`

The current checks allow a reserialized, canonically identical suite under a newly supplied byte anchor. The coefficients remain protected.

Compare against the existing historical byte receipt if exact original-archive identity is intended.

---

## 5. Verified protocol behavior

### Requirement 1 — Scope, hierarchy and deduplication

**Correct.** The US and French primary parents receive equal weight. HUC05 and Mississippi are nested sensitivities. The USGS alias implementation performs transitive reconciliation, preserves leading zeros and rejects duplicate physical roster entries.

Scheduled and observed gauge-date overlap diagnostics count each physical gauge-date once in the union. No pooled nested scientific score is introduced.

Hub'Eau correctly returns `unavailable_no_routing`. The one-year and eight-year lead gaps, Stage 3B familiarity, conditional status and stopping rule are disclosed.

### Requirement 2 — LamaH historical exposure

The clearance report’s quoted code and line references match the actual source files verbatim.

| Historical source | Reported lines | Verification |
|---|---|---|
| `audit_phase2b_lamah_ce.py` calendar prefix | 92–94 | Exact |
| Stream start | 99 | Exact |
| Post-cutoff consumption | 105–112 | Exact |
| DEV QC and discharge decoding | 117–126 | Exact |
| `materialize_phase2b_canaries.py` calendar | 37 | Exact |
| Metadata write | 68–69 | Exact |
| Prefix cutoff | 276–280 | Exact |
| Final-day stop | 290–291 | Exact |
| Reader invocation | 308 | Exact |
| Passive `degimpact` metadata | 349–351 | Exact |

Both reported source digests match. The archived QC audit confirms **230/230** dated members with `post_cutoff_payload_parsed = false`, 75 inventory-only members and 874 retained gauges from 882.

I also inspected the actual [Phase 2C QC materializer](scripts/v2/materialize_phase2c_controls.py), lines 204–225, 252–277 and 317–346. Its development cutoff precedes discharge and flag decoding.

The historical distinction between reading calendar prefixes and decoding observations is accurately stated. Tier-W clearance remains pending. The exclusion branch correctly removes LamaH through `excluded_unresolved_exposure`, and LamaH receives no deciding vote.

### Requirement 3 — Input contract

**Correct apart from P1-03.**

- Both 731-day calendars include their respective leap days.
- USGS, Hub'Eau and LamaH conversions are exact.
- Zero is valid. Negative values, sentinels and nonfinite values are missing.
- USGS priority, BACKWATER treatment, tied medians and clean masks agree with the historical implementation.
- Hub'Eau Bonne and LamaH strict masks apply to both input and target observations.
- Any transfer failure stops execution. Exactly 20% genuine absence is permitted. Greater absence stops execution.
- Input and held-target availability retain scheduled denominators separately.

### Requirement 4 — Level-1 zero-refit estimands

**Correct.** The production adapter uses the immutable canonical suite without refitting. The two-service, three-placement, two-tolerance, three-rotation design produces exactly 36 nominal targets per panel.

The CONUS positive grid is

`[1, 2, 5, 10, 20, 40, 350, 700, 1400, 2100, 3501, 4901]`.

Zero-anchor hits are separated, first crossings are unsmoothed, and no-hit probability is retained.

The implementation correctly computes

\[
L_{\rm joint}=L_{\rm event}+L_{\rm conditional\ budget}.
\]

Censored observations contribute zero conditional-budget loss. Both null comparisons, service-specific tables, equal-parent weighting and the stricter `replicated_both_parents` flag are implemented correctly.

### Requirement 5 — Additional mechanism checks

| Component | Verified behavior |
|---|---|
| Sparse switches | Degree, component, weight-multiset and distance-bin preservation |
| Mixing | All 25 seeds required, any failed seed removes the matched comparison |
| Directional margin | Common-service 1% improvement and maximum 1% deterioration on the other service |
| Empirical tail | With 25 seeds, passing requires zero null exceedances |
| Time of issue | No future downstream input |
| Joint causal ridge | One direction-agnostic regression per cell |
| Lag-one directionality | Separate upstream and reversed normalized regressions |
| Mainstem | Highest 5% held training SD, deterministic index tie-breaking |
| Drainage area | Inclusive Q75/Q25 thresholds, missing and nonpositive areas excluded |
| Flood and low flow | Inclusive Q95/Q10, NaNs excluded |
| LamaH regulation | Explicitly unavailable due to prohibited attribute |
| Bootstrap | 1,000 synchronized, year-stratified contiguous-block draws |
| Support | At least 366 valid days and 90% of scheduled held sites |
| Spatial deletion | Correct reduced site denominators with models and scales fixed |

The dedicated upstream-versus-reversed lag-one contrast satisfies the specified descriptive directionality comparison. The joint ridge itself receives no graph direction. Neither lagged result determines the registered instantaneous mechanism verdict.

### Requirement 6 — G3 operational accounting

**Correct.** All seven methods retain nominal and effective budgets, escalation indicators, declarations, abstentions, selected raw predictions and upper bounds.

The 36 queries per method reconcile exactly with ordinary and escalated declarations.

The calendar independently verified as 13 plus 11 complete-block starts, followed by an 11-day remainder. The primary horizon uses only the 24 complete blocks. The \(720/731\) and \(11/731\) weights and pooled 731-day stress horizon are present.

Absent declaration and achievability denominators yield undefined rates and infeasibility. Both required comparators must be feasible. Delete-one-origin stability is enforced. Rotation zero determines the independent service claim.

### Requirement 7 — Custody and DEV compatibility

The following mechanisms are correctly implemented on inspection:

- Cross-namespace rejection, including `phase2d_e1_australia_v1`.
- Hash-chain reconstruction and stale-head rejection.
- `O_CREAT | O_EXCL` journal locking.
- Durable `score_start` before numerical scoring.
- Strict staged-file `0444` and directory `0555` checks.
- Complete mandatory cohort verification.
- Separate freeze and evaluation CLI argument handling.
- Logged technical recovery restrictions.

The DEV NPZ writers agree with the expected calendar, matrix, mask, graph and coordinate structures.

The [Batch 008 roster summary](workflow/03_diagnosis/batch_008_phase2c_stage3b_fixes_and_blind_freeze/results/stage3b_roster_summary.json), lines 246–259 and 286–294, resolves the `fit.support.all()` concern.

| Panel | Eligible | Supported |
|---|---:|---:|
| USGS CONUS | 7,780 | 7,780 |
| USGS Mississippi | 2,508 | 2,508 |
| USGS HUC05 | 617 | 617 |
| Hub'Eau | 2,273 | 2,273 |
| LamaH-CE | 874 | 874 |

There is no demonstrated final-training support mismatch. The external metadata requirements, runtime qualification and custody defects remain as classified above.

## 6. Release decision

The primary scientific design is worth retaining. The immediate corrections should address the validity of the directed spectral comparison and establish the complete authorization chronology preceding custodian discovery.

The existing primary panels, adverse-result stopping rule, immutable Stage 3B coefficients, G3 criteria and sealed-data boundary should remain unchanged.

No repository files were edited, no remote jobs were submitted and no sealed observations were accessed.

```text
AUDIT_VERDICT: FAIL_HAS_P0
OPEN_P0_COUNT: 2
OPEN_P1_COUNT: 7
OPEN_P2_COUNT: 2
IMMUTABLE_FILES_UNTOUCHED: YES
SEALED_DATA_BOUNDARY_INTACT: YES
```