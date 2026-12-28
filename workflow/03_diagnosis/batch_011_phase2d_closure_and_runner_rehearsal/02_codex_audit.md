# Round 11 — Tier-L Forensic Ground-Truth Audit

**Verdict: `PASS_NO_P0`**

All five original Tier-W counterexample groups are resolved. Both synthetic verdict reversals are eliminated. The archived Linux rehearsal and production adapter parity receipts are consistent with the audited implementation.

**One important runner-custody issue and two minor issues remain open. Data access remains sealed.**

| Audit item | Result |
|---|---|
| Audited HEAD | `f596c2575b9dc54c454cbe6a9ef19f71d5df6f32` |
| Linux rehearsal commit | `864ca80f3a3154f91f986bc75d2458d59e22d5e9` |
| Frozen scientific files | 16/16 unchanged in Git |
| Production adapter | Byte-identical |
| Historical archive | 497/497 tracked files unchanged in Git |
| Local pytest | **459 passed** |
| Archived Linux pytest | **461 passed** |
| Production adapter maximum error | **0.0** |
| Independent spatial-null trials | **25/25 passed** |
| Open findings | **P0 = 0, P1 = 1, P2 = 2** |

The audit was performed read-only. No repository files were modified, no external datasets were downloaded, no real `val.npz` files were opened, and no remote jobs were submitted.

---

## 1. Open forensic findings

### P1 — Physical train/evaluation isolation remains unverified

**Evidence**

- [phase2d_runner.py:100–107](sensingcompress/v2/phase2d_runner.py#L100) assigns `can_read_outcomes` directly from the requested role.
- [phase2d_runner.py:328–352](sensingcompress/v2/phase2d_runner.py#L328) validates the contents of the supplied stage directory.
- [test_v2_phase2d_runner_rehearsal.py:173–199](tests/test_v2_phase2d_runner_rehearsal.py#L173) creates both training and evaluation directories under the same temporary parent before launching training.
- The subprocess invocation does not establish separate filesystem permissions or demonstrate that the training process cannot list or read the evaluation directory.

The rehearsal establishes process separation, stage-specific input validation and hidden-future invariance. It does not establish the physical permission separation required by the [preregistration, lines 101–103](docs/phase2d_e1_australia_preregistration_v1.md#L101).

The journal also records the authorization timestamp as both `first_outcome_access_at` and `score_start`. Actual scoring begins later, as separately recorded by `scoring_started_at`.

**Required closure:** Demonstrate denied evaluation-directory access from the training execution context using synthetic files, with the corresponding permission evidence retained before authorizing real acquisition.

No actual outcome exposure was observed.

### P2 — Final-year ancillary rows can bypass epoch-coordinate reconciliation

[phase2d_runner.py:187–195](sensingcompress/v2/phase2d_runner.py#L187) filters station-year rows after the final 21:00 UTC tick before [phase2d_e1_harness.py:217–227](sensingcompress/v2/phase2d_e1_harness.py#L217) checks their coordinates against the registered epoch.

I reproduced this using in-memory PSV inputs with valid byte digests, complete provenance columns, missing measurements and longitude 145° against a registered longitude of 132°.

```text
train 2021-12-31T21:00:00Z ValueError: Report coordinates disagree with registered physical epoch; relocation reconciliation required
train 2021-12-31T22:00:00Z aligned {}
eval 2024-12-31T21:00:00Z ValueError: Report coordinates disagree with registered physical epoch; relocation reconciliation required
eval 2024-12-31T22:00:00Z aligned {}
```

These annual-tail rows cannot enter scoring. The exception concerns the stated completeness of raw ancillary-row verification.

**Required closure:** Apply epoch-coordinate reconciliation before discarding these rows, or explicitly restrict that guarantee to the alignment interval.

### P2 — Two reported spatial deletions remove no held targets

The spatial sensitivity calculation enumerates cells occupied by the entire cohort, while deleting only held targets.

Independent reconstruction of the 300-site rehearsal geometry produced:

```text
sites 300 held 90 cells 15 effective deletions 13 unchanged [(25, -7), (28, -7)]
```

See [phase2d_e1_harness.py:1318–1345](sensingcompress/v2/phase2d_e1_harness.py#L1318).

The reported 15 spatial entries therefore contain 13 effective deletion experiments and two unchanged evaluations. This does not affect the primary decision or bootstrap intervals.

**Required closure:** Report the number of held targets removed per cell and distinguish unchanged entries.

---

## 2. Check 1 — Frozen scientific and historical integrity

**PASS.** I compared the named baseline commits against the current checkout using Git diffs and separately compared the underlying file contents.

### Exact command outputs

```text
745e96da base 16 index 16 same paths True git diff bytes 0
raw identical 5 CRLF-only 11
80c9343b base 1 index 1 same paths True git diff bytes 0
raw identical 1 CRLF-only 0
54aef870 base 497 index 497 same paths True git diff bytes 0
batches [27, 46, 54, 71, 76, 45, 74, 47, 31, 26]
remote ref 864ca80f3a3154f91f986bc75d2458d59e22d5e9
remote to checkout code/test diff bytes 0
```

Independent historical blob comparison:

```text
54aef870 raw identical 442 CRLF-only 55 other 0
```

Commit-history verification:

```text
git history commits after baseline by group
745e96da 0
80c9343b 0
54aef870 0
```

The Windows checkout contains CRLF conversions in 11 scientific files and 55 historical files. All differences disappear under Git's normal line-ending conversion. Literal raw working-tree byte equality holds for the adapter.

The adapter also matches its original Round 10 Tier-W SHA-256 pin.

```text
adapter LF SHA256 0f894804faacfe36f8d23ed9e1ef799cb3de0316349ce5c94e000a93d449a023
```

Four pre-existing untracked files occur under batches 008–010. They are excluded from the requested tracked-file immutability claim.

---

## 3. Check 2 — Direct Tier-W counterexample reproduction

I extracted the original synthetic constructions from [Round10_TierW_Checks.py](workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/web_attachments/Round10_TierW_Checks.py) and exercised the current interfaces with their required commitments.

### R11-P1-01 — Registry and release journal

**PASS — original counterexamples closed.**

[Registry implementation](sensingcompress/v2/phase2d_registry.py#L76)

Exact independent probe output:

```text
USGS ValueError: Duplicate station ID or physical alias
LamaH strict ValueError: Unapproved purpose for window
LamaH opted in conditional_confirmation
2030 ValueError: Registry digest mismatch
2018 2021 training
2022-2024 ValueError: Unregistered training product, roster or local or UTC interval
2018-2024 ValueError: Unregistered training product, roster or local or UTC interval
webtris_uk_2024_04_01_to_2024_06_30 ['2024-04-01T00:00:00Z', '2024-06-30T23:00:00Z'] 8732
pems_d4_2026_05_11_to_2026_05_31 ['2026-05-11T08:00:00Z', '2026-06-01T00:00:00Z'] 5952
```

The traffic windows correctly implement the intersection of provider-local and UTC calendar eligibility. Requests at the exclusive upper endpoints were rejected.

#### Release chronology and digest linkage

```text
Tier-W original ValueError: Missing or invalid unit_id
train only / multi / equality endpoints True True True
stop True
stop + eval ValueError: Evaluation requires a completed training process for the same unit
eval forecast_sha256 ValueError: Training and evaluation differ on forecast_sha256
attestation forecast_sha256 ValueError: Training and evaluation differ on forecast_sha256
eval freeze_receipt_sha256 ValueError: Training and evaluation differ on freeze_receipt_sha256
attestation freeze_receipt_sha256 ValueError: Training and evaluation differ on freeze_receipt_sha256
end > freeze ValueError: Training must finish before freeze commitment
attest < freeze ValueError: Attestation must follow freeze and precede outcome access and scoring
attest = first access ValueError: Attestation must follow freeze and precede outcome access and scoring
first access > score ValueError: Attestation must follow freeze and precede outcome access and scoring
technical recovery True
ready -> completed True
replay ValueError: Only logged byte-identical technical recovery is permitted
```

The required temporal inequality is enforced, including its permitted equality boundaries.

#### Journal transitions

An independent in-memory journal exercise reproduced the following:

```text
stale ValueError: Stale prior_journal_sha256
infeasible -> eval ValueError: Evaluation requires a completed training process for the same unit
competing eval ValueError: Only logged byte-identical technical recovery is permitted
changed recovery input ValueError: Only logged byte-identical technical recovery is permitted
replay ValueError: Only logged byte-identical technical recovery is permitted
journal 8 transitions [('a', 'completed'), ('x', 'infeasible_insufficient_common_sites'), ('b', 'failed'), ('c', 'completed')]
changed history ValueError: Broken release journal chain
```

The local pytest suite additionally exercised actual competing processes. The journal uses exclusive file creation, stale-head comparison, chained commitments, `fsync` and atomic replacement.

### R11-P1-02 — GHCNh raw schema and duplicate reconciliation

**PASS — all original counterexamples rejected.** The annual-tail exception is recorded separately as P2.

[Normalization and alignment implementation](sensingcompress/v2/phase2d_e1_harness.py#L111)

```text
alias ValueError: Conflicting co-present GHCNh metadata aliases
absent columns rejected 15
QC=3 ValueError: Conflicting duplicate report
Source_Station_ID ValueError: Conflicting duplicate report
ancillary either order skips True [1000.0, -5.0, 5.0]
ancillary location ValueError: Report coordinates disagree with registered physical epoch; relocation reconciliation required
ancillary platform ValueError: Prohibited GHCNh report type FM18
```

All 15 provenance-column omissions were tested independently. The conflicting raw temperatures and differing source-station identifiers were rejected in both input orders.

Additional in-memory format checks produced:

```text
psv annual tail [1000.0, -5.0, 5.0]
psv raw duplicate ValueError: Conflicting duplicate report
psv mixed ValueError: Station or timestamp outside authorized station-year
parquet annual tail [1000.0, -5.0, 5.0]
parquet raw duplicate ValueError: Conflicting duplicate report
parquet mixed ValueError: Station or timestamp outside authorized station-year
naive Parquet ValueError: Expected an explicit UTC report timestamp
```

### R11-P1-03 — Common zero-anchor and external forecast binding

**PASS — Tier-W verdict reversal eliminated.**

[Level-1 implementation](sensingcompress/v2/phase2d_e1_harness.py#L1035)

The original adverse synthetic forecast remains an engineering failure with all 108 predictions scored.

```text
L1 missing ValueError: Level 1 forecast requires a 64-hex SHA-256
L1 wrong ValueError: freeze_sha256 does not match expected_freeze_sha256
L1 108 False {'path_a': [0.8670355180081833, 0.06499988888894424], 'null_const_frac': [0.6931471805599448, 0.25], 'null_size_only_hazard_matched_reg': [0.6931471805599448, 0.25]}
L1 0.1 ValueError: Inconsistent zero-anchor error across placements
L1 target_mask_sha256 ValueError: Inconsistent target mask or baseline scale across placements
L1 baseline_scale ValueError: Missing Level 1 observations or inconsistent decoder or baseline scale
L1/L2 scored [(36, 36), (36, 36), (30, 30)]
```

The original manipulation that changed 108 scored targets into 102 and reversed the verdict now fails validation.

**P2-01 is incorporated.** The descriptive Level-2 prior shares the positive-grid scoring population with Level 1. Its scores do not participate in the registered Path A decision.

### R11-P1-04 — G3 realized budgets and manifest binding

**PASS — Tier-W verdict reversal eliminated.**

[G3 validation implementation](sensingcompress/v2/phase2d_e1_harness.py#L831)

```text
G3 max 189 324 3888 False
G3 max 210 ValueError: G3 requires the canonical capacity-capped budget grid
G3 fields / windows per field / ValueErrors 3 38 1710
```

The valid capacity-based grid retains the original adverse result of 324 false-feasible declarations among 3,888 declarations, or **8.33%**.

The independent block-level exercise tested all three fields and every one of the 38 windows. All 1,710 missing-field and specified metadata-mutation cases raised `ValueError`.

This includes the 36 full blocks, the partial period and the full-horizon shift assessment.

One interface distinction matters for interpretation. The standalone G3 reducer validates the syntax of the realized target-mask digest. The runner derives that digest from actual held-site availability and checks residual-mask equality during construction. The frozen forecast cannot independently predict future observation availability.

### R11-P1-05 — Spatial coherence, G4 intersections and rotation weights

**PASS — scientific counterexamples closed.**

The original 40-site ring example was reproduced:

```text
ring 2 20 unresolved_insufficient_mixing None
G4 4/2 ValueError: Reported installed_losses disagrees with scenario intersection
```

The historical unconstrained utility still produces the original 2-to-20 distance change. The conduit-specific constrained utility returns an unresolved result without fallback.

The meteorological null is now explicitly defined as `spatial_coherence_excess`. This is consistent across the [specification](configs/phase2d_e1_australia_spec.json), [preregistration](docs/phase2d_e1_australia_preregistration_v1.md#L66) and [runner](sensingcompress/v2/phase2d_runner.py#L475).

#### Independent 300-site spatial verification

Using the rehearsal coordinates in the runner's actual farthest-first order:

```text
300-site mixed, degree, components, exact weights 25 min mean max 0.9597014925373134 0.9690149253731342 0.9813432835820896
```

| Property | Verified result |
|---|---:|
| Seeds | 25/25 |
| Minimum changed-edge fraction | 95.9701% |
| Mean changed-edge fraction | 96.9015% |
| Maximum changed-edge fraction | 98.1343% |
| Degree sequences preserved | 25/25 |
| Connected components preserved | 25/25 |
| Exact edge-weight multisets preserved | 25/25 |
| Unmixed fallback | None |

The scientific explanation correctly limits the 23% distance-constrained mixing observation to the synthetic layouts. It distinguishes geographic coherence from non-distance conduit topology.

#### G4 and rotation aggregation

The evaluator regenerates the 900 scenarios per field and reconstructs all 1,800 installed-loss cells by exact set intersection.

```text
G2 equal_across_rotations LW_only_P2 [1.0166666666666666, 1.0166666666666668, 1.0166666666666666]
G4 equal_across_rotations 0.01 0.02 True
```

The equal-rotation weighting and training/evaluation scenario separation are implemented.

**P2-02 is incorporated.** The preregistration explicitly identifies the modern NOAA GHCNh v1.1.0 retrieval vintage, historical post-integration QC, the limits of as-issued availability claims, bootstrap unresolved counts and fixed objects during spatial deletion.

---

## 4. Check 3 — Runner custody and Linux verification receipts

### 4.1 Sealed runner behavior

Both CLI roles were exercised with syntactically complete non-rehearsal arguments and unavailable input paths. Input-reading and journal-construction functions were instrumented to fail on premature invocation.

```text
train ValueError: PHASE2D_DATA_ACCESS: SEALED
eval ValueError: PHASE2D_DATA_ACCESS: SEALED
```

Additional synthetic input and external freeze probes:

```text
train manifest [('AS000000001', 2018)]
real flag ValueError: Wrong input manifest, vintage, units, synthetic status or role
future file ValueError: Unregistered station, duplicate object or mixed station-year extent
external binding True
manifest ValueError: Frozen manifest bytes changed
receipt ValueError: External freeze receipt mismatch
```

The following controls are implemented correctly.

- Registry, specification and document commitment checks.
- Stage-specific CLI arguments and synthetic-mode restrictions.
- Station-year filename, raw-byte SHA-256, timestamp and unit validation.
- External forecast and receipt verification before evaluation access.
- Atomic journal reservation and stale-head rejection.
- Completed-evaluation replay denial and restricted technical recovery.

The physical permission issue remains open as described in Section 1. Rehearsal mode also checks the supplied Git HEAD and environment while skipping the production working-tree cleanliness check. Accordingly, the archived commit identity is supported by the receipt and local source comparison.

### 4.2 Local CLI verification

Both commands exited with code 0. Their complete JSON outputs matched the respective archived Linux receipts.

```text
check-registry rc 0 stdout JSON == gpu2 True
check-e1-spec rc 0 stdout JSON == gpu2 True
```

#### `python -B scripts/v2/verify_phase2d_preregistration.py check-registry`

```json
{
  "status": "ok",
  "entry_count": 15,
  "registry_sha256": "cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977",
  "rejected_strict_requests": [
    "lamah_ce_L0_q_2016_2017",
    "webtris_uk_2024_04_01_to_2024_06_30",
    "webtris_uk_2024_03_04_to_2024_03_24",
    "pems_d4_2026_05_11_to_2026_05_31",
    "pems_d4_2026_05_04_to_2026_05_10",
    "epa_us_2023_2024",
    "epa_us_2022",
    "eea_europe_2023_2024",
    "tamu_and_simbench_q4_2016",
    "feederbw_2024_11_to_2025_03"
  ]
}
```

#### `python -B scripts/v2/verify_phase2d_preregistration.py check-e1-spec`

```json
{
  "status": "passed",
  "spec_sha256": "7eb698637c2f44df810aa3b7824a396ba63672bbbbb01e6016864c7b746cccca",
  "document_sha256": "0c878b555dce9751e6a77c4a80c51698ba6d69f8e8b5e8b0505b6e69d23d1903",
  "access": "sealed",
  "upstream_release": "NOAA GHCNh Version 1.1.0 (Updated March 10, 2026)",
  "upstream_release_verified": true,
  "upstream_documentation_sha256": "df5694efdc2d498f006a343165bae65701d14809174b9bed660149bd4fe591b7",
  "companion_documentation_sha256": {
    "ghcnh-columns.pdf": "2eb051a2919be41a57c5c49ae6aa0f077194fe1983417a2e8ba4fbbaf16ea7b5",
    "ghcnh-source-list.pdf": "4f6a18c0b18825f28e72af04cc3a2ac8a26bd7015910798d1a0cee2a114f689d",
    "ghcn-countries.txt": "dfc325c0f89cc6f95e03ed5d4155a78b644ad28b044017c76fcb709df104df7f"
  },
  "synthetic_eligible": 300,
  "synthetic_infeasibility": {
    "status": "infeasible_insufficient_common_sites",
    "eligible_count": 0
  },
  "training_ticks": 11688,
  "evaluation_ticks": 8768
}
```

All four NOAA documentation pins remain unchanged from Round 10. Their consistency was verified offline.

### 4.3 Local pytest

Runtime was Python 3.13.12 with PyArrow 23.0.1, single-threaded BLAS, bytecode disabled, pytest caching disabled and synthetic temporary files outside the repository.

Executed test selection:

```text
python -B -m pytest -q -p no:cacheprovider tests/test_v2_phase2d_registry.py tests/test_v2_phase2d_protocol.py tests/test_v2_stage3c_single_shot.py
```

Exact output:

```text
........................................................................ [ 15%]
........................................................................ [ 31%]
........................................................................ [ 47%]
........................................................................ [ 62%]
........................................................................ [ 78%]
........................................................................ [ 94%]
...........................                                              [100%]
459 passed in 67.35s (0:01:07)
```

**Exit code: 0**

### 4.4 Archived `gpu2` Linux Python 3.10 rehearsal

All five files in the [Round 11 results directory](workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/results/) were inspected.

| Receipt | Verification |
|---|---|
| `check_registry_receipt.json` | Exact local JSON match |
| `check_e1_spec_receipt.json` | Exact local JSON match |
| `stage3b_primary_adapter_parity_receipt_r11.json` | Exact Round 10 production receipt match |
| `linux_py310_full_pytest.txt` | 461 passed |
| `t49960_scheduleurm_summary.json` | Consistent with the local scheduler task record |

The Scheduleurm MCP lookup was unavailable. I independently retrieved the existing task metadata from the local Scheduleurm queue without contacting the remote node.

```text
scheduler t49960 gpu2 done 0 1 972 0 621.9
scheduler matches summary True adapter default True
BLAS environment {'MKL_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1'}
```

The recorded command uses the `csbapr-gpu-py310` interpreter and invokes `verify-adapter` without a synthetic override or alternative expected freeze digest.

#### Archived pytest output

```text
........................................................................ [ 15%]
........................................................................ [ 31%]
........................................................................ [ 46%]
........................................................................ [ 62%]
........................................................................ [ 78%]
........................................................................ [ 93%]
.............................                                            [100%]
461 passed in 616.78s (0:10:16)
```

Independent local collection of the four-file Linux test selection confirmed the two additional tests:

```text
tests/test_v2_phase2d_runner_rehearsal.py::test_299_terminal_stop
tests/test_v2_phase2d_runner_rehearsal.py::test_offline_single_shot_rehearsal
461 tests collected in 4.10s
```

Inspection of [the rehearsal assertions](tests/test_v2_phase2d_runner_rehearsal.py#L142) confirms coverage of:

- The 299-site terminal stop and subsequent evaluation denial.
- The 300-site synthetic Parquet training, external freeze and evaluation lifecycle.
- Byte-identical training artifacts after hidden-future mutation.
- All 25 spatial-null trials meeting the mixing criterion.
- Six resolved directional predictions for both raw and anomaly fields.
- Rejection of stale commitments, premature attestation and altered recovery inputs.
- Successful logged technical recovery and completed-evaluation replay denial.
- All 38 G3 blocks per variable and rotation.

The 461-test result establishes successful execution of these assertions. Resolution of a directional prediction does not imply that the predicted inequality held.

### 4.5 Production adapter parity

Exact archived receipt:

```json
{
  "status": "passed",
  "freeze_sha256": "80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde",
  "n_slices": 12,
  "n_targets": 180,
  "n_models": 10,
  "n_model_target_pairs": 1800,
  "tolerance": 1e-10,
  "max_abs_error": 0.0,
  "max_abs_error_by_field": {
    "log_probabilities": 0.0,
    "probabilities": 0.0,
    "no_hit_probability": 0.0,
    "achievability": 0.0,
    "expected_log_budget": 0.0
  },
  "npz_access": "blocked",
  "npz_files_opened": 0,
  "is_production_primary_freeze": true
}
```

Independent consistency checks:

```text
parity == R10 v2 True primary pin True fields 5 all exact zero True
4 NOAA pins unchanged True
receipt set matches True
pytest stdout 461 passed in 616.78s (0:10:16)
git code ref matches True
```

**The archived default-bound production parity result is confirmed.** The adapter source is byte-identical, and all five reported numerical fields have exactly zero maximum absolute error.

The remote production suite was not downloaded or replayed during this audit.

---

## 5. Check 4 — Sealed-gate integrity

**No evidence of real E1 acquisition or locked-outcome exposure was found.**

The audit searched workspace filenames, including ignored directories, Git history and available ZIP member names for GHCNh station-year files, Australian station inventories, Phase 2D observation artifacts and evaluation outputs.

```text
files 136898 walk errors 0 project matches 0
[]
```

The historical path search returned:

```text
['54aef870..HEAD'] paths 22 data-like []
['--all'] paths 49 data-like []
```

Both non-rehearsal CLI roles independently returned the sealed-access exception before input processing.

The repository status at completion matched the initial status, including the pre-existing workflow state modifications and untracked audit files.

### Evidence limitations

The available repository and scheduler evidence supports the sealed status. It cannot establish that no historical process ever read or temporarily downloaded an object subsequently removed. That absolute historical claim requires independent access records.

The Linux evidence consists of the archived receipts, scheduler metadata and corresponding test assertions. Physical cross-host permission denial remains unverified.

---

## 6. Final disposition

The five original Tier-W counterexamples are closed. The Level-1 and G3 adverse reference outcomes remain preserved, the revised spatial contrast is explicitly preregistered, and the production adapter parity evidence remains intact.

The remaining important condition is physical isolation of the training execution context before any real data release.

```text
AUDIT_VERDICT: PASS_NO_P0
OPEN_P0_COUNT: 0
OPEN_P1_COUNT: 1
OPEN_P2_COUNT: 2

R11_P1_01: CLOSED
R11_P1_02: CLOSED
R11_P1_03: CLOSED
R11_P1_04: CLOSED
R11_P1_05: CLOSED

P2_01: INCORPORATED
P2_02: INCORPORATED

RUNNER_PHYSICAL_ISOLATION: OPEN_P1
ANNUAL_TAIL_COORDINATE_CHECK: OPEN_P2
SPATIAL_DELETION_REPORTING: OPEN_P2

FROZEN_STAGE3B_GIT_DIFF_BYTES: 0
FROZEN_ADAPTER_GIT_DIFF_BYTES: 0
HISTORICAL_ARCHIVE_GIT_DIFF_BYTES: 0
LOCAL_PYTEST: 459 passed in 67.35s (0:01:07)
GPU2_LINUX_PY310_PYTEST: 461 passed in 616.78s (0:10:16)
GPU2_SCHEDULEURM_TASK: t49960
GPU2_EXIT_CODE: 0
PRIMARY_ADAPTER_MAX_ABS_ERROR: 0.0
PRIMARY_ADAPTER_NPZ_FILES_OPENED: 0
SPATIAL_NULL_MIXING: 25/25
REAL_DATA_ACCESS_AUTHORIZED: NO
PHASE2D_DATA_ACCESS: SEALED
```