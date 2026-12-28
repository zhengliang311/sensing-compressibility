## Round 10 implementation report

**All six requested findings fixed. All 362 tests passed.** Only the eight whitelisted files were modified.

### Implemented fixes

| Finding | Resolution |
|---|---|
| P0-01 | Enabled in-place finalization of archived `ready` attempts, preserved immutable history and custody fields, and enforced technical recovery chronology. |
| P1-01 | Bound parity verification to the primary Stage 3B digest by default. Synthetic CLI verification requires explicit opt-in and records its status in the receipt. |
| P1-02 | Implemented normalized, tie-tolerant discrete quantiles using reverse cumulative survival probabilities. Both audited regression cases pass. |
| P1-03 | Enforced complete, finite report coordinates within 0.001° of the registered station epoch. |
| P1-04 | Preregistered and enforced the canonical capacity-capped G3 budget grid during freezing and evaluation. |
| P2-01 | Added per-variable and equal-field risk–coverage frontiers for all seven methods, preserving undefined rates. |

### Updated SHA-256 digests

| Artifact | SHA-256 |
|---|---|
| E1 specification | `767c5c33e8621fb1482f83b2d44898c522cc038070f14abac3ad873d76b395b4` |
| Preregistration document | `036ede2cd75a7f136972695f2cf46eccc54f7c88b0e1f69a89e8d588e184ba41` |

### Verification

All mandatory commands ran with the prescribed environment settings.

| Check | Result | Exit |
|---|---|---:|
| `check-registry` | PASS — 15 entries | 0 |
| `check-e1-spec` | PASS — sealed, four NOAA pins preserved | 0 |
| Combined pytest suite | **362 passed in 133.65 s** | 0 |
| Frozen-file diff against `745e96da` | Empty — all 16 files unchanged | 0 |
| Historical batch diff against `283c62d4` | Empty | 0 |
| `git diff --check` | PASS | 0 |

**Preservation confirmed.** No frozen Stage 3B/3C files, historical batches, or exposure registry files were modified. No external downloads or real `val.npz` access occurred.

**Compatibility limitation.** All six edited Python files passed Python 3.10 grammar validation. Runtime tests used Python 3.13.12 because a local Python 3.10 interpreter was unavailable. The changes retain `timezone.utc` and trailing-`Z` handling.

Phase 2D observational access remains **sealed**.