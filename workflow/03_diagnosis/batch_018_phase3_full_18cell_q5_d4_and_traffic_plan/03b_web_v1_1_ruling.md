06_tier3b_interruption_and_v1_1_amendment.md文档02d_codex_v1_1_and_p1_closure_audit.md文档

[Repository Context: Repo: [https://github.com/zhengliang311/sensing-compressibility](https://github.com/zhengliang311/sensing-compressibility) | branch: main | commit: 4085edf2f4a204855f52155605655c26de41bb24 | verified: https://github.com/zhengliang311/sensing-compressibility/commit/4085edf2f4a204855f52155605655c26de41bb24]

[Phase 3 — Round 18 Custody Review: Interrupted Tier 3B Attempt #1 (Zero-Row Site-1 Upstream Syntax Crash), Narrow Syntactic Amendment v1.1 & P1-01/P1-02 Closure]

Repository: https://github.com/zhengliang311/sensing-compressibility (branch: main, pushed commit: 4085edf2f4a204855f52155605655c26de41bb24; code HEAD 2488d782ba51a87688de410568592d7155efa5b7).
Zero diff bytes across all 683 frozen baseline files (8852264c) and zero diff bytes in configs/phase3_tier3_webtris_spec.json (canonical spec_sha256 remains 027f3db5e82fc70f384b808c0a74c72e4e3df65ce6a49430424754b9690c6224, access="sealed"). Tier-L Read-Only Codex audit (02d_codex_v1_1_and_p1_closure_audit.md, SHA-256 8f26c9de0f22ccbdd7d0ea9184f003f3f9a6f61901977050fe105037b8c0885a) returned PASS_NO_P0 (P0=0, P1=0, 210/210 offline Phase 3 tests passed).

Per your binding Condition #3/#5 ("Any failed condition or interrupted stage stops the release for review"), we halted immediately without retrying or modifying the aborted directory and submit this concise custody review requesting your ruling on 3 items (reply strictly in English):

1. **Forensic Review of Aborted Attempt #1 (`t51349` on `gpu2`) & Public DEV Census**:
   - After `Round18_TierW_Checks.py --freeze-root ... --dev-root ...` passed `exit 0` on `gpu2` and grant `9107f164...` was issued at `2027-01-02T11:39:19Z`, `t51349` (`--no-auto-requeue`) aborted on Row 1 of Site #1 (`site_7183`) inside `_interval(row)` with `ValueError: Off-grid Time Period Ending` BEFORE `Total Volume` lookup and BEFORE `writer.writerow()`.
   - Forensic directory `output/phase3_tier3_webtris_release/` on `gpu2` remains completely untouched (`release_journal.json` has 2 events ending in `custodian_acquire_started`, `journal_sha256 = 2309408c...`; `tier3b_eval_raw/` contains only `120`-byte header-only `site_7183.csv.gz` never opened; `tier3a_freeze/` `74edf3e4...` untouched `0o444`/`0o555`).
   - A full read-only census across ALL `6,080/6,080` frozen sites (`36,268,608` rows) in our public DEV archive (`2024-01-01..2024-03-03`) confirmed: 100.000% of rows (`36,268,608/36,268,608`, `outside_slot_bin_count = 0`) have `Time Interval` in `0..95` and inclusive `Time Period Ending` (`HH:MM:00` or `HH:MM:59`) with `delta = end_sec - 900*slot` in `[0, 899]` (predominantly `:14:00` 840s and `:14:59` 899s, plus truncated partial-bin endings such as `:58:00` / `:43:00`).

2. **Ratification of Narrow Syntactic Amendment `v1.1` (`2488d782`) & Clean Single-Shot Restart Protocol**:
   - `phase3_tier3_webtris_custody.py` (new LF SHA-256 `9211170c87421953925c35d45a8d6f47da9753d76d0ad02e1655d2b549cf125c`): strictly syntactic `_interval()` bin containment (`0 <= end_sec - 900*slot <= 900`, exhaustively verified by Codex across all 86,496 slot/ending combinations and 86,401 ending-only seconds) + Condition #3 aggregate request telemetry in `custody_audit.json` (zero response bodies, zero excluded-row values). All 43 other functions, BST pre-parse discard, 8,732-slot calendar, placements, decoders, and scoring are untouched.
   - Proposed clean restart: preserve `output/phase3_tier3_webtris_release/` permanently untouched as aborted attempt #1 record; populate fresh `output/phase3_tier3_webtris_release_v1_1/` on `gpu2` via `rsync -a` of the **EXACT SAME immutable HPC `tier3a_freeze/` (`74edf3e4...`, `8feeac59...`, 21/21 decoders) and original 1-event `release_journal.json` (`4ecb3d39...`)** (ZERO refreeze); rehash all 21 binaries + 6 DEV splits + manifest + initial head on `gpu2`; issue a fresh timestamped 7-field grant JSON referencing `tier1_codex_audit_sha256 = 8f26c9de0f22ccbdd7d0ea9184f003f3f9a6f61901977050fe105037b8c0885a` and the exact SHA-256 of your new `v1.1` ruling; run single-shot `acquire` -> audit -> offline `score` (`--no-auto-requeue`).
   - Confirm whether you ratify Amendment `v1.1` and authorize this clean single-shot restart (and provide the exact SHA-256 of your ruling document to bind into `tier2_web_review_sha256`).

3. **Confirmation of `P1-01` & `P1-02` Code Closure (`097668c8`) + Empirical Findings**:
   - Confirm `P1-01` (`0.0` prefix change on both Tier-W chains; `eea_europe_L2 r2` reconciled `185.8706 -> 185.8693`, `std=23.86` vs `D1 4.27`, verified physical sensitivity to `NO0103A` `4,197.4 ug/m3` `+73.6σ` validation spike rather than solver blow-up) and `P1-02` (all 3 WebTRIS probes rejected; EPA strict roster/archive enforced; HPC audit confirmed `101/101` WebTRIS March zero-obs sites have raw files on disk — genuine outages).

Please end with this exact verbatim decision block:
```text
TIER3B_V1_1_AMENDMENT_VERIFIED: <YES | NO>
TIER3B_CLEAN_RESTART_AUTHORIZATION: <AUTHORIZED | HELD>
P1_01_CODE_CLOSED: <YES | NO>
P1_02_CODE_CLOSED: <YES | NO>
VERDICT: <milestone_passed | targeted_fixes_recommended | needs_revision>
```

# Round 18 — Tier-W Custody Adjudication

**I ratify Amendment v1.1 and authorize one clean Tier 3B WebTRIS restart, subject to the binding custody conditions below.** No Tier 3A refreeze is required.

P1-01 is closed. P1-02 requires one additional targeted correction following an independently reproduced source-identity counterexample. This finding is confined to the robustness materializer and does not block Tier 3B.

## 1. Formal ruling and authorization digest

**Binding ruling:** Round18_v1_1_TierW_Ruling.md

Use the following exact SHA-256 of the unchanged Markdown document for tier2_web_review_sha256.

纯文本

`aa86fb7731a607d6aa627758a0f1e89ef374f534a384002b31b4ac5778e5dc82`

The ruling was issued at 2027-01-02T12:23:40+00:00.

Supporting deliverables include:

- Round18_v1_1_Checks.py — executable independent verification and updated host preflight.
- Round18_v1_1_Verified.json — machine-readable verification results.
- Round18_P1_02_Robustness.patch — proposed isolated correction and regression tests.

## 2. Interrupted attempt #1 — Accepted

I accept t51349 as a legitimate, interrupted acquisition eligible for exceptional restart.

| Verification | Independent finding |
| --- | --- |
| Original grant 9107f164… | Canonical digest and all seven fields verified |
| Previous Tier-W ruling | Exact bytes verified |
| Original freeze receipt | Canonical digest verified |
| Original one-event journal | Canonical digest verified |
| Reported parser exception | Reproduced using synthetic 00:14:00 |
| Header-only gzip | Independently reproduced at exactly 120 bytes |
| DEV census | Both reported frequency partitions sum to 36,268,608 |
| Interrupted journal 2309408c… | Custodian-attested, pending host rehash |

The original implementation establishes that timestamp validation precedes volume lookup and data-row writing.

One important distinction must remain in the permanent custody record. The HTTP response was received and deserialized before the exception. Consequently, this was an **interrupted acquisition with reported zero outcome lookups, zero data rows written and zero scoring**, rather than an absence of wire access.

The 120-byte reproduction supports the forensic account. It cannot independently establish the contents of the original file or absence of human inspection. Preserve the aborted directory without reopening its gzip.

## 3. Amendment v1.1 — Ratified

I independently examined the [pinned implementation changes](https://github.com/zhengliang311/sensing-compressibility/compare/097668c8b05020a39f49aa0e13f3a65a7d5c8a8b...2488d782ba51a87688de410568592d7155efa5b7).

Exactly four existing custody functions changed, one helper was added, and the remaining 43 functions retain identical source.

| Independent offline verification | Result |
| --- | --- |
| Valid slot/ending combinations | 86,496/86,496 |
| Adjacent invalid combinations rejected | 190/190 |
| Ending-only positions examined | 86,401/86,401 |
| Synthetic wire rows | 8,736 |
| BST rows discarded before payload lookup | 4 |
| Retained UTC intervals | 8,732 |
| Operational blocks | 2,880 + 2,880 + 2,972 |
| Synthetic HTTP attempts / retries | 8 / 3 |
| Frozen scientific specification | Unchanged |
| P0-05 Option 1 | Reaffirmed |

The custody source digest independently matches 9211170c87421953925c35d45a8d6f47da9753d76d0ad02e1655d2b549cf125c.

The parser amendment is scientifically admissible. It preserves interval assignment, UTC boundaries, exclusion order, placements, forecasts, decoder selection and scoring.

Tier-L's 210/210 result is accepted as its reported full-suite execution. My independent execution covered the focused checks documented in the accompanying JSON.

## 4. Clean restart — Binding conditions

The following conditions govern the renewed authorization.

1. **Preserve attempt #1 permanently.** Its grant is spent. Verify its two-event journal using a read-only snapshot. Preserve the scheduler records, traceback and existing forensic metadata.
2. **Stage the original immutable freeze.** Use the proposed fresh phase3_tier3_webtris_release_v1_1/ directory, copied independently from the original HPC Tier 3A archive. No refreeze, journal editing, shared hard links or acquisition-cache reuse.
3. **Run the updated host preflight.** Verify all 21 artifacts, six DEV inputs, the manifest, receipt, initial head, forecast inventory, rosters and POSIX seals. The previous checker pins earlier implementation bytes. Use the new checker supplied above.
4. **Issue one fresh seven-field external grant.** Bind the verified 02d digest, the new ruling digest and the original immutable commitments. Record the actual subsequent UTC issuance time and canonical grant digest. Maintain an external record linking both acquisition histories.
5. **Execute one custodian and reconcile before scoring.** Preserve --no-auto-requeue, the original retry policy and the 6,080-site union. Retain payload-free request metadata that survives interruptions. Reconcile source identities, pagination, exclusions, missingness, duplicates, masks and shared-panel values.
6. **Execute one isolated offline scorer.** Preserve the same grant, persistent score reservation, five-event journal, complete evaluation and summary hashes. Any further interruption or unresolved discrepancy stops the release for review.

**Telemetry qualification.** The new aggregate counters are useful, but they are published only at acquisition completion. Additionally, empty_204_sites combines HTTP 204, blank HTTP 200 and empty parsed responses. Maintain the separate operational request record required by the previous ruling. If this logging is unavailable, do not initiate acquisition.

PeMS future traffic remains sealed and deferred.

## 5. P1 closure adjudication

### P1-01 — CLOSED

Both original numerical failures are resolved in my independent execution.

| Synthetic chain | Previous prefix change | Updated |
| --- | --- | --- |
| [1e-10, 1e-12, 1.0] | 99,079.29 | **0.0** |
| [1.0, 1e-14, 1.0] | 1.0294 | **0.0** |

I also reproduced the remaining P2 floating-point parity exception at approximately 1.0685e-12. It does not undermine the P1 closure or frozen Tier 3B evaluation.

The reported EEA r2 correction of 185.8706 → 185.8693 represents approximately **−0.00070%**. This strongly disfavors the repaired numerical defect as the principal explanation for the high RMSE.

The NO0103A extreme is a plausible contributor. Before claiming verified physical propagation, establish its provider quality flags, retained-site status and contribution to the excess squared error. The aggregate rescore alone cannot establish that causal attribution.

### P1-02 — ONE RESIDUAL CODE DEFECT

The original missing-report, wrong-window, invalid-slot, ambiguous-file and EPA roster probes now pass.

However, I independently reproduced another violation of the original source-identity requirement.

The [legacy downloader](https://github.com/zhengliang311/sensing-compressibility/blob/2488d782ba51a87688de410568592d7155efa5b7/scripts/revision/webtris_12week_cache.py#L306-L334) inserts the requested identifier into site_id. The [updated robustness reader](https://github.com/zhengliang311/sensing-compressibility/blob/2488d782ba51a87688de410568592d7155efa5b7/scripts/v2/materialize_phase3_robustness_windows.py#L300-L376) prioritizes this field even when the provider's Site ID is present.

My synthetic counterexample produced the following result.

| Source file | Provider Site ID | Local site_id | Accepted value |
| --- | --- | --- | --- |
| site_11_mock.csv | 22 | 11 | 17 |
| site_22_target.csv | 22 | 22 | 17 |

The reader reported both sites as matched and zero absent sites. Provider site 11 had no corresponding observation.

This is a genuine source-identity defect with unknown empirical incidence.

The enclosed proposed patch requires every supplied identity column to agree with the frozen site.

| Focused regression cases | Passed |
| --- | --- |
| Pinned implementation | 4/8 |
| Proposed correction | **8/8** |

I verified the patch on a scratch copy. It has not been applied to the repository or subjected to the complete Phase 3 test suite.

**Keep this correction outside the authorized Tier 3B execution checkout.** The strict custodian independently rejected the conflicting provider ID in my replay.

### Empirical missingness qualification

The reported 101/101 March files present establishes a useful source-existence check. It does not establish 101 genuine physical sensor outages.

The defensible description is:

> All 101 zero-observation stations had corresponding source files reported present.

Before portfolio sign-off, reconcile provider identifiers, in-window coverage, pagination completeness and stored masks. Apply the same evidentiary discipline to EPA and EEA retirement claims. Rebuild only affected robustness derivatives.

## 6. Final disposition

The v1.1 custody milestone passes independently of the remaining portfolio correction. Overall Phase 3 code_stage_complete remains open.

I have not accessed the external HPC filesystem, evaluation payloads or provider endpoints, issued the new custodian grant, or executed acquisition or scoring. The authorization becomes operational upon successful completion of the prescribed host checks.

纯文本

`TIER3B_V1_1_AMENDMENT_VERIFIED: YES
TIER3B_CLEAN_RESTART_AUTHORIZATION: AUTHORIZED
P1_01_CODE_CLOSED: YES
P1_02_CODE_CLOSED: NO
VERDICT: targeted_fixes_recommended`

Round18_v1_1_TierW_Ruling.mdRound18_v1_1_Checks.pyRound18_v1_1_Verified.jsonRound18_P1_02_Robustness.patch

ChatGPT 可能会出错。请核查重要信息。
