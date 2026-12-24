**All three P0 blockers are fixed and passed offline synthetic verification.**

| Blocker | Verified result |
|---|---|
| P0-01 WebTRIS | Uncertified and tampered gzip reports decompressed **0 bytes**. Uncompressed reads stopped at byte **65**. The bounded fetcher generated verified partition manifests. |
| P0-02 SimBench | Unproven pickle caches were rejected. The 35,136-row, eight-bus checkpoint read **1,683,456** signal bytes and **0 Q4 bytes**. Both missing observations retained `NaN` and `mask=False`, with exact training invariance. |
| P0-03 EStreams | Raw reads stopped at exactly **84 bytes** for long format and **62 bytes** for wide format. Excluded ZIP members inflated **0 bytes** in both local and simulated Zenodo paths. |

### Verification

| Suite | Result | Exit |
|---|---:|---:|
| Stage 3A materializers | 70 passed | 0 |
| Full offline synthetic suite | 405 passed, 18 deselected | 0 |

**Zero failures and zero skips.**

`git status --short` confirms exactly the three whitelisted files changed.

```text
 M scripts/v2/acquire_stage3a_hydrology.py
 M scripts/v2/materialize_stage3a_hpc.py
 M tests/test_v2_stage3a_materializers.py
```

No network, SSH, scheduler, or real sealed-data access occurred. Verification remains synthetic and depends on truthful producer declarations for certified compressed inputs.