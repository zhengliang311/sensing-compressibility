# Round 6 Tier-L Re-Audit

**Decision — Block execution of the new HPC metadata audit.** The pinned diff contains two sealed-data access hazards. Four of the seven original P1 findings close fully, three remain partially open, and both requested P2 findings close.

| Audit result | Count |
|---|---:|
| P0 blocking findings | **2** |
| Original P1 findings remaining open | **3** |
| New P1 findings | **4** |
| Synthetic tests passed | **56** |
| Credentials or secrets introduced | **0** |
| Historical batches modified | **0** |

Audited `d6c580d3..349c550c`, covering 23 files, 2,713 insertions and 248 deletions.

## 1. P0 blocking findings

### P0-01 — Whole-cache deserialization violates sealed-payload isolation

`scripts/v2/audit_hpc_aliases_and_exposure.py:109–126,199–201,396,420`

`pickle.load(fh)` reconstructs the entire cache, including sealed measurements and derived graph matrices. The resulting report nevertheless declares `post_cutoff_values_read=False` and `sealed_payload_untouched=True`.

The actual cache producers establish this directly.

- `scripts/revision/epa_pm25_hourly_cache.py:597–607`
- `scripts/revision/eea_pm25_hourly_cache.py:969–979`

Both serialize `X`, `X_raw`, coordinates, dates and derived graphs in the same dictionary.

I found **no measurement statistics, prediction errors or model fits computed from these sealed arrays**. Nevertheless, their full deserialization violates the project's established cutoff-access rule. The existing reader in `scripts/v2/materialize_dev_splits.py:127–199` explicitly skips signal buffers.

`del obj` and `gc.collect()` are correctly present on the normal path. They release the object after the prohibited read has already occurred.

**Required fix:** Read independently stored static registries or selectively skip measurement and derived-graph buffers. Report unresolved metadata explicitly where that separation cannot be established.

### P0-02 — PeMS sampling can open locked dates

`scripts/v2/audit_hpc_aliases_and_exposure.py:261–291`

The sampler accepts every matching 2026 file and partitions filenames around April 27. It imposes neither the April 13 lower bound nor the May 4 exclusive upper bound. It also parses flow before validating the timestamp against the development calendar.

Independent in-memory reproduction produced the following results.

| Available synthetic files | Actual result |
|---|---|
| April 13 and May 4 | `ok`, locked date consumed |
| April 12 and April 28 | `ok`, early date consumed |
| April 13, 27 and 28 at midnight | Two training rows instead of one |
| April 13 and 27 at midnight | `ValueError`, no recognized future rows |

The established calendar in `scripts/v2/materialize_phase2a_canaries.py:177–196` uses `[April 13, April 27)` for training and `[April 27, May 4)` for validation.

**Required fix:** Restrict filenames before opening, validate timestamps before parsing measurements and use the last permitted training timestamp as the inclusive invariance cutoff.

## 2. Original finding closure

| Finding | Status | Verification |
|---|---|---|
| P1-01 | **Closed** | Canonical and legacy curves coexist, CV scores survive, and absolute anchors beyond the historical cap are evaluated. |
| P1-02 | **Partial** | Evaluator mapping is correct. Explicit-index model calls still mishandle climatology. |
| P1-03 | **Closed** | All four schemes reject supplied alias, parent, label, station and thinning conflicts, with strict embargo enforcement. |
| P1-04 | **Partial** | Original fixtures pass. A second repeated-count panel reproduces placement divergence. |
| P1-05 | **Closed** | Native CSR covariance, shared benchmark implementation and Q3 decision comparisons verified. |
| P1-06 | **Partial** | Residual selection is aligned. Historical replay still introduces cross-budget dependence. |
| P1-07 | **Closed** | Strict qualification rejects skipped rows and absent or unsuccessful restart evidence. Chunked numerical preparation passes. |
| P2-01 | **Closed** | Last-intercept continuation and `unseen_hazard_steps` verified. |
| P2-02 | **Closed** | Direct upper-bound, decision and layout comparison counters retained. |

The principal closure evidence is in `scaling_protocol.py:72–96,251–260,467–505`, `exposure_ledger.py:164–187`, `phase2c_controls.py:1088–1184`, `placement.py:42–87` and `benchmark_phase2c_d4_and_l2.py:347–471,620–626`.

### P1-02 — Explicit indices bypass climatology exclusion

`sensingcompress/v2/scaling_protocol.py:140–151,196–220`

The normal evaluator correctly maps budget 5 to positive index 0 and separates budget 0. Supplying `hit_indices` directly bypasses `_observation` and climatology exclusion.

For two extracted observations with first hits at 5 and 0, passing their correct positive indices `[0, None]` incorrectly treats the climatology success as right-censored.

| Model | Record-only loss | Explicit-index loss |
|---|---:|---:|
| Discrete hazard | 0.178350 | 3.074545 |
| Censored AFT | 0.026810 | 31.154290 |

The mixed record/index interface is exercised by `tests/test_v2_phase2c_scaling_and_exposure.py:229–234`.

**Fix:** Validate explicit indices against available outcome metadata and exclude climatology observations consistently.

### P1-04 — Repeated-count placement parity still fails

`sensingcompress/v2/representation.py:73–91,171–179`  
`sensingcompress/v2/placement.py:516–524`

The original seed-123 Poisson regression passes. An additional supported repeated-signal case fails with both sparse block sizes 17 and 512.

```python
y = np.random.default_rng(123).poisson(.02, (608, 100)).astype(float)
y[:, 1::2] = y[:, ::2]
```

Using 576 training rows, 32 validation rows, one BLAS thread and the benchmark chain graph, all 100 stations were supported.

| Quantity | Reproduced result |
|---|---:|
| Maximum Laplacian difference | 1.50e-15 |
| Maximum covariance difference | 2.08e-16 |
| `P2_phys` order differences | 0 |
| `P2_std` differing positions | 36, 43, 69 |
| `P2_std` maximum RMSE difference, nonnegative service | 3.36e-6 |

The benchmark's own parity comparison detects this failure. Q3 decisions still matched.

Neighbor ranking now has deterministic quantization, but Schur placement resolves only bit-exact gain ties. Tiny covariance differences can therefore change the retained sites.

**Fix:** Apply a consistent numerical tie rule to marginal placement gains and retain this paired-count regression.

### P1-06 — Replay still mixes achieved budgets

`sensingcompress/v2/phase2a.py:187–201`  
`sensingcompress/v2/phase2c_controls.py:260–307,415–442,470–475`

The new residual matching correctly excludes capped origins from the seven-sensor residual set and preserves missing-origin accounting.

However, `_predict` still sums historical service losses by requested position. A three-sensor capped observation consequently enters the seven-sensor replay baseline and subsequent replay residuals.

I independently changed only the achieved-three service error of a capped origin while holding subsequent fits fixed.

| Seven-sensor quantity | Original | Perturbed |
|---|---:|---:|
| Replay baseline | 1.247632 | 4.936671 |
| Replay Option B upper bound | 1.667560 | 1.302378 |
| Masked-risk Option B upper bound | 1.579475 | 1.579475 |

The primary masked-risk predictor passes this isolation check. The mandatory replay challenger remains affected.

**Fix:** Preserve historical achieved counts with replay scores and aggregate matching counts when constructing the replay baseline.

## 3. New HPC audit — four additional P1 findings

All line references below concern `scripts/v2/audit_hpc_aliases_and_exposure.py`.

### P1-08 — Actual station registries are ignored

**Lines 145–184, 208–214.**

The dictionary reader ignores the `coords` DataFrame used by the project's cache producers. It subsequently generates panel-specific synthetic identifiers.

EPA and EEA store station identifiers in `coords.index`. PeMS does likewise, while WebTRIS uses `coords.site_id`. See `epa_pm25_hourly_cache.py:428–443`, `eea_pm25_hourly_cache.py:778–792`, `pems_d4d7_multweek_cache.py:447` and `webtris_12week_cache.py:449`.

Two synthetic EPA dictionaries containing identical two-station registries produced **four disjoint components and zero propagated L0 embargoes**. Equivalent top-level DataFrames produced the correct two components.

Resolve the actual registry fields. Missing identifiers must produce unknown overlap rather than artificial disjointness.

### P1-09 — EPA exposure is assigned to the wrong cohort

**Lines 41–46, 235–250.**

The script marks the full-horizon national cache and three historical panels as `DEV_EXPOSED`, including 2024 caches. It does not establish membership in the actual 1,160-site 2022 prospective cohort.

`workflow/ROADMAP.md:91` explicitly distinguishes the exposed 2022 outcome from the sealed-eligible 2023–2024 window. The prospective registry is written at `scripts/v2/materialize_dev_splits.py:443`.

Use the historical cohort's static station registry and evaluation window when propagating exposure.

### P1-10 — The invariance test validates a simplified eligibility rule

**Lines 290–307.**

The verifier genuinely perturbs future rows and compares artifacts. Its callback, however, uses one nonmissing flow observation as sufficient eligibility.

Production PeMS eligibility requires 90% published coverage and supported variation, as established by `scripts/v2/materialize_phase2a_canaries.py:28–30,177–193`.

The current result establishes invariance of the simplified callback. It cannot qualify production eligibility or preprocessing.

### P1-11 — Known TAMU pickle incompatibility can terminate the audit

**Lines 125–126, 314–318.**

An incompatible pickle aborts the entire audit before the report is produced.

The project already documented two affected TAMU caches using `pandas.StringDtype('python', NaN)` that pandas 2.2.3 cannot reconstruct. See `docs/sensing_compressibility_parallel_workplan_20261017.md:450` and the dedicated pandas 3.0.2 reader in `scripts/revision/inspect_tamu_native_cache_contract_20261028_r1.py:15–22`.

The script's paths and Python constructs are Linux-compatible. Successful execution under the intended node environments remains unverified.

## 4. Minor findings and memory assessment

- A default-indexed pandas Series for `dates` raises `KeyError: -1` at lines 187–189. A `DatetimeIndex` works.
- Malformed JSON syntax is recorded correctly. A JSON `null` sidecar raises `TypeError` at line 129.
- Missing cache paths correctly return `exists=False`. The CLI still exits successfully with zero discovered panels, so its exit code alone establishes no audit completeness.
- At `35,136 × 10,458`, the principal observed-scale preparation allocations decrease from approximately **11.64 GiB to 6.29 GiB** by calculation. Full-process peak RSS remains unmeasured.
- The strict qualification path correctly rejects the **13.6887 GiB** workspace estimate under a 12 GiB allowance.

## 5. Verification boundaries and hygiene

- Verified the pinned commit and parent, with the audited source matching the checkout.
- Ran **56 synthetic pytest cases, all passing**, with eight tests deselected for file-writing requirements or unrelated D4 coverage.
- Ran additional in-memory counterexamples for first-hit classification, repeated-signal parity, historical replay, cache metadata extraction, PeMS boundaries and strict qualification.
- Scanned all 2,713 added lines for credentials and secret literals. **Zero introduced secrets identified.**
- Confirmed **zero changes** to `batch_001` through `batch_005`.
- No files modified, real-data experiments executed, remote servers contacted or scheduler jobs submitted.

**Release recommendation:** Correct the two P0 findings before executing the metadata audit. Resolve the seven open P1 findings before accepting scientific scale-out readiness.

AUDIT_VERDICT: BLOCK_P0_FOUND  
OPEN_P1_COUNT: 7

