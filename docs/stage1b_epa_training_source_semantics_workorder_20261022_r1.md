# EPA training-source semantics diagnostic

Question: do the original 2018–2021 hourly files support a well-defined training-only station/stream construction, before any new training array is produced?

The actual header observation in `logs/stage1b_epa_training_zip_headers_20261022_r1.report.json` establishes eight existing ZIP files, their byte lengths and exact first CSV members. It does not establish observation coverage, units, POC semantics or a training cohort. The 88101/2021 header uses underscores; the other seven use spaces. Both are normalized by the existing producer's column-name rule.

## Fixed computation

Use eight natural shards: parameter 88101 or 88502 × file year 2018, 2019, 2020 or 2021. Each task reads its exact observed ZIP member in 100,000-row chunks on a Scheduleurm CPU node, using the existing `scomp-py310` environment. No download, installation, new digest, cache/graph construction or change to an existing input is included.

Each shard reports literal parameter, POC and unit frequencies; source-row and physical-site/stream counts; valid/invalid GMT timestamp counts; actual calendar-year coverage; and measurement categories. A stream is identified by the source state/county/site codes, parameter, POC and unit together. POCs, parameters and units are not merged or converted. No coordinate is selected or averaged.

Measurement categories are descriptive, not a new quality-selection rule: empty text; nonempty text converted to NaN by `pandas.to_numeric(errors="coerce")`; numeric nonfinite values; and finite values. Negative and zero finite values are counted separately without excluding them. Classification is performed only for timestamps in the frozen training interval `[2018-01-01, 2022-01-01)`. Files from 2022–2024 are never opened, and values attached to any out-of-training GMT timestamps in the training ZIPs are not classified or summarized.

GMT parsing is row-wise (`format="mixed"`, no chunk-dependent inferred format). Hour-aligned training timestamps receive integer annual-hour positions. Per-stream annual coverage is the set union of these positions, separately for all rows and finite-valued rows. Duplicate-hour counts are row counts minus distinct-hour counts; they are not averaged observations. Annual denominators are 8,760 hours, or 8,784 in leap year 2020. No interpolation, station threshold, fixed 338/1,283-site cohort, across-stream mean, train/validation/future reconstruction, eigenproblem or model training is performed. Integer counters and set unions make the result independent of chunk boundaries.

## Outputs and next decision

The only local return is each original `complete.json` (at most 16 KiB), with exact task/token/source identity and scalar/literal-frequency summaries. Detailed station/stream counts and annual coverage remain in server-side `stream_metadata.json`; no observation values, hourly bitsets or training arrays are written. Original ZIPs remain untouched.

These facts can determine whether parameter/unit consistency and GMT coverage support a later source contract. A later contract must explicitly decide eligible parameter/POC streams, co-located-stream treatment and sample-validity/availability rules before training arrays or cohorts are built. This diagnostic makes none of those choices and cannot certify the old full-window arrays. In particular, it does not reproduce the old producer's chunk-mean-of-means aggregation.

Preparation is not dispatch or acceptance. Root must review the worker and first new in-memory contracts, perform current file visibility/resource admission, and use the concrete one-shot Scheduleurm entry before any server task is released. A complete numerical diagnostic is not Stage 1B training acceptance.
