# Round 9 — Tier-L Forensic Ground-Truth Audit

```text
AUDIT_VERDICT: PASS_NO_P0
OPEN_P0_COUNT: 0
OPEN_P1_COUNT: 2
OPEN_P2_COUNT: 1
R8-P1-01: RESOLVED
R8-P1-02: PARTIAL
PHASE2D_STATUS: NO_ROUND9_ACCESS_EVIDENCE
```

**The frozen scientific code, scored-report hashes, suite separation and reported numerical comparisons pass verification.** I identified one material historical-exposure omission and one D4 custody-evidence gap. Neither establishes actual contamination of the frozen v2 predictions or an unauthorized validation read.

The zero-legacy-history interpretation of the EEA–USGS sensitivity stratum must be withdrawn pending historical reconciliation.

| Audit reference | Value |
|---|---|
| Repository | `D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility` |
| Freeze baseline | `745e96da` |
| Audited HEAD | `6576dd30f56816a1b4749f5f1e8f2b20720ddb76` |
| Verification | Read-only Git inspection and inline Python 3.13.12 |
| Repository modifications | None |
| Remote execution | None |

[Round 9 results directory](workflow/03_diagnosis/batch_009_phase2c_stage3c_l2_eval_and_d4_sweep/results)

---

## 1. Itemized findings

### P0 — None established

No evidence of frozen scientific code modification, digest substitution, mixed-suite scoring, numerical fabrication, silent target removal or Round 9 protected-window access was found.

### P1-01 — Historical EEA exposure contradicts the zero-legacy-history designation

**Status — R8-P1-02 remains partially resolved.**

The [pre-access release record, lines 26–28](workflow/03_diagnosis/batch_009_phase2c_stage3c_l2_eval_and_d4_sweep/results/stage3c1_preaccess_release_record.md#L26) states that legacy chat logs contained zero EEA hits and prespecifies EEA plus USGS as the strict zero-legacy-history sensitivity.

The repository directly contradicts that assertion.

I extracted historical Stage 2 results from Git at `745e96da`, establishing that the following records already existed before Round 9.

```text
eea_hourly_pm25_europe_L2 9 669 61368 train_years=2018-2022;val_year=2023;test_year=2024
eea_hourly_pm25_germany_L0 9 167 61368 train_years=2018-2022;val_year=2023;test_year=2024
eea_hourly_pm25_west_central_europe_L1 9 359 61368 train_years=2018-2022;val_year=2023;test_year=2024
webtris_m25_L0 9 735 8064 train_weeks=1-8;val_weeks=9-10;test_weeks=11-12
webtris_major_motorways_L1 9 3229 8064 train_weeks=1-8;val_weeks=9-10;test_weeks=11-12
webtris_all_active_L2 9 6521 8064 train_weeks=1-8;val_weeks=9-10;test_weeks=11-12
coords prefreeze 669
```

Supporting evidence includes:

- [Legacy EEA execution log](docs/eea_pm25_execution_log.md#L18), documenting the 2018–2024 hourly series and the inclusion of 2022 in training.
- [Legacy EEA Stage 2 results](figures/revision/stage2_masked_st_transformer/stage2_masked_st_transformer_eea_hourly_dim8.csv), containing nine evaluated rows per scale.
- [Legacy EEA station coordinates](figures/revision/map_source/eea_hourly_pm25_europe_L2_coords.csv), containing 669 distinct station codes.
- [Round 6 historical inventory](workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/phase2c_prescale_hardening_summary.md#L149), documenting both legacy EEA and WebTRIS cohorts.

The Round 9 reconciliation contains the following recovered source sizes.

```text
WebTRIS  [735, 743, 728, 3105, 743, 728, 3105]
EEA      [146, 368, 146, 368]
USGS     [617, 617, 2508, 617, 2508]
```

The legacy EEA cohorts of 167, 359 and 669 stations and the legacy WebTRIS L1 cohort of 3,229 sites are absent from that reconciliation.

The exact intersection between the 669 legacy EEA stations and the 219 frozen EEA sentinels remains unresolved. The legacy evaluation history itself is established.

**Required correction.** Preserve all existing forecasts, outcomes, scores and denominators. Complete the metadata-only historical-ID intersection and correct the reporting designation under the [Round 8 exposure rule](workflow/03_diagnosis/batch_008_phase2c_stage3b_fixes_and_blind_freeze/04_triage_decision.md#L22). Until then, the 72-record sensitivity remains a valid numerical EEA–USGS contrast with unsupported zero-history status.

I retain P1 severity because the evidence establishes an incomplete historical reconciliation without establishing an actual v2 validation leak or contaminated forecast fit. The historical-novelty claim remains blocked.

### P1-02 — The 84 D4 canary repeats are reported only as an aggregate count

[Stage 3C-2 compact summary, line 44](workflow/03_diagnosis/batch_009_phase2c_stage3c_l2_eval_and_d4_sweep/results/stage3c2_option_a_d4_compact_summary.json#L44) contains:

```json
"potential_canary_repeat_fits_tagged": 84
```

Independent comparison with the Round 7 CUDA canaries gives exactly 84 potential repeated configurations.

However, the compact archive contains no individual design hashes, repeat identities, per-seed records or original rotation JSONs. The [Round 8 decision, line 42](workflow/03_diagnosis/batch_008_phase2c_stage3b_fixes_and_blind_freeze/04_triage_decision.md#L42) explicitly requires canary-repeat design-hash tagging.

**Required correction.** Recover the existing compact per-fit tagging evidence from the original execution records, if available. Preserve the 756-fit accounting and identify the 84 potentially repeated fits separately.

### P2-01 — Slice-win counts refer to log loss alone

The [Path I analysis](workflow/03_diagnosis/batch_009_phase2c_stage3c_l2_eval_and_d4_sweep/results/stage3c_path1_path2_analysis.json#L1144) reports `slice_wins_vs_all6_nulls` without identifying the score in the field name.

For USGS CONUS, the distinction matters.

| Model | Log-loss wins | Brier wins | Wins on both |
|---|---:|---:|---:|
| `path_a` | 8/12 | 6/12 | 6/12 |
| `path_a_common_size_prior` | 9/12 | 7/12 | 7/12 |
| `path_b` | 9/12 | 7/12 | 7/12 |

All stored counts are correct for log loss. Explicitly identify that metric when reporting the results.

---

## 2. Check 1 — Frozen scientific code immutability

**PASS.**

Executed:

```powershell
git diff --exit-code 745e96da..HEAD -- sensingcompress/ scripts/v2/run_stage3b_blind_freeze.py scripts/v2/run_phase2c_prescale_diagnostics.py scripts/v2/build_stage3b_roster_and_crosswalk.py scripts/v2/export_stage3b_descriptors.py
```

Exact verification output:

```text
frozen_diff_exit=0
git diff bytes = 0 files = 48
```

Executed:

```powershell
git diff --name-status 745e96da..HEAD -- ':!workflow/'
```

Exact output:

```text
A	scripts/v2/audit_stage3b_historical_exposure.py
A	scripts/v2/run_stage3c_single_shot.py
A	tests/test_v2_stage3c_single_shot.py
```

The three production/test additions match the authorized scope.

### Single-shot implementation review

| Control | Code evidence | Result |
|---|---|---|
| Exclusive file creation | [Lines 65–73](scripts/v2/run_stage3c_single_shot.py#L65) | PASS |
| Separate suite initialization | [Lines 161–182](scripts/v2/run_stage3c_single_shot.py#L161) | PASS |
| Allowlist, roster and freeze verification | [Lines 192–206](scripts/v2/run_stage3c_single_shot.py#L192) | PASS |
| Per-panel attempt reservation and failure retention | [Lines 250–292](scripts/v2/run_stage3c_single_shot.py#L250) | PASS |
| Mechanistic custody and override rehashing | [Lines 295–325](scripts/v2/run_stage3c_single_shot.py#L295) | PASS |
| Exclusive scoring and completion receipts | [Lines 328–354](scripts/v2/run_stage3c_single_shot.py#L328) | PASS |
| Design verification before validation access | [Frozen runner, lines 121–145](scripts/v2/run_phase2c_prescale_diagnostics.py#L121) | PASS |

No silent bypass was identified in the inspected execution path.

The wrapper's independently computed SHA-256 matches the pre-access record.

```text
f3ed9b0ac91ba359150af16ae53e2d8fc0ebba8016bdf3c341a367fd0749aaa7
```

---

## 3. Check 2 — Pre-access closure and custody

### 3.1 Frozen commitments

The [GPU2 remote verification receipt](workflow/03_diagnosis/batch_009_phase2c_stage3c_l2_eval_and_d4_sweep/results/gpu2_remote_rehash_receipt.txt) reports:

```text
PASS 8/8 host byte hashes, 4/4 canonical objects, 24 slice hashes
```

The structured ledger and Round 8 commitments agree.

```text
roster_sha256
78f8e59c23dd970507498ccfeb88735b8bf5c34f54dfbc7fb99c47fc4f4ad705

export_sha256
cf7c82fcd703d2664ce62af5bf2318ece57eb0555369076babd8cef414fe11cd

primary_freeze_sha256
80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde

retro_freeze_sha256
82955a211274c9f91edd2c55171c0c39bc2a136d5006d2e5f4604870b1a434bc

allowlist_sha256
3929cf38045b16c4fdabbf1be9f5a23e64128145fbc212a0c9ddbd2f8c3e323a
```

Independent local verification output:

```text
R8 byte ledger entries 8 local copies 4 exact 4
pin_matches=5/5 allowlist=3929cf38045b16c4fdabbf1be9f5a23e64128145fbc212a0c9ddbd2f8c3e323a
```

Both the ledger and historical-exposure receipts report `val_files_opened = 0`.

### 3.2 Commit chronology

Git commit timestamps converted to UTC:

| Event | UTC timestamp | Commit |
|---|---|---|
| R8-P1-01 wrapper and GPU2 rehash receipt | Dec 25 12:40:07 | `f8946af2` |
| R8-P1-02 reconciliation and pre-access declaration | Dec 25 13:28:47 | `380b1611` |
| Earliest recorded L2 panel start | Dec 25 13:36:17.993038 | WebTRIS |
| EPA scoring completed | Dec 25 14:35:18.655062 | Receipt |
| D4 summary committed | Dec 25 14:30:53 | `fafe5add` |
| Primary scoring completed | Dec 27 23:16:14.507198 | Receipt |
| Scored reports and structured ledger committed | Dec 27 23:45:16 | `6576dd30` |

Exact timing output:

```text
preaccess_to_first_start 0:07:30.993038
```

The pre-access declaration precedes every recorded L2 panel start.

The structured `ledger_verification_receipt.json` was committed with the final results. The earlier plain-text GPU2 rehash receipt independently establishes the pre-access verification record.

### 3.3 Historical sentinel reconciliation

| Panel | Held per rotation | Union | Sources | Reported overlap |
|---|---:|---:|---:|---:|
| WebTRIS | 608 | 1,824 | 7 | 0 |
| EEA | 73 | 219 | 4 | 0 |
| USGS CONUS | 778 | 2,334 | 5 | 0 |
| **Total** | **1,459** | **4,377** | **16** | **0** |

All 48 source-by-rotation entries and 16 union entries report zero overlapping-window and any-window intersection. All three disjointness flags are true, and all three `unrecoverable_sources` arrays are empty.

The legacy WebTRIS 6,521-versus-6,080 distinction was disclosed before access. Historical EEA completeness is addressed in P1-01.

### 3.4 Every mechanistic custody receipt

All six `mech_json_sha256` values match their corresponding release-completion entries, including release ID, suite and frozen commitments.

| Panel | SHA-256 prefix | Exit | Match |
|---|---|---:|---|
| `eea_europe_L2` | `a4a6db1f63def5d0` | 0 | PASS |
| `webtris_all_active_L2` | `31a161522418fe85` | 0 | PASS |
| `usgs_conus_L2_q` | `907bbc6f4f1a0332` | 0 | PASS |
| `simbench_L2` | `7ebcb171cdd26f34` | 0 | PASS |
| `tamu_voltage_N10000` | `b8a706f4f120941a` | 0 | PASS |
| `epa_us_L2` | `b5aa2538db5112ab` | 0 | PASS |

### 3.5 Independent scored-report SHA-256

Computed using `hashlib.sha256` over both local file bytes and `git show HEAD:<path>` bytes.

```text
primary_5l2 2026-12-27T23:16:14.507198+00:00 25359df305f7d9e037825c30211d88173c87d947f1bdf2afa1b2472c21789a12
retrospective_epa_l2 2026-12-25T14:35:18.655062+00:00 ac28022c9e5a82282781f0d6e38174d4be13d88ced412d28d4f3c8114a0c654d
```

**Both match exactly.**

### 3.6 Suite separation

| Property | Primary | Retrospective |
|---|---:|---:|
| Target panels | 5 | 1 |
| Target records | 180 | 36 |
| Scored records | 180 | 36 |
| EPA target records | 0 | 36 |
| Training rows per slice | 51 | 45 |
| EPA training rows per slice | 6 | 0 |

The retrospective suite excludes the EPA parent from every training fold. All 12 slices in each suite have complete test-index coverage.

---

## 4. Check 3 — Independent numerical reconstruction

**PASS at archived reporting precision.**

I ran inline `python -X utf8 -B -` verification directly against the five requested JSON files and the Round 8 frozen forecast summary.

The reconstruction used the stored leave-one-family influence and the parent-macro definition in [scaling_protocol.py](sensingcompress/v2/scaling_protocol.py#L723).

For five equally weighted parents, each parent score can be recovered as

\[
S_p=S_{\mathrm{all}}-4\left(S_{-p}-S_{\mathrm{all}}\right).
\]

Conditional budget metrics were reconstructed using the hit-bearing parents in each slice.

### 4.1 Exact verification output

```text
suites=2 slices=24 denominators=180/180+36/36 excluded=0 retro_EPA_training_rows=0
non-null deltas primary=1728 retro=1152 max_error=0.0
family_LOPO_macro_max_error=1.1546319456101628e-14
strata=14 models=10 metrics=1120 numeric=1080 NA=40 rounded_mismatches=0 log_wins=42/42
file_max_diff=4.440892098500626e-16 max_stored_vs_unrounded=4.991014252908599e-05
path_a 0.7630207251352309 0.763
```

The full-precision arithmetic reconstruction satisfies the requested `<1e-12` tolerance.

The archived Path I numerical fields are rounded to four decimal places. Consequently, direct comparisons against those displayed fields yield differences up to approximately \(5\times10^{-5}\). All 1,120 fields agree after applying their stored precision, including the 40 legitimately undefined conditional metrics.

### 4.2 All ten models — Primary 180 targets

| Model | Overall | Std | Phys | Binary | Conditional | Brier | Hit MAE |
|---|---:|---:|---:|---:|---:|---:|---:|
| `null_const_count` | 2.3036 | 2.0703 | 2.5370 | 1.4288 | 1.9704 | .4019 | 2.6582 |
| `null_const_frac` | 1.9344 | 1.7912 | 2.0775 | .9299 | 2.2499 | .3247 | 3.1998 |
| `null_size_only` | 2.7120 | 2.4797 | 2.9443 | 1.9700 | 1.6668 | .4439 | 2.0478 |
| `null_size_only_common_size_prior` | 2.1850 | 2.0089 | 2.3612 | 1.2977 | 1.9985 | .3967 | 2.6378 |
| `null_size_only_hazard` | 2.1850 | 2.0089 | 2.3612 | 1.2977 | 1.9985 | .3967 | 2.6378 |
| `null_size_only_hazard_matched_reg` | 2.4769 | 2.3154 | 2.6384 | 1.7384 | 1.6622 | .4418 | 2.0070 |
| **`path_a`** | **.7630** | **.6175** | **.9085** | **.2497** | **1.1573** | **.0864** | **.8376** |
| `path_a_common_size_prior` | .7073 | .5793 | .8353 | .2217 | 1.0838 | .0764 | .7676 |
| `path_b` | .7297 | .6156 | .8438 | .2238 | 1.1341 | .0742 | .7701 |
| `path_b_capacity_size` | .7297 | .6156 | .8438 | .2235 | 1.1347 | .0742 | .7705 |

`path_a` remains the registered primary specification.

### 4.3 All 12 primary slices

Each slice contains 15 scored records. The best null is selected independently for each metric.

| Placement | Service | ε | Hits | Path A | CSP | Path B | Best null | A Brier | Best null Brier |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| P2_phys | Physical | .25 | 7 | 1.1314 | 1.0438 | 1.1100 | 2.1432 | .1141 | .2821 |
| P2_phys | Physical | .50 | 9 | .9616 | .9548 | .8156 | 2.1967 | .2290 | .3663 |
| P2_phys | Std | .25 | 6 | .8367 | .7855 | .8283 | 1.8258 | .0009 | .2421 |
| P2_phys | Std | .50 | 6 | .2065 | .2064 | .2016 | 1.6722 | .0261 | .3927 |
| P2_std | Physical | .25 | 6 | .6931 | .6291 | .7025 | 2.0388 | .0426 | .2873 |
| P2_std | Physical | .50 | 9 | .8917 | .8910 | .8163 | 2.1945 | .1772 | .3557 |
| P2_std | Std | .25 | 6 | .6438 | .6360 | .6317 | 1.7628 | .0009 | .2429 |
| P2_std | Std | .50 | 6 | .7143 | .7142 | .7843 | 1.8767 | .1951 | .4384 |
| MI | Physical | .25 | 6 | .8450 | .5613 | .7153 | 1.8287 | .0897 | .2814 |
| MI | Physical | .50 | 9 | .9282 | .9316 | .9029 | 2.0630 | .0762 | .3407 |
| MI | Std | .25 | 6 | .7917 | .6211 | .7337 | 1.6960 | .0006 | .2423 |
| MI | Std | .50 | 6 | .5122 | .5128 | .5142 | 1.9138 | .0844 | .4240 |

CSP denotes `path_a_common_size_prior`.

**All four fitted models beat all six null labels on both primary scores in all 12 slices.**

### 4.4 All strata, individual panels, LOPO drops and EPA

The following table reports independently reconstructed `path_a` metrics. The final column gives log-loss slice wins for Path A, CSP and Path B, respectively, each out of 12.

| Stratum | N | Hits | Censored | Overall | Std | Phys | Binary | Conditional | Brier | MAE | Wins |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| All primary | 180 | 82 | 98 | .7630 | .6175 | .9085 | .2497 | 1.1573 | .0864 | .8376 | 12/12/12 |
| Operational real | 108 | 46 | 62 | .9043 | .7641 | 1.0445 | .3356 | 1.4053 | .1127 | 1.2347 | 12/12/12 |
| EEA + USGS | 72 | 10 | 62 | .6784 | .4156 | .9413 | .5032 | 1.3322 | .1691 | 1.0063 | 12/12/12 |
| Synthetic power | 72 | 36 | 36 | .5511 | .3977 | .7046 | .1209 | .8605 | .0469 | .4025 | 12/12/12 |
| EEA | 36 | 0 | 36 | .3196 | .0762 | .5629 | .3196 | — | .1121 | — | 12/12/12 |
| WebTRIS | 36 | 36 | 0 | 1.3560 | 1.4611 | 1.2509 | .0003 | 1.3556 | .0000 | 1.1865 | 7/11/9 |
| USGS | 36 | 10 | 26 | 1.0373 | .7550 | 1.3196 | .6867 | 1.3322 | .2261 | 1.0063 | 8/9/9 |
| TAMU | 36 | 0 | 36 | .2418 | .0030 | .4807 | .2418 | — | .0938 | — | 12/12/12 |
| SimBench | 36 | 36 | 0 | .8605 | .7925 | .9285 | .0000 | .8605 | .0000 | .4025 | 12/12/12 |
| Drop EEA | 144 | 82 | 62 | .8739 | .7529 | .9949 | .2322 | 1.1573 | .0800 | .8376 | 12/12/12 |
| Drop WebTRIS | 144 | 46 | 98 | .6148 | .4067 | .8229 | .3120 | .9586 | .1080 | .4836 | 12/12/12 |
| Drop USGS | 144 | 72 | 72 | .6945 | .5832 | .8057 | .1404 | 1.1080 | .0515 | .7945 | 12/12/12 |
| Drop TAMU | 144 | 82 | 62 | .8933 | .7712 | 1.0155 | .2517 | 1.1573 | .0845 | .8376 | 12/12/12 |
| Drop SimBench | 144 | 46 | 98 | .7387 | .5738 | .9035 | .2848 | 1.4053 | .1080 | 1.2347 | 12/12/12 |
| Retrospective EPA | 36 | 0 | 36 | .2210 | .0018 | .4403 | .2210 | — | .0849 | — | 12/12/12 |

All suites have zero zero-budget hits and zero unestimable records.

### 4.5 Path II stress tests

Exact verification output, ordered by physical 0.25, physical 0.50, standardized 0.25 and standardized 0.50:

```text
P2_phys tamu_voltage_N10000 [0, 0, 0, 0]
P2_phys simbench_L2 [3, 3, 3, 3]
P2_phys usgs_conus_L2_q [1, 3, 0, 0]
P2_phys webtris_all_active_L2 [3, 3, 3, 3]
P2_phys eea_europe_L2 [0, 0, 0, 0]
forecast_means=120 losses=80 max_delta=4.99061378567e-05
```

All 60 rotation-level records reconcile to their displayed precision.

- **TAMU versus SimBench:** Physical 0.25 produces zero versus three hits, consistent with the extremely different frozen achievability forecasts.
- **USGS CONUS:** Physical service produces four hits across the six relevant records. Standardized service produces none.
- **WebTRIS:** All 12 records are positive hits.
- **EEA:** All 12 records are right-censored.

### 4.6 Q3 budget sufficiency

Independent aggregation reproduced all 510 stored aggregate fields.

```text
option_b_regime_envelope FF=0/87 FA=9/96 boundary_FF=0/4
option_a_partial_pool FF=0/81 FA=15/96 boundary_FF=0/3
pooled_legacy FF=5/94 FA=6/96 boundary_FF=1/7
Q3 fields 510
```

| Primary predictor | False feasible | False abstention | Successful declarations |
|---|---:|---:|---:|
| Option B | 0/87 | 9/96 | 87 |
| Option A | 0/81 | 15/96 | 81 |
| Pooled legacy | 5/94 | 6/96 | 89 |

These totals correspond to `mask_averaged_mismatched_risk`.

The Q3 denominator of 96 achievable queries and the scaling denominator of 82 positive hits are consistent with their different evaluation definitions in [phase2c_controls.py](sensingcompress/v2/phase2c_controls.py#L1470).

### 4.7 TAMU standardized parameter audit

Exact output:

```text
TAMU CSP eps=0.25 mu, sigma, z, p 15.5884 0.8839 -7.7388 0.00043540282888809037
TAMU CSP eps=0.50 mu, sigma, z, p 15.1954 0.4548 -14.176 6.973179587299965e-07
```

The probability decrease is arithmetically supported by the separately fitted parameters. The reduction in the fitted scale parameter moves the standardized maximum-budget threshold further into the lower tail.

All six audited model/tolerance combinations reconcile with the frozen forecasts.

### 4.8 USGS service-divergence decomposition

```text
USGS ratio checks=18 partitions=18 subset gain checks=90 verify_fields=12 max_recorded_diff=2.220446049250313e-16
```

The maximum recorded discrepancy satisfies `<1e-6`.

| Rotation | Budget | Physical relative RMSE | Standardized RMSE |
|---|---:|---:|---:|
| r0 | 350 | .2834 | 1.0444 |
| r0 | 1,400 | .2553 | .9410 |
| r1 | 350 | .3435 | 1.3599 |
| r1 | 1,400 | .2960 | 1.2956 |
| r2 | 350 | .2754 | .9294 |
| r2 | 1,400 | .2345 | .8597 |

The physical and standardized threshold outcomes are internally consistent.

---

## 5. Check 4 — Stage 3C-2 Option A CUDA D4 sweep

**Accounting and reported comparison arithmetic pass. Individual repeat tagging remains unverified.**

### 5.1 Independent accounting

```text
hashes=12/12 FeederBW_groups=121 files=12 fits=756 baselines=72 groups=36 scores/group=23
best_D4_wins=5/12 full_D4_wins=1 fallback_tables=7 canary_candidates=84 reported=84
```

| Quantity | Independent result |
|---|---:|
| Named remote files | 12 |
| D4 fits | 756 |
| D1/D3 baseline scores | 72 |
| Total scores | 828 |
| Aligned groups | 36 |
| Scores per group | 23 |
| External anchor digest matches | 12/12 |
| FeederBW voltage groups | 121 |
| Reported disjoint rotation sets | 4/4 |
| Reported nonfinite values | 0 |
| Potential canary repeats | 84 |
| L2/TAMU identifiers in D4 summary | 0 |

The 12 anchor commitments independently match the earlier Round 5 FeederBW/LamaH and Round 7 PeMS/EPA manifests.

### 5.2 Every natural-RMSE comparison

All 24 minimum selections and all 12 signed differences were independently recomputed from the seven D4 and two linear entries using decimal arithmetic.

Exact output:

```text
epa_ca_L0 6 temporal_only 6.063494 D3 6.041815 +0.021679
epa_ca_L0 11 temporal_only 5.873822 D3 5.831564 +0.042258
epa_ca_L0 28 temporal_only 5.376098 D3 5.274610 +0.101488
feederbw_4ch_p_mean 20 temporal_only 5.931697 D3 5.521021 +0.410676
feederbw_4ch_p_mean 40 temporal_only 5.639482 D3 5.246312 +0.393170
feederbw_4ch_p_mean 100 signed_readout 5.425311 D3 5.043117 +0.382194
lamah_ce_L0_q_aspub 88 signed_readout 5.825540 D3 6.754155 -0.928615
lamah_ce_L0_q_aspub 175 signed_readout 5.552217 D3 6.141139 -0.588922
lamah_ce_L0_q_aspub 437 signed_readout 5.793645 D3 5.947471 -0.153826
pems_d4_fwy101_L0 68 signed_readout 40.292299 D1 39.341250 +0.951049
pems_d4_fwy101_L0 135 signed_readout 33.004011 D3 34.309476 -1.305465
pems_d4_fwy101_L0 337 signed_readout 29.667931 D1 30.442649 -0.774718
```

The final column is best D4 minus best linear RMSE.

| Anchor | Best-D4 wins |
|---|---:|
| LamaH-CE | 3/3 |
| PeMS | 2/3 |
| EPA | 0/3 |
| FeederBW | 0/3 |
| **Total** | **5/12** |

The unselected `D4_full` variant wins only **1/12** comparisons. The distinction is material when describing nonlinear performance.

---

## 6. Check 5 — Sealed gates and repository hygiene

### 6.1 Phase 2D

The six authorized development windows reconcile exactly to the Round 8 allowlist.

```text
allowed_DEV_windows Counter({('2022-01-01', '2022-12-31'): 3, ('2016-07-01', '2016-09-30'): 2, ('2024-02-12', '2024-03-03'): 1})
exposure_windows {('2022-01-01', '2022-12-31'), ('2024-02-12', '2024-03-03')}
D4_L2_markers 0
```

No Round 9 NOAA GHCNh E1 acquisition, locked-window outcome, or unauthorized target appeared in the audited results. The only explicit E1 reference in the results directory is the [pre-access seal declaration](workflow/03_diagnosis/batch_009_phase2c_stage3c_l2_eval_and_d4_sweep/results/stage3c1_preaccess_release_record.md#L37).

The older EEA 2023–2024 evaluation history identified in P1-01 predates Round 9.

### 6.2 Credentials, binary files and nonfinite values

Exact inline verification output:

```text
batch009 tracked=21 staged_changes=0 working_files=23 untracked=2
untracked ['00_round_prompt_injection.md', '02_codex_audit.md']
binary=0 >10MB=0 max_bytes=820509 credential_patterns=[]
receipt_json=16 numeric_values=24806 nonfinite=0
```

No credential, token, API-key or private-key pattern was detected in the inspected batch. All files are text, and the largest file is 820,509 bytes.

### 6.3 Historical batches

The literal comparison from `745e96da` includes four subsequent Round 8 archival additions.

```text
508aa570 Archive Round 8 Tier-W review, probes, triage decision, and ROADMAP update
```

Those additions are:

```text
03_web_diagnosis.md
04_triage_decision.md
web_attachments/Round8_TierW_Checks.py
web_attachments/Round8_TierW_Review.md
```

The historical-batch comparison from the completed Round 8 archive commit gives:

```text
round9_earlier_batches_diff_exit=0
```

The working-tree status contains exactly the following relevant untracked files:

```text
?? workflow/03_diagnosis/batch_008_phase2c_stage3b_fixes_and_blind_freeze/03_web_diagnosis.md.meta.json
?? workflow/03_diagnosis/batch_009_phase2c_stage3c_l2_eval_and_d4_sweep/00_round_prompt_injection.md
?? workflow/03_diagnosis/batch_009_phase2c_stage3c_l2_eval_and_d4_sweep/02_codex_audit.md
```

Batches 001–008 have zero tracked Round 9 modifications. The Batch 008 `.meta.json` exists and remains untracked.

---

## 7. Verification boundaries

The following evidence is absent from the local compact archive:

- Four original remote Stage 3B ledger objects, including the complete frozen prediction distributions.
- Original mechanistic curve JSONs, release locks and attempt locks.
- Complete historical site-ID intersections against legacy EEA and WebTRIS cohorts.
- Twelve original D4 rotation outputs, individual design tags and per-seed aligned scores.
- Raw USGS residual arrays and individual Q3 query decisions.
- Complete scheduler and filesystem-access histories establishing universal absence of unauthorized reads.

Accordingly, remote execution facts are distinguished from independently reproduced local arithmetic. The reported `4.440892098500626e-16` pre-rounding reconciliation is consistent with the independently reconstructed scores, although the rounded analysis archive cannot reproduce that exact internal value.

No validation archives were opened, no experiments were rerun, and no repository files were written.

---

## Final disposition

```text
AUDIT_VERDICT: PASS_NO_P0
OPEN_P0_COUNT: 0
OPEN_P1_COUNT: 2
OPEN_P2_COUNT: 1

FROZEN_SCIENTIFIC_CODE_IMMUTABLE: PASS
R8-P1-01_CUSTODY: RESOLVED
R8-P1-02_HISTORICAL_EXPOSURE: PARTIAL
SCORED_REPORT_SHA256: PASS_2_OF_2
MECHANISTIC_CUSTODY_HASH_LINKS: PASS_6_OF_6
SUITE_SEPARATION: PASS
STAGE3C1_ARITHMETIC: PASS
STAGE3C2_ACCOUNTING: PASS
CANARY_REPEAT_INDIVIDUAL_TAGS: UNVERIFIED
ROUND9_PHASE2D_ACCESS_EVIDENCE: NONE_FOUND
REPOSITORY_WRITES: 0
```

**Preserve the existing frozen predictions and scored results.** The outstanding corrections concern historical-exposure classification and D4 repeat provenance. No numerical rerun or refreeze is justified by the present findings.

