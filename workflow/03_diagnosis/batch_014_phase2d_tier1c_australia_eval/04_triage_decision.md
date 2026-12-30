# Round 14 Triage Decision & Dated Reporting Erratum — Phase 2D E1 Australia Tier 1C Accepted (`milestone_passed`) & Tier 2 Hydrology Protocol Authorized

- **Date**: 2026-12-30
- **Repository**: `https://github.com/zhengliang311/sensing-compressibility.git` (`main`)
- **Audited Evidence Revision**: `589d2a7125eb733862ecdb1ce27c3998c08c85de`
- **Immutable Executed Production Code Revision**: `47bedea2c0919fc038a555c153782bf8a5ce7a74` (`0` diff bytes in code/config/doc/test)
- **Tier-L Audit (`02_codex_audit.md`)**: `AUDIT_VERDICT: PASS_NO_P0`, `OPEN_P0_COUNT: 0`, `OPEN_P1_COUNT: 0`, `OPEN_P2_COUNT: 3` (`P2-01`, `P2-02`, `P2-03` — all CLOSED with dedicated receipts verified by Tier-W)
- **Tier-W Review (`03_web_diagnosis.md`, `web_attachments/Round14_Tier1C_Review.md`)**:
  - `VERDICT: milestone_passed`
  - `P0_COUNT: 0`
  - `P1_COUNT: 0`
  - `P2_COUNT: 3` (new reporting errata `W-P2-01`, `W-P2-02`, `W-P2-03` — resolved below with zero re-scoring or refreezing!)
  - `TIER1C_AUSTRALIA_EVAL_ACCEPTED: YES`
  - `RECOMMENDED_NEXT_ROUTE: ROUTE_A_TIER2_HYDROLOGY`
  - `PHASE2D_TIER2_HYDROLOGY_PROTOCOL_GO: AUTHORIZED`
- **Independent Local Reproduction**: `python workflow/03_diagnosis/batch_014_phase2d_tier1c_australia_eval/web_attachments/Round14_Tier1C_Checks.py round14_tier1c_australia_eval_receipts.zip --repo .` -> **`exit 0`** (`PASS for compact consistency`).

---

## 1. Binding Scientific & Custody Acceptance

1. **Permanent Out-of-Domain Blind Ground Truth**: Australia Tier 1C (`evaluation_sha256 = a98a5e5090a94209f939cd474d419728ca87e0302c3b7e295c3984a0eabc1f87`, final journal head `465ae5cc29eecae90095609521165f213d7b66e7eb286841f19cde12bb8c6a2e`) is **ACCEPTED PERMANENTLY AND IMMUTABLY**. Every positive and negative outcome is preserved unchanged — **no refit, refreeze, re-score, replacement cohort, or new Australia attempt is authorized**.
2. **Round 13 G3 Impossibility Argument Officially Withdrawn**: Both Tier-L and Tier-W reconciled all `63/63` method–field–rotation declaration counts (`36/27/6` including `5/11/3` escalations for rot 0 Option B) and closed original `P2-01`, `P2-02`, and `P2-03`. G3's failure is verified empirical ground truth.
3. **Manuscript Framing Sharpened for *Nature Communications***:
   - Core thesis: *"Spatial structure can order reconstruction difficulty while leaving both the required monitoring density and short-horizon service reliability substantially miscalibrated."*
   - **Level-1 Achievability vs. Conditional Budget Decomposition (Verified by `Round14_Tier1C_Checks.py`)**:
     - `Path A - null_const_frac = +0.096556` = **`+0.121154` event/achievability penalty** + **`-0.024597` hit-weighted conditional budget gain** (Temperature conditional budget gain `-0.812` outweighs `+0.521` event penalty!).
     - `Path A - null_size_only_hazard_matched_reg = +0.110740` = **`-0.010705` event/achievability gain** + **`+0.121445` budget penalty**.
     - **Pressure (`eps=0.25`)**: All `18/18` crossings occurred at `10` (`8×`) or `15` (`10×`) stations, strictly below frozen 90% interval lower bounds (`62`, `156`, or `219`) — complete stringent-tolerance calibration failure.
     - **Wind (`eps=0.50`)**: The `9` physical-service cases account for **`99.97%` of wind Brier loss** (mean forecast `94.50%` vs `0/9` hits, including placements with `0` unseen hazard steps predicting `94.98%` and `95.99%`!), whereas standardized `eps=0.50` predicted `1.52%` and realized `0/9` hits (`0.03%` of wind Brier).
   - **G3 Timing & Pooled-vs-Repeated Service Contrast**:
     - By **25 January 2023** (end of the first 13 blocks starting in 2022), Wind Option B had already incurred **`11/78`** false-feasible calls — making `11/216 = 5.093% > 5%` mathematically impossible to pass even with zero subsequent errors!
     - Calendar Q4 2024 covered `8.39%` of scheduled time yet only `~2.03%` of day-weighted network site-ticks — explaining why whole-window `shift` RMSE barely registers (`1/36, 0/27, 0/6` FF) while repeated 30-day service decisions expose acute operational vulnerability.

---

## 2. Dated Reporting Erratum (Closing `W-P2-01`, `W-P2-02`, `W-P2-03` — Zero Re-Scoring)

All three Tier-W reporting corrections are formally recorded in the manuscript evidence ledger below while keeping the original Round 14 handoff/receipts immutable on disk:

1. **`W-P2-01` (CLOSED — G1 Contrast Label & Exact Values)**:
   - In `sensingcompress/v2/phase2d_e1_harness.py#L675`, `rewired_gap` equals `selected_representation - rewired` (`+0.199 / +0.329 / +0.316`), **not** `physical - rewired`.
   - The verified `physical - rewired` gaps (`q["physical"] - q["rewired"]`) in `(sea_level_pressure, air_temperature, sustained_wind_speed)` order are **`0.288804`, `0.154769`, `0.258888`**, kept strictly separate from the common-mask directional contrasts.
2. **`W-P2-02` (CLOSED — G3 3-Field Ranges, Exact Availability Bounds & Causal Qualification)**:
   - Complete rot-0 Option B `2024` FF rates across all three fields: Pressure `87/396 = 21.97%`, Temperature `58/297 = 19.53%`, Wind `9/66 = 13.64%` (`13.64%–21.97%`; prior prose `19.5–22.0%` omitted Wind).
   - Complete rot-0 Option B Dec `16–31, 2024` partial-block FF rates: Pressure `35/36 = 97.22%`, Temperature `24/27 = 88.89%`, Wind `3/6 = 50.00%` (`50.00%–97.22%`; prior prose `88.9–97.2%` omitted Wind).
   - Exact first-33-month (`2022-01..2024-09`) field availability range across all 3 fields is **`95.10%–99.03%`** (Pressure `96.73%–99.03%`, Temp `96.61%–99.03%`, Wind `95.10%–98.84%`); December 2024 availability is **`13.55%–13.57%`** (`2024-10`: `38.59%–39.24%`, `2024-11`: `13.69%–13.76%`).
   - **Causal qualification**: The `realized_mask` diagnostic establishes an abrupt late-2024 decline in observed site-ticks, NOT a proven `Source_Code 401` feed cut-off, exact active station count, or causal attribution of G3 error counts (and G3 had already breached `5%` mathematically by 25 Jan 2023).
3. **`W-P2-03` (CLOSED — Physical Interpretation Scope & Unreported Sensitivities)**:
   - Retire the unqualified claim that Australian pressure is more compressible than every infrastructure network in Stage 3B training unless supported by a comparable fraction/tolerance/mask support table.
   - Explicitly distinguish native Level-1 effective rank (`3.960` for SLP) from directional paired ranks (`4.039` raw, `6.097` anomaly), and explicitly state that `2/6` directional inequalities are training-derived effective ranks while `4/6` are held-out outcome contrasts (`4/4` pass on anomalies, `3/4` pass on raw).
   - Explicitly record that the compact archive does not contain separate outputs for the preregistered altitude, coast, exposure, source, pressure-reduction, or 300-site density sensitivity checks; mark them unreported/unavailable in the manuscript ledger without launching any new Australia blind analyses.

---

## 3. Pre-Committed Stopping Rule & Round 15 Charter (`ROUTE_A_TIER2_HYDROLOGY`)

- **Pre-Committed Stopping Rule (Anti-Rescue-Test Commitment)**:
  - **After a valid, custodian-verified Tier 2 Hydrology confirmation readout (regardless of positive, mixed, or negative sign), this project proceeds directly to manuscript drafting (`paper-writing-relay`) — NO post-hoc rescue escalation to Tier 3 Traffic (`WebTRIS >= 2024-04-01`, `PeMS >= 2026-05-11`)!** Tier 3 Traffic remains deferred and sealed unless an independent scientific claim prospectively justifies it before Tier 2 unsealing.
- **Round 15 (`batch_015_phase2d_tier2_hydrology_protocol`) Strict Scope & Permission Boundary**:
  - **AUTHORIZED**: Protocol design, preregistration document + JSON spec, LamaH-CE exposure/calendar-audit clearance report (using existing authorized repo scripts/dev metadata ONLY), isolated Tier 2 Hydrology runner/custody code (`sensingcompress/v2/` + `scripts/v2/`), and offline synthetic unit/rehearsal tests.
  - **STRICTLY PROHIBITED (SEALED)**: ZERO Tier 2 (`USGS 2023–2024`, `Hub'Eau 2023–2024`, `LamaH-CE 2016–2017`) or Tier 3 (`WebTRIS >= 2024-04-01`, `PeMS >= 2026-05-11`) inventory discovery, listing, download, mounting, observation access, or scoring until Round 15 passes independent Tier-L + Tier-W verification and receives a separate affirmative Tier-W authorization!
- **All 7 Mandatory Round 15 Tier 2 Protocol Requirements (from `Round14_Tier1C_Review.md §4`)**:
  1. **Scope & Eligibility (`configs/phase2d_exposure_registry.json`)**: `usgs_conus_L2_q_2023_2024` primary (2018–21 dev provenance), `usgs_huc05_L0_q_2023_2024` & `usgs_mississippi_L1_q_2023_2024` nested sensitivities (transitive alias reconciliation, each physical gauge-date scored at most once in any combined estimate); `hubeau_L1_q_2023_2024` primary EU panel (2012–14 dev provenance, explicitly `routed: false` — discharge transfer only, cannot independently replicate directed-edge mechanism). Report unequal lead times & parent familiarity.
  2. **Conditional `lamah_ce_L0_q_2016_2017`**: Independent exposure clearance audit documenting exact `audit_phase2b_lamah_ce.py#L99` post-cutoff calendar-line streaming (end-date scan without discharge decoding); strict `degimpact` exclusion across eligibility, features, tuning, inference; precommitted QC variant, topology eligibility, removal rule on unresolved exposure; conditional result can NEVER replace a failed primary panel or cast a deciding vote.
  3. **Input Contract**: Provider-calendar daily dates including leap day (`2024-02-29`, `731` days in `2023–2024`, `731` days in `2016–2017`), product vintages, QC/revision flags, alias rules, exact unit conversions (`USGS ft³/s * 0.028316846592`, `Hub'Eau L/s / 1000.0`), missing & zero-flow conventions, regulation & flood strata, dev-fixed rosters/scales/masks, absent vs transfer-failure vs insufficient-support taxonomy, stop thresholds, separate input vs held-target availability, and retaining missing sites in denominators.
  4. **Level-1 Estimands**: Immutable Stage 3B freeze `80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde` + prediction-only adapter (`phase2d_adapter.py`, `0` diff); `36` targets per primary panel (`2` services × `3` placements × `2` tolerances × `3` rotations); frozen zero anchor, integer cap, first crossing, no-hit mass, min support, abstention; compare `path_a` vs BOTH original nulls (`null_const_frac` & `null_size_only_hazard_matched_reg`), requiring lower equal-parent log loss AND no higher Brier vs each (with parent-specific results visible; replicated-win reserved for agreement in BOTH primary parents); descriptive event/budget decomposition; dual physical + equal-site standardized reporting.
  5. **Directed-Network Mechanism Controls (Verified Routed Panels ONLY)**: Downstream, reversed, symmetrized, covariance-only, and degree/component/distance-matched rewired controls with equal information, capacity, masks, and decoder; frozen travel-time lags & time-of-issue boundaries (strictly excluding future downstream input); fixed minimum effect & no-mixing rewiring stop; mainstem concentration, low-flow, flood, and small-basin strata; synchronized basin & contiguous time-block uncertainty.
  6. **Operational Decision Accounting (G3)**: Export ALL queried budgets, escalations, and actual `effective_b` for every comparator (closing Round 13's omission bug by construction!); synthetic reconciliation test before release covering absent denominators & infeasible comparators; prespecified daily-flow calendar (`731` days = `24` complete 30-day blocks + `11` residual days), partial-block weights, coverage & false-feasibility limits, stress vs primary horizons; independent service gate.
  7. **Fresh Custody Namespace**: New `phase2d_tier2_hydrology` namespace; external pre-discovery digest commitment of ALL parents' frozen cohorts, predictions, orders, action ledgers, code, environment, contrasts, availability rules, and byte-level archive anchor BEFORE ANY readout; separate Tier-W review & affirmative release authorization; roster-only custodian, strict date filters, time-limited role grant, read-only staged files (`0o444`/`0o555`), offline non-root scorer, exclusive `.release.lock`, `--no-auto-requeue`, append-only hash-chained journal with durable `score_start`, and hard stop on any mismatch/exposure concern/retry.
