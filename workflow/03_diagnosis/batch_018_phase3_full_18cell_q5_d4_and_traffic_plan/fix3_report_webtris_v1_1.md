Implemented **Tier 3B v1.1** in the two whitelisted files only.

- `_interval()` now accepts the specified DEV-census formats and validates exact bin containment.
- Request telemetry records aggregate counters and UTC timestamps without response bodies or excluded-row values.
- One-argument `_reports` monkeypatches remain compatible.

**Verification passed**

| Check | Result |
|---|---:|
| Phase 3 tests | 210 passed, 0 failed, 0 skipped |
| Synthetic calendar rows | 8,736 |
| BST rows discarded before volume access | 4 |
| Archived UTC rows | 8,732 |
| New diff bytes outside whitelist | 0 |

The specification hash remains `027f3db5…`. The exposure registry, frozen scientific logic, and pre-existing workspace changes remain untouched.

Tests ran offline using the local virtual environment’s `python -m pytest` because its `pytest.exe` launcher references an obsolete path. No remote hosts or WebTRIS endpoints were contacted.