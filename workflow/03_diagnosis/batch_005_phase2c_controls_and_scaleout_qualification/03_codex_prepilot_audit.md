# Phase 2C Pre-Pilot Forensic Audit — `98fa4953`

## 1. Executive summary

**FAIL — four P0 findings block pilot authorization.**

The seven-file implementation passes the complete offline synthetic regression suite. Independent integration and causality probes nevertheless uncovered two historical replay defects, a locked-period parsing violation, and a reproducible numerical crash.

### Verification counts

| Verification | Result |
|---|---:|
| Requested code/test files audited | 7/7 |
| Python 3.10 AST compatibility | 7/7 passed |
| Offline synthetic pytest | **148 passed, 0 failed** |
| Real-data tests deselected | 17 |
| Synthetic tests skipped | 0 |
| Nondegenerate synthetic panel integrations | 11/11 passed |
| Materialization-to-restart workflows | 4/4 passed |
| Changed scientific fields after restart | 0 |
| CPU D4 benchmark panel integrations | 11/11 passed |
| Legacy D4 numerical compatibility | 5/5 bit-identical |
| Bundled FeederBW fixture, controls and benchmark | **2/4 channels failed** |
| Real-split CUDA execution | Unverified |

The integration checks covered all seven Phase 2C panel outputs and the four existing Phase 2B panel identities, including the repeated USGS identity in separate roots.

A single-thread synthetic hydrology panel with 874 sites, 1,461 training rows, 365 validation rows and 25 rewiring seeds completed successfully.

| Operation | Measured result |
|---|---:|
| Fit | 46.88 s |
| Score | 16.89 s |
| Peak process RSS | 350.16 MiB |

No excessive-runtime blocker was observed at this synthetic scale.

**Operational compliance.** All verification remained local and read-only. Pytest used an in-memory filesystem for temporary fixtures and checkpoint exchanges, with bytecode and pytest caching disabled. No network access, remote operations, repository edits or persistent test artifacts were required.

## 2. Detailed findings

| Severity | Count |
|---|---:|
| **P0 — Blocking** | **4** |
| **P1 — Moderate** | **3** |
| **P2 — Minor** | **3** |

### P0 — Blocking pilot

#### P0-01. Future reporting availability changes earlier Q3 forecasts

**Locations**

- `sensingcompress/v2/phase2c_controls.py:670–685`
- `sensingcompress/v2/phase2c_controls.py:700–702,724`
- `tests/test_v2_phase2c_controls.py:272–296`

`_training_plan` constructs selection and calibration boundaries from the complete training-period sentinel observation mask. Consequently, future reporting availability can alter model selection for an earlier forecast.

I reproduced this using a 120-row, 20-site synthetic network with identical sentinel identities, weather graphs and historical observations through row 67.

| Quantity | Original | Row 117 reporting restored |
|---|---:|---:|
| Selection stops | 30,39,49,59 | 30,40,49,59 |
| First forecast origin | 67 | 67 |
| Placement covariance | LW | Precision raw, 0.4 |
| MI graph forecast, budget 1 | 0.221466 | 0.270901 |

The earlier forecast changed by approximately 22.3%.

Both Option A and Option B inherit these historical forecasts. The existing mutation test freezes selection and origin boundaries before perturbing observations, so it misses this dependency.

**Required fix:** Establish calibration and selection boundaries from an ex ante reporting calendar or information available at the relevant origin. Add an end-to-end `fit_panel` future-mask mutation regression.

#### P0-02. Historical FeederBW replay depends on future voltage observations

**Locations**

- `scripts/v2/materialize_phase2c_controls.py:43,113,135–138,161`
- `sensingcompress/v2/phase2c_controls.py:693–702,724`
- `scripts/v2/run_phase2c_l0_controls.py:58–59,103–119`

Voltage grouping correctly respects the outer validation cutoff. However, groups calculated across the complete training window determine sentinel membership for earlier historical origins.

I reproduced the dependency with 20 feeders and 300 hourly training rows, modifying voltage observations only after hour 225.

| Quantity | Original | Modified future voltage |
|---|---:|---:|
| Voltage groups | 19 | 20 |
| First sentinel set | `[4,11]` | `[1,4]` |
| First calibration origin | 171 | 171 |
| First MI graph forecast | 0.936377 | 0.955446 |

Explicit origin-specific weather graphs were supplied throughout this experiment.

Additionally, omitting `--origin-weather-graphs` retains the full-training weather graph throughout historical replay, introducing another source of post-origin information.

**Required fix:** Freeze replay grouping using observations available by the initial selection cutoff. Require origin-specific weather graphs whenever strict FeederBW historical replay is claimed.

#### P0-03. LamaH gap auditing parses post-2015 records

**Locations**

- `scripts/v2/materialize_phase2c_controls.py:227–264`
- `tests/test_v2_phase2c_d4_and_materials.py:243–248,283–286,306–310`

`_gap_summary` decodes complete lines and passes them through `csv.reader` before checking the date.

```python
for fields in csv.reader((line.decode("utf-8") for line in stream), delimiter=sep):
```

The project's own synthetic fixture contains a 2016 gap record. The independent probe consumed **65/65 bytes**, including that record's duration field.

The resulting counts correctly excluded the 2016 record. The explicit prohibition against parsing post-cutoff gap records is nevertheless violated.

The discharge reader `_daily` correctly implements date-prefix isolation at lines 205–210 and 222–223.

**Required fix:** Apply date-prefix isolation to dated gap records before decoding their remaining payload. Extend the existing discharge-consumption regression to cover gap records.

#### P0-04. Valid matched FeederBW outputs crash covariance fitting

**Locations**

- `scripts/v2/materialize_phase2c_controls.py:134–136,164–168`
- `sensingcompress/v2/phase2c_controls.py:701`
- `scripts/v2/benchmark_phase2c_d4_and_l2.py:68–77`
- `sensingcompress/v2/placement.py:42,70–73,128–131`
- `tests/test_v2_phase2c_d4_and_materials.py:179–186,229–234`

The materializer determines shared eligibility using signed active power alone. The project's own four-channel fixture therefore produces two valid but entirely constant panels.

I passed the actual materialized fixture through both execution paths.

| Channel | Training variation | Controls | D4 benchmark |
|---|---|---|---|
| `feederbw_4ch_p_mean` | Positive | Pass | Pass |
| `feederbw_4ch_abs_p_mean` | Positive | Pass | Pass |
| `feederbw_4ch_mean_abs_p` | Zero | **Crash** | **Crash** |
| `feederbw_4ch_s_mean` | Zero | **Crash** | **Crash** |

Both failures terminate with:

```text
LinAlgError: 1-th leading minor of the array is not positive definite
```

The controls path also encounters undefined spectral-energy divisions at `representation.py:168,197`. The benchmark attempts covariance inversion before checking supported capacity.

Individual unsupported columns alongside varying columns were handled successfully.

**Required fix:** Detect zero supported variation before spectral selection and covariance inversion, including calibration prefixes. Preserve the matched cohort and explicitly report unestimable panels without terminating the remaining comparison.

### P1 — Should fix before full sweep

#### P1-01. Phase 2C manifest integration requires explicit overrides

**Locations**

- `scripts/v2/materialize_phase2c_controls.py:30–32,359–360,373–377`
- `scripts/v2/run_phase2c_l0_controls.py:93–106,202`
- `sensingcompress/v2/data_loading.py:162–163`
- `tests/test_v2_phase2c_controls.py:365–369`

All three clean Phase 2C roots failed when invoked using `--splits-root` alone. The runner defaults to `manifest_phase2b.json`.

Explicit manifest paths worked successfully.

| Task | Required manifest |
|---|---|
| FeederBW | `manifest_phase2c_feederbw4ch.json` |
| LamaH | `manifest_phase2c_lamah_qc.json` |
| USGS | `manifest_phase2c_usgs_det.json` |

The materializer also excludes weather JSON from its existing manifest digest inventory. Consequently, the runner's weather comparison at lines 104–106 is inactive for normal materializer outputs. The handcrafted runner test includes that entry.

**Recommendation:** Align the runner's manifest selection and weather verification with the actual producer contract.

#### P1-02. QC comparisons lack matched validation-cell scoring

**Locations**

- `scripts/v2/materialize_phase2c_controls.py:327–336,365–368`
- `scripts/v2/run_phase2c_l0_controls.py:44–49,139–153`
- `scripts/v2/run_phase2b_canaries.py:80–85`

Neither `val_flags.npz` nor `val_qc_mask.npz` is required by the Phase 2C scoring path. Their absence therefore causes no runtime crash.

However, published and QC-strict LamaH scores use different validation-cell populations. The runner does not provide a common-cell comparison that isolates training-data quality effects. USGS approved-clean stratification is similarly absent.

**Recommendation:** Retain native-mask results and add matched-cell scoring for the QC sensitivity comparison.

#### P1-03. L2 memory guard can overlook scheduled-job memory limits

**Location:** `scripts/v2/benchmark_phase2c_d4_and_l2.py:142–150,198–214`

The theoretical allocation calculation and additional workspace check are correct.

At \(N=17{,}000\):

- Three dense matrices require approximately **6.46 GiB**.
- The estimated workspace requires approximately **8.61 GiB**.

The Linux available-memory calculation reads only the cgroup mount root. A process assigned to a nested job cgroup can have a substantially smaller memory limit.

**Recommendation:** Resolve the running process's effective cgroup memory allowance before admitting large L2 workers.

### P2 — Minor / polish

#### P2-01. Entropy invariance is mathematical, although floating-point equality is imperfect

**Locations:** `sensingcompress/v2/phase2c_controls.py:26–37`; `tests/test_v2_phase2c_controls.py:37–38`.

A 200-site lognormal example produced:

- Original units — `0.58357323739655`
- Rescaled by 1,000 — `0.58357323739656`

The discrepancy is approximately \(10^{-14}\). The mathematical definition is correct. Use numerical tolerance when testing floating-point descriptors.

#### P2-02. Target-aware labeling disappears from aggregated rotation summaries

**Locations:** `sensingcompress/v2/phase2c_controls.py:750–754`; `scripts/v2/run_phase2c_l0_controls.py:173–174`; `sensingcompress/v2/phase2a.py:382–405`.

Detailed placement rows correctly identify both target-aware comparators. The aggregated summary drops `target_aware_upper_bound`.

Preserve the classification in summary exports to prevent downstream interpretation errors.

#### P2-03. Nonpositive epoch counts permit untrained benchmark results

**Locations:** `scripts/v2/benchmark_phase2c_d4_and_l2.py:106–125,226–234`; `sensingcompress/v2/transformer_d4.py:165–199`.

`--epochs 0` permits evaluation of initialized weights and calculation of projected compute costs.

Reject nonpositive epoch and batch-size arguments before benchmarking.

## 3. Confirmed correct behavior

The following components passed source inspection and applicable synthetic verification.

| Component | Conclusion |
|---|---|
| FeederBW exclusive UTC cutoff | Correct before aggregation |
| Four-channel common minute and hourly masks | Correct |
| Voltage grouping outer validation isolation | Correct |
| Explicit origin-specific weather construction | Correct |
| Weather `max()` lookup | Protected by `_training_plan` on the runner path |
| LamaH discharge cutoff | Correct |
| `degimpact` | Retrospective-only metadata, no prospective use identified |
| Outer validation isolation | Preserved throughout fitting and model selection |
| Independent MI covariance search | Correct eligible grid, folds and common targets |
| Target-aware comparator separation | Preserved in general placement and Q3 selection |
| \(R_\alpha\) endpoint correspondence | Correct |
| Physical rewiring invariants | Correct |
| Four directed operators | Symmetric PSD |
| Travel-time operator | Sensitive to direction and relative edge weights |
| Option A shrinkage and upper quantile | Correct |
| Option B stratification and escalation | Correct |
| Non-monotone budget search | Correct |
| Three-endpoint denominator arithmetic | Correct |
| D4 constrained attention | Correct pre-softmax masking and isolated-target fallback |
| D4 temporal and target causality | Mutation probes passed |
| D4 chronological early stopping | Correct training-suffix separation |
| Legacy D4 compatibility | Bit-identical across all five variants |

For \(R_\alpha\), the implemented weight

\[
w_i(\alpha)=\left(\frac{\sigma_i}{\sigma_{\mathrm{ref}}}\right)^{2\alpha}
\]

correctly reduces to the supported standardized objective at \(\alpha=0\) and a positive scalar multiple of the physical objective at \(\alpha=1\). Both preserve the corresponding greedy placement criterion.

The Q3 endpoint implementation correctly distinguishes 36 layout-threshold queries per general policy from 12 per fixed-layout policy, with distinct achieved-budget accounting and conditional false-feasible and false-abstention denominators.

## 4. Verification limitations and release decision

All locally available PyTorch installations are CPU-only. The checkout contains archived Phase 2B results and manifests, while the corresponding real materialized split arrays are absent.

Static inspection of `transformer_d4.py:131–169,187–215` found no CPU/CUDA tensor-placement mismatch. Real CUDA execution and large-scale L2 memory qualification remain unverified.

The synthetic tests and numerical compatibility checks establish substantial implementation correctness. The four reproduced P0 defects prevent strict historical replay and cutoff compliance from being certified.

**Release decision: HOLD the remote pilot until P0-01 through P0-04 are corrected and independently retested.**

AUDIT_VERDICT: FAIL_HAS_P0