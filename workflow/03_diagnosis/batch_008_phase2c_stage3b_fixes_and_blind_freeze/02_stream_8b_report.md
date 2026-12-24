Implemented **R7-P1-03** and **R7-P1-04** on `r8-stream-b`. Only the two whitelisted files changed.

- **R7-P1-03** — Added dual-service projection, canonical metric identity, duplicate rejection, external digest verification, frozen threshold and support alignment, hidden-response invariance, and strict size-feature validation.
- **R7-P1-04** — Added all three prior modes, both size-basis overrides, the matched-regularization null, both structural sensitivity models, and complete model metadata and deltas.

The `C/5` challenge passed. The common size prior recovered **P(1800) > 0.99** with alternating missingness. The matched null reproduced the generic ridge reference exactly.

Legacy synthetic folds containing only `n_supported` retain that size basis, recorded explicitly in the frozen models.

## Verification

Both suites used `PYTHONDONTWRITEBYTECODE=1`, `python -B -m pytest -p no:cacheprovider -q -k "not real"`, and cached PyArrow 23.0.1.

**Targeted suite — exit 0**

```text
........................................................................ [ 48%]
........................................................................ [ 97%]
...                                                                      [100%]
147 passed in 7.87s
```

**Full 12-module offline synthetic suite — exit 0**

```text
........................................................................ [ 15%]
........................................................................ [ 30%]
........................................................................ [ 45%]
........................................................................ [ 60%]
........................................................................ [ 75%]
........................................................................ [ 91%]
..........................................                               [100%]
474 passed, 18 deselected in 139.24s (0:02:19)
```

**`git diff --stat` — exit 0**

```text
 sensingcompress/v2/scaling_protocol.py        | 258 +++++++++++++++++------
 tests/test_v2_phase2c_scaling_and_exposure.py | 286 +++++++++++++++++++++++++-
 2 files changed, 482 insertions(+), 62 deletions(-)
```

**`git diff --check` — exit 0**, no output.

**`git status --short --branch`**

```text
## r8-stream-b
 M sensingcompress/v2/scaling_protocol.py
 M tests/test_v2_phase2c_scaling_and_exposure.py
```

No network, SSH, `scheduleurm`, or sealed-data access occurred. Verification was exclusively offline and synthetic.