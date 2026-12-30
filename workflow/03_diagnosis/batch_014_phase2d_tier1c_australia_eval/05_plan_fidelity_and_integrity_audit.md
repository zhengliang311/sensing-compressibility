# Plan-Fidelity, Anti-Cheating & Custody Audit — Round 14 (`batch_014_phase2d_tier1c_australia_eval`)

- **Repository**: `https://github.com/zhengliang311/sensing-compressibility.git` (`main`)
- **Immutable Production Code Revision (`gpu2` `t50273`, `t50283`, `t50297`)**: `47bedea2c0919fc038a555c153782bf8a5ce7a74`
- **Round 13 Accepted Baseline**: `14d5d3a4d8c99c68617f93874e5db85bd78e8279`
- **Audited Tier 1C Receipts Revision (Tier-L Codex `02_codex_audit.md`)**: `217f2b887666331e055a35f4a0cb8eee5b27e5f1` (`0` diff bytes in code/config/doc/tests vs `47bedea2`)
- **Stage 3B Immutable Freeze Baseline**: `745e96da` (`STAGE3B_FREEZE_SHA256 = 80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde`)
- **Tier-L Independent Read-Only Codex Audit (`02_codex_audit.md`)**: `AUDIT_VERDICT: PASS_NO_P0`, `OPEN_P0_COUNT: 0`, `OPEN_P1_COUNT: 0`, `OPEN_P2_COUNT: 3` (`P2-01`, `P2-02`, `P2-03` — all three compact-archive reporting clarifications resolved below with zero re-scoring or refreezing!), `TIER1C_CUSTODY_AND_SINGLE_SHOT: VERIFIED`, `OTHER_LOCKED_PANELS_SEALED: YES`.

---

## 1. Plan-vs-Implementation Fidelity Table (`EXACT` / `MODIFIED_OR_COMPROMISED` / `DROPPED_OR_DEFERRED`)

| Round 13 Binding Tier 1C Condition | Status | Verified Evidence & Honest Notes |
| :--- | :--- | :--- |
| **Zero Code/Spec/Doc Drift (`47bedea2` Immutable, `SPEC["access"] == "sealed"`)** | **`EXACT`** | Independently verified `0` tracked diff bytes across `2,845` files (`sensingcompress`, `scripts`, `configs`, `docs`, `tests`) vs `47bedea2`, `0` bytes across `567` files in `batch_001`–`batch_013` vs `14d5d3a4`, and `0` bytes across `16/16` frozen Stage 3B files vs `745e96da`. `check-registry` & `check-e1-spec` exit `0` matching all pinned digests. |
| **Condition 1 — Mandatory Pre-Discovery On-Host Rehash & Exclusive Lock (`--no-auto-requeue`)** | **`EXACT` (with disclosed `t50282` pre-network abort & exact reconciliation)** | `t50282` (`no_auto_requeue=true`, `exit=2` BEFORE any network access) verified ALL cryptographic hashes on `gpu2` (`authority`, `grant`, `receipt`, `isolation`, `journal`, `inputs_manifest`, `59.5 MB` `freeze_manifest.json` `0o444`, `g3_sha256`) and tripped `Round13_Tier1B_Checks.py` lines `406` & `419` solely due to two Round 13 compact-extractor formatting bugs (omitting `escalated=True` G3 declarations and hashing `json.dumps(sites)` with spaces vs canonical separators). `t50283` (`no_auto_requeue=true`, `exit=0`, `.release.lock`) verified ALL 13 cryptographic digests + all `63/63` G3 declaration counts (`rot 0 Option B = 36/27/6`, proving G3 was LIVE!) + both roster serializations (`c4a60d30...` & `7779fbf5...`) BEFORE any `2022–2024` network call, and preserved read-only `pre_tier1c_journal_backup.json`. |
| **Condition 2 — Custodian-Separated Frozen-Roster-Only `2022–2024` Acquisition (`1,044` pairs)** | **`EXACT`** | `t50283` fetched EXCLUSIVELY the `348 × 3 = 1,044` registered `(station_id, year)` objects directly by URL (`broad_inventory_discovery_performed = false`, `replacement_stations_added = 0`): **`1,037`** downloaded (`2022: 346`, `2023: 346`, `2024: 345`), **`7`** genuine HTTP `404` (`ASU095296-1` 2022–2024, `ASU095641-1` 2022–2024, `ASN00014508` 2024 — retained as missing!), `0` transport failures, `0` empty files, **`6/6`** cross-year NCEI HTTPS mirror SHA-256 exact matches, **`0`** format/schema/Arrow `P2-01`/coordinate/calm-wind/prohibited-RT errors across **`9,119,229`** audited rows! |
| **Condition 3 — Separate Isolated Read-Only Eval Mount, Authority, Grant & Attestation** | **`EXACT`** | Tier 1A authority (`0cc8ba8a...`) preserved untouched. Separate `phase2d_tier1c_australia/` staged `1,037` `0o444` files inside `0o555` `eval_2022_2024/`, canonical `tier1c_eval_inputs_manifest.json` (`inputs_ref = b3305822...`, no `catalog`), eval-only `authority.json` (`train = null`, `eval = d8b24d6c...`, SHA `97efa9b5...`), time-limited `tier1c_eval_grant.json` binding all 5 exact Tier 1B digests, fresh `tier1c_pre_score_attestation.json` (`837b5c26...`), and `approved_eval_invocation.json` (`343c8373...`). |
| **Condition 4–6 — Single-Shot Zero-Refit Offline Scorer & Full Adverse Outcome Preservation** | **`EXACT`** | `t50297` (`no_auto_requeue=true`, `exit=0`, `884s`, `1,388 MB` peak RAM, proxies cleared, single-thread BLAS, `.release.lock`) executed `run_phase2d_e1_runner.py --role eval` **EXACTLY ONCE**, writing `evaluation.json` (`8,654,702` bytes, locked `0o444` on `gpu2`, `evaluation_sha256 = a98a5e50...`) and appending events `2 -> 3 -> 4` to `release_journal.json` (`journal_sha256 = 465ae5cc...`, durable `score_start` present, strictly increasing UTC chronology). ALL adverse outcomes preserved unmodified — zero refit, zero refreeze, zero threshold relaxation! |
| **Other Locked Phase 2D Confirmation Panels (Tier 2 Hydrology & Tier 3 Traffic)** | **`DROPPED_OR_DEFERRED` (Strictly Sealed)** | `USGS 2023–2024`, `Hub'Eau 2023–2024`, `LamaH-CE 2016–2017`, `WebTRIS >= 2024-04-01`, and `PeMS >= 2026-05-11` remain strictly sealed (`OTHER_LOCKED_PANELS_SEALED: YES` in `02_codex_audit.md`) pending separate Tier-W adjudication and authorization. |

---

## 2. Complete Blind Outcomes Table (Zero Spin — Honest Positive & Negative Results)

### 2.1 Level-1 Zero-Refit Scaling Transfer (`108/108` Scored, `adequate = true`, **`passed = false`**)
*(Frozen Stage 3B `80baa188` evaluated ONCE on Australia `2022–2024` with zero refitting; Tier-L Codex independently reconstructed all 324 intervals and field-level losses to `1.78e-15`.)*

| Field | Realized Hits (`b <= 219`) | `path_a` Log Loss / Brier | `null_size_only_hazard_matched_reg` | `null_const_frac` | `level2_prior` (Descriptive) | Outcome & Physical Attribution |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| **`sustained_wind_speed`** | `0 / 36` (all censored) | **`0.7374 / 0.2234`** | `1.2202 / 0.4160` | `1.5283 / 0.5365` | `1.1895 / 0.4725` | **`path_a` CRUSHES both nulls** (`-51.7%` log loss vs const-frac, `-39.6%` vs size-only; `91.7%` coverage). Sharpest prospective contrast: at `eps=0.50`, `path_a` predicted `1.52%` std (realized `0/9` — nailed!) vs `94.50%` phys (realized `0/9` — service-metric over-optimism accounts for almost all wind Brier!). |
| **`air_temperature`** | `36 / 36` (`0` censored) | **`2.5487`** / `0.3390` | `2.7742` / `0.2705` | `2.8395` / **`0.1204`** | `2.7942` / `0.1116` | **`path_a` beats both nulls on log loss** (`-10.2%` vs const-frac, `-8.1%` vs size-only; `91.7%` coverage; `mean_finite_width = 9.83`); higher Brier driven by conservative `eps=0.25` hit probability (`13.6–22.5%`) vs `36/36` hits on frozen scale (`5/9` std hits if normalized by realized `errors[0]`). |
| **`sea_level_pressure`** | `36 / 36` (`0` censored) | `4.1723 / 0.3655` | `3.1318 / 0.2705` | **`2.8009 / 0.1204`** | `3.3872 / 0.1116` | **Single field driving macro failure**: planetary-scale Rossby smoothness (`d_eff = 3.96`) hits `eps=0.25` in just `10–15` of `313` sensors (`3.2–4.8%`) and `eps=0.50` in `2–5` sensors — far more compressible than ANY infrastructure domain in Stage 3B training, penalizing `path_a`'s conservative `eps=0.25` forecast (`50%` coverage). |
| **Equal-Field Macro Mean** | **`72 / 108`** | **`2.4861 / 0.3093`** | **`2.3754 / 0.3190`** | **`2.3896 / 0.2591`** | `2.4569 / 0.2319` | **FAIL (`passed = false`)**: `path_a` wins `2/3` fields on log loss, but pressure (`+1.37` penalty vs const-frac) pushes macro `path_a - null_const_frac` to `+0.0966` (1,000-draw bootstrap 90% CI `[+0.0718, +0.1677]`; persists across `41/41` effective 5°-cell deletions). |

### 2.2 Directional Physical Contrasts (`DIRECTIONS`) & Engineering Gates (`G1–G4`)

| Registered Gate | Result | Exact Verified Metrics & Honest Diagnosis |
| :--- | :--- | :--- |
| **Directions — Deseasonalized Anomalies** | **`PASS (6 / 6)`** | `d_eff_std`: SLP `6.10` < Temp `33.44` << Wind `116.99`; 20% NRMSE: `0.174` < `0.546` << `0.830`; `spatial_coherence_excess` (`phys - rewired`): SLP `+0.370` (`0.915-0.545`) & Temp `+0.448` (`0.728-0.280`) > Wind `+0.302` (`0.473-0.171`). |
| **Directions — Raw Fields** | **`FAIL (5 / 6)`** | Only raw `spatial_coherence_excess_wind_vs_air_temperature` reversed (`+0.257` wind vs `+0.153` temp): continental diurnal/seasonal cycle inflates raw temperature's *non-spatial rewired null* to `0.706` (collapsing to `0.280` once deseasonalized!). |
| **G1 — Representation (`K=35`)** | **`FAIL`** | Pre-eval structural ceiling confirmed: only `air_temperature` earned fusion credit (`+0.000724`); `mean_gain = 0.000241 < 0.02`; `physical` beats `rewired` massively on all 3 fields (`+0.199/+0.329/+0.316`), while `PCA` leads by `0.0085–0.0408` (low-rank synoptic covariance dominates non-conduit meteorology). |
| **G2 — Placement** | **`FAIL`** | **Equal-site standardized**: `P2_std` ranks **`#1` overall** (`0.359522` < `LW_only_P2 0.360643` < `spatial_coverage 0.360755` < `MI 0.381943 [-5.9%]` < `random 0.397547 [-9.6%]` < `legacy_qr 0.402138 [-10.6%]`), but margin over strongest comparator (`LW_only_P2`) is `0.31% < 5%`. **Physical**: `P2_phys 0.349123` vs `LW_only_P2 0.348407` (`spatial_coverage 0.349711`, `MI 0.365220`, `random 0.383385`, `legacy_qr 0.382157`). Sharp structural contrast with directed conduit networks (where `P2` beat `MI` by `-22%` to `-29%`). |
| **G3 — Service Decisions (`rot 0` primary)** | **`FAIL`** | `option_b_regime_envelope` halves FF vs `historical_d1_replay` (`10.55%` vs `20.04%`) & `pooled_legacy` (`19.20%`) and raises `success_coverage` `+9.0 pp` (`86.12%` vs `77.11%`, `fa = 5.19%`), tying `calibrated_lw` (`graph_weight = 0.0`); `all_six_max` achieves `7.29%` FF & `89.28%` coverage; full 3-year `shift` block achieves **`0.0% / 2.78% / 0.0%` FF (`97.2–100.0%` success)**. All 7 methods breach `<= 5%` monthly-block FF cap across all 3 rotations (`2022–2023` already slightly `> 5%`: `5.1–7.1%` temp/pressure, plus a massive **Oct–Dec 2024 availability collapse** — see §3.1!). |
| **G4 — Resilience** | **`FAIL`** | Pre-eval structural ceiling confirmed: pressure & temp selected `redundancy = 0.0`; wind (`0.20`) achieved positive gains on ALL 3 outage families (`+0.00274` random, `+0.00284` leverage, `+0.00215` geographic) and improved normal NRMSE (`-0.00262`), giving mixed gain `+0.000859 < 0.02`. |

---

## 3. Forensic Discoveries & Closure of All Three Tier-L Codex P2 Findings

### 3.1 Post-Hoc Forensic Discovery — Oct–Dec 2024 Real-World Feed Collapse (`tier1c_monthly_availability_diagnostic.json`)
Read-only inspection of the locked `evaluation.json` `realized_mask` (zero re-scoring!) uncovered a dramatic real-world upstream data event in NOAA GHCNh v1.1.0 Australia:
- **Jan 2022 – Sep 2024 (33 straight months)**: Network-wide availability stayed stable at **`95.1% – 98.7%`** across all 3 fields.
- **Oct – Dec 2024 (final 3 months)**: Availability collapsed to **`38.6% – 39.2%`** in `2024-10`, **`13.7% – 13.8%`** in `2024-11`, and **`13.6%`** in `2024-12` (consistent with `Source_Code 401` feed cut-off leaving only the ~46 WMO/ICAO stations = `~13.2%` of 348!).
- This explains why `2024` row volume dropped `20.54%`, why `partial` (`16–31 Dec 2024`) suffered `88.9%–97.2%` FF while the full 3-year `shift` block had `0.0%/2.78%/0.0%` FF, and why `2024` Option B FF spiked to `19.5%–22.0%` (while honestly noting per Codex `02_codex_audit.md` that `2022–2023` combined already slightly exceeded `5%`, so `2024` worsened rather than solely caused G3's failure).

### 3.2 Closure of Tier-L Codex Non-Blocking Reporting Findings (`P2-01`, `P2-02`, `P2-03`)
- **`P2-01` (CLOSED)**: Verified directly on `gpu2` against immutable `freeze_manifest.json` (`tier1c_p2_01_order_reconciliation.json`): ALL **`27 / 27`** `(variable, rotation, placement)` installation orders match BOTH Round 13's `json.dumps` digest AND Round 14's `canonical_sha256` eval-curve digest (`matches_eval_curve_sha256 = true` on `27/27`).
- **`P2-02` (CLOSED)**: Exact training-only `2018–2021` membership diff between preliminary census (`354`) and production runner (`348`) archived in `tier1a_p2_02_exact_354_vs_348_membership.json` (showing the exact 6 station IDs dropped when preregistered pre-completeness report priority `SYNOP > METAR > SPECI > OTHER` selects SLP-missing aviation METAR/SPECI reports over Source 401 `OTHER` reports).
- **`P2-03` (CLOSED)**: Corrected line reference `"line 424"` -> `"line 419"` in `t50283_t50297_scheduleurm_summary.json` and documented the superseded `NOT_CHECKED` text in `tier1c_pre_discovery_rehash.txt` alongside `tier1c_pre_discovery_rehash.json`.

---

## 4. Anti-Cheating & Sealed-Scope Integrity
- Zero `val.npz` tampering, zero refitting, zero refreezing, zero repeated scoring (`1` train attempt + `1` eval attempt in 5-event hash-chained journal `465ae5cc...`).
- All other locked confirmation panels (`USGS 2023–2024`, `Hub'Eau 2023–2024`, `LamaH-CE 2016–2017`, `WebTRIS >= 2024-04-01`, `PeMS >= 2026-05-11`) remain strictly sealed (`OTHER_LOCKED_PANELS_SEALED: YES`).
