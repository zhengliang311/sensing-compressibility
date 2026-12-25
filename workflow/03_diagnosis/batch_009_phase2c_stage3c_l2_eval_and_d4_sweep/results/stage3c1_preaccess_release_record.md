# Stage 3C-1 Pre-Access Closure & Release Record (`R8-P1-01` & `R8-P1-02` Closed Prior to First L2 `val.npz` Read)

- **Timestamp (UTC)**: `2026-12-25` (committed & pushed to `origin/main` BEFORE opening any L2 `val.npz` file)
- **Frozen Stage 3B Commitments (Unchanged — Accepted by Tier-W `6.3 Astra Pro` max at `745e96da`)**:
  - `roster_sha256`: `78f8e59c23dd970507498ccfeb88735b8bf5c34f54dfbc7fb99c47fc4f4ad705`
  - `export_sha256`: `cf7c82fcd703d2664ce62af5bf2318ece57eb0555369076babd8cef414fe11cd`
  - `primary_freeze_sha256` (`5` primary DEV L2 panels): `80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde`
  - `retro_freeze_sha256` (`epa_us_L2` separate companion): `82955a211274c9f91edd2c55171c0c39bc2a136d5006d2e5f4604870b1a434bc`
  - `stage3c_dev_allowlist.json` byte SHA-256: `3929cf38045b16c4fdabbf1be9f5a23e64128145fbc212a0c9ddbd2f8c3e323a`
- **Frozen Scientific Code Integrity**: Zero bytes modified in `sensingcompress/`, `scripts/v2/run_stage3b_blind_freeze.py`, `scripts/v2/run_phase2c_prescale_diagnostics.py`, `scripts/v2/build_stage3b_roster_and_crosswalk.py`, or `scripts/v2/export_stage3b_descriptors.py` since Round 8 `745e96da`.

## 1. Closure of `R8-P1-01` (Outcome Custody & Host-Side Full Ledger Rehash)
- **Host-Side Remote Verification (`t48179` on `gpu2`, `exit_code=0`, receipt `results/gpu2_remote_rehash_receipt.txt`)**:
  - `Round8_TierW_Checks.py --remote-root output/r8_stage3b_definitive`: **`PASS 8/8 host byte hashes, 4/4 canonical objects, 24 slice hashes`** (zero `val.npz` reads).
  - External allowlist SHA-256 confirmed on `gpu2`: `3929cf38045b16c4fdabbf1be9f5a23e64128145fbc212a0c9ddbd2f8c3e323a`.
- **Single-Shot Write-Once Custody Wrapper (`scripts/v2/run_stage3c_single_shot.py`, `f8946af2`, `47/47` passing tests, synced byte-exact `f3ed9b0a...` to `gpu2`, `gpu1`, and `HPC NFS`)**:
  - Enforces atomic `O_CREAT | O_EXCL` per-suite release locks (`r9_primary_5l2_single_shot` and `r9_retro_epa_l2_single_shot`, strictly separate, never mixed 6-panel), write-once mechanistic curve JSONs with generation-time SHA-256 custody receipts (`custody_<panel>.json`), pre-score re-verification of every mechanistic JSON hash + allowlist SHA-256 + canonical roster/freeze digests, and write-once scored report outputs sealed by `release_completed.json`.

## 2. Closure of `R8-P1-02` (Metadata-Only Historical Exposure Reconciliation)
- **Remote Metadata-Only Audit (`t48187` on `gpu2`, `exit_code=0`, `val_files_opened = 0`, receipt `results/stage3b_historical_exposure_reconciliation.json`)**:
  - Intersected ALL fixed frozen novel sentinels (`webtris_all_active_L2` `1,824`, `eea_europe_L2` `219`, `usgs_conus_L2_q` `2,334`) against ALL `v2` historical cohorts across `meta.npz` and mechanistic diagnostic JSONs (covering `target`, `validation_input`, and `whole_field` roles), explicitly including the earlier `735`-site local `webtris_m25_L0`, the `743`-site Phase 2A `webtris_m25_L0_cutoff_w6`, the `728`-site rebuilt `webtris_m25_L0`, the `3,105`-site `webtris_major_motorways_L1`, `eea_germany_L0` (`146`), `eea_west_central_eu_L1` (`368`), `usgs_huc05_L0_q` (`617`, Phase 2B & 2C), and `usgs_mississippi_L1_q` (`2,508`).
  - **Exact Measured Results (Zero Overlap Across Every `v2` Source and Every Rotation)**:
    - `webtris_all_active_L2`: `disjoint_across_rotations=true`, `total_overlapping_window_held_overlap=0`, `total_any_window_held_overlap=0`, `unrecoverable_sources=[]` -> `stratum="operational_novel"` (`0/608`, `0/608`, `0/608` across `r0/r1/r2`).
    - `eea_europe_L2`: `disjoint_across_rotations=true`, `total_overlapping_window_held_overlap=0`, `total_any_window_held_overlap=0`, `unrecoverable_sources=[]` -> `stratum="operational_novel"` (`0/73`, `0/73`, `0/73` across `r0/r1/r2`).
    - `usgs_conus_L2_q`: `disjoint_across_rotations=true`, `total_overlapping_window_held_overlap=0`, `total_any_window_held_overlap=0`, `unrecoverable_sources=[]` -> `stratum="operational_novel"` (`0/778`, `0/778`, `0/778` across `r0/r1/r2`).
  - **Transparent Pre-Access Legacy v1 Disclosure (Predeclared Sensitivity Stratum)**:
    - Inspection of historical pre-`v2` logs (`imported_history_and_designs/codex_chats/02_2026-05-13_to_08-11_评估Nature子刊投稿潜力.md`, `2026-06-23`, legacy `v1` repo) shows that the superseded `v1` pipeline previously ran legacy supra-Laplacian Stage 1 and dim=8 Transformer Stage 2 on a 12-week `webtris_all_active_L2_20240101_20240324.pkl` (`N=6,521`) archive (separate `v1` pipeline and different cohort size from `v2`'s cutoff-only `N=6,080` rebuild, and zero `v2` `val.npz` reads occurred). By contrast, `usgs_conus_L2_q` (new 4th physical domain in `v2`) has **0 legacy `v1` and 0 `v2` exposure**, and `eea_europe_L2` has **0 `v2` exposure** (`0` hits in legacy `v1` chat logs).
    - **Prespecified Reporting Rule (Committed Pre-Access)**: Retain all frozen predictions, keys, scores, and denominators unchanged; report the primary 3-panel operational stratum (`eea_europe_L2`, `webtris_all_active_L2`, `usgs_conus_L2_q`) AND explicitly report the strict zero-legacy-history sensitivity (`usgs_conus_L2_q` + `eea_europe_L2`, plus per-parent contrasts and leave-one-parent influence per Path I).

## 3. Authorized Single-Shot Release Identifiers & `P2-02` Memory Plan
- **Primary 5-L2 Suite**: `release_id = r9_primary_5l2_single_shot`, `expected_freeze_sha256 = 80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde`
  - `webtris_all_active_L2` (`N=6,080`) & `simbench_L2` (`N=10,458`, isolated per `P2-02`, `threads=1`, `gpu2` `515 GB` RAM)
  - `usgs_conus_L2_q` (`N=7,780`, block-diagonal watershed forest, `threads=1`, `gpu1` `503 GB` RAM)
  - `eea_europe_L2` (`N=725`) & `tamu_voltage_N10000` (`N=10,000`, isolated per `P2-02`, `threads=1`)
- **Separate Retrospective Companion Suite**: `release_id = r9_retro_epa_l2_single_shot`, `expected_freeze_sha256 = 82955a211274c9f91edd2c55171c0c39bc2a136d5006d2e5f4604870b1a434bc`
  - `epa_us_L2` (`N=375`, scored strictly independently — never mixed with the 5 primary panels).
- **Phase 2D (`NOAA GHCNh E1` + Locked Future Windows)**: Strictly untouched and sealed (`PHASE2D_STATUS: STRICTLY_SEALED`).
