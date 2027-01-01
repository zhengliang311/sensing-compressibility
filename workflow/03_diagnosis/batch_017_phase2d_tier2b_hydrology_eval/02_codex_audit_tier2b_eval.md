# Round 17 Tier-L Independent Forensic Audit

**Verdict — FAIL.** The scientific implementation, scoring journal and numerical results reconcile. However, the remote acquisition records establish a material departure from the single-acquisition authorization.

The audit was read-only. No repository files, custody artifacts or scheduler tasks were modified.

## 1. Open findings

### P0-01 — Repeated acquisition under a single-acquisition authorization

**Blocking custody violation.** `Round16_TierW_Ruling.md`, lines 3, 96 and 99, authorizes one acquisition, requires USGS extraction once and requires review following acquisition failure.

`post_eval_custody_receipt.json.scheduleurm_tasks` and the independent Scheduleurm queue establish the following history.

| Task | UTC start | Disposition |
|---|---|---|
| t51244 | 08:08:40 | Failed, exit 1 |
| t51245 | 08:13:44 | Cancelled |
| t51246 | 08:56:46 | Completed, exit 0 |
| t51247 | 10:16:46 | Scoring completed, exit 0 |

I independently examined the existing gpu2 request ledgers and task logs.

| Provider | t51245 | t51246 | Finding |
|---|---:|---:|---|
| USGS | 272 successful batches covering 2,720 gauges | 173 covering 7,780 | All 2,720 earlier gauges requested again |
| Hub’Eau | 2,273 successful requests | 2,273 successful requests | All URLs and response hashes identical |
| LamaH-CE | 874 members extracted | 874 members extracted | Same archive digest |

The USGS ledger contains 445 HTTP 200 responses and nine HTTP 429 responses. The t51246 log explicitly records `cached=0, remaining=7780`.

The deployed `run_tier2b_stage1_custodian.py:1262` assigns `single_logical_extraction=True` unconditionally. The final 173 successful batches therefore establish completion of the final extraction but cannot establish a single acquisition across the release.

No intervening authorization or custody-review disposition was located. The repeated USGS requests used different batch boundaries, preventing direct response-hash equivalence verification.

**Required disposition:** Return the preserved acquisition history to Tier-W for explicit custody adjudication. Preserve the committed evaluation without reacquisition or rescoring.

### P1-01 — LamaH original QC flag substitution

`Round16_TierW_Ruling.md:98` requires explicit binary `qceq` and `qcol`.

The deployed custodian script at lines 257–268 converts a blank flag to zero when the flow is invalid. The ledger confirms 1,040 such `qcol` substitutions, corresponding exactly to 1,040 missing-flow sentinels.

The pinned normalizer excludes these invalid observations before scoring. **No valid-flow numerical impact is evident.** Nevertheless, the staged zero differs from the original absent flag and requires explicit custody disposition.

### P2 findings

**NONE.**

## 2. Immutable implementation and custody verification

| Check | Result |
|---|---|
| Scientific diff against `5d82fe94` | **PASS — 0 bytes** |
| Historical tracked evidence | **PASS** |
| Round 16 authorization SHA-256 | **PASS**, exact match |
| Sealed configuration | **PASS**, `access="sealed"` |
| `check-spec` | **PASS**, exit 0 |
| `check-registry-bindings` | **PASS**, exit 0 |
| t51243 external rehash receipt | **PASS**, exit 0, 14 source files, both external rehash flags true |
| Manifest and acquisition receipt | **PASS**, canonical bytes and both prohibited-field checks |
| Grant, authority and attestation | **PASS**, exact canonical digests |
| Journal replay | **PASS**, production class and independent predecessor recomputation |
| Lossless evaluation | **PASS**, 16,159,947 bytes |

Batches 001–015 have zero tracked differences against the scientific pin. Batch 016 comprises 27 subsequent evidence additions. All 16 tracked batches match `e91199f5`. Thirteen untracked historical workflow sidecars and prompts remain outside that comparison.

### Canonical digest reconciliation

| Artifact | Verified SHA-256 prefix |
|---|---|
| Authorization ruling | `9fc72c10ed10c52a` |
| Evaluation manifest | `dae7809a8739a474` |
| Acquisition receipt | `a9cc45f9f247f35a` |
| Evaluation authority | `022c72cf35ed063e` |
| Evaluation grant | `0c738ea19c7d9e78` |
| Pre-score attestation | `a729e51ae01a859a` |
| Evaluation summary | `d7e29aa3a0cc5471` |
| Full evaluation | `119815e4eaa34b5c` |

All complete digests matched their corresponding commitments.

## 3. Stage 1 final acquisition reconciliation

The final manifest and receipt reconcile across all five frozen rosters, observation commitments, provider snapshots and station statuses. Both `assert_no_degimpact_anywhere` calls passed. Synthetic data, broad discovery, replacement stations and recorded final transfer failures are absent.

| Panel | Genuine absence | Fraction |
|---|---:|---:|
| CONUS | 116/7,780 | 1.491% |
| Hub’Eau | 196/2,273 | 8.623% |
| Mississippi | 37/2,508 | 1.475% |
| HUC-05 | 6/617 | 0.972% |
| LamaH-CE | 0/874 | 0% |

- **LamaH-CE:** 874/874 authorized members, zero recorded out-of-window payload decodes and exact selected-member map digest `e003bc23…`.
- **Hub’Eau:** 1,477,622 revisioned rows. Qualification counts reconcile to 1,111,216 Bonne, 148,089 Douteuse, 202,966 Non qualifiée and 15,351 null.
- **USGS:** 5,540,334 revisioned rows, 173 final CSV batches and zero fallbacks. All recorded timestamps underwent the specified space-to-`T` normalization. Nested consistency passed for 2,508 shared gauges and 5,528,420 unique valid gauge-days.

Both providers’ revision maxima precede their respective snapshot timestamps.

## 4. Journal and exact UTC chronology

The production `Tier2ReleaseJournal.snapshot()` replay and independent canonical reconstruction agree.

```text
ready        325d42aa…
completed    68ee1592…
ready        49ca8b50…
score_start  a91ad93a…
completed    36fdaef3…
```

Exactly one freeze attempt and one scoring attempt occurred, with zero scorer retries or recoveries.

| Event | UTC |
|---|---|
| Freeze committed | 2026-12-31 15:58:27.587657 |
| Authorization issued | 2027-01-01 00:51:01.000000 |
| First custodian access | 2027-01-01 08:08:42.393984 |
| Acquisition completed | 2027-01-01 10:07:51.075263 |
| Grant issued | 2027-01-01 10:13:17.606095 |
| Attestation | 2027-01-01 10:13:17.628278 |
| First scorer access | 2027-01-01 10:16:50.911010 |
| Score started | 2027-01-01 10:26:46.769721 |
| Evaluation ended | 2027-01-01 11:01:12.847240 |
| Grant expiry | 2027-01-05 10:13:17.606095 |

**All ten chronology conditions pass.** The external rehash finished 894.393984 seconds before first custodian access.

## 5. Full lossless scientific reconciliation

The independently reconstructed compact summary matched its canonical bytes exactly across **50,052 scalar values**, including **23,333 paired-QC values**. All nine evaluation-derived endpoint verdicts in the post-evaluation receipt matched. That receipt binds the detailed metrics through the evaluation and summary digests.

### Level 1 — Failed primary confirmation

| Panel | Path A JLL | Constant-fraction null | Size-only null | Passed |
|---|---:|---:|---:|---|
| Equal-parent | 2.1174 | 1.4594 | 2.9787 | No |
| CONUS | 1.1327 | 1.3904 | 3.3308 | Yes |
| Hub’Eau | 3.1020 | 1.5283 | 2.6267 | No |
| Mississippi | 1.3683 | 1.8151 | 2.6593 | Yes |
| HUC-05 | 1.4726 | 2.2738 | 2.1128 | Yes |
| LamaH-CE | 1.2529 | 2.1189 | 1.9656 | Yes |

Equal-parent adequacy is true and replication is false. JLL differences are +0.6580 and −0.8613. Brier scores reconcile to 0.3374 versus 0.3723 and 0.6741.

CONUS passes 18/18 deletions. LamaH passes 23/24, with one unusable deletion. Hub’Eau scores 24/36 targets, with inadequate rotation 1 and event log loss 2.8245.

### M2 — Failed directed mechanism

CONUS topology fails with spatial Q1 of 0.1040, R1 mean 0.1611 and empirical \(p=0.6538\).

Physical NRMSE is 0.2744, improving over all six controls by 2.11%–90.09%, with 993–1,000 favorable draws per 1,000. Standardized NRMSE is 386.6292, deteriorating by 26.58% against common mode and 1.53% against reversed direction.

The stated 305–399 range excludes the installed-physical-mean comparator, whose standardized NRMSE is 18,106.5798.

Mississippi, HUC-05 and LamaH pass topology at \(p=1/26\) while failing prediction. HUC-05 also passes the two-bin comparison. Hub’Eau remains unrouted. Causal propagation remains `not_identified`.

### G3 — Failed decision sufficiency

Joint status is `infeasible_comparator`. Both success gains are null.

| Panel | Rotation 0 Option B false-feasible rate |
|---|---:|
| CONUS | 348/672 = 51.79% |
| Hub’Eau | 96/168 = 57.14% |
| Mississippi | 353/648 = 54.48% |
| HUC-05 | 244/816 = 29.90% |
| LamaH-CE | 38/720 = 5.28% |

Hub’Eau Option B and calibrated LW agree exactly, including the 51.12% false-abstention rate. LamaH rotation 1 Option B is feasible at 19/696 = 2.73%, while the comparator remains infeasible.

### Paired clean-QC sensitivity

All five paired records reconcile exactly. The three USGS panels and LamaH retain Level-1 passage with 36/36 scored targets each. Hub’Eau Bonne-only sensitivity has insufficient support and 0/36 scored targets. No paired result reverses either confirmatory M2 or G3 conclusion.

## 6. Stopping rule and disposition

**Tier 3 remains deferred and sealed.** No WebTRIS access from 2024-04-01 or PeMS access from 2026-05-11, or corresponding modification, was evidenced in the inspected registry, Git changes, scheduler records, acquisition ledgers, staging inventory or evaluation.

**Tier-W custody review is required before manuscript handoff.** The scientific readout is internally consistent and its negative outcomes must remain preserved. The unresolved acquisition authorization prevents unconditional transition to `paper-writing-relay`. No additional scoring or traffic evaluation is warranted.

### Evidence limitations

The audit verified existing records, deployed custodian logic and remote request metadata. It did not independently download raw provider observations, compare fresh USGS JSON responses, rerun scoring or reconstruct unlogged host activity.

```text
TIER1_EVAL_VERDICT: FAIL
OPEN_P0_COUNT: 1
OPEN_P1_COUNT: 1
OPEN_P2_COUNT: 0
```