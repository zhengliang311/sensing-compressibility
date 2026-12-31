# Round 15 Handoff — Tier 2 Locked Hydrology Protocol (`phase2d_tier2_hydrology_v1`) Design, Linux POSIX Qualification & Two Architectural Escalations

- **Repository**: `https://github.com/zhengliang311/sensing-compressibility.git` (`main`)
- **Code Revision Audited (`02_codex_audit_final.md` & `gpu2 t51175`)**: `9ab0e3a85028e15b0580f404cdfbf9682252a4a6` (`0` diff bytes in ALL protected historical files vs `47bedea2`, `745e96da`, `80c9343b`, `cd94ff8c...`, and `batch_001`–`batch_014`)
- **Access Boundary**: **`access = "sealed"`** (`release_id = "phase2d_tier2_hydrology_v1"`). **ZERO Tier 2 or Tier 3 discovery, listing, download, mount, observation access, or scoring has occurred.**
- **Remote Linux Qualification (`gpu2 t51175`, `rc=0`, `Python 3.10.14`, `euid=1000`, `986.58 MB` peak RSS, `val_npz_opened=0`)**: **`60 / 60` tests PASSED (`0 skipped`)** including native unmocked non-root POSIX `0o444`/`0o555` isolation!

---

## 1. Executive Summary & Why We Escalate Now (Stage-2 Circuit Breaker)

Following your Round 14 authorization (`PHASE2D_TIER2_HYDROLOGY_PROTOCOL_GO: AUTHORIZED`), we implemented `phase2d_tier2_hydrology_v1` across 10 strictly new files covering all 7 Round 14 requirements, ran **3 independent adversarial read-only Tier-L Codex audits + 2 Fix Cycles**, and executed an authorized Linux `Python 3.10.14` POSIX & DEV-geometry qualification job on `gpu2` (`t51175`, read-only on Batch 005/008 DEV `meta.npz` ONLY).

**What Is Already Cleanly Verified (`PASS` across Tier-L Codex + `gpu2` Python `3.10.14`)**:
- **Level-1 Scaling Transfer (72 primary + 108 secondary targets)** on immutable Stage 3B `80baa188...` (`archive = 26388a28...`) via untouched `FrozenStage3BAdapter`, with exact `joint = event + conditional_budget` decomposition, equal-parent weighting, and strict `replicated_both_parents` flag.
- **G3 Operational Decision Accounting**: Complete 3,780-row action ledger (with `174` escalated declarations reconciled across `90,720` complete-block queries), 24×30d blocks (`13`+`11`) + 11d partial (`720/731` vs `11/731`) + 731d shift, absent denominators, infeasible comparators, delete-one stability, and rotation-specific `20261223 + r` seeds across all 24 warmup/calibration/final orders.
- **Dual-Actor Custody Chronology (`P0-02` CLOSED)**: External `custodian_acquisition_receipt.json` + complete 10-timestamp chain from `freeze_committed_at <= authorization_issued_at < first_custodian_eval_access_at ... <= grant.expires_at`, verified natively on non-root Linux `Python 3.10.14` `0o444`/`0o555`!
- **LamaH-CE Static Exposure Clearance & Verified `degimpact` Projection (`P1-02` CLOSED)**: Verbatim line-level audit of `audit_phase2b_lamah_ce.py` (line 99) + `materialize_phase2b_canaries.py` + `lamah_qc_audit.json` (`230/230` dated gap members `post_cutoff_payload_parsed = false`, `874/882` gauges) + cryptographic 18-member NPZ redaction proof.
- **CONUS Computational Feasibility (`t51175`)**: Component-wise `Q1` takes **`4.68s`** and exact component-wise covariance fusion takes **`0.84s`** on real CONUS (`N = 7,780`, `< 1 GB` peak RSS)!
- *(Two tiny mechanical Tier-L P1 leftovers — `P1-03` basic ISO timestamp regex `20250601T120000Z` and `P1-08` post-`os.replace` journal lock-unlink guard — are already diagnosed to 1–3 lines and will be fixed cleanly in our post-ruling finalization commit.)*

**TWO Genuine Scientific / Topological Conflicts Requiring Your Binding Tier-W Ruling Before Freezing**:

---

## 2. Escalation #1 (`P0-01`) — Directed Mechanism Estimand Identification Under Common Forcing / Climatology Shift

After Fix Cycle 2 (which added daily cross-sectional demeaning + strictly positive modes orthogonal to `ker(L_sym)` + causal installed-only `common_mode_only`), our independent Tier-L auditor (`02_codex_audit_final.md` §2.3–2.5) proved a **fundamental mathematical identification limit of ANY instantaneous (`lag = 0`) Chung directed prior**:
1. **Heterogeneous training climatology (`mu_j = 10 - 2*exp(-j/32)`) + spatially IDENTICAL evaluation flows (`y_tj = 10 + sin(t)`)**: Standardization creates a static spatial gradient `z_perp = 2*(a_j - mean(a))`, yielding `Spatial Q1 = 0.9927 (p = 1/26)` and `downstream NRMSE = 0.5876` beating `reversed` (`0.6383`, `-7.9%`), `matched_rewired` (`1.0379`), `covariance_only` (`1.2110`), AND standardized `common_mode_only` (`0.8261`) -> **full false-positive pass with ZERO spatial discharge variation!**
2. **Synchronous spatially-graded common driver (`y_tj = 10 + exp(-j/32)*sin(t)`, zero propagation lag)**: Yields `Spatial Q1 = 0.9927 (p = 1/26)` and `downstream NRMSE = 0.1614` beating `reversed` (`0.1814`, `-11.0%`), `matched_rewired` (`0.2957`), `covariance_only` (`0.3470`), AND `common_mode_only` (`0.2920`) -> **full false-positive pass with ZERO temporal propagation!**

**Two Concrete Resolution Paths for Your Ruling**:
- **Option M1 (Recommended — Separate Instantaneous Directed-Prior Predictive Advantage from Causal Lag-1 Downstream Propagation)**:
  1. Explicitly re-scope the instantaneous (`lag = 0`) 5-control comparison as **"directed spatial-prior predictive advantage"** (adding installed-only **physical-unit** mean alongside standardized `common_mode_only`, and explicitly prohibiting a causal propagation claim from `lag = 0` alone!).
  2. Require a **dedicated causal `lag = 1` directional-propagation gate** for any causal downstream-propagation claim: predicting `y[t, h]` using strictly `<= t - 1` inputs (controlling for each target's own/common lagged state so synchronous `a_j * f(t)` with white `f(t)` OR static climatology shift CANNOT pass!), where `upstream(t-1) -> held(t)` must strictly beat `reversed(t-1) -> held(t)` under time-of-issue `<= t` (verified to REJECT BOTH of Codex's §2.3 & §2.5 counterexamples while PASSING a genuine downstream traveling wave!).
- **Option M2 (Bounded Alternative — Pure Predictive Directed-Prior Claim Only)**:
  - Retain the instantaneous 5-control comparison strictly as a prospective **predictive reconstruction / topology-retention test** on routed DAGs (explicitly disclaiming causal propagation inference, keeping `lag = 1` upstream-vs-reversed purely descriptive), while adding installed-only physical-unit mean as an additional comparator.

---

## 3. Escalation #2 (`t51175` Discovery) — Real River-Tree Rewiring Null Jamming (`7%–20%` Turnover!)

Running `t51175` on **real authorized DEV `meta.npz` geometry** (zero locked data!) exposed a show-stopping geometric fact BEFORE freeze:
- **5-bin distance-constrained tree-reconnecting rewiring hits ONLY `7.0%–20.7%` turnover (`0/25` seeds `>= 50%`) across ALL FOUR real river networks**:
  - `usgs_conus_L2_q` (`7,780` gauges, `6,653` edges, `1,127` components): **`7.0% / 7.9% / 8.3%`** (`0/25`)
  - `usgs_mississippi_L1_q` (`2,508` gauges, `2,429` edges): **`14.3% / 15.4% / 16.2%`** (`0/25`)
  - `usgs_huc05_L0_q` (`617` gauges, `609` edges): **`14.9% / 18.4% / 20.7%`** (`0/25`)
  - `lamah_ce_L0_q_aspub` (`874` gauges, `827` edges): **`10.0% / 11.9% / 15.4%`** (`0/25`)
- **Why**: Just as Australia's 8-NN geodesic graph jammed at `23%` under 5-bin swaps, a sparse planar river **tree** (where every edge is a bridge!) cannot cross-swap two edges within the same narrow 20% distance quantile bin while simultaneously reconnecting 3 subtrees!
- **Meanwhile, per-component degree- and weight-multiset-preserving rewiring DOES mix cleanly**: `usgs_huc05` (`99.2%`), `usgs_mississippi` (`95.5%`), and `lamah_ce` (`89.4%`) all pass `25/25 >= 80%`! On `usgs_conus_L2_q`, global-proposal non-spatial rewiring hit only `55.3%` solely because `_sparse_switch` drew edge pairs globally across `226` multi-edge components (`98.32%` theoretical max turnover) and discarded cross-component pairs — switching to **per-component proposals (`40 * m_c` inside each multi-edge component `c`, matching `phase2c_controls._physical_swaps`)** immediately restores `> 85%–90%` turnover on CONUS too!

**Two Concrete Resolution Paths for Your Ruling**:
- **Option R1 (Recommended — Per-Component Degree- & Weight-Multiset-Preserving Rewiring `>= 80%` Turnover as Primary Matched Null + Descriptive Distance-Stratum Sensitivity)**:
  - Use **per-component degree- and weight-multiset-preserving rewiring** (`40 * m_c` within each multi-edge component `c`, `25` seeds, strict `>= 80%` turnover no-mixing stop rule — matching our validated Phase 2C river control and verifying `25/25 >= 80%` on authorized DEV `usgs_conus_L2_q/meta.npz` before freeze!), while documenting the real DEV 5-bin tree-jamming proof (`7.0%–20.7%`) and optionally reporting a descriptive 2-bin or non-tree distance-matched companion.
- **Option R2 (Alternative — Relaxed Distance-Matched Non-Tree / Broad-Bin Null)**:
  - Keep distance-bin matching by either dropping tree-connectivity preservation (`connected_components` unconstrained within component) or using 2 broad distance bins (`<= median` vs `> median`), requiring verified `25/25 >= 50%` turnover on authorized DEV `usgs_conus_L2_q/meta.npz` before freeze.

---

## 4. Specific Rulings Requested (Please Include Exact Machine-Readable Verdict Block)

Please review the enclosed Round 15 protocol package (`05_plan_fidelity_and_integrity_audit.md` + `round15_tier2_hydrology_protocol_package.zip` containing `spec.json`, `preregistration_v1.md`, `lamah_ce_exposure_clearance_report.json`, `r15_gpu2_qualification_receipt.json`, and all 3 Tier-L audits) and provide binding rulings on:
1. **`P0-01` Directed-Mechanism Estimand**: Choose `Option M1`, `Option M2`, or specify exact alternative requirements.
2. **Real River-Tree Rewiring Null (`t51175`)**: Choose `Option R1`, `Option R2`, or specify exact mixing/binning requirements.
3. **Conditional `lamah_ce_L0_q_2016_2017` Exposure Clearance**: Issue `CLEARED_CONDITIONAL` (with mandatory `degimpact` projection verification) or `EXCLUDED_UNRESOLVED_EXPOSURE`.
4. **Protocol & Next-Step Gate**: Confirm whether closing `P0-01` + rewiring ruling + trivial `P1-03`/`P1-08` + re-verifying `25/25` turnover & `60+/60+` tests on `gpu2` (verified by a clean `PASS_NO_P0` Tier-L Codex audit) is sufficient to authorize **Tier 2A Freeze-Only Execution (DEV-only, ZERO `2023–2024` / `2016–2017` access)** in Round 16 (or requires one more protocol-only review before Tier 2A Freeze).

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
