# SimBench power paper-ready notes

## Recommended use

Use SimBench as the European/German power benchmark branch and physical-structure positive control. It is simulated benchmark-grid voltage data from pandapower AC power flow, not real deployed PMU data.

For main-text or supplementary reporting, use original-space pooled R2, median node R2, negative-node fraction, MAE and RMSE. Signal-space and original-space values coincide for SimBench voltage p.u.

## Main numerical statement for Stage1 graph method

| scale_label | scope | N | T | pooled R2 | median node R2 | frac nodes R2<0 | MAE p.u. | RMSE p.u. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| L0 | HVMV mixed all | 1942 | 35136 | 0.999 | 0.999 | 0.004 | 1.80e-04 | 2.75e-04 |
| L1 | MVLV rural all | 5479 | 35136 | 0.961 | 0.968 | 4.56e-04 | 6.19e-04 | 8.96e-04 |
| L2 | MVLV urban all | 10458 | 35136 | 1.000 | 1.000 | 0.000 | 2.90e-05 | 4.60e-05 |

## Figure plan

- Main/supplement panel A: `figures/simbench_power_original_pooled_r2.png`.
- Main/supplement panel B: `figures/simbench_power_original_rmse.png`.
- Supplementary tail panel: `figures/simbench_power_original_negative_fraction.png`.
- Supplementary R2 profile: `figures/simbench_power_stage1_graph_r2_profile.png`.
- Supplementary node-distribution audit: `figures/simbench_power_original_r2_cdf_panel.png` plus `audit_plots/*.png`.
