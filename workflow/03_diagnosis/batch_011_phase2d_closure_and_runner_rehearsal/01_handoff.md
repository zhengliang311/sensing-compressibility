# Round 11 Tier-W Delta Closure Handoff — All 5 Tier-W P1s + 2 P2s + Isolated Runner & Live Linux `chmod 000` Proof Complete (Tier 1A `2018–2021` Train-Only Authorization Request)

- **Repository**: `https://github.com/zhengliang311/sensing-compressibility.git` (`main`)
- **Stage 3B Frozen Scientific Baseline**: `745e96dacd0778739291760e41f2fd0be4f14823` (**`0` diff bytes across `16/16` frozen Stage 3B files**)
- **Production Adapter Baseline**: `80c9343b` (`sensingcompress/v2/phase2d_adapter.py`, LF SHA-256 `0f894804faacfe36f8d23ed9e1ef799cb3de0316349ce5c94e000a93d449a023`, **`0` diff bytes**)
- **Historical Archive Baseline (`batch_001`–`batch_010`)**: `54aef870` (**`0` diff bytes across `497/497` tracked files**)
- **Round 11 Audited Code SHA**: `765c27cceb02ee813fa0f387e933b71a85b3748d` (receipts committed at `e54b30dcafe98cfcf1b4f6f6866ce3b70355af72`)
- **Independent Tier-L Forensic Closure (`04_codex_closure_audit.md`, Codex `gpt-6.3-astra @ ultra`, `read-only`)**: **`AUDIT_VERDICT: PASS_NO_P0`**, **`OPEN_P0_COUNT: 0`**, **`OPEN_P1_COUNT: 0`**, **`OPEN_P2_COUNT: 0`**, **`FULL_FIX_CYCLE_CLOSURE: YES`**
- **Current Data-Access State**: **`PHASE2D_DATA_ACCESS: SEALED`** (ZERO real E1 Australia station inventories/observations and ZERO Phase 2D locked future outcomes downloaded or opened).

---

## 1. Delta Summary — Changed Files & Updated Pinned SHA-256 Commitments

Per Section 5 of your Round 10 review (`Round10_TierW_Review.md`), all edits were restricted strictly to the 11 Phase 2D config/doc/harness/runner/test files below (`0` bytes modified in `phase2d_adapter.py`, all `16` Stage 3B files, and all `497` historical files in `batch_001`–`batch_010`):

- **Modified (8)**: `configs/phase2d_exposure_registry.json`, `configs/phase2d_e1_australia_spec.json`, `docs/phase2d_e1_australia_preregistration_v1.md`, `scripts/v2/verify_phase2d_preregistration.py`, `sensingcompress/v2/phase2d_registry.py`, `sensingcompress/v2/phase2d_e1_harness.py`, `tests/test_v2_phase2d_registry.py`, `tests/test_v2_phase2d_protocol.py`.
- **Added (3)**: `sensingcompress/v2/phase2d_runner.py`, `scripts/v2/run_phase2d_e1_runner.py`, `tests/test_v2_phase2d_runner_rehearsal.py`.

| Commitment | Pinned SHA-256 Digest | Verification Status |
| :--- | :--- | :--- |
| **`REGISTRY_SHA256`** (`configs/phase2d_exposure_registry.json` canonical) | `cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977` | Verified local + `gpu2` `t49964` (`exit 0`, exact 503-byte match) |
| **`SPEC_SHA256`** (`configs/phase2d_e1_australia_spec.json` canonical) | `7eb698637c2f44df810aa3b7824a396ba63672bbbbb01e6016864c7b746cccca` | Verified local + `gpu2` `t49964` (`exit 0`, exact 960-byte match) |
| **`DOCUMENT_SHA256`** (`docs/phase2d_e1_australia_preregistration_v1.md`) | `0c878b555dce9751e6a77c4a80c51698ba6d69f8e8b5e8b0505b6e69d23d1903` | Verified local + `gpu2` `t49964` (`access: "sealed"`, all 4 NOAA v1.1.0 pins intact) |
| **`STAGE3B_FREEZE_SHA256`** (unchanged primary production freeze) | `80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde` | Re-verified `gpu2` `t49964`: **`max_abs_error = 0.0`** (`1,800` pairs, `npz_files_opened = 0`, `is_production_primary_freeze = true`) |

---

## 2. Direct Closure of All 5 Tier-W Counterexamples (`Round10_TierW_Checks.py`) + 2 P2 Refinements + 3 Tier-L Findings

Every single synthetic counterexample from `Round10_TierW_Checks.py` was independently re-executed by read-only Codex (`02_codex_audit.md` & `04_codex_closure_audit.md`) and is now **deterministically rejected with `ValueError`**:

1. **`R11-P1-01` (CLOSED)**:
   - Physical station normalization before `usgs-` stripping rejects `["001", "usgs:: USGS-001"]`.
   - Exact `requested_purpose == approved_purpose` rejects `LamaH` under `strict_confirmation` (allows only `conditional_confirmation` with opt-in + `degimpact_excluded=True`).
   - Pinned `REGISTRY_SHA256` check rejects tampered 2030 registry copies.
   - Separate `authorize_phase2d_training_request` authorizes `2018–2021` training-only inputs and rejects `2022–2024` / `2018–2024` inputs.
   - Authoritative multi-unit `(unit_id, role)` `CrossHostReleaseJournal` (`O_CREAT|O_EXCL` lock + `fsync` + `os.replace`) supports train-only prefixes, terminal `infeasible_insufficient_common_sites` barring eval, independent units under `phase2d_e1_australia_v1`, exact `forecast_sha256`/`freeze_receipt_sha256` linkage, stale-head rejection, concurrent reservation denial, logged byte-identical technical recovery, and completed-eval replay denial.
   - Explicit dual-calendar half-open UTC bounds added for `WebTRIS` (`2024-04-01T00:00:00Z..2024-06-30T23:00:00Z`, `8,732` slots) and `PeMS` (`2026-05-11T08:00:00Z..2026-06-01T00:00:00Z`, `5,952` slots).
2. **`R11-P1-02` + `ANNUAL_TAIL_COORDINATE_CHECK` (CLOSED)**:
   - Rejects co-present conflicting aliases (`Longitude=132` + `LONGITUDE=145`), omission of any of the `3 × 5 = 15` provenance attribute columns, conflicting raw temperatures (`-5` vs `+40`) even when both fail QC (`Quality_Code="3"`), differing `Source_Station_ID`, AND all 4 PSV/Parquet annual-tail (`2021-12-31T22:00:00Z` / `2024-12-31T22:00:00Z`) coordinate disagreements before cutoff filtering.
3. **`R11-P1-03` + `P2-01` (CLOSED / INCORPORATED)**:
   - Mandatory `expected_freeze_sha256`, common zero-anchor equality across placements (eliminating the `0.1` vs `1.0` verdict reversal while preserving the `108/108` adverse failure), `target_mask_sha256`, `baseline_scale`, and `installation_order_sha256` parity; adds `level2_prior_descriptive` on the identical evaluable positive grid without touching the registered `path_a` rule.
4. **`R11-P1-04` (CLOSED)**:
   - Eliminates the `C=270` vs `N=300` (`max=210`) realized G3 budget verdict reversal while preserving the `324/3,888` (`8.33%`) false-feasible baseline; independently verified `1,710/1,710` missing/mutated metadata rejections across all 3 fields × 38 blocks (36 full + partial + shift).
5. **`R11-P1-05` + `P2-02` + `SPATIAL_DELETION_REPORTING` (CLOSED / INCORPORATED — Transparent Prospective Refinement)**:
   - **Why E1's 3rd contrast was prospectively refined to `spatial_coherence_excess`**: During the 300-site offline rehearsal, exact 5-quantile `distance_constrained_rewire` (`min_changed_fraction = 0.50`) returned `unresolved_insufficient_mixing` on `25/25` seeds. Direct graph-theoretic verification showed that on pure geodesic `8-NN` layouts (`N=300`), the shortest 40% distance bins have **zero** unconnected node pairs, capping swappable edges at `17.1–23.0%` (`<< 50%`). Because meteorology has no non-geometric conduit topology, we prospectively updated E1's 3rd contrast *prior to any real data access* to **`spatial_coherence_excess`** using `component_degree_nonspatial_rewire` (exact degree sequence, connected components, and edge-weight multiset preserved; `min_changed_fraction = 0.80`; zero fallback; verified **`25/25` seeds `95.97–98.13%`**), while retaining `distance_constrained_rewire` (zero fallback; rejects the 40-site ring) strictly for conduit networks.
   - G4 reconstructs exact `installed_losses` by scenario intersection (rejecting the impossible `4`-loss-on-`2`-failed counterexample); G2 and G4 apply equal rotation weighting; `spatial_deletions` explicitly reports `removed_held_targets_by_rotation`, `removed_unique_held_sites`, `effective_deletion`, and `spatial_deletion_summary` (`15` cells = `13` effective + `2` unchanged; `usable=False -> macro=None`); and `docs/phase2d_e1_australia_preregistration_v1.md` incorporates modern GHCNh v1.1.0 retrieval-vintage framing (`P2-02`).

---

## 3. Isolated Remote Runner & Live Linux Python 3.10 (`gpu2` `t49964`) Rehearsal Evidence

Remote execution on **`gpu2`** (`csbapr-gpu-py310`, `scheduleurm` task **`t49964`**, `rc=0`, `642.3s`, `peak_ram=1,573 MB`, single-threaded BLAS, exact clean git checkout `765c27cc`) verified:
- **Sealed Access Gate**: Non-rehearsal `train` and `eval` CLI invocations fail closed with `ValueError: PHASE2D_DATA_ACCESS: SEALED` (`0` premature input/journal calls).
- **Live POSIX OS Permission-Denial Proof (`posix_physical_isolation_receipt.json`, SHA-256 `78a9f677...`)**:
  - Negative control: passing a readable `eval` directory via `--verify-inaccessible-path` to `--role train` fails closed (`read access to forbidden outcome path`) before touching the journal.
  - Positive OS proof: non-root Linux training subprocess (`uid=euid=gid=1000`, PID `117377`) against production Stage 3B freeze (`80baa188...`) verified `chmod 0o000` `eval` directory returns OS **`PermissionError` (`errno=13`, `mode_octal="0o0"`, `status="permission_denied"`)** and non-existent mount returns `status="absent"`, recording `os_permission_denied_verified: true`, `all_probed_paths_inaccessible: true`, `can_read_outcomes: false` in a standalone receipt without perturbing byte-identical `freeze_manifest.json`/`freeze_receipt.json`.
- **Full 472-Test Linux Suite (`linux_py310_full_pytest_v3.txt`: `472 passed in 630.08s`)**:
  - `test_299_terminal_stop`: 299-site terminal `infeasible_insufficient_common_sites` stop barring subsequent evaluation.
  - `test_offline_single_shot_rehearsal`: Full 300-site Parquet isolated train -> external SHA freeze -> single-shot eval rehearsal with live POSIX `chmod 0o000`, byte-identical training artifacts under hidden-future mutation, `25/25` mixed spatial-null trials (`>= 0.80`), `6/6` resolved directional predictions (raw + anomaly), exact `first_outcome_access_at < score_start == scoring_started_at <= ended_at` (with `score_start` absent on `ready` and pre-scoring technical failure), `108` Level-1 predictions + `level2_prior_descriptive`, all `38` G3 blocks per variable/rotation, `900` G4 scenarios/field, `1,000` bootstrap replicates + `15` spatial cells (`13` effective + `2` unchanged), logged technical recovery, and completed-eval replay denial.
  - Production adapter parity re-verified on `108 MB` Stage 3B freeze: **`max_abs_error = 0.0`** across `1,800` pairs (`npz_files_opened = 0`, `is_production_primary_freeze = true`).

---

## 4. Explicit Staged Tier-W Authorization Requested

Please audit the attached dossier, compact receipts zip (`round11_phase2d_closure_receipts.zip`), and pushed repository (`765c27cc` / `e54b30dc` + this handoff commit) and provide your formal staged gate verdict:

1. **Closure of All 5 Round 10 Tier-W P1s (`R11-P1-01..05`), 2 P2s (`P2-01..02`), Prospective `spatial_coherence_excess` Refinement, and Isolated Runner Rehearsal**: Do you confirm **`P0_COUNT: 0`**, **`P1_COUNT: 0`**, and **`VERDICT: milestone_passed`**?
2. **Staged Authorization for Tier 1A ONLY (`PHASE2D_TIER1A_AUSTRALIA_TRAIN_ACCESS: AUTHORIZED`)**:
   - **Authorized now (Tier 1A ONLY)**: Remote `scheduleurm` acquisition and execution of **NOAA GHCNh v1.1.0 Australia `by-year/2018..2021` training-only files** on `gpu2` (physically staging ONLY `2018–2021`; ZERO listing, downloading, or mounting of `2022–2024` files anywhere!), running `run_phase2d_e1_runner.py --role train` under `phase2d_e1_australia_v1`.
   - **Strict Stop/Freeze Gate (Tier 1B)**: If eligible common sites `< 300`, record `infeasibility_receipt.json`, stop E1 cleanly, and report back. If `>= 300`, commit & push external `freeze_manifest.json` metadata/SHA + `freeze_receipt.json` + `physical_isolation_receipt.json` + journal snapshot and submit to you for **Tier 1B external freeze verification** before ANY `2022–2024` listing or evaluation access (`PHASE2D_TIER1C_AUSTRALIA_EVAL_ACCESS` remains **`SEALED`** until Tier 1B passes!).
3. **Any Final Operational Constraint for Tier 1A Remote Acquisition/Training**: Flag any concrete check we should enforce when flipping `access` from `"sealed"` to `"tier1a_train_only"` (keeping `eval` hard-blocked until Tier 1B approval!) for the `2018–2021` training-only run.
