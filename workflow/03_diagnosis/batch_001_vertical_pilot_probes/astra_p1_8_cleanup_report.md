**Fix Cycle 2 — PASS.** All three requested fixes are complete, with changes confined to the whitelist.

| Verification | Result |
|---|---:|
| Pytest | 41/41 passed |
| Pilot exit code | 0 |
| Wall time | 197.06s (<240s) |
| Verified rows | 6,088/6,088 |
| CSV–JSON matching fields | 116,136/116,136 |
| Finite numerical values | 82,657/82,657 |
| Exact zero-outage degradation | 594/594 |
| Markdown tables | 6/6 |
| HTML links | 7/7 |

**P1-8 confirmed closed.** The new regression test failed before the fix and passes afterward. All 13 inner-fit and 10 full-training unobserved M25 site-blocks now produce zero correlations.

The corrected results reproduce the re-audit predictions.

| M25 metric | Previous | Corrected |
|---|---:|---:|
| Adaptive bandwidth | 34 | 33 |
| Adaptive retention | 0.939060 | 0.938290 |
| Equal retention | 0.928652 | 0.928123 |
| D3 wins against D1 | 6/11 | 5/11 |

Adaptive retention still wins on all four panels. Overall D3 wins decrease to 7/29, and 14/33 matched outage comparisons change Pareto membership.

Both P2 items are resolved. `before_cycle_1.zip` remains untouched.

[Updated summary](workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/pilot_summary.md) · [Full results](workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/pilot_results.json) · [HTML report](workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/pilot_report.html)

