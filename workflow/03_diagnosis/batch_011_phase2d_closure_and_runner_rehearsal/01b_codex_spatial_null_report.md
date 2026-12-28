**Round 11B implemented and locally verified.** All seven whitelisted files were updated. The distance-constrained conduit utility remains intact.

### Verification

| Check | Result |
|---|---|
| Registry verification | Passed, 15 entries |
| E1 specification verification | Passed |
| Requested pytest suite | **459 passed, 0 failed** |
| 300-site spatial null | **25/25 seeds passed** |
| Changed edge fraction | 95.97–98.13%, mean 96.90% |
| Degree, component and weight preservation | Passed |
| Python 3.10 AST compatibility | Passed, 5/5 files |
| Frozen Stage 3B and adapter diffs | Empty |

The geometry check took 37.61 seconds locally. Registry and all four NOAA pins remain unchanged.

### Updated commitments

```text
SPEC_SHA256
7eb698637c2f44df810aa3b7824a396ba63672bbbbb01e6016864c7b746cccca

DOCUMENT_SHA256
0c878b555dce9751e6a77c4a80c51698ba6d69f8e8b5e8b0505b6e69d23d1903
```

The preregistration scopes the 23% bound to the synthetic layouts because it depends on station geometry.

**Next step:** The full `gpu2` rehearsal must confirm that all six directional predictions resolve for both raw and anomaly fields. It was intentionally excluded from local execution.

**PHASE2D_DATA_ACCESS: SEALED**

