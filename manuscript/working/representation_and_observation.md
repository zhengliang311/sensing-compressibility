# What can a compact representation tell us about sensor placement?

## Results

### Repeating a relationship changes the apparent compression, not the number of sites

A sensor measures a physical site, whereas a multilayer graph can represent that site once for each type of relationship. To test whether the number of spectral modes per layer has a physical interpretation, we represented the same hourly fine particulate matter (PM₂.₅) signals from 81 California monitors in two ways. We first used five layers and then repeated the entire sequence, linking adjacent layers along a path in each case. Repetition preserved the mean of the layer operators but changed the coupling path. It introduced no new measurements.

At an interlayer coupling strength of 100, both representations required 69 modes to capture 95% of the training signal energy. Dividing by the number of layers gave 13.8 modes per layer in the first representation and 6.9 in the second. The implied halving has no counterpart in the physical network. Coupling also mattered at a fixed dimension. In the original layer order, the first 69 modes captured 66.12%, 66.19%, 90.73% and 95.35% of the energy at coupling strengths of 0, 0.001, 1 and 100, respectively. In the repeated representation at the two weakest couplings, the cutoff split a spectral block spanning modes 68–70, so the 69-dimensional subspace could not be uniquely resolved at the spectral tolerance used.

We therefore measured bandwidth on the physical sites and asked two separate questions. How much of a later signal lies in the subspace learned from earlier observations? How accurately can that signal be reconstructed from observations at a subset of sites?

### A representation can outperform a spatial reference and still miss its training target

In separate western and nationwide US PM₂.₅ networks, we fitted the basis and selected its dimension to retain at least 95% of training energy, then kept both fixed for the following year. Across the six network–year comparisons, retention ranged from 89.96% to 93.81%. All six fell short of the training target, yet all six exceeded the mean for 99 random subspaces of the same dimension, by 4.63–8.48 percentage points. Against geographic proximity alone, the multilayer representation performed better in five comparisons. In the nationwide network in 2019, geography retained 93.20% of the energy, compared with 92.52% for the multilayer representation.

A stronger comparison asks whether combining relationships improves on a single relationship chosen using training data. At the same dimension, the multilayer representation of the German air monitoring network retained 2.76 percentage points more energy than geography alone, but 0.15 points less than the selected layer based on recurring monthly correlations. On the M25 motorway, the multilayer representation improved on the selected correlation layer by 0.96 points. In a synthetic Texas power network, it improved on the selected mutual information layer by 0.41 points. The advantage over the mean of 99 random subspaces of the same dimension was much larger in both cases (76.54 and 11.07 points).

**[Source data | Energy retention at matched dimensions](source_data/held_energy_matched_dimension.csv).** Fractions refer to each network and evaluation window separately. The random reference averages 99 subspaces. The physical reference uses geographical distance for air quality and traffic, and electrical distance for power. The single-layer comparison covers the three validation cases; original observation coverage is tabulated for the six rolling US comparisons. Blank entries indicate quantities not tabulated for that comparison.

### Retaining as many sites as modes seldom supplied as many observations

We compared the dimension of each spatial representation with the number of instruments that actually reported at each time. In 49 of the 77 deployment sizes across six networks, even complete reporting would have supplied fewer observations than modes. Each network also included a deployment with exactly one site per mode. At this size the distinction between installed and reporting instruments was decisive.

With 63 monitors in the western US network and 272 nationwide, the mean numbers reporting in a given hour of 2022 were 59.22 and 254.91. The two sampling matrices had full column rank when all selected monitors were available, with smallest singular values of 0.378 and 0.236. Yet the western network supplied all 63 observations in only 6 of 8,760 hours. The nationwide network never supplied all 272. A signal confined to the fitted subspace could therefore not, in general, be recovered uniquely from contemporaneous measurements in the remaining hours. The subspaces themselves retained 89.46% and 93.15% of the energy of the processed signals that year.

At one site per mode, Germany's air monitoring network supplied all 103 measurements in 1,807 of 8,760 hours (20.6%). The M25 supplied all 123 measurements in 844 of 2,016 quarter-hours (41.9%). In both networks, whenever at least \(K\) of the selected sites reported, the sampled basis had full numerical column rank. Thus too few simultaneous reports accounted for every instance in which the fitted modes could not be distinguished by direct sampling.

Adding sites had different effects in the two networks. With 129 German monitors, the sampled basis had full column rank in every hour. On the M25, the number of intervals with too few reports fell to 192 at 223 detectors and stayed there at every larger deployment, including 520 detectors. Because the deployments were nested, these were the same 192 intervals.

On the M25, adding detectors also changed which intervals entered the stability comparison. Increasing the deployment from 185 to 223 detectors raised the number of intervals with enough reports from 1,820 to 1,824, yet the smallest singular value observed among those intervals fell from \(6.98\times10^{-3}\) to \(3.59\times10^{-5}\). Adding rows to a fixed basis cannot reduce this singular value at any given time. The new minimum must therefore have occurred in one of the four intervals that first supplied enough reports. With the same 1,824 intervals represented at 520 detectors, the minimum reached \(1.83\times10^{-3}\).

**[Source data | Reporting and numerical rank by deployment size](source_data/deployed_sampling_by_budget.csv).** The table gives exact counts for the 12 German and 16 M25 deployments. The smallest singular value is summarised only for times with at least \(K\) reporting sites. Full rank establishes uniqueness within the fitted subspace, not accuracy under noise or departures from that subspace.

### Network-wide error includes the benefit of direct observation

The same deployments also show why the evaluation sites matter. At 272 monitors, the nationwide US network had a root mean squared error of 2.19 µg m⁻³ across all valid observations and 6.11 µg m⁻³ at the 40 monitors excluded from every deployment. At this size those 40 monitors comprised the entire unretained set. They contributed 12.84% of the valid site–hours and all of the squared error.

On the M25, increasing the deployment from 492 to 520 detectors reduced the sum of squared errors by 8.34%. Over the same 1,326,638 valid observations, network-wide error fell from 21,807 to 20,878 vehicles per 15 min. Yet the number of valid observations requiring reconstruction fell even faster, by 11.20% (from 450,869 to 400,389). Error on this changing set consequently rose from 37,407 to 38,003. At the same 75 evaluation sites, the error fell from 29.57 to 28.29. These sites excluded the detector responsible for [most of the squared error](predicting_reconstruction_curves.md). The increase on the changing set therefore cannot be interpreted as deterioration on a fixed set of sites. Nor did the change from 492 to 520 detectors reduce the number of intervals in which the fitted modes could be distinguished.

**[Source data | Reporting sites and reconstruction at each deployment size](source_data/observed_sites_and_reconstruction.csv).** The three errors use the same reconstruction at a given deployment. Counts refer to valid site–time observations, except for the number of time steps below the required dimension. The table includes lower bounds derived from aggregate missing counts. For Germany and the M25, the reporting and rank table above gives the exact time-resolved counts. The voltage case has no matched estimate of energy retention at the fitted dimension and evaluation window.

### Complete reporting separates uniqueness from stability

In the two synthetic power networks every retained bus reported at every time. With one bus per fitted mode, both sampling matrices had full numerical column rank: 951 buses for loads in Texas and 81 for voltages in Germany. Yet their smallest singular values were \(6.29\times10^{-4}\) and \(4.22\times10^{-7}\), respectively. The corresponding condition numbers were about 1,589 and 2.37 million. Thus even when all retained buses reported, direct inversion could be highly sensitive to small perturbations. These condition numbers describe the sampled basis, not the covariance estimator used for reconstruction.

**[Source data | Sampling in the two synthetic power networks](source_data/power_sampling_by_budget.csv).** Of 27 deployment sizes, 13 used fewer buses than modes. We measured singular values at the two deployments with exactly one bus per mode. For the 12 larger German deployments, the nested sets of buses gave lower bounds sufficient to establish full numerical column rank.

### Reconstruction can improve on either side of the fitted dimension

![Reconstruction error at measured deployment sizes in six networks](../../figures/revision/observed_curves_20261214_r1/observed_curves.png)

**Reconstruction across six networks.** Each point shows the root mean squared error of the sample linear minimum mean square error estimator at a measured deployment size. We retained sites in the order determined from training, excluding the fixed evaluation sites. The horizontal axis uses the total number of physical sites, including the evaluation sites, as the denominator. Dashed lines mark the fraction \(K/N\) at which the number of retained sites equals the fitted spatial dimension. Lines connect measured points. Some neighbouring points overlap; the [source data](source_data/observed_sites_and_reconstruction.csv) give all 77 deployment sizes. Panels a–c have linear vertical axes; d–f have logarithmic vertical axes.

In the synthetic Texas network, error at the 113 fixed evaluation buses fell from 6.28 MW with 23 retained buses to 0.53 MW with 476, still well below the fitted dimension of 951. In SimBench, the fitted basis contained 81 modes. Voltage error at the 195 fixed evaluation buses fell from \(4.67\times10^{-5}\) per unit with 81 retained buses to \(4.55\times10^{-6}\) with 1,359 buses. Thus the observation count required to identify an arbitrary combination of modes is neither a prerequisite for useful error reductions nor a point beyond which additional observations cease to help.

### Representing load and observing load are different problems

The power network illustrates the distinction. The multilayer basis retained 95.22% of the energy of the centred load signal in the later period with 951 modes across 1,125 load buses. Yet with 23 buses observed and the same linear minimum mean square error estimator, ranking buses by physical graph degree gave a network-wide root mean squared error of 5.33 MW, compared with 6.17 MW for the multilayer ranking. At the same 113 buses excluded from both deployments, the corresponding errors were 5.61 and 6.28 MW. The difference therefore persisted when neither deployment directly observed any of the evaluation buses. This comparison concerns one deployment size; the projection comparison used the entire signal.

## Methods

For a centred site signal \(x_t\), we computed the fraction of energy retained by a fixed orthonormal basis \(U_K\) over a later window \(H\) as

\[
R_H(K)=\frac{\sum_{t\in H}\|U_K^\mathsf{T} x_t\|_2^2}
              {\sum_{t\in H}\|x_t\|_2^2}.
\]

The centre, basis and dimension were determined from the fitting period. Within each comparison, all representations used the same sites, time window and full signal energy in the denominator. For the California layer comparison we instead projected the training signal replicated across \(L\) layers, with each copy scaled by \(1/\sqrt L\) to preserve total energy. The fitting period spanned 2018–2021.

The rolling US comparisons used expanding training periods beginning in 2018 and ending one year before evaluation in 2019, 2020 or 2021. We retained sites eligible during fitting, including sites with no observations in the evaluation year. Energy refers to the causally filled, standardised inputs in these comparisons; original observations covered 91.29–93.94% of the site–hours. The geographic regions were nested and the fitting periods overlapped. We report each comparison separately. In the three single-layer comparisons, the layer was selected by mean performance across the internal training splits of each network, then evaluated at the multilayer dimension in the subsequent window. For motorway counts we analysed centred log-transformed flows, \(\log(1+\mathrm{flow})\); for the power network we analysed centred loads in MW. These contrasts describe the observed windows.

For instantaneous recovery of an arbitrary signal \(U_K a\) by direct sampling at sites \(S\), the sampled rows \(U_K[S,:]\) must have column rank \(K\). With fewer than \(K\) sites, different coefficient vectors can produce identical observations. The linear estimator instead uses the covariance of historical signals to minimise average squared error. Its performance at smaller deployments is an empirical question, which we evaluated in the original measurement units.

For each deployment we used the training ranking after excluding the fixed evaluation sites. The rows available for sampling at time \(t\) are those selected sites with a valid measurement at \(t\). We obtained their mean number from \((n-n_U)/T\), where \(n\) is the total number of valid observations, \(n_U\) the number at unretained sites and \(T\) the number of time steps. For the two US networks, hourly availability counts gave the exact number of hours with fewer than \(K\) reporting sites.

For Germany and the M25 we counted the reporting sites in each deployment at every time step. For each distinct set \(S_t\) of at least \(K\) reporting sites, we computed the singular values of \(U_K[S_t,:]\). We classified the matrix as having full numerical column rank if \(\sigma_{\min}>10^{-12}\) and \(\sigma_{\min}/\sigma_{\max}\geq10^{-10}\). We evaluated 1,980 distinct sets in Germany and 571 on the M25. Each set contributed once per occurrence to the counts for each deployment. We used only the availability of the measurements, not their values, to evaluate sampling.

At a fixed time, let \(A\) contain the reporting rows of the smaller deployment and \(B\) the additional reporting rows of the larger one. We took the rows directly from the same basis without rescaling. The larger Gram matrix is \(A^\mathsf{T}A+B^\mathsf{T}B\), whose smallest eigenvalue is at least that of \(A^\mathsf{T}A\). This bounds the squared smallest singular value on the common set of intervals with at least \(K\) reports.

For the power networks, each set of reporting buses was constant over time. We decomposed the sampled basis at \(K\) buses after excluding the fixed evaluation buses. In the German voltage network, the largest singular value of any larger row subset was bounded above by the Frobenius norm of the full basis, 9. Dividing the smallest singular value at 81 buses by this upper bound gave a lower bound of \(4.69\times10^{-8}\) on the reciprocal condition number at every larger tested deployment.

At retained sites we used valid readings directly. Consequently the network-wide mean squared error equals \(n_U/n\) times the mean squared error at unretained sites. For the fixed evaluation set, we instead divided the sum of squared errors at those sites by their own valid observation count. This set was the tail of the training ranking in the US air networks and a fixed random subset elsewhere. Its membership remained constant as the deployment grew.
