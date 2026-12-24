# Round 8 Stream 8C — Neon Surgical Harness Prompt (`R7-P1-02` Nested L2 Roster/Crosswalk/Allowlist + Blind Train/Meta-Only L2 Descriptor Exporter + `P2` Production Readiness)

You are implementing the Stage 3B roster/crosswalk/novel-sentinel architecture, train-and-meta-only blind L2 descriptor exporter, and Stage 3C `D4`/Q3 production wiring on isolated git worktree branch `r8-stream-c` in `sensing-compressibility`, addressing **`R7-P1-02`**, the blind descriptor exporter part of **`R7-P1-03`**, and **`P2-01..P2-04`** from `workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/web_attachments/Round7_TierW_Review.md`.

**Strict File Whitelist (modify/create ONLY these 6 files — disjoint from parallel Streams 8A and 8B):**
1. `sensingcompress/v2/exposure_ledger.py`
2. `sensingcompress/v2/phase2c_controls.py`
3. `scripts/v2/run_phase2c_prescale_diagnostics.py`
4. `scripts/v2/build_stage3b_roster_and_crosswalk.py` (NEW)
5. `scripts/v2/export_stage3b_descriptors.py` (NEW)
6. `tests/test_v2_stage3b_roster_and_freeze.py` (NEW)

**Strict Rules:**
- Do NOT touch any file outside the whitelist above (do NOT edit `scaling_protocol.py`, `representation.py`, `acquire_phase2b_usgs_l0.py`, `acquire_stage3a_hydrology.py`, or any `workflow/` files).
- NO network, NO SSH, NO `scheduleurm`, NO real sealed data.
- Run ONLY offline synthetic verification (`PYTHONDONTWRITEBYTECODE=1`, `python -B -m pytest -p no:cacheprovider -q -k "not real"`).
- Reply **strictly in English**.

---

## Specification 1 — `R7-P1-02`: Nested L2 Target Population Crosswalk, Novel Sentinels, Power Ancestry & Stage 3C Dev Allowlist (`exposure_ledger.py` & `build_stage3b_roster_and_crosswalk.py`)

Problem identified in `Round7_TierW_Review.md` §2 (`P1-02`):
- Nested rosters (e.g., EEA L0 `146` ⊂ EEA L1 `368` ⊂ EEA L2 `725` on the same 2022 calendar; USGS Mississippi L1 ⊂ CONUS L2) overlap by construction. At most `357` EEA L2 sites lie outside L1 (`219` distinct sentinels across 3 rotations of `73` fit within `357`).
- A separate positive Stage 3C development allowlist is required (distinct from `strict_confirmation`, which covers sealed confirmation phases).
- Power panels (TAMU/SimBench) need a bus/scenario/profile ancestry audit using training-only/static metadata before claiming transfer.

Required implementation:
1. In `sensingcompress/v2/exposure_ledger.py`:
   - Add **`check_stage3c_dev_eligibility(records, allowlist)`**: explicit positive allowlist gate for Stage 3C development L2 scoring that:
     - accepts ONLY panels explicitly named in `allowlist` (keyed by `panel_id` + permitted `window_start`/`window_end` + allowed `role` in `{"incremental_novel_target", "descriptive_nested", "retrospective_dev_exposed"}`),
     - **unconditionally rejects** any record carrying Phase 2D sealed statuses (`SEALED_ELIGIBLE`, `STRICT_BLIND_SEALED`, `CONDITIONAL_SEALED`, `SEALED_AFTER_OVERLAP_AUDIT`) or unregistered panels!
   - Add **`build_prior_use_crosswalk(lower_panel_rosters, target_panel_rosters, *, max_km=1.0, max_area_rel_diff=0.05)`**:
     - Joins every station across lower and target panels to canonical `physical_alias_component x variable x window` (via `AliasCrosswalk`, keeping physical identity separate from geographic `spatial_block_components`), binding roles separately (`historical_target`, `validation_input`, `calibration_use`, `whole_field_diagnostic`).
     - For each target panel, computes exact `raw_roster_count`, `eligible_site_count`, `prior_used_site_ids`, `novel_target_site_ids` (genuinely unused canonical identities on that variable & window), `novel_target_count`, and conflict audit records.
   - Add **`select_novel_sentinel_rotations(full_site_ids, novel_target_site_ids, *, n_rotations=3, held_frac=0.10, group_ids=None, seed=20261222)`**:
     - Selects `n_rotations` strictly disjoint sentinel sets drawn **EXCLUSIVELY from `novel_target_site_ids`** (using the full L2 network minus each rotation's held sentinels as the candidate installation pool — "primary incremental-target extrapolation"!), respecting optional `group_ids` (no group split across pool/held) and raising `ValueError` if `novel_target_site_ids` cannot support `n_rotations` disjoint rotations of size `round(held_frac * len(full_site_ids))` (or reporting exact maximum feasible held count if `allow_capped=True`, default `False`!).
     - Returns exact `held_site_ids`, `candidate_site_ids`, `pool_indices`, `held_indices`, `rotation_seed`, and `disjoint_verification_ok: True`.
   - Add **`audit_power_profile_ancestry(panel_train_matrices)`**:
     - Using training-only standardized matrices `(panel_id -> (site_ids, Y_train, metadata))`, audits:
       - exact and near-duplicate bus trajectories (pairwise cosine similarity `>= 0.9999` on zero-mean standardized training profiles within and across panels, sampled safely for large `N`),
       - shared raw bus/scenario/network tags in metadata,
       - effective rank & top-3 variance fraction (`d_eff`, `d95`, `top3_var_frac`) to flag shared synthetic profile reuse transparently!
2. Create `scripts/v2/build_stage3b_roster_and_crosswalk.py`:
   - CLI taking `--manifest <path>` (repeatable), `--splits-root <path>` (repeatable), `--lower-panels <csv>`, `--target-panels <csv>`, `--out-json <path>`.
   - **STRICT ZERO-VALIDATION-ACCESS**: reads ONLY manifests, `meta.npz`, and `train.npz` — NEVER opens `val.npz`!
   - Emits a deterministic JSON containing: full 8-family sampling frame summary, prior-use crosswalk, `novel_target_site_ids` & `3`-rotation novel sentinel assignments per nested L2 target, power profile ancestry audit (for any power panels present), and SHA-256 commitment (`roster_sha256`).

---

## Specification 2 — `R7-P1-03` (Blind Train/Meta-Only L2 Descriptor Exporter: `scripts/v2/export_stage3b_descriptors.py`)

Problem identified in `Round7_TierW_Review.md` §2 (`P1-03`):
- `run_phase2c_prescale_diagnostics.py --mode mechanistic` opens `val.npz` immediately after fitting and CANNOT serve as a blind L2 descriptor exporter!

Required implementation in `scripts/v2/export_stage3b_descriptors.py`:
- CLI taking `--splits-root <path>` (repeatable), `--manifest-path <path>` (repeatable), `--panels <csv>`, `--roster-json <path>` (optional, to inject pre-committed novel sentinel rotations!), `--sparse-layers`, `--threads <int>`, `--out-json <path>`.
- **STRICT ZERO-VALIDATION-ACCESS**: reads ONLY `train.npz`, `meta.npz`, and manifest JSON — NEVER opens `val.npz`! (May read the opaque `val.npz` SHA-256 string already stored inside the manifest JSON to bind `partition_commitment_sha256` without ever touching `val.npz` on disk!)
- For each panel, computes strictly from training data (`_training` + `phase2a._prefix` + `representation` + `placement`):
  - `raw_roster_count` (from manifest `n_candidates` — renamed cleanly so raw roster size is NEVER confused with installation capacity `C`!),
  - `n_supported` (training-supported site count),
  - per-rotation (`rotations 0, 1, 2`, using novel sentinels from `--roster-json` when supplied, otherwise standard training-only stratified/grouped sentinels):
    - `installation_capacity` (`n_candidates` = supported candidate pool size `C` for that rotation),
    - `canonical_budget_grid(C, n_supported=n_supported)` (`budgets`, `effective_budgets`, `zero_anchor=0`),
    - `d_eff` (from `basis.metrics` / training covariance effective rank), `c_sigma` (training scale CV), `missing_rate` (explicit `missing_cells / (n_supported * t_train)` with `missing_denominator = n_supported * t_train`),
    - `baseline_scale` (physical train-only baseline scale on held sentinels) AND `standardized_baseline_scale` (equal-site standardized train-only baseline scale on held sentinels with positive training variance),
    - `held_site_ids`, `supported_site_ids`, `candidate_site_ids`, `installation_order` (for `P2_phys`, `P2_std`, `MI`),
    - `descriptor_sha256` (canonical SHA-256 of the descriptor record), `partition_commitment_sha256`, `mask_rule_id`.
- Writes deterministic JSON with top-level `export_sha256` and `val_files_opened: 0`.

---

## Specification 3 — `P2-01..P2-04` Production Wiring (`phase2c_controls.py` & `run_phase2c_prescale_diagnostics.py`)

1. **Q3 Extended Denominators & Pre-Issue Shift Stratification (`sensingcompress/v2/phase2c_controls.py`)**:
   - Preserve ALL existing Q3 output keys (100% backwards-compatible with existing tests!).
   - Add to each Q3 `budget_sufficiency` row:
     - `successes` (`declarations - false_feasible`),
     - `declarations_all_rate` (`declarations / queries` when `queries > 0`),
     - `infeasible_errors` (false-feasible calls where the threshold was truly infeasible at all budgets) and `underbudget_errors` (false-feasible calls where the threshold was achievable at a larger budget, so `infeasible_errors + underbudget_errors == false_feasible`!),
     - `shift_stratification`: training-only pre-issue diagnostic dict (`origin_activity_percentiles`, `calibration_block_count`, `block_length_steps`, `delete_one_decision_stable` bool).
2. **Option A 7-Head Multi-Rotation `D4` Production Mode & Identical-Subset Mask Comparison (`scripts/v2/run_phase2c_prescale_diagnostics.py`)**:
   - Add `--mode option-a-d4` (and `--rotations` default `0,1,2`, `--budget-fracs` default `0.10,0.20,0.50` for 3 budgets × 7 `D4_OPTION_A_7_NAMES` × 3 seeds = `63` fits/panel/rot -> `252` fits/rot across 4 anchors, `756` across 3 rotations!) alongside existing `mechanistic`, `d4-diagnostics`, and `grouped-d4-canary` (keeping all existing modes 100% backwards-compatible!).
   - When `D4_topology_constrained` is present in a run, also record `subset_aligned_comparison` scoring ALL variants (including `D4_full`, `D4_signed_readout`, `D4_topology_constrained`, `D1`, `D3`) on the EXACT SAME `constrained_sentinels` and `fallback_sentinels` subsets (resolving `P2-04` so masking effects are isolated cleanly on identical sentinel subsets!).

---

## Verification Before Completion
Write comprehensive tests in `tests/test_v2_stage3b_roster_and_freeze.py` covering:
1. `_never_open(val.npz)` hard assertion on BOTH `build_stage3b_roster_and_crosswalk.py` AND `export_stage3b_descriptors.py`!
2. EEA-like `146 -> 368 -> 725` nested roster test verifying `<= 357` novel targets, `3 x 73 = 219` strictly disjoint novel sentinels with `0` overlap with L0/L1, and full 725-node candidate pool!
3. `audit_power_profile_ancestry` catching duplicated/scaled feeder profiles!
4. `check_stage3c_dev_eligibility` admitting allowlisted Stage 3C dev panels and rejecting Phase 2D sealed (`SEALED_ELIGIBLE`, `STRICT_BLIND_SEALED`, `CONDITIONAL_SEALED`) & unregistered panels!
5. Q3 extended denominator identity (`infeasible_errors + underbudget_errors == false_feasible`, `successes == declarations - false_feasible`) and Option A `D4` 7-head multi-rotation enumeration + identical-subset mask scoring on tiny synthetic data!
6. Run the full 13-module offline synthetic suite (`tests/test_v2_*.py -k "not real"`, with cached PyArrow if available) and `git diff --stat` / `git diff --check` verifying ONLY the 6 whitelisted files changed.
