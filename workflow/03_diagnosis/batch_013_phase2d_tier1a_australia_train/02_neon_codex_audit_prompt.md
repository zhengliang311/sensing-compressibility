# Independent Tier-L Forensic Audit Prompt — Round 13 (`batch_013_phase2d_tier1a_australia_train`)

You are an independent **read-only** forensic auditor (`--sandbox read-only`, fresh clean session). Reply strictly in **English**. Do NOT modify any repository file, do NOT download external data, do NOT submit remote jobs, and do NOT open any real `val.npz` or 2022–2024 Australia files.

## Audit Scope & Ground-Truth Commits
- **Repository Root**: `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility`
- **Audited Code Revision (executed on `gpu2` `t50273`)**: `47bedea2c0919fc038a555c153782bf8a5ce7a74`
- **Current Archived Receipts Revision (`HEAD`)**: `2afae7c6288216a482254fbf70416f40fd24223c`
- **Round 12 Accepted Baseline**: `9bae40ec` (implementation `22cea1e6`)
- **Stage 3B Immutable Freeze Baseline**: `745e96da` (`STAGE3B_FREEZE_SHA256 = 80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde`)
- **Phase 2D Adapter Baseline**: `80c9343b` (`sensingcompress/v2/phase2d_adapter.py`)

## Required Forensic Checks (Verify Directly From Repo & Receipts — Do NOT Trust Claims Without Checking)

### 1. Protected-Scope Immutability & Whitelist Enforcement
1. Verify **`0` tracked diff bytes** between `HEAD` (`2afae7c6`) and each immutable baseline:
   - All `16/16` frozen Stage 3B files vs `745e96da`.
   - `sensingcompress/v2/phase2d_adapter.py` vs `80c9343b`.
   - `configs/phase2d_exposure_registry.json`, `sensingcompress/v2/phase2d_registry.py`, and `scripts/v2/run_phase2d_e1_runner.py` vs `9bae40ec`.
   - All tracked files in `workflow/03_diagnosis/batch_001_*` through `batch_012_*` vs `9bae40ec`.
2. Verify `git diff 47bedea2..2afae7c6` touches ONLY archived files under `workflow/03_diagnosis/batch_013_phase2d_tier1a_australia_train/results/` (`0` code/config/doc/test diff bytes between the audited `gpu2` execution commit `47bedea2` and `HEAD`).
3. Verify `git diff 9bae40ec..47bedea2 -- sensingcompress scripts configs docs tests` touches STRICTLY the 7 whitelisted files:
   - `configs/phase2d_e1_australia_spec.json`
   - `docs/phase2d_e1_australia_preregistration_v1.md`
   - `scripts/v2/verify_phase2d_preregistration.py`
   - `sensingcompress/v2/phase2d_e1_harness.py`
   - `sensingcompress/v2/phase2d_runner.py`
   - `tests/test_v2_phase2d_protocol.py`
   - `tests/test_v2_phase2d_runner_rehearsal.py`

### 2. Pre-Freeze Upstream Format Amendment `v1.1` (Strictly Syntactic, Zero Scientific Drift)
Inspect the full `git diff 9bae40ec..47bedea2` across those 7 files and run adversarial checks in Python (`PYTHONPATH` including `$env:LOCALAPPDATA\uv\cache\archive-v0\OVlU93V6ZkTsArPlaZbbF`, `PYTHONDONTWRITEBYTECODE=1`, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MKL_NUM_THREADS=1`):
1. Confirm `SPEC["access"] == "sealed"` remains permanently immutable and `check-registry` + `check-e1-spec` exit `0` matching:
   - `REGISTRY_SHA256 = cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977`
   - `SPEC_SHA256 = d70706bf8bf5b88d505e8725708c2e4485f476656864f5d3e7cdd2de732bbec3`
   - `DOCUMENT_SHA256 = 6a5bf9ab2c31fdab6c7c2d010c9d6ee485e811e62402d6354781d1ad52be1342`
   - `ghcnh-version-updates.pdf` SHA-256 pinned in both spec & doc.
2. Confirm ZERO scientific rule changes: geography polygons, eligibility cutoffs (`>=80%` overall, `>=70%` per year, `>=300` sites), QC codes (`passed` vs `rejected`), calm-wind `C` rule, prohibited report types (`FM13/FM14/FM18/BOGUS`), Level-1/Level-2 scoring, and G1–G4 formulas are unchanged.
3. Adversarially test all 5 `v1.1` syntactic/hardening changes:
   - `_parse_ghcnh_date`: accepts exact 19-char `YYYY-MM-DDTHH:MM:SS`, `Z`, `+00:00`; rejects non-UTC offsets (`+10:00`, `-05:00`), fractional/malformed naive strings, and timezone-naive typed Arrow timestamps in Parquet.
   - `Source_Code == "401"` blank `Report_Type`: maps to `OTHER` (`other_documented_land`, strictly subordinate to `SYNOP > METAR > SPECI`) ONLY when that variable's own `Source_Code == "401"`; rejects blank `Report_Type` on any non-`401` nonmissing observation; still disqualifies any row containing `FM13/FM14/FM18/BOGUS`.
   - Hyphenated 11-char FIPS `AS` station IDs (`AS[A-Za-z0-9-]{9}`): accepted cleanly across harness & runner; wrong length, non-`AS`, or invalid characters rejected.
   - **`R13-P2-01` (Arrow binary_view / dictionary-binary guard)**: verify both `pa.binary_view()` and `pa.DictionaryArray(..., binary)` / `pa.DictionaryArray(..., binary_view)` are rejected BEFORE dict conversion.
   - **Per-file non-writable (`0o444`) strict POSIX check**: inspect `_verify_train_physical_isolation` to confirm strict POSIX rejects writable files even inside a `0o555` directory and sets `train_files_readonly_verified`.
4. Run the full local fast pytest suite (`tests/test_v2_phase2d_registry.py`, `tests/test_v2_phase2d_protocol.py`, `tests/test_v2_phase2d_runner_rehearsal.py`, `tests/test_v2_stage3c_single_shot.py` with `-k "not test_299_terminal_stop and not test_offline_single_shot_rehearsal"`) and report exact pass count.

### 3. Tier 1A/1B External Freeze Custody & Receipt Reconciliation (`t50273` on `gpu2`)
Inspect ALL archived receipts in `workflow/03_diagnosis/batch_013_phase2d_tier1a_australia_train/results/`:
1. Recompute canonical SHA-256 directly from archived bytes/JSON for:
   - `custodian/authority.json` (verify `authorized_grants.eval is None`, SHA == `0cc8ba8a5691656a27ae362a11ad3dd3d27bf41cc7153cf07a794d4591c561be`)
   - `custodian/tier1a_train_grant.json` (verify `allowed_role == "train"`, `stage == "tier1a_train_only"`, `code_ref == "47bedea2c0919fc038a555c153782bf8a5ce7a74"`, `source_years == [2018, 2019, 2020, 2021]`, `prohibited_years == [2022, 2023, 2024]`, `require_strict_posix_isolation is True`, SHA == `3a00b405958ae7e7f1ec9a2163266a8b2e41f403efefad9b4d5549f2303acf0e`)
   - `tier1a_train_out/freeze_receipt.json` (verify SHA == `97b5a2f6b2469253824c57bb39d0c9b157999b15bfbe40749057dfcd8741fc24`, `stage3b_sha256 == 80baa188...`, `level1_sha256 == 5efa315b...`, `forecast_sha256 == 2ec312fa...`)
   - `tier1a_train_out/physical_isolation_receipt.json` (verify SHA == `3fb24f742e8960a6ddaa543503802f89fe44396bc3b1e0f629b26f2c02cc2970`, `euid == 1000`, `can_read_outcomes is False`, `train_dir_readonly_verified is True`, `train_files_readonly_verified is True`, `os_permission_denied_verified is True`, `errno == 13`, `eval_2022_2024_sealed_absent` absent)
   - `release_journal.json` (verify hash chain integrity via `CrossHostReleaseJournal` / canonical SHA-256, exact 2 transitions `ready -> completed`, `journal_sha256 == 0d3701e3cbfc2e9050f8312d77be69abb2b02a97a2b60725792e4a86f51d60f5`, and exact binding of `inputs_ref`, `grant_evidence`, `physical_isolation_receipt_sha256`, `forecast_sha256`, `freeze_receipt_sha256`).
2. Reconcile `v11_verify_receipts/` (`check_registry_receipt.json`, `check_e1_spec_receipt.json`, `stage3b_primary_adapter_parity_receipt_r13_v11.json`, `linux_py310_v11_fast_pytest.txt`), `tier1a_2018_2021_census_summary.json`, `tier1a_2018_2021_deep_compat_audit.json`, `tier1a_401_phase_unit_parity.json`, `tier1a_production_train_summary.json`, `tier1a_freeze_diagnostics_compact.json`, `sched_t50273_stdout.txt`, and `t50273_scheduleurm_summary.json`.
   - Specifically evaluate the disclosed `t50278` overwrite-guard collision (`_reset_dir` ran before `OUT_DIR.exists()` check, then halted without touching `tier1a_train_out/` or `release_journal.json`, followed by byte-verified deterministic restoration of `custodian/` & `manifests/` matching all archived SHA-256 digests): verify whether any scientific/custody integrity gap remains or whether byte-for-byte hash verification closes it completely.
   - Verify whether `CrossHostReleaseJournal.completed_train_sha256("tier1a_australia_train_001")` returns `0d3701e3cbfc2e9050f8312d77be69abb2b02a97a2b60725792e4a86f51d60f5` cleanly for future Tier 1C binding, AND verify that under archived `custodian/authority.json` (`eval: null`), production `--role eval` is still rejected BEFORE journal/input access!
3. Check the local workspace and Git history for ANY `2022–2024` Australian data, inventory, or locked Phase 2D evaluation outcomes (`0` expected).

## Required Output Format
Write a concise, evidence-grounded forensic report with exact verified numbers/hashes, explicit verification boundaries (noting what ran locally vs what was verified via remote `gpu2` receipts), and end with this exact machine-readable block:

```text
AUDIT_VERDICT: PASS_NO_P0 | FAIL_P0_FOUND
OPEN_P0_COUNT: <int>
OPEN_P1_COUNT: <int>
OPEN_P2_COUNT: <int>
V11_SYNTACTIC_AMENDMENT: ACCEPTED | REJECTED
R13_P2_01: CLOSED | OPEN
TIER1A_CUSTODY_CHAIN: VERIFIED | BROKEN
PHASE2D_TIER1C_EVAL_ACCESS: SEALED
```
