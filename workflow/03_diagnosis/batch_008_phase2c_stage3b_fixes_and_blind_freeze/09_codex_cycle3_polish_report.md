Implemented both remaining P1 fixes and the `evd` fallback refinement on `main` at `932003a9`.

| Fix | Result |
|---|---|
| P1-01 | Generic unlabelled errors rejected. Valid standardized projections preserved. |
| P1-02 | **12/12** synthetic EEA slices passed. Each retained 6 training identities, excluded 1 unestimable rotation, and fitted 5 observations. Zero L2 validation opens. |
| R7-P1-05 | Dense fallback limit raised to **6,144**. Verified `evr` failure recovery through `evd` and rejection above the configured bound. |

**Verification passed**

- Complete 13-module pytest suite — **563 passed, 0 failed, 0 skipped, 18 deselected** in 257.26 seconds.
- Round 7 Tier-W probes — exit 0.
- `git diff --check` — exit 0.

Only the five authorized files were edited. The pre-existing `workflow/loop_active.json` change remains untouched. No commit, network access, scheduler activity, or real-data execution occurred.

The two P1 defects are resolved in offline regression testing. Independent clearance remains pending.

