Implemented the [WebTRIS crawler](scripts/v2/acquire_stage3a_webtris_dev.py) and appended 15 offline tests to [the materializer test suite](tests/test_v2_stage3a_materializers.py).

The crawler enforces the development-only window, shares certified reports across levels, supports zero-request resume, and prevents incomplete levels from being materialized. Request and wall-time limits must be supplied explicitly.

**Verification**

- Both requested pytest suites — **180 passed, 0 failed, 0 skipped**.
- `git diff --check` — exit `0`.
- Only the two authorized files changed. All existing test lines remain unchanged.

No live API requests were made, no server jobs were submitted, and no Git commit was created.