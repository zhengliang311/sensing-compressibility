# Vertical pilot and cross-domain probes

Chronological validation. Q1–Q2 report the dimensionless fraction of standardized signal energy retained across the full network. Q3–Q5 compare service errors at fixed sentinel sites in physical units. The service CSVs also report errors for the full network and the nominally unretained nodes at each budget. Random results average squared error across 20 permutations before taking the square root.

## Representation and transfer

White noise gave apparent compressibility 0.8067 on the five-layer graph (floor 0.80) and 0.0333 on physical nodes. The inner split compares 12 weight vectors at the equal-weight bandwidth fitted on its first 75%. Validation uses causal carry-forward and the full training adaptive bandwidth for every control.

| Panel | K raw / equal std / adaptive std | Effective rank | d95 | Adaptive | Equal | Physical | Best single | Random |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| webtris_m25_L0 | 129 / 52 / 33 | 2.10 | 8 | 0.938290 | 0.928123 | 0.910862 | 0.938290 | 0.045363 |
| tamu_load_N1125 | 982 / 154 / 119 | 9.17 | 28 | 0.970211 | 0.962283 | 0.787395 | 0.965382 | 0.102985 |
| epa_us_multiyear_N689 | 489 / 527 / 523 | 68.08 | 249 | 0.935922 | 0.933619 | 0.917245 | 0.918457 | 0.758074 |
| pems_d4_fwy101_L0 | 131 / 84 / 80 | 2.90 | 12 | 0.932036 | 0.931562 | 0.909810 | 0.921960 | 0.117313 |

Adaptive wins/ties/losses against each control were equal 4/0/0, physical 4/0/0, best single 3/1/0, random 4/0/0.

## Pre-deployment forecasts for P2 placement

The inner holdout calibrates graph and pure Ledoit–Wolf (LW) posterior variances separately against the same D1 sentinel errors. The LW self-calibration uses LW reconstruction errors for comparison only. All forecasts weight nodes by training uptime.

| Panel | Selected fusion (weight, β) | kappa_graph | kappa_lw | kappa_lw_self |
|---|---|---:|---:|---:|
| webtris_m25_L0 | lw (0, 0) | 1.298571 | 1.298571 | 1.298571 |
| tamu_load_N1125 | lw (0, 0) | 1.417826 | 1.417826 | 1.417826 |
| epa_us_multiyear_N689 | precision (0.4, 0.01) | 0.670452 | 1.040135 | 1.074478 |
| pems_d4_fwy101_L0 | covariance (0.15, 0.01) | 0.645008 | 1.564093 | 1.497685 |

Each cell gives curve MAE / RMSE / worst underestimate in physical units. The CSV also gives integrated absolute error normalized by the training RMS scale.

| Panel | Graph | Covariance | Scale |
|---|---:|---:|---:|
| webtris_m25_L0 | 10.344 / 11.654 / 15.889 | 10.344 / 11.654 / 15.889 | 230.12 / 237.48 / 0 |
| tamu_load_N1125 | 0.40312 / 0.42831 / 0.082958 | 0.40312 / 0.42831 / 0.082958 | 8.5486 / 8.6695 / 0 |
| epa_us_multiyear_N689 | 0.41067 / 0.44397 / 0.32298 | 0.14537 / 0.20846 / 0.14995 | 3.0526 / 3.1645 / 0 |
| pems_d4_fwy101_L0 | 5.7177 / 6.3441 / 0.51165 | 3.9844 / 4.9769 / 4.9583 | 89.032 / 90.517 / 0 |

Compared with independently calibrated LW, graph curve RMSE was lower on no panel and higher on epa_us_multiyear_N689, pems_d4_fwy101_L0.

Inner training selected pure Ledoit–Wolf on webtris_m25_L0, tamu_load_N1125. Both priors coincide there, so the results cannot establish a graph contribution on those panels.

## Mean validation RMSE across budgets

D1 uses the inner training choice, including the possibility of zero graph weight. P1 uses energy-weighted QR, P2 uses posterior trace and P4 inflates observation noise at an assumed failure probability of 0.20.

| Panel | Unit | Random | Degree | Spatial | Legacy | P1 | P2 | MI | P4 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| webtris_m25_L0 | veh/15min | 57.72 | 71.22 | 57.57 | 60.14 | 56.35 | 55.5 | 54.21 | 57.21 |
| tamu_load_N1125 | MW | 1.748 | 1.58 | 1.833 | 1.771 | 1.125 | 0.9357 | 1.346 | 1.066 |
| epa_us_multiyear_N689 | ug/m3 | 4.119 | 4.413 | 4.72 | 4.158 | 3.957 | 4.009 | 3.898 | 3.999 |
| pems_d4_fwy101_L0 | veh/5min | 34.62 | 38.64 | 33.95 | 34.71 | 34.1 | 31.25 | 32.31 | 31.19 |

P2 had lower sentinel RMSE than random_mean at 30/35 budgets and physical_degree at 34/35 budgets.

Decoders share legacy QR locations. D0 uses log flow for traffic and raw units elsewhere. M25 uses all 11 budgets and each other panel uses six.

| Panel or M25 budget | D0 | D1 | D2 | D3 |
|---|---:|---:|---:|---:|
| webtris_m25_L0 | 754.7 | 60.14 | 71.64 | 59.06 |
| tamu_load_N1125 | 1.403 | 1.27 | 5.787 | 1.392 |
| epa_us_multiyear_N689 | 4.16 | 4.032 | 4.073 | 4.142 |
| pems_d4_fwy101_L0 | 46.85 | 31.02 | 45.01 | 31.5 |
| 372 | 332.3 | 56.31 | 57.29 | 54.62 |
| 492 | 110.4 | 52.39 | 57.88 | 48.82 |
| 520 | 107.9 | 53.26 | 57.47 | 48.19 |

D3 beat D1 at 7/29 matched budgets. M25's largest D0 sentinel RMSE was 6,503.88 at 74 sensors. The maximum predicted flow across all nodes there was 2,046,197 vehicles per 15 minutes.

## M25 accuracy–redundancy Pareto frontier

Mean sentinel RMSE over 11 budgets in vehicles per 15 minutes. Each 30% outage cell gives post-outage RMSE / increase over normal service / number of budgets on the frontier. At each budget, a placement is dominated if another has no higher normal or post-outage RMSE and improves at least one. The CSV includes 0%, 10%, 20% and 30% outages for all views.

| Placement | Assumed failure probability | Normal | Random 30% | High leverage 30% | Geographic 30% |
|---|---:|---:|---:|---:|---:|
| Legacy QR | — | 60.142 | 61.684 / +1.541 / 4/11 | 65.815 / +5.673 / 3/11 | 71.626 / +11.484 / 4/11 |
| P2 | 0.00 | 55.498 | 57.086 / +1.588 / 5/11 | 58.234 / +2.736 / 5/11 | 67.217 / +11.720 / 6/11 |
| P4_p05 | 0.05 | 56.340 | 57.764 / +1.424 / 2/11 | 57.744 / +1.404 / 5/11 | 67.446 / +11.105 / 4/11 |
| P4_p10 | 0.10 | 56.932 | 58.050 / +1.118 / 1/11 | 57.900 / +0.967 / 1/11 | 68.397 / +11.465 / 1/11 |
| P4_p20 | 0.20 | 57.209 | 57.978 / +0.768 / 1/11 | 58.563 / +1.353 / 2/11 | 68.632 / +11.422 / 1/11 |
| P4_p35 | 0.35 | 58.330 | 58.940 / +0.610 / 0/11 | 59.060 / +0.730 / 1/11 | 69.197 / +10.867 / 0/11 |

- The frontier for the budget means under random outages contains p = 0.00.
- The frontier for the budget means under high leverage outages contains p = 0.00, p = 0.05.
- The frontier for the budget means under geographic cluster outages contains p = 0.00.

At 30% outages P4 (p = 0.20) had a smaller mean increase in error than P2 in 3/3 scenarios and lower mean post-outage RMSE in 0/3.

## Scope and limitations

- Results are conditional on fixed legacy panel membership. M25 completeness, TAMU nonzero load and EPA coverage screening used periods extending beyond training. TAMU is a synthetic grid.
- M25 raw and cached flows agreed on 100.000% of 2,945,711 observed training readings. One-time preparation scans mixed-period gzip reports by date. The pilot reads separate split files. EPA uses observed daily PM2.5 from 2018–2021 for training and 2022 for validation.
- PeMS masks measure published flow availability. The raw-file audit found zero provider-reported observation coverage in 1,345,150 training cells (49.57%) and 446,457 validation cells (32.91%). These provider-estimated flows remain in the panel. Their temporal inputs are unknown.
- Actual validation availability may differ from training uptime. Q5 fixes the unretained view at pre-outage membership. Targeted outages rank individual trace losses or distance to the geographic medoid.
- Variance inflation approximates independent failure. The Schur update is exact for additive noise. A lower normal-service error and a smaller outage penalty measure different effects.
- An earlier exploratory session deserialized the full-year TAMU aggregate load vector and cached graphs. Their values were neither inspected nor used for modelling. That access remains a historical protocol exception. No locked-test performance was evaluated.
