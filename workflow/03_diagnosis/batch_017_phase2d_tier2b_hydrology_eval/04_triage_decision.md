# Round 17 Neon Triage Decision & Code Hub Closure (`batch_017_phase2d_tier2b_hydrology_eval`)

- **Date**: 2027-01-01
- **Pinned Immutable Scientific & Execution Commit**: `5d82fe94de7c81acf116ad42f5f8cefedb46af5f` (**0 diff bytes** in `sensingcompress/`, `scripts/`, `configs/`, `docs/`, `tests/`, and `batch_001`–`batch_015`; `batch_016` and `batch_017` are subsequent workflow evidence archives)
- **Round 17 Evidence Commit**: `018c273b61b5e4d7ba6ab220ff3bb147ff38331e`
- **Tier-L Audit (Preserved Verbatim)**: `workflow/03_diagnosis/batch_017_phase2d_tier2b_hydrology_eval/02_codex_audit_tier2b_eval.md` (`TIER1_EVAL_VERDICT: FAIL`, `OPEN_P0_COUNT: 1`, `OPEN_P1_COUNT: 1`, `OPEN_P2_COUNT: 0`; verified `50,052/50,052` scalar reconciliations, `0` code diff, all 10 UTC chronology conditions, and `0` Tier 3 Traffic access)
- **Tier-W Binding Adjudication**: `workflow/03_diagnosis/batch_017_phase2d_tier2b_hydrology_eval/web_attachments/Round17_TierW_Ruling.md` (SHA-256 `4d913e838f2ffdebb84407a58553cb9896ae62f8e1272f53eea37c4b015a9aa9`) & companion verifier `Round17_Evidence_Checks.py` (SHA-256 `e8021e2ff0316d71ef1fcc12cc75a4de29a0ed5d5b7c42c1ee16f125c69937af`) & `Round17_Verified_Metrics.json` (SHA-256 `605b1b7704bda4c49a5956e8a88c8b247c00d7b5f3252a519e87166174d1924a`)

---

## 1. Binding Tier-W Disposition (Accepted in Full)

```text
VERDICT: needs_custody_caveat
P0_01_ADJUDICATION: WAIVED_WITH_TRANSPARENT_DISCLOSURE
P1_01_ADJUDICATION: WAIVED_ZERO_NUMERICAL_IMPACT
CODE_STAGE_COMPLETE: YES
READY_FOR_PAPER_WRITING_RELAY: YES
TIER3_TRAFFIC_STATUS: DEFERRED_AND_SEALED
```

### Accepted Custody Caveats (Mandatory Reporting Obligations in Manuscript & SI)
1. **`P0-01` (`WAIVED_WITH_TRANSPARENT_DISCLOSURE`)**: Retain Tier-L's `FAIL` in the permanent record alongside `Round17_TierW_Ruling.md`. Never claim "single acquisition", "zero retries throughout", or "fully compliant". Describe Tier 2B Hydrology strictly as **a prospectively frozen evaluation on historical temporal holdouts, scored once after a documented acquisition deviation**. Include the verbatim Methods and SI provenance paragraphs from `Round17_TierW_Ruling.md` §1 (including the `t51243`–`t51247` task table, 2,720 repeated USGS gauges [34.96%], cumulative 445 HTTP 200 / 9 HTTP 429 USGS ledger counts, separate provider retrieval cutoffs, and Hub'Eau `L/s` QmnJ product convention).
2. **`P1-01` (`WAIVED_ZERO_NUMERICAL_IMPACT`)**: Disclose the 1,040 LamaH-CE missing-flow (`-999`) observations whose original blank `qcol` was stored as `0` strictly on invalid flows (`0` blank flags on valid flows; excluded before scoring under both `aspub` and `qc_strict` masks; zero numerical impact). Retain LamaH-CE as a conditional paired secondary analysis with no deciding vote.
3. **Handoff Wording Erratum Corrected**: Correct `01_handoff.md`'s "zero diff through batch 016" to: **0 diff bytes in `sensingcompress/`, `scripts/`, `configs/`, `docs/`, `tests/`, and `batch_001`–`batch_015` vs `5d82fe94`; `batch_016` (`27` files + rollover brief) and `batch_017` (`16+` evidence files) are subsequent workflow evidence archives preserving all prior artifacts.**

---

## 2. Binding Manuscript Claim-Boundary Guardrails (Inherited by `paper-writing-relay`)

1. **Central Thesis Statement**: *"In a frozen temporal evaluation, improved sensor-budget forecasts on several panels and lower continental physical reconstruction error coexisted with failure of the two-parent transfer test, the joint directional test and the operational reliability test."* Keep all three negative primary verdicts in the Abstract and lead Results table.
2. **Level-1 Scaling Transfer**:
   - Report equal-parent primary failure upfront (`JLL 2.1174` vs `1.4594` const-frac [`+0.6580`, 90% CI `[+0.4362, +0.7395]`] and `2.9787` size-only [`-0.8613`]; Brier `0.3374` vs `0.3723`/`0.6741` does not establish calibration).
   - State accurately: *"four of four panels with one intervening calendar year met their individual point criteria"* (`CONUS 1.1327` with `18/18` HUC-2 deletions, nested `Mississippi 1.3683`, nested `HUC-05 1.4726` [CI crosses 0], secondary `LamaH-CE 1.2529`), never double-counting nested US panels and never claiming causal attribution of Hub'Eau failure to the 8-year gap alone.
   - Explicitly note that **all 30 scorable standardized primary targets were right-censored (`no-hit`)** (all 14 primary hits were physical), and label the Hub'Eau finding (6 standardized `eps=0.50` no-hits with `0.0072%–0.1867%` predicted no-hit probability causing `66.85%` of French event loss and `92.45%` of French net JLL excess vs constant fraction) strictly as a **post hoc diagnostic**.
3. **M2 Directed Spatial-Prior Mechanism**:
   - Frame CONUS physical NRMSE (`0.2744`, beating all 6 comparators by `2.11%–90.09%`, `993–1000/1000` favorable draws) strictly as **"lower physical error for same-day reconstruction under the frozen design"** — NEVER causal propagation or 1-day-ahead superiority (`causal_propagation = "not_identified"`).
   - Report both failed CONUS primary criteria (`Q1_spatial_nontrivial = 0.1040` vs R1 `0.1611`, `p = 17/26`; standardized NRMSE `386.6292`, worsening `26.58%` vs `common_mode_only 305.4460` and `1.53%` vs `reversed_directed 380.8031`; full range including `installed_physical_mean = 18,106.5798`).
   - **Drop any causal western-drought attribution**: the CONUS `downstream - common_mode` standardized gap (`+81.1832`) remains positive under **all 18/18 HUC-2 deletions** (omitting HUC-12 reduces it most to `+50.2219`, HUC-15 leaves `+71.4566`, HUC-18 increases it to `+84.8197`).
   - Present the 3/3 regional topology passes (`Mississippi`, `HUC-05` [plus 2-bin], `LamaH-CE`, each `p = 1/26`) alongside 0/3 regional predictive passes.
4. **G3 Decision Sufficiency**:
   - Scope the `29.90%–57.14%` false-feasible range specifically to **`Option B` across the four US and French panels** (`CONUS 51.79%`, `Hub'Eau 57.14%`, `Mississippi 54.48%`, `HUC-05 29.90%`; `LamaH-CE 5.28%`).
   - Pair risk with abstention/coverage (`Hub'Eau all_six_max`: `14.58%` FF vs `80.72%` FA & `17.44%` boundary coverage; `LamaH all_six_max`: feasible at `4.45%` FF / `11.38%` FA).
   - Report `infeasible_comparator` and **both gains undefined** (`None`), preserving the pre-discovery Hub'Eau rot0 `Option B == calibrated_lw` structural equality separately from realized risk.

---

## 3. Code Hub Closure & Immediate Next Action

- **Code Hub Status**: **CLOSED (`code_stage_complete`)**. Zero computational milestones remain open. No reacquisition, rescoring, retuning, or new grants are authorized.
- **Tier 3 Traffic Status**: **PERMANENTLY DEFERRED AND SEALED** (`WebTRIS >= 2024-04-01`, `PeMS >= 2026-05-11`).
- **Next Phase**: Transition immediately to **`paper-writing-relay`** (`sensing-compressibility-paper-gemini`) to construct our *Nature Communications* Claims-Evidence Matrix, Acceptance Contract, deterministic publication figures, and full LaTeX manuscript.
