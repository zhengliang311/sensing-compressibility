All three requested fixes are implemented and locally verified.

- **P1-08** — Genuine directory-sync failures propagate. Recovery synchronizes both directories and preserves committed results without rescoring.
- **W-P1-10** — Original QC provenance is compared across all 731 days. The swapped-date null-row counterexample now aborts before `score_start`.
- **P2-01** — The descriptive two-bin sensitivity reproduces the audit’s mean spatial Q1 of **0.120204**, with no effect on primary verdicts.

**Verification passed.** All four CLI commands exited 0. Pytest reported **148 passed, 1 skipped**. The skipped test requires native non-root POSIX execution. Python 3.10 AST compatibility, pure LF formatting, updated specification pins, and sealed access were verified.

The patch is confined to the eight whitelisted files, with 277 insertions and 37 deletions. Pre-existing workflow changes remain untouched.

**Next step:** The independent clean-commit Tier-L audit can assess final closure. No production freeze was initiated.