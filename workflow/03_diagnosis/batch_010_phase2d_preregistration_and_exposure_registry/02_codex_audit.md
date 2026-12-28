# Round 10 — Tier-L Forensic Ground-Truth Audit

```text
AUDIT_VERDICT: FAIL_P0_FOUND
OPEN_P0_COUNT: 1
OPEN_P1_COUNT: 4
OPEN_P2_COUNT: 2
R10-P1-01: PARTIAL
R10-P1-02: PARTIAL
STAGE3C_ACCEPTED: YES
PHASE2D_DATA_ACCESS: SEALED
```

**The frozen scientific code, historical tracked artifacts, Stage 3C numerical results, and archived primary adapter parity receipt pass verification.** All 261 requested local tests passed.

I found one blocking defect in the prospective release ledger, four important implementation gaps, and two minor reporting or verification issues. No evidence of unauthorized Round 10 observational access was found.

| Audit reference | Value |
|---|---|
| Repository | `D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility` |
| Audited HEAD | `d5759e8a9e6c36e3a453e0e732cd7458950738b1` |
| Scientific freeze | `745e96da` |
| Historical archive baseline | `283c62d4` |
| Local environment | Python 3.13.12, PyArrow 23.0.1 |
| Repository modifications | None |
| External downloads | None |
| Real `val.npz` files opened | 0 |

[Round 10 results](workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results) · [Round 9 Tier-W decision](workflow/03_diagnosis/batch_009_phase2c_stage3c_l2_eval_and_d4_sweep/web_attachments/Round9_TierW_Review.md)

---

## 1. Itemized findings

### P0-01 — An archived ready attempt cannot be finalized

**Blocking release-ledger defect.**

[phase2d_registry.py, lines 349–423](sensingcompress/v2/phase2d_registry.py#L349) requires the previous attempt history to remain an exact prefix of the new ledger. It also rejects repeated attempt IDs and processes, and permits subsequent attempts only after technical failure.

The shipped [release fixture, lines 248–268](tests/test_v2_phase2d_registry.py#L248) contains an accepted evaluation attempt with `status="ready"`.

I retained that valid snapshot as `prior_attempts` and attempted both supported-looking ways of recording its eventual completion or failure.

Exact output:

```text
ready True
terminal update completed Attempt history must retain the entire prior ledger
terminal append completed Duplicate attempt or shared process
terminal update failed Attempt history must retain the entire prior ledger
terminal append failed Duplicate attempt or shared process
recovery starts before predecessor True
```

The last result also demonstrates that the validator accepts a recovery dated before the original evaluation started.

This prevents the registered pre-score state from progressing to a validated terminal record while preserving its history. It directly affects the required retention of failures and technical recovery.

**Required correction:** Allow a recorded `ready` attempt to reach exactly one terminal state while preserving its original identity, inputs, code, environment and attestation. Reject recoveries preceding their failed predecessors.

### P1-01 — The parity verifier does not unconditionally enforce the primary freeze

[phase2d_adapter.py, lines 194–205](sensingcompress/v2/phase2d_adapter.py#L194) defaults `expected_freeze_sha256` to `None` and explicitly forwards that value to the adapter constructor.

Consequently, it overrides the constructor's primary-freeze default. The CLI also accepts a caller-supplied digest.

Using the project's own synthetic exporter fixture, I obtained:

```text
synthetic digest f1b74856778edbaa884e2050cccfa6a3b9acad8853dd7632bd675b78760284bb
expected default passed 1800 0.0
expected f1b74856 passed 1800 0.0
expected 80baa188 freeze_sha256 does not match expected_freeze_sha256
```

The verifier enforces the 180-target design and canonical integrity. It does **not** independently require the primary `80baa188...` identity.

The actual production receipt contains the correct primary digest, and the recorded production command supplied it explicitly. That evidence remains valid.

**Required correction:** Bind production parity acceptance to the registered primary digest. Preserve synthetic replay for testing.

### P1-02 — Discrete interval calculation mishandles exact CDF ties

[phase2d_adapter.py, lines 25–37](sensingcompress/v2/phase2d_adapter.py#L25) applies `searchsorted` directly to floating-point cumulative probabilities.

A reachable example arises from the registered Level 2 prior. With 423 eligible stations, candidate capacity is 380. At tolerance 0.25, the analytical CDF satisfies

\[
F(10)=\frac{10}{190+10}=0.05.
\]

The correct lower endpoint is 10.

Exact independent output:

```text
C=380 F(10) 0.04999999999999994 {'lower': 19.0, 'upper': None, 'open_tail': True}
CDF tie .95 {'lower': 1.0, 'upper': None, 'open_tail': True}
tail .08 {'lower': 3.0, 'upper': None, 'open_tail': True}
```

The second example uses masses `[0.25, 0.35, 0.35, 0.05]` at `[1, 2, 5, no_hit]`. Its 95th percentile should be the finite budget 5.

Ordinary open-tail handling is correct. Exact percentile ties can incorrectly move an endpoint, including changing a finite upper bound into an open tail.

**Required correction:** Implement numerically stable discrete quantile comparisons and add both regression cases.

### P1-03 — Report coordinates are not reconciled with the registered station epoch

The [preregistration, line 11](docs/phase2d_e1_australia_preregistration_v1.md#L11) requires distinct physical epochs after relocation.

The harness checks catalog coordinates and retains raw report coordinates. However, [align_reports, lines 174–213](sensingcompress/v2/phase2d_e1_harness.py#L174) resolves reports through station ID alone.

Two synthetic FM12 reports sharing an identifier but differing by 13 degrees longitude were accepted into one physical site.

```text
report longitudes [132, 145] p0 [[1000.0, -5.0, 0.0], [1000.0, 10.0, 0.0]]
```

**Required correction:** Reconcile reported coordinates with the registered physical epoch before accepting the report. Require relocation reconciliation when they conflict.

### P1-04 — G3 installation budgets remain unspecified

The [G3 configuration](configs/phase2d_e1_australia_spec.json#L108) fixes ratios, layouts and decision margins. [freeze_g3_policies](sensingcompress/v2/phase2d_e1_harness.py#L463) accepts an externally supplied increasing budget grid.

The legacy development convention and Level 1 scaling convention differ materially.

Exact output at 300 eligible stations:

```text
N=300 legacy counts [15, 30, 60, 90, 150, 210]
C=270 scaling grid [1, 2, 5, 10, 13, 20, 27, 40, 54, 81, 135, 189]
G3 test budgets and passed [1.0, 3.0] True
```

The [development implementation](sensingcompress/v2/phase2c_controls.py#L1412) reaches 210 installations. The E1 Level 1 orders stop at 189.

The selected grid affects attainable service, declarations, abstentions and boundary coverage.

**Required correction:** Explicitly preregister the G3 budget convention and construct sufficiently long installation orders for that convention.

### P2-01 — G3 comparator frontier reporting is incomplete

[Lines 544–564](sensingcompress/v2/phase2d_e1_harness.py#L544) correctly suppress comparative gains when a comparator fails the risk ceiling or completely abstains.

The returned report contains individual operating points. The separate risk–coverage frontier requested in Round 9 Section 4 is absent.

### P2-02 — The frozen-file verification list contains a nonexistent filename

`sensingcompress/v2/phase2b_metrics.py` is absent from both `745e96da` and the current checkout.

The actual module is `sensingcompress/v2/phase2b.py`. I verified it separately and found zero changes.

---

## 2. Check 1 — Frozen scientific code and historical immutability

**PASS for committed scientific and historical content.**

Using the requested scientific paths and the historical batch pathspec, the Git verification produced:

```text
Stage3B diff exit=0
Batches diff exit=0
phase2b.py exit=0
Stage3C release diff exit=0
```

Independent baseline-object comparison:

```text
historical paths by batch {'001': 27, '002': 46, '003': 54, '004': 71, '005': 76, '006': 45, '007': 74, '008': 47, '009': 31}
missing at 745e96da ['sensingcompress/v2/phase2b_metrics.py']
745e96da 15 files {'EOL_only': 11, 'exact': 4} skipped 0
745e96da 1 files {'exact': 1} skipped 0
283c62d4 471 files {'exact': 418, 'EOL_only': 53} skipped 0
745e96da commits touching paths 0
745e96da diff --numstat bytes HEAD/worktree 0 0
283c62d4 commits touching paths 0
283c62d4 diff --numstat bytes HEAD/worktree 0 0
```

All 16 actual scientific files and all 471 tracked historical files have unchanged Git content. Windows checkout line-ending conversion accounts for the raw-byte differences.

Three additional untracked historical workflow files exist:

```text
batch_008.../03_web_diagnosis.md.meta.json
batch_009.../00_round_prompt_injection.md
batch_009.../03_web_diagnosis.md.meta.json
```

They are outside the committed historical baseline. No tracked historical scientific result changed.

---

## 3. Check 2 — Exposure registry and Stage 3C sidecar

### 3.1 All 15 registered windows

**PASS.** The dated roles and approved purposes agree with the Round 9 rulings and applicable legacy evidence.

| Registered window | Status | Result |
|---|---|---|
| NOAA Australia 2022–2024 | `STRICT_BLIND_SEALED` | PASS |
| USGS CONUS 2023–2024 | `SEALED_ELIGIBLE` | PASS |
| USGS HUC-05 2023–2024 | `SEALED_ELIGIBLE` | PASS |
| USGS Mississippi 2023–2024 | `SEALED_ELIGIBLE` | PASS |
| Hub'Eau 2023–2024 | `SEALED_ELIGIBLE` | PASS |
| LamaH-CE 2016–2017 | `CONDITIONAL_SEALED` | PASS |
| WebTRIS Apr 1–Jun 30, 2024 | `SEALED_AFTER_OVERLAP_AUDIT` | PASS |
| WebTRIS Mar 4–24, 2024 | Legacy overlap | PASS |
| PeMS May 11–31, 2026 | `SEALED_AFTER_OVERLAP_AUDIT` | PASS |
| PeMS May 4–10, 2026 | Legacy overlap | PASS |
| EPA 2023–2024 | Legacy overlap | PASS |
| EPA 2022 | `DEV_EXPOSED` | PASS |
| EEA 2023–2024 | Legacy overlap | PASS |
| TAMU/SimBench Q4 2016 | Legacy overlap | PASS |
| FeederBW Nov 2024–Mar 2025 | `DEV_ONLY` | PASS |

All five legacy-overlap entries use `V2_SEALED_WITH_LEGACY_V1_OVERLAP` and `robustness_only`. Both development exclusions use `dev_only_prohibited`.

The legacy evidence independently confirms:

- EPA daily — 72 records with `test_years=2023-2024`.
- EPA hourly — 27 records across three cohorts with `test_frac=0.30`.
- EEA hourly — 27 records across three cohorts with `val_year=2023;test_year=2024`.
- PeMS — historical coverage through 10 May 2026.
- WebTRIS — historical coverage through 24 March 2024.
- TAMU and SimBench — historical 2016 coverage and 30% test fractions.

The registry correctly treats the three USGS panels as one nested parent, with CONUS primary and the other two as sensitivities.

### 3.2 Registry enforcement

| Enforcement requirement | Finding |
|---|---|
| Unknown product, panel, version, quantity or unit | PASS |
| Strictest overlapping status | PASS |
| Transitive registered physical aliases | PASS |
| UTC and local-calendar rollover | PASS |
| Mixed or out-of-window source dates | PASS |
| Duplicate physical identities | PASS |
| Calendar extensions | PASS |
| Development versus outcome authorization | PASS |
| LamaH `degimpact` exclusion | PASS |
| Registry-wide release identity | PASS |
| Immutable attempt lifecycle | **FAIL — P0-01** |

Source-hash enforcement is enabled by default. The implementation brief explicitly permits disabling it through `require_source_sha256=False`.

```text
require_source_sha256 True Missing or invalid source_sha256
require_source_sha256 False strict_confirmation
```

Production authorization must retain the default source-hash requirement. The current registry contains namespace-level permissions without individual station rosters, as expected before inventory access.

### 3.3 Stage 3C numerical reconstruction

**PASS.** Independent reconstruction matched all 180 sidecar win counts across 15 strata, four models and three win definitions.

Selected Path A outputs:

```text
all_5_primary 12 12 12
operational_3_real 12 12 12
eea_usgs_mixed_history 12 12 12
descriptive_2_synthetic_10k 12 12 12
panel_webtris_all_active_L2 7 12 7
panel_usgs_conus_L2_q 8 6 6
retro_epa_l2 12 12 12
```

Columns are log-loss wins, Brier wins and joint wins. All five leave-one-parent-out comparisons returned `12 12 12`.

The corrected `eea_usgs_mixed_history` designation is present. USGS remains the sole operational panel designated `strict_zero_v1_v2_novel`.

**Exact loss decomposition**

\[
0.7630207251352309 =
0.24969653550351656+
\frac{82}{180}(1.1268091967525438).
\]

The separate parent-macro conditional mean is `1.1573158013824254`. The rounded identity is correct.

**USGS**

- Largest drainage-area quartile gain shares — `0.9887`, `0.9920`, `0.9833`.
- Range — **98.33%–99.20%**.
- Layer weights — `[0,0,1,0,0]`, screened nonlinear MI.
- Physical log loss — `1.3196` versus constant fraction `1.3140`.
- Standardized log loss — `0.7550` versus `1.1649`.
- All four individual losses against constant fraction are retained.

**Q3**

| Method | Declarations | Successes | FF | FA |
|---|---:|---:|---:|---:|
| Option A | 81 | 81 | 0 | 15 |
| Option B | 87 | 87 | 0 | 9 |
| Latest-three | 83 | 83 | 0 | 13 |
| Pooled legacy | 94 | 89 | 5 | 6 |

All six additional successes over Option A originate from USGS. The sidecar correctly retains USGS boundary coverage `1/8`, unmatched horizon and `max_delete_one_ff=5`.

**D4**

The [frozen transformer implementation](sensingcompress/v2/transformer_d4.py#L119) agrees with the recorded mechanism:

\[
\operatorname{softmax}(n_{\mathrm{retained}}w+\mathrm{bias})
+0.25(w-\operatorname{rowmean}(w)).
\]

Graph bias and configured output clipping are retained.

| Panel | Novel paired wins against D4_full |
|---|---:|
| EPA | 12/27 |
| FeederBW | 11/21 |
| LamaH-CE | 17/21 |
| PeMS | 27/27 |

The 756 fits reconcile to 84 repeats and 672 novel fits. Signed readout wins 5/12 comparisons against best linear.

The auxiliary export contains 72 rotation-level baseline scores and 36 aligned groups. Its FeederBW weather-graph digest matches both archived Round 5 references.

```text
b0bf2b009166f9e6d843f65880f15b7a04a6f24199b791424ba89ae7f108a93b
```

### 3.4 Independent digest verification

```text
local == gpu2 registry, E1 True True
registry canonical == receipt True
spec canonical == pin == receipt True
document UTF-8/LF == pin == receipt True
sidecar canonical 271b4bd7b5812a4bde110086bdee8e3acc7574a7b84b7cdb8cc19b42b097400b
NOAA pins matching brief and document 4
R8, R9, R10 adapter, spec digest agreement True
receipt max == field max <= tolerance True
```

Both historical score-report byte digests also match the Round 9 commitments.

```text
stage3c_primary_5l2_scored_report.json 25359df305f7d9e037825c30211d88173c87d947f1bdf2afa1b2472c21789a12
stage3c_retro_epa_scored_report.json ac28022c9e5a82282781f0d6e38174d4be13d88ced412d28d4f3c8114a0c654d
```

---

## 4. Check 3 — Frozen prediction-only adapter

### 4.1 Fitting prohibition

**PASS.**

[The adapter](sensingcompress/v2/phase2d_adapter.py#L113) retains serialized coefficients and directly evaluates the original interval kernels.

`fit`, `fit_models` and `refit` raise `RuntimeError`.

I independently replayed the synthetic suite with optimization and exporter functions patched to raise if invoked.

```text
fit/optimization calls 0 0 0 0
```

This covers the imported optimizer, `_fit_models`, `export_frozen_predictions` and `export_frozen_predictions_suite`. The synthetic fixture was constructed before disabling those functions.

### 4.2 Archived GPU1 primary parity receipt

**PASS for the recorded primary production comparison.**

Exact [receipt](workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/stage3b_primary_adapter_parity_receipt.json):

```json
{
  "status": "passed",
  "freeze_sha256": "80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde",
  "n_slices": 12,
  "n_targets": 180,
  "n_models": 10,
  "n_model_target_pairs": 1800,
  "tolerance": 1e-10,
  "max_abs_error": 1.7763568394002505e-15,
  "max_abs_error_by_field": {
    "log_probabilities": 1.7763568394002505e-15,
    "probabilities": 1.1102230246251565e-16,
    "no_hit_probability": 0.0,
    "achievability": 0.0,
    "expected_log_budget": 8.881784197001252e-16
  },
  "npz_access": "blocked",
  "npz_files_opened": 0
}
```

The digest matches the Round 8 primary freeze, Round 9 verification ledger, Round 9 scored report and Round 10 E1 specification.

### 4.3 Actual Scheduleurm execution history

I inspected the existing local Scheduleurm queue and retained watcher crash records after the MCP task lookup was unavailable.

| Task | Node | Terminal state | Evidence |
|---|---|---|---|
| `t49800` | Unassigned | Cancelled | No recorded start |
| `t49801` | GPU1 | Exit 1 | Chained primary and retrospective verification |
| `t49802` | GPU1 | Exit 1 | Existing primary receipt |
| `t49803` | GPU1 | Exit 1 | Python 3.10 UTC import error |
| `t49804` | GPU1 | Exit 1 | Existing primary receipt |
| `t49805` | GPU1 | Exit 1 | Existing primary receipt |
| `t49806` | Unassigned | Cancelled | No recorded start |
| `t49807` | GPU2 | **Exit 0** | Registry, E1 and pytest verification |

Exact retained failures:

```text
ValueError: Expected 180 targets across the 12 Stage 3B slices
```

```text
FileExistsError: [Errno 17] File exists: 'output/r10_phase2d_prereg/stage3b_primary_adapter_parity_receipt.json'
```

```text
ImportError: cannot import name 'UTC' from 'datetime' (/home/erzhu419/scheduleurm_work/conda_envs/csbapr-gpu-py310/lib/python3.10/datetime.py)
```

The first GPU1 command chained primary verification followed by retrospective verification using `&&`. The retrospective EPA suite contains 36 targets and correctly fails the 180-target requirement. Subsequent attempts encountered the existing primary receipt.

**The primary receipt is consistent with successful primary arithmetic verification. The combined GPU1 task did not exit successfully.** The current registry implementation uses `timezone.utc`, and the later GPU2 verification completed successfully.

---

## 5. Check 4 — E1 Australia executable protocol

### 5.1 Product, geography and parsing

| Requirement | Result |
|---|---|
| GHCNh v1.1.0, Updated March 10, 2026 | PASS |
| Four documentation hash pins | PASS |
| FIPS `AS`, rejection of `AU` raw identifiers | PASS |
| Separate by-year Parquet and PSV paths | PASS |
| Mainland and Tasmania polygons | PASS |
| Offshore/mobile exclusions | PASS |
| `fallback: null` | PASS |
| FM13/FM14/FM18/BOGUS rejection | PASS |
| Blank and `0/1/4/5/9` QC acceptance | PASS |
| Lowercase and `2/3/6/7` rejection | PASS |
| Calm zero versus missing wind | PASS |
| Pressure, altimeter and gust substitution prohibition | PASS |
| Three-hour UTC alignment, inclusive 30-minute age | PASS |
| Training-only eligibility and 300-site minimum | PASS |
| Future-sentinel invariance | PASS |
| Report-level relocation reconciliation | **P1-03** |

The training calendar contains 11,688 ticks. The evaluation calendar contains 8,768 ticks. Eligibility requires at least 80% joint coverage overall, 70% within each training year, and positive variation in every variable.

The implementation correctly returns deterministic infeasibility below 300 common sites.

### 5.2 G1–G4 and Level 1 arithmetic

| Component | Independent assessment |
|---|---|
| **G1** | Correct common dimension, inner-training single-layer selection, tie handling, zero fusion credit, 0.02 mean gain and two-variable improvement requirement. PCA and rewire gaps retained. |
| **G2** | Correct six fractions, training-scale normalization, fixed D1, five comparator families, 100 random orders, 5% aggregate improvement, two-variable improvement and 5% degradation ceiling. |
| **G3** | Correct six calibration blocks, 36 full evaluation blocks, separate partial and shift periods, 12 ratios, FF ≤5%, FA ≤20%, minimum counts, 25% boundary coverage, 0.02 incremental gain and delete-one stability. Budget registration and frontier reporting remain open. |
| **G4** | Correct equal 20% capacity, training-selected positive redundancy, distinct layouts, 0.01 normal penalty, 0.02 mixed gain and 0.01 hazard-family degradation ceiling. |
| **Level 1** | Correct 108 nominal targets, two services, three placements, two tolerances, three rotations, three variables, both nulls, equal-variable aggregation, zero anchors, censoring and support criteria. Interval tie defect remains open. |
| **Bootstrap** | Correct shared, year-stratified 30-day resampling. Recalculation of first hits and censoring is delegated to the supplied scorer. |

Additional synthetic verification:

```text
train_ticks 11688 eval_ticks 8768
outage triples 900 days {7} losses [27, 54, 81]
draws 1000 valid UTC strata with contiguous blocks 1000
```

The 900 outage scenarios correspond to three hazard families, three severities and 100 seeds.

---

## 6. Exact mandatory verification outputs

The local commands used single-threaded BLAS, the specified PyArrow cache path, disabled Python bytecode generation and disabled pytest caching.

### 6.1 Registry

```powershell
python scripts/v2/verify_phase2d_preregistration.py check-registry
```

```json
{
  "status": "ok",
  "entry_count": 15,
  "registry_sha256": "ea1c02657514215b0dfbafa21f8d232b0d41a1d9c7ce764f5e2936d2c1b94e53",
  "rejected_strict_requests": [
    "lamah_ce_L0_q_2016_2017",
    "webtris_uk_2024_04_01_to_2024_06_30",
    "webtris_uk_2024_03_04_to_2024_03_24",
    "pems_d4_2026_05_11_to_2026_05_31",
    "pems_d4_2026_05_04_to_2026_05_10",
    "epa_us_2023_2024",
    "epa_us_2022",
    "eea_europe_2023_2024",
    "tamu_and_simbench_q4_2016",
    "feederbw_2024_11_to_2025_03"
  ]
}
```

```text
check-registry exit=0
```

### 6.2 E1 specification

```powershell
python scripts/v2/verify_phase2d_preregistration.py check-e1-spec
```

```json
{
  "status": "passed",
  "spec_sha256": "df4bd7a7078fd5c60fb7317898a204f1c384a29f7869f2871169c2bb3fcedd86",
  "document_sha256": "19b25e8c641db98b35cab0820196d583a953e59cb435e078b78e20e6d0345b12",
  "access": "sealed",
  "upstream_release": "NOAA GHCNh Version 1.1.0 (Updated March 10, 2026)",
  "upstream_release_verified": true,
  "upstream_documentation_sha256": "df5694efdc2d498f006a343165bae65701d14809174b9bed660149bd4fe591b7",
  "companion_documentation_sha256": {
    "ghcnh-columns.pdf": "2eb051a2919be41a57c5c49ae6aa0f077194fe1983417a2e8ba4fbbaf16ea7b5",
    "ghcnh-source-list.pdf": "4f6a18c0b18825f28e72af04cc3a2ac8a26bd7015910798d1a0cee2a114f689d",
    "ghcn-countries.txt": "dfc325c0f89cc6f95e03ed5d4155a78b644ad28b044017c76fcb709df104df7f"
  },
  "synthetic_eligible": 300,
  "synthetic_infeasibility": {
    "status": "infeasible_insufficient_common_sites",
    "eligible_count": 0
  },
  "training_ticks": 11688,
  "evaluation_ticks": 8768
}
```

```text
check-e1-spec exit=0
```

### 6.3 Local pytest

```powershell
pytest -q -p no:cacheprovider tests/test_v2_phase2d_registry.py tests/test_v2_phase2d_protocol.py
```

```text
........................................................................ [ 27%]
........................................................................ [ 55%]
........................................................................ [ 82%]
.............................................                            [100%]
261 passed in 33.09s
pytest exit=0
```

### 6.4 Archived GPU2 Linux verification

Scheduleurm `t49807`, `csbapr-gpu-py310`, recorded exit 0.

Exact [Linux pytest receipt](workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/linux_py310_pytest.txt):

```text
........................................................................ [ 27%]
........................................................................ [ 55%]
........................................................................ [ 82%]
.............................................                            [100%]
261 passed in 16.56s
```

Both archived JSON receipts match the complete locally recomputed result dictionaries.

---

## 7. Check 5 — Sealed-gate integrity

**No evidence of unauthorized Round 10 acquisition or outcome access.**

The repository-wide filename inventory included tracked, untracked and ignored working-tree files.

```text
accessible_files 136867 tracked 5147 errors 0 error_groups []
locked traffic references 0
water paths 0
au files by station-year 0
B10 results 6
```

The six Round 10 result files are exactly:

```text
check_e1_spec_receipt.json
check_registry_receipt.json
linux_py310_pytest.txt
stage3b_primary_adapter_parity_receipt.json
stage3c2_auxiliary_metadata_export.json
stage3c_reporting_sidecar.json
```

The latest dates identifiable from existing traffic source paths were:

```text
data/webtris/raw 5725 max date from path 20240324
data/pems 116 max date from path 20260510
```

Both precede their proposed strict-confirmation windows. Historical EPA, EEA and synthetic-power exposure remains correctly quarantined.

The Round 10 Python modules contain offline validation, normalization, prediction and scoring logic. No E1 acquisition or dispatch implementation was found.

### Evidence limitations

- The original NOAA documentation files were unavailable in the repository. Their four pinned digests agree across the supplied documentation brief, specification, preregistration and receipts. No external retrieval was performed.
- The complete primary Stage 3B prediction object remains remote. Production parity was verified through the archived receipt, frozen digest chain, execution history and independent synthetic replay. The full production arithmetic was not rerun.
- The FeederBW weather graph digest was reconciled against archived metadata. The original remote graph was not rehashed.
- Filesystem inventory and retained execution records establish absence of identified prohibited artifacts or recorded access. They cannot prove that no historical read or subsequently deleted download ever occurred.

---

## 8. Final disposition

**Preserve the existing Stage 3B freeze and Stage 3C results unchanged.** No scientific rerun or refreeze is warranted.

The next action is a targeted offline correction of the release-ledger lifecycle, production digest binding, interval quantiles, relocation reconciliation and G3 budget registration. The existing numerical results remain intact.

```text
AUDIT_VERDICT: FAIL_P0_FOUND
OPEN_P0_COUNT: 1
OPEN_P1_COUNT: 4
OPEN_P2_COUNT: 2

R10-P1-01: PARTIAL
R10-P1-02: PARTIAL

STAGE3B_FREEZE_INTEGRITY: PASS
STAGE3C_REPORTING_SIDECAR: PASS
PRIMARY_ADAPTER_RECEIPT: PASS
LOCAL_PYTEST: 261/261
GPU2_LINUX_PYTEST: 261/261

PHASE2D_DATA_ACCESS: SEALED
new_direction_proposed: no
disagreement_status: minor
goal_achieved: no
verdict: needs_targeted_fix
```

