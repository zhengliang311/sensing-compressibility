# Neon Surgical Harness Prompt — Round 16 Phase 2D Tier 2 Hydrology Protocol Closure (`phase2d_tier2_hydrology_v1`)

Reply strictly in English.

## Objective
Implement the complete, exact closure of ALL 6 findings (`P0-01`, `P1-03`, `P1-08`, `W-P1-09`, `W-P1-10`, `W-P2-01` + G3 pre-discovery action-vector equality check) mandated by the binding Round 15 Tier-W ruling (`workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/web_attachments/Round15_TierW_Ruling.md` and `Round15_Hydrology_Probes.py`).

## Hard Constraints & File Whitelist (ANTI-DRIFT BAN)
1. **STRICT FILE WHITELIST** — You may ONLY edit these 8–9 files (ZERO edits to any other file in the repository!):
   - `configs/phase2d_tier2_hydrology_spec.json`
   - `docs/phase2d_tier2_hydrology_preregistration_v1.md`
   - `sensingcompress/v2/phase2d_tier2_hydrology_spec.py`
   - `sensingcompress/v2/phase2d_tier2_hydrology_custody.py`
   - `sensingcompress/v2/phase2d_tier2_hydrology_harness.py`
   - `sensingcompress/v2/phase2d_tier2_hydrology_runner.py`
   - `scripts/v2/verify_phase2d_tier2_hydrology.py`
   - `scripts/v2/run_phase2d_tier2_hydrology_runner.py` (only if strictly needed; keep CLI backward-compatible)
   - `tests/test_v2_phase2d_tier2_hydrology.py`
2. **ZERO DIFF BYTES** across ALL protected historical baselines:
   - Immutable Stage 3B (`745e96da`, `80baa188...`, `26388a28...`), `phase2d_adapter.py`, `phase2d_registry.py`, `configs/phase2d_exposure_registry.json` (`cd94ff8c...`), ALL Australia E1 files (`47bedea2`), ALL `batch_001`–`batch_015` files (including `batch_015.../results/lamah_ce_exposure_clearance_report.json` — keep `audit_lamah_ce_clearance(ROOT)` returning the exact same dict so the archived static clearance report remains bit-for-bit reproducible!).
3. **SEALED BOUNDARY**: Keep `access: "sealed"` in `configs/phase2d_tier2_hydrology_spec.json`, `REGISTRY_SHA256 = "cd94ff8c..."`, `STAGE3B_FREEZE_SHA256 = "80baa188..."`, and `STAGE3B_ARCHIVE_SHA256 = "26388a28..."`. Do NOT touch or probe any real data or network URLs.
4. **Python 3.10.14 AST Compatibility**: All modified Python files MUST parse cleanly under `ast.parse(..., feature_version=(3, 10))` and avoid Python 3.11+ stdlib-only behavior (e.g., `hashlib.file_digest` or Python 3.11+ relaxed `fromisoformat`).

---

## Detailed Surgical Requirements (Must Satisfy EVERY Clause)

### 1. `P0-01` — Adopt `OPTION_M2_PREDICTIVE_ONLY` (Complete M2 Implementation)
Read `Round15_TierW_Ruling.md` §2 carefully and implement ALL 5 clauses:
- **Endpoint Naming & Separate Fields**:
  - Rename the confirmatory endpoint to `directed_spatial_prior_predictive_advantage` (preregistration prose: *direction-informed same-day reconstruction advantage*).
  - Record `causal_propagation = "not_identified"` on EVERY directed-mechanism report and top-level `directed_mechanism` evaluation payload (pass, fail, unrouted, or synthetic).
  - Expose separate boolean fields on every routed report and top-level `directed_mechanism` payload (CONUS determines primary verdict):
    - `endpoint_name = "directed_spatial_prior_predictive_advantage"`
    - `causal_propagation = "not_identified"`
    - `topology_retention_passed` (bool: 25/25 R1 mixed >= 80%, all invariants verified, spatial Q1 defined, `Q1_topology_empirical_p <= 0.05`, `symmetrized_Q1_spatial_nontrivial > mean(matched_rewired_Q1_spatial_nontrivial)`)
    - `predictive_advantage_passed` (bool: `downstream_directed` D1 NRMSE improves by `>= 0.01` relative to ALL SIX required comparators on one common service — `physical` or `equal_site_standardized` — and deteriorates by `<= 0.01` relative to each of those six comparators on the other service)
    - `directed_spatial_prior_predictive_advantage` (bool: `topology_retention_passed and predictive_advantage_passed`)
    - `passed` (bool: equals `directed_spatial_prior_predictive_advantage`)
- **ALL SIX Mandatory Comparators**:
  - `comparators = ["reversed_directed", "symmetrized", "matched_rewired", "covariance_only", "common_mode_only", "installed_physical_mean"]`
  - `controls = ["downstream_directed", "reversed_directed", "symmetrized", "covariance_only", "matched_rewired", "common_mode_only", "installed_physical_mean"]`
  - Make **`symmetrized`** a mandatory comparator in `directed_mechanism_passed()` (fixing the omitted-symmetrized bug where `downstream=0.98`, `symmetrized=0.50`, others `1.00` wrongly passed!).
  - Add **`installed_physical_mean`**:
    - On each day `t`, average ONLY observed installed gauges `y[t, s]` in physical units (`m^3/s`).
    - When `>= 1` installed gauge is observed on day `t`, broadcast `max(0.0, mean_installed_physical[t])` to ALL held targets `h` in physical units.
    - When `0` installed gauges are observed on day `t`, fall back per held target `h` to `max(0.0, mu[h])` (held-site training climatology).
    - Score the exact same physical-unit predictions on BOTH `physical` and `equal_site_standardized` services with the exact same masks, prefix budgets, rotations, strata, paired bootstrap (`1,000`), and basin deletions!
  - **Undefined / Zero-Error Control Guard (`_relative_gain`)**:
    - Fail closed on ANY undefined required comparison: if `a is None or b is None or not isfinite(a) or not isfinite(b) or b <= 0`, return `None` (which fails `directed_mechanism_passed`). A zero-error control (`b == 0`) can NEVER give a strict relative win or pass!
  - **Paired Uncertainty Exports**:
    - `_paired_uncertainty` MUST include all 6 required comparators (including `symmetrized` and `installed_physical_mean`) with bootstrap and deletion summaries!
- **Descriptive Lag Analyses**:
  - Keep lag analyses strictly descriptive (`role = "descriptive_only"`, `causal_propagation = "not_identified"`, `historical_held_target_used = False`).
  - Relabel the joint (`t` and `t-1`) ridge predictor from `causal_ridge` to **`contemporaneous_plus_lagged`** (with explicit `time_of_issue = "<= t"`).
  - For the 1-day-ahead (`<= t-1`) comparison (`upstream_lag1`, `reversed_lag1`, plus nuisance-only baseline `lag1_nuisance_only` using only installed `t-1` standardized mean so upstream/reversed add routed lag on top of an identical nuisance predictor — OR keep `upstream` vs `reversed` with identical nuisance predictor `installed_lag1_mean`!):
    - Enforce `assert_time_of_issue(previous, t)` (`time_of_issue = "<= t-1"`, `max_input_day_index = 729` for target days `1..730`).
    - Explicitly restrict the paired `upstream` vs `reversed` 1-day-ahead comparison to **common reachable target-days** (held sites reachable by BOTH upstream and reversed graphs, with matched missingness mask and identical nuisance predictor!), reporting `upstream_reachable_targets`, `reversed_reachable_targets`, `common_reachable_targets`, `common_target_days`, and paired losses (`upstream_on_common`, `reversed_on_common`, `nuisance_on_common`, plus full-held losses). Never use historical held-target observations!

### 2. `W-P1-09` — Adopt `OPTION_R1_PER_COMPONENT_DEGREE_80PCT` (Complete R1 Implementation)
Read `Round15_TierW_Ruling.md` §3 carefully and implement ALL clauses:
- **Per-Component R1 Rewiring Function (`per_component_degree_rewire`)**:
  - Start each seed in `20261231..20261255` from the original symmetrized graph `w` (positive, symmetric, loop-free, finite, non-empty).
  - Extract connected components in deterministic stable order: sort vertices ascending within each component, then sort components by `(min_vertex, len(nodes))`.
  - Within each component `c` with `m_c` undirected edges `(u, v)` (`u < v`, sorted lexicographically):
    - If `m_c <= 1`: immutable (`attempted = 0`, `accepted = 0`; edges kept verbatim and INCLUDED in the global edge denominator `m_total = sum(m_c)`!).
    - If `m_c >= 2`: run **EXACTLY `40 * m_c` proposals** within component `c` using deterministic seed derivation from `seed` (e.g., advancing one `np.random.default_rng(seed)` across components in deterministic stable order, drawing `(i, j, flip)` in `[0, m_c) x [0, m_c) x {0, 1}`).
    - Reject if `len({u, v, x, y}) != 4`, reject parallel edges (`has_edge(u, y)` or `has_edge(x, v)`), tentatively swap `(u,v),(x,y) -> (u,y),(x,v)`, reject and revert if `not nx.has_path(graph_c, u, v)` (necessary and sufficient to preserve component connectivity!).
    - Slot-bind original component edge weight `w_c[i]` to slot `i`, preserving each component's exact weight multiset.
  - **Independent Recomputation & Assertion of ALL Invariants** (NEVER hardcode `True`!):
    - Assemble the full rewired sparse CSR matrix `rewired` and independently verify by recomputation:
      1. Vertex count and simple symmetric loop-free positive finite edges,
      2. Exact connected-component membership & connectivity (`new_components == orig_components`),
      3. Exact per-vertex unweighted degree (`np.array_equal(new_deg, orig_deg)`),
      4. Exact per-component weight multiset (`np.array_equal(sorted_new_w_c, sorted_orig_w_c)` for every component `c`).
    - If any invariant fails, raise `ValueError("R1 rewiring invariant violated")`!
  - **Turnover & Threshold**:
    - `changed_edge_fraction = len(orig_edge_set - new_edge_set) / m_total` (ALL original undirected edges including immutable edges in denominator!).
    - Default `min_changed_fraction = 0.80` (`>= 80%`). Return `adjacency = rewired` if `changed_edge_fraction >= min_changed_fraction` else `None` (`status = "ok"` vs `"unresolved_insufficient_mixing"`).
  - **Required Per-Seed & Across-Seed Diagnostics**:
    - Per-seed report includes: `status`, `changed_edge_fraction`, `accepted_swaps`, `attempted_swaps`, `total_edges`, `multi_edge_component_edges`, `immutable_edges`, `adjacency_sha256` (canonical SHA-256 of sorted upper-triangular `(u, v, weight)`), `invariants_verified` (recomputed `True`), `components_preserved`, `degree_preserved`, `simple_edges_preserved`, `weight_multiset_preserved`, weighted node strength changes (`max_abs_strength_change`, `mean_abs_strength_change`, `l1_strength_change_ratio`), and geodesic edge-length summary (`max_edge_distance_before`, `max_edge_distance_after`, `mean_edge_distance_before`, `mean_edge_distance_after`, `median_edge_distance_before`, `median_edge_distance_after`).
    - Across-25-seed summary (`rewiring_summary` stored on frozen directed state and echoed in evaluation report):
      - `between_seed_overlap`: min, median, mean, max pairwise edge overlap fraction across all `C(25,2)=300` seed pairs (when 25 rewires succeed, else `None`).
      - `prufer_tree_benchmark`: exact Prüfer fixed-degree tree expected-retention benchmark (`sum_{comp tree} (0 if n_c==1 else 1 if n_c==2 else sum(d_i*(d_i-1))/(n_c-2))` across tree components, `all_components_are_trees`, `expected_retained_edges`, `expected_changed_fraction`, and comparison with empirical mean turnover).
      - Optional descriptive 2-bin distance-constrained companion (`n_bins = 2`, `min_changed_fraction = 0.50`, purely descriptive sensitivity in `rewiring[s]["distance_2bin_sensitivity"]` — NEVER blocks primary R1, marked `unresolved_insufficient_mixing` if it fails to mix!).
  - **Update BOTH Generation AND Evaluation**:
    - `freeze_directed_mechanism` uses R1 (`min_changed_fraction = 0.80`) as primary `matched`.
    - `_directed_report` checks `min_changed_fraction` from `SPEC["directed_mechanism"]["min_changed_fraction"]` (`0.80`, replacing the hardcoded `0.50`!) AND verifies `len(frozen["rewiring"]) == 25` and `all(x["matched"]["invariants_verified"] and x["matched"]["changed_edge_fraction"] >= 0.80 for x in frozen["rewiring"])`!
    - Keep `sparse_distance_constrained_rewire` available for the optional 2-bin descriptive sensitivity and backward-compatible E1 parity test (update `test_hydro_sparse_rewire_matches_e1` or keep E1 parity check cleanly alongside new R1 tests!).

### 3. `P1-03` — Single Python-Version-Independent Strict Revision Grammar & Duplicate-Key Rejection
Read `Round15_TierW_Ruling.md` §4 (`P1-03`) carefully:
- Implement ONE explicit regex-based, Python-version-independent `_parse_revision_label(label)` function in `phase2d_tier2_hydrology_spec.py` (do NOT delegate to `datetime.fromisoformat` which differs across Python 3.10 vs 3.12!):
  - **Strict Extended ISO Date**: `^(\d{4})-(\d{2})-(\d{2})$` -> validate via `date(y, m, d)` -> `("iso", datetime(y, m, d, 0, 0, 0, tzinfo=timezone.utc))`.
  - **Strict Extended ISO Datetime with Explicit Offset**: `^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,6}))?(Z|([+-])(\d{2}):(\d{2}))$` -> validate calendar date, time fields, offset (`0<=oh<=23`, `0<=om<=59`), convert to UTC via `.astimezone(timezone.utc)` -> `("iso", dt_utc)`.
  - **Strict Version Tag**:
    - Prefixed version: `^(?:rev|v|r)(\d+(?:\.\d+)*)$` (case-insensitive) -> `("version", tuple(map(int, m.group(1).split("."))))`.
    - Dotted version: `^(\d+\.\d+(?:\.\d+)*)$` -> `("version", tuple(map(int, m.group(1).split("."))))`.
    - Small non-negative integer version (`1`–`7` digits ONLY, explicitly excluding bare 8-digit dates like `20250601` and longer bare timestamps!): `^(\d{1,7})$` -> `("version", (int(m.group(1)),))`.
  - **Reject ALL unsupported or ambiguous labels** (raising `ValueError("Unsupported or ambiguous revision label")`): including `20250601T120000Z`, `2025-W23-7T12:00:00Z`, `20250601`, `2025-06-01T12:00:00` (naive, no offset), `2025-06-01 12:00:00`, `"r"`, `"latest"`, `""` (empty non-None string — wait: decide cleanly: if `revision` key is present with `None`, treat as unrevisioned; if present as whitespace/empty string `""`, treat as invalid or unrevisioned — rejecting blank string or normalizing strictly; note current code does `str(revision).strip() or None` — better: if `revision is None`, unrevisioned; if `isinstance(revision, bool)` or empty/blank string `""`, reject with `ValueError("Unsupported or ambiguous revision label")`!).
- **Validate EVERY Row BEFORE Quality Selection & BEFORE Invalid-Value Skipping**:
  - Parse every non-None `revision` via `_parse_revision_label(revision)` immediately when reading each row — including rows with missing/negative/nonfinite `value`, singleton rows, losing quality-tier rows, and tied rows!
  - If `snapshot is not None` and `kind == "iso"` and `parsed_value > snapshot`: immediately raise `ValueError("Revision newer than registered provider snapshot")`!
  - Use the EXACT SAME `_parse_revision_label` in `_latest_revision(rows)` so cutoff enforcement and ordering share 100% identical classification!
  - Also make `_snapshot_moment(value)` use the exact same strict extended ISO UTC timestamp parser (rejecting basic/week/naive timestamps on ALL Python versions!).
- **Reject Duplicate JSON Field Names**:
  - Add `loads_strict_json(raw)` using `object_pairs_hook` that raises `ValueError(f"Duplicate JSON field name: {k}")` if any key repeats in any JSON object.
  - Use `loads_strict_json` in `run_eval_stage` (for `observations.jsonl`, manifests, receipts), `custody._read_external`, `custody._verify_stage_grant`, `Tier2ReleaseJournal._load`, and `verify_phase2d_tier2_hydrology.py`!

### 4. `P1-08` — Durable Terminal Journal & Publication-Only Recovery
Read `Round15_TierW_Ruling.md` §4 (`P1-08`) carefully:
- **In `Tier2ReleaseJournal._commit` (`phase2d_tier2_hydrology_custody.py`)**:
  - Track `replaced = False` -> set `replaced = True` right after `os.replace(pending, self.path)`.
  - Guard `pending.unlink(missing_ok=True)` with `with suppress(OSError):` so pending cleanup failure NEVER masks the primary error or skips lock cleanup!
  - Guard `lock.unlink(missing_ok=True)`:
    - If `not replaced` (exception occurred BEFORE durable journal replacement): suppress `OSError` on `lock.unlink` so the primary pre-commit error propagates cleanly.
    - If `replaced` (transition IS durably committed): attempt `lock.unlink(missing_ok=True)`; if `OSError` occurs on lock cleanup, DO NOT revert or delete committed journal — raise `OSError` (or let caller handle stale lock cleanly via durable replay!).
  - Provide an explicit separate helper `clear_stale_journal_lock(journal_path)` that verifies the journal chain replays cleanly to a terminal state (`completed` or `failed`) before unlinking a leftover `.lock` file — strictly distinguished from any new scoring grant (zero journal mutation, zero new attempt!).
- **In `run_eval_stage` AND `run_freeze_stage` (`phase2d_tier2_hydrology_runner.py`)**:
  - In `except BaseException as exc:` around `finish()` / `commit_freeze()`:
    - **ALWAYS replay `journal.snapshot()` FIRST before permitting ANY cleanup or calling `job.failed()`!**
    - If `journal.snapshot()` raises ANY exception (unreadable, locked/corrupted, or ambiguous replay): **DO NOT delete `pending` bytes and DO NOT call `job.failed()`** — immediately re-raise to stop for independent recovery!
    - Look up the latest attempt in the replayed snapshot matching `job.attempt_id`:
      - If `current["status"] == "completed"`: **NEVER delete `pending` (or final) bytes and NEVER call `job.failed()`!** Verify (if `pending` exists and `final` does not) that `pending` matches `current["evaluation_sha256"]` (still `0o444`), and re-raise so operator can run `publish_committed_evaluation` (and `clear_stale_journal_lock` if needed) without rescoring!
      - ONLY if `current["status"] == "ready"` (genuinely uncommitted!): safely remove uncommitted `pending` (`with suppress(OSError)` on chmod + unlink) and record `job.failed(journal, exc)`.
- **`publish_committed_evaluation(out_dir, journal_path)`**:
  - Must succeed even if a stale `.lock` file exists alongside `release_journal.json` (reading journal is lock-free & verified against full SHA-256 chain!).
  - Verify `evaluation.json.tmp` against committed `evaluation_sha256`, ensure `0o444`, atomically `os.replace(pending, final)`, fsync directory (guarded `with suppress(OSError):` on POSIX), and return `final` without rescoring or modifying the journal! If `final` already exists and matches `evaluation_sha256` with `pending` absent, verify and return `final` idempotently.

### 5. `W-P1-10` — Nested USGS Shared-Value Consistency (Pre-`score_start`!)
Read `Round15_TierW_Ruling.md` §4 (`W-P1-10`) carefully:
- **Per-Gauge-Day Provenance in `normalize_hydrology_observations`**:
  - Keep compact memory-efficient arrays (`< 90 MB` even at CONUS `N=7,780`):
    - `returned`: `(731, N)` bool (whether any row arrived for `(day, site)`),
    - `selected_tier`: `(731, N)` int8 (`-1` if invalid/missing; for USGS: `0=Provisional, 1=Approved_other, 2=Approved_clean_no_backwater`; for others: `0`),
    - `selected_status_code`: `(731, N)` int8 (`-1` if invalid/missing; for USGS: `0=Provisional, 1=Approved`),
    - `selected_revision_id`: `(731, N)` int32 indexing `revision_vocab` (list of canonical revision strings, `-1` for None; for tied rows, store the winning selected revision; store canonical comparable key string so `"2024-12-31"` and `"2024-12-31T00:00:00Z"` or `"rev01"` and `"rev1"` compare consistently via `_parse_revision_label`!),
    - `selected_qualifiers_id`: `(731, N)` int32 indexing `qualifier_vocab` (list of sorted canonical uppercase qualifier tuples for the winning rows, `-1` for missing),
    - `site_status_by_physical_id`: dict mapping canonical physical station ID -> site status string.
  - Ensure unit normalization handles alternate USGS unit spellings cleanly (e.g., `"ft^3/s"`, `"ft3/s"`, `"cfs"`, `"ft³/s"`, case-insensitive / whitespace-stripped? Wait: check existing tests! `test_strict_roster_dates_quantity_and_unit` tests `unit="m^3/s"` rejected for USGS and `unit="cms"` rejected for EU! Support canonical spellings in spec `["ft^3/s", "ft3/s", "cfs", "ft³/s", "FT3/S", "CFS"]` via a clean normalized unit helper while continuing to reject foreign units like `"m^3/s"`, `"L/s"`, `"cms"`!).
- **Single Canonical USGS Extraction + Deterministic Panel Projections (`project_canonical_usgs_panels`)**:
  - Provide `project_canonical_usgs_panels(records, panel_rosters, *, site_status_by_panel, alias_pairs=(), snapshot_utc=None)` that normalizes the canonical union of USGS stations ONCE and deterministically projects `(y, mask, clean_mask, returned, selected_tier, selected_status_code, selected_revision_id, selected_qualifiers_id, diagnostics)` onto each registered USGS panel roster!
- **Pre-`score_start` Cross-Panel Consistency Verifier (`verify_usgs_nested_consistency`)**:
  - Accept `{pid: (station_ids, normalized_obs)}` for any subset of registered USGS panels (`CONUS`, `HUC-05`, `Mississippi`) and `alias_pairs=()`.
  - Normalize ALL station IDs via `_physical_id("usgs", alias_pairs)` (preserving leading zeros — `"0001"` != `"1"` unless aliased — and transitive alias closure!).
  - For every shared physical gauge `g` appearing in two or more USGS panels, verify:
    1. Identical `dates` (`731` days),
    2. Identical `site_status` for physical gauge `g` (if provided),
    3. Exact `returned` equality across all 731 days,
    4. Exact `mask` equality across all 731 days (rejects valid-vs-absent disagreements!),
    5. Exact `clean_mask` (`approved_clean_mask`) equality across all 731 days,
    6. Exact `y` equality on all valid days (`np.allclose(ya, yb, rtol=0.0, atol=1e-12)` — rejects `10` vs `1000` vs `0` ft³/s!),
    7. Exact `selected_status_code` & `selected_tier` equality on all valid days,
    8. Exact canonical parsed `selected_revision` equality on all valid days,
    9. Exact `selected_qualifiers` equality on all valid days!
  - Raise descriptive `ValueError("USGS nested panel consistency violation: ...")` on ANY discrepancy!
  - Call `spec.verify_usgs_nested_consistency(...)` in `run_eval_stage` **STRICTLY BEFORE `job.score_start(journal)`** (AND also inside `_score` as defense-in-depth)! Return a compact `consistency_verified: True` summary attached to `usgs_nested_overlap`.
  - Fix synthetic rehearsal (`verify_phase2d_tier2_hydrology.py`) and test fixtures (`tests/test_v2_phase2d_tier2_hydrology.py`) so synthetic USGS panels (`CONUS`, `HUC-05`, `Mississippi`) have consistent observations on overlapping station IDs!

### 6. `W-P2-01` + G3 Pre-Discovery Action-Vector Equality Check + Digest Re-Pinning
- **G3 Pre-Discovery Action-Vector Equality Check (`freeze_tier2_g3_policies` & `evaluate_tier2_g3_decision_sufficiency`)**:
  - In `freeze_tier2_g3_policies`, compare Option B's full 36-query `(placement, ratio, effective_b)` action vector against BOTH `calibrated_lw` and `historical_d1_replay`:
    ```python
    action_vector_comparison = {
        comp: {
            "identical_effective_budget_vector": bool(vec_b == vec_c),
            "n_differing_queries": int(sum(x != y for x, y in zip(vec_b, vec_c))),
            "n_queries": len(vec_b),
            "positive_success_gain_structurally_impossible": bool(vec_b == vec_c),
        }
        for comp in COMPARATORS
    }
    ```
  - Store `action_vector_comparison` in the frozen G3 policy AND carry it verbatim into `evaluate_tier2_g3_decision_sufficiency` output (preserving any structural negative without retuning!).
- **Spec, Preregistration & Digest Re-Pinning**:
  - Update `configs/phase2d_tier2_hydrology_spec.json` and `docs/phase2d_tier2_hydrology_preregistration_v1.md` accurately for M2, R1 (`0.80`, per-component `40*m_c`, Prüfer benchmark, optional descriptive 2-bin sensitivity), single portable strict revision grammar, durable post-commit journal & publication-only recovery, canonical nested USGS shared-value consistency, and G3 pre-discovery action-vector equality check.
  - Re-pin `TIER2_SPEC_SHA256` and `TIER2_DOCUMENT_SHA256` in `scripts/v2/verify_phase2d_tier2_hydrology.py`.
- **Comprehensive Inverted Regression Tests (`tests/test_v2_phase2d_tier2_hydrology.py`)**:
  - Keep ALL existing passing coverage (updating only expectations superseded by M2 / R1 / P1-03 / W-P1-10) AND add comprehensive tests covering EVERY inverted case from `Round15_Hydrology_Probes.py`:
    - M2: `same_flow` fails (`installed_physical_mean < 1e-12`), `symmetrized` omission (`0.98` vs `0.50` vs `1.00`) fails, zero-error/undefined control fails, `wave` vs `permuted_wave` has `causal_propagation == "not_identified"` and `endpoint_name == "directed_spatial_prior_predictive_advantage"`, separate `topology_retention_passed`/`predictive_advantage_passed`/`directed_spatial_prior_predictive_advantage`, `installed_physical_mean` no-observation climatology fallback, descriptive `contemporaneous_plus_lagged` + strictly `<= t-1` 1-day lag on common reachable target-days, paired uncertainty includes all 6 comparators.
    - R1: per-component `40 * m_c` rewiring on multi-component graphs with immutable single-edge components in denominator, recomputed invariant assertions (components, degree, simple edges, per-component weight multiset), adjacency digests, strength & edge-length changes, between-seed overlaps, Prüfer tree expected-retention benchmark, fresh-process reproducibility, `>= 0.80` enforced in BOTH generation AND evaluation, optional descriptive 2-bin sensitivity.
    - P1-03: rejects `20250601T120000Z`, `2025-W23-7T12:00:00Z`, `20250601`, naive `2025-06-01T12:00:00`, `"r"`, duplicate JSON field names; accepts exact cutoff `2025-01-01T00:00:00Z` and offset-converted `2025-01-01T02:00:00+02:00`, rejects 1-second excess (`2025-01-01T00:00:01Z`, `2025-01-01T02:00:01+02:00`) across missing, singleton, losing quality-tier, and tied rows.
    - P1-08: post-`os.replace` lock-unlink `OSError`, `pending.unlink` `OSError`, unreadable/ambiguous journal replay, failed publication, interrupted directory fsync, stale-lock cleanup separate from new grant — asserts 1 score total, intact `0o444` digest, NO conversion to `failed`, and successful publication-only recovery without rescoring.
    - W-P1-10: conflicting nested USGS values (`10`, `1000`, `0` ft³/s), valid-vs-absent disagreements, QC/clean-mask disagreements, status disagreements, selected-revision disagreements, transitive aliases, preserved leading zeros (`"0001"` vs `"1"`), alternate unit spellings (`cfs` / `ft^3/s` / `ft3/s` / `ft³/s`), exact duplicates, canonical single extraction + panel projection, and abort STRICTLY BEFORE `score_start`!
    - G3 action-vector equality check (identical vectors vs equal-count different-budget vectors).

---

## Mandatory Local Verification Commands Before Finishing
Run ALL of the following with the offline Python environment (`$env:PYTHONPATH="$env:LOCALAPPDATA\uv\cache\archive-v0\OVlU93V6ZkTsArPlaZbbF;$env:PYTHONPATH"`, `$env:PYTHONDONTWRITEBYTECODE="1"`, `$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"`, `$env:OMP_NUM_THREADS="1"`, `$env:OPENBLAS_NUM_THREADS="1"`, `$env:MKL_NUM_THREADS="1"`):
1. `python scripts/v2/verify_phase2d_tier2_hydrology.py check-spec`
2. `python scripts/v2/verify_phase2d_tier2_hydrology.py check-registry-bindings`
3. `python scripts/v2/verify_phase2d_tier2_hydrology.py check-lamah-clearance --out-json workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/results/lamah_ce_exposure_clearance_report.json` (must succeed with exact match and zero edits to the batch_015 file!)
4. `python scripts/v2/verify_phase2d_tier2_hydrology.py run-synthetic-rehearsal`
5. `python -m pytest -p no:cacheprovider -q tests/test_v2_phase2d_tier2_hydrology.py`
6. `git status -sb` and `git diff --stat` confirming ONLY whitelisted files changed and ZERO protected historical files touched.
