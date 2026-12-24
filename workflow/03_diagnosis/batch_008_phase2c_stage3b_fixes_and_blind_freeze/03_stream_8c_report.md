Implemented Stream 8C on `r8-stream-c`. Only the six whitelisted files changed.

| Deliverable | Status |
|---|---|
| Prior-use crosswalk, novel sentinels and development allowlist | Complete |
| Power-profile ancestry audit | Complete |
| Blind training-only roster and descriptor CLIs | Complete |
| Q3 denominators and shift diagnostics | Complete |
| Seven-head Option A D4 and aligned subset scoring | Complete |

**Offline verification passed.** All 13 modules completed with **470 passed, 18 deselected**, exit code 0. Git whitespace checks passed.

Synthetic tests confirmed 219 disjoint novel EEA sentinels, zero validation-file access by both blind commands, deterministic exports, and 189 one-epoch CPU fits across three rotations on one synthetic panel.

**Implementation decisions**

- Power comparisons sample at most 512 buses per panel. Metadata comparisons cover every bus.
- Missing historical role information defaults to whole-field exposure.
- Q3 separately reports `earlier_only_errors` within attainable failures to preserve the requested denominator identity on nonmonotone curves.
- The development allowlist is a separate eligibility function. Existing diagnostic modes retain their previous interfaces.

No network, SSH, scheduler, real sealed data, or production CUDA runs were used. The 756-fit production sweep remains unexecuted.

