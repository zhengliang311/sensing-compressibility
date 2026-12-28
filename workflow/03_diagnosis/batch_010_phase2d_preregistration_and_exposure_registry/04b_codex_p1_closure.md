# Round 10 — Final Tier-L Closure Audit

**PASS. Both remaining P1 findings are closed.** Verified `f3a71fb9..ee7b984a`.

### 1. Independent closure verification

| Finding | Verification | Status |
|---|---|---|
| **P1-03** | `align_reports` enforces finite coordinates and absolute differences within `tol + ATOL`. | **CLOSED** |
| **P1-04** | `freeze_g3_policies` validates every calibration origin against the canonical capacity-capped grid before fitting. | **CLOSED** |

**P1-03 synthetic probes**

| Coordinate test | Result |
|---|---|
| `-34.999 → -34.998` | PASS |
| `-34.999 → -35.000` | PASS |
| `0.0011°`, `0.01°`, `13.0°` offsets | REJECT |
| `NaN`, `inf` | REJECT |

Both coordinate spellings and both axes passed independent verification.

**P1-04 mixed-origin replay**

Reproduced the original decision reversal at `f3a71fb9` with `N=300`, `C=270`, changing only the first origin’s budget labels.

| Scenario | Previous implementation | HEAD |
|---|---|---|
| Six canonical origins | 3,240/3,888 declarations, G3 failed | Identical |
| First origin on N-grid | 3,888/3,888 declarations, G3 passed | `ValueError` |

All six independently substituted origin positions were rejected with the expected error.

```text
ValueError: G3 requires the canonical capacity-capped budget grid
```

### 2. Immutability

| Comparison | Files verified | Git diff |
|---|---:|---|
| `745e96da..HEAD` — frozen Stage 3B | 16/16 | Empty |
| `283c62d4..HEAD` — batches 001–009 | 471/471 | Empty |
| `f3a71fb9..HEAD` — five protected Phase 2D files | 5/5 | Empty |

All three comparisons returned `rc=0`. Corresponding tracked working-tree differences were also empty.

### 3. Live verification

| Check | Verified result |
|---|---|
| `check-registry` | `rc=0`, 15 entries, 10 strict requests rejected |
| `check-e1-spec` | `rc=0`, passed, access sealed |
| Local pytest | **321 passed in 32.64s**, `rc=0` |
| GPU2 `t49809` | `rc=0`, **321 passed in 19.53s** |
| GPU2 `t49808` | `rc=0`, **0.0 maximum absolute error** across all five fields and 1,800 model-target pairs |

Both local CLI outputs matched their archived JSON receipts exactly.

**Verification conditions.** Local pytest used single-threaded BLAS, PyArrow 23.0.1, disabled caching and in-memory temporary storage for two tests to preserve strict read-only operation. GPU2 results were confirmed through local Scheduleurm terminal records and archived receipts. No remote reruns or downloads occurred.

Repository modifications: **0**. Real `val.npz` files opened: **0**.

```text
AUDIT_VERDICT: PASS_NO_P0
OPEN_P0_COUNT: 0
OPEN_P1_COUNT: 0
OPEN_P2_COUNT: 0
FULL_FIX_CYCLE_CLOSURE: YES
PHASE2D_DATA_ACCESS: SEALED
```