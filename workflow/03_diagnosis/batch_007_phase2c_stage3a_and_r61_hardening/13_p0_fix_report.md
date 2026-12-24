**All three defects fixed and verified offline** on `main`, starting from `7bfbf634`. Only four whitelisted files were modified.

| Defect | Verification result |
|---|---|
| P0-01 EPA isolation | Uncertified and tampered ZIPs rejected with zero decompression. Mis-certified GMT tails raise `ValueError`. Plain CSV reads stop exactly at the excluded date boundary. |
| P0-02 OGC redirects | JSON and CSV reject all five redirect codes before a second request. Zero redirected payload bytes received. |
| P2 OGC accounting | Fresh CSV reports `resumed_batches=0, pages=1`. Resume reports `resumed_batches=1, pages=0`. Paginated JSON fallback counts all three retrieved pages, including the CSV page. |

### Verification

Cached **PyArrow 23.0.1** was used with bytecode generation and pytest caching disabled.

The specified `tests/test_v2_phase2b_hydrology.py` does not exist in this checkout. I ran the existing `tests/test_v2_phase2b_acquirers.py` alongside the Stage 3A tests, preserving its `urlopen` monkeypatch compatibility.

**Targeted regressions — exit 0**

```text
122 passed in 15.36s
```

**Full offline synthetic suite — all 12 modules, exit 0**

```text
462 passed, 18 deselected in 122.22s (0:02:02)
```

| Suite | Passed | Failed | Skipped | Deselected |
|---|---:|---:|---:|---:|
| Targeted | 122 | 0 | 0 | 0 |
| Full | 462 | 0 | 0 | 18 |

### Git verification

`git diff --stat` — exit 0

```text
 scripts/v2/acquire_phase2b_usgs_l0.py   |  46 ++++++++-
 scripts/v2/acquire_stage3a_hydrology.py |  36 ++++---
 scripts/v2/materialize_stage3a_hpc.py   | 149 +++++++++++++++++++++-------
 tests/test_v2_stage3a_materializers.py  | 168 +++++++++++++++++++++++++++++++-
 4 files changed, 342 insertions(+), 57 deletions(-)
```

`git diff --check` — **exit 0**, no whitespace errors. Both Git commands emitted the existing LF-to-CRLF normalization warning for `acquire_phase2b_usgs_l0.py`.

All pre-existing untracked audit files remain untouched. No network, SSH, Scheduleurm, or real sealed-data calls were made. The changes remain uncommitted.

