# Tier-L Forensic Re-Audit — Round 18, Fix Cycle 1

**Verdict: `FAIL_P0_FOUND` — one blocking finding and three important findings remain.**

I audited HEAD `11c772a7a79c298a986f2fb434723109ca188634` against the [prior audit](workflow/03_diagnosis/batch_018_phase3_full_18cell_q5_d4_and_traffic_plan/02_codex_tier1_audit.md), [updated handoff](workflow/03_diagnosis/batch_018_phase3_full_18cell_q5_d4_and_traffic_plan/01_handoff.md), and both Fix Cycle 1 implementation specifications.

## 1. Frozen baseline and offline tests

| Verification | Result |
|---|---:|
| Frozen scientific modules changed | 0 |
| Phase 2D configurations changed | 0 |
| Frozen baseline diff bytes | **0** |
| Filtered Git diff exit code | 0 |
| Offline tests passed | **101** |
| Failed / errors / skipped | 0 / 0 / 0 |
| Test duration | 31.49 seconds |
| Pytest exit code | 0 |

The nine additions within the protected scientific directory scope are exclusively Phase 3 files. Historical diagnosis batches 001–017 were unchanged during Fix Cycle 1.

No repository files were modified. No remote jobs, real evaluation outcomes or acquisition requests were accessed.

## 2. Remaining findings

### P0-05 — WebTRIS archive filtering is correct, but acquisition authorization remains unresolved

[Custody implementation, lines 793–797](sensingcompress/v2/phase3_tier3_webtris_custody.py#L793) · [HTTP ingestion, lines 839–924](sensingcompress/v2/phase3_tier3_webtris_custody.py#L839) · [Frozen registry, lines 187–216](sensingcompress/v2/phase2d_registry.py#L187)

The new implementation correctly discards all four unauthorized BST intervals before parsing their volume values or writing their rows into the compressed archive.

An independent full-calendar synthetic probe produced:

| Check | Result |
|---|---:|
| Incoming quarter-hour intervals | 8,736 |
| Discarded pre-UTC intervals | 4 |
| Archived intervals | **8,732** |
| First archived interval | 2024-04-01 00:00Z |
| Last archived interval | 2024-06-30 22:45Z |
| Registry validation of archived extent | PASS |
| Registry validation of unfiltered provider extent | **FAIL** |

The remaining discrepancy is consequential. The [frozen registry contract](sensingcompress/v2/phase2d_registry.py#L3) explicitly requires the **unfiltered source** timestamps. `_authorized()` still declares midnight UTC as the source minimum, while `_reports()` requests the complete London-local April 1 and decodes the response using `response.json()`.

The registry rejects the actual provider minimum of `2024-03-31T23:00:00Z` with:

```text
Source exceeds permitted local or UTC window
```

Comparison with `a7b8b6c2` also establishes that the previous implementation already discarded out-of-window rows before CSV serialization. Fix Cycle 1 adds explicit boundary accounting and stricter rejection of other invalid timestamps.

**Required resolution.** Obtain an explicit protocol ruling establishing whether the authorized source boundary is the custodian-filtered archive or the original provider response. Preserve the 8,732-slot scientific calendar and frozen historical modules.

The archive-specific acceptance criterion passes. The original source-authorization finding remains open.

### P1-03 — Temporal portfolio coverage is restored, but policy and product correspondence remain incomplete

[Temporal runner, lines 84–112](scripts/v2/run_phase3_robustness_temporal.py#L84) · [Custody fitting, lines 284–333](sensingcompress/v2/phase3_tier3_webtris_custody.py#L284)

The runner now admits all 18 core panels and evaluates D1 and D3_graph across temporal blocks. The robustness-only classification and PeMS extension label are correct.

Two discrepancies remain against handoff §2.4.

- The runner refits training policies through `custody.fit_panel()`. Its hazard construction uses fixed 8-km or 0–1-hop neighborhoods, differing from the adaptive Q5 design evaluated during development.
- The [frozen PeMS registry entry](configs/phase2d_exposure_registry.json#L303) identifies `PeMS_D4_5min_v1` and `pems_d4`. The runner accepts the four-district L2 roster through provider-level matching.

An independent registry probe accepted the registered D4 request and rejected the four-district panel identity as `UNREGISTERED`.

The implementation satisfies the narrower Fix Cycle 1 instructions concerning admission and labeling. The frozen-policy and district-authorization requirements remain unresolved.

### P1-05 — CG is implemented, but automatic solver selection differs from the handoff

[Scalable decoder, lines 409–462](sensingcompress/v2/phase3_d4_scalable.py#L409) · [Automatic selection, lines 507–530](sensingcompress/v2/phase3_d4_scalable.py#L507)

The Jacobi-preconditioned matrix-free CG implementation is correct, uses `rtol=1e-8`, and passes the three requested equivalence tests.

However, the automatic branch requires:

```python
min(len(target), p) > 12_000
```

The updated handoff retains the high-dimensional threshold `p > 4000`.

I independently exercised solver dispatch using the actual SimBench L2 training dimensions.

| Budget | Retained sensors | Features | Automatic solver |
|---|---:|---:|---|
| 10% | 1,046 | 4,184 | Primal Cholesky |
| 20% | 2,092 | 8,368 | Primal Cholesky |
| 50% | 5,229 | 20,916 | CG |

The implementation follows the Fix Cycle 1 harness threshold. The authoritative handoff and executable selection rule still disagree.

No numerical equivalence failure was observed.

### P1-06 — Revised 1.5 GB whole-model VRAM budget is still exceeded

[Scalable D4, lines 90–101](sensingcompress/v2/phase3_d4_scalable.py#L90) · [Training loop, lines 141–179](sensingcompress/v2/phase3_d4_scalable.py#L141) · [Frozen signed readout, lines 119–130](sensingcompress/v2/transformer_d4.py#L119)

I applied the adjudicated **1.5 GB** limit.

At \(N=10,458,\ b=5,229\), each FP32 spatial matrix occupies 218,739,528 bytes.

An independent CPU tensor-lifetime probe identified eight simultaneously live, distinct spatial-matrix allocations during the second signed-readout training batch.

| Allocation group | Matrices |
|---|---:|
| Spatial parameters and graph bias | 2 |
| Previous gradient and AdamW moments | 3 |
| Logits, softmax weights and centered signed coefficients | 3 |
| **Total** | **8** |

The resulting analytical lower bound is:

\[
8(10{,}458)(5{,}229)(4)
=1{,}749{,}916{,}224\text{ bytes}
=1.630\text{ GiB}.
\]

This already exceeds the revised limit before accounting for temporal activations and optimizer workspace.

The mini-batch window itself occupies 20,079,360 bytes and satisfies the 25 MB requirement. The CPU retained-series fallback is also correct.

This finding establishes a resource-target violation. It does not establish exhaustion of the 11 GB GPU.

## 3. Verified closures

| Finding | Status | Verification |
|---|---|---|
| **P0-01** | **CLOSED** | Frozen adaptive multilayer selection, decoupled CV and all three covariance roles reproduced on dense and CSR paths. |
| **P0-02** | **CLOSED** | Finite-distance membership, design-union exclusion and nearest-10% integer-hop calibration verified. |
| **P0-03** | **CLOSED** | All three decoder families frozen, independently digest-verified and evaluated. Missing or corrupted artifacts rejected before acquisition and scoring. |
| **P0-04** | **CLOSED** | Both offline roles enforce filesystem and socket restrictions. Required POSIX file and directory sealing is implemented. |
| P1-01 | CLOSED | Earliest origin-specific FeederBW weather graph and grouped sentinel cohorts match frozen controls. |
| P1-02 | ADJUDICATED / CLOSED | Per-rate deterministic paired-seed formula matches the updated handoff. |
| P1-04 | CLOSED | Release grant binds specification, freeze receipt, DEV split digests, both review references and UTC issuance timestamp. |
| P1-07 | CLOSED | All five canonical placements and 15 rotation-specific curves retained. |
| P1-08 | CLOSED | Explicit ledger and custody commitments are enforced unconditionally. |
| P1-09 | CLOSED | Across-panel paired wins, losses, ties, relative deltas and Pareto aggregation implemented. |
| P1-10 | CLOSED | Resume checks training, metadata, validation and applicable weather-graph identities. |
| P2-01 | CLOSED | PeMS post-Stage-3B extension metadata recorded in both required artifacts. |
| P2-02 | CLOSED | PeMS availability uses 1,920 authorized slots and separately records 96 excluded slots. |

### Q5 numerical verification

Independent synthetic comparisons against the frozen selection and refitting implementations produced maximum absolute differences of **0** for adaptive weights and all three covariance matrices on both backends.

The validation barrier remains intact. Fresh fitting completes placement orders and leverage rankings before validation access.

| Hazard probe | Design/evaluation overlap | Unreachable members |
|---|---:|---:|
| 60-node path | 0 | 0 |
| 10,458-node path | 0 | 0 |
| 10,458 geographic sites | 0 | 0 |
| 59-node path plus isolated node | 0 | 0 |

The 10,458-node path selected radius **522**, giving 1,045 interior neighborhood members, approximately 9.99% coverage.

### Tier 3 decoder verification

The freeze and release preflight correctly cover **21 artifacts** across the three WebTRIS panels.

| Decoder | Frozen artifacts |
|---|---:|
| D1_graph_reg_lmmse | 3 |
| D3_graph | 9 |
| D4_signed_readout | 9 |

The scorer reports full-window and block-specific physical and equal-site standardized RMSE. The synthetic release rehearsal verifies the five journal events and rejects repeated scoring.

## 4. Verification limitations and release decision

POSIX sealing was exercised through the supplied Windows mock. CUDA memory qualification and production Linux execution remain unperformed. The external review references are validated structurally, with substantive review approval remaining an external responsibility.

**Keep Tier 3B sealed pending resolution of P0-05.** The Q5 estimator, geographical holdout and decoder portfolio corrections are accepted. Resolve the three remaining P1 discrepancies before claiming complete handoff conformity.

## Structured verdict

```text
P0-05  Unfiltered WebTRIS acquisition extent remains outside frozen authorization

P1-03  Temporal frozen-policy correspondence and PeMS district scope
P1-05  Automatic CG threshold differs from authoritative handoff
P1-06  Signed D4 exceeds revised 1.5 GB whole-model VRAM target

FROZEN_BASELINE_DIFF_BYTES: 0
OFFLINE_TESTS_PASSED: 101
OFFLINE_TESTS_FAILED: 0
OFFLINE_TESTS_SKIPPED: 0
PYTEST_EXIT_CODE: 0
P0_COUNT: 1
P1_COUNT: 3
P2_COUNT: 0
TIER1_VERDICT: FAIL_P0_FOUND
```