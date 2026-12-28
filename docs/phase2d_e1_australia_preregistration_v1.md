# Australian station density, reconstruction and service reliability

## Question and cohort

On a shared Australian network, does the spatial structure of a meteorological field predict the monitoring density required for reliable reconstruction? We compare reported sea-level pressure, air temperature and sustained wind speed. The primary transfer test concerns one new region with three correlated fields. Density contrasts within this region describe sensitivity to thinning.

### Geography and station identity

The closed WGS84 mainland and Tasmania polygons in [the design specification](../configs/phase2d_e1_australia_spec.json) define the sampling frame, including their boundaries. The first two characters of the 11-character GHCNh identifier use FIPS 10-4 (manual, p. 4). Require `Station_ID[:2] == "AS"` for Australia. FIPS `AU` denotes Austria. Preserve the complete identifier and use ISO 3166-1 `AU` for Australia in the normalized catalog.

Require fixed land installations. Exclude offshore sites, ships, buoys, mobile stations and external territories. Match documented station aliases to one physical site before counting reports. Assign a new station epoch and physical ID after relocation. If a report supplies either coordinate, require both to be finite and within 0.001° of the registered epoch in each coordinate to allow for rounding. Conflicting coordinates for a single site, unresolved co-location and unknown identifiers require reconciliation before inclusion. Evaluation retains the training roster even when a station closes.

### Product and report selection

Use separate NOAA GHCNh historical extracts for 1 January 2018 through 31 December 2021 and 1 January 2022 through 31 December 2024. Each runs from 00:00 UTC on day one to 21:00 UTC on the last day. At each three-hourly tick select one report from the preceding 30 minutes including both endpoints. Rank by documented source class (synoptic, aviation, other documented land), then report class (SYNOP, METAR, SPECI, OTHER), then smallest age and lexical station epoch ID. Select before examining completeness. Identical reports for the same epoch, time and priority collapse to one. Conflicting duplicates invalidate the extract. Each report can serve only one tick.

Use **NOAA GHCNh Version 1.1.0 (Updated March 10, 2026)**. Section III names the station fields `Station_ID`, `Station_name`, `Latitude`, `Longitude` and `Elevation`. The v1.1.0 column table labels the identifier `STATION` and the coordinates and elevation `LATITUDE`, `LONGITUDE` and `ELEVATION`. Both spellings refer to the same metadata. Conflicting identifiers invalidate a row. Require an ISO 8601 `DATE` with explicit UTC time. Retain each variable's `*_Measurement_Code`, `*_Quality_Code`, `*_Report_Type`, `*_Source_Code` and `*_Source_Station_ID`. The source station identifiers describe provenance. The GHCNh identifier determines station identity.

| GHCNh field | Normalized field | Unit | Excluded substitutes |
| --- | --- | --- | --- |
| `sea_level_pressure` | `sea_level_pressure` | hPa | `station_level_pressure`, `altimeter` |
| `temperature` | `air_temperature` | degC | — |
| `wind_speed` | `sustained_wind_speed` | m/s | `wind_gust` |

Require all three columns. Blank values, nulls, NaN and 99999 remain missing even when an alternative measurement is available. Raw pressure and speed are nonnegative. Temperatures and all anomalies retain their signs. For calm wind (Table 2), retain `wind_speed_Measurement_Code = C` with a reported zero and passing quality as 0.0 m/s. A missing speed remains missing. A nonzero speed marked calm with passing quality is inconsistent and invalidates the row.

**Quality control (Table 3, pp. 12–13).** For these three integrated fields, E1 maps blank or empty codes, null (`None`) and legacy codes `0, 1, 4, 5, 9` to `passed`. The integrated failure flags are `a, b, c, d, e, f, h, i, k, l, m, n, o, p, r, s, t, u, v, w, x, z`. Reject these, suspect codes `2, 6`, erroneous codes `3, 7` and every other nonempty code. Set only the affected measurement to NaN and its quality flag to `rejected`. A missing quality column is a schema error. The acceptance rule is specific to this analysis because legacy code meanings vary by source.

**Report selection (Table 4, pp. 15–16).** Reject `FM13` (ship), `FM14` (mobile land), `FM18` (buoy) and `BOGUS` wherever they occur in a row. For the three fields, reject unregistered report codes and require a code for each reported value. A missing value may have a blank report type. When a row carries multiple registered types, assign the highest priority present in the following order before quality screening. Retain the original per-variable codes and never combine values from different rows.

| Report class | Source class | GHCNh report codes |
| --- | --- | --- |
| SYNOP | `synoptic` | `FM12`, `FM94_1`, `AUST`, `SYAU`, `SYMT`, `SYAE`, `SYSA`, `SSA` |
| METAR | `aviation` | `FM15`, `SAO`, `SAAU` |
| SPECI | `aviation` | `FM16`, `SAOSP` |
| OTHER | `other_documented_land` | `AUTO`, `SOD`, `SOM`, `SMARS`, `MESOS`, `MESOH`, `MESOW`, `SURF` |

### Training eligibility

Require joint validity at 80% or more of 11,688 scheduled training ticks and 70% or more in **each** training year, with nonzero variation of every field on the common observations. Fewer than 300 distinct sites ends the study with `infeasible_insufficient_common_sites` and the observed count. The region and cutoffs remain fixed. Use every eligible site. For descriptive density checks use available prefixes of 300, 1,000 and 3,000 sites from spherical farthest-first sampling, starting and breaking ties by physical ID. Form three disjoint held sets of size ceil(0.10 N) by interleaving the first three such deciles. The remaining sites in each rotation form its installation pool.

## Predictions before inventory access

On identical stations, input masks and simultaneous valid target observations, predict higher standardized effective rank and higher normalized reconstruction RMSE for wind than for each of pressure and temperature. Predict larger physical graph retention minus distance-constrained rewired retention for each of pressure and temperature than for wind. Score all six strict inequalities separately. A tie or reversal fails its prediction. Use the training-standardized effective rank from the development representation, the common geometric order at 20% capacity with D1, and the same retained dimension as G1. Repeat after subtracting month-by-UTC-slot means estimated on jointly valid training observations. An absent training mean leaves the anomaly unresolved. Report altitude, coast, exposure, source and pressure-reduction sensitivities separately from the primary contrast.

The design-only reference uses the same distribution for every variable, placement and service. At positive budget b its survival is 1/(1 + b/(m C)), where C is installation capacity. The prespecified median fraction m is 0.50 at tolerance 0.25 and 0.20 at tolerance 0.50. These are design priors. Difference adjacent survival values starting at one and retain the final survival as no hit. Use the first categories reaching cumulative probabilities 0.05 and 0.95, ordering no hit last. An upper endpoint in the last category remains open.

## Training-informed external prediction

Use native availability and raw units for operational transfer. Estimate representations, placement covariance, decoder, candidate orders, missing rate, variance concentration and effective rank from training only. Preserve the development feature definitions, group indicators, standardizers, priors and numerical count extrapolation recorded in the frozen models. Count out-of-support hazard steps. Freeze the roster, three rotations, candidate prefixes, scales, thresholds, forecasts and appearance and outage rules before evaluation. Record realized availability at issuance. Use common target and operating masks for comparisons and report native availability separately.

The primary model is Path A. Compare it with constant fraction and matched-regularization size-only hazard on physical and equal-site standardized RMSE, P2 physical, P2 standardized and MI placements, ratios 0.25 and 0.50, three rotations and three variables. Divide by the corresponding training zero-sensor service scale. Use unique positive integer budgets from the six fractions rounded down plus anchors 1, 2, 5, 10, 20 and 40, capped at floor(0.70 C). Test the zero anchor separately. Retain zero successes and missing curves in nominal counts and exclude them from conditional positive-grid scoring. Score the first passing budget without smoothing, including the right-censored category for no hit.

Retain all 108 nominal predictions. Require two or more scored rotations in each cell and at least 90% of held sites resolved in every rotation. Resolution for this support check requires at least half of 8,768 evaluation ticks valid. Keep difficult sites in service scoring. Average negative log mass and achievability Brier loss over scored targets within each variable, then weight variables equally. Require strictly lower mean log loss than each comparator, no larger Brier loss than either, and lower log loss in at least two variables against each. Report censoring, interval coverage, finite widths and open tails. A single outcome class limits assessment of discrimination.

## Four independent engineering decisions

**G1. Representation.** At K = ceil(0.10 N supported) compare future standardized energy retention using identical preprocessing and masks. Allocate a fractional share of a tied eigenspace at K. Select the best individual layer by inner-training retention with lexical tie breaking. A single-layer choice or tie with the inner best receives zero fusion credit. Require a mean gain of at least 0.02 and positive gains for at least two fields. Report physical-only, constrained rewire and PCA comparisons regardless of sign.

**G2. Placement.** Keep D1 and held targets fixed. Average RMSE divided by each field's training service scale equally at 5, 10, 20, 30, 50 and 70% of capacity, then across fields. Compare P2 physical for physical service and P2 standardized for standardized service against MI, Ledoit–Wolf-only P2, legacy QR, mean performance over 100 random orders (seeds 20261223–20261322) and spatial coverage. Against the best aggregate comparator for each service require at least 5% lower aggregate loss, improvement in two or more fields and no field more than 5% worse.

**G3. Service decisions.** Apply the development Option B regime envelope with mask-averaged mismatched risk. For each rotation use the same canonical grid of positive installation budgets as Level 1. Calculate the six fractions from the candidate pool C = N − ceil(0.10 N), round down, add anchors 1, 2, 5, 10, 20 and 40, and retain distinct positive counts up to floor(0.70 C). Each installation order covers this entire grid. For example, 300 eligible sites yield 270 candidates and a maximum of 189 installations.

Use six consecutive 30-day training calibration periods from 5 July through 31 December 2021 after an earlier replay warm-up. Set the twelve ratios in the specification times each physical training scale for P2 physical, MI and random layouts. Freeze the actions at the cutoff. Compare Option A, latest-three and all-six maxima, pooled legacy, regime-calibrated Ledoit–Wolf and historical D1 replay on identical queries. Use 36 consecutive 30-day blocks from 1 January 2022. Report by starting year. Describe 16–31 December 2024 separately and treat the complete three years as a separate shift stress. Use rotation zero as primary and show the others separately.

A declaration fails when realized RMSE at the chosen budget exceeds the tolerance. An abstention fails if any available budget meets tolerance. A boundary query has minimum error strictly below the threshold and maximum error strictly above. Per field require at least 20 declarations and 20 achievable queries, false feasible per declaration at most 5%, false abstention per achievable query at most 20%, and declarations on at least 25% of boundary queries where present. Omitting each calibration origin in turn and recalibrating alone must keep false feasible per declaration at or below 5%. Risk with no declarations is undefined. Report the risk–coverage frontier for all seven methods by field and as equal-field means, with total declarations and achievable queries. A mean remains undefined if any field lacks a denominator for that rate. Require at least 0.02 additional successes per achievable query on the equal-field mean against both risk-feasible Ledoit–Wolf and replay. Infeasible comparisons remain unresolved. Zero graph weight earns no graph attribution.

**G4. Resilience.** At floor(0.20 C) compare P2 with the training minimum-risk choice over redundancy rates 0, 0.05 and 0.20, breaking ties toward lower redundancy. Zero redundancy or an unchanged installation fails. Hold targets, D1 and operating masks fixed. Use common uniform UTC day starts for seven consecutive outage days, seeds 20270101–20270200. From the full candidate population remove ceil(10%, 20% or 30% of C) using uniform sampling, sampling proportional to training basis row squared norm, or nearest sites to a uniformly sampled candidate location. Footprints are independent of installed layouts. Record installed losses. Give each seed, severity, family and field equal weight. Require a normal normalized RMSE increase of at most 0.01 and a mixed outage decrease of at least 0.02. No family mean may worsen by more than 0.01.

These are separate finite-sample engineering thresholds. For uncertainty use 1,000 shared 30-day moving-block draws stratified by UTC year (seed 20261228), truncating the last draw to preserve year length. Recompute errors, first hits and censoring jointly across fields and layouts in each replicate. Delete one five-degree latitude–longitude cell at a time for spatial sensitivity. Report counts and dependence across fields, rotations and time blocks.

## Custody and limitations

The normalized product contract is `GHCNh_AU_E1_v1`. The four NOAA references for GHCNh v1.1.0 have the following SHA-256 digests.

| NOAA reference | Bytes | SHA-256 |
| --- | ---: | --- |
| [ghcnh_DOCUMENTATION.pdf](https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/doc/ghcnh_DOCUMENTATION.pdf) | 423,879 | `df5694efdc2d498f006a343165bae65701d14809174b9bed660149bd4fe591b7` |
| [ghcnh-columns.pdf](https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/doc/ghcnh-columns.pdf) | 94,658 | `2eb051a2919be41a57c5c49ae6aa0f077194fe1983417a2e8ba4fbbaf16ea7b5` |
| [ghcnh-source-list.pdf](https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/doc/ghcnh-source-list.pdf) | 865,574 | `4f6a18c0b18825f28e72af04cc3a2ac8a26bd7015910798d1a0cee2a114f689d` |
| [ghcn-countries.txt](https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/doc/ghcn-countries.txt) | 3,659 | `dfc325c0f89cc6f95e03ed5d4155a78b644ad28b044017c76fcb709df104df7f` |

Acquisition stays sealed pending independent registry verification and full archived forecast replay. For physical isolation use only separate station-year files (manual, pp. 2–3) at `https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/access/by-year/<YYYY>/parquet/GHCNh_<station>_<YYYY>.parquet` or the corresponding `by-year/<YYYY>/psv/GHCNh_<station>_<YYYY>.psv`. The training process may read only 2018–2021 files and the evaluation process only 2022–2024 files. Exclude period-of-record files. Bound each extract to its specified UTC endpoints before alignment. Stop on a mixed or out-of-window extract or if isolation cannot be established. No evaluation availability maps, outcome-based region changes, cross-tier feedback or selection among releases are admissible.

Use release `phase2d_e1_australia_v1` across all scheduleurm hosts. Separate training and evaluation processes and file permissions. Retain the prior attempt ledger, failed attempts and affected outcomes. Attest to frozen forecasts and sealed outcomes before scoring. Only documented byte-identical technical recovery may resume interrupted work. Retain negative findings and infeasibility receipts.
