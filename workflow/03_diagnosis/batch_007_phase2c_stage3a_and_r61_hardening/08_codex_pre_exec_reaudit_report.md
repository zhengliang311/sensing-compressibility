# Tier-L Round 7 — Post-Fix Re-Audit

**Verdict — FAIL_BLOCKER.** The merged implementation passes the complete requested synthetic suite. However, adversarial verification identified **3 remaining P0 blockers and 5 distinct P1 defects**. Remote materialization and the full-horizon L1 rehearsal should remain on hold.

## 1. Verification results

| Item | Verified result |
|---|---|
| Branch | `main` |
| Audited HEAD | `558d965ab76d09229fa1580782128462454e23d3` |
| Fix streams | A, B and C merged |
| Prior findings examined | 23/23 |
| Synthetic test files | 12 |
| Tests collected | 409 |
| Tests passed | **391/391** |
| Failed / skipped | **0 / 0** |
| Deselected | 18 |
| Historical-data cases accidentally selected | **0** |
| Pytest exit code | 0 |
| Runtime | 82.95 seconds |

The final run used `python -B -m pytest -p no:cacheprovider -k "not real"` with all twelve `test_v2_*.py` files and locally cached PyArrow 23.0.1.

An initial stdin-based launcher caused four Windows multiprocessing failures. The standard module invocation resolved all four without repository changes.

## 2. Remaining P0 blockers

### P0-01 — WebTRIS buffered decompression consumes forbidden observations

**Status — OPEN**

`scripts/v2/materialize_stage3a_hpc.py:432–457,502–525`

The legacy mixed-report filename is correctly rejected before opening. Development-only reports and bounded fetching are also implemented correctly.

However, the new regression replaces `gzip.open` with an unbuffered synthetic stream at `tests/test_v2_stage3a_materializers.py:305–313`.

I repeated its exact mispartitioned-row example using genuine gzip compression and instrumented the decompressor.

| Measurement | Result |
|---|---:|
| End of forbidden date | Byte 65 |
| Bytes decompressed before rejection | 110 |
| Forbidden volume `123456789` decompressed | **Yes** |
| Legacy mixed-report handles opened | 0 |

The parser rejects the date correctly, but the underlying decompressor has already consumed the observation.

**Required correction:** Establish development-only partition eligibility before decompression. Verify the actual decompression boundary in the regression.

### P0-02 — SimBench pickle fallback still accepts future-contaminated values

**Status — OPEN**

- `scripts/revision/simbench_power_cache.py:365–369,395–406,486,524–550`
- `scripts/v2/materialize_stage3a_hpc.py:97–141,329–357`

The unfilled checkpoint path works correctly. The fallback's claimed zero-interpolation evidence remains insufficient.

`failed_powerflows` counts exceptions. A successful solver call can supply nonfinite bus values, which the annual `finite_filter` subsequently interpolates.

I passed a synthetic 35,136-row, eight-bus annual signal through the actual producer filtering and materializer. All buses were in service, and `failed_powerflows=0`.

| Perturbation | Original preceding value | Perturbed preceding value |
|---|---:|---:|
| First July value +0.02 | 1.000930 | 1.010930 |
| First October value +0.02 | 1.004612 | 1.014612 |

Both contaminated versions passed the zero-interpolation proof and invariance check. Both missing observations became `mask=True`.

The checkpoint path preserved both missing cells as `NaN` with `mask=False`.

The preprocessing correction itself is successful. The original example now produces mean `4.600000` and SD `1.854724`, and a future-capturing graph callback is rejected. The production invariance check still begins downstream of annual cache filtering.

**Required correction:** Require the unfilled checkpoint or actual producer evidence establishing pre-filter finiteness and a future-independent complete bus registry.

### P0-03 — EStreams buffered readers consume post-2015 payloads

**Status — OPEN**

`scripts/v2/acquire_stage3a_hydrology.py:353–366,383–402,422–432,480–500`

The revised date parser correctly raises for mixed long-format files and stops for chronological wide-format files.

I repeated the regression with a buffered reader and genuine deflated ZIP member.

| Format | Permitted prefix | Underlying bytes read | ZIP bytes inflated |
|---|---:|---:|---:|
| Long | 84 | 102 | 102 |
| Wide | 62 | 80 | 80 |

Both paths consumed the forbidden `A,invalid,invalid` payload beneath the parser.

The existing test at `tests/test_v2_stage3a_materializers.py:871–889` observes only the parser-facing stream.

**Required correction:** Require independently qualified development-only discharge members for compressed inputs and enforce the byte boundary at the underlying reader for uncompressed inputs.

## 3. P1 findings

| ID | Status | Verification |
|---|---|---|
| P1-01 | **Closed** | All eight generating laws recover the expected budget. |
| P1-02 | **Closed** | All four validation-derived response fields are excluded and rejected as predictors and group effects. |
| P1-03 | **Open** | Native materializer evaluation identity remains incompletely frozen. |
| P1-04 | **Closed** | Contradictory thresholds are rejected. Raw errors use frozen `eps_abs`. |
| P1-05 | **Closed** | Strict confirmation enforces `exposure_status` and propagates restrictive alias exposure. |
| P1-06 | **Open** | Legacy L0 and Stage 3A physical identifiers still fail to join. |
| P1-07 | **Open** | TAMU harmonization can be bypassed using the diagnostic runner's actual schema. |
| P1-08 | **Open** | The nullspace fix succeeds, but repeated positive eigenvalues remain incomplete in a reachable case. |
| P1-09 | **Partial** | Projector arithmetic is corrected. P1-08 still causes fixed-rank retention divergence. |
| P1-10 | **Closed** | Mixed manifests require explicit selection. L2 requires explicit authorization. |
| P1-11 | **Closed** | SimBench and TAMU mechanisms run without FeederBW weather inputs. |
| P1-12 | **Closed** | Distinct nearby gauges survive. Confirmed aliases are deduplicated. |
| P1-13 | **Closed** | All four year-partitioned ZIP members survive extraction and resume. |
| P1-14 | **Open** | Directed comparisons are suppressed correctly, but empty routing still produces physical rewiring results. |
| P1-15 | **Closed** | Missing and unusable drainage areas no longer generate the original comparator. |

P1-08 and the remaining P1-09 discrepancy share one demonstrated root cause and count once.

### P1-03 — Native evaluation identity bypass

`sensingcompress/v2/scaling_protocol.py:730–748,843–858`

The canonical `window_start`, `window_end`, `physical_station_ids` and alias fields are correctly protected.

The merged producers also supply these fields:

- `val_date_range`, `site_ids`
- Hydrology `panel`, `val_start`, `val_end`, `provider_ids`, `reach_ids`

These native fields are omitted from frozen identity.

Using synthetic materializer output, I froze a 2022 USGS target and changed its native validation dates to 2018. Scoring accepted **one observation**. Changing native station membership and hydrology panel identity also passed.

**Correction:** Normalize the actual producer descriptors into the frozen evaluation identity before fitting and scoring.

### P1-06 — L0-to-Stage-3A overlap remains undetected

`sensingcompress/v2/exposure_ledger.py:68–75,168–185`

The requested single-colon normalization, USGS L1/L2 normalization, asymmetric alias resolution and electrical network namespacing all pass.

The earlier materializers still produce different representations.

| L0 identity | Stage 3A identity | Same-window transfer |
|---|---|---|
| `USGS-001` | `usgs::001` | Incorrectly accepted |
| `735` with descriptive WebTRIS source | `webtris::735` | Incorrectly accepted |

Both `evaluate_scaling_protocol` and `export_frozen_predictions` accepted these examples. Canonicalizing the L0 identity caused both to reject the overlap.

The relevant producers are `materialize_phase2b_canaries.py:243–262` and `materialize_phase2a_canaries.py:145–166`.

**Correction:** Normalize the existing L0 provider identifiers consistently with Stage 3A, including the USGS OGC prefix.

### P1-07 — TAMU diagnostic-schema bypass

- `sensingcompress/v2/exposure_ledger.py:44–65`
- `sensingcompress/v2/scaling_protocol.py:486–510`
- `scripts/v2/run_phase2c_prescale_diagnostics.py:53–69`

The shared scaling split correctly invokes harmonization. Its provider identification overlooks `panel` and `panel_id`.

| TAMU identification field | Same-ladder MW/pu result |
|---|---|
| `dataset` | Correctly rejected |
| `panel` | Incorrectly accepted |
| `panel_id` | Incorrectly accepted |

Both scaling entry points reproduced the bypass. The Stage 3A materializer itself assigns the correct separate ladders.

**Correction:** Recognize the diagnostic runner's panel identifiers during harmonization.

### P1-08/09 — Positive eigenspace multiplicity remains incomplete

`sensingcompress/v2/representation.py:422–446,527–575,609–638`

The original four-by-40-cycle nullspace regression now passes with `K95=4`, multiplicity four and retention 1. The two seed-12 four-by-ten-cycle regressions also pass.

A connected synthetic river tree with six equal-length tributaries draining to one outlet exposed a remaining failure. The graph was constructed through the project's routing function.

| Quantity | Dense | CSR partial |
|---|---:|---:|
| Nodes | 61 | 61 |
| First positive eigenvalue multiplicity | 5 | 4 |
| Resolved K95 | 6 | 5 |
| Boundary residual | — | 7.10 × 10⁻¹⁶ |

The partial solver accepts a subsequent gap despite omitting one positive mode.

I also reproduced the downstream consequence through `fit_panel` and `score_panel`, using automatically selected ranks.

| Quantity | Dense | CSR |
|---|---:|---:|
| K_optw | 3 | 3 |
| K_std | 5 | 5 |
| K_phys_only | 6 | 6 |
| Physical retention at rank 6 | 0.97959834 | 0.97756715 |

**Correction:** Resolve repeated positive eigenspaces before accepting the partial spectral boundary. The proportional projector implementation is correct when supplied with the complete block.

### P1-14 — Empty routing still generates physical evidence

`sensingcompress/v2/phase2c_controls.py:1149–1161,1242–1254,1389–1394`

A synthetic twelve-gauge Hub’Eau materialization passed through the actual training loader and scoring controls.

| Output | Result |
|---|---:|
| Routing edges | 0 |
| Directed controls | Correctly unavailable |
| Directed operators | Empty |
| `top_area` | Absent |
| K_phys_only | 12 |
| Physical retention at rank 8 | 0.666667 |
| Rewiring attempts | 0 |
| Rewiring empirical p-value | 1.0 |

The physical retention equals `8/12` because the empty physical layer yields a fully degenerate operator. The reported rewiring comparison contains no topology experiment.

**Correction:** Mark physical-only bandwidth and matched physical rewiring unavailable alongside directed comparisons when the routing graph is empty.

## 4. Scaling recovery

All eight P1-01 regressions passed for the requested heterogeneous training networks and target `C=9000`.

| Generating law | Expected budget | Predicted probability |
|---|---:|---:|
| Constant 20 | 20 | 0.999938 |
| floor(0.20C) | 1,800 | ≈1 |
| Continuous 0.20C | 1,800 | 0.999741 |
| Continuous 0.25C | 2,700 | 1.000000 |
| floor(0.70C) | 6,300 | 1.000000 |
| Continuous 0.70C | 6,300 | 0.999697 |
| 2√C | 450 | 1.000000 |
| C^0.75 | 1,800 | 0.999970 |

The continuous 70% example correctly retains seven observed hits and one right-censored training observation at `C=786`.

## 5. P2 findings

| ID | Status | Verification |
|---|---|---|
| P2-01 | **Closed** | EEA rejects `mg/m3` and missing units before series ingestion. Compatible microgram units pass. |
| P2-02 | **Closed** | Embedded USGS approval masks reach scoring correctly. A synthetic rotation decreased from 730 to 366 clean cells. |
| P2-03 | **Closed** | Empty directed scoring returns before Gram allocation. |
| P2-04 | **Closed** | All nine previously misselected historical cases are deselected. |
| P2-05 | **Closed** | Eligible-training strict-confirmation probes reach the intended targets. Eigenvalue-aware rotation retains K95=2 and energy 1. The historical probe remains unchanged. |

## 6. Hydrology endpoint compatibility

All requested endpoint-construction corrections passed offline request capture.

| Endpoint | Verified construction |
|---|---|
| NWIS site and daily values | Development date bounds retained |
| NLDI navigation | Only `f=json` and `distance=1000` |
| Hub’Eau station inventory | Only `size=2000` |
| Hub’Eau observations | Development date bounds retained |
| UK EA measures | Flow, period, mean and pagination parameters |
| UK EA readings | Development date bounds retained |
| Zenodo | HTTPS redirects supported with range parameters preserved |

Observation redirects and pagination attempts to change date ceilings are rejected.

## 7. Execution recommendation and limitations

**Keep execution on hold.** Close the three byte-isolation and upstream-contamination blockers first, followed by producer-schema harmonization, positive spectral multiplicity and unavailable physical controls.

Live provider acceptance, actual HPC cache contents, peak production memory and CUDA parity remain unverified. The SimBench counterexample establishes an insufficient acceptance condition. Actual HPC contamination remains unknown.

No repository files were modified. The pre-existing untracked `08_codex_pre_exec_reaudit_report.md` remained untouched. No network, SSH, scheduler or real sealed observations were accessed.

AUDIT_VERDICT: FAIL_BLOCKER  
OPEN_P0_COUNT: 3  
OPEN_P1_COUNT: 5