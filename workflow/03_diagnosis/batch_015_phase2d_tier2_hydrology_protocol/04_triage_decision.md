# Round 15 Triage Decision — Phase 2D Tier 2 Locked Hydrology Protocol (`phase2d_tier2_hydrology_v1`)

- **Round / Batch**: Round 15 (`batch_015_phase2d_tier2_hydrology_protocol`)
- **Audited Code Commit**: `9ab0e3a85028e15b0580f404cdfbf9682252a4a6`
- **Handoff Evidence Commit**: `78d1153a3518cdb28f8afa57b56cbc0b92d24c1b`
- **Protected Historical Baselines Untouched**: `YES` (`0` diff bytes across immutable Stage 3B `745e96da` / `80baa188...`, archive `26388a28...`, `phase2d_adapter.py` `80c9343b`, `phase2d_registry.py` + `configs/phase2d_exposure_registry.json` `cd94ff8c...`, Australia E1 `47bedea2`, and `batch_001`–`batch_014`).
- **Sealed Data Boundary**: `INTACT` (`access = "sealed"`, `val_npz_opened = 0`, ZERO Tier 2 `2023–2024` / `2016–2017` or Tier 3 `WebTRIS >= 2024-04-01` / `PeMS >= 2026-05-11` listing, download, mount, observation access, or scoring).

---

## 1. Tier-W Binding Verdict & Local Independent Reproduction

ChatGPT Web `6.3 Astra Pro` (max) returned its binding architectural ruling (`03_web_diagnosis.md`, `web_attachments/Round15_TierW_Ruling.md`, `web_attachments/Round15_Hydrology_Probes.py`, `web_attachments/Round15_Hydrology_Probe_Results.json`):

```text
VERDICT: needs_revision
P0_COUNT: 1
P1_COUNT: 4
P2_COUNT: 1
DIRECTED_MECHANISM_RULING: OPTION_M2_PREDICTIVE_ONLY
REWIRING_NULL_RULING: OPTION_R1_PER_COMPONENT_DEGREE_80PCT
LAMAH_CE_CLEARANCE: CLEARED_CONDITIONAL
TIER2_HYDROLOGY_FREEZE_ACCESS: AUTHORIZED_AFTER_P0_P1_CLOSURE
TIER2_HYDROLOGY_EVAL_ACCESS: SEALED
```

### Independent Local Probe Verification (Windows Checkout `78d1153a`)
Executed `python workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/web_attachments/Round15_Hydrology_Probes.py --repo .` (`EXIT=0`, 24s), reproducing every quantitative exhibit against `Round15_Hydrology_Probe_Results.json`:
- **Pins & Receipts**: `release_id="phase2d_tier2_hydrology_v1"`, `access="sealed"`, `spec_sha256=33c04af7...`, `document_sha256=5824aed6...`, `registry_sha256=cd94ff8c...`, `stage3b_freeze_sha256=80baa188...`, `stage3b_archive_sha256=26388a28...`, `dev_receipts_checked=5`, `primary_targets=72`; exact regeneration match on `lamah_ce_exposure_clearance_report.json`; exact agreement on `r15_gpu2_qualification_receipt.json` (`9ab0e3a8`, `60 passed`, `3780` synthetic G3 rows, `90720` queries, `0/25` 5-bin mixing on all 4 real DEV river trees).
- **`P0-01` (M2 / Temporal Invariance / Symmetric Comparator Omission)**:
  - All 5 weighted-forest synthetic scenarios passed the old gate (`Q1 = 0.992744..0.992788`, `rank = 1/26`), including `same_flow` (`downstream = 0.587625` vs `installed_physical_mean = 2.55e-15`), `synchronous`, `iid_common`, `wave`, and `permuted_wave` (`permutation_max_error_delta = 5.55e-17`, confirming effective temporal-order invariance of the instantaneous statistic).
  - Delayed common-forcing regression $U_t=F_t, H_t=F_{t-1}, D_t=F_{t-2}$ reproduced `base = 1.027150`, `up = 5.67e-16`, `reverse = 1.027316`, confirming observational equivalence of a 1-day lag test with a latent delayed common driver.
  - Direct test of `directed_mechanism_passed()` with `downstream = 0.98`, `symmetrized = 0.50`, and all other comparators `1.00` returned `True`, confirming the omitted `symmetrized` comparator bug.
- **`P1-03` (Revision Grammar Bypass)**: With `snapshot_utc = "2025-01-01T00:00:00Z"`, `2025-06-01T12:00:00Z` was rejected, while `20250601T120000Z` and `2025-W23-7T12:00:00Z` were accepted (`0.84950539776 m^3/s`) both single and paired.
- **`P1-08` (Post-Commit Lock-Cleanup Destruction)**: Simulated post-`os.replace` lock-unlink `OSError` reproduced `scores=1, failures=1, exception="ValueError", status="completed", digest_recorded=True, result_exists=False, pending_exists=False`.
- **`W-P1-10` (Nested USGS Shared-Value Conflict)**: Conflicting values `[10, 1000, 0] ft^3/s` -> `[0.28316846592, 28.316846592, 0.0] m^3/s` for identical `(USGS-0001, 2024-02-29, Approved, 2024-12-31)` across CONUS, HUC-05, and Mississippi all normalized cleanly while `reconcile_usgs_nested_gauge_dates` reported `unique_gauge_dates = 1`.

---

## 2. Neon Triage Disposition — Full Adoption of Binding Rulings

Every Tier-W finding is empirically verified and scientifically sound. **All 6 findings (`P0-01`, `P1-03`, `P1-08`, `W-P1-09`, `W-P1-10`, `W-P2-01`) and all 7 Round 16 release conditions are ADOPTED WITHOUT EXCEPTION:**

| ID | Severity | Ruling / Action Adopted for Round 16 |
| :--- | :--- | :--- |
| **`P0-01`** | **P0** | **ADOPT `OPTION_M2_PREDICTIVE_ONLY`**: Rename confirmatory endpoint to `directed_spatial_prior_predictive_advantage` (separate fields for topology retention, predictive advantage, and conjunction; record `causal_propagation = "not_identified"` for every outcome). Require `>= 1%` relative NRMSE win on one common service (and `<= 1%` deterioration on the other) on CONUS primary against **ALL SIX controls**: `reversed_directed`, **`symmetrized`** (mandatory!), 25-seed **`matched_rewired` (R1)**, `covariance_only`, `common_mode_only` (installed standardized mean), AND **`installed_physical_mean`** (broadcast observed installed physical mean with held-site training climatology fallback when no installed gauge observed; fail on undefined/zero-error control). Relabel joint ridge `contemporaneous_plus_lagged`; restrict descriptive 1-day-ahead comparison strictly to `<= t-1` on common reachable target-days with matched missingness/nuisance controls. |
| **`W-P1-09`** | **P1** | **ADOPT `OPTION_R1_PER_COMPONENT_DEGREE_80PCT`**: Replace 5-bin primary null with per-component degree- and weight-multiset-preserving rewiring (`40 * m_c` proposals within each multi-edge component `c` in stable component & edge order, seeds `20261231..20261255`, preserving vertex IDs, component membership & connectivity, unweighted degree, simple edges, and per-component weight multiset — all recomputed & asserted!). Compute turnover over **ALL original undirected edges** (immutable edges in denominator), require **`25/25 >= 80%`** in BOTH generation AND evaluation (update hard-coded `0.50 -> 0.80` in `phase2d_tier2_hydrology_harness.py`), archive adjacency digests, accepted/attempted counts, strength/length changes, invariants, between-seed overlaps, and Prüfer fixed-degree tree expected-retention benchmark (plus optional descriptive 2-bin sensitivity). Verify fresh-process determinism on ALL 4 real routed DEV geometries on `gpu2`. |
| **`P1-03`** | **P1** | **Single Version-Independent Revision Grammar**: Replace regex+`fromisoformat` split with one explicit Python-version-independent strict parser used for BOTH snapshot cutoff enforcement and revision ordering; reject unsupported/ambiguous forms (`20250601T120000Z`, `2025-W23-7T12:00:00Z`, bare 8-digit dates, duplicate JSON field names) and validate EVERY row (missing, singleton, discarded quality, tied) before quality selection. |
| **`P1-08`** | **P1** | **Durable Terminal Journal & Publication Safety**: Guard BOTH pending and lock cleanup in `Tier2ReleaseJournal._commit`; on any exception around `finish()` in `run_eval_stage`, replay durable journal first — if `completed` OR journal unreadable/ambiguous, NEVER unlink pending bytes and NEVER mark `failed`; verify intact `0o444` committed bytes and allow publication-only recovery (`publish_committed_evaluation`) without rescoring. |
| **`W-P1-10`** | **P1** | **Nested USGS Shared-Value Consistency**: Enforce exact pre-`score_start` equality of shared canonical values, availability (including valid-vs-absent disagreements), QC/clean masks, status, and selected revisions across overlapping CONUS, HUC-05, and Mississippi panels (or deterministic projections from one canonical USGS extraction), covering transitive aliases, preserved leading zeros, and alternate unit spellings. |
| **`W-P2-01` + G3/DEV Prep** | **P2 / Req.** | Bind final clean-commit Tier-L audit (`OPEN_P0_COUNT: 0` AND `OPEN_P1_COUNT: 0` mandatory!) and `gpu2` rerun to the exact revised SHA with explicit synthetic-vs-production labeling; add pre-discovery G3 full effective-budget action-vector equality check comparing Option B against `calibrated_lw` and `historical_d1_replay`; build & verify station-keyed **`7,780/7,780` CONUS HUC-2 crosswalk** strictly from authorized DEV provenance on `gpu2`; verify real DEV LamaH-CE `49843743...` -> redacted projection proof against Batch 005 commitments (or exclude via `excluded_unresolved_exposure`); benchmark representative synthetic end-to-end freeze runtime & RAM headroom on `gpu2` before setting freeze grant expiry. |

---

## 3. Negative-Result / Falsified Path Memory (Archived — Do Not Repeat)

- **`F-07` (Instantaneous / 1-Day-Lag Causal Propagation Claim)**: Instantaneous `lag=0` Chung directed prior is temporally order-invariant (`<= 8.33e-17` delta under joint day permutation); 1-day-ahead upstream regression is observationally equivalent to a latent delayed common forcing $U_t=F_t, H_t=F_{t-1}, D_t=F_{t-2}$. Confine confirmatory endpoint strictly to M2 (`directed_spatial_prior_predictive_advantage`, `causal_propagation = "not_identified"`).
- **`F-08` (5-Bin Tree-Reconnecting & Global-Proposal River Rewiring)**: 5-bin distance-constrained tree rewiring deterministically jams at `7.02%–20.69%` (`0/25 >= 50%`) on all 4 real DEV river trees (`t51175`), and global-proposal nonspatial rewiring starves CONUS's 226 multi-edge components (`40 * m_c^2 / m` -> `55.3%`, `0/25 >= 80%`). Permanently superseded by R1 per-component `40 * m_c` degree- & weight-multiset-preserving rewiring (`25/25 >= 80%`).

---

## 4. Round 16 Execution Gate & Hard Stop Boundary

Per `Round15_TierW_Ruling.md` §6 (`TIER2_HYDROLOGY_FREEZE_ACCESS: AUTHORIZED_AFTER_P0_P1_CLOSURE`, `TIER2_HYDROLOGY_EVAL_ACCESS: SEALED`), Round 16 (`batch_016_phase2d_tier2a_hydrology_closure_and_freeze`) will execute strictly in sequence:
1. Implement all 6 protocol closures strictly within the 10 Round 15 files (`0` diff bytes in ALL protected baselines, `access = "sealed"`), re-pin `TIER2_SPEC_SHA256` & `TIER2_DOCUMENT_SHA256`, retain inverted `Round15_Hydrology_Probes.py` regression tests, commit & push clean SHA.
2. Pass fresh read-only Tier-L Codex audit bound strictly to the exact pushed SHA with **BOTH `OPEN_P0_COUNT: 0` AND `OPEN_P1_COUNT: 0`**.
3. Run `gpu2` (`scheduleurm`, `Python 3.10.14`, `euid=1000`, `val_npz_opened=0`, ZERO Tier 2/3 access) qualification verifying: expanded pytest (`0 skipped`), synthetic rehearsal, R1 `25/25 >= 80%` + invariants + fresh-process reproducibility on all 4 real routed DEV geometries, `7,780/7,780` DEV CONUS HUC-2 crosswalk, real DEV LamaH-CE `49843743...` projection proof, and representative end-to-end synthetic freeze headroom.
4. Execute external DEV-only **Tier 2A Joint Freeze** on `gpu2` (`scheduleurm --no-auto-requeue`, external `freeze`-only grant with `eval: null`, `0o555`/`0o444` isolation, fresh journal, immutable Stage 3B archive `26388a28...`) -> **STOP IMMEDIATELY AT COMPLETED EXTERNAL JOINT FREEZE** and submit custody chain, prediction receipts, G3 action ledgers, and R1 topology receipts to Tier-L & Tier-W before ANY Tier 2 `2023–2024` / `2016–2017` outcome discovery!
