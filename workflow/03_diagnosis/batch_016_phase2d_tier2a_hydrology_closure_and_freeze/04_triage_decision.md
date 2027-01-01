# Round 16 Triage Decision — Phase 2D Tier 2A Hydrology Joint Freeze Accepted & Tier 2B Evaluation Release Authorized

- **Round**: 16 (`batch_016_phase2d_tier2a_hydrology_closure_and_freeze`)
- **Pinned Scientific & Execution Commit (IMMUTABLE Through Tier 2B)**: `5d82fe94de7c81acf116ad42f5f8cefedb46af5f` (tree `fb98738e37b98941a7dddc12c5b03bfe2d7236ac`)
- **Evidence Archive Commit Audited by Tier-W**: `db5c3e6012959e506da8a470f439e5fd26b4d7b3`
- **Tier-L Independent Audits**:
  - Protocol Closure (`02_codex_audit_final_5d82fe94.md`): `PASS_ZERO_P0_ZERO_P1` (`OPEN_P0_COUNT: 0`, `OPEN_P1_COUNT: 0`, `OPEN_P2_COUNT: 0`)
  - Completed Joint Freeze (`02_codex_audit_tier2a_freeze.md`): `PASS_ZERO_P0_ZERO_P1` (`OPEN_P0_COUNT: 0`, `OPEN_P1_COUNT: 0`, cosmetic `P2-01` resolved via read-only sidecar `panel_level1_freeze_sha256.json`)
- **Tier-W Binding Ruling (`03_web_diagnosis.md` + `web_attachments/Round16_TierW_Ruling.md` + `web_attachments/Round16_Tier2A_Checks.py`)**:
  - `VERDICT: milestone_passed`
  - `P0_COUNT: 0`, `P1_COUNT: 0`, `P2_COUNT: 0`
  - `TIER2A_JOINT_FREEZE_VERIFIED: YES`
  - `TIER2B_EVAL_RELEASE_AUTHORIZATION: AUTHORIZED`
  - `LAMAH_CE_INCLUDED_IN_TIER2B: YES`
  - `TIER3_TRAFFIC_STATUS: DEFERRED_AND_SEALED`
  - Independent local reproduction of `Round16_Tier2A_Checks.py` on `round16_tier2a_hydrology_freeze_receipts.zip`: **`{"checks": "PASS"}` (`EXIT = 0`)**.

---

## 1. Binding Custodian Authorization Commitments (Preserve Byte-for-Byte)

| Custody Field | Exact Immutable Value |
| :--- | :--- |
| `authorization_issued_at` | `2027-01-01T00:51:01+00:00` |
| `tier2_freeze_authorization_review_sha256` | `9fc72c10ed10c52aebf3142d4c85aa7a92ec417678c35c143ae38c6310067cbc` (exact UTF-8 byte SHA-256 of `Round16_TierW_Ruling.md`) |
| `code_ref` | `5d82fe94de7c81acf116ad42f5f8cefedb46af5f` |
| `environment` | `python=3.10.14,numpy=2.1.3,scipy=1.13.1,networkx=3.4.2` |
| `freeze_attempt_id` | `tier2a_freeze_attempt_001` |
| `freeze_committed_at` | `2026-12-31T15:58:27.587657+00:00` |
| `freeze_manifest_sha256` | `2cb47b7c98051a9bdd7f160056577d943576eb98c844f2032f9c0508397a2521` |
| `freeze_receipt_sha256` | `531da2d384f94838d5ccdb7ad462a839d6931b00e02b435002a6bbeca02e422b` |
| `freeze_journal_sha256` & `expected_prior_journal_sha256` / `--prior-journal-sha256` | `68ee15925d0c45cc8a8bd848d7a6f45b05eb2963a144a08898911bbb06efb60c` |

---

## 2. Accepted Corrections & Dispositions (Zero Code / Freeze Changes)

1. **Descriptive Prüfer Discrepancy Precision Correction**: Adopted Tier-W's exact numerical correction that the largest absolute Prüfer discrepancy across the four routed panels is `0.000631195758864` (`lamah_ce_L0_q`), slightly exceeding the literal `6.3e-4` shorthand in `01_handoff.md`. Purely descriptive; zero impact on R1 qualification (`100/100 >= 80%`) or freeze artifacts.
2. **Pre-Discovery G3 Structural Negative Preserved Without Retuning**: Confirmed and accepted — on primary parent `hubeau_L1_q` `rot0`, `option_b_regime_envelope` and `calibrated_lw` produce identical effective budgets on all 36 queries (`7` escalated declarations, `29` abstentions), rendering the conjunctive primary G3 `>= +0.02` success-coverage gain over `calibrated_lw` structurally unattainable prior to discovery. Zero retuning, rotation swaps, or threshold relaxations; score the complete registered design once.
3. **Round 14 Stopping Rule Reaffirmed**: After a valid, custodian-verified Tier 2 Hydrology evaluation readout (regardless of sign), transition directly to **`paper-writing-relay`**. Tier 3 Traffic (`WebTRIS >= 2024-04-01`, `PeMS >= 2026-05-11`) remains deferred and sealed; zero post-hoc rescue escalation is authorized.

---

## 3. Round 17 Execution Plan (`batch_017_phase2d_tier2b_hydrology_eval`)

Execute the authorized single-shot two-stage Tier 2B Hydrology evaluation strictly on remote Linux infrastructure (`gpu2` via `scheduleurm`), maintaining **0 diff bytes** in `sensingcompress/`, `scripts/`, `configs/`, `docs/`, and `tests/` vs `5d82fe94de7c81acf116ad42f5f8cefedb46af5f`:

1. **Pre-Acquisition External Verification (`gpu2`, BEFORE `first_custodian_eval_access_at`)**:
   - Run `Round16_Tier2A_Checks.py` Mode 2+3 on `gpu2` (`--source .../r16_tier2_git --freeze-dir .../out_freeze --freeze-inputs .../custody/freeze_inputs_manifest.json`) to independently rehash the external 33.8 MB `freeze_manifest.json`, `freeze_inputs_manifest.json`, all 5 binary `.npz` archives (`1,522,877,367` bytes), all 5 Level-1 payloads, and all 14 pinned source files before the first provider request.
   - Preserve `Round16_TierW_Ruling.md` (`9fc72c10...`) read-only (`0444`) in external custody on `gpu2`.
2. **Stage 1 — Separate Online Custodian Acquisition (Remote, Strictly After `2027-01-01T00:51:01+00:00`)**:
   - Record exact `first_custodian_eval_access_at` strictly after `authorization_issued_at` (`2027-01-01T00:51:01+00:00`) and strictly before the earliest provider request or archive open.
   - **USGS (`2023–2024`, 7,780 canonical gauges)**: Query daily `00060/00003` once across the exact 7,780-gauge union (`broad_inventory_discovery_performed: false`, `replacement_stations_added: 0`), preserving original units, leading zeros, revision labels, `status` (`Approved`/`Provisional`), and `qualifiers`, then project deterministically onto `usgs_conus_L2_q` (7,780), `usgs_mississippi_L1_q` (2,508), and `usgs_huc05_L0_q` (617) and verify `project_canonical_usgs_panels` / `verify_usgs_nested_consistency` equivalence.
   - **Hub'Eau (`2023–2024`, 2,273 frozen gauges)**: Query `QmnJ` in `L/s` with original `qualification_obs_elab` (`Bonne` clean sensitivity + operational valid returns), preserving zeros.
   - **LamaH-CE (`2016–2017`, 874 allowlisted gauges)**: Extract strictly `D_gauges/2_timeseries/daily/ID_<id>.csv` for the exact 874 frozen gauges from Zenodo `5153305`, filtering by calendar prefix before decoding payloads (`2015` remains strictly closed), retaining `qobs`, `qceq`, `qcol` in `m^3/s`, zero `degimpact` access.
   - Record one explicit UTC `snapshot_utc` per provider (`usgs`, `hubeau`, `lamah`, each `<= acquisition_completed_at`), complete request/response digests, `transfer_failure_count == 0`, and `genuine_absence_fraction <= 0.20` per panel; stage strictly `0555`/`0444` `<panel_id>/observations.jsonl` (`stage_eval/`), write canonical `0444` `eval_inputs_manifest.json`, `custodian_acquisition_receipt.json` (`synthetic: false`), updated `authority_eval.json`, time-bounded `tier2b_eval_grant.json` (`96`-hour grant window per Tier-W recommendation, issued immediately before job launch with `expected_prior_journal_sha256 = 68ee1592...`), and `pre_score_attestation.json`.
3. **Stage 2 — Offline Single-Shot Scorer on `gpu2` (`scheduleurm --no-auto-requeue --protect-from-auto-eviction`, 64 GiB RAM)**:
   - Execute `scripts/v2/run_phase2d_tier2_hydrology_runner.py --role eval` at pinned `5d82fe94`, verifying the complete UTC chronology (`freeze_committed_at <= authorization_issued_at < first_custodian_eval_access_at <= acquisition_completed_at <= grant.issued_at <= attestation.attested_at < first_outcome_access_at <= score_start <= ended_at <= grant.expires_at`), producing immutable `0444` `evaluation.json` and 5-event `release_journal.json`.
   - Pull compact receipts + evaluation summary, run independent read-only Tier-L Codex audit, submit to Tier-W `6.3 Astra Pro` (max) for final Tier 2B sign-off, and upon acceptance transition directly to **`paper-writing-relay`**.
