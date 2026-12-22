# Independent Tier-L Forensic Audit — Round 3 / Phase 2A

**Commit:** `0849d3c88fd83735343b22eeb03fff209a8e8d12`  
**Batch:** `batch_003_phase2a_real_canaries_and_decoupled_cv`

**Overall assessment:** The Phase 2A canaries pass the execution-integrity audit. All five numerical tables reconcile. Three important findings affect methodological consistency and scientific interpretation.

## 1. Independent verification results

| Verification | Result |
|---|---:|
| Phase 2A synthetic tests | 12/12 passed |
| Round 1 synthetic tests | 29/29 passed |
| Round 2 synthetic tests | 37/37 passed |
| **Total synthetic pytest** | **78 passed, 17 real-data cases deselected** |
| Pulled artifacts | 41 files, 1,456,636 bytes |
| JSON SHA-256 digests recomputed | 38/38 |
| Receipt digest comparisons | 30/30 passed, 28 distinct files |
| JSON scalar values inspected | 82,662 |
| Numeric values checked | 69,276 |
| NaN / Inf values | **0 / 0** |
| Stage C scientific fields reconstructed | 11,058/11,058 matched |
| Fit and score resource fields reconciled | 521/521 |
| Summary table body cells | **175/175 matched** |
| Placement orders | 49/49 passed |
| Ordered sensor entries | 48,904 checked |
| Deployment prefixes | 294/294 passed |
| Sentinel intersections | **0** |
| Capacity-capping violations | **0** |
| Restart drift | **0 fields on all three panels** |

Pytest exited successfully in 40.90 seconds. Synthetic scratch directories were redirected outside the repository. No real-data computation or repository modification occurred.

## 2. Leakage and mathematical integrity

### Data boundaries — PASS

- **WebTRIS:** January 1–February 11 training eligibility, February 12–March 3 validation restricted to frozen IDs. Mixed-file rows are filtered by date bytes before observation parsing. March 4 onward is excluded. `scripts/v2/materialize_phase2a_canaries.py:87–100,145–166`.
- **PeMS:** April 13–26 training and April 27–May 3 validation. Daily paths are checked before opening. Both panels share the training-selected published-flow cohort. Directed mainline edges and reciprocal cross-freeway proximity edges are constructed separately from the symmetric graph. `materialize_phase2a_canaries.py:33–64,104–123,169–200`.
- **Stage isolation:** Stage A opens training and metadata only. Stage B verifies the forecast receipt before accessing validation. Stage C verifies both receipts and the Stage B digest before export. `scripts/v2/run_phase2a_canaries.py:27–58,69–93,97–115` and `receipts.py:66–97`.

**No locked-test observation leakage was identified.**

### Fix Cycle 1 — PASS with qualifications

Observed-cell scaling, 5% minimum coverage, supported-only weight selection and explicit propagation of training means and scales are correctly implemented.

At a fixed chronological cutoff, all four computations use the appropriate training prefix. Synthetic probes confirmed finite outputs for entirely missing, singleton and sparsely observed columns under the materializer-generated masks.

Evidence: `data_loading.py:85–105`, `phase2a.py:33–77`, `representation.py:132–143,194–215`.

## 3. Round 2 closure

| Requirement | Assessment | Evidence |
|---|---|---|
| P1-1 Rank-safe QR | Closed | `placement.py:309–332` |
| P1-2 Extended receipts | Closed | `receipts.py:58–97` |
| P1-3 Supported-only energy | Closed | `representation.py:229–272` |
| P1-4 Decoupled chronological CV | Implemented, qualification below | `placement.py:172–218` |
| Fifth causal D4 variant | Closed | `transformer_d4.py:48–61,115–118,125–139` |

All 21 covariance-grid records and six selected covariance decisions reconcile. `Cov(0.50)` and raw precision participate in selection. Normalized precision remains an excluded ablation.

The spatial-only D4 mutation test passed for past observations, future observations, unretained targets and masked current measurements.

## 4. Independent numerical reconciliation

| Panel | Supported | Decoder | Placement | Restart changes |
|---|---:|---|---|---:|
| M25 | 743/743 | LW | Cov(0.15) | 0 |
| PeMS aspub | 2,291/2,291 | Cov(0.15) | LW | 0 |
| PeMS obs100 | 1,107/2,291 | Cov(0.15) | Cov(0.15) | 0 |

Additional independent reconstruction confirmed:

- All **114 rotation summaries**, including equal-weight and pooled observed-cell RMSE.
- All **18 calibration factors, 54 forecast curves, 216 threshold decisions and 108 layout decisions**.
- All **144 geographic-outage records** across four design and four evaluation disks.
- All **15 D4 results** against their SSE, observed-cell counts, matched parameter counts and D1 comparators.
- OBS100 capacities `[1006, 982, 1001]`, including all 30 capped deployment prefixes.

The reported M25 D4 full-versus-spatial-only difference at 372 sensors is correct at **−6.6407 RMSE**.

## 5. Severity-tagged findings

### P0 — None

No blocking leakage, receipt enforcement failure, invalid deployment or discrepancy in the current Phase 2A numerical tables was found.

### P1-1 — Incorrect historical decoder attribution

`phase2a_summary.md:75` attributes the M25 improvement from 53.32 to 22.78 to switching from Cov(0.40) to LW.

Round 2 already selected **LW with weight 0.00**.

Evidence: `batch_002_mechanism_and_engineering_hardening/results/round2_results.json:441–456` and `round2_summary.md:168,176`.

The comparison also changes cohort membership, sentinel selection and budget from 368/735 to 372/743. Both RMSE values are supported. The claimed decoder-switch explanation is unsupported and should be removed.

### P1-2 — Inner-CV and final P2_std objectives differ

`placement.py:191–198` assigns target weight to every varying column. Final placement uses the stricter training-support mask in `phase2a.py:94–95`.

A synthetic counterexample with a varying station reporting 5/101 observations changed the first selected sensor from index 0 to index 1 under the two objectives.

Use the same fold-specific support mask for both objectives. Installation eligibility remains correctly enforced.

### P1-3 — Pre-fix forensic trace references a different window

`obs100_forensic_before_fix.md:11–12` attributes layer selection to the energy trace over `[1007:1344]`.

The sealed OBS100 selection stops are `[758,1010,1263,1516]`, implying a weight-selection holdout of **`[758:1010]`**.

Evidence: OBS100 `chosen_parameters.json:219–224` and `phase2a.py:48–54,221–230`. The cutoff calculation was unchanged between `43b877ce` and `0849d3c8`.

The reported 99.46% trace contribution supports the proposed failure mechanism, but cannot establish the actual selection outcome without matching the original window.

### P2 — Minor findings

1. **Statistical wording.** Observed-cell variance divides by the observation count. Unbiasedness under sparse missingness is unproven. `obs100_forensic_before_fix.md:15`, `data_loading.py:85–95`.
2. **Retrospective fold boundaries.** Cutoffs depend on reporting availability throughout the training window. Prefix statistics remain isolated once those cutoffs are fixed. `phase2a.py:221–230`.
3. **Mixed-unit aggregate.** The three-panel RMSE mean combines vehicles per 15 minutes and vehicles per 5 minutes. Its arithmetic is correct, but its physical interpretation is limited. `phase2a_summary.md:41–47`, `materialize_phase2a_canaries.py:133`.
4. **Round 2 reporting compatibility.** The shared D4 variant list now produces 15 runs, while the legacy summary still states 12. `transformer_d4.py:14`, `run_round2_hardening.py:465–466,935`.
5. **NaN contract.** `fit_window()` trusts its supplied mask. An inconsistent mask marking NaN as observed produces a NaN mean. The actual materializer supplies finite-value masks correctly. `data_loading.py:85–95`, `materialize_phase2a_canaries.py:129–142`.

## 6. Verification limitations

The nine NPZ splits and three PKL checkpoints remain on HPC. Their digests are recorded but could not be independently recomputed locally.

Ten JSON files have no direct receipt digest, comprising the materialization summary, three scientific exports, three resource exports and three restart reports. Scientific exports were independently reconstructed from receipt-bound inputs. Restart results were inspected as recorded; no real-data replay was performed.

The four modified statistical APIs preserve their legacy default behavior in the inspected code and synthetic suite. Full empirical compatibility across the 17 excluded real-data tests remains unverified.

**Recommendation:** Retain the Phase 2A numerical results. Correct the historical attribution and forensic window description, and align the P2_std inner-CV objective before further comparative experiments.

AUDIT_VERDICT: PASS_NO_P0