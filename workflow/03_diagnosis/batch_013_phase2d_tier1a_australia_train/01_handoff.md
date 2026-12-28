# Round 13 Handoff — Phase 2D E1 Australia Tier 1B External Freeze Verification & Pre-Freeze Format Amendment `v1.1`

- **Repository**: `https://github.com/zhengliang311/sensing-compressibility.git` (`main`)
- **Executed Production Revision (`gpu2` `t50273`)**: `47bedea2c0919fc038a555c153782bf8a5ce7a74`
- **Audited Receipts Revision (Tier-L Codex `02_codex_audit.md`)**: `2afae7c6288216a482254fbf70416f40fd24223c` (`0` code/config/doc/test diff bytes vs `47bedea2`)
- **Round 12 Accepted Baseline**: `9bae40ec` (`22cea1e6`, which authorized Tier 1A train-only while keeping Tier 1C strictly sealed)
- **Current Gate State**: **STOPPED AT TIER 1B** — `PHASE2D_TIER1C_AUSTRALIA_EVAL_ACCESS: SEALED` (ZERO `2022–2024` discovery, listing, metadata, downloads, or mounts).

---

## 1. Executive Summary

Following your Round 12 binding authorization (`PHASE2D_TIER1A_AUSTRALIA_TRAIN_ACCESS: AUTHORIZED`, `PHASE2D_TIER1C_AUSTRALIA_EVAL_ACCESS: SEALED`), we executed the complete **Tier 1A `2018–2021` Australian NOAA GHCNh v1.1.0 acquisition census**, applied a narrow, strictly syntactic **Pre-Freeze Upstream Format Amendment `v1.1`** (`47bedea2`, zero scientific rule changes, closing `R13-P2-01` and per-file `0o444` POSIX isolation), executed the **real production Tier 1A training freeze** remotely on `gpu2` via `scheduleurm` (`t50273`, `rc=0`), and passed an independent **Tier-L Read-Only Codex (`gpt-6.3-astra @ ultra`)** forensic audit (`02_codex_audit.md`: `AUDIT_VERDICT: PASS_NO_P0`, `OPEN_P0_COUNT: 0`, `OPEN_P1_COUNT: 0`, `V11_SYNTACTIC_AMENDMENT: ACCEPTED`, `R13_P2_01: CLOSED`, `TIER1A_CUSTODY_CHAIN: VERIFIED`, `PHASE2D_TIER1C_EVAL_ACCESS: SEALED`).

The real Australian `2018–2021` cohort cleared the preregistered `>= 300` eligibility gate with **`348` eligible common physical land sites** (`313` installation candidates, `35` held-out targets × 3 rotations), producing a complete, hash-chained external freeze (`forecast_sha256 = 2ec312fa...`, `freeze_receipt_sha256 = 97b5a2f6...`, `journal_sha256 = 0d3701e3...`) with **zero access to `2022–2024`**. We now submit the complete Tier 1B external freeze custody & diagnostics package for your independent verification and ask whether you authorize **Tier 1C single-shot `2022–2024` evaluation** on the identical pinned commit `47bedea2`.

---

## 2. Authorized `2018–2021` Census & Pre-Freeze Format Amendment `v1.1` (`47bedea2`)

### 2.1 Authoritative `2018–2021` NOAA GHCNh v1.1.0 Australian Census (`t50161`, `t50192`)
- **Complete Inventory (ZERO `2022–2024` queries)**: Official NOAA NODD S3 `hourly/access/by-year/<YYYY>/parquet/GHCNh_AS` listed and downloaded **`3,094 / 3,094`** station-year Parquet files (`2018: 780`, `2019: 772`, `2020: 773`, `2021: 769`; `599 MB`; **`21,158,030` rows**; **`0` transfer failures**).
- **Mirror & Schema Verification**: **`8/8`** cross-year NCEI HTTPS mirror spot-checks matched SHA-256 byte-for-byte; **`0`** `R13-P2-01` Arrow binary/nested violations; **`0`** schema column violations; **`0`** prohibited report types (`FM13/FM14/FM18/BOGUS`); **`0`** coordinate drift `> 0.001°`; **`0`** co-located duplicate coordinates; **`0`** duplicate `(STATION, DATE)` rows; **`0`** calm-wind `C` conflicts; **`0`** negative pressure/wind values.
- **Geography**: `798` distinct `AS` stations -> **`750`** strictly inside mainland Australia + Tasmania polygon (`2,911` staged files; `48` offshore/island/external-territory stations / `183` files cleanly excluded).

### 2.2 Strictly Syntactic Pre-Freeze Amendment `v1.1` (7 Whitelisted Files, `+170/-45`, ZERO Scientific Rule Changes)
The `2018–2021` census revealed three purely syntactic upstream NOAA GHCNh v1.1.0 realities, addressed together with your two Round 12 hardening items (`R13-P2-01` and per-file `0o444` POSIX read-only enforcement) BEFORE training freeze:
1. **`DATE` format (`21,158,030 / 21,158,030` rows)**: All real NOAA GHCNh v1.1.0 Parquet rows store UTC timestamps as 19-char UTF-8 strings `YYYY-MM-DDTHH:MM:SS` (UTC implied by `ghcnh_DOCUMENTATION.pdf` Section III). `_parse_ghcnh_date` accepts ONLY exact 19-char `YYYY-MM-DDTHH:MM:SS`, `Z`, or `+00:00`, while still rejecting non-UTC offsets (`+10:00`, `-05:00`), fractional/malformed naive strings, and naive Arrow `timestamp` columns.
2. **`Source_Code == "401"` blank `Report_Type` (`100.000%` of non-null blank-RT values)**: Every single non-null blank-`Report_Type` measurement across `2018–2021` (`15.73M` pressure, `19.14M` temp, `18.86M` wind) originates exclusively from Australian BOM surface `Source_Code = "401"` (omitted in NOAA's `ghcnh-source-list.pdf`, which skips `382 -> 412`). Across `46` overlapping 2018 stations carrying both `401` and WMO/ICAO `220/223`, we verified exact **UTC diurnal phase** (temp peak `04` vs `05` UTC, trough `20` vs `19` UTC) and **physical unit parity** (`hPa`, `degC`, `m/s`; `tier1a_401_phase_unit_parity.json`). `v1.1` maps blank/null `Report_Type` to `OTHER` (`other_documented_land`, subordinate to `SYNOP > METAR > SPECI`) **only** when that variable's own `Source_Code == "401"`; any non-`401` blank `Report_Type` with a nonmissing measurement is still rejected.
   - *Denominator Clarification (Tier-L `P2-02`)*: In `docs/phase2d_e1_australia_preregistration_v1.md` line 46, the figure `97.6%` (`4,627,720 / 4,739,637 = 97.6387%` from `tier1a_2018_2021_deep_compat_audit.json`) refers to **preliminary raw joint-valid report observations** across the 354 preliminary stations (exceeding the `354 × 11,688 = 4,137,552` ceiling of unique 3-hourly aligned site-ticks due to sub-3-hourly/multi-source reports prior to alignment), not unique aligned site-ticks. Preserved frozen `DOCUMENT_SHA256` without editing the document.
3. **Hyphenated 11-char FIPS `AS` IDs**: `76 / 798` official stations (`56 / 354` preliminary eligible, e.g. `ASU094261-1`) contain `-`; regex widened strictly to `AS[A-Za-z0-9-]{9}`.
4. **`R13-P2-01` CLOSED**: `phase2d_runner._records` rejects `pa.types.is_binary_view` and recursive `dictionary(..., binary/binary_view)` BEFORE `iter_batches()`/`to_pylist()`, tested on both Windows PyArrow `23.0.1` and `gpu2` PyArrow `17.0.0` (`590/590` passed, `2` heavy rehearsals deselected).
5. **Per-file `0o444` strict POSIX enforcement**: `_verify_train_physical_isolation` verifies non-writable mode bits AND `not os.access(..., os.W_OK)` on every regular file inside `train_dir`, recording `train_files_readonly_verified: true`.

- **Zero-Diff Protected Scope**: `0` diff bytes across `16/16` Stage 3B files (`745e96da`), `phase2d_adapter.py` (`80c9343b`, `0.0` parity across `1,800` pairs, `npz_files_opened = 0`), `phase2d_exposure_registry.json` (`cd94ff8c...`), `phase2d_registry.py`, `run_phase2d_e1_runner.py`, and `539/539` files in `batch_001`–`batch_012` (`9bae40ec`). `SPEC["access"] == "sealed"` remains permanently immutable.
- **Updated Pinned Digests (`v1.1` @ `47bedea2`)**:
  - `REGISTRY_SHA256` (unchanged): `cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977`
  - `SPEC_SHA256`: `d70706bf8bf5b88d505e8725708c2e4485f476656864f5d3e7cdd2de732bbec3`
  - `DOCUMENT_SHA256`: `6a5bf9ab2c31fdab6c7c2d010c9d6ee485e811e62402d6354781d1ad52be1342`
  - `STAGE3B_FREEZE_SHA256` (unchanged): `80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde`

---

## 3. Tier 1A Production Freeze Custody Chain (`gpu2` `t50273` @ `47bedea2`)

| Custody Artifact / Proof | Verified Value / SHA-256 |
| :--- | :--- |
| Authoritative Remote Task | `gpu2` `t50273` (`rc=0`, `1,713s`, `172 MB` PSS, `OMP/OPENBLAS/MKL=1`, `python=3.10.14,numpy=2.1.3,scipy=1.13.1,pyarrow=17.0.0`) |
| Linux Py3.10 Regression & Adapter Parity | **`590 passed, 2 deselected`** (`64.34s` in `t50273`); primary Stage 3B adapter parity `0.0` across `1,800` pairs (`npz_files_opened = 0`) |
| Production Eval-Denial Proof | `prod_eval_denied_before_journal = true` on `gpu2` AND reproduced locally by Tier-L Codex (`PHASE2D_DATA_ACCESS: SEALED (role 'eval' not authorized by custodian)`, `0` journal/input opens) |
| External Custodian Authority (`eval = null`) | `0cc8ba8a5691656a27ae362a11ad3dd3d27bf41cc7153cf07a794d4591c561be` |
| Tier 1A Train-Only Grant (`2018–2021` only) | `3a00b405958ae7e7f1ec9a2163266a8b2e41f403efefad9b4d5549f2303acf0e` |
| Independent Training Inputs Manifest (`inputs_ref`) | `39fca57daf283884082ae28cf33fc1b81f539279a526a74d0163eecc06dc24fa` (`750` stations, `2,911` staged `0o444` files) |
| Physical Isolation Receipt (`uid=euid=1000`) | `3fb24f742e8960a6ddaa543503802f89fe44396bc3b1e0f629b26f2c02cc2970` (`train_dir_readonly=true`, `train_files_readonly=true`, `errno=13` on `0o000` sentinel, `eval_2022_2024_sealed_absent` absent) |
| Frozen Forecast (`freeze_manifest.json`, `59.5 MB` locked `0o444` on `gpu2`) | `2ec312fa284c2a84db2522c15fe5ca885a1f1bedca84deb03b0e617da26613b4` |
| Freeze Receipt (`freeze_receipt.json`) | `97b5a2f6b2469253824c57bb39d0c9b157999b15bfbe40749057dfcd8741fc24` (`level1_sha256 = 5efa315b...`, `stage3b_sha256 = 80baa188...`, 3 `g3_sha256` digests) |
| Chained Release Journal (`ready -> completed`) | `0d3701e3cbfc2e9050f8312d77be69abb2b02a97a2b60725792e4a86f51d60f5` (`attempt_id = tier1a_australia_train_001`, `can_read_outcomes = false`) |

*Incident Transparency (`t50278`)*: Before observing that auto-retry `t50273` had succeeded, we submitted `t50278`, which passed `[1/5]`–`[2/5]` (`590/590`, `65.79s`, refreshing `v11_verify_receipts/` on identical `47bedea2`) and halted at the staging helper's overwrite guard (`Refusing to overwrite existing production out_dir`; retry `t50279` cancelled). Zero bytes of `tier1a_train_out/*` or `release_journal.json` were modified; `custodian/` and `manifests/` (emptied before the guard check) were deterministically restored from immutable `t50273` records and verified **byte-for-byte** against all three archived SHA-256 digests (`39fca57d...`, `3a00b405...`, `0cc8ba8a...`).

---

## 4. Real `2018–2021` Australia Frozen Forecast Summary (Zero `2022–2024` Access)

- **Cohort**: **`348` eligible common Australian land sites** (`>= 300`; `313` candidates, `35` held-out × 3 rotations; missing rates: pressure `1.10%`, temperature `0.74%`, wind `0.76%`; lon `[113.67°, 153.62°]`, lat `[-43.65°, -11.40°]`).
- **Spatial Graph & Nulls**: `graph_status = "ok"`, `1,735 / 1,735` positive 8-NN edges (`missing_numerical_edges = 0`, `n_components = 1`, `min_degree = 8`), **`25 / 25`** non-spatial rewired seeds (`changed_edge_fraction` in **`[96.02%, 97.87%]`**).
- **Training-Only `d_eff` Ordering (Matching Pre-Registered Physical Mechanism!)**:
  - Raw: `sea_level_pressure = 3.96` (`paired 4.04`) < `air_temperature = 5.07` (`paired 5.18`) << `sustained_wind_speed = 67.50` (`paired 68.53`).
  - Deseasonalized Anomalies: `sea_level_pressure = 6.10` < `air_temperature = 33.44` << `sustained_wind_speed = 116.99`.
- **Level-1 Zero-Refit Stage 3B Predictions (`108` targets, `unseen_hazard_steps = 0` on 10/12 cells, `max = 2`)**:
  - `path_a` prospectively predicts near-zero achievability for high-`d_eff` wind at `eps=0.25` (`0.0001–0.0002`) and `eps=0.50` standardized (`0.0152`, vs `null_const_frac = 0.8217`, `null_size_only_hazard_matched_reg = 0.7827`), while predicting `99.95%–100.0%` achievability for pressure & temperature at `eps=0.50` (`11.2%–22.5%` at `eps=0.25`).
- **Transparent Pre-Eval Structural Boundaries Already Fixed by Training (No Refreeze)**:
  - **G1**: Only `air_temperature` chose multi-layer fusion (`[0.1, 0.1, 0.1, 0.1, 0.6]`, inner `0.9288 > 0.9280`); `sea_level_pressure` (`pearson`) and `sustained_wind_speed` (`mutual_information`) chose single layers (zero fusion credit -> G1 `>= 2 fields` fusion pass threshold structurally unattainable).
  - **G3**: `decoder_covariance` selected `lw` (`weight = 0.0`) on all 3 fields (`graph_weight = 0.0` -> zero G3 graph attribution); `option_b_regime_envelope` freezes `31/36` (pressure), `16/36` (temperature), and `3/36` (wind) declarations in rotation 0 (principled abstention on wind!). `placement_covariance` selected decoupled `precision_raw` (`weight = 0.15` temp, `0.40` wind; `lw` pressure).
  - **G4**: Pressure & temperature minimized `2018–2021` outage risk at `redundancy = 0.0` across all 3 rotations, while turbulent wind selected **`redundancy = 0.20` across all 3 rotations** (all-field positive redundancy structurally unattainable; crisp high-`d_eff` physical contrast!).

---

## 5. Attached Compact Audit Archive (`round13_tier1b_australia_freeze_receipts.zip`)
Contains `02_codex_audit.md` + all 16 compact JSON/txt receipts from `workflow/03_diagnosis/batch_013_phase2d_tier1a_australia_train/results/` (zero raw Parquet files, zero `59.5 MB` `freeze_manifest.json`, zero `2022–2024` data).

## 6. Requested Tier 1B Disposition
Please verify (1) the narrow syntactic `v1.1` format amendment & `R13-P2-01` closure, (2) the Tier 1A/1B external freeze custody chain & `t50278` disclosure, and (3) whether to authorize **Tier 1C single-shot `2022–2024` Australia evaluation** strictly on pinned commit **`47bedea2c0919fc038a555c153782bf8a5ce7a74`** (acquiring ONLY `2022–2024` files for the frozen `348`-site roster, running `R13-P2-01` census, issuing an external Tier 1C eval grant bound to all 5 Tier 1B digests, and scoring ONCE via `run_phase2d_e1_runner.py --role eval`).

Please include this exact machine-readable verdict block:
```text
VERDICT: milestone_passed | needs_revision
P0_COUNT: <int>
P1_COUNT: <int>
P2_COUNT: <int>
V11_SYNTACTIC_AMENDMENT: ACCEPTED | REJECTED
R13_P2_01: CLOSED | OPEN
TIER1B_EXTERNAL_FREEZE_VERIFIED: YES | NO
PHASE2D_TIER1C_AUSTRALIA_EVAL_ACCESS: AUTHORIZED | SEALED
```
