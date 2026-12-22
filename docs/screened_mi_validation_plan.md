# Screened MI validation experiment

Date: 2026-05-22

Purpose: validate the physics-guided screened MI approximation used for PeMS four-week caches by comparing it against full pairwise KSG MI on PeMS L0 and L1.

## Rationale

The full pairwise MI layer is computationally expensive at large N. The screened MI layer keeps the same KSG MI estimator but restricts MI evaluation to a domain-informed candidate set before final top-k sparsification. This validation quantifies whether the screened candidate set preserves the full-MI top-k neighbors.

## Script

` scripts/revision/validate_screened_mi_equivalence.py `

The script supports checkpointed row-wise validation and portable cache directories.

## Metrics

For sampled/full target rows, the script records:

- candidate_count and candidate_fraction
- full_topk_candidate_recall: fraction of full-MI top-k neighbors contained in screened candidates
- screened_topk_overlap: fraction of full-MI top-k recovered by screened-MI top-k
- screened_topk_jaccard
- shared_topk_count
- mean_abs_rank_diff_shared

For L0 when all target rows are evaluated, the script also assembles the full top-k MI graph and compares it with the cached screened MI graph by edge recall, precision, and Jaccard.

## Planned PeMS validation

- PeMS L0 four-week, D4 US-101, N=673, T=8064: run all 673 target rows; this gives both row-level and graph-level comparison.
- PeMS L1 four-week, D4 all mainline, N=2291, T=8064: run 200 sampled target rows; this gives row-level approximation evidence without full N^2 cost.

## Deployment status on traffic CPU2

Server: `ssh -p 23565 erzhu419@tf290q6n.zjz-service.cn`

Remote root:
`C:\Users\erzhu419\sensing-compressibility-screened-mi`

Uploaded files:

- `scripts\revision\validate_screened_mi_equivalence.py`
- portable cache `data\path_b_cache_fullscale\portable_screened_mi_validation\pems_l0`
- portable cache `data\path_b_cache_fullscale\portable_screened_mi_validation\pems_l1`

Remote tests completed:

- `py_compile` passed.
- L0 one-target portable-cache test passed.
- L0+L1 one-target foreground test passed.

Observed tiny-test results, for sanity only:

- L0 one target: full top-8 candidate recall = 1.0; screened top-8 overlap = 1.0.
- L1 one target: full top-8 candidate recall = 0.75; screened top-8 overlap = 0.75. This confirms the validation is informative and should be reported quantitatively rather than assuming exact equivalence.

## Operational caveat

CPU2 is a Windows SSH host. Normal Linux-style background execution is not reliable here: child processes launched through SSH are reclaimed after the SSH session exits. Windows Task Scheduler launch with `/RU erzhu419 /RP ...` was rejected because the account lacks the "log on as a batch job" privilege. Therefore the large validation should be run either:

1. in a kept-open foreground SSH session, with checkpoints allowing chunked restarts; or
2. after enabling batch-logon permission for `erzhu419`; or
3. on a Linux server where `nohup`/`tmux` style background execution is reliable.


## GPU1 deployment update

Because CPU2 is a Windows SSH host and could not keep long background jobs alive, the validation experiment was redeployed to traffic GPU1.

Server: `ssh -p 22916 erzhu419@tf290q6n.zjz-service.cn`

Remote root:
`/home/erzhu419/sensing-compressibility-pems`

Python:
`/home/erzhu419/anaconda3/envs/LSTM-RL/bin/python`

Portable caches uploaded to:

- `/home/erzhu419/sensing-compressibility-pems/data/path_b_cache_fullscale/portable_screened_mi_validation/pems_l0`
- `/home/erzhu419/sensing-compressibility-pems/data/path_b_cache_fullscale/portable_screened_mi_validation/pems_l1`

Remote test completed on GPU1:

- L0 one-target portable-cache test passed.
- Example sanity result: full top-8 candidate recall = 1.0; screened top-8 overlap = 1.0.

Formal jobs started on GPU1 at `20260522_222230`:

- L0 full validation: PID `2963`
  - output: `logs/screened_mi_l0_full_20260522_222230.out.log`
  - stderr/progress: `logs/screened_mi_l0_full_20260522_222230.err.log`
  - output dir: `figures/revision/screened_mi_validation_pems_l0_full`
  - settings: all 673 target rows, `n_jobs=8`, `batch_size=4`
- L1 sampled validation: PID `2964`
  - output: `logs/screened_mi_l1_sample200_20260522_222230.out.log`
  - stderr/progress: `logs/screened_mi_l1_sample200_20260522_222230.err.log`
  - output dir: `figures/revision/screened_mi_validation_pems_l1_sample200`
  - settings: 200 target rows, `n_jobs=8`, `batch_size=4`

Initial status check: both processes were running; L0 had started writing full-row checkpoints.

## Completed analysis note

The completed interpretation and manuscript-ready wording are recorded in:

`docs/screened_mi_validation_analysis.md`

This note should be used as the source for Methods, Supplementary validation, and reviewer-response text about screened MI versus full MI.
