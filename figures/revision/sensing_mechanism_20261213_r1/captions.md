# Predicting reconstruction error and evaluating outage losses

## The value of structural information depends on which sites are evaluated

![Differences in curve prediction error between each reference and model S, by held-out family and evaluation set.](held_family_curves.png)

**a–d,** Each point compares predictions of an entire reconstruction-error curve. Positive differences favour the bandwidth-augmented model S. In all three operational families, the model using only retention fraction and log network size predicted the all-site curve more accurately, whereas S predicted the curve for fixed non-retained sites more accurately (**a**). Against the richer non-graph model B, the improvement at fixed sites was confined to WebTRIS (**b**). Results for the two synthetic power grids are shown separately (**c,d**). Axis ranges differ; labels give the signed differences.

Each fold held out one family and used the other four for training. This retrospective sensitivity analysis includes synthetic grids in training. We held out the two US air-quality networks together and averaged their scores equally. Fixed evaluation sites were excluded from retention throughout; they were the last sites in the training ranking for EPA and fixed random samples for the other families. All comparisons used the same multilayer site ordering and sample linear minimum mean-square error (LMMSE) reconstruction. B adds domain, training missingness and relative covariance effective rank to retention fraction and log network size. S adds the training bandwidth fraction and its interaction with retention fraction.

We normalized root mean-square error (RMSE) by the pooled root-mean-square deviation from site-specific training means. We integrated absolute prediction errors over the realized retention fractions at eight shared nominal levels (2, 5, 10, 15, 20, 30, 50 and 70%) using trapezoidal weights and divided by the covered span. Predictions were not constrained to decrease. The plotted quantity is the reference score minus the S score, not a difference in reconstruction accuracy between placement policies.

[Vector figure](held_family_curves.svg) · [Source data](held_family_curves.csv)

## Lower reconstruction error can coexist with a larger outage penalty

![Maximum hourly PM₂.₅ reconstruction error and maximum paired outage-related increase by retained-site count for two US networks.](epa_service_limits.png)

**a–d,** Hourly PM₂.₅ reconstruction on the western US network (**a,b**; 76 sites) and the US-wide network (**c,d**; 312 sites) in 2022. The largest tested deployment had the lowest maximum RMSE (**a,c**) but the largest maximum paired increase in RMSE under outages (**b,d**) for both decoders. Solid curves show point estimates and dashed curves show one-sided 95% simultaneous upper bounds. Each maximum was taken separately; the condition attaining the upper bound need not be the one attaining the largest point estimate. Lines connect tested deployments only.

Sites were retained in a fixed order derived from 2018–2021 observations; 13 and 40 sites, respectively, were reserved for evaluation. We scored valid observations across all sites and separately at these reserved sites. For each deployment we compared normal availability with year-long outages affecting 5, 10, 20 or 30% of retained sites, rounding the number of failures upwards. At each fraction, we averaged mean squared error equally across 99 fixed random scenarios before taking the square root, and separately evaluated outages targeting sites of highest training leverage. Thus the random condition represents an average, not the most severe random draw.

The left panels maximize over both evaluation sets and all nine conditions. The right panels first subtract normal RMSE for the same deployment, decoder and evaluation set, then maximize over both evaluation sets and eight outage conditions. We used 9,999 common calendar-block resamples for simultaneous upper bounds on 792 RMSE values and 704 paired changes. The bounds describe temporal uncertainty conditional on the networks and scenarios; they do not estimate outage probabilities.

[Vector figure](epa_service_limits.svg) · [Source data](epa_service_limits.csv)
