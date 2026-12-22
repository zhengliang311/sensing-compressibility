# Sensor budgets under incomplete measurement

Training observations determined which sensors could inform reconstruction. The EPA comparison measured energy retention and placement performance after selecting sites using records available through 2021.

The primary measure is observed sentinel RMSE integrated by trapezoids over achieved retention fractions and divided by their range. Nominal percentages are 5, 10, 20, 30, 50 and 70, rounded up to whole sensors. Each installation requires at least two finite training observations and an observed standard deviation above 1e-12. Requests above capacity use all eligible candidates. Both trapezoidal and equal-point means count each achieved size once.

## Training coverage and measurement provenance

- M25 had 724/735 sites at 80% coverage.
- TAMU had 1125/1125 sites at 80% coverage.
- PeMS published had 673/673 sites at 80% coverage.
- PeMS observed had 0/673 sites at 80% coverage.
- EPA historical had 492/689 sites at 80% coverage.

PeMS valid fractions in training and validation were as_published 100.00000% / 100.00000%, pct_positive 50.42815% / 67.09408%, obs100 36.30632% / 48.02973%.
Only 350 stations supplied a fully observed training measurement. No station passed 80% coverage. April 22 and 23 had no fully observed cells. Peak site coverage was 75.20%.

In the full EPA training pool, 650 of 1273 sites reached 80% coverage. Negative site-day readings accounted for 0.5374% of the historical training panel and 0.6319% in 2022. In 2022, 283,751 of 300,214 site-day-parameter groups had repeated records. The historical mean includes repeats. Clipping 1040 negative EPA measurements at 483 retained sites added 1696.399722 squared-error units (0.44504% of historical full-network SSE).

## Energy retained at the training bandwidth

| Panel | K | Adaptive | Equal | Training PCA | Rewired | Random |
|---|---:|---:|---:|---:|---:|---:|
| M25 | 33 | 0.93829 | 0.92812 | 0.95952 | 0.86598 | 0.04536 |
| TAMU | 119 | 0.97021 | 0.96228 | 0.99968 | 0.77780 | 0.10298 |
| EPA historical | 523 | 0.93592 | 0.93362 | 0.93513 | 0.78759 | 0.75807 |
| PeMS published | 80 | 0.93209 | 0.93162 | 0.96470 | 0.80791 | 0.11731 |
| PeMS observed | 128 | 0.19063 | 0.19212 | 0.00305 | 0.11167 | 0.19270 |
| EPA prospective | 921 | 0.91792 | 0.92152 | 0.93742 | 0.81214 | 0.79348 |

## Prospective cutoff-only parity check

At least 20% coverage over 1,461 days in 2018–2021 qualified 1,160 sites. Of these, 687 also belonged to the historical 689-site cohort. The prospective cohort added 473 sites and excluded 2 historical sites. Using the first accepted coordinates in training, we connected each site to its 8 nearest neighbors by great-circle distance and applied a Gaussian kernel of width 50 km. Site IDs and graph were fixed before attaching 2022 observations. Sites with no readings in 2022 remained in the cohort.

Each panel used the same training procedure, nominal retention fractions and sampling rule for its first sentinel set. K is the adaptive bandwidth at 95% training energy. The two energy fractions use that bandwidth in 2022. Placement columns give integrated D1 sentinel RMSE in µg/m³. The populations and sentinel sets differ, so differences describe the two cohorts.

| EPA cohort | Sites | Sentinels | K | Adaptive | Equal | P2_phys | P2_std | MI | legacy_qr | random |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| EPA historical | 689 | 69 | 523 | 0.93592 | 0.93362 | 3.63685 | 3.47882 | 3.73379 | 3.87213 | 3.78788 |
| EPA prospective | 1160 | 116 | 921 | 0.91792 | 0.92152 | 3.92195 | 3.85813 | 3.95110 | 4.05506 | 4.06483 |

Standardized P2 had the lowest integrated error in both cohorts. Adaptive weights retained slightly more energy than equal weights in the historical cohort and slightly less in the prospective cohort.

## Service forecasts and sensor choices

Thresholds are 0.15, 0.25, 0.35 and 0.50 times the training-uptime-weighted RMS of sentinel standard deviations. The first feasible grid point is selected. No crossing means abstention. The 60 calls per model cover five panels, three layouts and four thresholds. Excess sensors are averaged over successful calls. A layout regret ratio of one is optimal.

| Calibrated predictor | Violations / declarations | Mean excess | Correct / unattainable | Missed feasible | Mean regret ratio |
|---|---:|---:|---:|---:|---:|
| graph_posterior | 8/39 | 0 | 12/13 | 9 | 1.0127 |
| lw_posterior | 4/39 | 36.54 | 12/13 | 9 | 1.0117 |
| mismatched_graph_under_lw | 4/42 | 33.66 | 12/13 | 6 | 1.0127 |
| mask_averaged_mismatched_risk | 4/42 | 36.55 | 12/13 | 6 | 1.0127 |
| scale_baseline | 6/42 | 39.28 | 12/13 | 6 | 1.0158 |
| oof_historical_d1_replay | 2/36 | 37.5 | 12/13 | 12 | 1.0195 |

## Calibrated curve prediction error on P2 in physical units

| panel | graph_posterior | lw_posterior | mismatched_graph_under_lw | mask_averaged_mismatched_risk | oof_historical_d1_replay | scale_baseline |
|---|---:|---:|---:|---:|---:|---:|
| M25 | 20.73 | 16.85 | 19.29 | 20.69 | 20.3 | 24.26 |
| TAMU | 0.3942 | 0.3942 | 0.3942 | 0.3942 | 0.4136 | 0.8314 |
| EPA historical | 3.592 | 2.601 | 2.815 | 2.834 | 3.655 | 2.986 |
| PeMS published | 2.543 | 9.763 | 7.37 | 7.37 | 10.86 | 12.5 |
| PeMS observed | 13.53 | 18.84 | 12.74 | 13.11 | 31.55 | 9.102 |

Values are square roots of integrated mean squared forecast error. M25 and TAMU selected zero graph weight. LW had lower error than graph fusion on EPA. Calibrated replay abstained on all 12 historical EPA calls, including three attainable layout decisions at threshold 0.50.

## Physical RMSE across three disjoint rotations

| panel | P2_phys | P2_std | P2_target | MI | MI_target |
|---|---:|---:|---:|---:|---:|
| M25 | 31.4 | 33.95 | 29.2 | 31.9 | 28.74 |
| TAMU | 0.3261 | 0.3301 | 0.2199 | 0.4304 | 0.2502 |
| EPA historical | 4.035 | 3.952 | 3.805 | 4.081 | 3.792 |
| PeMS published | 28.32 | 27.98 | 26.09 | 29.13 | 26.19 |
| PeMS observed | 23.09 | 23.6 | 21.59 | 23.72 | 21.77 |

## Standardized RMSE across three disjoint rotations

| panel | P2_phys | P2_std | P2_target | MI | MI_target |
|---|---:|---:|---:|---:|---:|
| M25 | 0.1463 | 0.1388 | 0.1302 | 0.1477 | 0.127 |
| TAMU | 0.04566 | 0.03367 | 0.04483 | 0.04059 | 0.0251 |
| EPA historical | 0.6588 | 0.6002 | 0.5945 | 0.61 | 0.5783 |
| PeMS published | 0.234 | 0.2125 | 0.2033 | 0.2215 | 0.1978 |
| PeMS observed | 0.2274 | 0.2062 | 0.2003 | 0.2092 | 0.1933 |

Known-target optimization lowered physical RMSE on the four original panels and the observed-only PeMS series. M25 physical P2 varied from 19.70 to 53.42 across rotations.

### PeMS observed-only input support

The panel contains 673 sites total (605 installation candidates after excluding 68 sentinels). Of the 673 sites, 347 had sufficient training observations and variation. Previously unseen sites (6) supplied 5,466 validation readings. Unsupported sites contributed 99.6877% of standardized validation energy because a unit fallback scale can amplify newly available readings.

For a request of 472 sites, the primary P2 policy restricts installation to supported candidates. Training selected a covariance weight of 0.15 for this policy. Both controls retain the original weight of 0.40 and the original 472 locations, isolating the effect of input suppression. All three columns use identical observed sentinel cells within a rotation.

| Rotation | Installed | Primary RMSE | Original RMSE | Suppression only RMSE |
|---|---:|---:|---:|---:|
| 0 | 312 | 19.0822 | 38.7379 | 21.4685 |
| 1 | 311 | 19.8741 | 78.2394 | 21.1365 |
| 2 | 309 | 22.2321 | 183.3770 | 24.7938 |

## EPA placement and reconstruction covariance

| year / placement_cov | LW | Prec(0.40) | Cov(0.40) | Cov(0.50) |
|---|---:|---:|---:|---:|
| 2020 / LW | 6.769 | 7.158 | 6.785 | 6.848 |
| 2020 / Prec(0.40) | 6.758 | 7.024 | 6.647 | 6.69 |
| 2020 / Cov(0.40) | 6.65 | 6.993 | 6.602 | 6.656 |
| 2020 / Cov(0.50) | 6.658 | 6.948 | 6.56 | 6.609 |
| 2020 / MI | 7.326 | 7.634 | 7.277 | 7.336 |
| 2020 / random | 7.46 | 7.373 | 7.117 | 7.114 |
| 2021 / LW | 4.185 | 4.036 | 3.98 | 3.975 |
| 2021 / Prec(0.40) | 4.22 | 4.094 | 4.039 | 4.037 |
| 2021 / Cov(0.40) | 4.198 | 4.056 | 4.008 | 4.003 |
| 2021 / Cov(0.50) | 4.223 | 4.091 | 4.036 | 4.033 |
| 2021 / MI | 4.414 | 4 | 3.965 | 3.936 |
| 2021 / random | 4.679 | 4.285 | 4.23 | 4.199 |
| 2022 / LW | 3.621 | 3.553 | 3.54 | 3.547 |
| 2022 / Prec(0.40) | 3.689 | 3.637 | 3.633 | 3.644 |
| 2022 / Cov(0.40) | 3.66 | 3.607 | 3.597 | 3.606 |
| 2022 / Cov(0.50) | 3.666 | 3.619 | 3.611 | 3.621 |
| 2022 / MI | 3.917 | 3.734 | 3.714 | 3.709 |
| 2022 / random | 3.917 | 3.788 | 3.727 | 3.726 |

The best pairing changed by year. In 2022, LW placement with Cov(0.40) reconstruction achieved the lowest error. Within the precision model, restoring unit diagonal increased RMSE in 17/18 fixed-layout contrasts. The gain norm is the Frobenius norm of the standardized all-live sentinel gain.

## Decoder attribution

| panel / placement | D1_graph_reg_lmmse | D3_inst_ridge | D3_lag_only | D3_causal_st_graph_ridge |
|---|---:|---:|---:|---:|
| M25 / legacy_qr | 55.01 | 53.51 | 55.83 | 54.22 |
| M25 / P2_phys | 53.42 | 52.4 | 55.36 | 53.46 |
| TAMU / legacy_qr | 0.9099 | 1.022 | 1.023 | 1.03 |
| TAMU / P2_phys | 0.2885 | 0.4543 | 0.4385 | 0.4545 |
| EPA historical / legacy_qr | 3.872 | 3.962 | 4.172 | 4.004 |
| EPA historical / P2_phys | 3.637 | 3.814 | 4.116 | 3.891 |
| PeMS published / legacy_qr | 29.53 | 29.39 | 31.63 | 29.89 |
| PeMS published / P2_phys | 27.77 | 27.26 | 29.91 | 27.56 |

Instantaneous ridge achieved the lowest error for both layouts on M25 and published PeMS. D1 led on both layouts on TAMU and historical EPA. Adding lags alone never gave the lowest error among the four decoders.

## M25 held-out geographic outages

| Placement | Radius (km) | Normal | Mean | Worst center | Increase | Fraction lost |
|---|---:|---:|---:|---:|---:|---:|
| P2_phys | 8 | 53.425 | 55.167 | 60.346 | 1.742 | 9.744% |
| P2_phys | 15 | 53.425 | 58.912 | 62.677 | 5.487 | 16.888% |
| P4(0.05) | 8 | 54.417 | 55.955 | 60.799 | 1.538 | 9.687% |
| P4(0.05) | 15 | 54.417 | 59.808 | 63.469 | 5.391 | 17.442% |
| P4(0.20) | 8 | 54.573 | 56.393 | 60.704 | 1.819 | 9.338% |
| P4(0.20) | 15 | 54.573 | 60.046 | 63.858 | 5.473 | 17.390% |
| P5_block_a_opt | 8 | 53.305 | 55.053 | 59.966 | 1.748 | 9.950% |
| P5_block_a_opt | 15 | 53.305 | 58.948 | 62.506 | 5.643 | 16.865% |
| spatial_coverage | 8 | 54.201 | 55.994 | 58.422 | 1.793 | 8.978% |
| spatial_coverage | 15 | 54.201 | 60.255 | 66.122 | 6.054 | 17.194% |
| legacy_qr | 8 | 55.010 | 56.716 | 58.882 | 1.706 | 9.504% |
| legacy_qr | 15 | 55.010 | 60.494 | 64.596 | 5.484 | 17.298% |

P5 improved normal service and the 8 km mean relative to P2. Its 15 km mean was slightly worse. Spatial coverage had the lowest 8 km worst-center error. P4 at 0.05 reduced degradation relative to P2 at both radii but had higher absolute errors.

## M25 causal CPU prototype

| b / d1_rmse / d3_rmse | D4_full | D4_graph_free | D4_shuffled_graph | D4_temporal_only |
|---|---:|---:|---:|---:|
| 74 / 55.22 / 55.66 | 60.11 | 73.9 | 74.56 | 84.97 |
| 147 / 52.36 / 54.05 | 53.75 | 56.21 | 56.42 | 81.03 |
| 368 / 53.32 / 52.78 | 49.09 | 49.35 | 49.35 | 77.25 |

Full D4 beat D1 and graph ridge together only at 368 sensors. At that budget both graph-free and shuffled controls also beat the two linear comparators. The temporal-only readout was weakest at all three budgets.

## Resource use and limitations

The 2,291-site synthetic corridor used 1,500 training rows and 1,604 sensors. Peak process RSS reached 933.04 MiB. D4 training and inference took 14.780 s across 12 runs. Memory is measured in MiB. L1 reports per-operation RSS sampled every 10 ms and the cumulative process peak. D4 reports cumulative training and scoring process peaks and amortized time per validation timestamp.

Four historical development panels retain their original membership. M25 used 12-week coverage and historical EPA used 2018–2024 coverage and gap filling. Both selection periods extend beyond training. TAMU uses synthetic load on a fixed electrical network. PeMS uses the historical freeway inventory and includes provider estimates in the published series. Its observed-only sensitivity analysis keeps the same sites and sentinels. Standardized losses exclude sites without training variation. Physical errors include all observed targets. There is one fixed random layout. Training replay pools cell losses from two expanding origins. Each calibration uses only forward predictions, with one earlier block to initialize replay. The mask mixture uses 25 joint training masks. M25 design and evaluation centers are distinct but their disks can overlap. The worst center maximizes curve mean within radius. D4 uses one seed, four lag steps and 128 training timestamps for 18 epochs. These are development comparisons with no independent confirmation.
