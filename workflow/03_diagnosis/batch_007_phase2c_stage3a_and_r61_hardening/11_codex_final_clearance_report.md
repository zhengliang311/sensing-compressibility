# Tier-L Round 7 — Final Clearance Audit

**Verdict: PASS_NO_P0**

All eight previously open findings are closed for the requested execution paths. The complete offline synthetic suite passed, and independent adversarial verification confirmed the corrections.

## 1. Verification summary

| Item | Verified result |
|---|---|
| Branch | `main` |
| Audited HEAD | `6be2ba3721dec1c8a1caa777e9bab2f3a998937c` |
| Fix streams | Both merged |
| Previous findings verified | **8/8** |
| Synthetic test files | 12 |
| Tests collected | 448 |
| Tests passed | **430/430 (100%)** |
| Failed / skipped | **0 / 0** |
| Deselected | 18 |
| Historical-data tests selected | **0** |
| Cached PyArrow | 23.0.1 |
| Pytest exit code | 0 |
| Runtime | 75.45 seconds |

The suite used the requested pytest invocation with PowerShell expansion of all twelve matching files. Collection comparison independently confirmed the exclusion of all 18 historical-data cases.

## 2. P0 blockers

### P0-01 — WebTRIS decompression boundary — CLOSED

Instrumented the genuine Python 3.13 gzip decompressor and measured the underlying file descriptor position.

| Adversarial case | Result |
|---|---:|
| Uncertified gzip | **0 bytes decompressed** |
| Tampered gzip | **0 bytes decompressed** |
| Legacy mixed partition | 0 gzip opens |
| Uncompressed forbidden row | Stopped at byte **65/110** |
| Certified two-site positive control | 216 bytes decompressed successfully |
| Instrumentation calibration | Detected all 110 forbidden-block bytes |

The bounded fetcher rejected the post-cutoff response before publishing a report. Certified reports were successfully consumed.

### P0-02 — SimBench upstream contamination — CLOSED

Reproduced the original 35,136-row, eight-bus counterexample through the actual `finite_filter` producer.

| Perturbation | Original preceding value | Perturbed preceding value |
|---|---:|---:|
| First July value +0.02 | 1.000930 | 1.010930 |
| First October value +0.02 | 1.004612 | 1.014612 |

Both contaminated pickle caches were rejected before reading either measurement array.

| Checkpoint measurement | Result |
|---|---:|
| Training rows | 17,472 |
| Validation rows | 8,832 |
| Development signal bytes read | 1,683,456 |
| Q4 bytes read | **0** |
| Q4 bytes left unread | 565,248 |
| Missing boundary cells preserved | 2/2 |
| Training invariance | Exact |
| C-order and Fortran-order layouts | Both passed |

Nine invalid producer-proof combinations were rejected without reading measurements. Both supported complete-registry proofs passed. A nonfinite development prefix and a mismatched checkpoint registry were correctly rejected.

### P0-03 — EStreams underlying byte boundary — CLOSED

Measured actual unbuffered `FileIO` reads, duplicated OS descriptor offsets and genuine ZIP deflate output.

| Format | Permitted prefix | Actual raw bytes read | Excluded ZIP bytes inflated |
|---|---:|---:|---:|
| Long | 84 | **84** | **0** |
| Wide | 62 | **62** | **0** |

Both local ZIP and simulated Zenodo range-access paths excluded undated and post-2015 discharge members before opening them. Qualified development members ingested successfully.

Calibration detected the complete 102-byte long-format and 80-byte wide-format payloads when deliberately opened directly.

## 3. P1 defects

| Finding | Status | Independent verification |
|---|---|---|
| P1-03 | **Closed** | Native USGS descriptor freezing rejected all eight mutations covering dates, panel identity, station membership, provider aliases and reaches. Validation-derived arrays left frozen predictions unchanged. |
| P1-06 | **Closed** | Both scaling entry points rejected same-window `USGS-001` versus `usgs::001` and descriptive WebTRIS `735` versus `webtris::735`. Disjoint controls passed. |
| P1-07 | **Closed** | Both entry points rejected mixed TAMU MW/pu ladders through `dataset`, `panel`, `panel_id` and mixed panel-key combinations. Separate ladders passed. |
| P1-08/09 | **Closed** | The six-tributary tree recovered the complete positive eigenspace and achieved dense/CSR scoring parity. |
| P1-14 | **Closed** | Twelve-gauge Hub'Eau materialization correctly suppressed unavailable physical, directed and rewiring comparisons in both backends. |

### P1-08/09 — Spectral numerical evidence

Constructed the connected 61-node, 60-edge river tree through the project's routing function.

| Quantity | Dense | Partial / CSR |
|---|---:|---:|
| First positive eigenvalue | 0.012311659405 | 0.012311659405 |
| Positive multiplicity | 5 | 5 |
| Resolved K95 | 6 | 6 |
| K_optw | 3 | 3 |
| K_std | 5 | 5 |
| K_phys_only | 6 | 6 |
| Rank-6 physical retention | 0.9799351341185403 | 0.9799351341185404 |

- Absolute retention difference was **1.11 × 10⁻¹⁶**, below the required 10⁻¹².
- Maximum projector difference was 1.50 × 10⁻¹⁵.
- CSR boundary residual was 6.24 × 10⁻¹⁶.
- Deliberately omitting a positive eigenvector from the initial solve still recovered the complete fivefold block.

### P1-14 — Zero-routing Hub'Eau evidence

The synthetic materialization passed through the actual producer, training loader, fitting and scoring functions.

| Output | Verified result |
|---|---|
| Gauges | 12 |
| Routing edges | 0 |
| Directed controls | `unavailable_no_routing` |
| Physical topology | `unavailable_no_routing` |
| K_phys_only | `None` |
| Directed operators | Empty |
| `top_area` | Absent |
| Matched rewiring | Unavailable, zero edges |
| Artificial physical retention | Absent |
| Artificial empirical p-value | Absent |

## 4. Known issue and limitations

**One nonblocking P2 diagnostic issue remains.** In [representation.py:664](sensingcompress/v2/representation.py#L664), explicitly setting `k_max=5` on the same river tree returns a truncated multiplicity of four and captured energy of 0.80 without performing the documented lookahead. The truncation flag is correct. Audited production callers leave `k_max` unset, so this does not affect the verified execution paths.

The spectral parity check used seeded synthetic runoff because the previous audit did not provide its original signal-generation recipe. The SimBench fixture temporarily adjusted the expected bus count in memory to eight.

Clearance depends on truthful partition declarations and producer provenance. Existing SimBench caches lacking the required metadata will need qualifying unfilled checkpoints. Actual HPC cache availability, live provider responses, production memory and CUDA parity remain unverified.

## 5. Execution recommendation

**Grant offline pre-execution clearance for Stage 3A materialization and the full-horizon L1 rehearsal**, subject to existing execution authorizations and input eligibility requirements.

No repository files were modified. The pre-existing untracked `11_codex_final_clearance_report.md` remained untouched. No network, SSH, scheduler or real sealed-data access occurred.

AUDIT_VERDICT: PASS_NO_P0
OPEN_P0_COUNT: 0
OPEN_P1_COUNT: 0