# Round 3 convergence and visual audit

Independent simulated Nature Communications review of *Prospective sensor-network compressibility and its operational limits across timescales*.

## Senior editor — Minor revision before submission

*Independent simulated panel   /   15 prior findings   /   34 main pages and 12 supplementary pages*

> The revision resolves the four issues that blocked submission in Round 2. The main result holds. Six wind recommendations passed over three years in Australia. The same six failed in 23 of 216 assessments across 36 complete 30-day periods.

### Editorial decision

The paper can keep its central claims and its negative results. The comparison across timescales is especially persuasive because the recommendations are fixed. The 216 assessments share six recommendations and a common record. They should not be treated as 216 independent trials.

Three scientific descriptions still need correction. The text uses different training centres in Results and Methods, assigns a graph screen and budget fractions to the wrong comparisons, and conflates the Australian and river rules for defining a gain. Each has a direct correction in the archived implementation. A fourth item concerns access to the separate anonymous review package.

| Review | Finding | Recommendation |
|---|---|---|
| Referee 1 | Proofs hold. Clarify support and graph fitting. | Minor revision |
| Referee 2 | Counts hold. Correct comparative eligibility. | Minor revision |
| Referee 3 | Lead works. Simplify the closing sentence. | Minor revision |
| Rendered proof | All 46 pages reviewed. No lost content. | Polish only |

### What was verified

The submission was read as an anonymous paper. The technical cross-check used the supplied commit, selected implementation files, frozen summaries and the controlling custody ruling. No measurements, fits or held-out evaluations were regenerated. The PDF review covers the supplied rendering. Compiler and BibTeX logs were not supplied.

> Source key   /   L means a line in the flattened manuscript ending 141416. B means a line in references(9).bib. M and S refer to the printed pages of main(6).pdf and supplement(3).pdf. Repository links in this report are for the authors. The audit is complete. Submission readiness remains conditional.

## Closure map — Disposition of every Round 2 finding

*Previous labels are retained. Current priorities count remaining actions, including the conditional archive check.*

| Prior ID | Topic | Round 3 | Where the decision turns |
|---|---|---|---|
| P0-A | Training inputs | Reduced to P1 | M4, 20–24   •   L64, 244–252, 281, 300 |
| P0-B | Hazard fits | Reduced to P2 | M24–25, S12   •   L313, 1028 |
| P0-C | Mask approximation | Reduced to P2 | M26–28, S3   •   L323, 331, 343, 470 |
| P0-D | Schedules and grids | Reduced to P2 | M9, 13, 27, S12   •   L92, 339, 1047 |
| P1-E | Australian losses | Closed | M11, 19, S10   •   L110–112, 230, 894 |
| P1-F | Comparative tests | P1 remains | M28   •   L345, Tables S4–S5 |
| P1-G | Hindsight claims | Reduced to P2 | M17, 19, 24, S9   •   L214, 232, 311, 741 |
| P1-H | Matched comparisons | P1 remains | M7, 21–24, S6   •   L82, 266, 281, 520–521 |
| P1-I | US scale anomaly | Closed | M15, 18, S8   •   L198, 224, 712–717 |
| P1-J | Figure design | Closed | M4, 6, 10, 13, 15–16   •   Figs. 1–5 |
| P1-K | Blinded availability | Unverified P1 | M29–30   •   L365, 368 |
| P2-L | Readability | P2 remains | M1, 7   •   L25, 82 |
| P2-M | Notation, reversal | Closed | M23–26   •   L296, 304–311, 319 |
| P2-N | Proof details | P2 remains | M13, 15, S5   •   L164–166, 489–490 |
| P2-O | Reference details | P2 remains | M32, 34   •   B44–50, 434–441, 488–496 |

### How to read the dispositions

The original P0 defects concerned reproducibility of the main analyses. Their key corrections are present. A lower-priority item under the same letter describes the remaining edit. The cross-check of the graphic labels passes under J. The optional size adjustment for Fig. 4 appears only under N.

### What stays fixed

Keep the fixed historical forecasts, separate retrospective EPA comparison, equal-parent river weighting, failed joint tests, undefined gains, prior-exposure disclosures and single preserved river evaluation. The results support a timescale warning. They do not isolate the causal effect of forecast gap, missingness or river direction.

[Implementation and evidence at the supplied commit](https://github.com/zhengliang311/sensing-compressibility/commit/419ce27419300e8ee271a2e873b1e02ad248ad73) — 419ce27419300e8ee271a2e873b1e02ad248ad73

> The ledger groups related edits by the original letter. The four P1 items include three scientific reporting corrections and one check on the review files. Seven P2 items complete the proof.

## Referee 1   /   A — Define the support once

*Results §2.1   /   Methods §§4.1–4.3   /   Main pp. 4 and 20–24   /   Table S1*

### The training procedure is now recoverable

L244 gives g = max(4, min(36, floor(T/20))), leading and expired-gap mean fill, completed-series centring, and division by the observed training SD. Active inputs require two observations, at least 5% coverage, positive variation and, for T ≥ 25, observations in at least three of five chronological blocks. The code uses a population SD above max(10⁻¹², 10⁻¹² times the absolute observed mean).

### A   •   Retire the old Results formula

At L64, “per-node training standardization” still subtracts the observed mean from the raw training series. A carried value changes the completed-series mean. For example, the observations 1, missing, 3 have mean 2. The completed values 1, 1, 3 have mean 5/3. This matters for the Gram matrix.

> We standardized each completed training series as described in Methods §4.1. For live sensor inputs, we subtracted the observed training mean and divided by the observed training standard deviation.

### A   •   Distinguish eligible, supported and scored sites

L244 assigns a positive SD to every eligible site. Eq. (2) uses all N sites. L300 defines the standardized denominator by observation count alone. Yet L281 puts an unsupported site in the SimBench rotation-0 holdout. Of 10,458 eligible sites, 10,456 were supported, and 1,045 of the 1,046 held sites were supported. This leaves 9,411 candidates.

> We calculated variance concentration and missingness over the supported training sites. For unsupported targets the decoder returned the training mean. Their observed errors contributed to pooled physical RMSE. The standardized mean included only supported targets with at least one valid observation in the scoring window.

Use the supported set for both sums and log N_sup in Eq. (2) and for the entropy statement at L254. At L300 use the same supported and observed subset in the sum and h. In Eqs. (8) and (10) use a zero target scale outside support. Define the physical climatology scale directly from observed training residuals where needed.

[Prefix construction and scoring](https://github.com/zhengliang311/sensing-compressibility/blob/419ce27419300e8ee271a2e873b1e02ad248ad73/sensingcompress/v2/phase2a.py#L35-L57) — See also lines 168–186 and data_loading.py 136–164. The numerical consequence for an unsupported target depends on its actual evaluation coverage.

[Feature denominators](https://github.com/zhengliang311/sensing-compressibility/blob/419ce27419300e8ee271a2e873b1e02ad248ad73/sensingcompress/v2/phase2c_controls.py#L1346-L1360) — Variance concentration uses supported scales. Missingness divides the supported-site missing count by T times the number supported.

## Referee 1   /   B and C — What the two forecasts estimate

*Methods §§4.3–4.5   /   Main pp. 24–28   /   Supplementary Note 1 and Table S7A*

### B   •   First-hit probabilities and the fitted references

The three log-normal models use log N_sup with size slope 0, 1 or fitted. Path A and the three logistic hazards use log C. Path A fits the 12 service, placement and tolerance combinations separately. Fold standardization, affine location, the [−8, 6] log-scale bound and generic penalty are correctly assigned. The two size-only configurations SH and SC tie exactly on both scores in every primary slice.

At L313, “centred at the training mean log-budget” leaves the averaging unit implicit. Define θ as the location offset, standardized-feature slopes and log scale. For Path A the centre is the mean across training rows of each row’s mean log positive grid count. The ridge term is 0.05 times the squared norm of θ.

> The common-size prior constrained the slope with respect to log capacity to [0, 1] and the log scale to [−16, 6]. The automatic prior used this branch for varying size-only fits with two-sided information.

[Fit, parameter bounds and prior branches](https://github.com/zhengliang311/sensing-compressibility/blob/419ce27419300e8ee271a2e873b1e02ad248ad73/sensingcompress/v2/scaling_protocol.py#L407-L441) — Lines 483–508 specify the size prior, including its different log-scale centre and penalty weights. Lines 570–588 construct the six references. A direct supplement pointer is sufficient.

### C   •   Sampling and conditional uncertainty

L343 correctly uses uncentred RMS over observed field entries in the recent window divided by cumulative observed RMS, the median split and the 10⁻¹² offset in both parts of the error ratio. Eq. (10) is exact for fixed, unclipped linear prediction with the stated moment and invertibility assumptions. Eq. (11) is a proxy without a coverage guarantee.

At L470, “up to 25 training observation patterns” conflicts with the sampling unit at L331. Use the following wording before Eq. (S8).

> We sampled up to 25 training rows without replacement using seed 314159 and reused the rows across layouts. We grouped repeated masks with their multiplicities. If the sample contained no observed target, we used the full prefix.

[Row sampling and fallback](https://github.com/zhengliang311/sensing-compressibility/blob/419ce27419300e8ee271a2e873b1e02ad248ad73/sensingcompress/v2/phase2a.py#L214-L226) — At L331 replace “training variance” by “the unconditional proxy variance in physical units”. With no live sensor, the contribution uses the diagonal of the Ledoit–Wolf proxy multiplied by the squared target scale. See prior_forecast.py 108–122 and 140–159.

## Referees 1 and 2   /   D and H — Separate the three budget comparisons

*Main pp. 6–9, 13 and 21–28   /   Fig. 2b–c, Table 1 and Tables S1 and S7B*

### D   •   Calibration periods and five-panel totals agree

The second half of development training contains one warm-up and six calibration blocks. The width flag tests equality to the warm-up. The single validation horizon is longer. A day count is an approximation to the archived step partition. External tests used a 210-day schedule with seven 30-day blocks and retained the earlier history.

| Panel | Replay | Validation | Equal? | FF / D | FA / A |
|---|---|---|---|---|---|
| EEA | 104–105 d | 365 d | No | 0/0 | 0/0 |
| WebTRIS | 3 d | 21 d | Yes | 0/33 | 0/33 |
| US CONUS | 104–105 d | 365 d | No | 0/15 | 9/24 |
| TAMU | 13 d | 92 d | Yes | 0/3 | 0/3 |
| SimBench | 13 d | 92 d | Yes | 0/36 | 0/36 |
| Five primary | — | — | — | 0/87 | 9/96 |
| EPA, retrospective | 104–105 d | 365 d | No | 0/0 | 9/9 |

Replace “0/0 declarations” at L92 with “On retrospective EPA the policy abstained on all 36 queries, including all nine achievable queries.” At L1047 replace “Zero denominators indicate no eligible queries” with “A zero denominator means no recommendation was issued for FF or no tested count passed for FA. In either case the rate is undefined.”

[Frozen panel summaries](https://github.com/zhengliang311/sensing-compressibility/blob/419ce27419300e8ee271a2e873b1e02ad248ad73/workflow/03_diagnosis/batch_009_phase2c_stage3c_l2_eval_and_d4_sweep/results/stage3c_q3_and_tamu_audit.json) — Restrict each panel to the primary mask-averaged predictor and the activity-stratified policy. The five-panel total excludes retrospective EPA. All nine misses in the primary total come from US CONUS.

### H   •   The decoder used a subset of the development grid

L281 groups “the 756-fit GPU decoder ablation” with six fractions. L296 says three budgets, consistent with Fig. 2c. The ceiling convention is shared. The tested fractions differ.

> Placement curves and development calibration used 5%, 10%, 20%, 30%, 50% and 70% of eligible sites, rounded up and capped at capacity. The GPU comparison used only 10%, 20% and 50%. First-hit forecasts and external evaluations used the capacity grid in Eq. (6).

[Grid definitions](https://github.com/zhengliang311/sensing-compressibility/blob/419ce27419300e8ee271a2e873b1e02ad248ad73/sensingcompress/v2/phase2a.py#L16-L20) — See also phase2c_controls.py 1412–1423 and 1470–1491. The implementation distinguishes the two ceiling grids and the positive floor-of-capacity grid.

## Referee 1   /   H and M — Graph construction and decoder fairness

*Results §2.2   /   Methods §§4.1–4.4   /   Supplementary Table S1*

### H   •   Move the neighbour screen to the correct layers

L266 attaches “screened to 64 neighbours by absolute correlation plus physical edges” to linear correlation. A reader following this rule could discard a positive Pearson edge when many stronger negative correlations exist. The learned layers use different candidate lists.

> For each site we retained up to eight positive Pearson neighbours, taking the larger weight when symmetrizing. For mutual information and one-step partial R², we screened pairs using the symmetric union of the 64 strongest absolute correlations per site and the physical edges. The stability layer recorded Pearson-edge recurrence across five chronological blocks.

Replace “with a small entropy tie-breaker” by “We maximized held-out energy retention at the equal-weight bandwidth plus 10⁻⁴ times the entropy of the layer weights.” The additive term can reverse a sufficiently small nonzero score difference.

[Dense and sparse layers](https://github.com/zhengliang311/sensing-compressibility/blob/419ce27419300e8ee271a2e873b1e02ad248ad73/sensingcompress/v2/representation.py#L146-L159) — The sparse equivalent is at lines 192–203 and 246–264. Lines 384–397 combine single layers, equal weights and six blends, then rank the regularized scores.

### Placement and neural comparisons that pass

The positive-pivot Schur update gives the weighted trace decrement in Eq. (7). L279 now selects the decoder covariance first. The QR control at L290 uses the equal-layer basis through 95% of centred raw energy. Grouped FeederBW rotations hold out 28, 18 and 18 sites. Keep the two analysed power quantities distinct from the source label “four-channel FeederBW”.

| Fig. 2c | Sensor counts | Signed wins | Best linear |
|---|---|---|---|
| LamaH-CE | 88, 175, 437 | 3 of 3 | D3 for all |
| PeMS | 68, 135, 337 | 2 of 3 | D1, D3, D1 |
| California EPA | 6, 11, 28 | 0 of 3 | D3 for all |
| FeederBW | 20, 40, 100 | 0 of 3 | D3 for all |

[Archived decoder comparison](https://github.com/zhengliang311/sensing-compressibility/blob/419ce27419300e8ee271a2e873b1e02ad248ad73/workflow/03_diagnosis/batch_009_phase2c_stage3c_l2_eval_and_d4_sweep/results/stage3c2_option_a_d4_compact_summary.json) — Seven variants × four panels × three budgets × three rotations × three seeds = 756 fits. The 84 reproducibility repeats are included. Signed attention wins five cells against the better linear decoder.

[Chronological stopping split](https://github.com/zhengliang311/sensing-compressibility/blob/419ce27419300e8ee271a2e873b1e02ad248ad73/sensingcompress/v2/transformer_d4.py#L212-L223) — For H at L296, identify the trailing training segment used for early stopping. Cite the run settings for the split, patience, maximum epochs and weight decay. Lines 302–321 give the suite defaults.

### M25 eligibility in Table S1, L520–521 and L569

Add “The M25 fit required at least 90% coverage in weeks 1–6. The sensitivity analysis used 70%.” The corresponding panels have 728 and 743 sites. The input pools also differ. The count change cannot be attributed to the threshold alone.

## Referee 2   /   E and F — Australian verification and the two gain rules

*Main pp. 9–11, 19, 25 and 28   /   Figs. 3b and 5a   /   Tables 1 and S5*

### E   •   Pooled outcomes and event loss agree

| Field | Pooled failures | 30-day failures | Δ event loss | Alternative |
|---|---|---|---|---|
| Pressure | 1/36   (2.78%) | 143/1,296 | +0.63324085 | 123/143 |
| Temperature | 0/27   (0.00%) | 97/972 | +0.52113501 | 81/97 |
| Wind | 0/6     (0.00%) | 23/216 | −0.79091457 | 20/23 |

Event loss is the negative logarithm of the probability of the observed hit or no-hit outcome. Reconstructing the events from the 54 curves at two tolerances gives the differences above for Path A minus constant fraction. The mean from full precision is +0.12115376 nats, which rounds to +0.1212. The three printed inputs alone give +0.1211 after rounding. Keep the reported mean.

At the stricter tolerance all 18 pressure crossings used 10 or 15 stations, below the lower forecast bounds of 62–219. The block result for wind is 23/216 = 10.65%. The first 11 failures already imply 11/216 = 5.09%, above 5%, even if every remaining assessment succeeded.

[Frozen probabilities](https://github.com/zhengliang311/sensing-compressibility/blob/419ce27419300e8ee271a2e873b1e02ad248ad73/workflow/03_diagnosis/batch_013_phase2d_tier1a_australia_train/results/tier1a_freeze_diagnostics_compact.json) — Matched by field, placement, service and rotation to the realised curve, and then evaluated at the corresponding absolute tolerance.

[Realised curves](https://github.com/zhengliang311/sensing-compressibility/blob/419ce27419300e8ee271a2e873b1e02ad248ad73/workflow/03_diagnosis/batch_014_phase2d_tier1c_australia_eval/results/stage2_eval/tier1c_eval_curves_compact.json) — The common-mask month-by-three-hour-slot anomalies and the seven-day random, leverage and geographic outage mixture at 10%, 20% and 30% are correctly described at L315.

### F   •   Replace the final qualification in L345

“Whenever a required reference policy fails the absolute screen” overstates the Australian comparator requirements. It also omits the proposed policy from the condition for defining a difference.

> For each Australian comparator, we calculated the equal-field mean gain only when both policies met both rate limits in every field. Option B also had to meet the count, boundary and deletion criteria in every field. In each primary river network, both policies had to meet the full absolute screen for their gain to be defined.

Retain the 0.02 gain requirement against each comparator and deletion robustness for the proposed policy. Australian rotation 0 used zero decoder graph weight in every field. Its complete-block summaries match calibrated Ledoit–Wolf exactly. Neither external verdict changes.

## Panel synthesis   /   G, I and K — Inference, disclosures and review access

*Main pp. 15–20 and 24–30   /   Supplementary Notes 1–3 and Tables S3–S6*

### G   •   Keep the retrospective interpretation throughout

Proposition 1 and its proof correctly bound leakage of the lifted signal out of the low eigenspace. The floor concerns normalization by NL. At L304–311, Proposition 2 partitions first hits at fixed window and threshold. Its difference term is the probability of an earlier crossing followed by failure at k. The cross-window statement is now explicitly separate. Reversing physical edges before renormalizing can change the Chung operator. Stationary reversal leaves its symmetric part invariant.

For common support, the number of failed declarations with a passing alternative is A − U − (D − F). In CONUS, 560 − 5 − (672 − 348) = 231. In France, 223 − 114 − (168 − 96) = 37. The remaining failures number 117 and 59. These identities cannot identify an implementable alternative in advance. In Table S4 L741 replace “budget-selection errors versus unattainable queries” with “failures with and without a passing alternative on the tested grid”.

### I   •   The continental scale and uncertainty are correctly limited

All 12 paired CONUS intervals match Table S3. Against common mode the physical interval is [−0.5263, −0.3805] and the standardized interval is [+13.86, +133.51]. A large positive standardized gap persists across 18 deletions. The discussion limits the reported variance range to smaller panels and acknowledges the layout change. It leaves individual site contributions unresolved.

At L323, “holding frozen predictions, layouts, and observation masks fixed” risks suggesting that errors were shuffled against a stationary mask. For finding C, use “We resampled each block’s errors and observation indicators together, keeping the fitted models and layouts fixed.”

[Protected wording at the supplied commit](https://github.com/zhengliang311/sensing-compressibility/blob/419ce27419300e8ee271a2e873b1e02ad248ad73/workflow/03_diagnosis/batch_017_phase2d_tier2b_hydrology_eval/web_attachments/Round17_TierW_Ruling.md#L39-L43) — Both quote bodies match the ruling exactly in UTF-8 after removing the Markdown quote prefix. L354 matches line 39 in 677 bytes. L495 matches line 43 in 750 bytes. The SI now restores the canonical typographic apostrophe in Hub’Eau and the minus sign in −999. Keep both passages.

### K   •   Conditional check outside the manuscript

The four revision files do not demonstrate access to the anonymous package promised at L365 and L368. The named repository cannot establish what a blinded reviewer receives. If the submission already provides working anonymous access to the rosters, scores, scripts, figure sources and receipts, close K without changing the manuscript.

## Referee 3   /   L, N and O — Lead with the operational contrast

*Abstract L25   /   Results L82   /   Table 1   /   Note 3   /   References 24, 47 and 49*

### L   •   The abstract opens with the strongest result

The supplied abstract contains 137 words when a nonbreaking space separates words. The first sentence gives the comparison immediately. Its final long sentence still asks readers to interpret “two-parent transfer, joint directional, and operational reliability tests” and “under Option B” before the terms have been explained. The following edit keeps the timescale contrast and identifies the denominator.

### Suggested abstract   •   134 words

> All six recommendations for monitoring wind speed in Australia met their error limits when assessed over three years. Across 36 consecutive 30-day periods, the same recommendations failed 23 of 216 assessments. We studied 28 monitoring panels across five domains to ask whether historical observations predict how many sensors are needed and how reliably those sensors meet an error limit. On five large development networks, a model using network characteristics reduced average log loss by 60.6% compared with a fixed-fraction model. The forecasts failed the combined tests on Australian weather and river discharge. Using river direction reduced physical reconstruction error in the contiguous United States, but the model failed the joint test of river connectivity and prediction. Over 30-day periods, 51.8% of US and 57.1% of French recommendations failed. Long-term averages can conceal short-term failures.

### L   •   Distinguish agreement from zero error

At M7 L82, “reproduced earlier GPU runs to 0.0 RMSE” can imply perfect reconstruction. Use “The 84 repeated GPU fits had the same RMSEs and stopping epochs as the original GPU fits.” Give the CPU comparison in a separate sentence. Include the repeats in the 756 total.

### N   •   Final typography

The contents entry fits on S1. The actual S5 heading ends in “Devi-” with “ations” alone on the next line. Use “River data and protocol deviations” in both places. At M13 L164–166 use 1,296, 1,276 and 1,003 as in the supplementary tables. Figure 4 is readable but would benefit most from additional width.

### O   •   Metadata and proof

All 49 distinct cited keys resolve in the 49-entry bibliography. B488–496 and M32 give 2026 for Measurement 264, 120123. B435 and M34 give Kahan, W. M. The year 2023, data version and Australian subset now appear in reference 47. Its DOI is in B49 but absent from the printed reference. Add the documented access date or dates and make the DOI visible. Do not use the river retrieval date for Australian observations.

## Evidence index — Checks against the frozen records

*Linked sources resolve at the supplied commit except for external bibliographic records.*

[Development scores and six comparison models](https://github.com/zhengliang311/sensing-compressibility/blob/419ce27419300e8ee271a2e873b1e02ad248ad73/workflow/03_diagnosis/batch_009_phase2c_stage3c_l2_eval_and_d4_sweep/results/stage3c_primary_5l2_scored_report.json) — All 12 slices have lower loss against all six references on both metrics. The 72 log-loss and 72 Brier comparisons are descriptive, with SH and SC tied. Mean log losses are 0.76302073 and 1.93436353 for Path A and constant fraction. Mean Brier scores are 0.08640199 and 0.32466883.

[Australian feasibility and comparison](https://github.com/zhengliang311/sensing-compressibility/blob/419ce27419300e8ee271a2e873b1e02ad248ad73/sensingcompress/v2/phase2d_e1_harness.py#L842-L852) — See lines 941–950 for both policies in each field and 1393–1411 for resampling-mask counts. The common mask and monthly three-hour means are in phase2d_runner.py 765–779.

[River feasibility and comparison](https://github.com/zhengliang311/sensing-compressibility/blob/419ce27419300e8ee271a2e873b1e02ad248ad73/sensingcompress/v2/phase2d_tier2_hydrology_harness.py#L211-L221) — Lines 293–303 apply the full screen to both policies. The paired bootstrap in phase2d_tier2_hydrology_runner.py 93–111 recomputes observed counts with errors.

[Australian forecast and policy summaries](https://github.com/zhengliang311/sensing-compressibility/blob/419ce27419300e8ee271a2e873b1e02ad248ad73/workflow/03_diagnosis/batch_014_phase2d_tier1c_australia_eval/results/stage2_eval/tier1c_eval_results_summary.json) — The three pooled outcomes and the complete-block results agree with S5. The equal-field means and the pooled rate use different denominators. Equal field weighting is the reported primary aggregation.

[River scores and adjudicated output](https://github.com/zhengliang311/sensing-compressibility/blob/419ce27419300e8ee271a2e873b1e02ad248ad73/workflow/03_diagnosis/batch_017_phase2d_tier2b_hydrology_eval/results/stage2_eval/tier2b_evaluation_summary.json) — All 35 Table S4 network-policy rows agree on the six counts and absolute eligibility. The two comparator gains remain undefined. The six CONUS paired controls give the twelve printed intervals.

[WebTRIS fit roster](https://github.com/zhengliang311/sensing-compressibility/blob/419ce27419300e8ee271a2e873b1e02ad248ad73/scripts/v2/materialize_stage3a_hpc.py#L666-L671) — The fit uses the default 90% training coverage at lines 132–134. The eligibility step is at lines 76–86.

[WebTRIS alternate roster](https://github.com/zhengliang311/sensing-compressibility/blob/419ce27419300e8ee271a2e873b1e02ad248ad73/scripts/v2/materialize_phase2a_canaries.py#L145-L162) — The alternative input panel uses the first six weeks and a 70% minimum coverage cutoff.

[Publication record for reference 24](https://sans.ac.upc.edu/node/286) — The volume year is 2026. The year embedded in the DOI or in the internal BibTeX key need not match the volume year.

[NOAA citation for reference 47](https://www.ncei.noaa.gov/metadata/geoportal/rest/metadata/item/gov.noaa.ncdc%3AC01688/html) — NOAA includes the subset, dataset DOI 10.25921/jp3d-3v19 and access date in the recommended citation.

[Australian evaluation access receipt](https://github.com/zhengliang311/sensing-compressibility/blob/419ce27419300e8ee271a2e873b1e02ad248ad73/workflow/03_diagnosis/batch_014_phase2d_tier1c_australia_eval/results/stage1_custodian/receipts/tier1c_2022_2024_roster_acquisition_receipt.json) — First recorded custodian access for the 2022–2024 evaluation was 28 December 2026 UTC. That timestamp alone cannot establish the training download date.

## Mode A3   /   Main PDF — Main pages 1–11

*Every page was rendered. All five graphics and Table 1 were also inspected at higher magnification.*

**01 · Title and abstract**  The opening fits. The author placeholder, address, abstract and keywords remain separate. No truncation. The abstract meets the requested limit.

**02 · Introduction**  Citations and paragraph spacing are even. The page continues a sentence from M1 without losing text.

**03 · Study overview**  The two-line Results heading and the first spectral expressions fit. The transition to Fig. 1 is clear.

**04 · Figure 1**  All four boxes, connectors and three study bands fit. “Graph-mode alignment” is intact. The counts distinguish 19 panels plus one cutoff from six large panels. L64 still needs the revised training definition.

**05 · Placement results**  Greek symbols, units, signed percentages and rotation counts are legible. Dense prose fits the text width.

**06 · Figure 2**  Panel a says 20 entries. The b legends are separate from the plots. All three budgets per panel and the heat-map annotations in c are legible. The leader lines remain distinguishable.

**07 · Decoder results**  Long fit and comparison sentences fit. Clarify the zero difference in L82. The first-hit expression runs across the page turn and remains readable.

**08 · Forecast scores**  The expression resumes correctly. Mean scores, censoring and exposure text remain within the margins.

**09 · Schedule and weather**  The replay-versus-validation durations fit. The retrospective EPA denominator requires a verbal explanation at L92.

**10 · Figure 3**  Stacked components, country labels and the hatched French bar are clear. The chart distinguishes four held-out contrasts from two training ranks. Its bottom labels clear the caption.

**11 · Weather results**  Event-loss signs, pooled field counts and the wind lower bound are intact. The page is dense, with no obscured characters.

> Figure 1 uses regular labels around 6.69 pt. Figures 2 and 3 use approximately 6.83–6.91 pt at the present PDF scale. These values refer to normal label spans. Mathematical subscripts are smaller.

## Mode A3   /   Main PDF — Main pages 12–23

*The proof is usable at its current page size. One figure remains denser than the others.*

**12 · River holdouts**  Eligibility counts and intervals are legible. A sentence continues after the full Table 1 on M13. Both parts are present.

**13 · Table 1**  All three parts and their notes fit. The five-panel row is labelled. The count columns remain separate. Add consistent thousands separators to the Australian entries.

**14 · Directed control**  The continuation of the transfer paragraph and the downstream comparison are intact. No detached section heading.

**15 · Figure 4**  The two error scales, 18 deletion markers, lower plot, control labels and numerical columns are distinct. “Regional results” resolves the earlier ambiguity. Regular labels measure about 6.15–6.28 pt. Avoid further reduction.

**16 · Figure 5**  The date marker, year totals, partial period, green area and callouts fit. The caption explains coincident markers. The label range is scoped to US and French panels. Regular labels are about 6.83–6.91 pt.

**17 · Failure partition**  The former inverted question-mark glyph has gone. The proof says “Failure rates exceeded 50% in both primary networks”. Discussion starts cleanly.

**18 · Discussion**  The physical and standardized comparisons are clear. The lower-scale concentration range is correctly limited. No missing signs in the loss decomposition.

**19 · Operational limits**  The Australian pooled range is correct. The alternative-budget example is explicitly retrospective. Fractions and line breaks are readable.

**20 · Methods, Eq. (1)**  The carry-forward expression and first displayed equation fit. Bold and italic notation remain distinguishable.

**21 · Eq. (2), Prop. 1**  The entropy definition and floor are legible. The weighted Laplacian stays together. The graph paragraph continues on M22 without a stranded symbol.

**22 · Eqs. (4)–(5)**  Both covariance expressions and their right-hand equation numbers fit. Capacity and rotation text are legible.

**23 · Eqs. (6)–(8)**  The grid breaks at the union. Braces, the Schur quotient and the decoder inverse fit. There is no collision with the equation tags.

> No visual blocker. Figure 4 is the exception to the approximate 7 pt claim. At the same aspect ratio, a roughly 14% increase in artwork width would bring 6.15 pt to about 7 pt. This is an optional production adjustment.

## Mode A3   /   Main PDF — Main pages 24–34

*Proofs, eligibility conditions, availability text and all 49 numbered references were inspected.*

**24 · Proposition 2**  The two lines of Eq. (9) have a single aligned tag. The persistence condition is legible. The standardized denominator needs the support restriction in A.

**25 · Forecasting**  The interval probabilities and censored category fit. The lower portion begins the directed operator and continues on M26.

**26 · Directed operator**  The transpose and stationary-reversal expressions are distinct. The controls and conditional uncertainty paragraph are dense but legible.

**27 · Eqs. (10)–(11)**  The excess-risk norm, root, numerator and denominator are complete. The development schedule fits below them.

**28 · External schedule**  The second schedule and ratio appear correctly. The operational criteria occupy a long paragraph. The partition continues onto M29.

**29 · Custody quotation**  The complete quotation is inset, including the missing review and unresolved USGS equivalence. Data availability continues onto M30.

**30 · Availability, refs. 1–8**  The page starts with the end of Data availability. Code availability, declarations and the opening numbered references fit.

**31 · References 9–20**  Hanging indents, author names, the sparse-placement reference and volume numbers fit. No reference is cut off.

**32 · References 21–32**  Reference 24 prints 264, 120123 (2026). Conference proceedings and article numbers remain distinct.

**33 · References 33–46**  End punctuation, page ranges and dataset titles fit. No reference is stranded across the turn to M34.

**34 · References 47–49**  The short final page is acceptable. The Australian subset and Kahan initials print as intended. Add the access metadata for ref. 47.

> No unresolved “??” markers, clipped formula numbers, missing pages or stray inverted question marks were found. There were no embedded raster images in either PDF. The inspection did not involve a physical print run. The supplied PDFs alone cannot verify a claim about compiler warnings.

## Mode A3   /   Supplement — Supplementary pages 1–12

*Supplementary Notes 1–3 and all seven tables were inspected in reading order.*

**01 · Contents**  The title and entries fit. Page references 2, 4, 5 and 6 lead to the correct destinations. Note 3 is a single line here.

**02 · Note 1**  Equations (S1)–(S4) and the proof-ending square render cleanly. The start of the second proof continues onto S3.

**03 · Note 1 continued**  The end of the second proof and the linear risk derivation fit. The final square is present. Change the sampling unit before Eq. (S8).

**04 · Note 2**  All three exposure categories and the stopping rule are visible. Dates and thresholds fit the available width.

**05 · Note 3**  Only the last six letters of “Deviations” appear on the second line. Shorten the heading. The quotation, negative sentinel value and subsequent record remain readable.

**06 · Table S1**  Both the roster and date key fit. The N footnote distinguishes support. Supply actual M25 cutoffs in the note.

**07 · Table S2**  Loss components and paired intervals align. The separate hit, no-hit and support counts are legible. No broken table row.

**08 · Table S3**  The service columns, bootstrap draws, six pairs of intervals and topology summary fit on one page. The signs and interval precision are consistent.

**09 · Table S4**  All 35 policy rows, absolute decisions and horizon and partition blocks are visible. The caption still implies a selection error. Use the descriptive wording in G.

**10 · Table S5**  The field headings span the relevant blocks. The pressure failure is in the correct column. The grouped years and pooled period are distinct. Dense but intact.

**11 · Table S6**  The retrieval chronology, response totals, UTC fractions and missing-quality-flag counts are clear. The page has ample space.

**12 · Table S7**  Parts A–C fit. The null key, calibration widths, subtotal and protocol crosswalk remain readable. Clarify the two zero denominators under B.

> Each supplementary table fits on one page. No new page break is required for the present manuscript. Recheck only pages affected by the edits, especially S5, S6, S9 and S12.

## Decision ledger   /   1 of 2 — Remaining scientific and access checks

*No P0 remains. Letters refer to Round 2. The priority at left is the current decision.*

| Priority | ID | Assessment | Source anchors and action |
|---|---|---|---|
| **P1** | A | Use the same site definitions throughout. | M4 §2.1 L64, M20–24 §§4.1–4.3 L244, 250–254, 281, 294, 300. Use completed-series centring for training, supported sites for Eq. (2) and missingness, and supported observed targets for standardized scoring. Keep valid physical errors for mean-predicted unsupported targets. |
| **P1** | F | Correct when a comparative gain is defined. | M28 §4.5 L345, S9–10 Tables S4–S5. For Australia require both policies to meet both rate limits in every field to define a gain. Option B must also meet support, boundary and deletion requirements. River gains require full absolute eligibility on both sides. |
| **P1** | H | Match the five layers and decoder budgets to the tested methods. | M6 Fig. 2b–c, M21–24 L266, 281, 296 and S6 L520–521, 569. Use the 64-neighbour screen for MI and lag. State the additive entropy term. Identify the 10%, 20% and 50% GPU subset. Give M25 coverage cutoffs of 90% and 70%. |
| **P1** | K | Verify anonymous access once, if still outstanding. | M29–30 Data and Code availability L365, 368. A working blinded review package closes this item. It was not part of the four supplied revision files. This is an access check, with no finding of absent underlying records. |
| **P2** | B | Define the log-budget centre and common-size bounds. | M24–25 §4.3 L313, S12 S7A L1028. Give equal weight to each row’s grid mean, identify the penalized parameters and distinguish the common-size prior from generic ridge. |
| **P2** | C | Name the sampling unit and what moves together. | M26–28 L323, 331 and S3 Note 1 L470. Sample rows, then group masks with multiplicity. Use unconditional proxy variance for no live inputs. Resample errors with their observation indicators. |

> A, F and H require corrections to the description of existing choices. K is conditional on the separate review package. The two P2 entries above and five on the next page complete the proof.

## Decision ledger   /   2 of 2 — Final proof changes and verdict

*The three referees agree. No new analysis, tuning, evaluation or research direction is requested.*

| Priority | ID | Assessment | Source anchors and action |
|---|---|---|---|
| **P2** | D | Distinguish a missing rate from a zero rate. | M9 §2.3 L92, S12 S7B L1036, 1041, 1047. EPA issued no declarations and missed all nine achievable queries. Explain the zero denominators separately for each rate. |
| **P2** | G | Remove the last causal-sounding label. | S9 Table S4 caption L741 versus M17 L214 and M19 L232. Describe failures with or without a passing alternative on the tested grid. |
| **P2** | L | Unpack the abstract ending and repeat-fit sentence. | M1 Abstract L25, M7 §2.2 L82. Replace the protocol terms by the two primary river networks and give failure rates among recommendations. Report zero difference between GPU RMSEs to avoid implying zero prediction error. |
| **P2** | N | Finish the small proof repairs. | M13 Table 1 L164–166, M15 Fig. 4 and S5 Note 3 L489–490. Group thousands consistently. Shorten the heading to avoid “Devi- / ations”. Preserve or enlarge Figure 4 at production scale. |
| **P2** | O | Finish the NOAA citation. | M34 reference 47 and B44–50. Print the dataset DOI and give verified access dates by stage. The Australian evaluation record gives 28 December 2026 UTC for first custodian access. |

> The requested convergence audit is complete. Final submission sign-off should follow the targeted text and access corrections. Keep the empirical records frozen and preserve both custody quotations exactly as supplied in Round 3.

```text
P0_count: 0
P1_count: 4
P2_count: 7
new_direction_proposed: no
disagreement_status: aligned
goal_achieved: yes
verdict: minor_revision
```
