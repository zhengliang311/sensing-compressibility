# Round 18 | Tier-W WebTRIS release ruling

**Issued at `2027-01-02T11:32:54+00:00` · Phase 3 · `phase3_tier3_webtris_v1`**

**Decision.** I ratify Option 1 for P0-05 and verify the Tier 3A freeze at the receipt level. I authorize **one WebTRIS acquisition and one offline scoring attempt** for the three frozen scales under the conditions below. No change to the scientific calendar, frozen registry or Tier 3A artifacts is required. The two P1 findings outside the strict WebTRIS path require targeted corrections before overall Phase 3 closure.

**Scope.** This is a new, prospective Phase 3 authorization issued after hydrology was read out and the prior manuscript was signed off. The [roadmap](https://github.com/zhengliang311/sensing-compressibility/blob/0b7b380efc1ca39dbb26ca6e2617edd9c3a6438b/workflow/ROADMAP.md#L125-L169) records both the earlier stop and the subsequent mandate for an additional study. This decision supersedes the prior traffic seal solely for the named WebTRIS extension. It preserves the Round 17 custody caveat, all three negative primary results and their original decision family. Disclose the timing. No traffic finding can rescue a failed earlier endpoint. PeMS from 11 May 2026 remains sealed and deferred. No other product, period, alternate cohort, calibration or rerun is authorized.

## 1. What the evidence verifies

The [Git comparison](https://github.com/zhengliang311/sensing-compressibility/compare/8852264c9fe79f85d1198ec9b815d0fb4f83aa1b...0b7b380efc1ca39dbb26ca6e2617edd9c3a6438b) covers 22 commits, 43 added files and a roadmap update. No pre-existing scientific module, Phase 2D specification or diagnosis batch 001–017 changed relative to the requested baseline. Tier-L's larger historical diff uses an earlier reference that predates the batch 016 and 017 additions.

| Object | SHA-256 | Scope |
|---|---|---|
| [Canonical sealed specification](https://github.com/zhengliang311/sensing-compressibility/blob/0b7b380efc1ca39dbb26ca6e2617edd9c3a6438b/configs/phase3_tier3_webtris_spec.json) | `027f3db5e82fc70f384b808c0a74c72e4e3df65ce6a49430424754b9690c6224` | Recomputed and checked against code |
| Canonical Phase 2D registry | `cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977` | Recomputed and bound to protocol |
| Tier 3A manifest | `8feeac59433d21525e5b071487482a2b4e797484e2ec77a7bf2257e3ed435028` | Committed inside receipt, external rehash reported |
| Tier 3A receipt | `74edf3e4a48b05ba71e2e85ae673c6145ef30dde7a373d0f93c3358dc5485248` | Recomputed excluding its own digest |
| Initial journal | `4ecb3d3997387e2184c2d5b2f8ed4d3677b0e04f758327afd90e96591015d2d0` | Recomputed excluding its own digest, one event |
| Tier-L report | `e4bbb4a5d3fb43161abcfa8a80812d6790cd4fce81a4b3b52bab3d68ac8426ac` | Exact uploaded and committed bytes |

The freeze event at 2027-01-02 10:40:22.900678 UTC binds the receipt. The receipt, event and initial journal have `eval_authorized=false`. The packet reports no evaluation raw directory, all forecasts frozen, zero registered overlap through 24 March 2024, six distinct DEV input digests and 21 distinct decoder artifacts. The method and budget paths and verification flags align exactly with the pinned generator.

| Scale | Frozen sites | Level-1 forecasts | Design / evaluation disks | Artifacts |
|---|---:|---:|---:|---:|
| M25 L0 | 728 | 36 | 4 / 4 | 1 D1, 3 D3, 3 D4 |
| Major motorways L1 | 3,105 | 36 | 6 / 6 | 1 D1, 3 D3, 3 D4 |
| All active L2 | 6,080 | 36 | 6 / 6 | 1 D1, 3 D3, 3 D4 |

**Line endings explain the apparent raw hash discrepancy.** Git's LF specification hashes to `6d759dc8673383e4015a1adef835def1e447fdfeeb09c46eb0bb7be9903399b8`. CRLF serialization reproduces Tier-L's `664983e05d6e7583143a73823b21627d919766434fcd2cd40810b39ec1312ce8`. The uploaded and Git receipt bundles likewise match after LF normalization. Use canonical JSON where the protocol calls for it and exact file bytes for review documents and external artifacts.

**Limit of the verification.** The compact packet contains no full external manifest, training arrays, decoder binaries or raw host access history. I verified the commitments, inventory, code, registered dates and internal consistency. Host rehashes, the physical seal, actual roster intersection and the no-access history depend on the custodian's records. The 153 passing tests are Tier-L's result. I ran targeted synthetic and numerical checks separately. I did not access evaluation data, issue the custodian's external grant, run acquisition, score or change the repository.

## 2. P0-05 | Narrow exception for date-only transport

For `webtris_uk_2024_04_01_to_2024_06_30` only, the unfiltered scientific source presented to the registry is the custodian's complete in-window archive. I explicitly allow the unavoidable transient arrival of the four preceding quarter-hour positions from the first UK local day. This prospectively qualifies the [general unfiltered-source rule](https://github.com/zhengliang311/sensing-compressibility/blob/0b7b380efc1ca39dbb26ca6e2617edd9c3a6438b/sensingcompress/v2/phase2d_registry.py#L187-L216). Record both extents. The wire minimum still fails that rule if submitted directly.

[National Highways' API documentation](https://webtris.highwaysengland.co.uk/api/swagger/ui/index) specifies day-level start and end parameters. Use only the frozen site roster with `01042024` through `30062024`. The [pinned implementation](https://github.com/zhengliang311/sensing-compressibility/blob/0b7b380efc1ca39dbb26ca6e2617edd9c3a6438b/sensingcompress/v2/phase3_tier3_webtris_custody.py#L843-L1001) deserializes the entire JSON page in memory. Its timestamp guard skips the four positions before accessing the row's volume field, converting it numerically or writing it. Describe this honestly. No response-body logs, cached wire pages, pre-window rows, summaries of their values or manual viewing are permitted. The writer includes in-window `Avg Speed`. It may remain solely as a sealed incidental source column in that archive. No analysis, QC decisions, inspection, export or scoring using speed is authorized. The sole outcome is vehicle count per 15 minutes.

| Boundary or block | Time in UTC | Quarter-hour positions |
|---|---|---:|
| Transport exclusion | 31 March 23:00 through 23:45, inclusive | 4 |
| Block 1 | [1 April 00:00, 1 May 00:00) | 2,880 |
| Block 2 | [1 May 00:00, 31 May 00:00) | 2,880 |
| Block 3 | [31 May 00:00, 30 June 23:00) | 2,972 |
| Scientific grid | 1 April 00:00 through 30 June 22:45, inclusive starts | 8,732 |

A full synthetic replay of 8,736 rows used guards that raise on either payload-field lookup for the excluded rows. Exactly four were dropped and all 8,732 expected values and CSV records survived in order. The unchanged registry accepted the archive and rejected the wire start and exclusive end. Out-of-range local dates, interval 96, a DST gap and a fold were rejected.

The first wire interval starts **167 hours** after the exclusive legacy end of 25 March 00:00 UTC. The first retained interval starts **168 hours** later than the legacy end. There is no overlap. The last block is 30 days and 23 hours. Shifting to 2 April local would unnecessarily discard 92 eligible positions and leave 8,640. No refreeze is warranted.

## 3. Conditions of the one-use authorization

These are preflight and operating conditions of this approval. They do not require another review on a clean match. Any failed condition or interrupted stage stops the release for review.

1. **Before first access**, verify the clean [execution pin](https://github.com/zhengliang311/sensing-compressibility/commit/0b7b380efc1ca39dbb26ca6e2617edd9c3a6438b), sealed specification, initial journal head and original receipt. Rehash the manifest, all 21 binaries and six DEV files on the host. Verify the fixed Stage 3B source, 108 forecasts, nested rosters, 8 km disjoint design and evaluation disks, and 0444/0555 seals. Reconcile subsequent reuse, station aliases and access history from existing custody records. The registered overlap function checks registered calendars and roster inclusion. It cannot certify unlogged later reuse. Do not probe the provider for preflight.
2. **External authorization.** After receiving this decision and completing preflight, the custodian may issue the seven-field JSON specified in the sealed configuration. Set `authorized=true`, use the canonical spec and receipt pins above, and copy the complete nested DEV digest map. Use the exact Tier-L digest above and the SHA-256 of this entire unchanged UTF-8 Markdown file for `tier2_web_review_sha256`. Set `authorization_issued_at_utc` to the actual grant issuance time after this review and before access. Record the grant's canonical digest. The [code](https://github.com/zhengliang311/sensing-compressibility/blob/0b7b380efc1ca39dbb26ca6e2617edd9c3a6438b/sensingcompress/v2/phase3_tier3_webtris_custody.py#L756-L840) checks the review digest formats and UTC syntax. External verification must establish actual review bytes, chronology and approval. Keep the initial receipt unchanged.
3. **One online custodian.** Acquire only the 6,080-site union and project L0/L1 without further requests. Use the exact page and retry logic, with at most five attempts per identical page for specified transient errors. Log request metadata, statuses, page continuity, timestamps, genuine empty responses and retries without response bodies. No replacements, boundary expansion, separate panel crawls, skipped failures, new extraction, resume after a stopped task or automatic requeue.
4. **Before scoring**, reconcile the discard audit, absence, duplicates and missing volume with the site and page records. The 53,090,560 scheduled cells and 24,320 expected discarded rows presume a complete unique wire grid. Missing or duplicate source rows change observed counts. Preserve actual counts, justify deviations and verify no other outside-window rows survived. Preserve the existing duplicate rule and report its impact. Check all raw-file hashes, panel masks, roster order and identical shared values. Keep outcome payloads closed to analysts.
5. **One separate offline scorer.** Use the identical grant and the same journal, no network, no requeue, one persistent score reservation and read-only inputs. Preserve all five events in order, the completed acquisition marker, manifest, complete evaluation and summary hashes. Stop on any discrepancy or failure. There is no discretionary second attempt, recalibration, threshold change, selective rerun or replacement of an unfavorable result.

The two portfolio corrections below are outside the authorized acquisition and scorer path. Keep this release pinned independently of subsequent portfolio changes.

## 4. Portfolio evidence and remaining corrections

The [committed compact results](https://github.com/zhengliang311/sensing-compressibility/tree/0b7b380efc1ca39dbb26ca6e2617edd9c3a6438b/workflow/03_diagnosis/batch_018_phase3_full_18cell_q5_d4_and_traffic_plan/results) postdate the Tier-L interim counts of 27 Q5 and 14 temporal panels. The four current compact files have 85,298 finite numeric fields and 98 true `sha_ok` flags. These are reported artifact checks. The underlying per-job outputs were not supplied for independent rehashing.

**P3-A.** The six extracted L2 summaries each report 15 canonical curves. The additional four-district PeMS L2 record contains 15 distinct rotation–placement curves, 5,295 supported sites and effective rank 3.1095. At K = 1,944 the physical-only retention is 0.93755 versus a matched mean of 0.79539 with 99.00% edge turnover. The reported empirical rank of 1/26 is the resolution limit for 25 rewires. Keep the extension outside the original five-L2 score. Spectral retention does not determine the sensor count for a service guarantee.

**P3-B.** All 28 Q5 panel records are present. I checked the reciprocal win, loss and tie identities in the compact matrices and calculated nondominance using the ten designs with all 28 panels. Legacy QR covers 22. Each coordinate below is the mean of panel-wise physical RMSE percentage differences relative to P2_phys. Lower is better on both axes. The normal-service cost of P4_020 is +0.7643% on average and +0.0365% at the median.

| Regime | P2_phys beats MI, physical | P2_phys beats MI, standardized | P4_020 beats P2_phys, physical | P4_020 physical mean change |
|---|---:|---:|---:|---:|
| Normal | 23 | 6 | 13 | +0.76% |
| Random 10% | 23 | 6 | 15 | +0.23% |
| Random 20% | 22 | 5 | 15 | +0.10% |
| Random 30% | 21 | 6 | 15 | +0.01% |
| Leverage 10% | 27 | 9 | 19 | −0.49% |
| Leverage 20% | 27 | 13 | 21 | −1.00% |
| Mean disk | 24 | 7 | 14 | +0.54% |
| Worst disk | 20 | 9 | 16 | +0.18% |

At 20% leverage loss P4_020 is nondominated for both mean and median coordinates. At 10%, P5_block_a_opt has lower mean normal cost (+0.0452%) and lower mean outage change (−0.5323%) than P4_020 (+0.7643%, −0.4912%). Under worst-disk outages P2_phys itself dominates P4_020 on means. P4_020 remains on the median frontier in both cases. Report this sensitivity. A majority of panel wins alone cannot establish Pareto efficiency.

**P3-C.** Of 54 rotation records spanning 22 panels, 42 contain the nonlinear portfolio for 18 panels. Twelve are linear-only additions to four historical anchors. Preserve their separate provenance. Six panels remain outside the current compact file. The reported t51347 repair is consistent with the EEA L2 rotation-zero D2 results. The coarse 10,000 screen misses an important diagnostic in rotation two.

| Development comparison | 10% | 20% | 50% |
|---|---:|---:|---:|
| SimBench L0 r0, signed gain over D3_graph | +48.72% | +48.37% | +51.80% |
| SimBench L0 r1, same comparison | +31.64% | +36.87% | −59.05% |
| TAMU load N1125 r0, same comparison | +34.55% | +46.46% | +58.29% |
| PeMS four-district L2 r0, same comparison | +3.94% | +3.32% | −20.89% |
| WebTRIS L1 r0, signed gain over D1 | +22.91% | −17.56% | −59.05% |
| WebTRIS L2 r0, signed gain over D1 | +7.99% | −14.01% | −64.22% |

Positive here means lower RMSE for the signed decoder. M25 r0 favors D1 throughout. At L2 20%, signed also loses to D3_graph by 2.76%. In SimBench L0 r0 the temporal-only variant beats signed at all three budgets, as it does at the two smaller TAMU budgets. [That variant still learns an unrestricted spatial weight matrix](https://github.com/zhengliang311/sensing-compressibility/blob/0b7b380efc1ca39dbb26ca6e2617edd9c3a6438b/sensingcompress/v2/transformer_d4.py#L110-L131). Avoid attributing the benefit exclusively to signed graph structure.

**P3-D2.** All 15 temporal records are explicitly ineligible for strict confirmation. Option B has six observed passes, eight failures and one undefined decision. EPA US L2 made no declarations. Both March WebTRIS records show 80 false-feasible declarations out of 324. PeMS freeway L0 had 0/30 false-feasible and 42/72 false-abstained among achievable queries. Absence of observed errors alone does not establish reliable or well-calibrated service. Three temporal panels are pending in this snapshot.

### Both P1s require targeted code corrections and output verification

1. **[P1-01, D2 solver](https://github.com/zhengliang311/sensing-compressibility/blob/0b7b380efc1ca39dbb26ca6e2617edd9c3a6438b/sensingcompress/v2/phase3_d4_scalable.py#L337-L419).** A four-node weighted chain with edge weights [1e−10, 1e−12, 1], normalized Laplacian and regularization 0.01 gave a first-row target prediction of approximately −2.57×10⁻⁸ versus 99,079.29 when only a later input's availability changed. A second fixture changed the answer by 1.0294, entirely below the gross anomaly threshold. These demonstrate numerical dependence on later availability. They do not prove an effect on a particular empirical score. Stabilize component handling across masks and solve relative to currently observed anchors. Validate sparse and dense gains, completed solutions, residuals and predictions. Exercise both fallback branches and test prefix invariance. Reconcile all affected D2 outputs against independent stable solves. Start with EEA Europe L2 r2, where D2 was 185.87, 185.45 and 185.39 versus D1 at 7.90, 7.55 and 6.92. Preserve earlier versions and report changed values. No unaffected decoder retraining is indicated.
2. **[P1-02, temporal materializer](https://github.com/zhengliang311/sensing-compressibility/blob/0b7b380efc1ca39dbb26ca6e2617edd9c3a6438b/scripts/v2/materialize_phase3_robustness_windows.py#L230-L322).** I reproduced acceptance of a missing second WebTRIS report, an entirely out-of-window source producing an all-missing matrix, and interval 96 spilling into the next day. Select by verifiable site and date extent. Reject ambiguous or incomplete acquisition, reconcile the full EPA and WebTRIS source rosters and record proven genuine absences. Validate daily slots 0–95 before adding offsets. Audit source identity, dates, observed counts, site-level masks and absence evidence across all 18 temporal panels. Rebuild only affected derived robustness records under versioned provenance. Keep them outside strict confirmation.

The overall Phase 3 code milestone remains open pending these corrections, the missing portfolio records and independent closure review.

## 5. What the blind test can establish

**First angle — the objective changes the preferred design.** Plot paired physical and equal-site standardized contrasts by parent network with connected scales. P2_phys beats MI on physical error in 20–27 panels, yet in only 5–13 on the standardized objective. Test the direction of that contrast in the fixed WebTRIS tables. Report effect magnitudes, normal cost and outage risk. The 28 panels include related scales and variables, and the three WebTRIS scales share one parent.

**Second angle — separate decoder accuracy from decision reliability.** Present the budget-dependent D1, D3_graph and signed D4 rankings beside the fixed Option B declaration risks. Keep risk, abstention, coverage and excess sensors together. A smaller average error can coexist with failed declarations. The operational policy is not re-optimized per decoder. No decoder-by-outage factorial or causal calibration mechanism is identified.

**Transport limits.** [Phase 3-C](https://github.com/zhengliang311/sensing-compressibility/blob/0b7b380efc1ca39dbb26ca6e2617edd9c3a6438b/scripts/v2/run_phase3_decoders_d4.py#L124-L151) uses ceiling fractions of the total roster and three-seed nonlinear summaries. Tier 3B uses floor fractions of the eligible pool, rotation zero, P2_phys, normal service and a single frozen D4 seed. Report actual budgets. Q5's random outages remove rounded counts among installed positions. Tier 3B intersects a fixed 20% eligible-pool footprint per seed with installed prefixes. There is no blind targeted-leverage treatment. WebTRIS can address transfer of normal, random and spatial-block contrasts only.

**Decision discipline.** Report 36 nominal Level-1 targets per scale, no-hits, zero-anchor hits, insufficient support, JLL and its components, and Brier loss against both registered nulls. For Q3, pool the counts within each scale across nine rotation–block combinations. Require observed targets in all nine and at least one declaration. Only then does pooled Option B false feasibility ≤5% count as passing. Otherwise distinguish a measured failure from an undefined result. Keep the six comparators. Do not add an omnibus pass rule, a best-scale vote or a new confirmatory endpoint after inspection.

## 6. Reproduction and disposition

Run against the pinned repository using Python 3.10+, NumPy, timezone data and SciPy for the optional P1 probes. The checker reads named files and the compact summaries. The focused functions are loaded from pinned source. It never opens provider data or runs the release. The external mode is for the custodian with the existing DEV and frozen files only. It cannot certify unregistered later reuse. The core, portfolio and synthetic probes ran for this review. The external mode was not run against the HPC filesystem.

```bash
python3 Round18_TierW_Checks.py REPO --portfolio --p1-probes
python3 Round18_TierW_Checks.py REPO --freeze-root RELEASE_DIR --dev-root DEV_DIR
```

The checker SHA-256 is `b3c431b73e00edadb8767990b298637e8433e7b8ac23b621b5d40ed146da0ded`. The accompanying local metrics SHA-256 is `874b0d01e052a88ef3a16dbc2020b769c42cf2512613a3f6bf38835dbbb2166f`. The review digest is computed separately over this exact document.

```text
P0_05_BST_BOUNDARY_RULING: OPTION_1_CUSTODIAN_FILTERED_ARCHIVE_RATIFIED
TIER3A_WEBTRIS_FREEZE_VERIFIED: YES
TIER3B_WEBTRIS_RELEASE_AUTHORIZATION: AUTHORIZED
VERDICT: targeted_fixes_recommended
```
