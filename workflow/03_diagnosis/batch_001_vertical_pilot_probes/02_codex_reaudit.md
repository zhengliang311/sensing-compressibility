# Independent forensic re-audit — Round 1, Fix Cycle 1

**The three production data-isolation blockers are closed. Independent Q3 calibration is correct. One newly identified P1 mathematical defect affects M25 representation, placement and downstream comparisons.**

I recommend correcting that defect before treating the pilot as the definitive scientific baseline for scale-out.

The audit was conducted locally and read-only. No project files were modified, no remote jobs were launched, and no locked-test signals were evaluated.

## 1. P0 closure — Physical data isolation

| Previous finding | Re-audit conclusion |
|---|---|
| P0-1 — WebTRIS mixed-period reads | **Closed** in production loading |
| P0-2 — Eager pickle correlation buffers | **Closed** |
| P0-3 — EPA full-period centering | **Closed** |
| P0-4 — Historical TAMU exploratory access | Preserved as a disclosed historical exception |
| Elevated P0 — Asymmetric Q3 calibration | **Closed** |

### Physical file verification

All **12/12 SHA-256 digests** match `data/v2_splits/manifest.json:3–14` exactly.

I inspected every NPZ key, metadata value, timestamp sequence, observation mask and physical adjacency matrix.

| Dataset | Training period | Rows | Validation period | Rows | Locked boundary |
|---|---|---:|---|---:|---|
| M25 | 2024-01-01 – 02-11 | 4,032 | 02-12 – 03-03 | 2,016 | 2024-03-04 |
| TAMU | 2016-01-01 – 06-30 | 4,368 | 07-01 – 09-30 | 2,208 | 2016-10-01 |
| EPA | 2018–2021 | 1,461 | 2022 | 365 | 2023-01-01 |
| PeMS | 2026-04-13 – 04-26 | 4,032 | 04-27 – 05-03 | 2,016 | 2026-05-04 |

Every timestamp matches its expected sampling grid. There are zero cross-window dates, zero `W_corr` arrays, zero full-period centering statistics and zero locked-test signal arrays.

Independent runtime file-access tracing confirmed that all four training loaders open exclusively `meta.npz` and `train.npz`. Validation loaders open exclusively `val.npz`.

I additionally reconstructed EPA observations from the five development-period annual daily files. All **689/689 site trajectories**, comprising **988,203 observed values**, matched exactly.

The standalone WebTRIS materializer still scans mixed-period gzip reports during preparation, as explicitly permitted by the revised specification. The production pilot has no corresponding access path.

**Evidence:** `materialize_dev_splits.py:43–115,156–176,196–230`, `data_loading.py:71–103`, `tests/test_v2_vertical_pilot.py:21–78,262–313`.

### Execution ordering

For each panel, `prepare()` completes covariance selection, decoder tuning, placement rankings, fault-resilient rankings, D3 ridge fitting and Q3 forecasting before validation opens.

**Pass.** `run_vertical_pilot_probes.py:49–103,416–426`, `data_loading.py:98–103`.

The P0-4, P1-6 and P1-7 disclosures remain accurate in `pilot_summary.md:88–95`.

Independent examination of all 21 PeMS development days reproduced the reported zero-observation coverage counts.

- Training — 1,345,150/2,713,536 cells, **49.57%**.
- Validation — 446,457/1,356,768 cells, **32.91%**.

All published flow values matched the materialized signals within \(4.55\times10^{-13}\).

## 2. Scientific verification

### Q1–Q2 — Adaptive representation

The 12-candidate optimization, fixed inner bandwidth, entropy adjustment and chronological training split are implemented correctly. Independent reconstruction reproduced all four selected weights and reported validation comparisons.

| Dataset | Inner target K | Adaptive | Equal | Gain, percentage points |
|---|---:|---:|---:|---:|
| M25 | 48 | 0.939060 | 0.928652 | +1.041 |
| TAMU | 193 | 0.970211 | 0.962283 | +0.793 |
| EPA | 528 | 0.935922 | 0.933619 | +0.230 |
| PeMS | 78 | 0.932036 | 0.931562 | +0.047 |

**The reported 4/4 win is genuine.** It survives the M25 correction diagnostic described below.

`representation.py:90–119,146–189`, `q1_q2_representation.csv:2–5`.

### P1-8 — Constant training blocks generate spurious stability edges

**This is the principal new finding.**

`representation.py:10–13,31–34,79–83`

M25 contains entire site-blocks with no observations. Carry-forward makes their signals exactly constant.

Subtracting the floating-point mean occasionally leaves tiny residuals. `_unit_columns()` normalizes these residuals to unit length, creating artificial Pearson correlations. The stability layer subsequently assigns persistence weight to these edges.

I confirmed this on the actual M25 inputs.

| Quantity | Inner fit | Full training |
|---|---:|---:|
| Completely unobserved constant site-blocks | 13 | 10 |
| Affected undirected persistence weights | 94 | 70 |
| Edges disappearing after correction | 87 | 63 |

I independently excluded constant columns from blockwise correlation calculations in memory and recomputed the affected comparisons.

| M25 result | Archived | Correction diagnostic |
|---|---:|---:|
| Adaptive bandwidth | 34 | 33 |
| Adaptive retention | 0.939060 | 0.938290 |
| Equal retention | 0.928652 | 0.928123 |
| D3 wins against D1 | 6/11 | 5/11 |
| Legacy D1 mean sentinel RMSE | 59.692 | 60.142 |

At 221 sensors, the comparison actually reverses.

| Decoder | Archived RMSE | Correction diagnostic |
|---|---:|---:|
| D1 | 52.841 | **52.236** |
| D3 | **52.580** | 53.555 |

Legacy QR selection changes at every M25 budget, including 22 substitutions at 372 sensors and 21 at 492 sensors.

The changed legacy comparator also alters Pareto membership in **14/33** matched sentinel comparisons at 30% outage. The three budget-mean frontiers remain unchanged.

**Required correction:** Explicitly zero exactly constant columns before correlation normalization, add a regression test using completely missing training blocks, and regenerate the affected M25 results.

The current Gaussian layer test does not exercise this condition.

`tests/test_v2_vertical_pilot.py:122–137`, `placement.py:219–235`, `q4_decoder_comparison.csv:62–71`.

### Q3 — Independent pre-deployment forecasting

**Pass.** All twelve calibration factors were independently reproduced using direct conditional reconstruction and posterior-variance calculations, with maximum absolute discrepancy \(3.20\times10^{-14}\).

The graph and LW priors use separate theoretical denominators and the same deployed D1 reconstruction target. LW self-calibration remains a separate diagnostic.

All 2,520 forecast values reproduced within \(1.70\times10^{-12}\). Training uptime weighting is correct.

| Dataset | Graph κ | LW κ | Graph curve RMSE | LW curve RMSE |
|---|---:|---:|---:|---:|
| M25 | 1.298571 | 1.298571 | 11.654 | 11.654 |
| TAMU | 1.417826 | 1.417826 | 0.42831 | 0.42831 |
| EPA | 0.670452 | 1.040135 | 0.44397 | **0.20846** |
| PeMS | 0.645008 | 1.564093 | 6.3441 | **4.9769** |

The negative finding is scientifically important and accurately reported. Under P2 sentinel evaluation, the graph prior records **zero wins, two ties and two losses** against independently calibrated LW.

`prior_forecast.py:9–84`, `run_vertical_pilot_probes.py:64–70,99–100`, `pilot_summary.md:18–40`.

### Q4 — Covariance fusion and decoders

The trace-matched precision fusion is mathematically correct.

\[
P_{\mathrm{fused}}
=(1-w)P+
w\frac{\operatorname{tr}(P)}
{\operatorname{tr}(L+\beta I)}(L+\beta I).
\]

Independent reconstruction of all **76 covariance CV scores** reproduced the selected models.

| Dataset | Pure LW MSE | Best graph-fusion MSE | Winner |
|---|---:|---:|---|
| M25 | 1936.918 | 1967.760 | LW |
| TAMU | 5.19500 | 5.35421 | LW |
| EPA | 29.7941 | 26.2486 | Precision |
| PeMS | 1669.951 | 1493.463 | Covariance |

D3 correctly divides its Gram and cross-product matrices by the number of usable training rows. Its retained-site lag construction and target-space graph smoothing are causal.

All **24 D2 and 60 D3** inner-CV scores matched independent restricted-system solutions within \(2.51\times10^{-13}\) relative error.

All four D2 selections reach the expanded grid's lower endpoint of \(10^{-6}\). All four D3 selections activate positive graph smoothing.

The archived D3 result of 8/29 wins is accurate for the existing implementation. The constant-block correction diagnostic reduces it to 7/29.

`placement.py:54–114`, `decoders.py:69–104,134–183,186–224`, `pilot_summary.md:55–67`.

### Q5 — Accuracy–resilience frontier

**The outage calculations are correct conditional on the supplied placements.**

Independent direct reconstruction reproduced all 264 normal-service and 30%-outage sentinel RMSE values, including 1,320 random-outage realizations. Maximum discrepancy was \(3.14\times10^{-11}\).

| Assumed failure probability | Normal | Random 30% | High leverage 30% | Geographic 30% |
|---:|---:|---:|---:|---:|
| 0.00 | **55.498** | **57.086** | 58.234 | **67.217** |
| 0.05 | 56.340 | 57.764 | **57.744** | 67.446 |
| 0.10 | 56.932 | 58.050 | 57.900 | 68.397 |
| 0.20 | 57.209 | 57.978 | 58.563 | 68.632 |
| 0.35 | 58.330 | 58.940 | 59.060 | 69.197 |

The budget-mean Pareto frontiers reproduce exactly.

- Random outages — \(p=0\).
- High-leverage outages — \(p=0,0.05\).
- Geographic outages — \(p=0\).

P4 at \(p=0.20\) reduces mean degradation in all three scenarios while achieving lower absolute post-outage RMSE in none.

`run_vertical_pilot_probes.py:190–236,328–363`, `pilot_summary.md:69–86`.

## 3. Full ledger verification

| Ledger | Expected | Verified |
|---|---:|---:|
| Q1–Q2 representation | 4 | 4 |
| Q3 forecasting | 2,520 | 2,520 |
| Q4 placement | 840 | 840 |
| Q4 decoders | 348 | 348 |
| Q5 resilience | 2,376 | 2,376 |
| **Total** | **6,088** | **6,088** |

- **116,136/116,136** CSV fields match JSON exactly.
- **82,657/82,657** JSON numerical entries are finite.
- **288/288** forecast curves reproduce their reported error metrics.
- **396/396** matched outage groups reproduce their Pareto classifications.
- All six Markdown tables agree at displayed precision.
- **7/7** HTML deliverable links resolve correctly.
- No missing or duplicated experimental combinations were identified.

The recorded pilot wall time is 207.1797423 seconds with exit code 0. These are preserved execution records. I did not rerun the output-writing pilot.

`pilot_results.json:133112–133118`, `pilot_report.html:2–15`.

## 4. Independent pytest execution

Executed exactly as requested.

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python -m pytest -v tests/test_v2_vertical_pilot.py -p no:cacheprovider
```

**40 passed in 2.70 seconds. Exit code 0.**

Python 3.13.12, pytest 9.0.3.

## 5. Remaining P2 items and limitations

- **P2 — Report wording.** `pilot_summary.md:3` describes all tables as fixed-sentinel physical-unit results. Q1–Q2 use dimensionless, full-network standardized energy retention. Narrow that introductory statement to the service comparisons. `representation.py:175–189`.
- **P2 — Numerical roundoff.** Seventy-five zero-outage random rows contain degradation of at most \(1.42\times10^{-14}\) in magnitude from averaging identical MSE values. No Pareto classifications change. `run_vertical_pilot_probes.py:138–147,219–224`.
- **P2 — Performance target.** TAMU and EPA weight searches took 3.022 and 1.554 seconds, exceeding the individual 1.5-second target. Overall runtime satisfies the 300-second requirement. `pilot_results.json:828–830,1216–1218`.
- **Existing scientific limitations.** Historical panel screening, provider-estimated PeMS flows and the earlier TAMU access exception remain correctly disclosed. M25 validation also contains 192 completely unobserved timestamps. Excluding those timestamps in a sensitivity calculation preserves the adaptive retention win, 0.938280 versus 0.927500.

## 6. Final decision

**No active P0 blocker remains.** The physical isolation and calibration repairs withstand independent examination.

The newly identified P1 stability-layer defect is consequential enough to warrant a focused M25 correction before scale-out. The adaptive representation's 4/4 advantage and the negative Q3 graph-attribution finding both survive scrutiny. The exact decoder win count and several budget-specific resilience comparisons require revision.

All correction diagnostics were performed in memory. The archived pilot results remain unchanged.

AUDIT_VERDICT: PASS_NO_P0