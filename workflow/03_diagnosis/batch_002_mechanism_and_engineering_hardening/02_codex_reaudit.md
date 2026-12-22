# Independent Forensic Re-Audit — Round 2, Fix Cycle 1

**Both P0 findings, both P1 findings and all three original P2 findings are closed within the prescribed fix scope.** One additional minor wording issue remains. No numerical or deployment blocker was identified.

## 1. P0-2 — Training-only input support

**CLOSED.** The implementation correctly requires at least two finite training observations and an observed standard deviation greater than \(10^{-12}\).

Independent verification covered 150 deployable placement orders containing 78,341 ranked selections. Every selection satisfied the support rule. Original sentinel populations were preserved, including observed targets without training support.

Capacity capping is exact. Duplicate achieved budgets receive a single weight in curve aggregation.

### PeMS observed-only diagnostic

All 54 diagnostic RMSE values were independently reproduced using direct conditional solves. Maximum absolute discrepancy was \(8.53\times10^{-14}\).

| Rotation | Requested | Effective | Guarded primary | Unguarded | Suppression only |
|---|---:|---:|---:|---:|---:|
| 0 | 472 | 312 | **19.0822** | 38.7379 | 21.4685 |
| 1 | 472 | 311 | **19.8741** | 78.2394 | 21.1365 |
| 2 | 472 | 309 | **22.2321** | 183.3770 | 24.7938 |

The guarded primary fit selected covariance weight 0.15. Both controls retained 0.40. At this budget, the primary and suppression-only policies use identical supported sensor sets. The remaining performance difference reflects covariance refitting.

The original adverse evidence is honestly preserved.

Evidence — `sensingcompress/v2/data_loading.py:90–96`, `decoders.py:204–237`, `placement.py:219–236`, `scripts/v2/run_round2_hardening.py:75–107,125–155,416–438,605–629`, `results/pems_support_diagnostic.csv:7,13,19`.

## 2. P0-1 — Prospective cutoff-only cohort

**CLOSED for the requested EPA observation-date cutoff.**

Independent reconstruction from the 2018–2021 annual source files confirmed:

- Exactly **1,160 eligible sites**, with 687 historical members, 473 additions and two exclusions.
- Zero discrepancies in selected IDs, coordinates, training observations or masks.
- All **9,280 directed Gaussian k-NN edges**, with maximum weight discrepancy \(2.22\times10^{-16}\).
- No 2022–2024 observations used for membership or graph construction.
- All 206 selected sites lacking 2022 observations remained in the prospective cohort.

### Independently reproduced EPA parity

| Metric | Historical | Prospective |
|---|---:|---:|
| Sites | 689 | 1,160 |
| Sentinels | 69 | 116 |
| Adaptive bandwidth | 523 | 921 |
| Adaptive retention | 0.93592 | 0.91792 |
| Equal-weight retention | 0.93362 | 0.92152 |
| P2 physical RMSE | 3.63685 | 3.92195 |
| P2 standardized RMSE | **3.47882** | **3.85813** |
| MI RMSE | 3.73379 | 3.95110 |
| Legacy QR RMSE | 3.87213 | 4.05506 |
| Random RMSE | 3.78788 | 4.06483 |

All 60 parity rows reproduced through direct conditional solves. Maximum absolute RMSE discrepancy was \(3.55\times10^{-15}\).

The summary correctly identifies the different populations and sentinel draws. Historical M25 and EPA membership limitations remain explicitly disclosed.

Evidence — `scripts/v2/materialize_dev_splits.py:259–317,360–371,440–445`, `scripts/v2/run_round2_hardening.py:571–603,634–648`, `results/prospective_cutoff_parity.csv:2–61`, `results/round2_summary.md:33–42,176`.

## 3. P1 — Manifest and receipt integrity

| Verification | Independent result |
|---|---:|
| Materialized panels | 6/6 |
| NPZ files listed | 18/18 |
| Exact split SHA-256 matches | 18/18 |
| Sealed artifact matches | 168/168 |
| Validation-score receipt binding | Pass |
| Changed parameter metadata rejected | Pass |
| Changed L1 profile rejected | Pass |
| Changed audit metadata rejected | Pass |

**P1-1 and P1-2 CLOSED.**

Stage C verifies the receipt and every sealed digest before exporting. The negative test genuinely changes file bytes, requires the SHA-256-specific `ValueError`, and confirms that aggregation produced no output. Independent in-memory substitutions also failed as required.

Evidence — `scripts/v2/materialize_dev_splits.py:416–457`, `scripts/v2/run_round2_hardening.py:497–520,955–981`, `tests/test_v2_round2_hardening.py:25–31,475–491`, `results/sealed_forecast_receipt.json:173–178`.

## 4. P2 — Numerical consistency and protected directories

All three original findings are closed.

| Item | Result |
|---|---|
| Historical EPA Laplacian maximum absolute difference | **0.0** |
| Prospective EPA Laplacian maximum absolute difference | **0.0** |
| EPA abstention wording | Correct |
| PeMS population wording | Correct |
| Protected directories against `ab1b04cb` | **Zero detected changes** |
| Round 1 runner | Unchanged |

The three attainable EPA layout decisions share threshold 0.50. PeMS contains 673 sites, 68 sentinels and 605 installation candidates before input-support filtering.

Evidence — `sensingcompress/v2/representation.py:12–16,188–199`, `scripts/v2/run_round2_hardening.py:79–100`, `results/round2_summary.md:67,93`, `results/decisions.csv:422–433`.

## 5. Complete raw ledger and pytest

| Verification | Independent result |
|---|---:|
| CSV files | **28/28** |
| Data rows | **6,581/6,581** |
| CSV fields compared against JSON | **101,695** |
| Field discrepancies | **0** |
| NaN / Inf | **0 / 0** |
| Semantically undefined fields | 1,607 |
| Stage B records reconciled | 5,058 |
| Curve-summary families recomputed | 8/8 |
| Feasibility decisions | 720/720 |
| Layout choices | 360/360 |
| Decision-risk summaries | 120/120 |
| Markdown numerical tables | 11/11 |
| Round 1 pytest | 41 passed |
| Round 2 pytest | 42 passed |
| **Combined pytest** | **83/83 passed in 39.40 s** |
| Pytest exit code | **0** |

The exact requested pytest command was executed with bytecode generation and pytest caching disabled.

All six representation records reconciled. Independent rescoring of the twelve D4 checkpoints with different batch boundaries produced a maximum RMSE difference of \(4.71\times10^{-9}\).

The execution record reports an end-to-end wall time of **380.99289 seconds**, exit 0, satisfying the 480-second requirement. Both recorded restart stages exited successfully. The exported D4 timing and L1 peak memory reconcile at 14.780374 seconds and 933.042969 MiB.

Evidence — `results/execution.json:17–80`, `results/round2_results.json`, `results/l1_profile.csv:2–10`, `results/d4_smoke.csv:2–13`.

## 6. Remaining findings and limitations

**P0 — None.**

**P1 — None.**

**P2-1 — EPA source-vintage wording.** The opening summary describes records as available through 2021. All 2,948,071 accepted 2021 source records carry last-change dates between May 2024 and April 2026. The annual extraction selects observation dates without specifying a historical release vintage.

This establishes a retrospective measurement-date cutoff. The metadata cannot establish contemporaneous availability or determine whether individual measurements changed.

Replace “records available through 2021” with “observations dated 2018–2021” when describing prospective selection.

Evidence — `results/round2_summary.md:3`, `scripts/v2/run_round2_hardening.py:782–783`, `scripts/epa_fetch_us_multiyear.py:62–98`, `sensingcompress/data/loaders/epa_aqs.py:59–81`.

The original end-to-end execution and pre-restart exports were not regenerated during this read-only audit. The recorded claim of 101,647 unchanged non-runtime fields therefore remains historical execution evidence. The current exported ledger was independently reconciled in full.

Historical M25 membership still requires cutoff-only construction before prospective Phase 2 deployment.

## Final decision

Accept Fix Cycle 1 as verified Round 2 development evidence. The remaining wording correction is nonblocking.

No persistent repository files were modified, no locked final-test observations were opened, and no remote computation was launched.

AUDIT_VERDICT: PASS_NO_P0