# Which buses are informative about the rest of the network?

## Results

### A change in placement can benefit buses that neither design measures

Placing sensors at sites that are difficult to predict can reduce network-wide reconstruction error simply by measuring those sites directly. A different benefit arises if the retained measurements improve estimates elsewhere. We distinguished these contributions in two ways: we compared errors on a fixed set of buses excluded from all placements, and, for voltage, we decomposed the network-wide error difference by which buses the two placements observed.

In the SimBench network, ranking buses by their multilayer relationships gave lower voltage reconstruction error than ranking by physical degree at 15 of 16 sensor counts, both network-wide and at the 195 reserved buses. The exception was informative. Going from 583 to 971 measurements improved both designs, but the degree-based design improved more. Network-wide root mean squared error (RMSE) fell from 16.18 to 13.33 for the multilayer design and from 19.55 to 6.27 for the degree-based design (all in \(10^{-6}\) per unit). At 1,359 measurements the multilayer design again had lower RMSE (3.17 versus 4.82).

With 971 sensors, the two designs shared 579 measured buses and each measured another 392. Of the difference in network-wide mean squared error (MSE), **68.26% arose at the 579 buses that neither design measured**. The degree-based design thus gained most of its advantage on a common set of reconstruction targets. Counting buses alone would have suggested the opposite conclusion: the multilayer design had lower error at 697 buses, the degree-based design at 654, and the two tied at 591. Removing any one bus from both scores left the direction of the network-wide difference unchanged.

### The preferred placement depended on the network and the evaluation set

In the synthetic Texas network, degree-based placement yielded lower load reconstruction error than multilayer placement at all five sensor counts with paired results (23, 563, 713, 788 and 951). This held both across the network and at the 113 reserved buses. At 23 measurements the respective RMSEs were 5.332 and 6.175 MW across the network and 5.610 and 6.282 MW at the reserved buses.

The best of the four designs also depended on where errors were measured. At 563 measurements the physical-graph QR design had the lowest network-wide RMSE (0.280 MW), whereas degree-based placement had the lowest RMSE at the reserved buses (0.461 MW). At 788 and 951 measurements, electrical coverage gave the lowest RMSE in both sets.

## Methods

We varied measurement locations while keeping the number of sensors, training data, fitted sample linear minimum mean-square error estimator and evaluation times fixed within each comparison. We scored 3,514 quarter-hourly observations at each of 1,942 buses for voltage, and 2,208 hourly observations at each of 1,125 load buses for power. The reserved buses had training histories but never supplied contemporaneous measurements. For each deployment size, we subtracted the multilayer MSE from the comparator MSE. Positive differences favour multilayer placement. The [voltage comparisons](source_data/simbench_voltage_placement.csv) and [load comparisons](source_data/tamu_load_placement.csv) retain the original units and denominators.

For voltage, let \(e_{j,t}^{D}\) and \(e_{j,t}^{M}\) denote reconstruction errors at bus \(j\) and time \(t\) under degree-based and multilayer placement. For a set of buses \(G\), its contribution to the network-wide difference was

\[
C(G)=\frac{\sum_{j\in G}\sum_t\big[(e_{j,t}^{D})^2-(e_{j,t}^{M})^2\big]}{1{,}942\times3{,}514}.
\]

We used [five disjoint groups](source_data/simbench_voltage_contributions.csv): buses measured by both designs, by the multilayer design alone, by the degree-based design alone, and buses measured by neither, subdivided into eligible and reserved buses. The first contribution is zero. Summing the two exclusive groups gives the net difference at buses that changed measurement status; summing the last two gives the difference at shared unmeasured targets. The fixed denominator makes the five contributions additive. For the omission analyses we held the predictions fixed, excluded the same observations on both sides and adjusted the denominator. We omitted one bus at a time for voltage and each of 13 consecutive seven-day periods and the final day in turn for load.

## Scope

The two synthetic systems differ in both network and signal, so the contrast cannot isolate the effect of signal type. The load comparison covers five of eleven feasible sensor counts; the six intermediate counts without paired results are 56, 113, 169, 225, 338 and 476. These are retrospective comparisons over overlapping evaluation sets and nested deployments. The omission analyses assess sensitivity, not independent replication.
