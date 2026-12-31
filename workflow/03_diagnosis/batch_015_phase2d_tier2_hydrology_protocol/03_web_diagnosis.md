01_handoff(20261231-012922).md文档05_plan_fidelity_and_integrity_audit(20261231-012922).md文档round15_tier2_hydrology_protocol_package.zip文件

[Repository Context: Repo: [https://github.com/zhengliang311/sensing-compressibility](https://github.com/zhengliang311/sensing-compressibility) | branch: main | commit: 78d1153a3518cdb28f8afa57b56cbc0b92d24c1b | verified: https://github.com/zhengliang311/sensing-compressibility/commit/78d1153a3518cdb28f8afa57b56cbc0b92d24c1b]

Round 15 Review & Stage-2 Architectural Escalation Request (English reply required) — Phase 2D Tier 2 Locked Hydrology Confirmation Protocol (`phase2d_tier2_hydrology_v1`).

Repository: https://github.com/zhengliang311/sensing-compressibility.git (branch `main`, pushed HEAD `78d1153a3518cdb28f8afa57b56cbc0b92d24c1b`; code audited at `9ab0e3a85028e15b0580f404cdfbf9682252a4a6`; ZERO diff bytes in ALL protected historical baselines `47bedea2`, `745e96da`, `80c9343b`, `cd94ff8c...`, and `batch_001`–`batch_014`).
Access state: `access = "sealed"` (`release_id = "phase2d_tier2_hydrology_v1"`). ZERO Tier 2 (`2023–2024`, `2016–2017`) or Tier 3 (`WebTRIS >= 2024-04-01`, `PeMS >= 2026-05-11`) data discovery, listing, download, mount, observation access, or scoring has occurred.

Following your Round 14 authorization (`PHASE2D_TIER2_HYDROLOGY_PROTOCOL_GO: AUTHORIZED`), we built `phase2d_tier2_hydrology_v1` across 10 strictly new files covering all 7 Round 14 requirements, ran 3 independent read-only Tier-L Codex audits + 2 Fix Cycles (`02_codex_audit_initial.md` -> `02_codex_audit.md` -> `02_codex_audit_final.md`), and ran an authorized Linux `Python 3.10.14` POSIX & DEV-geometry qualification job on `gpu2` (`scheduleurm t51175`, `rc=0`, `euid=1000`, `986.58 MB` peak RSS, `val_npz_opened=0`, `60/60` tests PASSED including unmocked non-root `0o444`/`0o555` POSIX isolation, and CONUS `N=7,780` component Q1 = `4.68s` / fusion = `0.84s`!).

Per our Stage-2 circuit breaker (after 2 Codex Fix Cycles), we are escalating TWO genuine scientific/topological design conflicts (plus requesting LamaH-CE clearance and full protocol audit before our final closure patch):
1. **Escalation #1 (`P0-01` — Directed-Mechanism Identification Boundary)**: Even after spatially demeaning `Q1` onto strictly positive modes orthogonal to `ker(L_sym)` and adding an installed-only `common_mode_only` comparator, our independent Tier-L auditor proved ANY instantaneous (`lag=0`) Chung directed prior passes the full mechanism verdict on (a) spatially identical evaluation flows after a heterogeneous training climatology (`mu_j = 10 - 2*exp(-j/32)`, `Q1=0.9927`, `p=1/26`, downstream beats reversed by `7.94%` and common-mode by `28.87%`) AND (b) a synchronous spatially-graded common driver (`y_tj = 10 + exp(-j/32)*sin(t)`, zero propagation lag, `p=1/26`, downstream beats reversed by `11.0%` and common-mode by `44.7%`). Please issue a binding ruling choosing between **Option M1** (split instantaneous `lag=0` "directed spatial-prior predictive advantage" [adding physical-unit installed mean] from a dedicated strictly causal `lag=1` upstream-vs-reversed propagation gate controlling for persistence/common-mode that rejects both counterexamples) vs **Option M2** (re-scope directed mechanism strictly to prospective predictive reconstruction/topology advantage without causal propagation claims) or a better alternative!
2. **Escalation #2 (`t51175` Real DEV River-Tree Rewiring Jamming)**: On ALL 4 real authorized DEV `meta.npz` river trees (`usgs_conus_L2_q`, `usgs_mississippi_L1_q`, `usgs_huc05_L0_q`, `lamah_ce_L0_q_aspub`), 5-bin distance-constrained tree-reconnecting rewiring hits ONLY **`7.0%–20.7%` turnover (`0/25` seeds `>= 50%`)**, guaranteeing a 100% deadlock (`unresolved_insufficient_rewiring_mixing`) before eval begins! Meanwhile, component-and-degree-preserving non-spatial rewiring hits `87.9%–99.5%` on HUC-05/LamaH/Mississippi (`25/25 >= 80%`) and only dipped to `55.3%` on CONUS (`98.32%` theoretical max across `226` multi-edge components) because `_sparse_switch` drew edge pairs globally instead of per-component `40 * m_c` (matching `phase2c_controls._physical_swaps`). Please issue a binding ruling choosing between **Option R1** (per-component degree- & weight-multiset-preserving rewiring with `40 * m_c` within each multi-edge component and `>= 80%` turnover across all 25 seeds as primary matched null, documenting the real DEV 5-bin tree-jamming proof `7–21%` + optional descriptive 2-bin sensitivity) vs **Option R2** (relaxed broad-bin / non-tree distance-matched null verified `25/25 >= 50%` on authorized DEV `meta.npz`).
3. **Conditional `lamah_ce_L0_q_2016_2017` Exposure Clearance**: Based on `lamah_ce_exposure_clearance_report.json` (`audit_phase2b_lamah_ce.py` line 99 calendar-prefix streaming, `materialize_phase2b_canaries.py` cutoff `2015-12-31`, `230/230` dated gap members `post_cutoff_payload_parsed=false`, verified 18-member NPZ `degimpact` sanitization), please rule `CLEARED_CONDITIONAL` or `EXCLUDED_UNRESOLVED_EXPOSURE`.
4. **Full Protocol Audit & Gate**: Audit all 7 Round 14 requirements (noting the 2 tiny queued mechanical Tier-L P1 fixes: `P1-03` basic ISO timestamp `20250601T120000Z` cutoff unification and `P1-08` post-`os.replace` journal lock-unlink guard) and state whether closing `P0-01` + rewiring ruling + `P1-03`/`P1-08` + re-passing Tier-L `PASS_NO_P0` & `gpu2` `25/25` turnover qualification authorizes **Tier 2A Freeze-Only Execution (DEV-only, ZERO `2023–2024` / `2016–2017` access)** in Round 16 or requires one more protocol-only review first.

Attached:
1. `01_handoff.md`
2. `05_plan_fidelity_and_integrity_audit.md`
3. `round15_tier2_hydrology_protocol_package.zip` (spec, preregistration, LamaH clearance report, `gpu2 t51175` qualification receipt, and all 3 Tier-L Codex audits).

End with this exact machine-readable verdict block:
```text
VERDICT: needs_revision | milestone_passed
P0_COUNT: <int>
P1_COUNT: <int>
P2_COUNT: <int>
DIRECTED_MECHANISM_RULING: OPTION_M1_SPLIT_PREDICTIVE_AND_CAUSAL_LAG | OPTION_M2_PREDICTIVE_ONLY | OTHER
REWIRING_NULL_RULING: OPTION_R1_PER_COMPONENT_DEGREE_80PCT | OPTION_R2_BROAD_BIN_DISTANCE | OTHER
LAMAH_CE_CLEARANCE: CLEARED_CONDITIONAL | EXCLUDED_UNRESOLVED_EXPOSURE
TIER2_HYDROLOGY_FREEZE_ACCESS: HOLD_FOR_PROTOCOL_CLOSURE | AUTHORIZED_AFTER_P0_P1_CLOSURE
TIER2_HYDROLOGY_EVAL_ACCESS: SEALED
```

# Round 15 Tier-W architectural ruling

**The protocol requires revision. Adopt Option M2 and Option R1. Grant conditional LamaH-CE clearance. Authorize Round 16 DEV-only freeze execution after verified closure of the findings below, without requiring another protocol-only Tier-W review.**

All Tier 2 and Tier 3 confirmation data remain strictly sealed.

### Independent review deliverables

- Round15_TierW_Ruling.md — Complete scientific ruling, implementation requirements and release checklist.
- Round15_Hydrology_Probes.py — Independently executed synthetic counterexamples and integrity checks.
- Round15_Hydrology_Probe_Results.json — Machine-readable numerical evidence.

## 1. Independent verification

I inspected [the pinned repository](https://github.com/zhengliang311/sensing-compressibility/tree/78d1153a3518cdb28f8afa57b56cbc0b92d24c1b), compared the supplied archive against GitHub, reviewed all three Tier-L audits and independently executed the Tier 2 test module.

| Verification | Result |
| --- | --- |
| Protected scientific baselines | PASS |
| Specification, registry and preregistration commitments | PASS |
| Stage 3B scientific and archive digest bindings | PASS |
| Five historical DEV manifest bindings | PASS |
| Local Linux Python 3.12.16 non-root tests | **60/60 passed** |
| Static LamaH clearance report regeneration | Exact agreement |
| Both Tier-L mechanism counterexamples | Independently reproduced |
| Additional adversarial probes | Identified substantive gaps |

The gpu2 Python 3.10.14 qualification and geometry results are supported by the supplied receipts. I did not independently inspect the remote host or open real observations.

## 2. Escalation #1 — Binding ruling on directed mechanisms

### **Choose OPTION_M2_PREDICTIVE_ONLY**

I recommend retaining a strong, falsifiable claim about **direction-informed spatial reconstruction advantage**. Causal downstream propagation is presently unidentified.

I independently reproduced the existing mechanism verdict on the weighted-forest fixture and extended it with a temporal permutation experiment.

| Synthetic evaluation | Spatial Q1 | Downstream | Reversed | Installed physical mean | Existing verdict |
| --- | --- | --- | --- | --- | --- |
| Identical flows, heterogeneous climatology | 0.992744 | 0.587625 | 0.638272 | ≈0 | PASS |
| Synchronous graded sinusoid | 0.992744 | 0.161382 | 0.181420 | 0.291979 | PASS |
| Synchronous IID common factor | 0.992744 | 0.225113 | 0.253064 | 0.407285 | PASS |
| Traveling wave | 0.992788 | 0.239107 | 0.249020 | 0.393490 | PASS |
| **Time-permuted traveling wave** | **0.992788** | **0.239107** | **0.249020** | **0.393490** | **PASS** |

All five achieved empirical rank 1/26.

**The decisive experiment is the last row.** Randomly permuting all 731 days jointly across gauges destroyed the original temporal sequence. The maximum change across both services and all existing aggregate reconstruction errors was **8.33 × 10⁻¹⁷**.

The current mechanism statistic is effectively invariant to temporal ordering. Its predictive interpretation remains scientifically meaningful.

### Why M1 remains insufficient for causal identification

Consider an unobserved atmospheric forcing process $F_t$ with three gauges responding at different delays:

$$
U_t=F_t,\qquad H_t=F_{t-1},\qquad D_t=F_{t-2}.
$$

There is zero gauge-to-gauge causal influence. Nevertheless, upstream observations at $t-1$ perfectly predict the held gauge at $t$.

My independent synthetic regression produced the following.

| Predictor | RMSE |
| --- | --- |
| Persistence plus background covariate | 1.02715 |
| Adding upstream lag | <10⁻¹⁵ |
| Adding reversed lag | 1.02732 |

Strict temporal precedence, persistence adjustment and reversal controls cannot eliminate this observational equivalence.

A lagged advantage would establish incremental forecasting value. Causal attribution would require additional identification assumptions or independent variation in forcing.

### Mandatory M2 implementation

1. Rename the confirmatory endpoint directed_spatial_prior_predictive_advantage. Record causal propagation as not_identified.
2. Retain the positive-mode spatial Q1 statistic as a separate topology criterion.
3. Add the installed-only physical-unit mean, with training climatology as the predefined no-observation fallback.
4. **Make the actual symmetrized graph a mandatory comparator.**
5. Require at least 1% improvement against all six controls on one common service, with at most 1% deterioration against each on the other service.
6. Keep lagged analyses descriptive, with matched reachability, missingness and issuance information.

The fourth requirement closes an additional defect. The [current decision function](https://github.com/zhengliang311/sensing-compressibility/blob/78d1153a3518cdb28f8afa57b56cbc0b92d24c1b/sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L741) scores the symmetrized graph but excludes it from the required comparisons.

I produced a passing verdict with downstream error 0.98, symmetrized error 0.50 and every other required comparator at 1.00. Such a result cannot support a directional-prior advantage.

This omission belongs to the existing P0-01.

## 3. Escalation #2 — Binding rewiring ruling

### **Choose OPTION_R1_PER_COMPONENT_DEGREE_80PCT**

The qualification evidence establishes a genuine computational deadlock under the current five-bin implementation.

| Routed DEV network | Five-bin turnover | Seeds ≥50% | Existing nonspatial seeds ≥80% |
| --- | --- | --- | --- |
| CONUS | 7.02–8.28% | 0/25 | 0/25 |
| Mississippi | 14.29–16.18% | 0/25 | 25/25 |
| HUC-05 | 14.94–20.69% | 0/25 | 25/25 |
| LamaH-CE | 10.04–15.36% | 0/25 | 25/25 |

Global proposals provide a component with $m_c$ edges among $m$ total edges only approximately

$$
40m_c^2/m
$$

expected within-component proposal opportunities. Per-component sampling removes this allocation imbalance.

**The anticipated CONUS improvement above 80% remains unverified.** The reported 98.32% is an upper bound from excluding single-edge components. Stars and other rigid degree sequences impose additional restrictions.

### Required R1 contract

- Exactly 40 × m_c proposals within each multi-edge component.
- Preserve component membership, connectivity, unweighted node degrees, simple edges and each component's weight multiset.
- Retain seeds 20261231..20261255.
- Calculate turnover against **all original undirected edges**, including immutable edges.
- Require 25/25 ≥80% on every included routed DEV geometry.
- Verify the invariants independently and archive adjacency hashes, accepted switches and between-seed overlaps.
- Update both the generator and [the existing hard-coded 50% scoring check](https://github.com/zhengliang311/sensing-compressibility/blob/78d1153a3518cdb28f8afa57b56cbc0b92d24c1b/sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L823).

I recommend retaining a two-bin distance-constrained companion as a descriptive sensitivity. R2's connectivity relaxation would change the Laplacian null space and complicate the spectral comparison.

**Statistical qualification:** R1 establishes a structural reference conditional on component membership and degree. Geography remains a potential explanation. With 25 draws, p ≤ 0.05 requires zero ties or exceedances. Treat this as a preregistered empirical rank criterion unless exchangeability is independently justified.

The full report also provides an exact fixed-degree tree turnover diagnostic using Prüfer sequences.

## 4. LamaH-CE exposure clearance

### **CLEARED_CONDITIONAL**

I regenerated the static exposure report and obtained exact agreement.

The reviewed historical paths establish calendar-prefix processing without post-cutoff discharge, QC or missingness decoding. The 230/230 negative payload-parse markers and 874/882 roster reconciliation support conditional admission.

Historical raw-byte streaming must remain disclosed.

Before the production freeze, require:

- Original as-published metadata digest 49843743… and training digest 1413d634….
- Custodian-side removal of degimpact and degimpact_policy.
- Independent comparison of every preserved NumPy member and remaining canonical metadata against the original DEV artifact.
- Contracted, acyclic NEXTDOWNID topology.
- As-published primary variant and paired strict-QC sensitivity using identical frozen predictions.
- Zero deciding vote in the primary estimand.

The reported 18-member projection verification was synthetic. Production projection verification remains mandatory.

If any requirement fails, record excluded_unresolved_exposure before the joint freeze. No replacement panel is permitted.

## 5. Full Round 14 requirements audit

| Requirement | Round 15 disposition |
| --- | --- |
| 1. Parent hierarchy and deduplication | Voting hierarchy accepted. Additional shared-value consistency check required. |
| 2. LamaH exposure | Conditionally cleared |
| 3. Input contracts and vintages | P1-03 remains open |
| 4. Level-1 zero-refit scaling | Accepted |
| 5. Directed mechanism and topology | P0-01 and rewiring qualification remain open |
| 6. G3 operational accounting | Accepted |
| 7. Custody and isolation | Chronology accepted. P1-08 remains open. |

The Level-1 design correctly separates equal-parent performance from replication in both parents. Preserve the 72 primary targets, both services, both nulls, zero-anchor separation and event-versus-budget decomposition.

For G3, the complete synthetic ledger reconciles correctly. Add a pre-discovery action-vector comparison between Option B and both mandatory comparators. Identical effective-budget vectors make the required positive success gain structurally impossible. Equal declaration counts alone establish no such impossibility.

Preserve structural negatives without retuning.

## 6. Consolidated findings

**P0 = 1, P1 = 4, P2 = 1.**

| ID | Finding | Closure requirement |
| --- | --- | --- |
| **P0-01** | Propagation identification and omitted symmetric comparator | Implement the complete M2 ruling |
| **P1-03** | Inconsistent revision timestamp classification | One portable parser for cutoff enforcement and revision ordering |
| **P1-08** | Committed evaluation bytes can be destroyed during journal cleanup | Durable-state reconciliation and publication-only recovery |
| **W-P1-09** | Existing null deterministically fails every real geometry | Implement and independently qualify R1 |
| **W-P1-10** | Nested USGS overlap accounting permits inconsistent underlying measurements | Canonical shared extraction or exact cross-panel reconciliation |
| **W-P2-01** | Audit revision and qualification scope need clearer provenance | Final clean-commit audit and explicit synthetic versus production evidence labels |

### Two independently confirmed P1 consequences

**P1-03.** In addition to 20250601T120000Z, my probe reproduced acceptance of 2025-W23-7T12:00:00Z beyond the registered snapshot. Test paired, singleton, discarded-quality and missing-observation records across both Python runtimes. Reject ambiguous or unsupported timestamp representations.

**P1-08.** My temporary synthetic publication fixture independently reproduced one scoring invocation, a completed journal and committed digest, followed by absence of both the temporary and final result files. Guard both cleanup operations and preserve pending bytes whenever terminal journal state remains uncertain.

### Newly identified W-P1-10

The [overlap implementation](https://github.com/zhengliang311/sensing-compressibility/blob/78d1153a3518cdb28f8afa57b56cbc0b92d24c1b/sensingcompress/v2/phase2d_tier2_hydrology_spec.py#L307) currently receives availability masks.

I supplied an identical station, date, quality status, revision and snapshot across the three USGS panels, with conflicting values of 10, 1,000 and 0 ft³/s.

All three normalized successfully, and reconciliation reported one unique gauge-date.

Require a single canonical USGS extraction with deterministic panel projections, or exact agreement of shared values, availability, QC masks and selected revisions before score_start. This is a synthetic consistency defect. No real-data discrepancy has been established.

## 7. Round 16 binding release conditions

**No additional protocol-only Tier-W round is necessary if the following requirements are satisfied exactly.**

1. Close P0-01 and all four P1 findings. Prospectively update specification, preregistration, executable rules, tests and digest commitments.
2. Obtain a clean-commit Tier-L audit with **zero open P0 and zero open P1**. PASS_NO_P0 alone is insufficient.
3. Repeat the expanded non-root Linux suite, synthetic rehearsal and all R1 geometry qualifications on gpu2.
4. Verify the station-keyed HUC-2 crosswalk for **7,780/7,780 CONUS gauges** from authorized DEV provenance. The current geometry receipt contains neither HUC-2 nor HUC-8.
5. Complete the real DEV LamaH projection verification or prospectively exclude the panel.
6. Demonstrate sufficient runtime and memory headroom for the complete freeze sequence using representative synthetic dimensions. The current single-graph component benchmark does not establish end-to-end resource requirements.
7. Issue an external **freeze-only** grant with evaluation authority absent. Preserve the sealed specification, immutable Stage 3B archive, isolated read-only DEV staging, exclusive journal, disabled requeues and single joint freeze.

**Stop immediately at the completed external freeze.** Submit its custody chain, prediction receipts, action ledgers and topology qualification evidence for independent review before any outcome discovery.

No Tier 2 or Tier 3 listing, download, mounting, observation access or scoring is authorized by this ruling.

纯文本

`VERDICT: needs_revision
P0_COUNT: 1
P1_COUNT: 4
P2_COUNT: 1
DIRECTED_MECHANISM_RULING: OPTION_M2_PREDICTIVE_ONLY
REWIRING_NULL_RULING: OPTION_R1_PER_COMPONENT_DEGREE_80PCT
LAMAH_CE_CLEARANCE: CLEARED_CONDITIONAL
TIER2_HYDROLOGY_FREEZE_ACCESS: AUTHORIZED_AFTER_P0_P1_CLOSURE
TIER2_HYDROLOGY_EVAL_ACCESS: SEALED`

Round15_TierW_Ruling.mdRound15_Hydrology_Probes.pyRound15_Hydrology_Probe_Results.json

ChatGPT 可能会出错。请核查重要信息。
