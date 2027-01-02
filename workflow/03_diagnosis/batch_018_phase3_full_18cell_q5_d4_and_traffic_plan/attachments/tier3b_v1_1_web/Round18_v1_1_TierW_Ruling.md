# Round 18 Tier-W custody ruling | WebTRIS v1.1

Issued UTC `2027-01-02T12:23:40+00:00`

**I ratify the v1.1 parser and telemetry amendment. I authorize one clean WebTRIS acquisition attempt and, only after reconciliation, one offline scoring attempt.** This grants the custodian permission to issue a new seven-field authorization once the preflight below passes. It does not itself open data access. The previous grant is spent. There is no permission to resume attempt 1, refreeze, change the science, run a second copy or retry an interrupted stage.

**Scope.** The approval applies only to `phase3_tier3_webtris_v1`, `webtris_uk_2024_04_01_to_2024_06_30`, the three frozen scales and vehicle counts per 15 minutes. The specification stays sealed. P0-05 Option 1 stands. PeMS future traffic remains sealed and deferred. Earlier decisions, including the hydrology results, retain their original scope. Phase 3 portfolio sign-off remains open. The outstanding March robustness reader issue is independent of this release.

## Evidence and commitments

I compared [the original review tree with the evidence archive](https://github.com/zhengliang311/sensing-compressibility/compare/0b7b380efc1ca39dbb26ca6e2617edd9c3a6438b...4085edf2f4a204855f52155605655c26de41bb24). The delta contains three implementation files, three test files and twelve batch 018 files. The [last commit](https://github.com/zhengliang311/sensing-compressibility/compare/2488d782ba51a87688de410568592d7155efa5b7...4085edf2f4a204855f52155605655c26de41bb24) adds only three review documents. The comparison from `8852264c` shows additions and a roadmap update, with no change to the protected historical files. Tier-L enumerated the 683 paths and ran 210 offline tests. I independently ran focused checks on pinned GitHub source and synthetic inputs. The uploaded 02d and 06 documents match their respective Git blobs byte for byte.

| Binding | Value |
|---|---|
| Authorized execution commit | `2488d782ba51a87688de410568592d7155efa5b7` |
| Evidence archive | `4085edf2f4a204855f52155605655c26de41bb24` |
| P1 correction commit | `097668c8b05020a39f49aa0e13f3a65a7d5c8a8b` |
| Custody Python, LF SHA-256 | `9211170c87421953925c35d45a8d6f47da9753d76d0ad02e1655d2b549cf125c` |
| Canonical sealed spec | `027f3db5e82fc70f384b808c0a74c72e4e3df65ce6a49430424754b9690c6224` |
| Canonical exposure registry | `cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977` |
| Frozen manifest commitment | `8feeac59433d21525e5b071487482a2b4e797484e2ec77a7bf2257e3ed435028` |
| Freeze receipt | `74edf3e4a48b05ba71e2e85ae673c6145ef30dde7a373d0f93c3358dc5485248` |
| Initial one-event head | `4ecb3d3997387e2184c2d5b2f8ed4d3677b0e04f758327afd90e96591015d2d0` |
| Previous Tier-W ruling, exact bytes | `b742e4ca933b75fd5b8c38f8e9842fd75abb609ff3b2fcf038703316090e58d4` |
| Spent grant, canonical | `9107f164b07f8df9e5ee56690cbc26b16b39957a3f1f5c3cbbf3b5a71b775b6b` |
| Reported attempt 1 two-event head, pending host check | `2309408c1a3c5c0f298f22ceaa64f50df7e14ad57c3c532e13b49587b3d18f88` |
| Amendment dossier 06, exact bytes | `cec5d812d47d4954017586287d20499c1884a7a333b7831f051a5c00e86103a8` |
| New Tier-L 02d audit, exact bytes | `8f26c9de0f22ccbdd7d0ea9184f003f3f9a6f61901977050fe105037b8c0885a` |

I recomputed the canonical spec, registry, receipt and original journal digests, excluding each self-digest where applicable. The original receipt commits to the manifest, 21 decoder artifacts and six DEV files. The packet reports 108 frozen forecasts and zero registered overlap. These are original freeze facts. The subsequent interrupted access must be recorded separately. I checked all seven old grant fields against the actual review bytes, DEV map and freeze links. I had no access to the cluster, its interrupted journal bytes, scheduler logs, original gzip, complete external manifest, binaries, DEV raw census or empirical arrays. Host facts below are attributed to the custodian. I made no provider request, issued no grant, ran no acquisition or score and changed no repository files.

## Attempt 1 and the scope of blindness

I accept the reported halt of `gpu2 t51349` as a reviewable interruption that consumed one acquisition attempt. On 2 January 2027 UTC, the freeze at 10:40:22.900678 preceded the original ruling at 11:32:54, the grant at 11:39:19.608180 and the reported start at 11:45:12. The two-event record ends at `custodian_acquire_started`. There is no reported completed acquisition, score reservation, score or analyst inspection. The host check must establish that record before any further access.

[The old implementation](https://github.com/zhengliang311/sensing-compressibility/blob/0b7b380efc1ca39dbb26ca6e2617edd9c3a6438b/sensingcompress/v2/phase3_tier3_webtris_custody.py#L855-L964) writes the CSV header, receives and deserializes a complete JSON page, then validates each row's timestamp before looking up its volume or writing a data row. A first-row failure at the stated line therefore permits zero data rows and zero programmatic outcome lookups despite wire access. The reported 120 bytes match an in-memory header-only reproduction using the same filename and columns. Size cannot independently prove row count, first-row position or lack of human access. Do not open the forensic gzip to strengthen this claim.

The old parser reproduced the reported exception on a synthetic `00:14:00` ending for slot 0. The exact private timestamp remains unknown. The DEV census is internally consistent. Both reported partitions sum to 36,268,608 rows, with 35,162,903 at offset 840, 949,007 at 899 and 156,698 earlier endings. The report covers 6,080 sites. Its zero violations describe returned rows. The nominal 63-day rectangle has 36,771,840 cells. Row count alone cannot establish complete unique coverage.

**Disclosure for Methods.** The first authorized WebTRIS acquisition stopped during timestamp validation on the first reported row, after page receipt and before any reported volume lookup or data-row write. An amendment based on the existing development archive was reviewed before a separately authorized restart using the same forecasts and decoders. Retain both attempt histories. State the final completion and scoring counts only after those events occur.

## Amendment findings

[The v1.1 diff](https://github.com/zhengliang311/sensing-compressibility/compare/097668c8b05020a39f49aa0e13f3a65a7d5c8a8b...2488d782ba51a87688de410568592d7155efa5b7) changes four custody functions, adds `_http_telemetry` and imports `signature`. The other 43 existing functions match source for source. I accept the broadened syntax and the accounting change. They leave the UTC alignment, exclusion order, support, duplicates, placement, forecast, model and scoring decisions frozen. The separate D2 change is outside the D1, D3_graph and D4_signed_readout evaluation path.

| Offline check | Independent result |
|---|---|
| Supplied slot with ending | All 86,496 offsets across 96 slots passed, including the legacy right endpoint. All 190 representable adjacent invalid pairs failed. |
| Ending alone | 289 accepted, 86,112 rejected among 86,401 second positions. Exact quarters retain the previous right-end rule. Offsets 840 and 899 are the only new ending-only inferences. |
| Shared boundaries | A supplied slot resolves the boundary. Slot 95 with midnight is the end-of-day alias. With no slot, arbitrary partial endings remain inadmissible. |
| Synthetic full local calendar | 8,736 wire rows, four excluded before volume or speed lookup, 8,732 written. The three blocks have 2,880, 2,880 and 2,972 slots. The registry accepts the archive and rejects the unfiltered extent. |
| Mock transport | Eight attempts, three retries, three parsed pages, three empty sites. Four 200 responses, one 204, one 503 and two transport errors. No live transport. |

The rule accepts seconds within the specified bin through offset 900. DEV supports the observed subset through 899. The validation rule is broader than the formats observed in DEV. Retain original in-window time labels for audit. Do not revisit dates or tune thresholds based on availability.

## Binding conditions for the single restart

1. **Preserve and link the two histories.** Retain `output/phase3_tier3_webtris_release/` permanently unchanged. Never reopen the interrupted gzip, reuse a response, edit a journal, requeue the old job or reuse the old authorization. Check a read-only copy of the two-event journal against the head above and the original grant. Retain the task exit, traceback, no-requeue and existing file metadata, access and job records. Reconfirm no analyst outcome access, no additional use, no parallel job, no score and no other overlap or alias conflict. Record the known, limited wire exposure explicitly. A discrepancy stops the release.

2. **Use a clean, separately copied root.** From the immutable HPC original, copy only `tier3a_freeze/` and its original, one-event `release_journal.json` using `rsync -a` into fresh `output/phase3_tier3_webtris_release_v1_1/`. Use independent files, no links to attempt 1. Preserve 0444 files and 0555 freeze directories. Run the host checks below on the actual execution tree. Verify the initial head, manifest, receipt, 21 artifacts, six DEV inputs, Stage 3B commitment, 108 forecasts, 728/3,105/6,080 rosters, first L2 site 7183, registered overlap and disjoint 8 km disks. No refitting or regeneration. A local journal alone cannot enforce exclusivity across copies. Maintain one append-only external record linking the old grant, two-event head, exception decision, new root, preflight, new grant, jobs and resulting heads.

3. **Issue exactly one new external seven-field grant.** Use the sealed spec's field names, `authorized=true`, the canonical spec and receipt digests above, and the complete nested `expected_dev_splits_sha256` map from the verified receipt. Set `tier1_codex_audit_sha256` to the exact 02d digest and `tier2_web_review_sha256` to SHA-256 over this entire unchanged UTF-8 Markdown file, including its final LF. The digest is supplied separately. Use the actual UTC issuance time after this ruling and successful host preflight, before new access. Keep the grant read-only outside the release root. Verify review bytes, chronology and the grant's canonical digest externally. [The release validator](https://github.com/zhengliang311/sensing-compressibility/blob/2488d782ba51a87688de410568592d7155efa5b7/sensingcompress/v2/phase3_tier3_webtris_custody.py#L756-L840) checks digest format and time syntax without establishing review identity or actual order.

4. **Run one online custodian with durable request accounting.** Use `--no-auto-requeue`. Query only the 6,080-site union once, local dates `01042024` through `30062024`, then project both smaller scales. Only the pinned, bounded transient retries of the identical page are allowed, at most five attempts total per page. No redirects, substitutions, skip-on-error, resumptions, alternate dates, provider probes or independent subpanel crawls. Before the first request, enable append-only, payload-free operational logging outside the release root. Retain site, page, attempt, UTC, status or transport error, pagination continuity and empty-response class through interruptions. Never log response bodies, excluded values or outcomes. Use external job instrumentation without changing the pinned parser, requests or scoring.

   [The aggregate counters](https://github.com/zhengliang311/sensing-compressibility/blob/2488d782ba51a87688de410568592d7155efa5b7/sensingcompress/v2/phase3_tier3_webtris_custody.py#L927-L1041) are published at the end. They cannot prove each site's page history or survive an earlier abort. `empty_204_sites` includes HTTP 204, blank 200 and parsed 200 with an empty row list. `pages_fetched_total` includes parsed empty lists. Reconcile requests against all status and transport counts. On success, requests minus retries must equal parsed pages plus 204s plus blank 200s. If the required logging is unavailable, do not start.

5. **Reconcile before scoring.** Archive only interval starts in `[2024-04-01T00:00Z, 2024-06-30T23:00Z)`. The preceding four BST positions are transient only. The complete unique grid would yield 53,090,560 scheduled cells and 24,320 discarded rows. Keep actual counts, justify differences and verify no other excluded records. Source row counts should reconcile to discarded rows plus missing-volume rows plus valid unique cells plus summed finite duplicates. Check file identities, raw hashes, acquisition marker, manifest, masks, shared values and roster order. Preserve the original duplicate rule. Keep incidental in-window speed sealed and unused. No outcome inspection by analysts.

6. **Run one offline scorer only after all gates pass.** Use the identical grant, unchanged new journal, immutable inputs, persistent score reservation, network isolation and no automatic requeue. Preserve the five events from original freeze through acquisition start and completion, scorer start and completion. Archive full evaluation, summary and custody hashes. Record the aborted two-event history separately. Any failure, unresolved mismatch or interruption stops the release for review. No other retry, rerun, rescoring, threshold change or tuning is authorized.

## Portfolio adjudication

### P1-01 | Code closed, empirical attribution limited

Both original synthetic chains produced exactly 0.0 first-row change and zero warnings. The [new solver](https://github.com/zhengliang311/sensing-compressibility/blob/097668c8b05020a39f49aa0e13f3a65a7d5c8a8b/sensingcompress/v2/phase3_d4_scalable.py#L314-L494) handles weak components using the observed anchors and validates gains, predictions and residuals through recovery. The separate P2 parity exception remains. I measured an absolute difference of about 1.0685 × 10⁻¹² at a value of 2.36981, consistent with Tier-L's 1.0671 × 10⁻¹². Do not claim universal 10⁻¹² absolute agreement. This is a small floating-point difference with no demonstrated effect on the frozen evaluation.

The reported EEA L2 r2 first-budget change from 185.8706 to 185.8693 is −0.0013, about −0.00070%. Standardized RMSE remains 23.8641 versus 4.2697 for D1. That strongly disfavors the repaired failure as the main explanation. The reported NO0103A peak of 4,197.4 µg/m³ at +73.6 standard deviations is a plausible contributor. Neither physical authenticity nor causal propagation follows from aggregate RMSE. Before making that claim, document provider quality flags, station role and observation mask at the relevant budgets, and the time- and target-specific contribution to the excess squared error. Retain before/after records and reconcile all affected D2 panels before portfolio closure.

### P1-02 | Specific regressions repaired, source identity still open

I reproduced rejection of slots 96 and −1, missing sites, wrong-window reports, conflicting single-column identities and ambiguous matches. A genuine blank remained missing. EPA required the annual files even under opt-in, enforced the default roster and distinguished an absent station from a matched station with blank readings.

**A two-site counterexample still violates the original source-identity requirement.** The [legacy producer](https://github.com/zhengliang311/sensing-compressibility/blob/2488d782ba51a87688de410568592d7155efa5b7/scripts/revision/webtris_12week_cache.py#L306-L334) writes the requested ID into `site_id`. The [robustness reader](https://github.com/zhengliang311/sensing-compressibility/blob/2488d782ba51a87688de410568592d7155efa5b7/scripts/v2/materialize_phase3_robustness_windows.py#L300-L376) prefers that local tag even when a provider `Site ID` is also present.

| Synthetic file | Provider Site ID | Local site_id | Accepted slot 4 |
|---|---:|---:|---:|
| site_11_mock.csv | 22 | 11 | 17 |
| site_22_target.csv | 22 | 22 | 17 |

The reader returned both sites as matched, no absent sites and two values of 17. Provider 11 had no source row. This is a reproducible code defect with unknown historical incidence. I therefore withhold P1-02 closure. The [strict custodian](https://github.com/zhengliang311/sensing-compressibility/blob/2488d782ba51a87688de410568592d7155efa5b7/sensingcompress/v2/phase3_tier3_webtris_custody.py#L888-L918) separately rejected the conflicting provider ID in my replay. This finding does not block the authorized restart.

**Targeted correction.** In a separate robustness revision, require every supplied identity column to match the requested site. Retain single-column compatibility and record the basis of identity when only a local tag exists. The enclosed proposed patch applies to the robustness reader and its tests only. I checked application and ran its eight focused cases with a small offline test harness. The pinned reader passed four, the draft passed eight, and both single-column blank controls passed. I did not apply the patch to the repository or rerun the full suite against it. Keep this patch out of the authorized execution checkout.

For the March archive, compare provider and local IDs across all accepted sources, verify dates, coverage and page completion, then reconcile site counts, masks and provenance against the stored arrays. Rebuild only demonstrably affected robustness derivatives under new hashes. The reported 101/101 files present justify “101 sites with zero finite March observations and files reported present.” One matching blank row in a 192-slot synthetic window passed the revised reader. File presence alone cannot identify outages, incomplete reporting or retirement. Apply the same distinction to the 18-window audit and to inactive EPA and EEA monitors. Preserve `robustness_only` status.

## Reproduction and host use

The previous checker pins earlier source bytes. Use the companion checker below with Python 3.10+, NumPy and Europe/London time zone data. Its optional P1 diagnostics require SciPy and pandas 2+. A successful diagnostic run means the checks reproduced the stated findings, including the known roster counterexample. It cannot issue a grant. The host branch was exercised with synthetic fixtures only. Real host checks remain mandatory.

| Companion file | SHA-256 |
|---|---|
| Round18_v1_1_Checks.py | `275edb2293589845d312a6b895bad8f65ddf1960d141f2a61161126fdff6c005` |
| Round18_v1_1_Verified.json | `5f65f9ab711950a122298f1a8a98dd2d49b921fa0698237f871784d4cbac8058` |
| Round18_P1_02_Robustness.patch | `baa4fd354ce58b1ca84c18025700b023b829077e61909de947255ea53599422f` |

For review reproduction, use the archive checkout and the original custody source from `0b7b380e`. For the custodian, use the execution checkout and pass the separately staged 02d file from `4085edf2`. All documents and preflight outputs stay outside the new release root. Replace the shell variables with actual local paths. Supply the new ruling digest independently from the review response.

```bash
python3 -B Round18_v1_1_Checks.py "$ARCHIVE" --p1-probes --prior-custody "$OLD_CUSTODY"

# Host preflight before issuing any grant
host_check=(python3 -B Round18_v1_1_Checks.py "$EXECUTION" --audit "$AUDIT_02D"
  --aborted-journal "$ABORTED_JOURNAL_SNAPSHOT"
  --freeze-root "$EXECUTION/output/phase3_tier3_webtris_release_v1_1"
  --dev-root "$DEV_SPLITS")
"${host_check[@]}"

# Only after successful preflight and actual external issuance, still before access
"${host_check[@]}" --grant "$FRESH_GRANT" --review "$RULING" --review-sha256 "$EXPECTED_DIGEST"
```

Keep both check outputs and the actual issue time. The checker verifies named byte commitments and the supplied journal snapshot. It cannot establish exclusive host access, the truth of file provenance, the order of external actions or the absence of unlogged activity. The custodian is accountable for those facts.

```text
TIER3B_V1_1_AMENDMENT_VERIFIED: YES
TIER3B_CLEAN_RESTART_AUTHORIZATION: AUTHORIZED
P1_01_CODE_CLOSED: YES
P1_02_CODE_CLOSED: NO
VERDICT: targeted_fixes_recommended
```
