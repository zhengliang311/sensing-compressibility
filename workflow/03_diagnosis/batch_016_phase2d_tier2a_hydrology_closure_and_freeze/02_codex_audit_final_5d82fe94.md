# Round 16 Tier-L Final Forensic Audit

**Verdict — PASS_ZERO_P0_ZERO_P1**

All six Round 15 findings and the additional P2-01 sensitivity finding are **CLOSED** at commit `5d82fe94de7c81acf116ad42f5f8cefedb46af5f`.

The independent audit satisfies the zero-P0 and zero-P1 requirement of Round 15 Condition 4. Production freeze authorization remains subject to the other ruling conditions.

## 1. Commit provenance and protected baselines

**PASS**

HEAD matched the requested SHA before and after verification. The complete eight-file manifest matched exactly. All eight working-tree files were byte-identical to their committed Git blobs.

The preregistration document contained 141 LF characters and zero CR characters. All six changed Python files passed Python 3.10 AST parsing.

| Protected baseline | Verified diff bytes |
|---|---:|
| Australia E1 `47bedea2` — 2,845 existing files | 0 |
| Stage 3B `745e96da` — 2,830 existing files | 0 |
| `phase2d_adapter.py` against `80c9343b` | 0 |
| `phase2d_registry.py` | 0 |
| Exposure registry | 0 |
| Batches 001–015 — 614 tracked files | 0 |
| Original LamaH clearance report | 0 |

The staged diff was empty. The wider checkout retained two pre-existing modified workflow state files and untracked workflow material. The audited implementation paths were clean.

### Canonical commitments

| Object | Verified SHA-256 |
|---|---|
| Exposure registry | `cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977` |
| Stage 3B scientific freeze | `80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde` |
| Stage 3B archive commitment | `26388a28c938c82a4a6ffb9af866bcf02bfd8e45a8485b7de642dffb89f2ade2` |
| Revised specification | `76ce96a8e1fd190cbb8244fe0e11a1cd62778e528c4eac98a5fce8a2061690d1` |
| Revised preregistration | `e84d1a098d10554566c79336d9b5d84a3ace412e2d6f3c8c7b07e4dc89445f3a` |

All four requested CLI commands exited `0`. All five DEV receipt bindings passed. The regenerated LamaH clearance report matched the archived parsed JSON exactly, including all 230 negative post-cutoff payload-parse markers.

`access == "sealed"` remained intact.

## 2. P1-08 — Directory synchronization and publication recovery

**CLOSED**

The corrected implementation propagates genuine synchronization errors and synchronizes both directories during publication recovery.

Relevant implementation in [custody.py](sensingcompress/v2/phase2d_tier2_hydrology_custody.py#L180) and [runner.py](sensingcompress/v2/phase2d_tier2_hydrology_runner.py#L631).

Independent fault injections exercised the actual evaluation runner and numerical scoring function using generated observations.

| Injected fault | Runner raised | Scores | Preserved result |
|---|---|---:|---|
| `score_start` journal sync — EIO | Yes | 0 | None required |
| Completed journal sync — EIO | Yes | 1 | `evaluation.json.tmp` |
| Publication directory sync — EIO | Yes | 1 | `evaluation.json` |
| Publication directory sync — EINTR | Yes | 1 | `evaluation.json` |

Every completed attempt retained its exact committed digest and simulated `0444` permissions. None was converted to `failed`.

For each completed case, two successive publication-only recovery calls achieved all of the following:

- Journal directory and output directory synchronized in order on each call.
- Exactly one pending-to-final replacement across the entire attempt.
- Zero additional scoring calls.
- Byte-identical journal and result contents.

All five specified unsupported errnos were accepted gracefully. EIO, EINTR, ENOSPC and unknown errors propagated.

Nine additional recovery probes passed, covering terminal lock cleanup, temporary-file cleanup, unreadable replay, corrupted journal chains, ambiguous attempt identity, failed publication replacement, interrupted journal synchronization, interrupted publication synchronization and publication-time journal synchronization failure.

Stale-lock cleanup remained separate from scoring authority. A new scoring marker against every completed attempt was rejected.

## 3. W-P1-10 — Original USGS QC provenance

**CLOSED**

The revised [normalizer](sensingcompress/v2/phase2d_tier2_hydrology_spec.py#L607) retains canonical original QC combinations before invalid-value filtering. The [consistency verifier](sensingcompress/v2/phase2d_tier2_hydrology_spec.py#L677) aligns local vocabularies and compares returned provenance across the entire calendar.

I reproduced the exact prior contradiction.

| Gauge 1000 | CONUS and Mississippi | HUC-05 |
|---|---|---|
| 2023-01-01 | Null, Approved, ICE, v1 | Null, Provisional, no flags, v2 |
| 2023-01-02 | Null, Provisional, no flags, v2 | Null, Approved, ICE, v1 |

Aggregate diagnostics remained identical. Both dates retained `returned=True`, invalid masks and selected-provenance sentinels.

Both the direct verifier and actual evaluation runner rejected the contradiction with `returned_qc_id differs for 1000`.

**No `score_start` event was recorded. Numerical scoring was never entered.**

| Independent verification | Result |
|---|---:|
| Conventional disagreement cases rejected before scoring | 14/14 |
| Swapped-null contradiction rejected | 1/1 |
| Discarded lower-tier conflicts rejected | 4/4 |
| Duplicate-row permutations preserving consistency | 120/120 |
| Canonical projections matching independent normalization | 3/3 |

The four discarded-row conflicts separately changed flags, revision, status and validity while preserving the winning numerical value.

Transitive aliases, leading-zero identifiers, equivalent units and exact duplicates behaved correctly. The absolute tolerance accepted `1e-12` and rejected the next representable value above it.

## 4. P2-01 — Descriptive two-bin spatial sensitivity

**CLOSED**

The [freeze implementation](sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L685) retains all successful companion graphs. The [evaluation implementation](sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L1027) computes descriptive spatial retention separately from the primary decision.

Independent dense spectral reconstruction reproduced the synthetic LamaH results.

| Quantity | Verified result |
|---|---:|
| Successful companion seeds | 25/25 |
| Original symmetric spatial Q1 | 0.12180399166017 |
| Primary R1 mean spatial Q1 | 0.11989937698767 |
| Two-bin mean spatial Q1 | 0.12020361977694 |
| Two-bin empirical rank | 10/26 |
| Maximum independent numerical discrepancy | 1.02 × 10⁻¹⁵ |

The successful report contained `status="scored"`, all 25 seed-ordered Q1 values, the mean and empirical probability.

Both a deliberately incomplete 24-draw collection and a genuinely unmixed straight-line geometry produced `unresolved_insufficient_mixing`, an empty score vector and undefined summaries.

Favorable, adverse, tied and unavailable companion results left all primary decisions unchanged.

## 5. Previously closed findings

### P0-01 — M2 predictive endpoint

**CLOSED**

All six mandatory controls participate in the common-service decision. The symmetric-counterexample, split-service wins and 84 required-control perturbations were correctly handled.

The identical-flow weighted-forest counterexample reproduced the expected adverse result.

| Metric | Result |
|---|---:|
| Spatial Q1 | 0.992743774 |
| Empirical rank | 1/26 |
| Downstream physical NRMSE | 0.587625158 |
| Installed physical-mean NRMSE | 2.54645 × 10⁻¹⁵ |
| Topology retention | True |
| Predictive advantage | False |
| Overall pass | **False** |

The synchronous graded, IID-driver, traveling-wave and permuted-wave fixtures retained predictive passes. The maximum time-permutation score difference was `1.67e-16`.

All five cases recorded `causal_propagation="not_identified"`. All 60 control–service comparisons supplied 1,000 bootstrap replicates and two deletion results. The 120 lag cells preserved the registered information boundaries.

### P1-03 — Revision grammar

**CLOSED**

| Independent probe | Result |
|---|---:|
| Malformed revision placements rejected | 260/260 |
| Post-cutoff placements rejected | 60/60 |
| Exact-cutoff placements accepted | 40/40 |
| Invalid snapshot forms rejected | 28/28 |
| Ordering and canonical tie cases passed | 14/14 |
| Duplicate JSON key reader/depth cases rejected | 12/12 |

The shared parser enforces revision classification before quality selection. Mixed and incomparable winning revision types were rejected.

### W-P1-09 — R1 rewiring

**CLOSED**

An independent reconstruction using a 90-vertex, 79-edge weighted graph matched all 25 seeded adjacencies, swap counts, adjacency digests and associated diagnostics.

| Quantity | Verified result |
|---|---:|
| Proposals per seed | 3,120 |
| Accepted swaps | 1,328–1,443 |
| Changed edges | 67–75 of 79 |
| Pairwise overlap comparisons | 300/300 |
| CSR invariant violations rejected | 4/4 |

The implementation retained immutable edges in the denominator. Generation and evaluation enforced the 80% threshold. Fresh-process agreement passed on the synthetic fixture.

Independent runner probes confirmed that failure of **any one of the four routed panel identities** withheld joint freeze commitment.

### W-P2-01 — Provenance and G3 action vectors

**CLOSED**

Independent action reconstruction matched all 3,780 synthetic ledger rows and all 30 frozen action-vector comparisons.

| Synthetic rehearsal metric | Result |
|---|---:|
| Primary targets scored | 72/72 |
| Secondary targets | 108 |
| Action rows | 3,780 |
| Escalated declarations | 229 |
| Abstentions | 2,626 |
| Complete-block queries | 90,720 |
| Equal declaration counts | 21/30 |
| Identical effective-budget vectors | 15/30 |

The historical 174 escalations are correctly attributed to the earlier synthetic revision. The [preregistration](docs/phase2d_tier2_hydrology_preregistration_v1.md#L137) appropriately distinguishes historical fixtures, component measurements and full-job qualification.

The current synthetic rehearsal returned false for both primary topology retention and predictive advantage. These adverse scientific fixture outcomes were preserved.

## 6. Verification limits and authorization boundary

The full offline test file completed with **148 passed, 1 skipped, 0 failed**, exit `0`, in 124.13 seconds.

Verification used Windows Python 3.13.12, NumPy 2.4.3, SciPy 1.17.1 and NetworkX 3.6.1. Filesystem-dependent tests and rehearsal used an in-memory filesystem with physical writes blocked. Directory synchronization and permissions were simulated. The skipped test requires native non-root POSIX execution.

The remaining production prerequisites include the exact-SHA gpu2 qualification, native filesystem verification, the 7,780-gauge HUC-2 crosswalk, conditional LamaH projection proof, reproducible R1 qualification on every included routed DEV geometry, resource headroom and independent receipt-ledger qualification.

No repository files were modified. No remote jobs were submitted. No sealed observations, validation payloads or production archives were opened.

**The independent Tier-L audit passes at the exact requested commit.** No further protocol correction is required by these findings. The remaining authorization conditions continue to govern the DEV-only joint freeze.

```text
AUDITED_HEAD_SHA: 5d82fe94de7c81acf116ad42f5f8cefedb46af5f
TIER1_VERDICT: PASS_ZERO_P0_ZERO_P1
OPEN_P0_COUNT: 0
OPEN_P1_COUNT: 0
OPEN_P2_COUNT: 0
IMMUTABLE_FILES_UNTOUCHED: YES
SEALED_DATA_BOUNDARY_INTACT: YES
CLOSURE_P0_01_M2: CLOSED
CLOSURE_P1_03_REVISION_GRAMMAR: CLOSED
CLOSURE_P1_08_JOURNAL_PUBLICATION: CLOSED
CLOSURE_W_P1_09_R1_REWIRING: CLOSED
CLOSURE_W_P1_10_USGS_CONSISTENCY: CLOSED
CLOSURE_W_P2_01_PROVENANCE_AND_G3: CLOSED
CLOSURE_P2_01_2BIN_SENSITIVITY: CLOSED
```