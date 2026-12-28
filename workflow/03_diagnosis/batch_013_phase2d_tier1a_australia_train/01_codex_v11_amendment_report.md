**Round 13 v1.1 implemented. `R13-P2-01` closed.**

All five requested changes are complete. The 2022–2024 observations remain sealed, and all scientific rules are unchanged.

### Local verification

| Check | Result |
|---|---|
| Fast pytest | **589 passed, 2 intentionally deselected** |
| `check-registry` | Exit 0 |
| `check-e1-spec` | Exit 0, `access = sealed` |
| Python 3.10 AST | 5/5 passed |
| Frozen Stage 3B, adapter, registry, CLI and batches 001–012 | 0 tracked diff bytes |
| Amendment scope | 7/7 whitelisted files |

### Updated SHA-256 pins

```text
SPEC_SHA256
d70706bf8bf5b88d505e8725708c2e4485f476656864f5d3e7cdd2de732bbec3

DOCUMENT_SHA256
6a5bf9ab2c31fdab6c7c2d010c9d6ee485e811e62402d6354781d1ad52be1342
```

`REGISTRY_SHA256` remains unchanged.

### Verification limitations

- Two pre-existing workflow JSON modifications and untracked batch artifacts were preserved.
- Windows passed the platform rejection test. Simulated POSIX permissions confirmed writable-child rejection and read-only acceptance. Native non-root Linux verification remains outstanding.

No remote jobs were submitted or evaluation data accessed.