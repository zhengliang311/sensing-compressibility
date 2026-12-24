Implemented **R7-P1-01 and R7-P1-05** on branch `r8-stream-a`. Both fixes passed offline synthetic verification.

- **USGS OGC** — Every CSV row is validated before fallback. Contract violations propagate, received responses are counted, and resumed caches require matching requests, valid dates and confirmed discharge units. Single-site JSON retains support for omitted station and series fields when established by the validated request.
- **Spectral guard** — Dense subset and sparse solver returns undergo cardinality, finiteness and residual checks. Invalid returns use verified EVD fallback through 2,048 nodes and raise `RuntimeError` above that bound. Explicit `k_max` detects split eigenspaces. Production callers retain `k_max=None`.

## Verification

Both runs used cached PyArrow 23.0.1, disabled bytecode and pytest caching, single-threaded BLAS settings and `-k "not real"`.

**Targeted four-module suite** — exit 0

```text
........................................................................ [ 30%]
........................................................................ [ 61%]
........................................................................ [ 92%]
.................                                                        [100%]
233 passed, 12 deselected in 61.41s (0:01:01)
```

**Full twelve-module suite** — exit 0

```text
........................................................................ [ 14%]
........................................................................ [ 28%]
........................................................................ [ 42%]
........................................................................ [ 56%]
........................................................................ [ 70%]
........................................................................ [ 84%]
........................................................................ [ 98%]
..........                                                               [100%]
514 passed, 18 deselected in 153.90s (0:02:33)
```

**`git diff --stat`** — exit 0

```text
 scripts/v2/acquire_phase2b_usgs_l0.py      | 162 +++++++++++++++++++++--------
 scripts/v2/acquire_stage3a_hydrology.py    |  77 ++++++++------
 sensingcompress/v2/representation.py       |  58 +++++++++--
 tests/test_v2_phase2c_sparse_production.py |  87 ++++++++++++++++
 tests/test_v2_stage3a_materializers.py     | 154 ++++++++++++++++++++++++---
 5 files changed, 443 insertions(+), 95 deletions(-)
```

**`git diff --check`** — exit 0, no output.

Final Git status confirms exactly the five whitelisted files changed, with no untracked files.

**Verification scope:** 514 passed, zero failures, zero skips. The cross-environment solver failure was simulated through adversarial tests. No network, SSH, Scheduleurm or real sealed data access occurred. Changes remain uncommitted.