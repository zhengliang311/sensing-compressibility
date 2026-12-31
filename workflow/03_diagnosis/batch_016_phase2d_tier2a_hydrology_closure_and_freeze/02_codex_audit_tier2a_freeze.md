# Round 16 — Independent Tier-L forensic audit

**Verdict — PASS_ZERO_P0_ZERO_P1**

The production DEV-only Tier 2A Hydrology Joint Freeze at commit `5d82fe94de7c81acf116ad42f5f8cefedb46af5f` passes the forensic audit of the supplied compact evidence.

The custody journal replays successfully, evaluation authority is explicitly null, all 100 R1 adjacency digests match qualification, and all 3,780 G3 actions reconcile.

**The freeze is suitable for independent Tier-W verification. Tier 2B discovery remains unauthorized.**

One minor reporting issue remains open. The adverse G3 structural diagnostic is confirmed and must be preserved.

## 1. Git integrity and immutable baselines

**PASS**

Both `HEAD` and the local `origin/main` reference resolve to the requested commit.

| Identity | Verified value |
|---|---|
| HEAD | `5d82fe94de7c81acf116ad42f5f8cefedb46af5f` |
| Git tree | `fb98738e37b98941a7dddc12c5b03bfe2d7236ac` |
| Pre-amendment baseline | `8a5ee384f52454b33b2d90e92744fd8663bf633b` |
| Revised implementation manifest | 8/8 files byte-identical to Git blobs |

I independently compared the historical commits, current Git tree, index and working files.

| Protected scope | Files examined | Diff bytes |
|---|---:|---:|
| Australia E1 `47bedea2` existing implementation files | 2,845 | 0 |
| Stage 3B `745e96da` existing implementation files | 2,830 | 0 |
| Adapter against `80c9343b` | 1 | 0 |
| Registry implementation and exposure registry against `47bedea2` | 2 | 0 |
| Historical batches 001–015 against `8a5ee384` | 614 | 0 |
| Current code, scripts, configurations, documentation and tests | 2,854 | 0 |

The current implementation directories contain zero staged changes, zero unstaged changes and zero untracked files.

The historical adapter has the same Git blob at `80c9343b`, `47bedea2` and HEAD.

`21026b2790010fc5e914cf48ba677c23fb31437d`

The historical Round 15 failed geometry qualification remains preserved in Git.

The wider working tree contains two modified workflow state files and eleven untracked historical workflow annotations. These are outside the protected implementation and tracked historical artifacts.

### Packaging status

The eleven requested Round 16 evidence files exist locally. Git reports all eleven as **untracked**, with zero staged files repository-wide. The assertion that these receipts are already committed or staged is therefore inaccurate.

This does not invalidate the completed freeze. It matters for packaging because an export of HEAD alone would omit the evidence.

The prior certification, `02_codex_audit_final_5d82fe94.md`, lines 9–41 and 220–230, agrees with the independently verified implementation identity and protected baselines.

## 2. Executable verification and pinned contracts

**PASS**

All three requested commands were executed locally using Python 3.13.12 with bytecode generation disabled.

| Command | Exit | Result |
|---|---:|---|
| `check-spec` | 0 | Passed, sealed |
| `check-registry-bindings` | 0 | Passed, five DEV receipts |
| `check-lamah-clearance` | 0 | Passed, sealed, archive access false |

### Verified SHA-256 commitments

| Commitment | SHA-256 |
|---|---|
| Specification | `76ce96a8e1fd190cbb8244fe0e11a1cd62778e528c4eac98a5fce8a2061690d1` |
| Preregistration | `e84d1a098d10554566c79336d9b5d84a3ace412e2d6f3c8c7b07e4dc89445f3a` |
| Exposure registry | `cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977` |
| Stage 3B scientific freeze | `80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde` |
| Stage 3B archive | `26388a28c938c82a4a6ffb9af866bcf02bfd8e45a8485b7de642dffb89f2ade2` |

The Stage 3B scientific commitment also matches the original Batch 008 `stage3b_freeze_summary.json`, line 2. The archive commitment matches Batch 008 `stage3b_remote_artifact_sha256.txt`, line 15.

The revised specification retains `access = "sealed"` and deferred Tier 3 traffic access. All five hydrology entries retain their registered identities, product versions, roles, development calendars and exposure classifications.

**Evidence**

- `configs/phase2d_tier2_hydrology_spec.json`, lines 2–13, 161–185, 192–241, 249–282.
- `configs/phase2d_exposure_registry.json`, lines 46–203, 204 and 266.
- `scripts/v2/verify_phase2d_tier2_hydrology.py`, lines 23–42.
- `phase2d_tier2_hydrology_spec.py`, lines 61–128.
- Preregistration, lines 47–55 and 115–139.

## 3. Scheduleurm execution provenance

**PASS**

The local Scheduleurm queue records confirm all four requested jobs on `gpu2`.

| Task | Operation | Start UTC | Finish UTC | Exit |
|---|---|---|---|---:|
| `t51192` | Final qualification | 02:42:57 | 04:36:35 | 0 |
| `t51196` | External staging and grant | 04:48:06 | 04:48:07 | 0 |
| `t51197` | Production joint freeze | 04:56:19 | 15:58:27 | 0 |
| `t51208` | Read-only receipt verification | 16:39:25 | 16:39:29 | 0 |

All timestamps are on 31 December 2026.

The production command independently matches the recorded code SHA, job ID, attempt ID, input reference, stage directory and grant digest.

Production resource records show two CPU cores, 65,536 MB allocated RAM, 5,232 MB recorded peak RAM and `no_auto_requeue = true`.

The scheduler records distinguish dispatch attempts from actual release attempts. The authoritative custody journal contains exactly one release attempt.

## 4. End-to-end cryptographic custody replay

**PASS**

I executed the production journal implementation locally.

```python
Tier2ReleaseJournal(release_journal_path).snapshot()
```

I also independently recomputed both transition digests and their predecessor references using canonical JSON serialization.

| Journal property | Verified result |
|---|---|
| Release | `phase2d_tier2_hydrology_v1` |
| Attempts | 1 |
| Transitions | 2 |
| Event sequence | `ready` → `completed` |
| Attempt | `tier2a_freeze_attempt_001` |
| Job | `tier2a_hydrology_freeze_5d82fe94_job1` |
| Role | `freeze` |
| `can_read_outcomes` | `false` |
| Initial journal predecessor | `null` |
| All frozen parents present | `true` |
| Scoring transitions | 0 |
| Failed or recovery attempts | 0 |
| Terminal status | `completed` |

### 4.1 Cryptographic linkage

All six single-line custody JSON files have raw SHA-256 values equal to their independently recomputed canonical SHA-256 values and the project's canonical implementation.

| Object | Verified SHA-256 |
|---|---|
| `authority.json` | `5a2876fb1d6f3218820d1f0ae05c3a61eba3048322ceaef7bd24be2098bcd680` |
| `tier2a_freeze_grant.json` | `3be3a0bea4780247345a76b427560767fcce9f1288434679449e8d329b2893fa` |
| `release_journal.json` file | `680b7760a1dd7b64a9949cd5d8871f372124f41384939eb768e653dfae9f8dc1` |
| Ready event | `325d42aa0dc4fdede72f62976351363967af0079d937e2a9eb5f68157e1313a8` |
| Completed event and journal head | `68ee15925d0c45cc8a8bd848d7a6f45b05eb2963a144a08898911bbb06efb60c` |
| `physical_isolation_receipt.json` | `f736b9b48b76ca07fd9771745caf64cb2cf897b2f2c6698c2cb76579616eca9e` |
| `freeze_receipt.json` | `531da2d384f94838d5ccdb7ad462a839d6931b00e02b435002a6bbeca02e422b` |
| `lamah_redaction_receipt.json` | `cebe3588e7b4c1151d01c12762e689d8ef2fa8eef8df028d90836454ae093933` |

The following external commitments agree across every applicable compact receipt, journal field and summary.

| External commitment | Recorded SHA-256 |
|---|---|
| `inputs_ref` | `a922a6c31bd28843a9fcaec3ee0d0241b9eedbae83766eec5d59e5994a78f1f9` |
| `freeze_manifest_sha256` | `2cb47b7c98051a9bdd7f160056577d943576eb98c844f2032f9c0508397a2521` |

The external freeze manifest is recorded as 33,791,012 bytes.

The raw journal file digest and the journal head digest are intentionally different. The former commits the complete serialized journal. The latter commits its terminal transition and predecessor chain.

### 4.2 Authority

The authority contains exactly the two registered role keys.

```json
{
  "eval": null,
  "freeze": "3be3a0bea4780247345a76b427560767fcce9f1288434679449e8d329b2893fa"
}
```

The freeze grant is canonical, authorized, offline, restricted to the freeze role and bound to all five panels. Conditional LamaH inclusion is explicit. The initial journal predecessor is null.

**Evaluation authority is strictly absent.**

### 4.3 Chronology

| Event | Timestamp UTC |
|---|---|
| Grant issued | 2026-12-31 04:48:07.981776 |
| Freeze started | 2026-12-31 04:56:20.950974 |
| Ready transition committed | 2026-12-31 04:56:20.951083 |
| Physical isolation verified | 2026-12-31 04:56:20.973589 |
| Freeze ended and committed | 2026-12-31 15:58:27.587657 |
| Completed transition committed | 2026-12-31 15:58:27.587942 |
| Grant expires | 2027-01-02 04:48:07.981776 |

The required ordering holds exactly. Freeze duration was **11 hours, 2 minutes and 6.636683 seconds**, within the 48-hour grant.

### 4.4 Physical isolation

`physical_isolation_receipt.json`, line 1, records:

- `strict_posix_isolation = true`
- `euid = 1000`
- `process_id = 1000389`
- `host = erzhu419-Super-Server`
- `role = freeze`
- `can_read_outcomes = false`

The authorized file set equals the independently constructed expected set exactly.

| Authorized object | Count |
|---|---:|
| `stage3b.json` | 1 |
| DEV `meta.npz` | 5 |
| DEV `train.npz` | 5 |
| `val.npz` | 0 |
| Evaluation observations | 0 |
| Unexpected files | 0 |
| **Total** | **11** |

The compact verification records preserve `0555` stage-directory permissions and `0444` custody documents, manifests, receipts and frozen NPZ archives.

**Implementation evidence**

- `phase2d_tier2_hydrology_custody.py`, lines 94–177, 194–235, 252–286, 331–375, 426–524 and 547–562.
- `phase2d_tier2_hydrology_runner.py`, lines 287–327, 482–551 and 562–599.
- Both freeze summaries, lines 3–86.

## 5. Qualification against Round 15 §6

**PASS**

The governing requirements are recorded in `Round15_TierW_Ruling.md`, lines 116–125.

The qualification receipt identifies the exact requested SHA, a clean checkout and the same environment subsequently used by production.

| Qualification property | Verified result |
|---|---|
| Platform | Linux, non-root UID 1000 |
| Python | 3.10.14 |
| NumPy | 2.1.3 |
| SciPy | 1.13.1 |
| NetworkX | 3.4.2 |
| CLI and test invocations | 5/5 exit 0 |
| Native test suite | 149 passed, 0 skipped, 0 failed |
| Validation archives opened | 0 |
| Tier 2/3 data accessed | `false` |
| Synthetic primary targets scored | 72/72 |
| Synthetic secondary targets | 108 |
| Synthetic G3 actions | 3,780 |
| Synthetic repeated block queries | 90,720 |
| Synthetic usable bootstrap replicates | 1,000 |
| Qualification duration | 6,814.34 seconds |
| Qualification peak RSS | 1,092.83 MB |

The synthetic rehearsal correctly retains its adverse topology and predictive-advantage results. Its 229 escalated declarations belong to the synthetic rehearsal.

The representative full-freeze resource measurements also reconcile.

| Synthetic dimensions | Freeze and archive time | Peak RSS |
|---|---:|---:|
| 617 sites × 1,461 days | 52.36 s | 284.62 MB |
| 2,508 sites × 1,461 days | 1,426.98 s | 1,092.83 MB |

The independent protocol-closure certification identifies the same SHA and zero open P0/P1 findings. The eight-file implementation amendment is independently recoverable from Git.

**Evidence:** `r16_gpu2_qualification_final_receipt.json`, lines 2–75 and 950–969.

### 5.1 CONUS HUC-2 crosswalk

**PASS — 7,780/7,780**

I recomputed the canonical mapping digest, verified all 18 valid HUC-2 codes, reconciled the complete histogram and applied the project's alias-aware physical-station validation.

| Crosswalk commitment | SHA-256 |
|---|---|
| Complete JSON file | `22ff678a30618d944ebb10d8323bf928c882502ade8dc1c710c3508e9849a66d` |
| Canonical station mapping | `b33fb8e8007f46899b07dc7482d6a2c7ef3098946d7694fc90edbb040bd1f1a3` |
| Original CONUS DEV metadata | `87dc70f77d556609b37a1d5e92053399f74c6fcd61c404aa237436282f544cf6` |

All 18 source-file commitments are recorded. The canonical mapping agrees with qualification and both production summaries.

I additionally reconstructed all three ordered USGS roster commitments directly from the crosswalk.

| Roster | Gauges | Independently reproduced SHA-256 |
|---|---:|---|
| CONUS | 7,780 | `fd7640e14387a0e92598e2483055925bf83bb450bfc297b8d0117c829b117dd2` |
| HUC05 | 617 | `1b0c57826affd2cc38c3cb0272b504c703fe9192301ae8f8cd3fcf83a086c6a6` |
| Mississippi | 2,508 | `7befe0f43a7a5b11c3c92e6805fdd1a6eec7c0075ffb66e534c54dd8758fc954` |

The Mississippi reconstruction uses HUC-2 groups 05, 06, 07, 08, 10 and 11. HUC05 requires the registered station-prefix normalization.

**Evidence:** crosswalk lines 2–7900, qualification lines 76–103, `phase2d_tier2_hydrology_spec.py` lines 275–317.

### 5.2 R1 qualification-to-production identity

**PASS — 100/100 exact digest matches**

I compared the complete seed-keyed SHA-256 maps for seeds `20261231` through `20261255`, including exact seed coverage, uniqueness, turnover and summary statistics.

| Routed geometry | R1 ≥80% | Minimum turnover | Maximum turnover | Exact hashes | Fresh-process matches |
|---|---:|---:|---:|---:|---:|
| CONUS | 25/25 | 87.614610% | 88.711859% | 25/25 | 25/25 |
| Mississippi | 25/25 | 97.406340% | 97.941540% | 25/25 | 25/25 |
| HUC05 | 25/25 | 98.357964% | 99.507389% | 25/25 | 25/25 |
| LamaH-CE | 25/25 | 93.107618% | 96.493349% | 25/25 | 25/25 |
| **Total** | **100/100** | | | **100/100** | **100/100** |

All four routed panels report verified invariants, DAG status, 24 directed cells and ready status. Each has 25 distinct adjacency digests and 300 between-seed overlap comparisons.

The proposal counts agree with 40 times the eligible component-edge count. Turnover includes immutable edges. The independently reconstructed minimum, median, mean and maximum agree with the production summaries.

Hub’Eau correctly records `unavailable_no_routing`.

The descriptive two-bin sensitivity preserves the expected adverse evidence.

| Geometry | Two-bin ≥50% | Disposition |
|---|---:|---|
| CONUS | 0/25 | Unresolved |
| Mississippi | 0/25 | Unresolved |
| HUC05 | 25/25 | Available |
| LamaH-CE | 0/25 | Unresolved |

These results conform to preregistration line 75. They do not alter the primary R1 qualification.

**Evidence:** qualification seed maps starting at lines 157, 319, 481 and 653, fresh-process results at lines 764–772, executive seed maps starting at lines 793, 1192, 1581 and 1965, specification lines 206–210.

### 5.3 Real DEV LamaH projection

**PASS**

The standalone redaction receipt is identical to its copies in qualification, the executive summary and the audit summary.

| Object | SHA-256 |
|---|---|
| Original DEV metadata | `49843743e9f6092b2d8a00f5d87e02a1ed8cda2cb289e302198203ba04c2ae91` |
| Original DEV training archive | `1413d634f9634df897e6df59ead27e8c1fa35f376b6ab222d46dc8df3f317bd0` |
| Sanitized metadata | `ff7a41c43f08845a4d2a9a1426a64ccdef8edd80575af132e0fe7258cdfe9d64` |
| Preserved canonical metadata | `d8a5a3132d595da463a9e98e6283b707e7f67521f5234d8ed517ccc67ee01604` |
| Projection receipt | `cebe3588e7b4c1151d01c12762e689d8ef2fa8eef8df028d90836454ae093933` |

All 18 non-metadata member digests match the qualification member audit exactly, including recorded shapes and dtypes. The retained metadata contains 18 keys, including drainage areas. The retained roster has 874 gauges.

Exactly two keys were removed.

```json
["degimpact", "degimpact_policy"]
```

After excluding `removed_keys`, a case-insensitive search of both complete summaries finds **zero residual occurrences** of `degimpact`.

The static clearance verifier also confirms 230/230 negative post-cutoff payload-parse markers, 75 inventory-only members and zero archive access.

**Evidence:** qualification lines 773–949, standalone redaction receipt line 1, both summaries lines 56–84, `phase2d_tier2_hydrology_spec.py` lines 173–273, runner lines 499–532.

## 6. Frozen scientific payload

### 6.1 Nested USGS roster

**PASS**

I reconstructed the scheduled 731-day calendars from the independently reproduced station rosters and ran the project's nested reconciliation function. The complete result equals `nested_roster`.

| Panel | Gauges | Gauge-dates | Unique contribution |
|---|---:|---:|---:|
| CONUS | 7,780 | 5,687,180 | 5,687,180 |
| HUC05 | 617 | 451,027 | 0 |
| Mississippi | 2,508 | 1,833,348 | 0 |

| Aggregate | Verified count |
|---|---:|
| Nominal gauge-dates | 7,971,555 |
| Duplicate gauge-dates | 2,284,375 |
| Unique gauge-dates | 5,687,180 |
| Primary gauge-dates | 5,687,180 |
| Unique gauges | 7,780 |

The pairwise shared-gauge counts are 617 for CONUS–HUC05, 2,508 for CONUS–Mississippi and 617 for HUC05–Mississippi.

The two nested panels provide sensitivity analyses without enlarging the independent US primary population.

**Evidence:** both summaries lines 87–139, specification implementation lines 320–366.

### 6.2 Level-1 predictions

**PASS — 180/180**

All five panel rosters, candidate capacities, held counts, chronological selection stops and three rotations reconcile.

| Panel | Sites | Candidates | Held | Predictions | Role |
|---|---:|---:|---:|---:|---|
| Hub’Eau | 2,273 | 2,045 | 228 | 36 | Primary |
| CONUS | 7,780 | 7,002 | 778 | 36 | Primary |
| LamaH-CE | 874 | 786 | 88 | 36 | Conditional secondary |
| HUC05 | 617 | 555 | 62 | 36 | Nested sensitivity |
| Mississippi | 2,508 | 2,257 | 251 | 36 | Nested sensitivity |

Every panel contains the exact Cartesian product of three rotations, three placements, two services and two tolerance ratios.

- **72 primary and 108 secondary targets.**
- All five parent headers carry the exact Stage 3B scientific freeze SHA-256.
- All five carry `level1_train_informed_transfer`.
- All 180 absolute tolerances equal the recorded ratio multiplied by the corresponding training scale.
- All 1,800 model summaries contain finite no-hit probabilities within `[0,1]`.
- Every model has 12 positive budget bins plus the no-hit category.

The observed no-hit probability range across all models is `0.00000002–0.99550263`. For Path A it is `0.00007154–0.98126310`.

#### Interval integrity

| Central 90% interval | All models | Path A |
|---|---:|---:|
| Both endpoints finite | 630 | 81 |
| Upper endpoint open | 1,047 | 72 |
| Both endpoints open | 123 | 27 |
| **Total** | **1,800** | **180** |

Every finite endpoint is ordered and belongs to the appropriate positive budget grid. The 1,170 open upper endpoints and 123 open lower endpoints agree with their no-hit probabilities and the discrete censoring convention.

The small standardized-scale deviations from unity are ordinary floating-point effects, with maximum deviation `2.22 × 10⁻¹⁶`. All recorded absolute tolerances remain exactly consistent.

**Evidence:** audit summary lines 2025–20396, preregistration lines 47–55, `phase2d_adapter.py` lines 26–43 and 168–173, runner lines 330–372.

### 6.3 G3 ledger and independent action-vector reconstruction

**PASS — 3,780/3,780**

I independently indexed every action by panel, rotation, method, placement and ratio. I reconstructed all declared and abstained actions, escalation flags, count records and effective-budget comparisons.

| Production ledger quantity | Verified |
|---|---:|
| Panels | 5 |
| Rotations per panel | 3 |
| Methods | 7 |
| Queries per method and rotation | 36 |
| Total action rows | 3,780 |
| Ordinary declarations | 1,649 |
| Escalated declarations | 1,139 |
| Total declarations | 2,788 |
| Abstentions | 992 |
| Reconciled action-count records | 105/105 |
| Recomputed comparator records | 30/30 |
| Equal declaration-count pairs | 18/30 |
| Identical effective-budget vectors | 6/30 |

All 992 abstentions correctly omit their effective budget, selected raw RMSE and upper-bound RMSE. All declared selections use valid budgets and satisfy their recorded upper-bound constraint.

The production ledger is distinct from the earlier synthetic rehearsal.

#### Complete structural diagnostic

Each cell gives the number of differing queries out of 36 between Option B and calibrated LW / historical D1 replay, respectively.

| Panel | Rotation 0 | Rotation 1 | Rotation 2 |
|---|---:|---:|---:|
| Hub’Eau | **0 / 3** | 5 / 15 | 3 / 19 |
| CONUS | **2 / 9** | 0 / 12 | 1 / 6 |
| LamaH-CE | 0 / 29 | 1 / 27 | 0 / 21 |
| HUC05 | 0 / 11 | 0 / 9 | 1 / 7 |
| Mississippi | 3 / 13 | 2 / 13 | 1 / 9 |

Every independently reconstructed comparison equals the stored diagnostic, including the structural-impossibility Boolean.

**Hub’Eau rotation 0**

Option B and calibrated LW both contain seven escalated declarations and 29 abstentions. Their complete effective-budget vectors coincide.

```json
{
  "identical_effective_budget_vector": true,
  "n_differing_queries": 0,
  "n_queries": 36,
  "positive_success_gain_structurally_impossible": true
}
```

**CONUS rotation 0**

The two differences against calibrated LW are independently identifiable in the ledger.

| Placement | Ratio | Option B | Calibrated LW |
|---|---:|---:|---:|
| MI | 0.25 | 700 | Abstain |
| Random | 0.35 | 700 | 350 |

The historical D1 replay comparison differs on nine queries.

**Scientific consequence.** The preregistered joint primary G3 success claim is already structurally impossible. Hub’Eau cannot achieve the required positive success-coverage improvement of 0.02 over calibrated LW when both policies make identical effective decisions on every query. If the comparison is infeasible, the registered service claim also fails.

This is a valid pre-discovery adverse result. It does not invalidate the freeze or determine the scaling and directed-mechanism outcomes.

The Git, grant, qualification and production evidence all retain the same specification, code and thresholds. I found no evidence of retuning or post-hoc protocol modification.

**Evidence**

- Audit summary lines 20397–73329.
- Hub’Eau diagnostic lines 272–285.
- CONUS diagnostic lines 991–1004.
- CONUS differing rows at lines 42285–42298, 42481–42494, 44301–44314 and 44497–44510.
- Preregistration lines 103–113.
- `phase2d_tier2_hydrology_harness.py`, lines 71–104, 229–248 and 279–298.
- Runner lines 460–474.

## 7. Summary consistency and binary commitments

**PASS with one minor reporting finding**

The executive and audit summaries agree exactly on all four shared sections: custody, nested roster, totals and panel records.

| Compact artifact | Bytes | SHA-256 |
|---|---:|---|
| Qualification receipt | 43,154 | `494b226aedfd2ffbaf056d7701578d6f07b54ae9916def19df2e35a900ff8cbc` |
| Executive summary | 68,093 | `44b8ea06dcc5f90d7b9259ae8f6f97e266e28b29e3cd7a3ccdec4729cca6024a` |
| Audit summary | 2,087,099 | `91eae623f5daab21480bbea9fdac271ff0cfdc6cf9a79ced7459dd9275122d5f` |

The five recorded frozen binary archive commitments reconcile to exactly **1,522,877,367 bytes**.

| Panel | Bytes | Recorded arrays SHA-256 |
|---|---:|---|
| Hub’Eau | 41,626,621 | `5d8d46568530bed5de582a14c04e5859489af68dfc3f11bf1c3d5e6f440304f0` |
| LamaH-CE | 17,498,395 | `ca3d0fb09c58fd53be5be7837bfbe28c3409e8cfc399a92e322c55ee3dd2955f` |
| CONUS | 1,315,662,093 | `0c442b0b387d95608e1e0e301292addec0b762b31e4c9bd9fd3683d99914679a` |
| HUC05 | 9,477,855 | `c7f352f6aa96a0ccbbb27f0ad82a8983f403f52da409b63a223fb474e0cbcc53` |
| Mississippi | 138,612,403 | `f9047221bba9b290d7872958b4570bb95f53e6c860b4d00ab5db3020e44e26dd` |

Strict JSON parsing and recursive numeric inspection found zero duplicate keys, nonfinite numbers, NaN-like strings or unexplained missing action and interval values.

The three null regulation-kind fields are consistent with the freeze representation. The harness assigns the final LamaH exclusion label during subsequent strata reporting.

### P2-01 — Missing panel forecast digest in compact summaries

**OPEN — cosmetic reporting issue**

Both summaries contain `freeze_digest: null` for all five panel-level prediction headers, at lines 189, 509, 908, 1297 and 1681.

The production adapter returns the field `freeze_sha256` in `phase2d_adapter.py`, lines 168–173. The full forecast verifier reads `freeze_sha256` in `scaling_protocol.py`, lines 1145–1154. The evaluation runner requires that verification before reservation at lines 609–619.

The compact field therefore prevents direct inspection of the five individual forecast commitments from these summaries. The independently verified joint manifest commitment remains intact.

The appropriate correction is to expose the existing committed `freeze_sha256` values in the verification extract. No forecast regeneration, recalibration or production refreeze is warranted.

## 8. Verification boundaries and authorization decision

This audit used the named local evidence, protected historical commitment records, pinned implementation and local Scheduleurm task records. Scheduleurm MCP inspection was unavailable in this session, so the four job identities and exits were independently checked against its local queue.

The following boundaries govern the verdict.

- **External artifacts.** The complete input manifest, 33.8 MB freeze manifest and binary operands remain external. Their recorded links and the successful `t51208` verification reconcile. I did not independently rehash those remote bytes or regenerate the full probability distributions.
- **LamaH.** The 18-member byte-preservation evidence reconciles exactly across the supplied receipts. The original and staged NPZ archives were not reopened.
- **Repository exposure.** Git metadata covers 5,290 tracked entries. No registered evaluation payload was identified in the tracked tree, index or nonignored Round 16 additions. A universal absence claim covering ignored storage would require inspecting locations excluded by the read-only exposure instructions. The affirmative sealed-boundary verdict rests on the authorized custody and repository evidence.
- **Packaging.** The named Round 16 evidence remains untracked locally. Preserve those files explicitly when assembling the Tier-W dossier.

No files were modified. No jobs were submitted, restarted or requeued. No Tier 2 or Tier 3 evaluation directory was entered, and no evaluation payload was opened or downloaded.

**Final decision:** the completed DEV-only joint freeze satisfies the zero-P0 and zero-P1 Tier-L requirement. Proceed to independent Tier-W freeze verification while preserving the observed G3 structural negative and the three unresolved two-bin sensitivities. A separate affirmative authorization remains necessary before Tier 2B discovery.

```text
TIER1_FREEZE_VERDICT: PASS_ZERO_P0_ZERO_P1
OPEN_P0_COUNT: 0
OPEN_P1_COUNT: 0
OPEN_P2_COUNT: 1
CUSTODY_CHAIN_VERIFIED: YES
EVAL_AUTHORITY_STRICTLY_NULL: YES
SEALED_DATA_BOUNDARY_INTACT: YES
R1_100_OF_100_HASH_MATCH: YES
G3_PRE_DISCOVERY_DIAGNOSTIC_VERIFIED: YES
IMMUTABLE_FILES_UNTOUCHED: YES
```