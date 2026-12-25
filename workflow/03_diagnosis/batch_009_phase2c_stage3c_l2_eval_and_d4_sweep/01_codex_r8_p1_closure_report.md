Implemented both Round 9 custody and exposure tools, with changes confined to the three whitelisted files.

- [Single-shot custody wrapper](scripts/v2/run_stage3c_single_shot.py) — all five subcommands, exclusive writes, digest verification, failed-attempt retention and cross-host consolidation.
- [Historical exposure audit](scripts/v2/audit_stage3b_historical_exposure.py) — metadata-only reconciliation, provider-aware aliases, window intersections and reporting strata.
- [Synthetic regression tests](tests/test_v2_stage3c_single_shot.py) — end-to-end scoring and adversarial probes.

**Verification passed.** The requested pytest command completed with **47 passed in 65.69 seconds**, exit code 0.

`git diff --name-only` confirmed zero changes to frozen scientific files. All pre-existing workflow changes remain untouched.

**Release status:** Both P1 tools are implemented and tested offline. Production closure still requires the eight-file remote ledger verification and historical cohort reconciliation. No real L2 validation files were opened, and no server experiments were launched.

