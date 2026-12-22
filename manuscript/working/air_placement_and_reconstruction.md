# Where to measure and how to reconstruct hourly PM₂.₅

## Results

### The preferred estimator depended on the evaluation sites

With 31 monitors retained in the US-wide network, the preferred estimator depended on which sites we evaluated. At exactly the same locations, the sample linear minimum mean-square error (LMMSE) estimator had lower mean squared error (MSE) than Tikhonov regularization across the network. The difference, sample LMMSE minus Tikhonov, was −1.266 (95% simultaneous confidence interval −1.942 to −0.589). At the 40 sites excluded from every deployment, the difference was instead +1.373 (0.648 to 2.097). All MSE differences are in (µg m⁻³)². Thus, the lower error across the network did not extend to this fixed group of unmeasured sites.

The direction also varied across deployments. Across the two US networks, 13 of 44 intervals favoured sample LMMSE, 6 favoured Tikhonov regularization and 25 included zero. Both evaluation sets favoured sample LMMSE at 4, 8, 11, 15 and 23 retained sites in the western network and Tikhonov regularization at 204 and 218 sites in the US-wide network.

In Germany, sample LMMSE had lower MSE in both evaluation sets at all 12 deployment sizes. All 24 simultaneous intervals lay below zero. For example, with 15 monitors retained, the difference at the 15 sites reserved for evaluation was −1.387 (−2.265 to −0.509).

### A consistent estimator advantage did not imply a consistent placement advantage

We next held sample LMMSE fixed in Germany and varied which monitors supplied observations. In this comparison we subtracted the MSE of the multilayer placement from that of each alternative, so positive differences favour multilayer placement.

At the fixed evaluation sites, the difference for spatial coverage was +3.491 (1.625 to 5.358) with 7 monitors retained, but −1.983 (−3.439 to −0.526) with 22 retained. The same reversal occurred across the network: +2.415 (1.036 to 3.794) and −2.077 (−3.166 to −0.988), respectively. Across four alternatives, 12 deployment sizes and two evaluation sets, 14 intervals favoured multilayer placement, 17 favoured the alternative and 65 included zero.

### The US networks showed limited evidence of an advantage over simpler placements

In the western US network, retaining four sites by multilayer ranking rather than choosing four sites uniformly at random reduced network-wide MSE by an estimated 5.224 relative to the random-placement mean (one-sided 95% simultaneous lower bound 1.151). In the US-wide network, however, mean error across random placements was lower than that for multilayer placement at all ten sizes below the full candidate set, in both evaluation sets.

Across the two networks, only 6 of 140 estimable comparisons had a positive simultaneous lower bound for the advantage of multilayer placement. The point estimate was negative in 116 comparisons. The one-sided procedure tested for an advantage of multilayer placement; the negative estimates describe the direction of the difference rather than establishing a statistically supported advantage for the alternatives.

![Paired contrasts in hourly PM₂.₅ reconstruction at each deployment size.](../../figures/revision/air_matched_comparisons_20261214_r1/air_matched.png)

**The preferred estimator and placement depend on the evaluation sites and deployment size.** **a**, With multilayer placement held fixed, circles indicate lower mean squared error (MSE) for sample LMMSE and squares for Tikhonov regularization. **b**, With sample LMMSE held fixed, circles favour multilayer placement and squares favour the indicated alternative. Random denotes the mean MSE over 99 placements. The two rows compare performance across all sites and at a fixed subset excluded from every placement. Filled symbols indicate directions supported by the corresponding simultaneous 95% intervals or bounds; open symbols give the direction of the point estimate only. We adjusted separately for estimator and placement comparisons in Germany and in the US (four families). US placement comparisons tested only for a multilayer advantage. **c,d**, Points and whiskers show selected differences and their family-specific two-sided 95% simultaneous confidence intervals for the two evaluation sets at the same deployment (**c**) and for two deployment sizes at the same evaluation sites (**d**). The subtraction order is given above each plot. [Vector figure](../../figures/revision/air_matched_comparisons_20261214_r1/air_matched.svg).

## Methods

We evaluated concurrent reconstruction under normal availability in 2022. Each contrast used the same hours with valid original measurements at the same target sites. We divided the difference in summed squared errors by the common number of observed site–hours. We evaluated the whole network and a fixed subset of sites with historical measurements that could never supply current observations. The fixed sets comprised 15 of 146 sites in Germany and 13 of 76 and 40 of 312 sites in the western and US-wide networks, respectively. We sampled the German subset without replacement and used the end of each training ranking in the US networks.

For the [estimator comparisons](source_data/air_matched_estimators.csv), we used the same multilayer placement for both methods at each deployment size. For the [German](source_data/germany_matched_placement.csv) and [US](source_data/us_matched_placement.csv) placement comparisons, the alternatives were degree on the geographic graph, farthest-first spatial coverage starting from the candidate medoid, QR selection on the geographic graph and the mean MSE over 99 uniformly random placements. The German QR design used a D-optimal extension beyond 103 sites. The random comparison averaged errors across placements rather than averaging predictions before scoring.

We resampled days in circular blocks within each quarter, using the same dates for every contrast in a family. Block lengths were 14 days in Germany and 28, 21, 21 and 35 days in successive quarters in the US. We used 9,999 paired resamples and the maximum absolute standardized deviation to construct two-sided 95% simultaneous intervals separately for the 24 German estimator comparisons, the 44 US estimator comparisons and the 96 German placement comparisons.

Of the 176 planned US placement contrasts, 22 involved a QR placement unavailable in the US-wide network and 14 compared identical sets of retained sites. The latter were zero by design, irrespective of reconstruction error. We used a common critical value to construct one-sided 95% simultaneous lower bounds across the 140 estimable differences.

## Scope

The intervals describe temporal uncertainty conditional on the networks, fitted estimators and placements. The two evaluation sets overlap, and their construction differs between countries. The comparisons are retrospective and do not test an interaction between placement and estimator. Intervals containing zero leave the direction unresolved. Neither a minimum deployment size nor performance on an independent network follows from these comparisons.
