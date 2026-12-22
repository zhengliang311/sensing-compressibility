# Tier-L Phase 2C Fix Cycle 1 — Re-Audit

**Revision:** `98fa4953..a2d6c619`  
**Result:** 9/10 findings closed. **One P0 remains open.**

The original 65-byte LamaH gap fixture still consumes the post-2015 duration field. All other prior findings passed the focused review.

## 1. Itemized closure table

| Finding | Status | Verification and source evidence |
|---|---|---|
| P0-01 | **CLOSED** | Calendar boundaries are independent of `train.mask`. All six earlier forecast origins remained bit-identical after restoring row 117. `sensingcompress/v2/phase2c_controls.py:244–260,708–726` · `tests/test_v2_phase2c_controls.py:272–291` |
| P0-02 | **CLOSED** | Voltage sampling excludes the initial selection cutoff. Metadata records the cutoff, the manifest includes weather JSON, and four-channel replay requires origin weather unless explicitly overridden. Both voltage mutations passed. `scripts/v2/materialize_phase2c_controls.py:43,110–120,145–162,388–391` · `scripts/v2/run_phase2c_l0_controls.py:129–154,259–261` · `sensingcompress/v2/phase2c_controls.py:738–745` |
| P0-03 | **OPEN** | Multi-gauge files still consume excluded payload bytes through `stream.readline()`. Independently reproduced on the original fixture. `scripts/v2/materialize_phase2c_controls.py:247,258–264` · `tests/test_v2_phase2c_d4_and_materials.py:367,434–447` |
| P0-04 | **CLOSED** | Full-training and prefix variation checks precede spectral fitting and covariance inversion. Both constant channels returned `unestimable_insufficient_supported_variation` through both execution paths, with zero restart drift. `sensingcompress/v2/phase2c_controls.py:263–278,747–765,811–815` · `scripts/v2/benchmark_phase2c_d4_and_l2.py:65–85` |
| P1-01 | **CLOSED** | All three Phase 2C roots support automatic manifest discovery. Weather integrity verification is active. `scripts/v2/run_phase2c_l0_controls.py:26–35,122–141,174,211` |
| P1-02 | **CLOSED** | Native scores are retained alongside matched QC-clean rotation scores and summaries for LamaH and USGS. `scripts/v2/run_phase2c_l0_controls.py:64–77,189–191,219–222` · `sensingcompress/v2/phase2c_controls.py:823–842` |
| P1-03 | **CLOSED** | Both cgroup versions account for nested job limits and ancestor usage. Both synthetic hierarchy tests passed. `scripts/v2/benchmark_phase2c_d4_and_l2.py:150–176,235–238` |
| P2-01 | **CLOSED** | Entropy invariance uses `pytest.approx` with relative tolerance `1e-12`. `tests/test_v2_phase2c_controls.py:38` |
| P2-02 | **CLOSED** | Both target-aware comparators retain `target_aware_upper_bound` in aggregated summaries. `scripts/v2/run_phase2c_l0_controls.py:199–204,219–222` · `tests/test_v2_phase2c_controls.py:540–544` |
| P2-03 | **CLOSED** | The benchmark CLI and both D4 fitting entry points reject zero and negative epochs and batch sizes. `scripts/v2/benchmark_phase2c_d4_and_l2.py:257–259` · `sensingcompress/v2/transformer_d4.py:126–135,237–242` |

## 2. Remaining blocker — P0-03

The implementation distinguishes single-gauge and multi-gauge gap files. For the latter, the post-cutoff branch explicitly consumes the remaining record bytes.

```python
if day > end:
    if not multi_gauge:
        break
    if has_tail:
        stream.readline()
    continue
```

Independent byte-consumption measurements:

| Fixture | Allowed prefix | Actual consumption | Result |
|---|---:|---:|---|
| Single-gauge dated records | 53 bytes | 53/60 bytes | PASS |
| Original ID-bearing multi-gauge records | 63 bytes | 65/65 bytes | **FAIL** |

The excluded payload was `b'2\n'`. Historical counts remained correct, and the excluded duration was never decoded.

The new regression checks stream position for the single-gauge case. Its multi-gauge case checks successful handling of invalid UTF-8 and historical counts, leaving byte consumption untested.

**Required correction:** Resolve multi-gauge traversal under the explicit byte-isolation requirement and add a regression asserting the permitted consumption boundary on the original ID-bearing fixture.

## 3. Verification counts

| Verification | Result |
|---|---:|
| Changed files inspected | 7/7 |
| Python 3.10 AST parsing | 7/7 passed |
| Offline synthetic pytest | **163 passed, 0 failed** |
| Real-data-dependent tests deselected | 18 |
| Synthetic tests skipped | 0 |
| Phase 2C pytest cases | 42/42 passed |
| Future-mask mutation, 120 × 20 | 6/6 origins bit-identical |
| Future-voltage mutation, 300 × 20 | 2/2 passed |
| Gap byte-consumption probes | **1/2 passed** |
| Constant-channel controls and D4 execution | 4/4 passed |
| Changed scientific fields after restart | 0 |
| Nested cgroup v1/v2 fixtures | 2/2 passed |
| Legacy D4 cross-revision bit-identity | 5/5 passed |
| Nonpositive training-argument rejection | 12/12 passed |

### Verification scope

The final pytest execution exited successfully in 35.43 seconds. Temporary fixtures and checkpoint exchanges remained in memory. The suite deselected 18 real-data-dependent cases, including the split-manifest inventory test that requires the existing data directory.

Legacy D4 verification independently compared both revisions' weights, history buffers, masks and predictions on CPU.

All verification remained local and read-only. No network access, remote operations, repository modifications or persistent test artifacts were used.

## 4. Final decision

**HOLD the pilot.** One blocking byte-isolation defect remains. All three P1 and all three P2 findings are closed.

AUDIT_VERDICT: FAIL_HAS_P0