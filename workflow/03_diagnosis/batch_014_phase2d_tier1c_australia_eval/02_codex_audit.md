# Round 14 — Independent Tier-L Forensic Audit

**Verdict — PASS_NO_P0.** The archived Australian evaluation establishes a consistent, single-shot release lineage. The blind evaluation produced a valid negative scaling-transfer result. All four engineering criteria failed. Three secondary documentation and reproducibility findings remain open.

All 15 [Round 14 archived files](workflow/03_diagnosis/batch_014_phase2d_tier1c_australia_eval/results) were inspected. The audit was entirely local and read-only. No repository files were modified, external data downloaded, remote jobs submitted, or confirmation panels opened.

## 1. Protected-scope immutability

The four supplied Git revisions resolve to their exact stated commits.

| Protected scope | Baseline | Files | Tracked diff |
|---|---|---:|---:|
| `sensingcompress`, `scripts`, `configs`, `docs`, `tests` | `47bedea2` | 2,845 | **0 bytes** |
| Historical batches 001–013 | `14d5d3a4` | 567 | **0 bytes** |
| Frozen Stage 3B implementation | `745e96da` | 16/16 | **0 bytes** |

The change from `14d5d3a4` to `217f2b88` consists exclusively of the 15 Round 14 receipts.

Both offline verification commands exited **0**. Independent digest calculations reproduced their commitments.

| Commitment | Verified SHA-256 |
|---|---|
| Registry | `cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977` |
| Specification | `d70706bf8bf5b88d505e8725708c2e4485f476656864f5d3e7cdd2de732bbec3` |
| Document | `6a5bf9ab2c31fdab6c7c2d010c9d6ee485e811e62402d6354781d1ad52be1342` |
| Stage 3B freeze | `80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde` |

`SPEC["access"] == "sealed"` holds across all four historical revisions of the specification. The Stage 3B commitment agrees with the original freeze receipt, production adapter, training receipt and evaluation grant.

Sources include the [offline verifier](scripts/v2/verify_phase2d_preregistration.py), [specification](configs/phase2d_e1_australia_spec.json) and [preregistration](docs/phase2d_e1_australia_preregistration_v1.md).

## 2. Custody and single-shot execution

### 2.1 Pre-discovery reconciliation and acquisition

The [Scheduleurm summary](workflow/03_diagnosis/batch_014_phase2d_tier1c_australia_eval/results/t50283_t50297_scheduleurm_summary.json) records `t50282` exiting 2 before discovery, followed by `t50283` and `t50297` both exiting 0 on `gpu2`. All three have `no_auto_requeue=true`.

The two reported compact-extractor discrepancies are consistent with the available evidence.

- **G3 declarations.** Production [_sufficiency](sensingcompress/v2/phase2c_controls.py#L567) counts every non-null `effective_b`. Rotation-zero Option B therefore declares 36/27/6 pressure, temperature and wind queries, including 5/11/3 escalations omitted from the earlier 31/16/3 counts. I reconciled **63/63** method–field–rotation declaration counts against the scored 36-block totals. The earlier mathematical argument that G3 was necessarily unattainable is invalidated.
- **Roster serialization.** The earlier compact digest is `c4a60d30f629e90cf337e5527d50935fa1287c96aef0dd366f334dce0fb38266`. The [on-host rehash receipt](workflow/03_diagnosis/batch_014_phase2d_tier1c_australia_eval/results/stage1_custodian/receipts/tier1c_pre_discovery_rehash.json) records canonical serialization as `7779fbf50b3297d23277e7b9de0799fbc904dc6b5704052f5a80c74137106dfe` for the same ordered roster.

The [acquisition receipt](workflow/03_diagnosis/batch_014_phase2d_tier1c_australia_eval/results/stage1_custodian/receipts/tier1c_2022_2024_roster_acquisition_receipt.json) reconciles exactly.

| Year | Requested | Downloaded | HTTP 404 | Audited rows |
|---|---:|---:|---:|---:|
| 2022 | 348 | 346 | 2 | 3,280,944 |
| 2023 | 348 | 346 | 2 | 3,231,338 |
| 2024 | 348 | 345 | 3 | 2,606,947 |
| **Total** | **1,044** | **1,037** | **7** | **9,119,229** |

There are zero unexplained dispositions, empty files or reported format/schema/epoch errors. All six archived NCEI/S3 digest pairs match, with two per year. Broad discovery is false and replacement count is zero. QC counts reconcile to exactly three measurements per audited row.

### 2.2 Authority and grant bindings

Independent hashing of the archived custody objects reproduced the following values.

| Object | Verified SHA-256 |
|---|---|
| Tier 1A authority | `0cc8ba8a5691656a27ae362a11ad3dd3d27bf41cc7153cf07a794d4591c561be` |
| Tier 1C authority | `97efa9b5a12bfb1453397c223c5889b25db61ee27158c6338727bfba433d7546` |
| Evaluation grant | `d8b24d6ce4dd39435f7adb056ef2c035a65643f47d2b7f401a3a59b9b53c8194` |
| Pre-score attestation | `837b5c261b08ebe3d2ed61a931287e64f66424eeeceb3adf7addb9de21597db7` |
| Approved invocation | `343c8373ff4148deeee0b54f5e02edc19541661379a1308090c22d037731762c` |
| Freeze receipt | `97b5a2f6b2469253824c57bb39d0c9b157999b15bfbe40749057dfcd8741fc24` |

The [grant](workflow/03_diagnosis/batch_014_phase2d_tier1c_australia_eval/results/stage1_custodian/custodian/tier1c_eval_grant.json) specifies `eval`, `tier1c_eval_only`, and `[2022,2023,2024]`. Training authorization is null.

All five bindings match the [Tier 1B authorization](workflow/03_diagnosis/batch_013_phase2d_tier1a_australia_train/web_attachments/Round13_Tier1B_Review.md), including `tier1a_australia_train_001`, the completed training journal, freeze receipt, Stage 3B commitment and forecast `2ec312fa284c2a84db2522c15fe5ca885a1f1bedca84deb03b0e617da26613b4`.

The authorized input reference `b33058223589ef900893c311cd576dc97df1ebae6f3108d43bef47c6402b87e7` agrees across invocation, grant and custodian stdout. Independently reconstructing the [runner's composite input identity](sensingcompress/v2/phase2d_runner.py#L652) reproduces the journal's `01028fbf7ef7bed9da90cd991649917194378adda7fb848ba2ee7ff1b8b7348f`.

### 2.3 Five-transition journal

Both `CrossHostReleaseJournal.snapshot()` and independent canonical event hashing validated the complete [release journal](workflow/03_diagnosis/batch_014_phase2d_tier1c_australia_eval/results/stage2_eval/release_journal_post_tier1c.json). The first two events are identical to the archived Tier 1A journal.

| Event | Transition | Recomputed SHA-256 |
|---:|---|---|
| 0 | Train ready | `942f25c6d0b627946f5ee37f5c492a4dfc48ecc071e9d51dc937fadc617dbc2a` |
| 1 | Train completed | `0d3701e3cbfc2e9050f8312d77be69abb2b02a97a2b60725792e4a86f51d60f5` |
| 2 | Eval ready | `dad744dca2cff925d653773be00ea3c7709eedfa89275261cde476f6c593d00f` |
| 3 | Durable scoring start | `593b5fe11a9258301c46039fb7325a957c4a3e8e7771eb3f324b10c09d62576e` |
| 4 | Eval completed | `465ae5cc29eecae90095609521165f213d7b66e7eb286841f19cde12bb8c6a2e` |

Event 2 contains `first_outcome_access_at` and lacks `score_start`, exactly as implemented. Event 3 adds only `score_start` to the attempt record.

Chronology is strictly increasing in UTC.

| Event | Timestamp |
|---|---|
| Freeze commitment | 2026-12-28 10:23:53.918748 |
| First custodian access | 2026-12-28 12:02:19.639965 |
| Attestation | 2026-12-28 13:59:16.586354 |
| First evaluator access | 2026-12-28 14:13:23.846454 |
| Scoring start | 2026-12-28 14:24:36.657051 |
| Evaluation completion | 2026-12-28 14:28:03.577507 |
| Grant expiry | 2026-12-30 13:59:16.573724 |

Exactly one training attempt and one evaluation attempt exist, with distinct processes, no recovery records and no repeated scoring transition. The executed evaluation path loads the frozen decoder and forecasts without refitting.

The journal, runner stdout, scheduler stdout and results summary agree on evaluation digest `a98a5e5090a94209f939cd474d419728ca87e0302c3b7e295c3984a0eabc1f87`, `nominal=108` and `transfer_passed=false`.

## 3. Independent quantitative verification

I joined the 108 [frozen prediction summaries](workflow/03_diagnosis/batch_013_phase2d_tier1a_australia_train/results/tier1a_freeze_diagnostics_compact.json) to the 54 [realized curves](workflow/03_diagnosis/batch_014_phase2d_tier1c_australia_eval/results/stage2_eval/tier1c_eval_curves_compact.json). Using the frozen logistic and Gaussian interval kernels, archived achievability and expected log budget, I reconstructed the discrete forecast masses without fitting to outcomes. All 324 forecast intervals matched. The largest absolute discrepancy in the reconstructed field-level losses was \(1.78\times10^{-15}\).

### Availability and directional predictions

- All three fields report **345/348** sites with at least 4,384 of 8,768 valid ticks and two zero-observation sites. Held-site support independently reproduces 34/35, 35/35 and 35/35 across rotations.
- Bootstrap usability is **1,000/1,000**. The 42 spatial deletion records identify 41 effective deletions, collectively accounting for all 105 distinct held sites.
- **Anomalies passed 6/6. Raw fields passed 5/6.** The sole reversal was wind versus temperature spatial-coherence excess.

Raw temperature rewired retention was 0.706404, falling to 0.280098 after seasonal adjustment. Raw wind/temperature excess was 0.257135/0.153349, compared with 0.301616/0.448100 for anomalies. This supports the common seasonal and diurnal variation interpretation, without isolating its causal contribution.

### Level 1 — Zero-refit scaling transfer

**108/108 scored, adequate, failed.** Each loss column gives first-hit log loss followed by achievability Brier loss.

| Field | Path A | Size-only hazard | Constant fraction | Positive hits |
|---|---:|---:|---:|---:|
| Wind | **0.7374 / 0.2234** | 1.2202 / 0.4160 | 1.5283 / 0.5365 | 0/36 |
| Temperature | **2.5487** / 0.3390 | 2.7742 / 0.2705 | 2.8395 / **0.1204** | 36/36 |
| Pressure | 4.1723 / 0.3655 | 3.1318 / 0.2705 | **2.8009 / 0.1204** | 36/36 |
| **Equal-field mean** | **2.4861 / 0.3093** | **2.3754 / 0.3190** | **2.3896 / 0.2591** | **72/108** |

Path A wins log loss in two fields against both comparators. Its pressure loss reverses the aggregate advantage, and its macro Brier loss exceeds constant fraction.

The archived paired 90% bootstrap intervals for Path A minus comparator log loss are **[+0.071754, +0.167730]** against constant fraction and **[+0.091745, +0.161680]** against size-only hazard. Both disadvantages persist in all 41 effective spatial deletions.

Three particularly informative outcomes are independently confirmed.

- **Wind:** physical service at tolerance 0.50 had a prospective mean hit probability of **94.4972%**, followed by **0/9** realized hits.
- **Pressure:** tolerance 0.25 was reached with 10 sensors in eight cases and 15 in ten. At 0.50, one case required two sensors and seventeen required five.
- **Temperature:** standardized tolerance 0.25 produced **9/9** hits using frozen `baseline_scale=1`. Substituting realized `errors[0]` produces **5/9**. The [registered scorer](sensingcompress/v2/phase2d_e1_harness.py#L1202) correctly uses the frozen scale. The reported 36/36 temperature hits stand.

### G1–G4 engineering decisions

All four failures agree with the [registered criteria](docs/phase2d_e1_australia_preregistration_v1.md#L74) and [archived results](workflow/03_diagnosis/batch_014_phase2d_tier1c_australia_eval/results/stage2_eval/tier1c_eval_results_summary.json).

| Criterion | Verified outcome and reason |
|---|---|
| **G1 — Representation** | At K=35, pressure and wind received zero fusion credit. Temperature gained 0.000724. Mean gain was **0.000241**, below 0.02, with only one positive field. PCA led by 0.008473–0.040823, a descriptive comparison. |
| **G2 — Placement** | Standardized P2 ranked first at **0.359522**, followed by LW 0.360643, spatial coverage 0.360755 and MI 0.381943. Its advantage over LW was only **0.3108%**. Physical P2 scored 0.349123 against LW 0.348407. Both services failed. All 36 independently reconstructible P2/MI losses agreed within \(1.12\times10^{-16}\). |
| **G3 — Service decisions** | Primary Option B reduced false feasibility from **20.0360% to 10.5538%** and raised success coverage from **77.1093% to 86.1173%** against replay. It tied calibrated LW. All seven methods exceeded 5% macro false feasibility in every rotation. Both formal success gains were undefined, all three primary stability checks failed, and graph credit was zero. |
| **G4 — Resilience** | Wind selected 0.20 redundancy throughout. Random, leverage and geographic outage gains were **+0.002738, +0.002844, +0.002145**, with normal penalty **−0.002619**. Pressure and temperature selected zero. Mixed gain was **0.000859**, below 0.02. |

The seven primary G3 frontiers deserve preservation.

| Method | False feasibility | Success coverage |
|---|---:|---:|
| Option B | 10.5538% | 86.1173% |
| Option A | 7.4397% | 87.3155% |
| Latest-three maximum | 9.7822% | 86.9010% |
| All-six maximum | **7.2874%** | **89.2795%** |
| Pooled legacy | 19.2044% | 77.8218% |
| Calibrated LW | 10.5538% | 86.1173% |
| Historical replay | 20.0360% | 77.1093% |

**The 2024 attribution requires qualification.** Rotation-zero Option B false-feasibility rates by block starting year were:

| Field | 2022 | 2023 | 2024 |
|---|---:|---:|---:|
| Temperature | 5.1282% | 6.4815% | 19.5286% |
| Pressure | 7.0513% | 5.3241% | 21.9697% |
| Wind | 14.1026% | 4.1667% | 13.6364% |

The deterioration coincided with a 20.54% reduction in annual source rows relative to 2022. All three fields already exceeded 5% over 2022–2023 combined. The annual breakdown covers Option B only. Neither reduced reporting volume nor network isotropy is established as the cause of an engineering failure.

## 4. Open findings

**P2-01 — Installation-order digest discrepancy.** The training compact extract and evaluation curves each contain 27 distinct installation-order digests, with zero shared values. The [production freeze](sensingcompress/v2/phase2d_runner.py#L816) derives orders from the frozen predictions, and the [scorer](sensingcompress/v2/phase2d_e1_harness.py#L1154) enforces canonical equality. Serialization differences are plausible. The compact archive lacks the ordered lists needed to demonstrate that explanation independently. A training-only comparison of the existing 27 orders under both serialization conventions would resolve this finding.

**P2-02 — Incomplete station-level reconciliation.** The [354-to-348 receipt](workflow/03_diagnosis/batch_014_phase2d_tier1c_australia_eval/results/stage1_custodian/receipts/tier1a_354_to_348_reconciliation.json) documents 178 inspected exclusions and 15 near misses. All 15 satisfy overall coverage and fail an annual threshold. It does not establish the exact membership difference between the preliminary and production cohorts promised in the [Round 13 decision](workflow/03_diagnosis/batch_013_phase2d_tier1a_australia_train/04_triage_decision.md#L25).

**P2-03 — Pre-discovery reporting inconsistency.** The scheduler summary attributes the roster assertion to line 424 of `Round13_Tier1B_Checks.py`. The actual assertion is [line 419](workflow/03_diagnosis/batch_013_phase2d_tier1a_australia_train/web_attachments/Round13_Tier1B_Checks.py#L419). The archived text also retains the superseded G3 impossibility conclusion and `NOT_CHECKED` output before the reconciled match statement. The corrected JSON and scored declaration counts establish the scientific correction.

None of these findings establishes an altered forecast, unauthorized evaluation or repeated score.

## 5. Verification boundaries and other locked panels

The history inspection covered **200 reachable commits and 21,768 distinct historical paths**. Only the Australian training and evaluation release journals were found. The exposure registry and development receipts support continued outcome sealing for USGS, Hub'Eau, LamaH-CE, WebTRIS and PeMS within their designated windows.

A literal assertion of zero historical byte access cannot be certified. The [LamaH provenance auditor](scripts/v2/audit_phase2b_lamah_ce.py#L99) streamed post-cutoff lines to determine the final calendar date while skipping discharge decoding. Its archived metadata records development coverage ending in 2015 and archive dates extending through 2017. All 230 subsequent gap-audit records report no post-cutoff payload parsing.

The following boundaries apply to the verdict.

- The 59,522,329-byte forecast, original input manifests, ordered roster, full 8,654,702-byte evaluation and bootstrap draws were unavailable locally. Their archived commitments and consistency were checked. Full remote rehashing and bootstrap regeneration were outside this audit.
- The `t50282` pre-network abort is supported by the archived scheduler account and checker sequence. Its original execution log and host-wide access records were unavailable.
- Existing working-tree changes and permission-denied historical test directories prevent a clean-workspace certification. The requested immutable Git comparisons remain exact.
- `OTHER_LOCKED_PANELS_SEALED` denotes the absence of evidenced unauthorized outcome exposure or scoring. Permanent absence of every historical read cannot be established from Git and compact receipts alone.

**Disposition.** Accept the recorded Tier 1C single-shot evaluation and preserve all adverse outcomes. Resolve the three compact-archive reporting findings without refitting, refreezing or repeating the Australian evaluation.

```text
AUDIT_VERDICT: PASS_NO_P0
OPEN_P0_COUNT: 0
OPEN_P1_COUNT: 0
OPEN_P2_COUNT: 3
TIER1C_CUSTODY_AND_SINGLE_SHOT: VERIFIED
OTHER_LOCKED_PANELS_SEALED: YES
```