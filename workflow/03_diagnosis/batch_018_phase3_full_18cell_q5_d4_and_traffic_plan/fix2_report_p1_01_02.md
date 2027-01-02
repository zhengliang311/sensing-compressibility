Implemented **P1-01, P1-02, P2-01 and P2-02** exclusively in the four whitelisted files.

### Verification

**174 passed, 0 failed, 0 skipped** in 51.15 seconds. Exit code 0. All 44 original D4 tests remain unchanged.

| Numerical probe | Result |
|---|---:|
| Chain `[1e-10, 1e-12, 1]` prefix change | 0.0 |
| Chain `[1, 1e-14, 1]` prefix change | 0.0 |
| Random-mask prefix change | 0.0 |
| Connected frozen-decoder parity error | 4.21e-13 |
| Disconnected frozen-decoder parity error | 6.64e-13 |
| Chain probe warnings | 0 |
| Pruning and dense recovery branches | Both exercised |

WebTRIS rejects intervals `96` and `-1`, missing reports, wrong-window reports and ambiguous acquisitions. Genuine blank observations remain accepted. EPA enforces annual coverage and roster completeness, with explicit inactive-site handling and manifest provenance.

### Modified files

- `sensingcompress/v2/phase3_d4_scalable.py`
- `tests/test_phase3_d4_scalable.py`
- `scripts/v2/materialize_phase3_robustness_windows.py`
- `tests/test_phase3_robustness_windows.py`

### Frozen-file verification

| Comparison | Diff bytes |
|---|---:|
| All frozen paths against `0b7b380e` | 0 |
| Custody module against `0b7b380e` | 0 |
| Files already existing at `8852264c` | 0 |
| Literal requested comparison against `8852264c` | 60,890 |

The literal comparison contains two pre-existing additions, the custody module and WebTRIS specification. Its diff is byte-for-byte identical to the starting revision.

No remote jobs, sealed data access or online WebTRIS requests occurred. Empirical D2 scores remain unevaluated under the corrected solver.