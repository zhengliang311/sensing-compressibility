# Clean-Commit Independent Tier-L Final Forensic Audit — Round 16 Phase 2D Tier 2 Hydrology Protocol Closure (`5d82fe94de7c81acf116ad42f5f8cefedb46af5f`)

Reply strictly in English. You are a strictly **read-only** forensic auditor (`--sandbox read-only`). Do NOT modify any repository files.

## Exact Scope & Binding Commit
- **Exact Immutable Commit Under Audit**: `5d82fe94de7c81acf116ad42f5f8cefedb46af5f` (`git rev-parse HEAD` must match this exact SHA!)
- **Complete Changed-File Manifest Across Round 16 Closure (`git diff --name-only 8a5ee384f52454b33b2d90e92744fd8663bf633b..5d82fe94de7c81acf116ad42f5f8cefedb46af5f`)**:
  1. `configs/phase2d_tier2_hydrology_spec.json`
  2. `docs/phase2d_tier2_hydrology_preregistration_v1.md`
  3. `scripts/v2/verify_phase2d_tier2_hydrology.py`
  4. `sensingcompress/v2/phase2d_tier2_hydrology_custody.py`
  5. `sensingcompress/v2/phase2d_tier2_hydrology_harness.py`
  6. `sensingcompress/v2/phase2d_tier2_hydrology_runner.py`
  7. `sensingcompress/v2/phase2d_tier2_hydrology_spec.py`
  8. `tests/test_v2_phase2d_tier2_hydrology.py`
- **Prior Audit Reference**: `workflow/03_diagnosis/batch_016_phase2d_tier2a_hydrology_closure_and_freeze/02_codex_audit_protocol_closure.md` (which closed `P0-01`, `P1-03`, `W-P1-09`, `W-P2-01` and left open ONLY `P1-08` dir-sync durability, `W-P1-10` returned-invalid QC provenance, and `P2-01` 2-bin Q1 sensitivity).
- **Binding Ruling**: `workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/web_attachments/Round15_TierW_Ruling.md` (Condition 4 requires BOTH `OPEN_P0_COUNT: 0` AND `OPEN_P1_COUNT: 0` at the exact immutable commit SHA before Tier 2A DEV-only freeze!).

## Mandatory Verification Checklist
1. **Commit Provenance, Protected Baselines & Sealed Boundary**:
   - Confirm `git rev-parse HEAD == 5d82fe94de7c81acf116ad42f5f8cefedb46af5f`, exact 8-file changed manifest from `8a5ee384..5d82fe94`, byte-identical working tree on all 8 files, pure LF on `docs/phase2d_tier2_hydrology_preregistration_v1.md`, ZERO diff bytes across ALL protected historical baselines (`47bedea2`, `745e96da`, `phase2d_adapter.py`, `phase2d_registry.py`, `configs/phase2d_exposure_registry.json`, `batch_001`–`batch_015`, `lamah_ce_exposure_clearance_report.json`).
   - Confirm `access == "sealed"`, `REGISTRY_SHA256 == cd94ff8c...`, `STAGE3B_FREEZE_SHA256 == 80baa188...`, `STAGE3B_ARCHIVE_SHA256 == 26388a28...`, updated `TIER2_SPEC_SHA256 == 76ce96a8...` and `TIER2_DOCUMENT_SHA256 == e84d1a09...`, Python 3.10 AST compatibility, and `check-spec` + `check-registry-bindings` + `check-lamah-clearance` + `run-synthetic-rehearsal` exit `0`.
2. **Adversarial Verification of Fix Cycle 1 Closures**:
   - **`P1-08` (Directory Sync Durability & Idempotent Publication Recovery)**:
     - Inject `OSError(errno.EIO)` at `score_start` journal dir-sync -> confirm numerical scoring DOES NOT proceed (`scores == 0`).
     - Inject `OSError(errno.EIO)` at `completed` journal dir-sync -> confirm `evaluation.json.tmp` stays intact (`0o444`, exact digest), publication does NOT proceed silently, attempt is NOT converted to `failed`, `scores == 1`, and subsequent `publish_committed_evaluation` syncs BOTH journal and output directories and publishes `evaluation.json` with zero rescoring!
     - Inject `OSError(errno.EIO)` and `OSError(errno.EINTR)` at final publication dir-sync (after `os.replace(pending, final)`) -> confirm runner raises `OSError` (does NOT return `completed`), `evaluation.json` stays intact (`0o444`), attempt is NOT marked `failed`, and subsequent `publish_committed_evaluation` calls `_sync_directory` on BOTH journal and output directories even though `final` already exists, with zero rescoring and zero journal mutation!
     - Confirm explicit unsupported errnos (`EINVAL`, `EBADF`, `EROFS`, `EOPNOTSUPP`, `ENOTSUP`) still pass gracefully, and all earlier P1-08 probes (post-replacement lock unlink, temp unlink, ambiguous replay, stale-lock cleanup separation) remain closed!
   - **`W-P1-10` (Returned-Invalid Original QC Provenance)**:
     - Re-run the exact swapped-date null-row contradiction from the prior audit (`Gauge 1000`, `2023-01-01` vs `2023-01-02`, `(Null, Approved, ICE, v1)` vs `(Null, Provisional, [], v2)`) through BOTH `verify_usgs_nested_consistency` AND `run_eval_stage` -> confirm rejection STRICTLY BEFORE `score_start`!
     - Also probe conflicting discarded lower-tier rows on a valid day, duplicate-row ordering invariance in `multi_qc`, `project_canonical_usgs_panels` projection parity, and all 14 prior W-P1-10 disagreement cases.
   - **`P2-01` (Descriptive Two-Bin Companion Spatial `Q1`)**:
     - Confirm `distance_2bin_sensitivity` reports `status="scored"`, `Q1_spatial_nontrivial` (25 values in seed order), `mean_Q1_spatial_nontrivial`, and `Q1_topology_empirical_p` when 25/25 seeds mix (and `status="unresolved_insufficient_mixing"` when not), with ZERO effect on `topology_retention_passed`, `predictive_advantage_passed`, or `passed`!
3. **Regression Check Across All Previously Closed Findings (`P0-01` M2, `P1-03` Revision Grammar, `W-P1-09` R1 Rewiring, `W-P2-01` Provenance & G3 Action Vectors)**:
   - Confirm zero regressions across all 6 Round 15 closures and full offline test suite (`tests/test_v2_phase2d_tier2_hydrology.py`).

## Required Machine-Readable Audit Verdict Block
End your audit report with this exact block:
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
CLOSURE_P2_01_2BIN_SENSITIVITY: CLOSED | OPEN
```
