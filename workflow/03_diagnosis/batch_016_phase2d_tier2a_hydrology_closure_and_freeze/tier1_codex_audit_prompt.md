# Clean-Commit Independent Tier-L Forensic Audit — Round 16 Phase 2D Tier 2 Hydrology Protocol Closure (`f65c171c1c21016522afb7f6395bae881850aa3c`)

Reply strictly in English. You are a strictly **read-only** forensic auditor (`--sandbox read-only`). Do NOT modify any repository files.

## Exact Scope & Binding Commit
- **Exact Immutable Commit Under Audit**: `f65c171c1c21016522afb7f6395bae881850aa3c` (`git rev-parse HEAD` must match this exact SHA!)
- **Complete Changed-File Manifest (`git show --name-only f65c171c1c21016522afb7f6395bae881850aa3c`)**:
  1. `configs/phase2d_tier2_hydrology_spec.json`
  2. `docs/phase2d_tier2_hydrology_preregistration_v1.md`
  3. `scripts/v2/verify_phase2d_tier2_hydrology.py`
  4. `sensingcompress/v2/phase2d_tier2_hydrology_custody.py`
  5. `sensingcompress/v2/phase2d_tier2_hydrology_harness.py`
  6. `sensingcompress/v2/phase2d_tier2_hydrology_runner.py`
  7. `sensingcompress/v2/phase2d_tier2_hydrology_spec.py`
  8. `tests/test_v2_phase2d_tier2_hydrology.py`
- **Reference Ruling Being Verified**: `workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/web_attachments/Round15_TierW_Ruling.md` and `Round15_Hydrology_Probes.py`.

## Mandatory Forensic Checks (Verify Every Single Item Line-by-Line & Numerically)
1. **Commit Provenance, Protected Baselines & Sealed Boundary**:
   - Confirm `git rev-parse HEAD == f65c171c1c21016522afb7f6395bae881850aa3c` and `git diff --name-only HEAD` has ZERO modified tracked files outside `workflow/loop_*.json`.
   - Confirm **ZERO diff bytes** across ALL protected historical baselines (`47bedea2` Australia E1, `745e96da` Stage 3B, `phase2d_adapter.py`, `phase2d_registry.py`, `configs/phase2d_exposure_registry.json` `cd94ff8c...`, `batch_001`–`batch_015` including `lamah_ce_exposure_clearance_report.json`).
   - Confirm `access == "sealed"`, `REGISTRY_SHA256 == cd94ff8c...`, `STAGE3B_FREEZE_SHA256 == 80baa188...`, `STAGE3B_ARCHIVE_SHA256 == 26388a28...`, and `verify_phase2d_tier2_hydrology.py check-spec` + `check-registry-bindings` + `check-lamah-clearance` pass with exact canonical digests.
   - Confirm Python 3.10 AST compatibility (`ast.parse(..., feature_version=(3, 10))`) across all 6 hydrology Python modules/scripts/tests.
2. **Closure Verification — `P0-01` (`OPTION_M2_PREDICTIVE_ONLY`)**:
   - Confirm endpoint renamed to `directed_spatial_prior_predictive_advantage` with separate `topology_retention_passed`, `predictive_advantage_passed`, and conjunction fields, plus `causal_propagation == "not_identified"` on EVERY outcome (routed, unrouted, pass, fail).
   - Confirm ALL SIX mandatory comparators in `comparators` (`reversed_directed`, `symmetrized`, `matched_rewired`, `covariance_only`, `common_mode_only`, `installed_physical_mean`) with paired bootstrap & deletion uncertainty exports for all six.
   - Independently try to break the gate:
     - `downstream=0.98`, `symmetrized=0.50`, all other controls `1.00` -> MUST return `False`.
     - `same_flow` (identical evaluation flows after heterogeneous training means) -> MUST FAIL predictive advantage because `installed_physical_mean` achieves `< 1e-12` error.
     - Zero-error (`b == 0.0`) or `None`/non-finite comparator -> MUST FAIL (`_relative_gain` returns `None`).
     - No-observation day fallback for `installed_physical_mean` uses `max(0, mu[h])` per held target.
     - Joint ridge relabeled `contemporaneous_plus_lagged` (`time_of_issue = "<= t"`), 1-day lag strictly `<= t-1` (`max_input_day_index = 729`) with identical nuisance predictor (`installed_lag1_mean`), explicit reachability counts, common reachable target-days, matched missingness, and `historical_held_target_used = False`.
3. **Closure Verification — `W-P1-09` (`OPTION_R1_PER_COMPONENT_DEGREE_80PCT`)**:
   - Confirm per-component `per_component_degree_rewire`: deterministic stable component & edge order, single seeded RNG stream across `20261231..20261255`, exactly `40 * m_c` proposals within each component `m_c >= 2`, immutable edges (`m_c == 1`) preserved verbatim and included in the global denominator `m_total`.
   - Confirm ALL invariants (simple positive symmetric loop-free graph, exact component membership & connectivity, unweighted degree, per-component weight multiset) are **recomputed from the completed CSR and asserted** (never hardcoded `True`), and try tampering with an invariant to verify rejection.
   - Confirm `>= 0.80` turnover threshold is enforced in BOTH generation (`freeze_directed_mechanism`, withholding freeze if any routed panel fails!) AND evaluation (`_directed_report`, zero remaining hardcoded `0.50`!).
   - Confirm archival of `adjacency_sha256`, attempted/accepted swaps, strength changes, geodesic edge lengths, 300 pairwise between-seed overlaps, exact Prüfer tree benchmark, and purely descriptive 2-bin companion.
4. **Closure Verification — `P1-03` (Single Portable Strict Revision Grammar & Duplicate JSON Keys)**:
   - Confirm ONE regex-based, Python-version-independent `_parse_revision_label` governs BOTH cutoff enforcement and revision ordering, and `_snapshot_moment` uses the exact same strict extended UTC grammar.
   - Actively probe rejection of `20250601T120000Z`, `2025-W23-7T12:00:00Z`, `20250601`, naive `2025-06-01T12:00:00`, `"r"`, blanks, booleans, duplicate JSON field names at nested depths, and late dated revisions on missing/singleton/losing/tied rows, PLUS acceptance of exact cutoff `2025-01-01T00:00:00Z` / `2025-01-01T02:00:00+02:00` and rejection of 1-second excess `2025-01-01T00:00:01Z` / `2025-01-01T02:00:01+02:00`.
5. **Closure Verification — `P1-08` (Durable Terminal Journal & Publication-Only Recovery)**:
   - Independently probe post-`os.replace` lock-unlink `OSError` (exact `Round15_Hydrology_Probes.py` attack!), `pending.unlink` `OSError`, unreadable/corrupted/ambiguous journal replay, failed publication (`os.replace(pending, final)`), interrupted directory fsync, and `clear_stale_journal_lock` separation from scoring grants.
   - Verify 1 score total, intact `0o444` digest on `evaluation.json.tmp`, NO conversion of `completed` to `failed`, and idempotent `publish_committed_evaluation` without rescoring.
6. **Closure Verification — `W-P1-10` (Nested USGS Shared-Value Consistency)**:
   - Confirm `verify_usgs_nested_consistency` runs STRICTLY BEFORE `job.score_start(journal)` in `run_eval_stage` (and again inside `_score`), AND `project_canonical_usgs_panels` projects from one canonical USGS extraction.
   - Actively probe rejection BEFORE `score_start` of conflicting values (`10, 1000, 0` ft³/s), valid-vs-absent disagreements, `returned` disagreements, `clean_mask` disagreements, site-status disagreements, selected tier/status disagreements, selected revision disagreements, selected qualifiers disagreements, preserved leading zeros (`"0001"` vs `"1"`), transitive aliases, and alternate unit spellings (`cfs` / `ft^3/s` / `ft3/s` / `ft³/s`).
7. **Closure Verification — `W-P2-01` & G3 Action-Vector Equality Check**:
   - Confirm `freeze_tier2_g3_policies` exports `action_vector_comparison` comparing Option B's full 36-element `(placement, ratio, effective_b)` vector against `calibrated_lw` and `historical_d1_replay`, carried unchanged into evaluation without retuning, accurately separating equal declaration counts from identical effective-budget vectors.
   - Confirm spec, preregistration, executable code, and tests are 100% mutually consistent with no lingering old 5-bin / 50% / 4-comparator / causal-claim wording or stale provenance claims.

## Required Machine-Readable Audit Verdict Block
End your audit report with this exact block (be strictly honest — report ANY real P0 or P1 defect you find, because Condition 4 of Round 15 requires BOTH `OPEN_P0_COUNT: 0` AND `OPEN_P1_COUNT: 0` before Tier 2A Freeze!):
```text
AUDITED_HEAD_SHA: <40-char git rev-parse HEAD>
TIER1_VERDICT: PASS_ZERO_P0_ZERO_P1 | FAIL_WITH_OPEN_P0_OR_P1
OPEN_P0_COUNT: <int>
OPEN_P1_COUNT: <int>
OPEN_P2_COUNT: <int>
IMMUTABLE_FILES_UNTOUCHED: YES | NO
SEALED_DATA_BOUNDARY_INTACT: YES | NO
CLOSURE_P0_01_M2: CLOSED | OPEN
CLOSURE_P1_03_REVISION_GRAMMAR: CLOSED | OPEN
CLOSURE_P1_08_JOURNAL_PUBLICATION: CLOSED | OPEN
CLOSURE_W_P1_09_R1_REWIRING: CLOSED | OPEN
CLOSURE_W_P1_10_USGS_CONSISTENCY: CLOSED | OPEN
CLOSURE_W_P2_01_PROVENANCE_AND_G3: CLOSED | OPEN
```
