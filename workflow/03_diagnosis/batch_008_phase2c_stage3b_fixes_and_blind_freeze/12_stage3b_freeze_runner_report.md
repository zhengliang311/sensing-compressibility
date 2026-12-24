Implemented and committed both authorized files on `r8-freeze-cli`.

**Commit** `9b25a7d0`

- `scripts/v2/run_stage3b_blind_freeze.py`
- `tests/test_v2_stage3b_freeze_runner.py`

All three subcommands are implemented. Overlapping retrospective targets receive separate forecasts, and sealed targets remain excluded from development scoring.

**Verification**

- 18 passed, 0 failed, 0 skipped.
- Hidden-response byte invariance and adversarial rejection passed.
- Rehearsal scored all 12 slices × 10 models without refitting.
- `git diff --check` exited 0. Worktree is clean.

Nested L1 rehearsals require outcomes generated on the committed novel-sentinel rotations. Mismatched ordinary rotations are rejected.

All testing was offline and synthetic. No real data was accessed, no network requests were made, and no existing files were modified.