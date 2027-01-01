# Round 17 Plan-Fidelity, Custody Transparency & Integrity Audit — Tier 2B Hydrology Evaluation (`phase2d_tier2_hydrology_v1`)

- **Project**: `sensing-compressibility` (`https://github.com/zhengliang311/sensing-compressibility.git`, branch `main`)
- **Pinned Immutable Scientific & Execution Commit**: `5d82fe94de7c81acf116ad42f5f8cefedb46af5f` (**0 diff bytes** in `sensingcompress/`, `scripts/`, `configs/`, `docs/`, `tests/`, and `batch_001`–`batch_016`)
- **Binding Tier-W Release Authorization**: `Round16_TierW_Ruling.md` (SHA-256 `9fc72c10ed10c52aebf3142d4c85aa7a92ec417678c35c143ae38c6310067cbc`, `authorization_issued_at = 2027-01-01T00:51:01+00:00`)
- **Full Lossless Evaluation Artifact**: `out_eval/evaluation.json` (`16,159,947` bytes, mode `0444`, SHA-256 `119815e4eaa34b5c6afd6269b632769f8e035f109c4f8d56e6fab2b047660834`, attached verbatim inside `round17_tier2b_hydrology_eval_evidence.zip`)
- **Continuing Release Journal (`5` events)**: `release_journal.json` (file SHA-256 `6bcaaff9b2448db25aabfd4ec1d597b5240acd46e6ec2f43be2daca1ec2a378e`, terminal head `36fdaef3e014986764d3dba5ce39b56662efb89fa102bb7d15b76dcbdc188dd3`)
- **Independent Tier-L Audit**: `workflow/03_diagnosis/batch_017_phase2d_tier2b_hydrology_eval/02_codex_audit_tier2b_eval.md` (`gpt-6.3-astra @ ultra`, fresh `read-only` session; `TIER1_EVAL_VERDICT: FAIL`, `OPEN_P0_COUNT: 1`, `OPEN_P1_COUNT: 1`, `OPEN_P2_COUNT: 0` — BOTH open items are custody-governance items explicitly escalated to Tier-W adjudication while preserving the committed evaluation without reacquisition or rescoring).

---

## 1. Plan-vs-Reality Fidelity Matrix (Round 16 Ruling §4)

| Binding Condition (`Round16_TierW_Ruling.md` §4) | Status | Exact Evidence & Transparent Disclosure |
| :--- | :--- | :--- |
| **Pre-acquisition external freeze rehash (Mode 1+2+3)** | **EXACT** | `t51243` on `gpu2` (`2027-01-01T07:53:44Z`–`07:53:48Z`, `rc=0`, `894.4s` before first custodian access): `{"checks": "PASS"}`, `source_files_checked: 14`, `manifest_and_archives_rehashed: true`, `freeze_input_bytes_rehashed: true` (`pre_acquisition_external_rehash_receipt.json`). |
| **Immutable scientific code & sealed config** | **EXACT** | `0` diff bytes vs `5d82fe94` across `sensingcompress/`, `scripts/`, `configs/`, `docs/`, `tests/`, `batch_001`–`batch_016`. `configs/phase2d_tier2_hydrology_spec.json` stays `access = "sealed"`. Original `authority.json`, `tier2a_freeze_grant.json`, `freeze_inputs_manifest.json`, `stage_freeze/`, `out_freeze/` untouched. |
| **Stage 1 online custodian single-acquisition authorization & stop-on-failure rule** | **MODIFIED_OR_COMPROMISED -> TIER-L `P0-01` (Escalated to Tier-W)** | Two parser fail-closed stops occurred in Stage 1 before any `stage_eval/` file or scoring existed: **`t51244`** (`08:08:40Z`, exit 1 on LamaH-CE gauge 127 blank `qcol` on `-999` sentinel day; 0 Hub'Eau/USGS requests) and **`t51245`** (`08:13:44Z`, cancelled after LamaH `874/874` + Hub'Eau `2,273/2,273` [all URLs/response SHA-256s identical to `t51246`] + `272` USGS OGC `f=csv` batches covering `2,720` gauges that threw fail-closed on USGS `f=csv` space-separated RFC 3339 `last_modified` without writing a single USGS file to disk). **`t51246`** (`08:56:46Z`, exit 0) then executed the full clean 3-provider extraction (`LamaH 874/874`, `Hub'Eau 2,273/2,273` with `date_prod`, `USGS 173/173` CSV batches across `7,780` union gauges -> single canonical projection) while preserving `first_custodian_eval_access_at = 2027-01-01T08:08:42.393984+00:00` from `t51244`. Because `t51246` proceeded without an intervening Tier-W ruling after `t51244`/`t51245`, Tier-L flagged **`P0-01`** and explicitly recommended returning the preserved history to Tier-W for retroactive custody adjudication without reacquisition or rescoring. |
| **LamaH-CE `qceq`/`qcol` binary flags on `2016–2017`** | **MODIFIED_OR_COMPROMISED -> TIER-L `P1-01` (Escalated to Tier-W)** | Original Zenodo `5153305` CSVs leave `qcol` blank (`''`) on every `-999` missing-flow sentinel row (matching DEV `raw_provenance_audit.json`, where `31,131` blanks matched missing/negative flows). Exactly `1,040` rows had `qobs = -999` and `qcol = ''`; zero valid-flow rows had blank `qceq` or `qcol`. The custodian mapped blank `qcol` on invalid (`flow is None`) rows to `0` so `spec.py` (`qcol in (0, 1)`) could ingest the returned-row record, logging `blank_flag_on_invalid_flow_counts: {"qcol": 1040}` in `acquisition_ledger_summary.json`. Zero numerical effect because `spec.py` excludes `value is None` before scoring (`valid=False`, `clean=False`). |
| **USGS OGC `f=csv` `last_modified` RFC 3339 format** | **EXACT (Transparent Serialization Equivalence)** | Verified on DEV `2022-01-01` sample: USGS OGC `f=json` emits `"last_modified": "2025-02-28T11:50:16.154093+00:00"` while `f=csv` serializes the exact same timestamp with a space (`2025-02-28 11:50:16.154093+00:00`). Custodian normalized ONLY exact RFC 3339 strings with explicit timezone offset (`^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})$`) in CSV mode (`5,540,334` rows; `0` naive/malformed timestamps accepted; `max_dated_revision = 2026-12-30T17:54:12.079726+00:00 <= usgs snapshot_utc`). |
| **Single logical USGS extraction & nested consistency** | **EXACT (within `t51246`)** | `t51246` extracted the 7,780-gauge canonical union once (`173/173` CSV batches, `limit=50000`, `0` fallbacks), projected complete rows (including invalid and superseded QC) onto `usgs_conus_L2_q`, `usgs_mississippi_L1_q`, and `usgs_huc05_L0_q`, and passed `spec.verify_usgs_nested_consistency` (`shared_gauges=2,508`, `unique_gauge_dates=5,528,420`, `duplicate_gauge_dates=2,230,282`) both pre-staging and inside the offline scorer before `score_start`. (Earlier aborted `t51245` requests are transparently disclosed under `P0-01`.) |
| **Stage 1 absence & transfer-failure gates** | **EXACT** | `transfer_failure_count = 0` on all 5 panels; `synthetic = false`; `broad_inventory_discovery_performed = false`; `replacement_stations_added = 0`; `genuine_absence_fraction`: CONUS `1.491%` (`116/7,780`), Hub'Eau `8.623%` (`196/2,273`), Mississippi `1.475%` (`37/2,508`), HUC-05 `0.972%` (`6/617`), LamaH-CE `0.000%` (`0/874`) — all `<= 20%`. |
| **Stage 2 offline single-shot scorer (`t51247`) & 10-point UTC chronology** | **EXACT** | Single attempt `tier2b_eval_attempt_001` on `gpu2` (`64 GiB` requested, `4,162 MB` peak RAM, `1` CPU, `OMP_NUM_THREADS=1`, dead loopback proxies, `--no-auto-requeue --protect-from-auto-eviction`, `2,666.46s`, `rc=0`). Exact 5-event journal (`325d42aa` -> `68ee1592` -> `49ca8b50` -> `a91ad93a` -> `36fdaef3`), all 10 chronology inequalities strictly satisfied, `0` retries/recoveries, atomic `0444` publication of `evaluation.json` (`119815e4...`). |
| **Zero retuning & pre-discovery negative preservation** | **EXACT** | Zero parameter/threshold/rotation/comparator changes. Pre-discovery `hubeau_L1_q rot0` G3 structural equality (`option_b == calibrated_lw`) realized identically (`ff=57.14%`, `fa=51.12%`). All three headline confirmatory endpoints failed and are preserved verbatim. |
| **Stopping rule & Tier 3 Traffic permanent seal** | **EXACT** | Zero WebTRIS (`>= 2024-04-01`) or PeMS (`>= 2026-05-11`) access or modification. Upon Tier-W adjudication, transition directly to `paper-writing-relay` with zero post-hoc rescue escalation. |

---

## 2. Exact 10-Point UTC Chronology (Independently Verified by Tier-L Codex)

| Milestone | Exact UTC Timestamp |
| :--- | :--- |
| 1. `freeze_committed_at` (`t51197`) | `2026-12-31T15:58:27.587657+00:00` |
| 2. `authorization_issued_at` (`Round16_TierW_Ruling.md`) | `2027-01-01T00:51:01+00:00` |
| *(Pre-acquisition external rehash `t51243` completed)* | `2027-01-01T07:53:48+00:00` *(894.4s before #3)* |
| 3. `first_custodian_eval_access_at` (`t51244` start, persisted across `t51246`) | `2027-01-01T08:08:42.393984+00:00` |
| *(Provider snapshots: LamaH `08:58:08.99Z`, Hub'Eau `09:07:41.46Z`, USGS `09:49:29.67Z`)* | All strictly `<= #4` |
| 4. `acquisition_completed_at` (`t51246`) | `2027-01-01T10:07:51.075263+00:00` |
| 5. `grant.issued_at` (`tier2b_eval_grant.json`, 96h) | `2027-01-01T10:13:17.606095+00:00` |
| 6. `attestation.attested_at` (`pre_score_attestation.json`) | `2027-01-01T10:13:17.628278+00:00` |
| 7. `scorer.first_outcome_access_at` (`t51247`, event #2 `ready`) | `2027-01-01T10:16:50.911010+00:00` |
| 8. `scorer.score_start` (`t51247`, event #3 `score_start`) | `2027-01-01T10:26:46.769721+00:00` |
| 9. `scorer.ended_at` (`t51247`, event #4 `completed`) | `2027-01-01T11:01:12.847240+00:00` |
| 10. `grant.expires_at` (`tier2b_eval_grant.json`) | `2027-01-05T10:13:17.606095+00:00` |

---

## 3. Complete Confirmatory & Secondary Scientific Readout (50,052 Scalars Reconciled Against `119815e4...`)

### 3.1 Level-1 Scaling Transfer (Primary Joint Verdict: **`PASSED = False`**, `adequate = True`, `replicated_both_parents = False`)

| Panel (Role, Lead Gap) | Scored / Nom | Path A JLL (ELL / CBC) | Const-Frac Null JLL | Size-Only Null JLL | Level-2 Prior JLL | Path A Brier (vs Const / Size) | Spatial Deletions | Passed |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Equal-Parent Primary** (`CONUS + Hub'Eau`) | `60 / 72` | `2.1174` (`1.7295` / `0.3878`) | `1.4594` (`d=+0.6580`, CI `[+0.436, +0.740]`) | `2.9787` (`d=-0.8613`, CI `[-1.047, -0.760]`) | `1.4449` | **`0.3374`** (`0.3723` / `0.6741`) | `False` | **No** |
| **`usgs_conus_L2_q`** (Primary US, `1 yr`) | `36 / 36` | **`1.1327`** (`0.6346` / `0.4981`) | `1.3904` (`d=-0.2577`, CI `[-0.262, -0.095]`) | `3.3308` (`d=-2.1981`, CI `[-2.249, -2.001]`) | `1.5981` | **`0.2044`** (`0.3174` / `0.6536`) | **`18/18` HUC-2** | **Yes** |
| **`hubeau_L1_q`** (Primary FR, `8 yr`) | `24 / 36` *(rot1 inad.)* | `3.1020` (`2.8245` / `0.2775`) | `1.5283` (`d=+1.5737`, CI `[+1.086, +1.626]`) | `2.6267` (`d=+0.4754`, CI `[+0.079, +0.507]`) | `1.2917` | `0.4703` (`0.4271` / `0.6945`) | `0/35` | **No** |
| **`usgs_mississippi_L1_q`** (Nested, `1 yr`) | `36 / 36` | **`1.3683`** (`0.6449` / `0.7234`) | `1.8151` (`d=-0.4469`) | `2.6593` (`d=-1.2911`) | `1.8725` | **`0.2148`** (`0.2831` / `0.4764`) | `35/37` | **Yes** |
| **`usgs_huc05_L0_q`** (Nested, `1 yr`) | `36 / 36` | **`1.4726`** (`0.1284` / `1.3442`) | `2.2738` (`d=-0.8012`) | `2.1128` (`d=-0.6402`) | `2.9307` | **`0.0275`** (`0.0978` / `0.0843`) | `3/4` | **Yes** |
| **`lamah_ce_L0_q`** (Cond. Secondary EU, `1 yr`) | `36 / 36` | **`1.2529`** (`0.0372` / `1.2157`) | `2.1189` (`d=-0.8661`, CI `[-0.944, -0.566]`) | `1.9656` (`d=-0.7128`, CI `[-0.786, -0.431]`) | `2.4003` | **`0.0039`** (`0.0952` / `0.0779`) | `23/24` *(1 unus.)* | **Yes** |

- **Paired Clean-QC Sensitivity**: All 4 one-year-lead panels (`CONUS`, `Mississippi`, `HUC-05`, `LamaH-CE`) retain `PASSED = True` (`36/36` scored); Hub'Eau `bonne_clean_mask` drops to `0/36` scored (`adequate = False`).

### 3.2 M2 Directed Spatial-Prior Predictive Advantage (Primary CONUS Verdict: **`PASSED = False`**, `topo = False`, `pred = False`, `causal_propagation = "not_identified"`)

| Routed Panel | `sym_Q1_nt` vs `R1_mean` (`p`) | Topo Pass | `downstream` Phys NRMSE | Best Non-Downstream Phys NRMSE | `downstream` Std NRMSE | `common_mode` / `reversed` Std NRMSE | Pred Pass |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`usgs_conus_L2_q`** (Primary) | `0.1040` vs `0.1611` (`p=0.6538`) | **No** | **`0.2744`** *(best of all 7! +2.11%–90.09%, 993–1000/1000 boot)* | `symmetrized` `0.2803` (`cov_only` `0.3076`, `rev` `0.3198`, `R1` `0.3516`) | `386.6292` | `305.4460` (`-26.58%`) / `380.8031` (`-1.53%`) *(inst_phys_mean `18,106.58`)* | **No** |
| **`usgs_mississippi_L1_q`** | `0.4344` vs `0.0990` (`p=0.0385`) | **Yes** | `0.2179` | `cov_only` `0.1990` | `0.7489` | `1.0173` / `0.7537` (`sym` `0.7427`) | **No** |
| **`usgs_huc05_L0_q`** | `0.4999` vs `0.0924` (`p=0.0385`; 2-bin `0.0385`) | **Yes** | `0.1291` | `cov_only` `0.1131` | `0.3449` | `0.5991` / `0.3490` (`cov_only` `0.3355`) | **No** |
| **`lamah_ce_L0_q`** (Cond. Sec.) | `0.5669` vs `0.0984` (`p=0.0385`) | **Yes** | `0.1349` | `cov_only` `0.1352` (`+0.23% < 1%`) | `0.4084` | `0.7435` / `0.4121` (`sym` `0.4022`) | **No** |

- `hubeau_L1_q`: `unavailable_no_routing`. Paired clean-QC preserves every qualitative verdict identically (CONUS `approved_clean_mask`: `downstream` physical `0.2711` vs `sym` `0.2785` / `cov` `0.3082` / `rev` `0.3153`, while `equal_site_standardized` reaches `549.74` vs `common_mode` `471.50`).

### 3.3 G3 Decision Sufficiency (Primary Joint Verdict: **`PASSED = False`**, `status = infeasible_comparator`, `success_gains = {'calibrated_lw': None, 'historical_d1_replay': None}`)

| Panel (Rot 0 Primary) | Option B `decl/864` (`ff` / `fa` / `succ`) | Calibrated LW (`ff` / `fa`) | Hist D1 Replay (`ff` / `fa`) | All-Six-Max (`ff` / `fa`) | Option B Feasible? |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`usgs_conus_L2_q`** (Primary) | `672` (`51.79%` / `0.89%` / `57.86%`) | `50.62%` / `2.32%` | `54.65%` / `3.04%` | `51.64%` / `0.89%` | **No** (`ff > 5%`) |
| **`hubeau_L1_q`** (Primary) | `168` (`57.14%` / `51.12%` / `32.29%`) | `57.14%` / `51.12%` *(identical)* | `54.17%` / `51.12%` | `14.58%` / `80.72%` | **No** (`ff > 5%, fa > 20%`) |
| **`usgs_mississippi_L1_q`** | `648` (`54.48%` / `4.40%` / `59.00%`) | `54.78%` / `4.40%` | `50.18%` / `10.80%` | `53.53%` / `5.60%` | **No** |
| **`usgs_huc05_L0_q`** | `816` (`29.90%` / `2.92%` / `72.59%`) | `29.90%` / `2.92%` | `33.70%` / `2.92%` | `27.94%` / `2.92%` | **No** |
| **`lamah_ce_L0_q`** (Cond. Sec.) | `720` (`5.28%` / `9.08%` / `87.21%`) | `5.28%` / `9.08%` | `18.49%` / `4.35%` | `4.45%` / `11.38%` *(feasible)* | **No** *(rot1 feasible `ff=2.73%`, `succ=80.98%` vs LW `80.74%`, gain `+0.0024`)* |

- Paired clean-QC preserves `infeasible_comparator` across all 4 scorable panels (Hub'Eau `bonne_clean_mask`: `insufficient_support`).
