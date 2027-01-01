# Round 17 Tier-L Independent Read-Only Audit — Tier 2B Hydrology Evaluation (`phase2d_tier2_hydrology_v1`)

You are an **independent forensic auditor** operating in strict **READ-ONLY** mode (`gpt-6.3-astra @ ultra`). Reply strictly in **English**. Do NOT modify any repository or custody file.

## Audit Scope & Immutable Pin
- Repository: `d:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility`
- Pinned scientific & execution commit: `5d82fe94de7c81acf116ad42f5f8cefedb46af5f` (last pushed commit `e91199f58bed4ce3fd3fd65d53b86f1f2b4b9cdf`)
- Binding Tier-W authorization ruling: `workflow/03_diagnosis/batch_016_phase2d_tier2a_hydrology_closure_and_freeze/web_attachments/Round16_TierW_Ruling.md` (expected SHA-256 `9fc72c10ed10c52aebf3142d4c85aa7a92ec417678c35c143ae38c6310067cbc`, `authorization_issued_at = 2027-01-01T00:51:01+00:00`)
- Batch 017 receipts directory: `workflow/03_diagnosis/batch_017_phase2d_tier2b_hydrology_eval/results/`
  - `pre_acquisition_external_rehash_receipt.json` (`t51243`, Mode 1+2+3 `Round16_Tier2A_Checks.py` on `gpu2` BEFORE first Tier 2B access)
  - `stage1_custodian/eval_inputs_manifest.json`
  - `stage1_custodian/custodian_acquisition_receipt.json`
  - `stage1_custodian/acquisition_ledger_summary.json`
  - `stage1_custodian/lamah_selected_member_sha256.json`
  - `stage2_grant/authority_eval.json`
  - `stage2_grant/tier2b_eval_grant.json`
  - `stage2_grant/pre_score_attestation.json`
  - `stage2_grant/eval_grant_issuance_receipt.json`
  - `stage2_eval/release_journal.json`
  - `stage2_eval/tier2b_evaluation_summary.json`
  - `stage2_eval/post_eval_custody_receipt.json`
- Full lossless `evaluation.json` (16,159,947 bytes, expected SHA-256 `119815e4eaa34b5c6afd6269b632769f8e035f109c4f8d56e6fab2b047660834`) staged read-only at:
  `C:\Users\Liang\.gemini\antigravity\brain\b53fa49a-8a39-4450-abf5-df491610ae17\scratch\tier2b_eval\evaluation.json`

## Required Forensic Checks (Verify Programmatically)
1. **Immutable Code & Sealed Config Integrity**:
   - Confirm `git diff 5d82fe94de7c81acf116ad42f5f8cefedb46af5f -- sensingcompress scripts configs docs tests` is empty (0 bytes) and historical `batch_001`–`batch_016` are untouched.
   - Confirm `configs/phase2d_tier2_hydrology_spec.json` still has `"access": "sealed"` and `scripts/v2/verify_phase2d_tier2_hydrology.py check-spec` + `check-registry-bindings` pass.
2. **Pre-Acquisition Gate & Stage 1 Custodian Provenance**:
   - Verify `pre_acquisition_external_rehash_receipt.json` records `t51243` `PASS` (`manifest_and_archives_rehashed=true`, `freeze_input_bytes_rehashed=true`, `source_files_checked=14`) strictly before `first_custodian_eval_access_at = 2027-01-01T08:08:42.393984+00:00`.
   - Verify exact canonical byte SHA-256 of `eval_inputs_manifest.json` (`dae7809a...`) and `custodian_acquisition_receipt.json` (`a9cc45f9...`), `synthetic == false`, `broad_inventory_discovery_performed == false`, `replacement_stations_added == 0`, `transfer_failure_count == 0`, `genuine_absence_fraction <= 0.20` on all 5 panels, and `assert_no_degimpact_anywhere` passes on both files.
   - Verify `acquisition_ledger_summary.json`:
     - LamaH-CE: `874/874` allowlisted members, `out_of_window_payloads_decoded == 0`, `neg_-999 == 1040 == blank_flag_on_invalid_flow_counts["qcol"]` (0 blank QC flags on valid flows), `selected_member_sha256_manifest_sha256` matches `lamah_selected_member_sha256.json`.
     - Hub'Eau: `2,273` frozen gauges, `1,477,622` rows, `date_prod` preserved as `revision` (`max_dated_revision <= hubeau snapshot_utc`), original `libelle_qualification` (`Bonne`, `Douteuse`, `Non qualifiée`, `None`) preserved, `genuine_absence = 196/2273 = 8.623%`.
     - USGS: single logical canonical union extraction across `7,780` physical gauges (`173/173` CSV batches, `0` fallbacks, `5,540,334` rows, `last_modified` preserved on all `5,540,334` rows after strict RFC 3339 space-to-`T` normalization matching USGS `f=json`, `max_dated_revision <= usgs snapshot_utc`), `usgs_nested_consistency.consistency_verified == true` (`2,508` shared gauges, `5,528,420` unique gauge-days).
3. **Stage 2 Grant, Journal Chain & Exact 10-Point UTC Chronology**:
   - Independently replay `stage2_eval/release_journal.json` through `sensingcompress.v2.phase2d_tier2_hydrology_custody.Tier2ReleaseJournal` AND verify canonical SHA-256 of `authority_eval.json` (`022c72cf...`), `tier2b_eval_grant.json` (`0c738ea1...`), and `pre_score_attestation.json` (`a729e51a...`).
   - Confirm exact 5-event journal chain (`ready`, `completed`, `ready`, `score_start`, `completed`), unbroken predecessor hashes (`68ee1592...` -> `49ca8b50...` -> `a91ad93a...` -> `36fdaef3...`), `0` retries/recoveries, and strict 10-point UTC chronology:
     `freeze_committed_at <= authorization_issued_at < first_custodian_eval_access_at <= acquisition_completed_at <= grant.issued_at <= attestation.attested_at < scorer.first_outcome_access_at <= score_start <= ended_at <= grant.expires_at`.
4. **Full Lossless `evaluation.json` Reconciliation**:
   - Rehash `scratch/tier2b_eval/evaluation.json` (verify exact SHA-256 `119815e4eaa34b5c6afd6269b632769f8e035f109c4f8d56e6fab2b047660834` matches `release_journal.json` event #4 `evaluation_sha256`).
   - Verify `tier2b_evaluation_summary.json` and `post_eval_custody_receipt.json` agree identically with `evaluation.json` on EVERY primary, nested, conditional, and paired-QC verdict and metric:
     - **Level-1**: equal-parent `passed=False`, `adequate=True`, `replicated_both_parents=False` (`path_a` JLL `2.1174` vs `null_const_frac` `1.4594` [`+0.6580`] and `null_size_only` `2.9787` [`-0.8613`], Brier `0.3374` vs `0.3723`/`0.6741`); CONUS L2 `passed=True` (`18/18` HUC-2 deletions, JLL `1.1327` vs `1.3904`/`3.3308`), Mississippi `passed=True`, HUC-05 `passed=True`, LamaH-CE `passed=True` (`23/24` deletions), Hub'Eau L1 `passed=False` (`24/36` scored, `rot1` inadequate, JLL `3.1020`, ELL `2.8245`).
     - **M2 Directed Mechanism**: CONUS primary `passed=False` (`topo=False` [`sym_Q1_nt=0.1040`, `R1_mean=0.1611`, `p=0.6538`], `pred=False` — `downstream_directed` beats all 6 comparators on physical NRMSE `0.2744` by `2.11%–90.09%`, `993–1000/1000` bootstraps, but `equal_site_standardized` explodes to `305–399` and worsens `-26.58%` vs `common_mode_only` and `-1.53%` vs `reversed_directed`); all 3 basin panels (`Mississippi`, `HUC-05`, `LamaH-CE`) pass `topology_retention_passed=True` (`p=1/26=0.0385`, plus `HUC-05` 2-bin `p=0.0385`) while failing `predictive_advantage_passed=False`; Hub'Eau `unavailable_no_routing`; `causal_propagation="not_identified"`.
     - **G3 Decision Sufficiency**: joint `passed=False`, `status="infeasible_comparator"`, `success_gains={'calibrated_lw': None, 'historical_d1_replay': None}`; verify CONUS rot0 (`option_b ff=51.79%`), Hub'Eau rot0 (`option_b == calibrated_lw` identical `ff=57.14%, fa=51.12%`), Mississippi rot0 (`ff=54.48%`), HUC-05 rot0 (`ff=29.90%`), LamaH rot0 (`ff=5.28%`, rot1 feasible `ff=2.73%`).
     - **Paired Clean-QC Sensitivity**: verify all 5 panels (`bonne_clean_mask`, `approved_clean_mask`, `qc_strict`) reconcile identically.
5. **Stopping Rule & Tier 3 Traffic Seal**:
   - Confirm zero Tier 3 Traffic (`WebTRIS >= 2024-04-01`, `PeMS >= 2026-05-11`) access or modification, and confirm readiness for Tier-W verification and direct handoff to `paper-writing-relay` regardless of negative outcome sign.

## Output Format
Produce a concise, forensic Markdown audit report ending with exact summary block:
```text
TIER1_EVAL_VERDICT: PASS_ZERO_P0_ZERO_P1 | FAIL
OPEN_P0_COUNT: <int>
OPEN_P1_COUNT: <int>
OPEN_P2_COUNT: <int>
```
List any P0/P1/P2 findings explicitly with file/field references, or state `NONE`.
