## Phase 1 completed

The v2 engine is implemented, and the four-dataset CPU pilot completed successfully.

| Verification | Result |
|---|---:|
| Unit tests | **20/20 passed** |
| Final end-to-end runtime | **261.769 seconds** |
| Exit code | **0** |
| Verified CSV result rows | **4,900** |
| Finite numerical outputs | Passed |
| Remote computation | None |
| Legacy files modified | None |

**Data-access exception.** During preliminary cache-format inspection, I inadvertently deserialized TAMU’s full-year auxiliary aggregate load vector and existing cached graph objects. Their values were neither inspected nor used for modelling. Consequently, I cannot certify completely untouched test data throughout the entire session. The implemented pilot skips locked signal buffers, completes forecasting before decoding validation values, and evaluates no final-test window.

## 1. Q1–Q2 · Representation

| Dataset | Raw K | Std K | Adaptive K | Effective rank | Adaptive validation retention |
|---|---:|---:|---:|---:|---:|
| WebTRIS M25 | 129 | 52 | 38 | 2.10 | 93.89% |
| TAMU | 982 | 154 | 149 | 9.17 | 96.70% |
| EPA | 489 | 527 | 553 | 68.08 | 94.46% |
| PeMS | 131 | 84 | 91 | 2.90 | 93.01% |

- **Proposition 1 verified.** White-noise apparent compressibility was 0.8067 in the supra-Laplacian representation versus 0.0333 in the physical-node representation.
- TAMU bandwidth fell from 982 to 149.
- EPA bandwidth increased. Adaptive weighting improved validation retention over equal weighting in only **1/4 datasets**.

## 2. Q4 · Placement

Mean sentinel RMSE across all requested budgets, in each dataset’s physical units. Lower is better.

| Dataset | Random | Degree | Spatial | Legacy QR | P1 | P2 | MI | P4 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M25 | 57.72 | 71.22 | 57.57 | 59.69 | 56.42 | 55.50 | **54.21** | 57.21 |
| TAMU | 1.748 | 1.580 | 1.833 | 1.771 | 1.171 | **0.936** | 1.346 | 1.066 |
| EPA | 4.120 | 4.379 | 5.094 | 4.088 | 3.899 | 3.839 | 3.872 | **3.816** |
| PeMS | 34.09 | 37.69 | 33.25 | 34.16 | 31.98 | **29.36** | 31.70 | 29.89 |

P2 beat random placement at **32/35 budgets** and physical degree at **34/35 budgets** on the sentinel view.

## 3. Q3 · Pre-deployment forecasting

Forecast curve RMSE for P2 placement on fixed sentinels.

| Dataset | Graph prior | Covariance only | Naive scale | Selected graph weight |
|---|---:|---:|---:|---:|
| M25 | 8.501 | 8.501 | 238 | 0 |
| TAMU | 0.428 | 0.428 | 8.67 | 0 |
| EPA | **0.200** | 1.13 | 2.96 | 0.5 |
| PeMS | **6.176** | 13.9 | 92.5 | 0.1 |

Graph fusion improved forecasting on EPA and PeMS. Inner-training selection chose pure Ledoit–Wolf covariance for M25 and TAMU, so those two results provide no evidence of an additional graph contribution.

## 4. Q4–Q5 · Decoder stability and resilience

M25 fixed-placement sentinel RMSE, in vehicles per 15 minutes.

| Sensors | D0 legacy | D1 upgraded | D2 Tikhonov | D3 temporal |
|---:|---:|---:|---:|---:|
| 372 | 102.85 | **52.36** | 60.12 | 53.83 |
| 492 | 117.77 | 53.28 | 60.44 | **52.37** |
| 520 | 119.14 | 53.25 | 60.49 | **52.18** |

The largest legacy explosion occurred at **74 sensors**, where D0 reached RMSE 7,161.85 and a maximum prediction of 2,283,514. D1 reduced RMSE to 55.52. The historical extreme at 492/520 did not recur at its previous magnitude.

For 30% persistent outages:

| Scenario | Legacy QR | P2 | P4 |
|---|---:|---:|---:|
| Random | 61.40 | **57.09** | 57.98 |
| High-leverage | 66.30 | **58.23** | 58.56 |
| Geographic cluster | 71.26 | **67.22** | 68.63 |

P4 reduced average degradation in all three scenarios. P2 retained lower absolute post-outage RMSE in all three. The noise-inflated Schur update is exact for its observation-noise model and approximates Bernoulli failures.

## Deliverables

[**Pilot summary**](./workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/pilot_summary.md) · [Structured JSON](./workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/pilot_results.json)

[Q1–Q2](./workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/q1_q2_representation.csv) · [Q3](./workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/q3_prior_forecast.csv) · [Q4 placement](./workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/q4_placement_comparison.csv) · [Q4 decoders](./workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/q4_decoder_comparison.csv) · [Q5](./workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/q5_fault_resilience.csv)

All outputs are under `D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility\workflow\03_diagnosis\batch_001_vertical_pilot_probes\results\`.

**Research verdict:** The strongest evidence supports physical-unit A-optimal placement and decoder stabilization. Universal adaptive-layer superiority and absolute resilience gains remain unsupported. I recommend the planned read-only forensic audit before scale-out, with particular attention to the data-access exception and graph-attribution results.

