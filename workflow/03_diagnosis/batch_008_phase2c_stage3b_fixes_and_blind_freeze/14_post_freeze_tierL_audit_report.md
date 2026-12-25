# Round 8 Post-Freeze Tier-L Forensic Audit

**Verdict — PASS_NO_P0. Two P1 findings remain open.**

Audited `main` at `b74d85f3ca99f3a49f952f3694ccb6dff0eac2f8`, covering all six code commits since `e222ba1d`, nine modified Python files and all 14 committed receipts.

## 1. Zero-leakage and Stage 3C authorization

| Verification | Result |
|---|---|
| All five mandatory L2 authorization inputs | PASS |
| Authorization before validation access | PASS |
| Blind `sys.addaudithook` enforcement | PASS |
| Composite target identity matching | PASS |
| Four sealed-status exclusions | PASS |
| Retrospective EPA separation | PASS |
| FeederBW canonical L0 mapping | PASS |
| Non-L2 validation partition verification | **P1-01** |

The L2 authorization chain remains intact. All six committed allowlist entries matched their roster identities. Independent synthetic challenges rejected 96/96 sealed-status variations.

The blind hook intercepted attempted validation opens and released correctly after rejection.

## 2. Numerical verification

Independent synthetic probes produced the following results.

| Probe | Maximum orthogonality error | Maximum eigenpair residual |
|---|---:|---:|
| Subnormal bridge, deflated solver | 1.33 × 10⁻¹⁵ | 2.09 × 10⁻¹⁵ |
| Disconnected forest, 6,150 sites | 2.22 × 10⁻¹⁶ | 7.04 × 10⁻¹⁶ |

Full unshifted dense eigenpairs were bit-identical. Deflated eigenpairs preserved the eigenspace to machine precision, with a maximum projector difference of `1.19e-15`.

The requested unconditional oversized-component refusal failed, as detailed in P1-02.

## 3. Receipt reconciliation

### Stage 3A and mechanistic extraction

| Check | Verified result |
|---|---:|
| USGS daily cache files | 8,996 |
| USGS daily rows | 14,934,532 |
| Invalid parameter, statistic, date and unit counts | 0 / 0 / 0 / 0 |
| USGS CONUS eligible sites | 7,780 |
| USGS Mississippi eligible sites | 2,508 |
| Hub'Eau eligible sites | 2,273 |
| WebTRIS L0 / L1 / L2 eligible sites | 728 / 3,105 / 6,080 |
| Mechanistic panels | 20/20 |
| Canonical curves | 300/300 |
| Q3 Option A false-feasible declarations | 0/375 |
| Q3 Option A false abstentions | 124/499 achievable |

USGS row accounting reconciles exactly. The 14,919,881 returned site-days plus 14,651 duplicate rows reproduce the audited total.

All six materialized panel counts agree with the roster. Both available continental L2 validation commitments match their manifests.

### Rehearsal

| Check | Result |
|---|---|
| Freeze commitment `36d22909…` | MATCH |
| Blind validation opens | 0 |
| Adversarial rejections | 4/4 |
| Distinct slices | 12/12 |
| Scored targets | 108/108 |
| Recomputed model-versus-null metric differences | 1,728/1,728 consistent |
| `path_a_common_size_prior` beating all six nulls | 9/12 |

All three losses occurred on the physical metric at `eps_ratio=0.50`, across the three placements. Both proper log score and achievability Brier score reproduce the 9/12 result.

### Definitive Stage 3B freeze

| Commitment | Verified reference |
|---|---|
| Roster | `78f8e59c…` |
| Descriptor export | `cf7c82fc…` |
| Primary freeze | `80baa188…` |
| Retrospective freeze | `82955a21…` |

All four locally available file-level SHA-256 digests match the remote ledger byte for byte.

| Target | Novel sites | Classification |
|---|---:|---|
| `eea_europe_L2` | 357 | Fresh real |
| `webtris_all_active_L2` | 2,975 | Fresh real |
| `usgs_conus_L2_q` | 5,272 | Fresh real |
| `tamu_voltage_N10000` | 10,000 | Descriptive synthetic |
| `simbench_L2` | 10,456 | Descriptive synthetic |
| `epa_us_L2` | 285 | Retrospective |

The primary suite contains 180 target records across 12 slices and ten models, with **51/51 fitted training observations per slice**. The retrospective suite contains 36 target records, with **45/45 fitted observations per slice**, excluding both EPA training panels and parent group `epa`.

Both suites reconcile with the committed allowlist. All reported blind validation-open counters are zero.

## 4. Offline regression

Executed with the requested environment variables, cached PyArrow 23.0.1, single-threaded BLAS, disabled pytest cache and `-k "not real"`.

| Execution | Result |
|---|---|
| Four requested pytest modules | **229 passed, 0 failed, 0 skipped** |
| Pytest runtime | 167.49 seconds |
| Pytest exit | 0 |
| `Round7_TierW_Probes.py .` exit | 0 |
| Post-test audited-file comparison against HEAD | Unchanged |

## 5. Findings

### P0 — None

No demonstrated L2 validation leakage, sealed-status authorization failure, frozen commitment mismatch or corrupted numerical result.

### P1-01 — Non-L2 rehearsal outcomes can retain an incorrect validation commitment

**Locations:** `scripts/v2/run_phase2c_prescale_diagnostics.py:97–107,139–142,295–298,400`; `sensingcompress/v2/phase2c_controls.py:1238–1243,1352,1381–1382`.

The new non-L2 roster branch compares the recorded manifest and roster commitments and verifies training and metadata files. It skips verification of the actual validation archive when predictions are empty.

An independent in-memory synthetic reproduction doubled only the L1 validation measurements.

| Observation | Original | Modified |
|---|---:|---:|
| Actual archive digest | `cba56a50…` | `0bfb3248…` |
| Zero-budget RMSE | 4.190 | 8.448 |
| Commitment retained in curves | `cba56a50…` | `cba56a50…` |
| Successful scoring | 36/36 | 36/36 |

**Correction:** Verify the L1 validation archive against its existing committed digest before generating roster-bound outcomes.

### P1-02 — Oversized connected components can trigger unrestricted whole-matrix densification

**Locations:** `sensingcompress/v2/representation.py:463–467,503–512,710–719`; `tests/test_v2_phase2c_sparse_production.py:798–808`.

When the largest component exceeds 6,144 sites, `_block_diagonal_eigh()` returns `None`. Both callers can subsequently densify the entire matrix.

A synthetic 6,145-site path plus one isolate reached `toarray()` on the complete `6146 × 6146` matrix in both callers. Allocation was intercepted.

The existing regression verifies refusal following an injected invalid `evr` result. That narrower fallback restriction works.

**Correction:** Enforce the requested oversized-component refusal before whole-matrix densification and test it without injecting solver corruption.

### P2-01 — Strict bit-exact parity is unsubstantiated for shifted deflation

**Locations:** `sensingcompress/v2/representation.py:612–619`; `tests/test_v2_phase2c_sparse_production.py:746–752`.

The bridge fixture produced dense and sparse retention values of `0.923500858830148` and `0.9235008588301481`. The original `1e-12` numerical tolerance passes. The difference is one floating-point unit.

### P2-02 — Hub'Eau acquisition lacks documented LamaH registry comparison

**Locations:** `results/hubeau_L1_q_manifest.json:49–50`; `scripts/v2/acquire_stage3a_hydrology.py:620–647`.

The manifest records `lamah_overlap_count=0` alongside `lamah_registry_available=false`. This acquisition receipt cannot establish zero physical overlap. The separate rehearsal crosswalk is unavailable for independent inspection.

### P2-03 — Rehearsal receipt omits the producer's exclusion field

**Locations:** `scripts/v2/run_stage3b_blind_freeze.py:424–429`; `results/rehearsal_scored_report.json:15448–15454`.

The committed producer writes `excluded_parent_groups`, while the archived report omits it. The recorded training parents remain internally consistent across all 12 slices.

## 6. Evidence limitations

The full roster, descriptor export and two frozen prediction payloads listed in `results/stage3b_remote_artifact_sha256.txt:13–16` are absent from the committed receipts. Their canonical commitments agree across available records, but independent payload rehashing was unavailable offline.

Neither P1 finding establishes that the historical rehearsal data changed or that the definitive freeze was contaminated.

No repository files were edited, no network or remote commands were executed, and pre-existing working-tree changes were preserved.

AUDIT_VERDICT: PASS_NO_P0  
OPEN_P0_COUNT: 0  
OPEN_P1_COUNT: 2