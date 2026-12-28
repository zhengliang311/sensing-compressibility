01_handoff(20261228-061634).md文档05_plan_fidelity_and_integrity_audit(20261228-061635).md文档round11_phase2d_closure_receipts.zip文件

[Repository Context: Repo: [https://github.com/zhengliang311/sensing-compressibility](https://github.com/zhengliang311/sensing-compressibility) | branch: main | commit: 695cc448b54890debad8c77cb7b01d7326d6a2fd | verified: https://github.com/zhengliang311/sensing-compressibility/commit/695cc448b54890debad8c77cb7b01d7326d6a2fd]

Please conduct a rigorous, adversarial **Round 11 Tier-W Delta Closure Audit** of our Phase 2D pre-registration closure, isolated two-stage runner, and Linux Python 3.10 full rehearsal on `https://github.com/zhengliang311/sensing-compressibility` (`main`, code audited at `765c27cceb02ee813fa0f387e933b71a85b3748d`, handoff pushed at `695cc448b54890debad8c77cb7b01d7326d6a2fd`), replying strictly in **English**.

Attached are:
1. `01_handoff.md` (delta changed-file list, updated SHA-256 commitments, closure of all 5 Round 10 Tier-W P1s + 2 P2s + 3 Tier-L findings, live `gpu2` `t49964` POSIX `chmod 0o000` proof & 472/472 Linux rehearsal, and Tier 1A train-only authorization request).
2. `05_plan_fidelity_and_integrity_audit.md` (itemized plan-vs-implementation fidelity & transparent disclosure of the prospective `spatial_coherence_excess` refinement).
3. `round11_phase2d_closure_receipts.zip` (updated registry/spec/preregistration files, full Tier-L Codex `02_codex_audit.md` & `04_codex_closure_audit.md` reaching `OPEN_P0_COUNT: 0, OPEN_P1_COUNT: 0, OPEN_P2_COUNT: 0`, and all `gpu2` `t49964` receipts including `posix_physical_isolation_receipt.json`, `stage3b_primary_adapter_parity_receipt_r11_v3.json`, and `linux_py310_full_pytest_v3.txt`).

Key highlights for your delta verification:
- **Zero-Diff Immutability**: `0` diff bytes across all `16/16` frozen Stage 3B scientific files (`745e96da`), `sensingcompress/v2/phase2d_adapter.py` (`80c9343b`, re-verified `0.0` max abs error on `1,800` pairs with `npz_files_opened = 0`, `is_production_primary_freeze = true`), and all `497/497` tracked historical files in `batch_001`–`batch_010` (`54aef870`).
- **All 5 Round 10 Tier-W Counterexamples Eliminated**: Independent Tier-L execution confirmed `R11-P1-01..05` (including both synthetic verdict reversals on Level-1 zero-anchor & realized G3 capacity-capped budgets) now fail closed with `ValueError`, while preserving the adverse baseline failure verdicts.
- **Prospective Scientific Refinement (`spatial_coherence_excess`)**: During the 300-site rehearsal, exact 5-quantile `distance_constrained_rewire` hit `0/25` mixed trials because the shortest 40% distance bins of a pure geodesic `8-NN` graph have `0` unconnected node pairs (`17.1–23.0%` max swappable edges `<< 50%`). Prospectively (before any real data access), we refined E1 meteorology's 3rd directional contrast to `spatial_coherence_excess` (`component_degree_nonspatial_rewire`, `min_changed_fraction = 0.80`, exact degree/component/weight-multiset preservation, zero fallback, `25/25` seeds `95.97–98.13%`), while keeping `distance_constrained_rewire` strictly for conduit networks.
- **Live Linux POSIX `chmod 0o000` Proof (`gpu2` `t49964`, `rc=0`, `472/472` passed)**: Non-root Linux training subprocess (`uid=euid=gid=1000`) verified negative fail-closed rejection on readable eval dir AND live OS `PermissionError` (`errno=13`, `mode_octal="0o0"`) on locked eval dir + absent mount check, exact post-extraction `first_outcome_access_at < score_start == scoring_started_at <= ended_at`, 299-site terminal stop, 300-site Parquet train->freeze->eval with hidden-future byte invariance, logged technical recovery, and replay denial.

Please output a clear, machine-readable final disposition including:
- `VERDICT: milestone_passed | needs_revision`
- `P0_COUNT: <int>`, `P1_COUNT: <int>`, `P2_COUNT: <int>`
- `PHASE2D_TIER1A_AUSTRALIA_TRAIN_ACCESS: AUTHORIZED | SEALED` (for `NOAA GHCNh v1.1.0` Australia `by-year/2018..2021` training-only on `gpu2`, with zero `2022–2024` listing/access)
- `PHASE2D_TIER1C_AUSTRALIA_EVAL_ACCESS: SEALED` (confirmed sealed until Tier 1B external freeze review!)
- Any concrete final operational guardrail for flipping `access` from `"sealed"` to `"tier1a_train_only"` (keeping `--role eval` hard-blocked during Tier 1A).

纯文本

`VERDICT: needs_revision
P0_COUNT: 0
P1_COUNT: 2
P2_COUNT: 2
PHASE2D_TIER1A_AUSTRALIA_TRAIN_ACCESS: SEALED
PHASE2D_TIER1C_AUSTRALIA_EVAL_ACCESS: SEALED`

**Round 11 closes all five previous Tier-W P1 counterexamples.** I accept the scientific refinements and Linux rehearsal. However, independent testing identified two additional release defects that should be corrected before acquiring the first real NOAA file.

The required revision is narrowly scoped. No scientific redesign, refitting or historical reruns are warranted.

## 1. Independent verification

I reviewed the [pinned handoff](https://github.com/zhengliang311/sensing-compressibility/commit/695cc448b54890debad8c77cb7b01d7326d6a2fd), audited implementation, attached documents and all 11 ZIP members.

| Verification | Independent result |
| --- | --- |
| Frozen Stage 3B, adapter and historical archive immutability | PASS |
| Registry, specification and registration commitments | PASS |
| R11-P1-01 through R11-P1-05 | CLOSED |
| Previous two P2 refinements and three Tier-L findings | CLOSED within tested scope |
| Level-1 adverse verdict preservation | PASS — all 108 targets retained |
| G3 adverse verdict preservation | PASS — 324/3,888 FF |
| G3 metadata mutation tests | 1,710/1,710 rejected |
| Live non-root POSIX permission denial | Independently reproduced |
| Independent Linux synthetic tests | **472/472 passed** |
| Hidden-future mutation invariance | Byte-identical manifests and receipts |
| Technical recovery and replay denial | PASS |

My independent rehearsal used Linux Python 3.12.16 and PyArrow 25.0.1 across two test invocations. The archived gpu2 Python 3.10 execution and production adapter parity were verified through their committed receipts. I did not independently execute the 108 MB production suite.

No real NOAA inventory, observation or locked outcome was accessed during this review.

## 2. Remaining P1 release blockers

### P1-A — Train-only authorization is not enforced at dispatch

[Dispatch.verify](https://github.com/zhengliang311/sensing-compressibility/blob/695cc448b54890debad8c77cb7b01d7326d6a2fd/sensingcompress/v2/phase2d_runner.py#L86-L101) currently rejects the literal access value "sealed".

I simulated the verifier response following a hypothetical approved re-pin, without creating a production grant or opening data.

| Access value | Train dispatch | Eval dispatch |
| --- | --- | --- |
| sealed | Rejected | Rejected |
| tier1a_train_only | Admitted | **Admitted** |
| Unknown value | Admitted | **Admitted** |

Downstream freeze and attestation checks remain operative. There is no evidence of actual exposure. Nevertheless, the proposed activation fails your explicit requirement that evaluation be hard-blocked throughout Tier 1A.

A subsequent code or specification change to enable Tier 1C would also conflict with the runner's frozen commitment equality requirements.

**Required correction:** Implement default-deny, role-specific authorization through an independently committed custodian grant. Preserve identical scientific code, specification and environment commitments across training and evaluation.

Additionally, require nonempty physical-isolation evidence. The current helper returns all_probed_paths_inaccessible=True even when supplied zero probes.

### P1-B — Raw input ambiguity survives the new QC protections

The [PSV and Parquet readers](https://github.com/zhengliang311/sensing-compressibility/blob/695cc448b54890debad8c77cb7b01d7326d6a2fd/sensingcompress/v2/phase2d_runner.py#L166-L202) convert physical columns into dictionaries before checking schema uniqueness.

I reproduced the following cases through the actual station-year reader, with matching source-byte digests.

| Synthetic input | Observed result |
| --- | --- |
| Duplicate temperature columns containing 5 and 40 | Silently retained 40 in both formats |
| Conflicting duplicate station-ID columns | Accepted in both formats |
| PSV row missing its final provenance field | Accepted through null padding |

**Required correction:** Validate unique physical column names before dictionary conversion, enforce exact PSV row widths, validate the Arrow schema and retain existing alias reconciliation. Add regression tests covering both column orders and valid explicit empty tokens.

These are demonstrated parser failure modes. Their occurrence in real NOAA files remains unknown.

## 3. Scientific ruling on spatial_coherence_excess

**Accepted as a legitimate prospective estimand refinement.**

My independent reconstruction of the 300-site rehearsal geometry found 1,340 edges and eligible nonedge counts of [0, 0, 0, 23, 1315] across the five distance bins.

The maximum possible replacement fraction is therefore bounded by

$$
\frac{0+0+0+23+268}{1340}=21.72\%,
$$

well below the original 50% requirement, even before degree and connectivity constraints.

The revised null independently achieved:

- **25/25 successful draws**
- **95.97–98.13%** edge replacement
- Exact degree, component and weight-multiset preservation
- Median edge length increasing from 124.0 km to an average rewired median of 813.7 km

The appropriate manuscript claim is geographic coherence relative to a degree-, component- and weight-distribution-matched nonspatial null. Distance-independent physical coupling remains unestablished.

Retain the 80% threshold and zero-fallback policy.

## 4. Remaining P2 findings

1. **P2-A — Failed-attempt scoring chronology.** A post-scoring output failure can leave score_start absent. Persist an append-only scoring-start marker before computation and bind the output digest upon completion. Resolve this before Tier 1C.
2. **P2-B — Numerical graph support.** A deliberately uneven synthetic geometry caused Gaussian underflow to eliminate all eight nominal links of an isolated site. Verify positive-weight support against the intended neighbor mask and report unresolved cases without adaptive bandwidth changes.

## 5. Exact release conditions

| Stage | Disposition | Required action |
| --- | --- | --- |
| Round 11 scientific closure | **ACCEPTED** | Preserve scientific commitments |
| Tier 1A acquisition and training | **SEALED** | Close P1-A and P1-B through synthetic regression tests |
| Tier 1B external freeze | Pending | Independently verify forecast, receipts, lineage and journal |
| Tier 1C evaluation | **SEALED** | Separate affirmative authorization following Tier 1B |

After the two P1 closures, my recommended operational sequence is:

1. Commit one reviewed revision supporting both future roles through separate stage grants.
2. Prove that a train-only grant rejects evaluation before journal or input access, even when supplied an otherwise valid synthetic freeze.
3. Establish an isolated, non-root gpu2 training environment with an absent evaluation mount, denied inert sentinel and read-only training mount.
4. Restrict acquisition to Australian GHCNh v1.1.0 annual partitions for 2018–2021. Prohibit all 2022–2024 discovery, metadata access and mounting.
5. Reconcile acquisition completeness before applying the 300-site terminal gate.
6. Freeze externally and stop for Tier 1B review.

**I recommend a targeted Round 11.1 closure, entirely offline.** The existing Stage 3B production freeze and successful Round 11 scientific rehearsal should remain immutable.

## Audit deliverables

- Round11_TierW_Review.md — detailed findings, evidence, acceptance criteria and operational checklist.
- Round11_TierW_Checks.py — independently executed reproducer covering the pinned receipts, adverse verdicts, new counterexamples and spatial-null geometry.

Round11_TierW_Review.mdRound11_TierW_Checks.py

ChatGPT 可能会出错。请核查重要信息。
