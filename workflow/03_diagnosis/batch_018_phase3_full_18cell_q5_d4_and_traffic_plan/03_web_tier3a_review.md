05_plan_fidelity_and_integrity_audit(20270102-112307).md文档02c_codex_tier3a_freeze_audit.md文档phase3_tier3a_webtris_freeze_receipts.json代码

[Repository Context: Repo: [https://github.com/zhengliang311/sensing-compressibility](https://github.com/zhengliang311/sensing-compressibility) | branch: main | commit: 0b7b380efc1ca39dbb26ca6e2617edd9c3a6438b | verified: https://github.com/zhengliang311/sensing-compressibility/commit/0b7b380efc1ca39dbb26ca6e2617edd9c3a6438b]

[Phase 3 — Round 18 Milestone Review: Tier 3A DEV-ONLY WebTRIS External Freeze Verification, P0-05 BST Protocol Ruling & Tier 3B Blind Authorization]

Repository: https://github.com/zhengliang311/sensing-compressibility (branch: main, pushed commit: 0b7b380efc1ca39dbb26ca6e2617edd9c3a6438b).
Zero diff bytes across all frozen scientific modules, Phase 2D specs, and historical batch_001..017 since Round 5 sign-off (8852264c). All 153 Phase 3 offline unit tests pass (0 failed, 0 skipped). Tier-L Read-Only Codex audit (02c_codex_tier3a_freeze_audit.md, SHA-256 e4bbb4a5d3fb43161abcfa8a80812d6790cd4fce81a4b3b52bab3d68ac8426ac) returned PASS_NO_NEW_P0 and TIER3A_FREEZE_VERIFIED: YES.

Please reply strictly in English and provide a decisive, verifiable review covering these 4 items:

1. **External Verification of Tier 3A DEV-ONLY WebTRIS Freeze (`phase3_tier3_webtris_v1`)**:
   - Independently verify the attached cryptographic receipts (`phase3_tier3a_webtris_freeze_receipts.json`) against `configs/phase3_tier3_webtris_spec.json` and `sensingcompress/v2/phase3_tier3_webtris_custody.py` at commit `0b7b380e`:
     - Canonical `spec_sha256 = 027f3db5e82fc70f384b808c0a74c72e4e3df65ce6a49430424754b9690c6224` (`access = "sealed"`)
     - `freeze_manifest_sha256 = 8feeac59433d21525e5b071487482a2b4e797484e2ec77a7bf2257e3ed435028`
     - `freeze_receipt_sha256 = 74edf3e4a48b05ba71e2e85ae673c6145ef30dde7a373d0f93c3358dc5485248`
     - `journal_sha256 = 4ecb3d3997387e2184c2d5b2f8ed4d3677b0e04f758327afd90e96591015d2d0` (`eval_authorized = false`, `tier3b_eval_raw_exists = false`, `21/21` decoder SHA-256s verified on HPC disk, `overlap_count = 0`).

2. **Binding Protocol Ruling on `P0-05` (WebTRIS UK Local-Date Wire Extent vs. Custodian-Filtered UTC Archive)**:
   - National Highways WebTRIS REST API only accepts whole UK local calendar dates (`start_date=01042024`, `end_date=30062024`). Because BST (UTC+1) began 2024-03-31, London local `2024-04-01 00:00..00:45 BST` maps to `2024-03-31T23:00Z..23:45Z` (4 quarter-hour slots, still 7 full days after the legacy `2024-03-24` window).
   - `phase3_tier3_webtris_custody.py::normalize_site()` drops those 4 pre-UTC BST wire rows in-flight BEFORE parsing `Total Volume` and BEFORE writing any row to `.csv.gz`, archiving strictly the `8,732` UTC intervals `[2024-04-01T00:00:00Z, 2024-06-30T23:00:00Z)` (`2880 + 2880 + 2972`) that pass frozen `phase2d_registry.py` (`0` diff bytes).
   - Issue a binding ruling between:
     - **Option 1**: Ratify the **custodian-filtered `8,732`-slot UTC archive** (`2024-04-01T00:00Z..2024-06-30T22:45Z`, zero pre-UTC rows persisted, exact discarded count audited in `custody_audit.json`) as the authorized source boundary for `webtris_uk_2024_04_01_to_2024_06_30`, keeping frozen `phase2d_registry.py` untouched and clearing Tier 3B immediate single-shot execution; OR
     - **Option 2**: Prohibit querying `start_date=01042024` and require shifting the start date to `2024-04-02` (spec amendment + Tier 3A refreeze).

3. **Analytical Assessment of Completed Phase 3 Empirical Milestones & Remaining Codex P1 Notes**:
   - Review the completed **P3-A** (`pems_04050607_mainline_L2`, `N_sup=5,295`, `d_eff=3.1095`, 25-seed rewiring `p=0.0385`), complete **P3-B** (`28/28` Q5 fault robustness portfolio showing `P2_phys` beating `MI` 20–27/28 and `P4_020` shifting onto the Pareto frontier under `leverage_10/20` with 19–21/28 wins vs `P2_phys`), **P3-C** (`22/28` completed D4 portfolio with `0/54` anomalies after `t51347` `eea_europe_L2` rescore under `3810a751`, showing massive `D4_signed_readout` gains on `simbench_L0` `-49%..-52%` and `tamu_load_N1125` `-35%..-58%` plus sparse-vs-dense traffic regime crossover), and **P3-D2** (`15/18` `robustness_only` panels, all `strict_confirmation_eligible: false`).
   - Advise concisely on whether Codex's two non-Tier-3 P1 notes (`P1-01` D2 post-fallback check; `P1-02` raw robustness reader observed-site roster audit) require code patches or only full-portfolio verification before final `code_stage_complete`, and propose >=2 concrete analytical angles for framing the combined 28-panel Q5 + D4 + Tier 3B evidence at *Nature* main-journal level.

4. **Mandatory Machine-Readable Decision Block** (include verbatim at the end of your reply):
```text
P0_05_BST_BOUNDARY_RULING: <OPTION_1_CUSTODIAN_FILTERED_ARCHIVE_RATIFIED | OPTION_2_SHIFT_TO_APR02>
TIER3A_WEBTRIS_FREEZE_VERIFIED: <YES | NO>
TIER3B_WEBTRIS_RELEASE_AUTHORIZATION: <AUTHORIZED | HELD>
VERDICT: <milestone_passed | targeted_fixes_recommended | needs_revision>
```

# Round 18 — Tier-W Binding Milestone Ruling

**Tier 3A freeze verification passes at the receipt level. P0-05 is resolved under Option 1. Tier 3B WebTRIS is authorized for one custodian acquisition and one offline scoring attempt, subject to the preflight conditions below.**

Both portfolio P1 findings require targeted corrections before final Phase 3 code closure. Neither blocks the independent WebTRIS release.

## 1. Independent cryptographic verification

I reviewed the pinned [execution commit](https://github.com/zhengliang311/sensing-compressibility/commit/0b7b380efc1ca39dbb26ca6e2617edd9c3a6438b), attached receipts, custody implementation, exposure registry and committed compact results.

| Verification | Result |
| --- | --- |
| Historical baseline against 8852264c | PASS — protected files unchanged |
| Canonical specification 027f3db5… | PASS — independently recomputed |
| Freeze manifest 8feeac59… | PASS — commitment matches |
| Freeze receipt 74edf3e4… | PASS — independently recomputed |
| Journal 4ecb3d39… | PASS — independently recomputed |
| Six DEV input commitments | PASS |
| Decoder inventory | PASS — 3 D1 + 9 D3 + 9 D4 |
| Frozen Level-1 predictions | 108 reported |
| Registered overlap | 0 |
| Evaluation authorization | false |
| Evaluation raw directory | Reported absent |

The apparent raw-specification hash discrepancy is fully explained by LF versus CRLF serialization. The canonical digest matches exactly.

**Verification limitation.** The external manifest, DEV arrays and decoder binaries were not included in the compact packet. Their physical rehashes remain HPC-attested. The 153 passing tests are Tier-L's results. I independently executed focused synthetic and numerical checks without accessing evaluation data.

## 2. P0-05 — Option 1 ratified

National Highways documents date-level start_date and end_date parameters for its reporting API. [API](https://webtris.highwaysengland.co.uk/api/swagger/ui/index?utm_source=chatgpt.com)

I authorize the custodian-filtered archive as the scientific source boundary for this specific WebTRIS release.

My synthetic full-calendar replay reproduced the following.

| Check | Result |
| --- | --- |
| Incoming quarter-hour positions | 8,736 |
| Pre-UTC positions discarded | 4 |
| Archived positions | **8,732** |
| Operational blocks | 2,880 + 2,880 + 2,972 |
| Frozen registry accepts archive | YES |
| Frozen registry accepts original wire extent | NO |
| Excluded-row volume-field access | 0 |
| Excluded rows written | 0 |

Three precision corrections are mandatory.

- The wire begins **167 hours** after the exclusive legacy-window end. The retained archive begins 168 hours later.
- The third block lasts **30 days and 23 hours**.
- response.json() deserializes the complete provider page in memory. The boundary filter precedes row-level volume extraction and archive writing.

Shifting acquisition to April 2 would unnecessarily remove 92 eligible intervals. **No specification amendment or Tier 3A refreeze is required.**

### Binding Tier 3B custody conditions

1. Rehash the external manifest, 21 artifacts and six DEV inputs before first access. Verify subsequent reuse history and the original journal head.
2. Acquire the 6,080-site union once and project the two nested panels without additional requests.
3. Preserve actual discard counts, missingness, duplicates and request-level retry metadata. The complete-grid expectation is 24,320 discarded rows across the union.
4. The existing writer's incidental in-window Avg Speed column must remain sealed and unused. Vehicle count is the sole authorized analytical quantity.
5. Use one external grant, one continuing journal and one network-isolated scorer with automatic requeue disabled. Any interrupted stage returns to custody review.

This authorization establishes a **separate Phase 3 extension** under the renewed executive mandate. Round 17's negative outcomes, custody caveat and original confirmation family remain immutable. Future PeMS remains sealed.

## 3. Empirical milestone assessment

The latest committed compact files contain **98/98 affirmative artifact-verification flags and 85,298 finite numerical fields**, superseding Tier-L's earlier partial snapshot.

| Workstream | Tier-W assessment |
| --- | --- |
| P3-A | PASS — PeMS L2 confirms 5,295 supported sites, $d_{\mathrm{eff}}=3.1095$, 15 curves and empirical rank $1/26$. |
| P3-B | PASS — 28/28 complete. Pareto claims require qualification. |
| P3-C | INTERIM — 22/28 panels, 54 rotation records, including 12 linear-only historical-anchor additions. |
| P3-D2 | INTERIM — 15/18, all correctly classified as robustness-only. |
| P3-D1 | Tier 3A accepted. Tier 3B authorized. |

### Important scientific corrections

**Q5 Pareto frontier.** The reported 19/28 and 21/28 leverage-loss wins are supported. My independent nondominance calculation across ten fully covered designs establishes a more nuanced result.

| Regime | P4_020 mean frontier | Median frontier |
| --- | --- | --- |
| Leverage 10% | Dominated by P5 | Nondominated |
| Leverage 20% | Nondominated | Nondominated |
| Worst spatial block | Dominated by P2_phys | Nondominated |

The 20% leverage result is the strongest defensible frontier claim.

**D4 crossover.** Rotation-zero signed-readout gains against D3_graph are 48.37%–51.80% on SimBench L0 and 34.55%–58.29% on TAMU load N1125. However, SimBench rotation one at 50% shows a **59.05% deterioration**. The temporal-only variant also beats signed readout across all three SimBench rotation-zero budgets.

WebTRIS L1/L2 signed readout beats D1 at 10% and loses at 20% and 50%. Preserve this sharper crossover.

## 4. Both P1 findings require patches

### P1-01 — D2 numerical stability

**Mandatory correction before final closure.**

I independently reproduced the instability using a synthetic four-node weighted chain. Changing only a later observation mask changed an earlier prediction from approximately $−2.57\times10^{-8}$ to **99,079.29**.

Additionally, committed EEA Europe L2 rotation-two D2 RMSEs are 185.87, 185.45 and 185.39 against D1's 7.90, 7.55 and 6.92. These warrant investigation despite passing the gross anomaly threshold.

Require consistent component treatment, post-fallback gain and prediction validation, explicit numerical-recovery branch tests and prefix invariance. Reconcile affected D2 results while preserving unaffected checkpoints.

### P1-02 — Robustness source coverage

**Mandatory correction plus full 18-panel verification.**

My synthetic probes independently reproduced acceptance of a missing second-site report, an entirely out-of-window report yielding an all-missing matrix, and interval 96 incorrectly moving into the next day.

Require source identity and date coverage validation, deterministic report selection, daily interval bounds and explicit differentiation between genuine absence and acquisition failure.

## 5. Recommended *Nature* framing

### Angle A — The preferred sensing design depends on the service objective

This is potentially the strongest cross-domain finding.

Across eight outage regimes, P2_phys beats MI on physical RMSE in **20–27/28 panels**, yet wins on equal-site standardized RMSE in only **5–13/28**.

Build the central figure around this reversal, with connected scales and parent-network grouping. It supports a broader scientific statement about how the definition of reconstruction service changes optimal infrastructure design.

### Angle B — Reconstruction accuracy and operational reliability can diverge

The temporal robustness portfolio currently contains six Option B passes, eight failures and one undefined decision. March WebTRIS L0 and L1 each record 80/324 false-feasible declarations.

Use Tier 3B to examine whether that divergence transfers to a genuinely withheld period. Report declaration risk, false abstention and coverage together.

Keep two limitations explicit. Tier 3B contains no targeted-leverage treatment, and its decoder budgets use eligible-pool fractions while P3-C uses total-roster fractions. The blind study cannot directly confirm every development-portfolio finding.

## 6. Formal authorization artifacts

- Round18_TierW_Ruling.md — Binding review, release conditions and manuscript guardrails.
- Round18_TierW_Checks.py — Executed offline verifier, synthetic probes and optional HPC rehash mode.
- Round18_Verified_Metrics.json — Independent numerical results.

**Tier-W review issued at** 2027-01-02T11:32:54+00:00.

Use the following exact SHA-256 of the unchanged Markdown ruling for tier2_web_review_sha256.

纯文本

`b742e4ca933b75fd5b8c38f8e9842fd75abb609ff3b2fcf038703316090e58d4`

The custodian must record the actual subsequent grant issuance time. No further review is required before acquisition if all binding preflight conditions pass.

**Phase 3 overall code closure remains open.**

纯文本

`P0_05_BST_BOUNDARY_RULING: OPTION_1_CUSTODIAN_FILTERED_ARCHIVE_RATIFIED
TIER3A_WEBTRIS_FREEZE_VERIFIED: YES
TIER3B_WEBTRIS_RELEASE_AUTHORIZATION: AUTHORIZED
VERDICT: targeted_fixes_recommended`

Round18_TierW_Ruling.mdRound18_TierW_Checks.pyRound18_Verified_Metrics.json

ChatGPT 可能会出错。请核查重要信息。
