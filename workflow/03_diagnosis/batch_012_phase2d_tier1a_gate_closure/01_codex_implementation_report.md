**All four Round 12 findings are implemented.** Local verification passed with **562 tests passed, 2 heavy tests deselected, exit code 0**. Both production stages remain sealed.

### Closures

| Finding | Implementation |
|---|---|
| R12-P1-A | Default-deny custodian grants, role-specific authorization, Tier 1B freeze bindings, mandatory isolation probes and strict POSIX checks. |
| R12-P1-B | Physical schema validation before dictionary conversion, exact PSV row widths, Arrow type checks and duplicate JSONL key rejection. |
| R12-P2-A | Durable pre-scoring journal transition, retained failure chronology and completed evaluation digest binding. |
| R12-P2-B | Numerical graph support verification with unresolved underflow reporting and unchanged Gaussian bandwidth. |

The stress geometry reproduced eight missing edges and one isolated site. The regular geometry retained all 1,340 edges.

### Modified files

Exactly seven files changed in this pass.

- `sensingcompress/v2/phase2d_registry.py`
- `sensingcompress/v2/phase2d_e1_harness.py`
- `sensingcompress/v2/phase2d_runner.py`
- `scripts/v2/run_phase2d_e1_runner.py`
- `tests/test_v2_phase2d_registry.py`
- `tests/test_v2_phase2d_protocol.py`
- `tests/test_v2_phase2d_runner_rehearsal.py`

### Verification receipts

| Protected scope | Result |
|---|---:|
| Stage 3B, `745e96da` | 16/16 files, 0 diff bytes |
| Adapter, `80c9343b` | 1/1 file, 0 diff bytes |
| Configs, docs and verifier | 288/288 files, 0 diff bytes |
| Batches 001–011, `819404e3` | 523/523 tracked files, 0 diff bytes |
| Python 3.10 AST compatibility | 7/7 passed |
| `git diff --check` | Passed |

Both preregistration commands exited successfully. All three pinned digests remain unchanged.

```text
REGISTRY_SHA256 = cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977
SPEC_SHA256     = 7eb698637c2f44df810aa3b7824a396ba63672bbbbb01e6016864c7b746cccca
DOCUMENT_SHA256 = 0c878b555dce9751e6a77c4a80c51698ba6d69f8e8b5e8b0505b6e69d23d1903
access          = sealed
```

### Exact pytest output

```text
........................................................................ [ 12%]
........................................................................ [ 25%]
........................................................................ [ 38%]
........................................................................ [ 51%]
........................................................................ [ 64%]
........................................................................ [ 76%]
........................................................................ [ 89%]
..........................................................               [100%]
562 passed, 2 deselected in 94.99s (0:01:34)
```

**Verification boundaries.** The two pre-existing modified files `workflow/loop_active.json` and `workflow/loop_state_code.json`, together with pre-existing untracked workflow artifacts, were left untouched. The fast grant lifecycle used compact synthetic fixtures. Full 299/300-site rehearsals and live non-root POSIX permission verification remain pending on Linux `gpu2` through Scheduleurm.

No remote jobs were submitted, external data downloaded, or real `val.npz` files inspected.