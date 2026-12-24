# Tier-L Round 7 pre-execution audit

**Verdict — FAIL_BLOCKER.** I found **3 P0, 15 P1 and 5 P2 defects**. The merged build should remain on hold for remote Stage 3A materialization, hydrology acquisition and the full-horizon L1 rehearsal. The grouped D4 implementation passed its synthetic checks, although actual CUDA parity remains unverified.

## 1. Audit scope and verification

| Item | Verified result |
|---|---|
| Branch | `main` |
| Baseline | `3d81b42c` |
| Audited HEAD | `a8c78dda9efd3edb20df6d55bb100c47c25c1e18` |
| Changes inspected | 23 files, 3,728 insertions, 397 deletions |
| Offline synthetic suite | **316 passed, 0 failed, 0 skipped**, exit 0 |
| Stage 3A materializer tests | **30 passed** |
| Round 6 probes | Exit 0, with qualifications below |
| Repository modifications | None |
| Network, SSH, scheduler or sealed observations | None accessed |

The requested `-k "not real"` selector collected 325 tests. Nine selected tests actually access historical datasets. I excluded those nine to comply with the synthetic-only restriction. Consequently, **the complete 325-test selection is not certified**.

All paths below are relative to `D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility`.

---

## 2. P0 — Execution blockers

### P0-01 — WebTRIS reads sealed observation bytes

**Locations**

- `scripts/v2/materialize_stage3a_hpc.py:334–360,121`
- `scripts/v2/materialize_phase2a_canaries.py:87–100`
- `scripts/revision/webtris_12week_cache.py:443–450,733–750`

The cache producer performs bidirectional interpolation and records `min_completeness`. Consequently, the Stage 3A materializer takes the raw-report reconstruction branch.

That branch iterates complete gzip rows before inspecting their dates. The date predicate prevents excluded volumes from entering the reconstructed matrix, but the excluded observation bytes have already been read.

**Reproduction.** An instrumented synthetic stream containing an out-of-order March 4 row recorded the complete forbidden row, including volume `123456789`, before returning the permitted January volume `99`. The resulting matrix contained only `99`.

The manifest nevertheless records `sealed_windows_untouched=True`.

**Minimal fix.** Require independently addressable development-only reports or prequalified source partitions. Reject mixed gzip reports under the zero-touch requirement. Test the actual bytes consumed by the reader.

### P0-02 — SimBench’s nominal raw prefix can contain Q4-derived values

**Locations**

- `scripts/revision/simbench_power_cache.py:395–406,486,524–547`
- `scripts/v2/materialize_stage3a_hpc.py:291–293,368–389`

The existing SimBench producer applies full-year completeness selection and bidirectional interpolation before storing `X_raw`. Stage 3A accepts that array as raw measurements and reconstructs its mask from finite values.

I reproduced the contamination using the existing producer’s `finite_filter` on a synthetic 35,136-row annual signal.

| Perturbation | Original preceding value | Perturbed preceding value |
|---|---:|---:|
| Increase first July value by 1,000 | 17,471 | 17,971 |
| Increase first October value by 1,000 | 26,303 | 26,803 |

Both versions passed the Stage 3A invariance audit.

The first example contaminates training from validation. The second contaminates development validation from Q4. The prefix reader itself correctly avoids Q4 array bytes.

**Minimal fix.** Use the original unfilled power-flow prefix, retain its observation mask and establish the bus registry independently of future completeness. Otherwise require existing producer evidence establishing that the accepted cache underwent no value-changing interpolation or future-dependent selection.

Actual HPC contamination has not been established.

### P0-03 — EStreams long-format parsing consumes post-2015 payloads

**Locations**

- `scripts/v2/acquire_stage3a_hydrology.py:364–374,432–439,606`
- `tests/test_v2_stage3a_materializers.py:575–588`

For long-format discharge files, encountering a post-cutoff date invokes `stream.readline()` to consume the rest of that observation before continuing to another gauge.

**Reproduction.** An instrumented stream using the existing test layout consumed `A,invalid,invalid\n` following `2016-01-01`. The forbidden observation was excluded from the resulting calendar, while its payload was still read.

**Minimal fix.** Accept development-only long-format members or independently addressable, prequalified segments. Add a read-trace assertion to the existing mixed-date test.

---

## 3. P1 — Scientific validity and execution defects

### Scaling, prediction freeze and exposure

**P1-01 — Continuous fractional and sublinear recovery remains unreliable.**

`​sensingcompress/v2/scaling_protocol.py:277–311`  
`tests/test_v2_phase2c_scaling_and_exposure.py:418–433`

The regularizer attracts fitted locations toward observed passing counts, scaled by interval width. The existing 20% and 70% tests use floor-rounded generating laws.

Using the same eight heterogeneous training networks and the 9,000-candidate target produced the following results.

| Generating law | Expected first passing budget | Predicted probability | Result |
|---|---:|---:|---|
| 20 | 20 | 0.999998 | Pass |
| `floor(0.20 C)` | 1,800 | 0.999879 | Pass |
| `0.25 C` | 2,700 | 0.997234 | Pass |
| `floor(0.70 C)` | 6,300 | 0.999999 | Pass |
| `2√C` | 450 | ≈1 | Pass |
| `0.20 C` | 1,800 | 2.25 × 10⁻⁹ | **Fail** |
| `0.70 C` | 6,300 | 0.000667 | **Fail** |
| `C^0.75` | 1,800 | 0.290733 | **Fail** |

The continuous 20% example predicted 2,700. The continuous 70% example assigned approximately 0.999333 probability to no hit. The latter includes legitimately right-censored training observations.

**Fix.** Specify the integer versus continuous estimand explicitly, add these three regressions, and revise the passing-count regularization to respect interval and censoring uncertainty.

**P1-02 — The prospective freeze accepts newly introduced response fields.**

`sensingcompress/v2/scaling_protocol.py:652–655,691–702,720–721`  
`sensingcompress/v2/phase2c_controls.py:1236–1241`

The outcome exclusion set omits `physical_errors`, `standardized_errors`, `physical_cells` and `standardized_sites`.

With three training observations and explicit features `("log_n", "physical_cells")`, changing the target’s validation cell count from 100 to 300 changed the first-bin probability from **0.992808 to 0.00000128**.

**Fix.** Exclude all four validation-derived fields from target descriptors, feature specifications and group effects before fitting.

**P1-03 — Frozen predictions do not bind complete evaluation identity.**

`sensingcompress/v2/scaling_protocol.py:708–718,749–762`

The frozen metadata omits physical station membership, alias identity, evaluation labels and explicit window boundaries.

A target exported for a 2022 window subsequently scored against its gauge’s 2018 training window using the original target ID. Scoring returned one accepted observation.

**Fix.** Freeze supplied physical identity and evaluation-window fields and reject contradictory scoring records.

**P1-04 — Scoring can change a frozen absolute threshold.**

`sensingcompress/v2/scaling_protocol.py:473–479,713–718,749–762`

With frozen `eps_abs=0.25`, budgets `[5,10,20]` and identical errors `[0.4,0.2,0.1]`, scoring accepted both of these outcome records.

| Outcome `eps_ratio` | Baseline | Path A log loss |
|---|---:|---:|
| 0.25 | 1 | 0.853327 |
| 0.45 | 1 | 1.295713 |

The scoring path recomputes the threshold from outcome-provided fields without checking the frozen absolute threshold.

**Fix.** Use the frozen threshold directly or require the derived threshold to equal it before extracting the hit.

**P1-05 — Strict confirmation ignores the materializers’ exposure field.**

`sensingcompress/v2/exposure_ledger.py:142–153,234–245`  
`scripts/v2/materialize_stage3a_hpc.py:115–118`  
`scripts/v2/acquire_stage3a_hydrology.py:599–606`

The whitelist examines `status` and `embargo_status`, while both producers emit `exposure_status`.

A registered eligible EPA window carrying `exposure_status="DEV_EXPOSED"` passed strict confirmation with an eligible training partition.

**Fix.** Apply the same eligibility whitelist to `exposure_status` and propagate the most restrictive applicable status across confirmed aliases.

**P1-06 — Physical identities are inconsistent across audit, materialization and hydrology tiers.**

`sensingcompress/v2/exposure_ledger.py:60–65,89–94,155–168`  
`scripts/v2/audit_hpc_aliases_and_exposure.py:229–230,316–318,448–468`  
`scripts/v2/materialize_stage3a_hpc.py:361,383`  
`scripts/v2/acquire_stage3a_hydrology.py:599,620–622`

Reproduced mismatches include:

- `webtris:735` versus `webtris::735`.
- `usgs-l1:usgs::001` versus `usgs-l2:usgs::001`.
- A direct alias reference to another station’s canonical key failing to join that station unless both repeat the alias field.

Identical evaluation windows passed nested checking in the first two cases.

Conversely, the HPC audit uses unqualified local bus numbers across distinct SimBench networks. The historical registry records 1,951 shared integer IDs between L1 and L2, despite their distinct network specifications at `scripts/revision/simbench_power_cache.py:62–82`.

**Fix.** Normalize source-qualified identifiers at ingestion, resolve explicit aliases against existing canonical keys, and retain network-specific namespaces for electrical bus IDs.

**P1-07 — Scaling entry points bypass the TAMU quantity guard.**

`sensingcompress/v2/scaling_protocol.py:435–457,585–587,695–696`  
`sensingcompress/v2/exposure_ledger.py:36–57`

The direct harmonization helper correctly rejects mixed MW and pu under one ladder. The shared scaling split path never invokes it.

A synthetic TAMU MW L0 training row and pu L2 target sharing one ladder were accepted by `export_frozen_predictions`.

**Fix.** Invoke panel harmonization on the combined training and target specifications inside the shared split-validation path.

The revised HPC audit’s separate-ladder retry at `scripts/v2/audit_hpc_aliases_and_exposure.py:504–530` is correct.

### Spectral representation and sparse execution

**P1-08 — Partial eigensolving can miss a member of a repeated eigenspace.**

`sensingcompress/v2/representation.py:440–450,488–506`

The adaptive solver accepts a visible subsequent eigenvalue gap as evidence that the preceding tied block is complete. ARPACK can omit a repeated eigenvector while returning converged higher modes.

**Reproduction.** Four disconnected 40-node cycles, `k_init=5`, normalized Laplacian and alternating component signals produced:

| Quantity | Dense | Partial |
|---|---:|---:|
| Resolved K95 | 4 | 3 |
| Common-mode validation retention | 1.000000 | 0.943715 |
| Reported partial boundary gap | | 0.01231166 |
| Partial residual | | 7.86 × 10⁻¹⁶ |

**Fix.** Check the resolved nullspace dimension against the graph’s component structure and recover missing zero modes before accepting the spectral boundary.

**P1-09 — Fixed-width control comparisons remain rotation-dependent.**

`sensingcompress/v2/representation.py:361–395,579–590,642–651`  
`sensingcompress/v2/phase2a.py:80–100`  
`sensingcompress/v2/phase2c_controls.py:753–771,900`

A bandwidth selected on one operator is applied by slicing another operator’s eigenvectors. That slice can divide a tied block.

A deterministic four-by-ten-cycle example, RNG seed 12 and CV stops `[80,90,100,110]`, produced different scientific selections.

| Selection | Dense | CSR |
|---|---|---|
| Layer weights | `[1,0,0,0,0]` | `[.5,0,0,.5,0]` |
| Decoder covariance | Covariance 0.5 | Raw precision 0.4 |
| Placement covariance | Raw precision 0.4 | Ledoit–Wolf |

**Fix.** Evaluate fixed-width retention using a basis-invariant tied-block projector, with proportional energy allocation when equal comparison rank must be preserved.

**P1-10 — A mixed Stage 3A manifest can trigger premature L2 scoring.**

`scripts/v2/materialize_stage3a_hpc.py:544–556`  
`scripts/v2/run_phase2c_l0_controls.py:26–35,123–128,175–195,257–259,292–297`

Supplying the Stage 3A manifest without `--panels` selects every available panel. The default `--stage all` subsequently scores them.

A synthetic combined SimBench manifest selected L0, L1 and L2. This conflicts with the evaluation sequence in `workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/web_attachments/Round6_PathA_Review.md:21–23,35`.

**Fix.** Require an explicit L1 panel selection for the rehearsal or supply an L1-only manifest.

**P1-11 — The canonical mechanism runner cannot process Stage 3A power panels.**

`scripts/v2/run_phase2c_prescale_diagnostics.py:29–55,250–256`  
`sensingcompress/v2/phase2c_controls.py:1140–1144`

The diagnostic CLI hardcodes the original L0 panel collection and requests origin-specific weather graphs for every power dataset.

A SimBench or TAMU power input without those FeederBW-specific graphs raises `FeederBW requires origin-specific weather graphs`.

**Fix.** Restrict weather requirements to the applicable FeederBW panels and permit explicit Stage 3A panel selection.

### Hydrology

**P1-12 — Geographic proximity silently removes distinct gauges.**

`scripts/v2/acquire_stage3a_hydrology.py:538–561`

The deduplication routine uses `spatial_block_components` as confirmed physical identity.

Two synthetic gauges with different reach IDs, latitudes 51 and 51.0001, longitude 6, and drainage areas 50 and 51 were collapsed into one.

**Fix.** Remove gauges only through confirmed physical or provider aliases. Preserve proximity candidates and LamaH overlap flags separately.

**P1-13 — Zenodo extraction overwrites year-partitioned members.**

`scripts/v2/acquire_stage3a_hydrology.py:307–313,329–344,350–368`

Member selection examines the complete archive path, but extraction strips it to the basename.

A mocked ZIP containing `2012/discharge.csv` through `2015/discharge.csv` produced four identical checkpoint entries and retained only the final year.

**Fix.** Preserve relative member paths in both staging and resume records.

**P1-14 — Missing European routing is consumed as a valid directed experiment.**

`scripts/v2/acquire_stage3a_hydrology.py:574–575,592–615`  
`sensingcompress/v2/phase2c_controls.py:1191,1303–1307`

Hub’Eau and UK EA materialization creates empty routing matrices. Downstream controls activate directed comparisons based on the hydrology domain alone.

A two-gauge example returned `is_dag=True`, `K_phys_only=2` and identical forward and reversed operators.

**Fix.** Mark routing-dependent controls unavailable until genuine topology exists.

**P1-15 — Missing drainage areas generate a misleading area-based placement.**

`scripts/v2/acquire_stage3a_hydrology.py:216–226,615`  
`sensingcompress/v2/phase2c_controls.py:1022–1030`

Hub’Eau and UK EA omit drainage areas, while the materializer supplies an all-`None` area array. The placement routine interprets the presence of that key as sufficient and constructs an ID-ordered `top_area` control.

**Fix.** Omit unavailable area metadata or require usable physical areas before constructing this comparator.

---

## 4. P2 — Additional verified defects

| ID | Location and reproduction | Minimal fix |
|---|---|---|
| **P2-01** | `scripts/v2/materialize_stage3a_hpc.py:453–475,505` excludes `UnitOfAirpollutionLevel` from ingestion. A synthetic `mg/m3` series was accepted unchanged and labelled `ug/m3`. | Read and validate the declared unit before aggregation. |
| **P2-02** | `scripts/v2/acquire_stage3a_hydrology.py:624–634` stores `approved_clean_mask` inside `val.npz`. `scripts/v2/run_phase2c_l0_controls.py:64–77,193–195` searches separate flag files and silently misses this mask. | Read the embedded validation mask or emit the existing separate flag-file format. |
| **P2-03** | `sensingcompress/v2/phase2c_controls.py:911–917,1342–1348` constructs another dense validation Gram matrix even when `fit.directed` is empty. | Return immediately when no directed controls exist. |
| **P2-04** | `tests/test_v2_vertical_pilot.py:45–75` and `tests/test_v2_round2_hardening.py:25–31,57–60,112–113,284–285,378–383` select nine historical-data cases under `-k "not real"`. | Mark or name all nine consistently with the offline selector. |
| **P2-05** | `workflow/03_diagnosis/batch_006_phase2c_prescale_hardening/web_attachments/Round6_PathA_Probes.py:81–94,110–126` uses an unregistered training row for both strict-window probes and calls the legacy energy-only K95 interface for the rotation example. | Add a Round 7 regression probe using an eligible training window and explicit eigenvalues. Preserve the historical probe unchanged. |

### Additional verification defect — panel invariance

**P1 classification clarification.** The following defect is part of **P0-02’s underlying verification failure** and is included in that finding's count.

`scripts/v2/materialize_stage3a_hpc.py:77–113`  
`sensingcompress/v2/phase2a.py:35–57`

`verify_panel_builder_invariance` starts from an already constructed matrix. It cannot detect future-dependent upstream interpolation, cohort selection or graph inputs captured outside the builder.

It also uses different preprocessing from the scientific runner.

For the synthetic column `[2,3,NaN,5,6,7]`:

| Statistic | Invariance checker | Scientific runner |
|---|---:|---:|
| Mean | 4.333333 | 4.600000 |
| SD | 1.795055 | 1.854724 |

A graph callback capturing the original future value also passed all comparisons.

**Fix.** Reuse the scientific runner’s actual training preprocessing and perturb synthetic inputs before extraction, cohort selection and graph construction. Compare the resulting production artifacts.

---

## 5. Verified correct behavior

### Scaling and exposure

- Default budget ceilings passed for every candidate count from 1 through 10,458.
- At `C=50`, the positive grid is exactly `[1,2,5,10,15,20,25,35]`.
- Zero-inclusive first-hit extraction correctly returns `hit_index=1`, `positive_hit_index=0` and `floor_hit=True`.
- All-censored, single-step and constant-feature distributions remained normalized across the tested regularization strengths.
- The implemented probability interface is `predict_distribution`. There is no `predict_interval_probs` method.
- Count-support diagnostics are exported. Unsupported steps receive no free zero intercept.
- All four null comparators are present, including the architecture-matched size-only hazard.
- Standard leave-parent, leave-provider and leave-domain guards reject nested transfer.
- Direct strict-window authorization tests pass.
- For correctly stripped target descriptors, perturbing hidden outcomes produced identical frozen bytes and SHA-256. Tampering was rejected before scoring, and scoring succeeded with estimator fitting disabled.

### Materializer contracts

| Family | Verified behavior |
|---|---|
| PeMS | Correct 21-day filename selection. `_export_axes` explicitly handles `.txt` TSVs at `scripts/v2/materialize_stage3a_hpc.py:214–225`. The optional subprocess is unnecessary for TSV parsing but functional. |
| WebTRIS | Protocol 4/5 and C/F-order prefix reads passed synthetic byte-boundary tests. Explicit `log1p` restoration and duplicate aggregation work. |
| EPA | Only 2018–2022 ZIP names are selected. GMT parsing, numeric `88101` inference and duplicate station-hour means work on representative synthetic files. |
| EEA | Repository-relative path resolution matches the producer. String code `"6001"` and multi-sampling-point means work. Instrumented inflation stopped at 175,424 bytes, exactly the synthetic header plus 43,824 float32 observations. |
| TAMU | Producer contracts match `load_mw` and `voltage_pu`. Missing `unit` metadata is handled appropriately. The 10,000-node producer confirms `voltage_pu` at `scripts/path_b_tamu_voltage_cache_10k.py:395–424`. |
| SimBench | The producer confirms `voltage_vm_pu` at `scripts/revision/simbench_power_cache.py:537–550`. Q4 array-prefix exclusion works. P0-02 concerns upstream preprocessing. |

### Spectral, RMSE and D4

The original four-by-400-cycle example now returns `K95=4` in both paths, with validation retention approximately 1. The partial solution reports boundary multiplicity four. Explicit eigenvalue-aware rotation and tie-expansion tests pass.

The dual canonical curves correctly use frozen training baselines, physical RMSE, equal-site standardized RMSE and zero-budget climatology. Unsupported standardized targets are excluded.

The ordinary synthetic dense/CSR regression passes CV, placement, service-curve and Q3 comparisons. P1-09 identifies a separate degenerate case.

The D4 implementation correctly includes the seven requested variants, keeps `D4_matched_random_mask` separate, and implements constrained-only and fallback-only scores, sentinel negative mass, row-sum diagnostics and paired CPU comparison. The grouped synthetic CPU run passed.

---

## 6. Resource and provider limitations

### Sparse execution remains substantially dense

The CSR setting propagates through the graph-layer construction and scientific runner. Several computational stages still allocate dense square matrices.

| Allocation | Exact location |
|---|---|
| CV Gram matrices and dense spectral fallback | `sensingcompress/v2/representation.py:367–383,434–450,488–491` |
| PCA and retained spectral controls | `sensingcompress/v2/representation.py:572–590` |
| Covariance, graph-prior inversion and precision | `sensingcompress/v2/placement.py:20–31,42–74,142–156` |
| Distances, Schur updates and MI | `sensingcompress/v2/placement.py:316–330,367–370,540–585` |
| Multiple retained covariance matrices | `sensingcompress/v2/phase2c_controls.py:1036–1047,1122–1133` |

One float64 square matrix requires approximately **229.0 MiB at N=5,479** and **834.4 MiB at N=10,458**. Several coexist during CV and final fitting.

I found no unconditional conversion of all five CSR graph layers into dense adjacency matrices. Full scientific-runner peak memory remains unmeasured. The historical single-pass benchmark cannot establish resource sufficiency for the full rehearsal.

### Live hydrology endpoint compatibility

The following request construction is confirmed directly from `scripts/v2/acquire_stage3a_hydrology.py`.

| Endpoint | Lines | Offline finding |
|---|---:|---|
| NWIS `/site/` | 205–207 | Receives US date filters |
| NWIS `/dv/` | 237–240 | Correct daily discharge dates and statistic |
| NLDI navigation | 253–262 | Receives additional `startDT` and `endDT` |
| Hub’Eau station inventory | 215–222 | Receives observation-specific date parameters |
| Hub’Eau `/obs_elab` | 241–244 | Correct requested development bounds |
| UK EA measures inventory | 223–226 | Receives `mineq-date` and `maxeq-date` |
| UK EA readings | 245–249 | Correct requested development bounds |
| Zenodo catalogue and content | 50–56,292–296,346–360 | Catalogue redirects disabled. Content and range requests follow redirects by default. Range access requires HTTP 206. |

The mock tests explicitly accept several inventory parameters whose live schemas remain unverified. I cannot establish actual HTTP rejection under the required network prohibition. These are unresolved compatibility risks, excluded from the verified defect counts.

Use endpoint-specific parameter sets, retaining mandatory date ceilings on observation requests. Confirm that the Zenodo inventory actually contains independently retrievable development discharge members before acquisition.

Pagination preserves the original filters, rejects changed bounds and validates returned dates before checkpointing. The tested conversion factors are correct:

- USGS — `0.028316846592`
- Hub’Eau — `0.001`
- UK EA — `1.0`

## 7. Execution recommendation

Close the three sealed-window blockers first. Then correct prediction identity, exposure integration, spectral multiplicity and the L1-only execution path before committing full-horizon cluster resources.

The Round 6 probe exited successfully, but its legacy rotation example still prints different results, and its strict-confirmation examples reject the training record before exercising the intended target status. **It does not establish that every Round 6 counterexample is resolved.**

No remote execution was initiated. Actual HPC file compatibility, live provider responses, full-scale memory and CUDA parity remain unverified.

AUDIT_VERDICT: FAIL_BLOCKER
OPEN_P0_COUNT: 3
OPEN_P1_COUNT: 15

