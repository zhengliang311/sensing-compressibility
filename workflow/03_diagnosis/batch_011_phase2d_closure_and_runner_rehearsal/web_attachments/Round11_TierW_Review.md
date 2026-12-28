# Round 11 Tier-W delta closure audit

```text
VERDICT: needs_revision
P0_COUNT: 0
P1_COUNT: 2
P2_COUNT: 2
PHASE2D_TIER1A_AUSTRALIA_TRAIN_ACCESS: SEALED
PHASE2D_TIER1C_AUSTRALIA_EVAL_ACCESS: SEALED
```

**Decision.** Accept the five Round 10 counterexample closures, the two prior reporting changes, the three Tier-L fixes in their tested scope, and the prospective change of spatial estimand. Retain the existing rehearsal as evidence. Two new release conditions remain open at the boundaries of the runner. A train-only release must actually exclude evaluation, and parsing must preserve the physical source fields until they have been validated. Both fixes can be demonstrated entirely on synthetic inputs.

**Scope.** [Audited code](https://github.com/zhengliang311/sensing-compressibility/commit/765c27cceb02ee813fa0f387e933b71a85b3748d) and [published handoff](https://github.com/zhengliang311/sensing-compressibility/commit/695cc448b54890debad8c77cb7b01d7326d6a2fd). This review covers `phase2d_e1_australia_v1` and unit `noaa_ghcnh_australia_e1`. No remote acquisition, real station listing, locked observation or production evaluation was used. I found no evidence of a breached seal or altered frozen result. A repository audit cannot establish the absence of all historical reads on every host.

## 1. What I verified

Both attached Markdown files and all 11 ZIP members match the pinned repository copies byte for byte. The code-to-handoff comparison contains eight evidence and documentation paths. The GitHub comparisons against `745e96da`, `80c9343b` and `54aef870` show no changed path among the declared 16 frozen Stage 3B files, the production adapter or batches 001–010. The last comparison comprises 33 paths, confined to the 11 Phase 2D implementation, test and protocol files plus batch 011. This checks the archival immutability claim by changed paths. The 497-file count comes from the dossier.

| Object | Verified SHA-256 | Basis |
|---|---|---|
| Exposure registry | `cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977` | Canonical JSON |
| Australia specification | `7eb698637c2f44df810aa3b7824a396ba63672bbbbb01e6016864c7b746cccca` | Canonical JSON, access sealed |
| Registration document | `0c878b555dce9751e6a77c4a80c51698ba6d69f8e8b5e8b0505b6e69d23d1903` | Text bytes |
| Frozen adapter | `0f894804faacfe36f8d23ed9e1ef799cb3de0316349ce5c94e000a93d449a023` | LF source |
| Production freeze | `80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde` | Binding across code and receipts |
| Physical isolation | `78a9f677fbfd212cf05034d6778b1458a1a0b577d2e0058eea0632c1e902eb13` | Recomputed canonical inner object. The outer file starts `d67c7e9e` |

The registry and specification command outputs reproduced the archived 503 and 960 bytes, respectively. The [scheduler and parity evidence](https://github.com/zhengliang311/sensing-compressibility/tree/695cc448b54890debad8c77cb7b01d7326d6a2fd/workflow/03_diagnosis/batch_011_phase2d_closure_and_runner_rehearsal/results) connects `gpu2` job `t49964` to `765c27cc`, exit 0, 642.3 s total, 630.08 s pytest and 472 passes. The production parity receipt identifies the primary freeze, 1,800 model-target pairs, zero maximum error for all five fields and zero NPZ opens. I reconciled these records. I did not rerun the remote scheduler job or load the 108 MB production suite.

**Independent Linux rehearsal.** On Linux Python 3.12.16 with PyArrow 25.0.1, 429 Phase 2D tests passed in 681.36 s and 43 Stage 3C single-shot tests passed separately in 36.67 s. Together these produced 472 passes. The scratch checkout reproduced selected pinned files using a local Git reference for the fixture. The receipt’s Python 3.10 environment and commit identity remain separate from this local replication. Under a non-root process I reproduced the readable-directory rejection, `errno=13` on an inert mode-000 directory and the absent path result. This proof concerns the specific tested paths and process.

**Local output checks.** I verified the 299-site terminal receipt and compared the complete 300-site training artifacts under mutation of hidden synthetic outcomes. Both 42,219,262-byte manifests and both 543-byte receipts were byte-identical. The local synthetic forecast digest began `3f22c7b6` and matched the evaluation and journal. It has no production significance. I verified the completed train, technical failure, logged recovery and completed score sequence, including `first_outcome_access_at < score_start == scoring_started_at <= ended_at` on success. The replay-denial test passed. The report had 108 nominal predictions, six resolved directions each for raw fields and anomalies, 38 G3 blocks in every field–rotation combination, 1,000 usable bootstrap draws and 13 effective plus two unchanged spatial deletions.

## 2. Previously requested closures

| Item | Finding |
|---|---|
| R11-P1-01 | Accept the tested alias canonicalization, date and purpose restrictions, LamaH conditional handling, dual-calendar bounds, pinned registry and per-unit, per-role journal. Keep the terminal infeasible state and stale-head rejection. |
| R11-P1-02 | The prior conflicting aliases, missing provenance keys, raw source conflicts and QC-masked disagreements now raise. Tail-coordinate validation precedes cutoff filtering. The remaining source issue below occurs before a row dictionary exists. |
| R11-P1-03 | The adverse case still fails across 108 scored targets with Path A mean log loss 0.867036. Changing the shared zero anchor for one placement raises. Budget, mask, scale and installation identity remain bound to the external freeze. |
| R11-P1-04 | At capacity 270 the cap is 189. The adverse result remains 324/3,888 false-feasible declarations (8.33%). Substituting the N=300 grid up to 210 raises. All 1,710 metadata deletions or mutations across 3 fields × 38 blocks × 15 checks raised. |
| R11-P1-05 | Accept equal rotation weighting, exact installed-loss intersections and the revised weather null within the interpretation below. Keep the unchanged conduit null for the topology question. |
| Prior P2 and Tier-L items | Retain descriptive-only Level 2 and retrieval-vintage language. The supplied POSIX proof, annual-tail cases and 15-cell spatial-deletion accounting meet the specified closure tests. The two unchanged cells contribute no independent deletion evidence. |

## 3. Scientific ruling on spatial coherence

The exact distance constraint was infeasible on the rehearsal geometry. I reconstructed 1,340 undirected edges in five bins of 268. The numbers of original nonedges inside the bin ranges were 0, 0, 0, 23 and 1,315. Even before imposing degree and connectivity constraints, an admissible final graph can therefore introduce at most 0 + 0 + 0 + 23 + 268 = **291 new edges (21.72%)**. The prior 50% threshold required 670. More draws cannot close this gap on that geometry.

All 25 registered nonspatial draws passed the 80% criterion with 95.97–98.13% replacement (mean 96.90%). I verified the per-site degree vector, component memberships and complete weight multiset in each draw. The original median edge length was 124.0 km. The mean of the 25 rewired medians was 813.7 km. Individual weighted degrees also changed.

**Claim boundary.** Use “excess coherence on the geographic network relative to a nonspatial null preserving degree, components and the global weight distribution.” The contrast combines geographic proximity with the attachment of weights to particular sites. It cannot identify a distance-independent conduit effect. High edge turnover alone provides no proof of uniform graph sampling or Markov-chain convergence. Retain the no-fallback rule and the registered unresolved status for inadequate mixing. Report raw and anomaly contrasts separately. E1 supplies one new region with three correlated fields, and its 108 targets share data and layouts.

## 4. Two release conditions for Tier 1A

### P1-A · Enforce a role-specific release before dispatch

The current sealed configuration rejects both roles. [Dispatch.verify](https://github.com/zhengliang311/sensing-compressibility/blob/695cc448b54890debad8c77cb7b01d7326d6a2fd/sensingcompress/v2/phase2d_runner.py#L86-L101) tests equality with `"sealed"`. It does not associate any other value with an allowed role. A bare edit to the JSON will first fail the existing pin, as it should. To test the proposed subsequent activation, I simulated only the access value returned by the verifier after a hypothetical reviewed re-pin. No real grant was created and neither stage ran in this test.

| Access value | Train at dispatch | Eval at dispatch | Required |
|---|---|---|---|
| `sealed` | Denied | Denied | Deny both |
| `tier1a_train_only` | Admitted | Admitted | Permit authorized train only |
| Unknown value | Admitted | Admitted | Deny both |

This is a prospective control failure. Downstream freeze, training and attestation checks still apply. Admission here does not imply any evaluation file was read. An additional problem arises if the release is implemented as two successive code or spec edits. [Frozen commitments](https://github.com/zhengliang311/sensing-compressibility/blob/695cc448b54890debad8c77cb7b01d7326d6a2fd/sensingcompress/v2/phase2d_runner.py#L465-L485) and [journal validation](https://github.com/zhengliang311/sensing-compressibility/blob/695cc448b54890debad8c77cb7b01d7326d6a2fd/sensingcompress/v2/phase2d_registry.py#L456-L473) require the same scientific commitments, code reference and environment at both stages.

**Recommended implementation.** Before acquisition, pin a single code revision that recognizes independent custodian stage grants. Keep the default sealed. Place the effective stage in a separate, externally approved grant whose digest is anchored outside the job’s own arguments. Keep the scientific pins identical through Tier 1C. Record each grant in that stage’s journal evidence. A train grant must bind release, unit, role, 2018–2021, authorized host and job, environment, source scope and expected prior journal head. Bind the final staged file manifest before training. Only an independent subsequent Tier 1B approval bound to the exact forecast, receipt and ledger may enable an evaluation grant. Missing, unknown, mismatched or expired grants fail before any stage input or journal action. Restrict rehearsal jobs to disjoint synthetic mounts and a separate journal.

[The isolation helper](https://github.com/zhengliang311/sensing-compressibility/blob/695cc448b54890debad8c77cb7b01d7326d6a2fd/sensingcompress/v2/phase2d_runner.py#L369-L425) allows an empty list. I observed `all_probed_paths_inaccessible=True`, `os_permission_denied_verified=False` and `can_read_outcomes=False` with zero probes. Make sufficient evidence a precondition of the train grant. Require the correct isolated mount namespace, an absent evaluation mount and a denied **inert** sentinel under the actual non-root training identity. Keep the readable control in synthetic tests. The helper uses a directory listing, so never point it at a real future archive.

**Exit test.** With a synthetically valid completed training freeze and attestation already present, prove that the Tier 1A grant still refuses `--role eval` before journal construction, input or directory inspection. Exercise the same decision through the CLI and the runner API. Deny empty evidence and unknown states. Demonstrate an allowed synthetic train, an externally granted synthetic evaluation on the same science pins and denial of replay.

### P1-B · Validate physical schemas before any row becomes a dictionary

[The raw reader](https://github.com/zhengliang311/sensing-compressibility/blob/695cc448b54890debad8c77cb7b01d7326d6a2fd/sensingcompress/v2/phase2d_runner.py#L166-L202) converts columns to dictionaries using `csv.DictReader` or Arrow `to_pylist()`. Two identically named fields collapse before normalization. I constructed station-year bytes with the expected digest and passed them through `_reports` including the station, timestamp, coordinates, extent checks and final alignment.

| Synthetic bytes | Reproduced result | Required behavior |
|---|---|---|
| Two `temperature` fields containing 5 and 40 in both PSV and Parquet | Aligned temperature 40 | Reject ambiguous schema |
| Conflicting duplicate `Station_ID` with the expected ID last in both formats | Accepted | Reject before mapping |
| PSV one field short, final provenance token missing | Accepted after null padding | Reject malformed width |

A correct hash identifies the bytes, including any malformed schema. It cannot establish that parsing was lossless. These fixtures demonstrate a failure mode, with no inference that any real NOAA file is defective.

**Exit test.** Validate the raw PSV header and Arrow schema for nonblank, unique column names before creating dictionaries. Preserve the registered reconciliation of distinct, co-present aliases. Validate required columns and compatible types. Use a width-checked PSV reader for every row, including annual tails. Require exact width while retaining legitimate explicit empty tokens under the existing QC rules. Test duplicate values in both orders, identical duplicates, missing and surplus tokens, valid empty tokens, good files and existing tail conflicts. Fail the extraction before publishing any forecast on ambiguous inputs.

## 5. Two narrower cautions

**P2-A · Preserve scoring chronology through failure.** In [the evaluation runner](https://github.com/zhengliang311/sensing-compressibility/blob/695cc448b54890debad8c77cb7b01d7326d6a2fd/sensingcompress/v2/phase2d_runner.py#L488-L514), `first_outcome_access_at` records the grant. The runner does not observe the first operating-system read. The successful ordering is sound. A post-score output error still leaves no durable `score_start` on the failed attempt, as Tier-L also disclosed. Persist a journal transition immediately before scoring, or retain a separate append-only stage marker tied to the attempt. Bind the output digest on completion. Test one failure before extraction and one after scoring. The absence of a completion record cannot justify an unreviewed second look. Resolve the recovery rule before Tier 1C. Any instrumentation affecting shared code belongs in the pre-training revision.

**P2-B · Verify that numerical graph support survives weighting.** [The Gaussian graph](https://github.com/zhengliang311/sensing-compressibility/blob/695cc448b54890debad8c77cb7b01d7326d6a2fd/sensingcompress/v2/phase2d_e1_harness.py#L435-L453) uses a single median bandwidth. On a deliberately uneven synthetic layout of 299 dense sites and one remote site, all eight nominal links at the remote site underflowed to zero. This was a stress case, with no evidence of an Australian failure. Compare the positive support with the intended symmetrized neighbor mask, report the minimum degree and component counts, and stop or mark the affected contrast unresolved on mismatch. Avoid data-dependent changes to the bandwidth or connectivity rule.

## 6. Narrow release checklist

1. **Before any real acquisition**, close P1-A and P1-B on one reviewed revision. Archive the role matrix, denied-path evidence, schema fixtures and unchanged scientific-file comparison. Re-run the affected offline tests and one synthetic two-stage transition. Keep Stage 3B and all historical results frozen.
2. **Only after a separate Tier 1A release**, allow the custodian on `gpu2` to enumerate the approved Australian GHCNh v1.1.0 annual partitions for 2018–2021 only. Restrict discovery to the approved years and formats, enforce the AS station key and registered geography, and exclude period-of-record files, all-year catalogues, redirects outside the scope and cross-year caches. No 2022–2024 listing, existence probe, metadata, download or mount.
3. **Before train dispatch**, reconcile the training census to all expected station-years. Record source path, retrieval vintage, bytes, SHA-256, schema, UTC extent, physical epoch, eligibility and reason for each unavailable or excluded object. Distinguish a failed transfer from a genuinely absent file. Check exact correspondence between the finalized manifest and the flat, read-only mount of regular files. Use an isolated, non-root training job with no acquisition credentials or network access to the archive.
4. **At the training decision**, treat an incomplete acquisition as a technical stop. On a complete census, fewer than 300 common eligible sites terminates E1 with `infeasibility_receipt.json`. Keep the geography and threshold. For 300 or more sites, freeze all eligible sites under the registered protocol. Archive the forecast bytes with their external digest, freeze receipt, physical-isolation evidence, input-lineage and grant digests, software/environment identifiers and journal snapshot.
5. **At Tier 1B**, independently verify those exact artifacts and the successful training history. Stop there. A valid training freeze alone does not release Tier 1C. Keep the evaluation role and all 2022–2024 discovery sealed until a distinct affirmative decision.

## 7. Reproduction

Use the accompanying checker in a clean LF checkout of the pinned handoff with the repository’s scientific dependencies, PyArrow and NetworkX. Run as an ordinary Linux user for the live inert permission test.

```bash
python Round11_TierW_Checks.py --repo . --zip round11_phase2d_closure_receipts.zip
```

The checker validates 20 pinned files, compares the ZIP if supplied, reproduces the decision counterexamples and both new P1 findings, and rebuilds the null geometry. It performs no acquisition, grant issuance or dispatch of a real stage. A successful exit reproduces the observations at this revision, including the unsafe cases. For remediation, turn the demonstrated acceptances into rejection assertions in the repository tests. The full repository rehearsal is a separate run.
