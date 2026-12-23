Implemented **P1-01 through P1-04** within the three-file whitelist.

| Created file | Implementation |
|---|---|
| `sensingcompress/v2/scaling_protocol.py` | Budget grids, first-hit extraction, hazard and censored AFT models, frozen nulls, and extrapolation evaluation |
| `sensingcompress/v2/exposure_ledger.py` | Historical exposure registry, harmonization guards, alias propagation, and future-row invariance verification |
| `tests/test_v2_phase2c_scaling_and_exposure.py` | 26 deterministic synthetic tests |

### Verification

| Test gate | Passed | Failed | Skipped | Exit |
|---|---:|---:|---:|---:|
| New scaling and exposure tests | 26 | 0 | 0 | 0 |
| Full v2 suite with `-k "not real"` | 198 | 0 | 0 | 0 |

The broader suite deselected nine tests and used existing development fixtures from the sibling checkout, with cached PyArrow and isolated temporary storage.

### Design verification

- Absolute anchors reduced the synthetic constant-count slope artifact from **0.869 to 0.020**.
- Both scaling models beat both fixed-slope nulls on synthetic sublinear data.
- Probability normalization, censoring, unseen groups, thinning isolation, embargo propagation, and intentional future-data leakage detection passed.

Only the three approved files were created. No locked confirmation windows or existing batch artifacts were modified. No research experiments were launched.

