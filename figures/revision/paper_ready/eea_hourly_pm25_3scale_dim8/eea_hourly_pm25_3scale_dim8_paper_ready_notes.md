# EEA hourly PM2.5 paper-ready notes

## Recommended main-text use

Use EEA hourly PM2.5 as the European air-quality candidate branch. It gives three nested spatial scales with multi-year hourly data and follows the same checkpoint-contract audit as WebTRIS.

For the main text, use original-space pooled R2, original-space median node R2, original-space negative-node fraction, MAE, and RMSE. Because EEA uses `identity_signal`, signal-space and original-space values are identical after reversing train-only standardization.

## Main numerical statement for Stage1 graph method

| scale_label | scope | N | T | pooled R2 | median node R2 | frac nodes R2<0 | MAE PM2.5 units | RMSE PM2.5 units |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| L0 | Germany | 167 | 61368 | 0.730 | 0.766 | 0.000 | 2.126 | 3.750 |
| L1 | Germany+France+Benelux | 359 | 61368 | 0.694 | 0.726 | 0.000 | 2.338 | 3.998 |
| L2 | Europe-wide | 669 | 61368 | 0.300 | 0.662 | 0.016 | 3.273 | 10.519 |

## Figure plan

- Main or supplement panel A: `figures/eea_hourly_pm25_original_pooled_r2.png`.
- Main or supplement panel B: `figures/eea_hourly_pm25_original_mae.png`.
- Supplementary tail panel: `figures/eea_hourly_pm25_original_negative_fraction.png`.
- Supplementary R2 profile: `figures/eea_hourly_pm25_stage1_graph_r2_profile.png`.
- Supplementary node-distribution audit: `figures/eea_hourly_pm25_original_r2_cdf_panel.png` plus `audit_plots/*.png`.
