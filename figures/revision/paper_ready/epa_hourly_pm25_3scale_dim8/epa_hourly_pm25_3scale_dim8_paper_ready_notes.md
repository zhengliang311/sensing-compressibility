# EPA hourly PM2.5 paper-ready notes

## Main-text use

EPA hourly PM2.5 gives the US air-quality branch three nested spatial scales with multi-year hourly data and the same metric definitions used for the other sensor systems.

For the main text, use original-space pooled R2, original-space median node R2, original-space negative-node fraction, MAE, and RMSE. Because EPA uses `identity_signal`, signal-space and original-space values are identical after reversing train-only standardization.

## Main numerical statement for Stage1 graph method

| scale_label | scope | N | T | pooled R2 | median node R2 | frac nodes R2<0 | MAE PM2.5 units | RMSE PM2.5 units |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| L0 | California | 67 | 61368 | 0.402 | 0.393 | 0.019 | 3.640 | 6.125 |
| L1 | Western US | 152 | 61368 | 0.386 | 0.447 | 0.014 | 3.459 | 7.482 |
| L2 | United States | 460 | 61368 | 0.492 | 0.514 | 0.010 | 3.026 | 6.206 |

## Figure set

- Main or supplement panel A: `figures/epa_hourly_pm25_original_pooled_r2.png`.
- Main or supplement panel B: `figures/epa_hourly_pm25_original_mae.png`.
- Supplementary tail panel: `figures/epa_hourly_pm25_original_negative_fraction.png`.
- Supplementary R2 profile: `figures/epa_hourly_pm25_stage1_graph_r2_profile.png`.
- Supplementary node-distribution: `figures/epa_hourly_pm25_original_r2_cdf_panel.png` plus `audit_plots/*.png`.
