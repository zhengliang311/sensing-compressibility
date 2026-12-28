# Round 13 — Independent Tier-L Forensic Audit

**Verdict — PASS_NO_P0.** The Tier 1A training freeze has a consistent, independently verified receipt chain. The v1.1 amendment is accepted within its documented scope. Two nonblocking documentation findings remain. Tier 1C evaluation access remains sealed.

- **Executed revision:** `47bedea2c0919fc038a555c153782bf8a5ce7a74`
- **Audited HEAD:** `2afae7c6288216a482254fbf70416f40fd24223c`
- **Evidence reviewed:** All 17 [archived receipt files](workflow/03_diagnosis/batch_013_phase2d_tier1a_australia_train/results/), the complete seven-file implementation diff, protected Git baselines and relevant execution paths.

## 1. Protected-scope immutability

All requested comparisons passed independently.

| Protected scope | Baseline | Files verified | Tracked diff bytes |
|---|---|---:|---:|
| Frozen Stage 3B scientific implementation | `745e96da` | 16/16 | 0 |
| Phase 2D adapter | `80c9343b` | 1/1 | 0 |
| Registry JSON, registry implementation and runner CLI | `9bae40ec` | 3/3 | 0 |
| Historical batches 001–012 | `9bae40ec` | 539/539 | 0 |
| Everything outside batch 013 `results/` | `47bedea2` | Entire tracked tree | 0 |

The implementation diff from `9bae40ec` to `47bedea2` contains **exactly the seven whitelisted files**, with 170 insertions and 45 deletions across the five specified source roots.

The subsequent diff to `2afae7c6` contains exactly 14 added receipt files. Three census-related receipts were already present at the execution revision.

## 2. v1.1 amendment and adversarial verification

### Preregistration commitments

Both local verification commands exited **0**. Independent digest calculations from Git objects reproduced all requested commitments.

| Commitment | Verified SHA-256 |
|---|---|
| Registry | `cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977` |
| Specification | `d70706bf8bf5b88d505e8725708c2e4485f476656864f5d3e7cdd2de732bbec3` |
| Preregistration document | `6a5bf9ab2c31fdab6c7c2d010c9d6ee485e811e62402d6354781d1ad52be1342` |
| `ghcnh-version-updates.pdf` pin | `dbbc3475685764b0f42351cb1c853f823127a1191573a59c24f14c0493136532` |

`SPEC["access"] == "sealed"` is unchanged and enforced by production dispatch. The registry contains 15 entries. The verifier reproduced 11,688 training ticks, 8,768 evaluation ticks and the 300-site synthetic eligibility boundary.

After removing the two documented additions from the amended specification, the entire parsed JSON object equals the Round 12 specification.

**Scientific rules are unchanged** across geographic polygons, 80% overall and 70% annual joint eligibility, the 300-site minimum, QC classifications, calm-wind handling, prohibited platforms, alignment priorities, Level-1/Level-2 scoring, G1–G4 and inference.

The source-401 exception materially expands raw observation admissibility. Its acceptance as a pre-freeze format amendment is justified by the training-only census. The resulting cohort change must remain transparent.

### Independent adversarial probes

| Check | Result |
|---|---|
| Exact 19-character UTC strings, `Z`, `+00:00` | PASS |
| Non-UTC offsets, malformed and fractional naive strings, invalid dates | Rejected |
| Naive Arrow timestamps at millisecond, microsecond and nanosecond precision | Rejected |
| Blank/null report types with each variable's own `401` source | Correctly mapped to `OTHER` |
| Non-401 blank reports, including failed-QC observations | Rejected |
| `SYNOP > METAR > SPECI > OTHER` under competing report times | PASS |
| `FM13`, `FM14`, `FM18`, `BOGUS`, including ancillary columns | Rejected |
| Hyphenated identifiers and malformed identifier rejection across harness and runner | PASS |
| `binary_view`, dictionary-binary and dictionary-binary_view | Rejected before batch iteration |
| Writable child inside a read-only training directory | Rejected under simulated strict POSIX permissions |

**R13-P2-01 is closed.** The recursive schema check in [phase2d_runner.py](sensingcompress/v2/phase2d_runner.py#L272) executes before `iter_batches()` and `to_pylist()`. Real in-memory Parquet round trips succeeded for `binary_view` and dictionary-binary. The local PyArrow writer could not serialize dictionary-binary_view, so its exact Arrow schema was tested directly with batch iteration configured to fail if reached.

The [physical isolation implementation](sensingcompress/v2/phase2d_runner.py#L497) checks every regular file using both write-mode bits and `os.access`. Simulated `0555/0600` failed, while `0555/0444` passed with `train_files_readonly_verified=True`.

### Regression suite

The requested four-file fast suite ran locally with the specified environment variables and exclusions.

| Environment | Passed | Deselected | Exit |
|---|---:|---:|---:|
| Local Windows, Python 3.13.12, PyArrow 23.0.1 | **590** | 2 | 0 |
| Archived `gpu2` `t50273`, Python 3.10.14, PyArrow 17.0.0 | 590 | 2 | 0 |
| Refreshed Linux verification from `t50278` | 590 | 2 | 0 for pytest |

Local runtime was 103.21 seconds. The original production stdout records 64.34 seconds. The refreshed Linux pytest receipt records 65.79 seconds.

The earlier 589-test amendment report predates `47bedea2`, which added the dictionary-binary_view parameter and the unsupported-writer fallback.

## 3. Tier 1A/1B custody chain

### Independent SHA-256 reconciliation

All four pinned JSON files matched their expected SHA-256 values over both archived raw bytes and independently canonicalized JSON.

| Artifact | Verified SHA-256 |
|---|---|
| Authority | `0cc8ba8a5691656a27ae362a11ad3dd3d27bf41cc7153cf07a794d4591c561be` |
| Training grant | `3a00b405958ae7e7f1ec9a2163266a8b2e41f403efefad9b4d5549f2303acf0e` |
| Freeze receipt | `97b5a2f6b2469253824c57bb39d0c9b157999b15bfbe40749057dfcd8741fc24` |
| Physical isolation receipt | `3fb24f742e8960a6ddaa543503802f89fe44396bc3b1e0f629b26f2c02cc2970` |

The following scientific commitments agree across their respective archived records.

| Commitment | SHA-256 |
|---|---|
| Stage 3B | `80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde` |
| Level 1 | `5efa315be8b4efec72f0910848ec1749cd93495b28dee1169897671eea10df1d` |
| Frozen forecast | `2ec312fa284c2a84db2522c15fe5ca885a1f1bedca84deb03b0e617da26613b4` |

The authority contains `authorized_grants.eval = null`. The nonsynthetic grant authorizes only `train`, stage `tier1a_train_only`, on the exact execution revision, with 2018–2021 permitted, 2022–2024 prohibited and strict POSIX isolation required.

The isolation receipt confirms `uid=euid=gid=1000`, `can_read_outcomes=false`, both read-only checks true, permission denial verified with `errno=13`, and the designated evaluation mount absent.

### Release journal

The [archived journal](workflow/03_diagnosis/batch_013_phase2d_tier1a_australia_train/results/release_journal.json) contains exactly one training attempt, `tier1a_australia_train_001`, with exactly two transitions.

| Transition | Independently recomputed journal SHA-256 |
|---|---|
| `ready` | `942f25c6d0b627946f5ee37f5c492a4dfc48ecc071e9d51dc937fadc617dbc2a` |
| `completed` | `0d3701e3cbfc2e9050f8312d77be69abb2b02a97a2b60725792e4a86f51d60f5` |

Both predecessor links and canonical event digests passed. `CrossHostReleaseJournal.snapshot()` validated the journal, and `completed_train_sha256("tier1a_australia_train_001")` returned the exact completed digest.

The two different input commitments reconcile correctly.

- Independent training manifest digest — `39fca57daf283884082ae28cf33fc1b81f539279a526a74d0163eecc06dc24fa`
- Journal input identity — `99b0d440cffc1ee1c14c69ffb29ab2b8349a390288418e9fbc65c3aa577a7b25`

The second digest was independently reconstructed from the canonical array of execution commitments, manifest digest and Stage 3B digest, exactly as implemented at [runner line 575](sensingcompress/v2/phase2d_runner.py#L575).

Grant evidence, physical isolation, forecast and freeze-receipt bindings all matched. The grant issuance, isolation probe, reservation, training completion and commitment timestamps are correctly ordered.

### Production evaluation denial

I invoked the production CLI entry point locally with the archived authority, valid current local execution identity and instrumented inaccessible input paths.

The observed rejection was exactly:

```text
PHASE2D_DATA_ACCESS: SEALED (role 'eval' not authorized by custodian)
```

Journal constructions were **0**. Input-authorization calls were **0**. The authority was the only custody artifact opened during the probe.

Future Tier 1C binding can retrieve the completed training digest. It would still require separate authorization and the exact frozen execution commitments, including `47bedea2` and its recorded environment.

## 4. Production receipt reconciliation

The authoritative scheduler receipt identifies `gpu2/t50273`, exit **0**, with a 1,713-second lifetime. The production stdout, staging summary, training result, freeze receipt, journal and compact diagnostics agree.

| Evidence | Reconciled result |
|---|---:|
| Authorized station-year files | 3,094/3,094 |
| Transfer failures | 0 |
| Training observations | 21,158,030 |
| Exact naive UTC-format strings | 21,158,030/21,158,030 |
| NCEI mirror digest matches | 8/8 |
| Arrow, schema and date-format violations | 0 |
| Conflicting or identical station-date duplicates | 0 |
| Stations inside the geographic polygons | 750/798 |
| Staged files | 2,911 |
| Geographically excluded files | 183 |
| Preliminary eligibility projection | 354 |
| **Production eligible sites** | **348** |
| Held sites / installation candidates per rotation | 35 / 313 |
| Unique Level-1 forecasts | 108/108 |
| Compact model records | 1,080/1,080 |
| Positive graph edges | 1,735/1,735 |
| Successful spatial nulls | 25/25 |
| Adapter replay | 1,800/1,800 pairs |
| Adapter maximum absolute error | 0.0 |
| Adapter NPZ files opened | 0 |

The preliminary projection of 354 and production count of 348 are distinct quantities. The compact archive does not identify the six individual exclusions.

The 46-station source comparison supports consistent diurnal timing and physical units. Temperature peaks occurred at 04 versus 05 UTC and troughs at 20 versus 19 UTC.

### Scientific implications already determined by training

The compact diagnostics expose important adverse evidence that should be retained.

- **G1:** Only temperature qualifies for fusion credit. Pressure and wind selected single layers. The requirement for positive gains in at least two fields is therefore unattainable under the frozen design.
- **G3:** Graph weight is zero in all nine field–rotation combinations. Graph attribution is unavailable.
- **G4:** Temperature and pressure selected zero redundancy in all rotations. Wind selected 0.20 throughout. These choices match the archived training-risk minima. The all-field positive-redundancy requirement is therefore unattainable.

These deductions concern frozen training choices. No evaluation outcomes were accessed or inferred.

## 5. `t50278` overwrite-guard collision

**No remaining scientific or journal inconsistency was detected.**

The scheduler summary discloses that `t50270–t50272` failed before staging. `t50273` completed production training. The subsequent `t50278` execution refreshed verification outputs and encountered the staging overwrite guard. Its retry `t50279` was cancelled.

The [restoration diagnostics](workflow/03_diagnosis/batch_013_phase2d_tier1a_australia_train/results/tier1a_freeze_diagnostics_compact.json#L14600) match all three original custody commitments. The restored authority and grant also pass independent byte-level recomputation.

The journal contains no second reservation, recovery attempt or replacement forecast. There is no evidence supporting a training rerun or refreeze.

**Verification boundary:** The restored input manifest itself, the 59,522,329-byte forecast manifest, the external staging helper and the original collision log are absent from the compact archive. Consequently, the reported remote byte verification closes the disclosed restoration issue if accurate. Complete independent reconstruction of the remote filesystem sequence remains unavailable. The archived custody chain itself verifies.

## 6. Protected-data exposure search

The filename-only search covered:

- **136,952** local workspace file paths, including ignored and untracked files.
- **197** reachable Git commits and **21,745** distinct historical paths.
- **5,226** tracked HEAD paths.

There were **zero identifiable Australian 2022–2024 data files, inventories, evaluation grants or locked Phase 2D evaluation outputs**.

The 143 local `val.npz` filenames belonged to synthetic test directories or unrelated datasets. None was opened during the search. Filename inspection cannot establish the contents of unrelated filenames or archive interiors.

## 7. Open findings

### P2-02 — Source-401 denominator is incorrectly characterized

[Preregistration line 46](docs/phase2d_e1_australia_preregistration_v1.md#L46) describes source 401 as accounting for 97.6% of eligible three-hourly ticks.

The [deep compatibility audit](workflow/03_diagnosis/batch_013_phase2d_tier1a_australia_train/results/tier1a_2018_2021_deep_compat_audit.json#L35) establishes:

- Source 401 count — 4,627,720.
- Total source counts — 4,739,637.
- Source-401 share — **97.6387%**.
- Maximum distinct eligible site-ticks — 354 × 11,688 = **4,137,552**.

The denominator exceeds the maximum distinct site-tick count by 602,085. The percentage is supported for the preliminary source counts. Its interpretation as a share of unique aligned eligible ticks is unsupported.

Correct the denominator description in a subsequent audit clarification while preserving the existing frozen commitments.

### P2-03 — Active roadmap retains the superseded execution pin

The [active roadmap](workflow/ROADMAP.md#L115) and [Round 12 triage decision](workflow/03_diagnosis/batch_012_phase2d_tier1a_gate_closure/04_triage_decision.md#L18) retain `22cea1e6` as the immutable execution revision.

Round 13 explicitly documented the pre-freeze amendment, and the actual authority, grant, journal and forecast commitments consistently bind `47bedea2`. The technical custody chain is sound.

The active roadmap should record this supersession before any subsequent authorization. Preserve the historical Round 12 decision unchanged.

## 8. Verification boundaries and final determination

Local verification included Git comparisons, independent canonical digest calculations, journal reconstruction, both offline commands, the complete requested fast suite, adversarial parser probes, simulated POSIX permissions and production evaluation denial.

Native Linux permissions, adapter replay, acquisition, production training and remote restoration were assessed through archived evidence. No external download, remote submission, repository modification, real validation-file access or Australian evaluation-data access occurred.

**Tier 1A custody is verified. The Tier 1B stop remains in force.** This audit grants no Tier 1C access.

```text
AUDIT_VERDICT: PASS_NO_P0
OPEN_P0_COUNT: 0
OPEN_P1_COUNT: 0
OPEN_P2_COUNT: 2
V11_SYNTACTIC_AMENDMENT: ACCEPTED
R13_P2_01: CLOSED
TIER1A_CUSTODY_CHAIN: VERIFIED
PHASE2D_TIER1C_EVAL_ACCESS: SEALED
```