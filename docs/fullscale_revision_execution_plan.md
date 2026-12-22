# Fullscale Revision Execution Plan

This revision freezes the main experiments around three infrastructure classes, each with three spatial/data scales.

## Main scale ladder

- Power: TAMU load N1125 full-year, TAMU voltage N2000 full-year, TAMU voltage N10000 full-year.
- Traffic: PeMS D4 US-101 L0 four-week, PeMS D4 all-mainline L1 four-week, PeMS D4-D7 all-mainline L2 four-week.
- Air quality: EPA CA 2024, EPA US 2024, EPA US 2018-2024 multiyear filtered AQS daily networks.

## Immediate execution order

1. Finish PeMS L0/L1 four-week caches on server 22916 and pull them into `data/path_b_cache_fullscale/`.
2. Refresh Stage 1 compressibility for all registry rows from `configs/fullscale_systems_registry.csv`.
3. Refresh Stage 2 temporal-split reconstruction, using train/test splits instead of same-window validation.
4. Refresh mechanism diagnostics: covariance effective rank, theory-vs-empirical sensor count, robustness, and transfer.
5. Regenerate main figures and supplementary tables from the refreshed CSV outputs only.

## Guardrails

- Do not mix old `T=2016` PeMS/TAMU caches into the revised main results.
- EPA is a daily filtered AQS network, not an unfiltered raw all-monitor network; manuscript text must report the actual completeness thresholds.
- Large-cache scripts must use checkpointed layer outputs; MI and Granger should additionally use row/target checkpoints for long jobs.
