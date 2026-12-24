# Round 6 Tier-L Summary Re-Audit

**Verdict — PASS_NO_P0, with one remaining P1 finding and one numerical discrepancy.**

All 37 numerical discrepancies identified in the [prior audit](./workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/09_codex_results_audit.md) have been resolved. The revised summary introduces one minor rounding error and retains a D4 qualification overstatement.

## 1. Artifact integrity

| Verification | Result |
|---|---:|
| Result JSON files examined | 15/15 |
| SHA-256 matches | 15/15 |
| Manifest byte-count matches | 15/15 |
| Total result bytes | 1,658,639 |
| Finite numerical values | 46,306 |
| NaN / Inf | 0 |
| HPC receipt match | Exact |
| Terminal stage-progress matches | 2/2 |

## 2. Complete numerical reconciliation

All eight revised tables, comprising 56 data rows, were examined against the archived results and supporting local records.

| Summary section | Discrepancies |
|---|---:|
| §1 Status matrix | 0 |
| §2.1 Production L2 | 0 |
| §2.2 Sparse parity | 0 |
| §3.1 Mechanistic diagnostics | **1** |
| §3.2 Directed factorial | 0 |
| §3.3 Q3 decisions | 0 |
| §4.1 D4 diagnostics | 0 |
| §4.2 CUDA comparison | 0 |
| **Total** | **1** |

**New P2 — Incorrect FeederBW S climatology rounding.**

[Summary line 74](./workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/phase2c_prescale_hardening_summary.md#L74) reports rotation-zero `P2_phys` climatology as `8.93` kVA.

The [source JSON, line 934](./workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/results/mechanistic/mechanistic_feederbw_4ch_s_mean.json#L934) contains `8.92465246682552`, which rounds directly to **8.92 kVA**.

All positive-budget anchors reconcile.

## 3. Prior P1 findings

| Finding | Status | Independent verification |
|---|---|---|
| P1-01 | **Closed** | All five true-standardized CV pairs agree with the correct three-rotation means. |
| P1-02 | **Closed** | All 20 positive canonical anchors and five legacy starting values agree. |
| P1-03 | **Closed** | Floor hits reproduce at 30/45 → 16/45, with 12/45 censored under both grids. Synthetic slopes reproduce at 0.86907684 → 0.02016166. Remaining scaling evaluation is acknowledged. |
| P1-04 | **Closed** | All 42 factorial estimates and means agree. Decoder shares reproduce at 93.33%, 99.84% and 100.95%. Causal interpretation is appropriately qualified. |
| P1-05 | **Partially open** | Design differences, mask interpretation and fit-count projections are corrected. The overall D4 closure status remains overstated. |
| P1-06 | **Closed** | All 21 paths, 14 resolved registries, six incompatibilities and one unresolved registry reconcile. TAMU verification remains explicitly pending. |
| P1-07 | **Closed** | Qualification is correctly restricted to the measured synthetic single-pass configuration with dense spectral fallback. |

### Remaining P1-05 — D4 qualification status

[Summary line 23](./workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/phase2c_prescale_hardening_summary.md#L23) marks the complete D4 action **CLOSED**.

However, the [Round 5 triage decision, line 21](./workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/04_triage_decision.md#L21) and [ROADMAP.md, line 101](./workflow/ROADMAP.md#L101) explicitly require aligning the FeederBW canary to the grouped 28-sentinel split.

| Property | Archived CPU/CUDA canary | Grouped diagnostic |
|---|---:|---:|
| Sentinels | 20 | 28 |
| Scored observations | 58,960 | 81,537 |
| Epoch ceiling | 40 | 80 |
| Variants | 6 | 2 |

The revised §4.2 correctly distinguishes these experiments. The archived evidence still lacks the grouped canary qualification.

**Recommended correction:** Change the §1 D4 status to `PARTIALLY VERIFIED`, preserving the completed diagnostic and legacy-canary results while identifying grouped-canary alignment as outstanding.

## 4. Prior P2 findings

| Prior P2 item | Status |
|---|---|
| Strict LamaH reversal penalty, 24.5% | Closed |
| `K_phys_only` terminology | Closed |
| Selected/equal-weight RMSE and retention distinctions | Closed |
| PyTorch MiB units | Closed |
| CUDA numerical bounds and CPU speed qualification | Closed |
| Unescaped Markdown absolute-value expressions | **Open** |

The final formatting defect persists on line 23. Both `|P|` and `FeederBW-|P|` contain unescaped pipes, splitting the intended four-column row into eight cells.

Two additional minor terminology corrections are warranted.

- Line 19 names `CensoredAFTModel`. The implemented class is [`CensoredAFTScalingModel`](./sensingcompress/v2/scaling_protocol.py#L292). The 98-test count covers the three-file Round 6 suite.
- Line 21's `F3_epa_hist_2024_*` shorthand omits `F3_epa_hist_ca_2024_N103`, correctly identified in §5.

These are excluded from the numerical discrepancy count.

## 5. Confirmed results and limitations

Independent recomputation confirms all 33 production-stage measurements, 288/288 sparse-parity Q3 decisions, 60 block-deletion results, 27 D4 diagnostic fits, 72 CPU/CUDA comparison fits and all 12 GPU-hour projections.

The maximum absolute CUDA-versus-CPU mean RMSE differences are `8.60723253e-8` and `8.13473704e-7`. The revised upper bound is valid.

All EPA intersections, cross-scale overlaps and PeMS inventory counts reconcile. The archived isolation flags indicate no sealed-payload access. Independent remote access traces and underlying individual rewiring draws remain unavailable.

The audit was exclusively local and read-only. No files were modified, remote servers contacted or experiments launched.

**Final disposition:** Retain the Round 6 execution results. Correct the single rounding error, repair the Markdown row and narrow the D4 qualification status before declaring complete P1 closure.

AUDIT_VERDICT: PASS_NO_P0  
TABLE_DISCREPANCY_COUNT: 1  
OPEN_P1_COUNT: 1