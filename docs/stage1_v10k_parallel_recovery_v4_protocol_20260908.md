# Stage 1 V10k parallel recovery protocol, 2026-09-08

Document class: internal reproducibility and execution record; exclude from all
manuscript, Supplementary Information, cover-letter, figure and table exports.

## Scope

This protocol resolves one parallel-v3 state in which a single-use transition
claim was durably created, but the subsequent CPU-stability check stopped the
request before a launch intent or scientific process existed.  It does not
reinterpret the request as a completed or failed scientific experiment.  The
consumed `recert_r2` identity remains immutable and permanently non-reusable.

The only permitted scientific replacement is
`all4_w10_07500000_07750000_recert_r3` over `[0.75, 0.775]`, with explicit
lineage to the consumed r2 prefix, run and transition.  The numerical and
resource specification remains 12 CPUs, 64 GiB, 24 h, 82,800 s watchdog,
300 s heartbeat, solver tolerance `1e-9` and maximum relative residual
`1e-7`.

## Immutable inputs

- Base 20-row batch:
  `configs/stage1_v10k_parallel_batch_20260901.csv`, SHA-256
  `42787f0051b204355e8fc87db6c4bdf0fe8831222031f3b58a331656256ae632`.
- Claim-only reconciliation ledger:
  `logs/stage1_v10k_claim_only_reconciliation_all4_w10_07500000_07750000_recert_r2_v1.json`,
  SHA-256
  `bc77eced7d85ea22ad12e02adefd3e9178a8ca4f21e0b7c11094926413b1d33e`.
- Recovery amendment:
  `configs/stage1_v10k_parallel_recovery_amendment_20260908.json`, SHA-256
  `e42fe942dfa40bd61d404050e34bb41edb9e2047d2115bdb2a0e7d8a755e4e6f`.
- Consumed claim and prefix-index SHA-256:
  `c5658c876e3f8197b69ad557196d796ea9498071d0262a2dc12c98033cd03208`.

None of these objects may be edited, replaced, removed or treated as an
instruction to reconstruct missing remote state.

## Effective dependency graph

The base CSV remains byte-identical.  The amendment constructs the effective
graph only in memory:

1. logical sequence 5 changes from the consumed slot-2 r2 identity to the r3
   replacement while retaining the same parent, interval, numerical settings,
   resource settings and slot-1 first-heartbeat dependency;
2. logical sequence 6 depends on r3 terminal scientific success plus the
   shared-boundary review;
3. logical sequence 7 depends on the first valid r3 heartbeat;
4. the three-pilot terminal release uses slot1-r2, slot2-r3 and slot3-r2.

The consumed r2 record belongs only to `consumed_pre_intent_claims`.  It is not
a member of the scientific `runs` map, does not increase the active count and
cannot satisfy a first-heartbeat, terminal-success, sibling or pilot-release
dependency.

## Claim-aware classification

Every fresh evidence collection independently enumerates transition claims,
prefix indexes and launch intents.  Each object is classified as exactly one
of:

- `closed_intent_claim_bijection`;
- `certified_pre_intent_claim_consumed`;
- `unresolved_claim_without_intent`;
- `orphan_prefix_index`;
- `claim_index_identity_mismatch`.

Only the exact r2 claim/index pair covered by the immutable reconciliation
ledger may receive the second classification.  Any hash, path, payload,
process, queue, lock or result-state difference restores an ambiguous state and
blocks every transition.

## One-shot recovery sequence

1. Verify the canonical D-drive cwd and Git root and all fixed local hashes.
2. Collect a fresh, read-only GPU2-to-HPC snapshot, including two independent
   identity samples on node001--node007.
3. Require a closed global claim/intent/index inventory, no ambiguous activity,
   no target prefix/run/result state and an eligible r3 plan.
4. Run a complete v4 pure preflight without `--launch`.
5. Discard the earlier snapshot, repeat all read-only checks, and create one
   O_EXCL transition-evidence object for the currently selected r3 row.
6. Re-run the complete preflight from the beginning and issue at most one
   `--launch` request.  Automatic retry and `--force` are forbidden.
7. After launch intent, any transport or receipt ambiguity is
   `UNKNOWN_ACTIVE`; only read-only reconciliation is allowed.
8. A successful start requires exact process identities and start ticks,
   exact 12-CPU affinity, 13 inherited resource locks, and the first valid
   300-second heartbeat.

Node001--node006 are the eligible CPU nodes, at most one V10k process per node.
Node007 remains reserved for GPU/Transformer work except for already fixed
legacy evidence.  Other users' or projects' processes must never be killed,
reniced, rebound or otherwise modified.

## Structural launch-window rule

All fallible script-identity, launch-script, CPU-stability, prefix, capacity,
queue and resource-lock checks must complete before the new transition claim is
created.  After claim creation, the implementation may only perform the
minimal no-fail exclusive intent commit and launch hand-off.  Any unexpected
post-claim outcome remains ambiguous and is never retried automatically.

## Scientific status

This recovery work is operational provenance, not scientific evidence.  The
Stage 1 subtotal `82.37608784754572%` remains provisional and excluded from
submission materials.  All ten historical parent intervals remain
uncertified until every required child and sibling satisfies the residual
criterion, boundary reconciliation is complete, and the final fail-closed
spectral merge succeeds.

Manuscript prose must instead use the scientific terminology defined in
`docs/submission_scientific_language_policy_20260828.md`, including sensing
compressibility, multilayer spectral projection, spectral energy, retained
sensor fraction, sensor placement and future-block state reconstruction.

## Scientific-runtime trust boundary

The authenticated GPU2/HPC host operating system, `sshd`, login shell and
standard absolute-path system tools are the infrastructure trust root.  The
control plane does not claim that those system tools recursively prove their
own bytes.  Instead, every formal Python probe or scientific invocation uses a
non-interactive clean environment and verifies the selected absolute Python
path against its reviewed SHA-256 immediately before execution.

Formal preflight and launch remain disabled until one reviewed manifest pins
the Python path, readable interpreter identity and version, NumPy distribution
closure, PETSc and SLEPc version headers, and `slepc4py` identity for the login
host and node001--node007.  Empty identity fields stop locally before a remote
connection or transition claim.  Runner, solver and input identities, CPU and
lock ownership, singleton constraints, exclusive publication, no-overwrite,
one-shot intent and `UNKNOWN_ACTIVE` handling remain unchanged.

The separately selected `--collect-runtime-identity` action is the only path
allowed to execute the not-yet-approved Python identity as a candidate.  It is
strictly read-only, uses isolated Python with bytecode generation disabled,
emits the observation only to stdout, creates no local or remote record, and
cannot accept transition evidence or launch science.  Its output must be
reviewed independently before any formal identity constants or manifest hash
are filled.
