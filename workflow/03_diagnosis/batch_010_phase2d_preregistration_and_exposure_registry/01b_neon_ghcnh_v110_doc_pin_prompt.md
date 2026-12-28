# Round 10 Surgical Polish — Pin Official NOAA GHCNh v1.1.0 Documentation & FIPS `AS` Raw-to-Normalized Crosswalk

We have retrieved and SHA-256-hashed ONLY the official public NOAA GHCNh v1.1.0 documentation manuals (ZERO station lists, ZERO observations, ZERO data access):
- **Official Product Release**: `NOAA GHCNh Version 1.1.0 (Updated March 10, 2026)`
- **Official Documentation PDFs & Country Reference SHA-256 Digests**:
  - `https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/doc/ghcnh_DOCUMENTATION.pdf` (`423,879` B): `df5694efdc2d498f006a343165bae65701d14809174b9bed660149bd4fe591b7`
  - `https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/doc/ghcnh-columns.pdf` (`94,658` B): `2eb051a2919be41a57c5c49ae6aa0f077194fe1983417a2e8ba4fbbaf16ea7b5`
  - `https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/doc/ghcnh-source-list.pdf` (`865,574` B): `4f6a18c0b18825f28e72af04cc3a2ac8a26bd7015910798d1a0cee2a114f689d`
  - `https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/doc/ghcn-countries.txt` (`3,659` B): `dfc325c0f89cc6f95e03ed5d4155a78b644ad28b044017c76fcb709df104df7f`
- **CRITICAL FIPS 10-4 FIX FROM OFFICIAL DOCS (Page 4 & `ghcn-countries.txt`)**:
  - GHCNh 11-character `Station_ID` prefixes use **FIPS 10-4**, NOT ISO-3166-1 alpha-2!
  - In FIPS 10-4, **Australia = `AS`** (whereas `AU` is Austria!). Keep ISO country `"AU"` for normalized metadata if desired, AND pin `"fips_country_code": "AS"` + require GHCNh `Station_ID[:2] == "AS"` in the raw-to-normalized crosswalk!
- **Exact Official GHCNh v1.1.0 Time-Bounded File Layout (Pages 2–3)**:
  - Physically separate year files: `https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/access/by-year/<YYYY>/parquet/GHCNh_<station>_<YYYY>.parquet` (or `psv/GHCNh_<station>_<YYYY>.psv`), guaranteeing zero mixed-date training (`2018..2021`) vs evaluation (`2022..2024`) extracts!
- **Exact Official GHCNh v1.1.0 Columns, Units, Measurement/QC/Report Codes (Pages 6–16)**:
  - Columns: `Station_ID`, `Station_name`, `Latitude`, `Longitude`, `Elevation`, `DATE` (ISO 8601 UTC), `sea_level_pressure` (`hPa`), `temperature` (`degC`), `wind_speed` (`m/s`), plus per-variable `*_Measurement_Code`, `*_Quality_Code`, `*_Report_Type`, `*_Source_Code`, `*_Source_Station_ID`.
  - Prohibit substitutions: NEVER substitute `station_level_pressure` or `altimeter` for `sea_level_pressure`, and NEVER substitute `wind_gust` for `wind_speed`.
  - **Calm wind**: `wind_speed_Measurement_Code == "C"` with `wind_speed == 0.0` (and valid QC) maps cleanly to `0.0 m/s`, distinct from blank/`NaN` missing!
  - **Quality Check Codes (Table 3, pages 12–13)**: For integrated core variables, lowercase letters `a,b,c,d,e,f,h,i,k,l,m,n,o,p,r,s,t,u,v,w,x,z` are Copernicus/GHCNh QC FAIL flags; legacy numeric `2, 6` = Suspect (REJECT), `3, 7` = Erroneous (REJECT). **Accepted passing QC codes**: blank/empty/`None` OR legacy pass codes `{"0", "1", "4", "5", "9"}` (mapped to normalized `"passed"`). Any other non-empty QC flag maps to rejected/missing (`"rejected"`).
  - **Report Type Codes (Table 4, pages 15–16)**:
    - Explicitly **PROHIBITED** (offshore/mobile/bogus — must reject row/station): `{"FM13", "FM14", "FM18", "BOGUS"}` (ship, mobile-land, buoy, bogus).
    - Deterministic fixed-land priority mapping to normalized classes:
      - `SYNOP` (`source="synoptic"`): `FM12`, `FM94_1`, `AUST`, `SYAU`, `SYMT`, `SYAE`, `SYSA`, `SSA`
      - `METAR` (`source="aviation"`): `FM15`, `SAO`, `SAAU`
      - `SPECI` (`source="aviation"`): `FM16`, `SAOSP`
      - `OTHER` (`source="other_documented_land"`): `AUTO`, `SOD`, `SOM`, `SMARS`, `MESOS`, `MESOH`, `MESOW`, `SURF`
    - Unknown/unregistered report type codes raise `ValueError` (fail-closed!).

## Strict File Whitelist (EDIT ONLY THESE 5 NEW ROUND-10 FILES — ZERO EDITS TO FROZEN STAGE 3B FILES OR `phase2d_adapter.py`!)
1. `configs/phase2d_e1_australia_spec.json` — Fill in `upstream_release`, `upstream_documentation_url`, `upstream_documentation_sha256`, `companion_documentation_sha256`, `time_bounded_access_pattern`, `fips_country_code: "AS"`, official GHCNh v1.1.0 column/QC/report-type/calm-wind crosswalk tables!
2. `docs/phase2d_e1_australia_preregistration_v1.md` — Update the Geography and Custody/Product sections with the exact GHCNh v1.1.0 release, 4 pinned SHA-256 documentation digests, FIPS `AS` (Australia vs `AU` Austria) rule, official Table 3/4 QC & report-type mappings, and physically separate `by-year/<YYYY>/parquet/` isolation guarantee!
3. `sensingcompress/v2/phase2d_e1_harness.py` — Add `normalize_ghcnh_v110_row(raw_row)` implementing the exact fail-closed GHCNh v1.1.0 raw-to-normalized crosswalk (enforcing `Station_ID[:2] == "AS"`, rejecting `FM13/FM14/FM18/BOGUS`, mapping Table 3 QC flags, handling calm-wind `"C"` vs missing, blocking `station_level_pressure`/`altimeter`/`wind_gust` substitutions, enforcing explicit UTC `DATE`), while preserving full compatibility with existing normalized-row tests!
4. `scripts/v2/verify_phase2d_preregistration.py` — Update `SPEC_SHA256`, `DOCUMENT_SHA256`, set `upstream_release_verified=True` once verified against the pinned documentation hashes, and add a synthetic `normalize_ghcnh_v110_row` smoke check inside `check_e1_spec()`.
5. `tests/test_v2_phase2d_protocol.py` — Add thorough unit tests for `normalize_ghcnh_v110_row` (FIPS `AS` accepted vs `AU` Austria rejected, `FM13/FM14/FM18/BOGUS` rejected, lowercase QC flags `a..z` & `2,3,6,7` rejected, blank/`0/1/4/5/9` accepted, calm-wind `"C"` = `0.0` vs missing = `NaN`, station-pressure/altimeter/gust substitution rejection, and `check-e1-spec` digest verification).

Verify locally with `pytest -q -p no:cacheprovider tests/test_v2_phase2d_registry.py tests/test_v2_phase2d_protocol.py tests/test_v2_stage3c_single_shot.py` AND `python scripts/v2/verify_phase2d_preregistration.py check-registry` AND `python scripts/v2/verify_phase2d_preregistration.py check-e1-spec`, and verify `git diff` on all frozen Stage 3B files remains empty. Reply strictly in English with updated SHA-256 digests and test counts.
