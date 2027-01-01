# Round 17 Tier-W Adjudication & Final Hydrology Release Handoff (`batch_017_phase2d_tier2b_hydrology_eval`)

- **Repository**: `https://github.com/zhengliang311/sensing-compressibility.git` (branch `main`)
- **Pinned Immutable Scientific & Execution Commit**: `5d82fe94de7c81acf116ad42f5f8cefedb46af5f` (**0 diff bytes** in code, configs, docs, tests, and `batch_001`–`batch_016`)
- **Evidence Commit**: *(filled on push — exact commit recorded in Web Relay prompt)*
- **Prior Binding Authorization**: `Round16_TierW_Ruling.md` (SHA-256 `9fc72c10ed10c52aebf3142d4c85aa7a92ec417678c35c143ae38c6310067cbc`, `authorization_issued_at = 2027-01-01T00:51:01+00:00`)

---

## 1. Executive Summary & Explicit Requests for Tier-W Binding Ruling

We completed the single-shot offline Tier 2B Hydrology evaluation (`t51247` on `gpu2`, `rc=0`, `2,666.46s`, peak RAM `4,162 MB`, `0` retries/recoveries) across all five frozen panels (`usgs_conus_L2_q`, `hubeau_L1_q`, `usgs_mississippi_L1_q`, `usgs_huc05_L0_q`, `lamah_ce_L0_q`), committing the read-only `0444` full evaluation (`evaluation.json`, `16,159,947` bytes, SHA-256 `119815e4eaa34b5c6afd6269b632769f8e035f109c4f8d56e6fab2b047660834`) and 5-event `release_journal.json` (head `36fdaef3e014986764d3dba5ce39b56662efb89fa102bb7d15b76dcbdc188dd3`).

All three joint primary confirmatory endpoints returned **strictly negative verdicts (`level1=False`, `directed_mechanism=False`, `g3=False`)** — preserved verbatim with zero retuning, zero rescoring, and zero Tier 3 Traffic access.

An independent fresh read-only **Tier-L Codex (`gpt-6.3-astra @ ultra`) audit** (`02_codex_audit_tier2b_eval.md`) verified:
- **0 diff bytes** vs `5d82fe94`, `access="sealed"`, `t51243` pre-acquisition external rehash `PASS`, all **10 UTC chronology inequalities**, all **5 journal events**, and **50,052/50,052 exact scalar reconciliations** against the full `16,159,947`-byte `evaluation.json`.
- **ZERO** Tier 3 Traffic access (`WebTRIS >= 2024-04-01`, `PeMS >= 2026-05-11` remain deferred and sealed).
- **Two custody-governance findings** that Codex explicitly escalated to **Tier-W adjudication** while instructing us to **preserve the committed evaluation without reacquisition or rescoring**:
  1. **`P0-01` (Repeated Stage 1 custodian tasks `t51244`/`t51245`/`t51246` without an intervening Tier-W ruling)**:
     - `t51244` (`08:08:40Z`) failed closed during LamaH-CE extraction when gauge 127 had blank `qcol` on a `-999` missing-flow row (0 Hub'Eau/USGS calls, 0 staged writes).
     - `t51245` (`08:13:44Z`) extracted LamaH (`874/874`, identical archive digest) and Hub'Eau (`2,273/2,273`, all URLs and response SHA-256s identical to `t51246`), then hit fail-closed parsing on `272` USGS OGC `f=csv` batches (`2,720` gauges) because USGS `f=csv` formats `last_modified` with a space (`YYYY-MM-DD HH:MM:SS.ffffff+00:00`, unlike `f=json` which uses `T`), writing **0** USGS files to disk and **0** staged files before cancellation.
     - `t51246` (`08:56:46Z`) fixed the two parser defects, retained Hub'Eau `date_prod`, and completed one full clean extraction (`173/173` USGS CSV batches -> single canonical projection across all 3 USGS panels), preserving `first_custodian_eval_access_at = 2027-01-01T08:08:42.393984+00:00` from `t51244`.
     - Zero outcome peeking, zero protocol/model change, zero scorer retries; `t51247` ran exactly once (`ready` -> `score_start` -> `completed`).
  2. **`P1-01` (LamaH-CE blank `qcol` on invalid `-999` sentinel rows mapped to `0`)**:
     - Exactly `1,040` rows had `qobs = -999` (`value = None`) and blank `qcol = ''` in the original Zenodo `5153305` archive (matching DEV `raw_provenance_audit.json`, where `31,131` blanks matched missing/negative flows; `0` valid-flow rows had blank flags). Mapping blank `qcol` to `0` strictly on invalid `flow is None` rows satisfied `spec.py`'s `qcol in (0, 1)` type guard and had **zero numerical impact** because `spec.py` excludes `value is None` before scoring.

### Exact Questions for Tier-W (`6.3 Astra Pro` max)
1. **Custody Adjudication (`P0-01` & `P1-01`)**: Given full cryptographic verification of the attached lossless `evaluation.json` (`119815e4...`), 5-event `release_journal.json` (`36fdaef3...`), `t51243` pre-acquisition rehash, exact Stage 1 custodian scripts (`run_tier2b_stage1_custodian.py`, `issue_tier2b_eval_grant.py`), and the complete `t51244`/`t51245`/`t51246`/`t51247` history (showing zero retuning, zero outcome peeking, identical Hub'Eau/LamaH payloads, and a single offline scorer attempt), do you **adjudicate the preserved Tier 2B Hydrology evaluation as a valid, reportable prospective readout** (with explicit Methods/SI transparency disclosing the two Stage 1 parser stops and the 1,040 invalid-flow LamaH `qcol` blanks), or require any specific wording/caveat in the manuscript's provenance section?
2. **Code Hub Closure & Stopping Rule**: Confirm whether Code Hub is now **CLOSED (`code_stage_complete`)**, Tier 3 Traffic (`WebTRIS >= 2024-04-01`, `PeMS >= 2026-05-11`) remains **permanently deferred and sealed**, and we are authorized to transition directly to **`paper-writing-relay`** for *Nature Communications*.
3. **Manuscript Framing & Scientific Synthesis**: Across our three empirical readouts, we observe a remarkably sharp, falsifiable scientific synthesis:
   - **Level-1**: **4 of 4 one-year-lead hydrology panels pass individually** (including continental `usgs_conus_L2_q` `N=7,780` with `18/18` HUC-2 deletions, `dJLL = -0.2577` vs const-frac and `-2.1981` vs size-only, plus `Mississippi`, `HUC-05`, and European `LamaH-CE` `23/24` deletions), whereas an **8-year hydroclimatic & attrition gap (`Hub'Eau 2012–2014 -> 2023–2024`) causes severe hit/no-hit event-probability miscalibration (`ELL = 2.8245`)** that breaks equal-parent primary confirmation while leaving Brier calibration (`0.3374` vs `0.3723`/`0.6741`) intact.
   - **M2**: On continental CONUS (`N=7,780`), **`downstream_directed` beats all 6 comparators on physical discharge NRMSE (`0.2744`, `+2.11%` to `+90.09%`, `993–1000/1000` bootstraps)**, yet fails the joint predictive criterion because post-drought `2023–2024` western arid-basin variance spikes (HUC 15/18) blow up unweighted `equal_site_standardized` NRMSE (`305–399`, where `common_mode_only` shrinks toward `mu`); conversely, all 3 regional river basins (`HUC-05`, `Mississippi`, `LamaH-CE`) pass topology retention (`p = 1/26 = 0.0385`, plus HUC-05 2-bin `p = 0.0385`) while dense empirical covariance matches or beats directed routing within single basins.
   - **G3**: Short-horizon 30-day block reliability certificates suffer **`30%–57%` false-feasible collapse** across every US and French operational panel (even under `Option B` and `all_six_max`), directly demonstrating that spatial structure orders reconstruction difficulty and transfers density requirements at 1-year lead while leaving short-horizon service reliability substantially miscalibrated under real nonstationarity.
   Please provide **>= 2 concrete framing/guardrail recommendations** for the *Nature Communications* manuscript (main claims, claim-boundary discipline, and exact disclosure of the `P0-01`/`P1-01` custody notes) so we do not overclaim any failed primary confirmatory endpoint!

## 2. Attached Verification Bundle
1. `01_handoff.md` (this document)
2. `05_plan_fidelity_and_integrity_audit.md` (plan-vs-reality table & full numerical tables)
3. `02_codex_audit_tier2b_eval.md` (independent read-only Tier-L Codex audit report verbatim)
4. `round17_tier2b_hydrology_eval_evidence.zip` (~3.2 MB) containing the **full lossless `evaluation.json`** (`119815e4...`, 16.16 MB uncompressed), `release_journal.json` (`36fdaef3...`), `pre_acquisition_external_rehash_receipt.json`, all Stage 1 custodian & Stage 2 grant/attestation receipts, `post_eval_custody_receipt.json`, and the exact deployed `run_tier2b_stage1_custodian.py` and `issue_tier2b_eval_grant.py`.

Please end your reply with a clear machine-readable disposition block:
```text
VERDICT: milestone_passed | needs_custody_caveat | failed_invalid
P0_01_ADJUDICATION: WAIVED_WITH_TRANSPARENT_DISCLOSURE | INVALIDATES_RELEASE
P1_01_ADJUDICATION: WAIVED_ZERO_NUMERICAL_IMPACT | INVALIDATES_LAMAH
CODE_STAGE_COMPLETE: YES | NO
READY_FOR_PAPER_WRITING_RELAY: YES | NO
TIER3_TRAFFIC_STATUS: DEFERRED_AND_SEALED
```
