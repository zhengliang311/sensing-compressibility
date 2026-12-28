**Round 10 surgical polish completed.** Only the five whitelisted files were edited.

All four official NOAA GHCNh v1.1.0 documentation files matched the supplied byte counts and SHA-256 digests.

### Updated SHA-256 digests

| Artifact | SHA-256 |
|---|---|
| E1 specification | `df4bd7a7078fd5c60fb7317898a204f1c384a29f7869f2871169c2bb3fcedd86` |
| Preregistration document | `19b25e8c641db98b35cab0820196d583a953e59cb435e078b78e20e6d0345b12` |

### Verification results

| Check | Result |
|---|---:|
| Phase 2D registry tests | 79 passed |
| Phase 2D protocol tests | 182 passed |
| Stage 3C regression tests | 43 passed |
| **Total** | **304 passed in 58.21 s** |
| `check-registry` | PASS — 15 entries |
| `check-e1-spec` | PASS |
| Frozen Stage 3B Git diff | Empty, exit 0 |
| `phase2d_adapter.py` | Unchanged |

The crosswalk enforces FIPS `AS`, explicit UTC, registered report priorities, QC acceptance, calm-wind handling and substitution prohibitions. It supports both documented identifier spellings, `Station_ID` and `STATION`, from the [NOAA manual](https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/doc/ghcnh_DOCUMENTATION.pdf) and [column reference](https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/doc/ghcnh-columns.pdf).

**`upstream_release_verified = true`**  
**Phase 2D access remains SEALED.**

Zero station lists, inventories or observations accessed. No experiments launched.