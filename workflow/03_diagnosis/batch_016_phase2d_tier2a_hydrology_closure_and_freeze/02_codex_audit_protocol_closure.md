# Round 16 — Independent Tier-L Forensic Audit

**Verdict: FAIL_WITH_OPEN_P0_OR_P1**

**The Tier 2A production freeze must remain withheld.** I found zero open P0 defects, two open P1 defects and one P2 reporting defect. The revised M2 predictive endpoint and primary R1 rewiring algorithm satisfy their scientific requirements.

## 1. Open findings

### P1-08 — Directory synchronization failures remain silently accepted

**Severity: P1 · OPEN**

Affected code in [custody.py, lines 175–183](sensingcompress/v2/phase2d_tier2_hydrology_custody.py#L175) and [lines 303–319](sensingcompress/v2/phase2d_tier2_hydrology_custody.py#L303).

The original Round 15 lock-cleanup defect is repaired. The remaining defect concerns durability.

`_sync_directory` suppresses every `OSError`, including genuine filesystem I/O errors. Furthermore, `publish_committed_evaluation` skips directory synchronization when the final filename already exists.

I independently injected `OSError(errno.EIO)` at three synchronization points.

| Injected failure | Observed behavior |
|---|---|
| `score_start` journal directory synchronization | Numerical scoring proceeded |
| Completed journal directory synchronization | Result publication proceeded |
| Final publication directory synchronization | Runner returned `completed` |
| Subsequent publication-only recovery | Zero additional synchronization attempts |

An interrupted publication-directory synchronization produced the same retry omission.

The committed bytes remained readable in these probes. However, the implementation reports success without establishing the required directory durability, and publication-only recovery cannot complete the interrupted synchronization.

**Required correction.** Propagate genuine directory I/O failures, preserve the existing journal-replay protections, and synchronize the publication directory during recovery even when the verified final file already exists. Exercise both interrupted synchronization and genuine `EIO` separately.

### W-P1-10 — Conflicting original USGS QC information survives reconciliation

**Severity: P1 · OPEN**

Affected code in [spec.py, lines 591–605](sensingcompress/v2/phase2d_tier2_hydrology_spec.py#L591) and [lines 688–699](sensingcompress/v2/phase2d_tier2_hydrology_spec.py#L688).

The [Round 15 ruling, line 100](workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/web_attachments/Round15_TierW_Ruling.md#L100) requires original flags and QC/status agreement per shared gauge-date.

I reproduced the following contradiction through the actual evaluation runner using the artificial staging fixture.

| Gauge 1000 | CONUS and Mississippi | HUC-05 |
|---|---|---|
| 2023-01-01 | Null, Approved, ICE, v1 | Null, Provisional, no flags, v2 |
| 2023-01-02 | Null, Provisional, no flags, v2 | Null, Approved, ICE, v1 |

All other observations agreed. The synthetic manifests and acquisition receipts matched their respective input bytes.

The observed results were:

- Aggregate quality, flag and revision diagnostics were identical.
- Both panels recorded `returned=True`, `mask=False`, `clean_mask=False`.
- All four selected provenance fields contained `-1`.
- `consistency_verified=True` was returned for all 26 shared gauges.
- The runner persisted `score_start` and reached the synthetic scoring function.

The normalizer discards per-date provenance when the supplied value is unusable. The subsequent verifier compares selected provenance only on valid days. The [existing test, lines 1064–1065](tests/test_v2_phase2d_tier2_hydrology.py#L1064), explicitly expects those sentinel values.

This is a reachable discrepancy under the documented null-value contract. It does not demonstrate a numerical scoring difference or a discrepancy in real observations.

**Required correction.** Preserve and compare canonical original QC/status information for returned but unusable gauge-days. Retain the current validity rules and numerical estimand.

### P2-01 — Successful two-bin companions lack a scientific sensitivity result

**Severity: P2 · OPEN**

At [harness.py, lines 689–693](sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L689), the companion adjacency is discarded. The [operator evaluation, lines 878–883](sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L878), subsequently evaluates only the original graph and primary R1 draws.

The synthetic LamaH fixture achieved 25/25 successful companion rewires.

| Spatial retention statistic | Independently calculated |
|---|---:|
| Original symmetric Q1 | 0.121804 |
| Mean primary R1 Q1 | 0.119899 |
| Mean two-bin Q1 | 0.120204 |

The final report contains companion mixing diagnostics but omits the third quantity. The ruling requests a descriptive sensitivity when mixing succeeds.

Retain the successful companion graphs or their necessary operands and report descriptive Q1 comparisons. The primary R1 verdict should remain unchanged.

## 2. Commit provenance and protected baselines

**PASS**

HEAD was verified before and after the audit.

`f65c171c1c21016522afb7f6395bae881850aa3c`

The immediate parent is `8a5ee384f52454b33b2d90e92744fd8663bf633b`.

The complete changed-file manifest matches the eight requested paths exactly.

| Changed file | Added | Removed |
|---|---:|---:|
| `configs/phase2d_tier2_hydrology_spec.json` | 31 | 9 |
| `docs/phase2d_tier2_hydrology_preregistration_v1.md` | 38 | 10 |
| `scripts/v2/verify_phase2d_tier2_hydrology.py` | 28 | 17 |
| `sensingcompress/v2/phase2d_tier2_hydrology_custody.py` | 44 | 18 |
| `sensingcompress/v2/phase2d_tier2_hydrology_harness.py` | 311 | 97 |
| `sensingcompress/v2/phase2d_tier2_hydrology_runner.py` | 49 | 21 |
| `sensingcompress/v2/phase2d_tier2_hydrology_spec.py` | 236 | 74 |
| `tests/test_v2_phase2d_tier2_hydrology.py` | 719 | 25 |
| **Total** | **1,456** | **271** |

All eight working-tree files were byte-identical to their committed Git blobs.

| Protected baseline | Verified diff bytes |
|---|---:|
| Australia E1 at `47bedea2` | 0 |
| Stage 3B at `745e96da` | 0 |
| `phase2d_adapter.py` | 0 |
| `phase2d_registry.py` | 0 |
| Exposure registry | 0 |
| Batches 001–015, covering 614 tracked files | 0 |
| Original LamaH clearance report | 0 |

The only modified tracked paths were `workflow/loop_active.json` and `workflow/loop_state_code.json`. No staged changes existed. Pre-existing untracked workflow sidecars were excluded from the committed evidence.

### Canonical commitments

| Object | Verified SHA-256 |
|---|---|
| Exposure registry | `cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977` |
| Stage 3B scientific freeze | `80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde` |
| Stage 3B archive commitment | `26388a28c938c82a4a6ffb9af866bcf02bfd8e45a8485b7de642dffb89f2ade2` |
| Revised canonical specification | `d870a8ea1e6fe01531ca261609c279197f4ad0905b3b3e1fe7ec6ac7008dea73` |
| Revised preregistration bytes | `2296d49698e04be2b5162d1480dda07c7211849516e3fb6b92b99e89743a34ae` |

All three requested CLI checks exited successfully with code `0`. The regenerated LamaH report exactly matched the archived parsed JSON. All five DEV receipt bindings passed, and `access == "sealed"` remained intact.

All six changed Python files passed `ast.parse(..., feature_version=(3, 10))`.

## 3. P0-01 — M2 predictive endpoint

**CLOSED**

The [endpoint implementation](sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L30) correctly separates topology retention, predictive advantage and their conjunction. Every inspected routed, unrouted, passing and failing result recorded `causal_propagation="not_identified"`.

All six mandatory comparators participate in the decision and paired uncertainty exports.

- `reversed_directed`
- `symmetrized`
- `matched_rewired`
- `covariance_only`
- `common_mode_only`
- `installed_physical_mean`

### Independent counterexamples

| Probe | Observed result |
|---|---|
| Downstream 0.98, symmetric 0.50, remaining controls 1.00 | **False** |
| Different winning services across controls | **False** |
| Missing, zero, negative or non-finite required comparisons | All rejected |
| Exact 1% improvement and 1% deterioration boundary | Accepted |
| No installed observations, held means `[6, -4]` | `[6, 0]` |

The reconstructed Round 15 heterogeneous-climatology `same_flow` fixture produced:

| Metric | Result |
|---|---:|
| Spatial Q1 | 0.992743774 |
| Empirical rank | 1/26 |
| Downstream physical NRMSE | 0.587625158 |
| Installed physical-mean NRMSE | 2.54645 × 10⁻¹⁵ |
| Topology retention | True |
| Predictive advantage | False |
| Conjunction | **False** |

The synchronous graded, IID common-factor, traveling-wave and permuted-wave fixtures retained predictive passes without causal identification. The maximum time-permutation score difference was `1.67 × 10⁻¹⁶`.

All five numerical cases exported paired uncertainty for six controls and two services, with 1,000 usable bootstrap replicates and two basin deletions in the weighted-forest fixture.

An independent missingness calculation reproduced the bootstrap and deletion losses within `8.88 × 10⁻¹⁶`.

### Lag analysis

The [lag implementation](sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L724) passed independent information-availability and missingness probes.

| Property | Verified result |
|---|---|
| Joint ridge label | `contemporaneous_plus_lagged` |
| Joint issue time | `<= t` |
| Joint maximum input index | 730 |
| One-day-ahead issue time | `<= t-1` |
| One-day-ahead maximum input index | 729 |
| Common nuisance predictor | `installed_lag1_mean` |
| Historical held-target input | False |

An independent asymmetric-reachability fixture produced 387 common target-days. Manually calculated upstream, reversed and nuisance losses matched the implementation. Changing the final installed observation affected only the contemporaneous analysis. Changing unscored held-target history had no effect.

## 4. W-P1-09 — Primary R1 rewiring

**CLOSED**

The [primary implementation](sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L479) uses stable component and edge ordering, one seeded RNG stream per draw, and precisely `40*m_c` proposals for every multi-edge component.

An independent 67-vertex weighted-forest reconstruction produced the following results.

| Quantity | Verified result |
|---|---:|
| Seeds | 25/25 |
| Exact independent adjacency matches | 25/25 |
| Exact accepted-swap count matches | 25/25 |
| Proposals per seed | 2,440 |
| Accepted swaps | 1,033–1,109 |
| Original edges including immutable dyad | 62 |
| Changed edges | 50–58 |
| Between-seed pairs | 300 |
| Mean pairwise overlap | 0.1125806452 |
| Prüfer expected retained edges | 7 |
| Expected turnover | 0.88709677 |
| Empirical mean turnover | 0.88645161 |

Independent CSR tampering was rejected, including self-loops, altered degree, changed component membership and cross-component weight exchange. The invariant flags are recomputed from the completed graph.

Adjacency digests, strength changes, geodesic summaries, proposal counts, overlap summaries and tree expectations were verified.

Generation and evaluation correctly enforced the 80% threshold.

| Turnover | Evaluation |
|---:|---|
| 0.50000000 | Rejected |
| 0.79999999 | Rejected |
| 0.80000000 | Accepted |
| 0.81000000 | Accepted |

A generation fixture reaching only 75% withheld its rewires. Separate runner probes demonstrated that failure of any of the four routed panel identities withheld joint commitment.

The remaining 50% threshold belongs to the descriptive companion. The generic five-bin default supports historical E1 parity and does not control the revised primary decision.

## 5. P1-03 — Revision grammar and duplicate fields

**CLOSED**

The [revision parser](sensingcompress/v2/phase2d_tier2_hydrology_spec.py#L394) supplies the shared classification for ordering and cutoff enforcement. Provider snapshots use the same extended timestamp grammar with a UTC-offset restriction.

| Independent test | Result |
|---|---:|
| Malformed revision placements rejected | 130/130 |
| Excess-cutoff placements rejected | 30/30 |
| Exact-cutoff placements accepted | 40/40 |
| Ordering and canonical tie cases | 6/6 |
| Duplicate-key reader/depth combinations rejected | 12/12 |

Basic timestamps, ISO week dates, bare eight-digit dates, naive timestamps, incomplete version labels, blanks and booleans were rejected. Missing, singleton, losing and tied rows were covered.

Both exact-cutoff representations were accepted. Both requested one-second excess representations were rejected.

## 6. P1-08 — Terminal publication recovery

**OPEN for the synchronization defect described above.**

The original Round 15 result-deletion failure is closed. The [runner recovery path](sensingcompress/v2/phase2d_tier2_hydrology_runner.py#L645) replays the journal before cleanup and preserves completed artifacts.

| Injected fault | Committed bytes preserved | Scores |
|---|---|---:|
| Post-replacement lock unlink | Pending | 1 |
| Journal temporary-file unlink | Final | 1 |
| Unreadable replay | Pending | 1 |
| Corrupted chain | Pending | 1 |
| Ambiguous attempt identity | Pending | 1 |
| Failed pending-to-final replacement | Pending | 1 |
| Interrupted journal directory synchronization | Pending | 1 |
| Interrupted publication directory synchronization | Final | 1 |
| Publication synchronization I/O error | Final | 1 |

All nine probes retained the recorded digest and simulated `0444` mode. Publication-only recovery was callable twice without rescoring or journal mutation after restoring readable journal evidence.

Stale-lock removal remained separate from scoring authorization. A new scoring marker against the completed attempt was rejected.

## 7. W-P1-10 — Nested USGS consistency

**OPEN for returned-invalid QC disagreement.**

The [runner](sensingcompress/v2/phase2d_tier2_hydrology_runner.py#L631) performs consistency verification immediately before `score_start`, and `_score` repeats it on entry.

The canonical projection helper correctly processes one extraction and restores registered roster order.

All fourteen conventional disagreement probes stopped before the scoring marker, including the Round 15 conflicting values:

| Original ft³/s | Normalized m³/s |
|---:|---:|
| 10 | 0.28316846592 |
| 1,000 | 28.316846592 |
| 0 | 0 |

Valid-versus-absent records, returned-row presence, validity, clean masks, site status, selected tier, selected status, revision, qualifiers and calendar disagreements were correctly rejected.

Transitive aliases, distinct leading-zero identifiers, exact duplicates, alternate unit spellings and the registered absolute tolerance behaved correctly.

The remaining defect is confined to original per-date QC provenance discarded before selection on unusable records.

## 8. W-P2-01 — Provenance and G3 actions

**CLOSED for the audited protocol and executable comparison.**

The [frozen action comparison](sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L87) aligns all 36 placement–ratio–effective-budget actions, including abstentions and escalations. Both required controls are compared independently.

The complete five-panel synthetic rehearsal passed.

| Metric | Current synthetic result |
|---|---:|
| Primary targets | 72 |
| Secondary targets | 108 |
| G3 ledger rows | 3,780 |
| Escalated declarations | 229 |
| Complete-block queries | 90,720 |
| Action-vector comparisons | 30 |
| Equal declaration counts | 21 |
| Identical effective-budget vectors | 15 |
| Comparisons preserved unchanged through evaluation | 30/30 |

For primary rotation zero:

| Panel | Comparator | Equal declaration counts | Differing actions |
|---|---|---|---:|
| CONUS | Calibrated LW | Yes | 0 |
| CONUS | Historical replay | Yes | 1 |
| France | Calibrated LW | Yes | 0 |
| France | Historical replay | Yes | 4 |

The identical vectors imply structural impossibility of positive success gain wherever defined. These are synthetic findings.

The [revised provenance section](docs/phase2d_tier2_hydrology_preregistration_v1.md#L133) correctly attributes the historical 174 escalations to the earlier synthetic fixture at `9ab0e3a8`. The current fixture uses revised generated graphs and observations. The historical audit, redaction fixture and component-level resource measurements are appropriately qualified.

## 9. Verification limits and freeze eligibility

The local environment was Windows Python 3.13.12, NumPy 2.4.3, SciPy 1.17.1 and NetworkX 3.6.1.

To honor the strict read-only requirement, filesystem-dependent tests used an in-memory filesystem with real filesystem writes blocked. Across the full test invocation and one corrected harness rerun, **126 tests passed and one native non-root POSIX test was skipped**. The initial failure arose from simulated open-file classification and passed after correcting that simulation.

The audit verified the Python 3.10 grammar, local synthetic numerical behavior, committed source and historical receipts. Native gpu2 Python 3.10 execution, actual filesystem durability, real routed DEV qualification, the 7,780-gauge crosswalk, original-to-staged LamaH proof and full-scale resource qualification remain separate requirements.

No repository files were modified. No remote jobs were submitted. No sealed observations, validation payloads or production archives were opened.

**Round 15 Condition 4 remains unsatisfied because two P1 findings are open.** Correct the synchronization and shared-QC defects before issuing any Tier 2A freeze grant.

```text
AUDITED_HEAD_SHA: f65c171c1c21016522afb7f6395bae881850aa3c
TIER1_VERDICT: FAIL_WITH_OPEN_P0_OR_P1
OPEN_P0_COUNT: 0
OPEN_P1_COUNT: 2
OPEN_P2_COUNT: 1
IMMUTABLE_FILES_UNTOUCHED: YES
SEALED_DATA_BOUNDARY_INTACT: YES
CLOSURE_P0_01_M2: CLOSED
CLOSURE_P1_03_REVISION_GRAMMAR: CLOSED
CLOSURE_P1_08_JOURNAL_PUBLICATION: OPEN
CLOSURE_W_P1_09_R1_REWIRING: CLOSED
CLOSURE_W_P1_10_USGS_CONSISTENCY: OPEN
CLOSURE_W_P2_01_PROVENANCE_AND_G3: CLOSED
```