Implemented Round 6 Stream B across exactly the five whitelisted files.

- **A1/A2** — True standardized CV, variance permutations, crossed directed operators, rewiring diagnostics, and physical-only bandwidth.
- **P1-05** — Recency benchmarks, delete-one-block sensitivity, and common-success paired excess.
- **P1-06** — Signed spatial readout, matched-support random masks, sentinel diagnostics, and the 80-epoch diagnostic runner.

### Verification

| Check | Result |
|---|---:|
| Existing offline synthetic tests | **164/164 passed** |
| New deterministic tests | **9/9 passed** |
| Full `-k "not real"` suite | **181 passed, 9 deselected** |
| Legacy D4 variant lists | Unchanged |
| Whitelist violations | 0 |

The full suite used existing local development splits and cached PyArrow. One synthetic restart test excluded by the filter passed separately.

Both runner modes passed synthetic CPU integration tests, including the 12 FeederBW and 15 LamaH fits. FeederBW uses one shared retained-site layout across both channels.

**Remote execution remains pending.** No GPU2 jobs were submitted, and no locked confirmation windows were accessed.

[Diagnostic runner](./scripts/v2/run_phase2c_prescale_diagnostics.py) · [New tests](./tests/test_v2_phase2c_prescale_mechanisms.py)

