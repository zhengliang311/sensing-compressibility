| scale_label | scope | method | r2_signal_mean_per_node_mean | r2_signal_median_node_mean | r2_signal_pooled_mean | r2_original_mean_per_node_mean | r2_original_median_node_mean | r2_original_pooled_mean | mae_original_mean | rmse_original_mean |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| L0 | M25 | Linear/BLUE | -17.407 | 0.971 | 0.858 | -101.725 | 0.979 | -32.941 | 61.365 | 2401.56 |
| L0 | M25 | Transformer true-none | -45.098 | 0.810 | 0.632 | 0.768 | 0.853 | 0.813 | 103.694 | 178.113 |
| L0 | M25 | Transformer spectral-only | -42.866 | 0.802 | 0.625 | 0.773 | 0.861 | 0.816 | 102.070 | 176.834 |
| L0 | M25 | Transformer + Stage1 graph | -23.110 | 0.972 | 0.906 | 0.897 | 0.979 | 0.939 | 47.211 | 102.165 |
| L1 | M25+M1+M6+M4+M62 | Linear/BLUE | -3.613 | 0.968 | 0.712 | -0.275 | 0.961 | 0.621 | 69.842 | 213.413 |
| L1 | M25+M1+M6+M4+M62 | Transformer true-none | -7.406 | 0.834 | 0.629 | 0.384 | 0.791 | 0.744 | 110.387 | 174.997 |
| L1 | M25+M1+M6+M4+M62 | Transformer spectral-only | -8.555 | 0.873 | 0.659 | 0.368 | 0.838 | 0.784 | 97.905 | 161.144 |
| L1 | M25+M1+M6+M4+M62 | Transformer + Stage1 graph | -2.747 | 0.982 | 0.871 | 0.861 | 0.981 | 0.918 | 42.115 | 99.016 |
| L2 | All active WebTRIS sites | Linear/BLUE | -239.902 | 0.903 | 0.598 | -9.172 | 0.814 | -3.399 | 105.045 | 621.544 |
| L2 | All active WebTRIS sites | Transformer true-none | -115.351 | 0.852 | 0.692 | 0.525 | 0.795 | 0.759 | 85.635 | 144.930 |
| L2 | All active WebTRIS sites | Transformer spectral-only | -127.070 | 0.878 | 0.714 | 0.535 | 0.833 | 0.789 | 78.205 | 136.133 |
| L2 | All active WebTRIS sites | Transformer + Stage1 graph | -118.606 | 0.971 | 0.870 | 0.853 | 0.975 | 0.918 | 35.176 | 84.712 |
