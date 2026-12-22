# Reconstruction accuracy and sensitivity to station outages

## Results

### Lower error under outages can coincide with a larger loss of accuracy

Would retaining more monitors reduce both reconstruction error during outages and the penalty for losing observations? We examined hourly fine particulate matter (PM₂.₅) concentrations in two US monitoring networks. For each deployment, we measured the largest root mean squared error (RMSE) across the evaluation sets and availability conditions. Separately, we measured the largest increase in RMSE from normal availability to an outage, keeping the deployment, reconstruction method and evaluation set fixed within each comparison.

The two measures gave different answers. In both networks and for both reconstruction methods, the largest deployment had the lowest maximum RMSE but the largest maximum increase in RMSE among the 11 deployments tested. In the western US network, increasing the number of retained sites from 23 to 63 reduced the maximum RMSE of the sample linear minimum mean-square error (LMMSE) estimator from 9.383 to 8.026 µg m⁻³. Yet the largest outage penalty rose from 0.329 to 2.172 µg m⁻³. The improvement in absolute accuracy was not monotonic: at 53 sites the maximum RMSE was 9.831 µg m⁻³.

![Absolute errors and paired outage penalties for two US monitoring networks.](../../figures/revision/sensing_mechanism_20261213_r1/epa_service_limits.png)

**Hourly PM₂.₅ reconstruction with persistent station outages.** Maximum RMSE (**a**, **c**) and maximum paired increase in RMSE (**b**, **d**) in the western US (**a**, **b**) and US-wide (**c**, **d**) networks. Solid and dashed lines connect point estimates and one-sided 95% simultaneous upper bounds, respectively. Maxima were taken separately for estimates and bounds. A random outage condition represents mean squared error averaged over 99 fixed scenarios before taking the square root. Targeted outages removed high-leverage stations first.

The two criteria also distinguished the reconstruction methods. With 63 western sites, the largest simultaneous upper bound on RMSE was lower for sample LMMSE than for Tikhonov regularization (12.492 versus 13.194 µg m⁻³), whereas the bound on the largest penalty was higher (3.088 versus 2.607 µg m⁻³). These bounds describe the combinations of tolerances supported for each method, not a test of differences between methods.

### Different error tolerances can select the same site count

We asked how many different site counts could be the smallest supported deployment as the permitted RMSE and outage penalty varied. We required both limits to hold at the chosen count and at every larger count tested. The largest deployment set the upper bound on the outage penalty for all four curves. A tighter penalty limit excluded every starting point; once this limit was met, the RMSE limit determined the starting point.

For sample LMMSE, only two of the 11 counts in each network could be the smallest supported deployment. In the western network the highest RMSE upper bound occurred at 53 sites (16.260 µg m⁻³). This deployment was included in every sequence starting at or below 53 sites. A tolerance that excluded 53 sites but admitted 63 sites therefore supported only 63 as a starting point. A tolerance that admitted 53 sites also admitted the entire grid, starting at 2. The corresponding counts in the US-wide network were 218, 272 and 6. In contrast, Tikhonov regularization yielded eight distinct starting points in the western network and eleven in the US-wide network. This difference reflects the shapes of the uncertainty bounds, not the number of accurate deployments at any one tolerance.

Requiring tolerance to outages could therefore change the starting count abruptly. For sample LMMSE in the western network, the RMSE bound covering **all** tested sizes rose from 15.734 µg m⁻³ under normal availability to 16.260 µg m⁻³ with outages. For a limit between these values, and a permitted penalty at least as large as its simultaneous bound, the starting count moved from 2 to 63. Under tighter limits that still admitted the largest deployment in both settings, both counts were already 63. Under looser limits, both were 2. The 61-site difference arose because the rule included every larger deployment tested, not because each of those additional sites was individually indispensable.

### The ranking by average and maximum error depended on the outage fraction

For the 63-site western deployment, the nominal 30% outage removed 19 monitors. Averaged over the 99 random scenarios on the squared-error scale, sample LMMSE had lower RMSE than Tikhonov regularization both across the network (5.168 versus 5.236 µg m⁻³) and at the 13 sites reserved for evaluation (8.026 versus 8.161 µg m⁻³). In each evaluation set, the same outage produced the largest error for both methods, and their order reversed. The corresponding RMSEs were 6.282 versus 6.179 µg m⁻³ across the network and 9.733 versus 9.024 µg m⁻³ at the reserved sites. The outage that maximized error across the network differed from the one that maximized error at the reserved sites.

At the same nominal 30% outage rate, the US-wide network showed no such reversal at 272 sites. With 82 sites unavailable, Tikhonov regularization gave lower aggregate RMSE than sample LMMSE across the network (3.714 versus 3.735 µg m⁻³) and at the 40 reserved sites (6.352 versus 6.525 µg m⁻³). Its maximum RMSE was also lower in both sets (4.213 versus 4.223 and 6.737 versus 7.224 µg m⁻³, respectively). The two estimators reached their maxima in the same outage across the network but in different outages at the reserved sites. The latter comparison is between two scenario maxima, not between estimates for a single outage.

The ranking could change even within this same deployment. When 28 rather than 82 sites were unavailable (nominally 10%), Tikhonov regularization still had lower aggregate RMSE across the network (2.777 versus 2.791 µg m⁻³), but its error was higher in the outage that was most damaging to both estimators (3.405 versus 3.389 µg m⁻³).

### A smaller penalty does not establish a better placement

We next held the number of monitors and the sample LMMSE estimator fixed and changed the sites retained. At 23 sites in the western network, the placement informed by the multilayer graph incurred a smaller increase in mean squared error (MSE) than its comparator in 30 of 48 comparisons. Its MSE during the outage was higher in all 48. In those 30 comparisons the outage narrowed an existing disadvantage without reversing the ranking. At 94 sites in the US-wide network, the multilayer placement had lower outage MSE in 8 of 32 comparisons and a smaller MSE increase in 20. These descriptive counts concern the first random priority order and the targeted order, not the entire random ensemble.

## Methods

### Observation networks and reconstruction targets

We reconstructed concurrent hourly PM₂.₅ concentrations in 2022 from a subset of monitors in the US Environmental Protection Agency Air Quality System (parameter 88101). We defined sites by state, county and site code. Within each training period, we screened monitor streams for at least 50% coverage and no gap longer than 720 hours. We selected the stream with the most finite measurements at exact GMT hours, excluding sites with a tie for first place. We kept the selected stream fixed through evaluation, retained finite negative and zero measurements and distinguished missing observations from zero.

We used data from 2018–2021 to rank sites and fit the reconstruction models. The western network comprised 76 sites in Arizona, California, Nevada, Oregon and Washington, drawn from the 312-site US-wide network. We reserved the last 13 and 40 sites in the respective rankings for evaluation. These sites had training histories but could never be retained. We scored each reconstruction across all sites and separately at these fixed sites. The two evaluation sets contained 628,980 and 110,248 valid site-hours in the western network and 2,561,885 and 328,882 in the US-wide network, respectively.

For the multilayer ranking we retained the first \(b\) eligible sites. The western network budgets were 2, 4, 8, 11, 15, 23, 32, 38, 47, 53 and 63 sites; the US-wide budgets were 6, 16, 31, 47, 62, 94, 136, 156, 204, 218 and 272. We compared sample LMMSE and graph Laplacian regularization (Tikhonov). We used the same training-derived shrinkage covariance across budgets and retained the Tikhonov parameter calibrated for each original budget during outages.

### Persistent loss of observations

For each nominal fraction \(p\in\{0.05,0.10,0.20,0.30\}\), we removed the inputs of \(\lceil pb\rceil\) retained sites for all 8,760 hours. We generated 99 random permutations of eligible sites, sharing each ordering across budgets and methods within a network. We also ranked sites by decreasing training leverage, the sum of squared entries in the corresponding row of the low-frequency training basis (63 modes in the western network and 272 in the US-wide network), breaking ties by site identifier. We restricted each ordering to the retained sites before removing its first \(\lceil pb\rceil\) members. Thus, at a budget of two sites all four fractions removed one site. The failed sites remained evaluation targets whenever a valid measurement existed.

For each evaluation set, let \(D\) denote the sum of squared reconstruction errors divided by the number of valid site-hours. Only retained sites that remained available at the hour in question contributed their observed values directly. All other valid targets required predictions. For random failures, we averaged \(D\) equally over the 99 scenarios, retaining their multiplicities when different orderings removed the same sites. We took the square root after averaging. For each of the eight outage conditions (four fractions and two failure mechanisms), the outage penalty was the resulting RMSE minus normal RMSE for the same budget, decoder and evaluation set.

### Paired temporal uncertainty

We drew 9,999 common resamples of calendar days. Within each quarter we sampled circular blocks of consecutive days, using lengths of 28, 21, 21 and 35 days, respectively, and truncated the last block to preserve the length of that quarter. We applied the same day counts to all comparisons and recomputed the ratio of total squared error to total valid site-hours, the square roots and the paired differences in each resample.

The family of one-sided 95% upper bounds comprised 792 RMSE values (two networks, 11 budgets, two decoders, two evaluation sets and nine conditions) and 704 paired outage penalties. For estimate \(\hat\theta_j\), bootstrap replicate \(\theta^*_{rj}\) and sample standard deviation \(s_j\) across replicates, we used
\[
 U_j=\hat\theta_j+c\,s_j,\qquad
 c=\operatorname{ord}_{9500}\left\{\max_j
 \frac{\hat\theta_j-\theta^*_{rj}}{s_j}:r=1,\ldots,9999\right\},
\]
where \(\operatorname{ord}_{9500}\) denotes the 9,500th smallest value. For each budget we took the largest upper bound across evaluation sets and conditions separately for RMSE and for its paired increase. For a requirement that must continue to hold at all larger tested budgets, the relevant limit is the maximum of these bounds over the current and all larger tested budgets.

For each estimator and network, we grouped successive site counts with identical upper bounds over the remaining deployments. The first site count in each group is the smallest supported count for an interval of error tolerances. The [tolerance intervals](source_data/epa_error_tolerance_intervals.csv) include their lower endpoint and exclude their upper endpoint; a blank upper endpoint denotes an unbounded interval. We used the unrounded values. We also tabulated the range of scenario-specific RMSEs at each site count and failure fraction in the [western](source_data/epa_western_random_outages.csv) and [US-wide](source_data/epa_national_random_outages.csv) networks. These extrema describe the fixed sample of outages and are separate from the simultaneous bounds on the aggregate errors.

To isolate the consequence of including outages, we applied the same RMSE limit to the normal-availability bounds from the same simultaneous family. We subtracted the smallest supported starting count under normal availability from that under the joint requirements. The [paired counts](source_data/epa_normal_and_outage_site_counts.csv) are tabulated only where both exist and for permitted penalties at or above the stated minimum. They refer to the same ranking and estimator, not to switching between estimators or installing standby equipment.

### Comparisons at fixed site counts

At 23 western and 94 US-wide sites we compared the multilayer ranking with rankings based on physical degree and spatial coverage. We also compared a QR-based physical graph ranking in the western network, where it was available. We evaluated both sets of targets at each failure fraction, using the first random ordering and the leverage ordering. Each placement experienced the same ordering restricted to its own sites, so the identities of the failed sites could differ.

For the multilayer placement \(M\) and a comparator \(C\) under outage \(F\), we defined \(P_F=D_{C,F}-D_{M,F}\). We compared the increase in MSE using \(R_F=P_F-P_0\), where \(0\) denotes normal availability. A positive \(P_F\) indicates smaller error during the outage; a positive \(R_F\) indicates a smaller increase from normal conditions.

### Scope of inference

The comparisons describe concurrent reconstruction in two related networks during one validation year. The bounds quantify temporal uncertainty conditional on the selected sites and failure scenarios. Persistent outages are stress tests; the random average is neither the worst loss nor an estimate of the probability of service failure. At a fixed nominal fraction, increasing the budget can also increase the absolute number of monitors lost. The curves specify the error limits supported by these data rather than a prescribed number of monitors to remove.
