# Tier-L forensic audit — Phase 3 delta

**Verdict: `PASS_NO_NEW_P0`**

**Tier 3A DEV-only freeze: VERIFIED under the repository’s canonical SHA-256 protocol.**

**Tier 3B: KEEP SEALED.** P0-05 remains the only unresolved pre-unsealing protocol question.

I audited all nine code commits in `11c772a7..3810a751`, including the PeMS mechanistic runner, and independently examined the five local result files. No repository files were modified, remote jobs launched, or WebTRIS endpoints accessed.

## 1. Frozen historical baseline

The scientific baseline remains uncontaminated. However, the literal Git diff across the requested paths is **not zero bytes**.

| Scope | Diff bytes |
|---|---:|
| Existing frozen scientific modules | 0 |
| All three Phase 2D configurations | 0 |
| Diagnosis batches 001–015 | 0 |
| Batch 016 — 27 added files | 2,754,626 |
| Batch 017 — 21 added files | 3,743,536 |
| **Literal combined diff** | **6,498,162** |
| **Changes to files existing at `5d82fe94`** | **0** |

All 48 additions predate the audited Phase 3 delta. The historical batch diff within `11c772a7..HEAD` is zero.

Four requested module names do not exist at either revision. Their actual Phase 2D implementations, including the hydrology custody, harness, runner and specification modules, were also checked and remain unchanged.

## 2. Code delta

### Confirmed correct

- **Australia export:** Training-only eligibility, physical-site ordering and graph construction precede evaluation access. The 2018–2021 training period contains 11,688 slots and the 2022–2024 evaluation period contains 8,768 slots.
- **PeMS L2:** Mechanistic fitting finishes before validation access. Historical Stage 3B scoring remains unchanged.
- **Robustness windows:** Registry admission precedes source access. All 14 reported calendars match their registered windows, including the PeMS cutoff at May 10, 15:55. EPA ZIP spillover is rejected by default and excluded with explicit opt-in.
- **PyTorch warmup:** Both warmups execute before `_offline()`. They perform imports, a disposable CPU optimization step and in-memory serialization. Socket restrictions and filesystem allowlists remain unchanged. Freeze denies evaluation access. Authorized scoring intentionally permits evaluation reads.
- **Hazards:** Every production Tier 3 WebTRIS path retains fixed 8 km disks. Adaptive scaling is enabled exclusively through the non-WebTRIS robustness runner and applies to geographical grids with diameter at most 16 km.
- **D2 implementation:** The sparse gain guard, `< 1e-14 / reg` pruning, retained normalized edge scaling and symmetric least-squares fallbacks are present. Frozen `decoders.py` is untouched.

### P1 findings — 2

**P1-01 — D2 numerical protection remains incomplete.**

[phase3_d4_scalable.py, lines 347–418](sensingcompress/v2/phase3_d4_scalable.py#L347)

The gain guard checks the initial sparse solution. Dense fallback gains and subsequent Schur completion can escape that bound.

Independent probes established the following.

| Probe | Result |
|---|---:|
| Connected 60-node graph versus previous sparse implementation | Bit-exact |
| Same graph versus frozen dense implementation | Maximum difference `7.77e-16` |
| Existing disconnected parity fixture versus frozen dense implementation | Maximum difference `4.10e-13` |
| Synthetic subnormal-edge graph, changing only future sensor availability | `7.16e-9` → `4.86e6` |
| Local A42 southbound station geometry with synthetic observations | `0` → `170,162.62` |

The frozen-reference comparison satisfies the existing `1e-8` tolerance. Literal bit equality against dense Cholesky is false.

The instability predates this delta. The new fallback can also introduce substantial differences between solver branches. The stored WebTRIS RMSEs show no corresponding blow-up.

**Recommended correction:** Apply consistent component treatment across observation masks and validate the completed solution after fallback.

**P1-02 — Raw robustness readers accept incomplete source coverage.**

[materialize_phase3_robustness_windows.py, lines 264–321](scripts/v2/materialize_phase3_robustness_windows.py#L264)

Commit `4d19c2e6` removed the EPA raw reader’s complete-roster requirement and introduced WebTRIS first-match report selection.

Synthetic probes confirmed that two-site inputs containing only one source site pass validation. A WebTRIS development-only report also produced an accepted entirely missing evaluation matrix.

This violates the materializer’s documented source-roster requirement. The compact summaries cannot establish whether any reported scores were affected.

**Recommended correction:** Verify source identity and report-date coverage before accepting the evaluation matrix, while preserving genuine missing observations.

### P2 findings — 2

- **P2-01 — WebTRIS daily interval validation.** The [raw reader](scripts/v2/materialize_phase3_robustness_windows.py#L310) checks the combined window index. A synthetic interval `96` on March 4 was incorrectly assigned to March 5 at midnight. Validate the daily interval against `0..95`.
- **P2-02 — D2 fallback regression coverage.** The [new bridge test](tests/test_phase3_d4_scalable.py#L445) passed against the pre-delta implementation. Instrumentation confirmed that neither scenario exercised pruning or least squares locally. Add a regression case that actually enters the numerical recovery branches.

Neither finding introduces a new Tier 3 custody blocker.

## 3. Offline test execution

Executed every `tests/test_phase3_*.py` file using the project’s Python 3.11 environment, with bytecode and pytest repository caching disabled.

| Metric | Result |
|---|---:|
| Test files | 5 |
| Passed | **153** |
| Failed | 0 |
| Errors | 0 |
| Skipped | 0 |
| Duration | 62.31 seconds |
| Exit code | **0** |

## 4. Tier 3A external freeze verification

[Registered specification](configs/phase3_tier3_webtris_spec.json) · [External freeze receipt](workflow/03_diagnosis/batch_018_phase3_full_18cell_q5_d4_and_traffic_plan/results/phase3_tier3a_webtris_freeze_receipts.json)

### Independent SHA-256 calculations

| Object | Recomputed SHA-256 |
|---|---|
| Raw specification file | `664983e05d6e7583143a73823b21627d919766434fcd2cd40810b39ec1312ce8` |
| Canonical specification | `027f3db5e82fc70f384b808c0a74c72e4e3df65ce6a49430424754b9690c6224` |
| Freeze receipt | `74edf3e4a48b05ba71e2e85ae673c6145ef30dde7a373d0f93c3358dc5485248` |
| Release journal | `4ecb3d3997387e2184c2d5b2f8ed4d3677b0e04f758327afd90e96591015d2d0` |

**The raw file digest differs from `spec_sha256`.** The canonical JSON digest matches exactly, as required by [custody.py:65](sensingcompress/v2/phase3_tier3_webtris_custody.py#L65) and [scaling_protocol.py:845–856](sensingcompress/v2/scaling_protocol.py#L845).

Both receipt and journal digests independently recompute exactly after excluding their respective self-digest fields.

| Verification | Observed |
|---|---|
| Access | `sealed` |
| Protocol | `phase3_tier3_webtris_v1` |
| Evaluation authorized | `false` |
| Forecasts frozen | `true` |
| Tier 3B raw directory reported present | `false` |
| Manifest SHA verification | `true` |
| Decoder verification | 21/21 true |
| Decoder inventory | 3 D1 + 9 D3 + 9 D4 |
| Level-1 forecasts | 36 × 3 panels |
| Registered overlap count | 0 |
| Journal events | Exactly 1 |
| Event | `tier3a_freeze_committed` |
| Receipt-to-journal linkage | Exact match |

### P0-05 remains held

An independent synthetic full-calendar replay produced 8,736 incoming intervals, four discarded BST boundary intervals and exactly **8,732 archived UTC slots**, partitioned into `2880 + 2880 + 2972`.

The frozen registry still requires the unfiltered source extent. The provider’s April 1 local-date response begins at March 31, 23:00 UTC.

The [Round 18 adjudication](workflow/03_diagnosis/batch_018_phase3_full_18cell_q5_d4_and_traffic_plan/04_triage_decision.md#L8) therefore remains applicable. Tier-W must resolve the source-boundary interpretation before acquisition.

**No new P0 was introduced in the audited delta.**

## 5. Compact scientific results

The recursive numerical scan covered **81,884 numeric fields and 96 artifact verification records**.

| Compact result | `sha_ok` true | Numeric fields | NaN/Inf |
|---|---:|---:|---:|
| PeMS L2 mechanistic | 1/1 | 9,063 | 0 |
| Q5 portfolio | 27/27 | 12,882 | 0 |
| D4 portfolio | 54/54 | 13,034 | 0 |
| Temporal robustness | 14/14 | 46,905 | 0 |
| **Total** | **96/96** | **81,884** | **0** |

### PeMS L2

- `alters_frozen_stage3b_5l2_score = false`
- `n_supported = 5295`
- 15 distinct canonical rotation–placement curves
- Matched-rewiring empirical p-value = `0.038461538461538464`

All requested conditions pass.

### WebTRIS D2 physical RMSE

| Panel | 10% budget | 20% budget | 50% budget |
|---|---:|---:|---:|
| Major motorways L1 | 65.1559 | 58.0808 | 53.3956 |
| All active L2 | 90.5327 | 77.5915 | 75.2635 |

Both rotation-zero curves decrease strictly. Equal-site standardized RMSEs also decrease strictly. All values are finite and below `1e4`.

### Robustness evidence classification

All **14/14 reported panels** satisfy both required fields.

```json
{
  "strict_confirmation_eligible": false,
  "evidence_tier": "robustness_only_legacy_v1_overlap"
}
```

### Evidence limitations

The five inspected Phase 3 result files are untracked local artifacts. Their reported coverage is **27/28 Q5 panels, 22/28 D4 panels and 14/18 robustness panels**.

The four absent robustness panels are `simbench_L1`, `simbench_L2`, `tamu_voltage_N10000` and `webtris_all_active_L2`.

The external freeze receipt and journal are cryptographically consistent. Independent rehashing of the remote manifest and decoder binaries was outside this local-only audit. The machine-readable specification match below records the literal raw-file comparison.

## Structured verdict

```text
FROZEN_BASELINE_DIFF_BYTES: 6498162
SPEC_SHA256_LOCAL_MATCH: false
TIER3A_RECEIPT_SHA256: 74edf3e4a48b05ba71e2e85ae673c6145ef30dde7a373d0f93c3358dc5485248
TIER3A_JOURNAL_SHA256: 4ecb3d3997387e2184c2d5b2f8ed4d3677b0e04f758327afd90e96591015d2d0
OFFLINE_TESTS_PASSED: 153
OFFLINE_TESTS_FAILED: 0
OFFLINE_TESTS_SKIPPED: 0
NEW_P0_COUNT_IN_DELTA: 0
HELD_PROTOCOL_P0_COUNT: 1
P1_COUNT: 2
P2_COUNT: 2
TIER3A_FREEZE_VERIFIED: YES
TIER1_DELTA_VERDICT: PASS_NO_NEW_P0
```

