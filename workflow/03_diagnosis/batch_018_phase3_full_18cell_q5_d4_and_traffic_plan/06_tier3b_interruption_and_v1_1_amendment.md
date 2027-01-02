# Phase 3 Round 18 — Tier 3B Custody Interruption Report, Narrow Syntactic Amendment `v1.1` & `P1-01`/`P1-02` Closure Dossier

- **Repository & Active Branch**: `https://github.com/zhengliang311/sensing-compressibility.git` | branch: `main`
- **Audited Code HEAD**: `2488d782ba51a87688de410568592d7155efa5b7` (plus this dossier & `02d` audit commit).
- **Immutable Historical Scientific Baseline (`8852264c`)**: **0 diff bytes** across ALL 683 frozen files (18 frozen scientific modules, 3 Phase 2D specs/registry, 662 tracked files in `batch_001..017`).
- **Sealed Tier 3 Specification (`configs/phase3_tier3_webtris_spec.json`)**: **0 diff bytes** vs `0b7b380e`; canonical `spec_sha256 = 027f3db5e82fc70f384b808c0a74c72e4e3df65ce6a49430424754b9690c6224` (`access = "sealed"`).
- **Immutable Tier 3A External Freeze on HPC (`t51330`)**: **100% UNCHANGED** (`freeze_manifest_sha256 = 8feeac59433d21525e5b071487482a2b4e797484e2ec77a7bf2257e3ed435028`, `freeze_receipt_sha256 = 74edf3e4a48b05ba71e2e85ae673c6145ef30dde7a373d0f93c3358dc5485248`, initial 1-event `journal_sha256 = 4ecb3d3997387e2184c2d5b2f8ed4d3677b0e04f758327afd90e96591015d2d0`, 21/21 decoder binaries, 6/6 DEV splits, 108 Level-1 forecasts).
- **Tier-L Read-Only Codex Audit**: `workflow/03_diagnosis/batch_018_phase3_full_18cell_q5_d4_and_traffic_plan/02d_codex_v1_1_and_p1_closure_audit.md`
  - **Verdict**: **`PASS_NO_P0`** | `P0_COUNT: 0` | `P1_COUNT: 0` | `P2_COUNT: 1` (tiny `1.067e-12` vs `1e-12` FP64 tolerance on value `2.3698`) | **`OFFLINE_TESTS_PASSED: 210`** (`0` failed, `0` skipped)
  - **`tier1_codex_audit_sha256`** (`02d_codex_v1_1_and_p1_closure_audit.md`, exact & LF-identical): `8f26c9de0f22ccbdd7d0ea9184f003f3f9a6f61901977050fe105037b8c0885a`
  - **New LF-Normalized SHA-256 of `sensingcompress/v2/phase3_tier3_webtris_custody.py`**: `9211170c87421953925c35d45a8d6f47da9753d76d0ad02e1655d2b549cf125c`

---

## 1. Forensic Custody Report: Interrupted Tier 3B Attempt #1 (`t51349` on `gpu2`)

Following `Round18_TierW_Ruling.md` (`TIER3B_WEBTRIS_RELEASE_AUTHORIZATION: AUTHORIZED`, `P0_05_BST_BOUNDARY_RULING: OPTION_1_CUSTODIAN_FILTERED_ARCHIVE_RATIFIED`):

1. **Condition #1 Host Preflight Passed (`exit 0` on `gpu2`)**:
   - Synced exact `0b7b380e` via `git archive` and `rsync -a` of `output/phase3_tier3_webtris_release/` (`2.3 GB`, `0o444`/`0o555` preserved) from HPC to `gpu2`.
   - Executed `Round18_TierW_Checks.py . --freeze-root output/phase3_tier3_webtris_release --dev-root data/stage3a_splits/webtris` on `gpu2`: returned `RC: 0` with `"external": "manifest, initial head, receipt, 21 artifacts and 6 DEV inputs rehashed"`.
2. **Condition #2 External Grant Issued**:
   - Issued `results/tier3b_release_authorization.json` (`authorization_issued_at_utc = 2027-01-02T11:39:19.608180+00:00`, canonical SHA-256 `9107f164b07f8df9e5ee56690cbc26b16b39957a3f1f5c3cbbf3b5a71b775b6b`, sealed `0o444` outside `tier3b_eval_raw/`).
3. **Attempt #1 (`t51349`, `--no-auto-requeue`) Aborted Immediately on Site #1 Row 1 — ZERO Data Rows Written, ZERO Outcomes Observed**:
   - `t51349` crashed inside `_interval(row)` (line 865 of `phase3_tier3_webtris_custody.py`) with `ValueError: Off-grid Time Period Ending` on the very first row of site #1 (`site_7183`), **before** `Total Volume` lookup (line 896) and **before** `writer.writerow()` (line 898).
   - **Strict Custody Stop Executed**: Zero retries, zero deletions, zero opening/reading of `site_7183.csv.gz`. The entire aborted directory on `gpu2` (`/home/erzhu419/scheduleurm_work/sensing-compressibility-v2/output/phase3_tier3_webtris_release/`) remains untouched as forensic evidence:
     - `release_journal.json`: 2 events (`tier3a_freeze_committed` @ `10:40:22Z`, `custodian_acquire_started` @ `11:45:12Z`; `journal_sha256 = 2309408c1a3c5c0f298f22ceaa64f50df7e14ad57c3c532e13b49587b3d18f88`), zero `acquisition_completed`, zero scoring.
     - `tier3b_eval_raw/`: contains ONLY `site_7183.csv.gz` (`120` bytes — empty gzip header + 1-line CSV column header, 0 data rows written, never opened).
     - `tier3a_freeze/`: 100% untouched (`0o444`/`0o555`).

---

## 2. Public DEV Census (`36,268,608` Rows) & Narrow Syntactic Amendment `v1.1` (`2488d782`)

To establish exact National Highways WebTRIS API syntax **strictly without touching any evaluation data**, we ran a complete read-only census over ALL `6,080/6,080` frozen L2 sites in our already-public DEV archive (`data/stage3a_webtris/raw/20240101_20240303/`, `2024-01-01..2024-03-03`):

| Public DEV Census Metric (`2024-01-01..2024-03-03`) | Observed Value |
| :--- | ---: |
| Frozen L2 sites checked | **6,080 / 6,080** |
| Total DEV rows scanned | **36,268,608** |
| `Time Interval` range / blanks | **`[0, 95]` / `0` blanks** |
| `Time Period Ending` regex failures / blanks | **`0` / `0` blanks** |
| `Time Period Ending` seconds distribution | `:00` (`35,319,601`) and `:59` (`949,007`) |
| `delta = end_sec - 900 * slot` min..max | **`[0, 899]`** (`840s` `:14:00` = `35,162,903`; `899s` `:14:59` = `949,007`; truncated partial bins `0..780s` = `156,698`) |
| Rows outside `[0, 899]` (`outside_slot_bin_count`) | **`0 / 36,268,608` (`0.000000%`)** |
| `Report Date` length = 10 (`YYYY-MM-DD`) | **`36,268,608 / 36,268,608`** |
| Negative / unparseable `Total Volume` anomalies | **`0`** |

**Root Cause**: Real WebTRIS reports emit inclusive period-ending timestamps (`00:14:00`, `00:14:59`, or truncated partial-bin endings such as `00:58:00` in slot 3 / `23:43:00` in slot 94 — always strictly inside `[900*slot, 900*slot+899]`), whereas `_interval()` in `0b7b380e` required `minute in (0, 15, 30, 45)` with `:00` seconds (which DEV ingestion `acquire_stage3a_webtris_dev.py` never ran because DEV indexed directly by `Time Interval`).

**Amendment `v1.1` (`2488d782`, Exact Structural Parallel of Round 13 NOAA GHCNh `v1.1` `47bedea2`)**:
- Changes ONLY 4 functions + 1 helper in `sensingcompress/v2/phase3_tier3_webtris_custody.py` (43 other functions source-identical; 0 diff bytes in spec/registry/frozen modules):
  1. `_interval(row)`: Validates `0 <= slot < 96`, `HH:MM(?::SS)?`, `0 <= hour <= 24`, `0 <= minute < 60`, `0 <= second < 60`, and exact bin containment `0 <= end_sec - 900 * slot <= 900` (accepting 100% of DEV-census `[0, 899]` inclusive endings AND legacy `900` right-endpoint synthetic fixtures while rejecting any inconsistent slot-vs-ending mismatch, slot `96`/`-1`, or invalid clock).
  2. `_http_telemetry()` / `_reports()` / `_fetch_site()` / `acquire()`: Adds Condition #3 aggregate request telemetry (`http_requests_total`, `http_retries_total`, `http_status_counts`, `pages_fetched_total`, `empty_204_sites`, `acquire_started_at_utc`, `acquire_finished_at_utc`) inside `custody_audit.json` with **zero response bodies** and **zero excluded-row values**.
- **Exhaustively Verified by Tier-L Codex (`02d_codex_v1_1_and_p1_closure_audit.md`, `PASS_NO_P0`)**: Verified all `86,496` slot/ending combinations (`0..900` × 96 slots), `190` adjacent out-of-bin rejections, all `86,401` ending-only second positions, guarded synthetic BST replay (`8,736 -> 4` pre-UTC dropped before volume lookup -> `8,732` archived in `2880+2880+2972`), and `210/210` passing offline Phase 3 tests!

---

## 3. Code-Level + Empirical Closure of `P1-01` & `P1-02` (`097668c8`)

1. **`P1-01` & `P2-02` (`sensingcompress/v2/phase3_d4_scalable.py`) — CLOSED**:
   - Tier-L Codex independently verified `0.0` prefix change on BOTH `Round18_TierW_Checks.py` chains (`[1e-10, 1e-12, 1.0]` and `[1.0, 1e-14, 1.0]`, `0` warnings), `0.0` / `2.22e-16` random-mask prefix invariance, and live execution of both pruning and dense `lstsq` recovery branches.
   - **Empirical HPC Reconciliation of `eea_europe_L2` (`t51350`, backups preserved in `output/phase3_d4_pre_p101_backup/`, reusing all 207 saved D4 ckpts)**:
     - `r0` D2: `12.5696 / 12.0078 / 11.7012` -> **`12.5402 / 12.0078 / 11.7012`** (`D1/D3` bit-exact).
     - `r1` D2: `29.4092 / 29.1190 / 29.1141` -> **`29.4094 / 29.1192 / 29.1141`** (`D1/D3` bit-exact).
     - `r2` D2: `185.8706 / 185.4506 / 185.3865` -> **`185.8693 / 185.4506 / 185.3865`** (`std RMSE = 23.8641 / 23.8103 / 23.8059` vs `D1 phys = 7.9048 / 7.5543 / 6.9240`, `D1 std = 4.2697 / 4.2604 / 4.2418`).
     - **Root-Cause Verification**: `eea_europe_L2` contains authentic extreme PM2.5 validation spikes (`eea::NO0103A` `sd=56.94`, `max_va=4,197.4 µg/m³` = `+73.6σ`; `LT00033` `sd=113.87`, `PL0591A` `sd=126.48`). Isotropic Tikhonov (`D2`) diffuses these standardized outliers onto heteroskedastic neighbors without shrinkage, whereas covariance-calibrated `D1`/`D3_graph` suppress them. Thus `r2`'s `185.87` is verified physical sensitivity, NOT solver blow-up!
2. **`P1-02` & `P2-01` (`scripts/v2/materialize_phase3_robustness_windows.py`) — CLOSED**:
   - Tier-L Codex independently verified rejection of `slot 96`/`-1`, missing site reports, wrong-window files, ambiguous duplicates, and missing EPA archives, while accepting genuine blank observations and persisting site-level absence provenance.
   - **Empirical HPC Audit of All 18 Materialized Robustness `.npz` Windows**:
     - `PeMS L0–L2`, `SimBench L0–L2`, `TAMU N1125/N2000/N10000` (9/18 panels): **100.00% sites observed (`0` zero-obs sites)**.
     - `WebTRIS Mar 4–24 L0–L2` (`8/41/101` zero-obs sites): Verified **`101/101` zero-obs sites have raw files present on HPC disk** (`data/phase3_rob_sources/webtris_raw_12wk`, `10,655` site files) — 100% genuine sensor outage, zero missing source files.
     - `EEA 2023–2024` (`1/7/11` zero-obs) & `EPA 2023–2024` (`2/2/8` zero-obs): Authentic multi-year retired monitors in complete official archives (`89.4–95.8%` observed).

---

## 4. Proposed Clean Single-Shot Restart Protocol for Binding Tier-W Authorization

1. **Preserve Aborted Attempt #1 Untouched**: Keep `output/phase3_tier3_webtris_release/` on `gpu2` permanently read-only/unmodified as the forensic record of `t51349` (`journal_sha256 = 2309408c...`, `120`-byte empty `site_7183.csv.gz`).
2. **Stage Clean Release Directory `output/phase3_tier3_webtris_release_v1_1/` on `gpu2` (ZERO Refreeze!)**:
   - Populate strictly via `rsync -a` from the **EXACT SAME immutable HPC Tier 3A archive** (`tier3a_freeze/` with `freeze_receipt_sha256 = 74edf3e4...`, `freeze_manifest_sha256 = 8feeac59...`, all 21/21 `0o444` decoder binaries, plus original 1-event `release_journal.json` `4ecb3d39...`).
   - Deploy exact commit `2488d782` (`phase3_tier3_webtris_custody.py` LF SHA-256 `9211170c...`), and re-verify ALL 21 decoder binaries, 6 DEV inputs, manifest, initial journal head, and `0o444`/`0o555` seals BEFORE first access.
3. **Issue Fresh Timestamped External Grant JSON (`tier3b_release_authorization_v1_1.json`)**:
   - References `expected_spec_sha256 = 027f3db5...`, `expected_freeze_receipt_sha256 = 74edf3e4...`, `expected_dev_splits_sha256`, `tier1_codex_audit_sha256 = 8f26c9de0f22ccbdd7d0ea9184f003f3f9a6f61901977050fe105037b8c0885a`, the exact SHA-256 of Tier-W's new `v1.1` ruling, and actual subsequent UTC timestamp.
4. **Execute One Online Custodian (`acquire`) -> Pre-Score Reconciliation -> One Offline Scorer (`score`)** (`--no-auto-requeue`), preserving full 5-event `release_journal.json` and `http_telemetry` in `custody_audit.json`.

*(Note: All remaining HPC portfolio tail jobs continue in parallel — currently `P3-A 28/28`, `P3-B 28/28`, `P3-C 23/28`, `P3-D2 16/18` — and full Phase 3 `code_stage_complete` closure will be submitted once ALL 28×7 + Tier 3B results are harvested.)*
