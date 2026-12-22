# TAMU V10k Stage 1 parallel-v3 residual-recertification protocol

Status: **IMPLEMENTED; EACH PILOT LAUNCH REMAINS SAME-CYCLE RESOURCE-GATED**.

The reviewed implementation snapshot is fixed by these SHA-256 values:

- dispatcher: `d6a145b9df56bab72171dceb1db9dcd105f1a82ea1a74e9d1556daffe2371ce3`;
- runner: `79213ab96763aea48d267dae53d435a4810674d49800bf75946cbfadb7c9925f`;
- coordinator: `284948c1a3d540bd76511c8ee0072f698fd4f692b325ee8dcbe46a787399d0dd`;
- evidence collector: `065c8b1031c6db5d073b4aa5dd796e23439286c670b78b25aefc3e245eb66bcc`;
- batch CSV: `42787f0051b204355e8fc87db6c4bdf0fe8831222031f3b58a331656256ae632`.

The final local review passed 104 targeted contract/negative tests, Ruff and
the embedded-script AST checks. This status does not itself authorize a
remote process. Every launch still requires a fresh complete no-launch
preflight, a newly collected single-use transition and a second from-scratch
commit check. At the implementation snapshot, all six CPU nodes failed the
unchanged live-resource criteria and no pilot was launched.

This is an operational reproducibility document. Its version, admission,
locking, launch-intent and review terminology is not manuscript or
supplementary-material language. The scientific result remains withheld until
the complete fail-closed merge passes.

## Scope and immutable scientific contract

The parallel-v3 plan preserves the 20 first-generation midpoint children in
`configs/stage1_v10k_residual_recertification_batch_20260831.csv`. It changes
only how independent parent intervals may occupy separate compute nodes. It
does not change the matrix, spectral operator, interval endpoints, Parseval
accounting, solver tolerance or residual gate.

- Scale: `tamu_voltage_N10000`.
- Layer subset: `L1+L2+L3+L4`; omega: 10.
- Spectral contract: `parseval_full_lifted_projector_v2`.
- Matrix SHA-256:
  `ce40e2cc6a0d160bc7f79b32b43a1d9abeedb91327c813589c4d7cbbfc7a28c1`.
- Solver tolerance: `1e-9`.
- Acceptance gate: actual NPZ `max(relative_residual) <= 1e-7`.
- Per-run resources: 12 CPUs, 64 GiB budget, at least 96 GiB live available
  memory at admission, 86,400 s walltime, 82,800 s watchdog and a 300 s
  heartbeat.
- Prefixes are immutable; no `--force`, overwrite, retry under a consumed
  prefix, or deletion of an earlier attempt is permitted.

The executable batch draft is
`configs/stage1_v10k_parallel_batch_20260901.csv`. At draft creation, both new
files were absent and all 19 proposed non-active `*_recert_r2` prefix strings
had zero local path and zero local text hits. This is only a local planning
check. Every future preflight must independently prove absence from the local
canonical result root, remote shared result root, all run/dispatch trees,
claims, launch intents and orphan records. Any collision or consumed launch
intent increments only that interval's terminal revision to `recert_r3` or
higher; an existing prefix is never reclaimed.

## Transition from the active legacy child

The active legacy run is fixed as:

- prefix `all4_w10_10437500_10468750_recert_r2`;
- interval `[1.04375,1.046875]`;
- run id
  `p0_10437500_10468750_recert_r2_20260901T001715Z_b255e45b`;
- node007; CPUs `6,9,11,12,13,14,15,16,24,27,30,31`;
- supervisor/time/solver PIDs `187479/187531/187533` at the recorded start
  ticks.

It was launched under the legacy global-singleton and 13-lock contract. It
must not be modified, bypassed, killed, re-affinitized or used as an
unverified opportunity to test parallel-v3. Following the explicit request to
use the otherwise independent CPU nodes, the transition rule permits bounded
inter-node coexistence only when two fresh all-node samples prove the exact
fixed legacy run id, prefix, interval, node007 CPU set, boot id, three-process
PID/start-tick chain, all 13 inherited lock identities and a fresh heartbeat.
The legacy child remains outside the node001--006 parallel-v3 capacity and its
scientific status remains non-terminal. A connection error, missing field,
identity difference, orphan marker or stale heartbeat is `UNKNOWN_ACTIVE` and
blocks every new admission. This operational amendment does not change the
matrix, solver, tolerance or residual acceptance criterion.

If the active child passes, its sibling remains dependency-blocked until the
child result and their shared boundary have been reviewed. If it fails, only
its failed interval is bisected; its sibling remains blocked until the
replacement subtree closes the dependency. Other parent intervals may enter
the later parallel-v3 pilot because they are scientifically independent, but
the failed interval is never retried under the active prefix.

## Parallel-v3 admission and locking model

The legacy lifetime global-singleton lock must not simply be removed. A new
runner/dispatcher identity must implement all of the following before this
draft can be promoted to an executable protocol:

1. A short-lived cross-node NFS admission mutex serializes registry updates,
   prefix claims and slot assignment. It is not held for the whole solve.
2. Six durable slot locks bound the active set. The pilot exposes only slots
   1--3; slots 4--6 remain disabled until the pilot release gate passes.
3. Each run holds one slot lock, its immutable prefix claim and 12 exact CPU
   locks for its full lifetime. It also records device/inode/path identities
   for every inherited lock in the durable receipt and runner record.
4. The active-run registry records prefix, interval, parent, node, CPU set,
   launch-intent hash, supervisor/time/solver PIDs, start ticks, heartbeats and
   terminal disposition. Updates are atomic and non-overwriting.
5. Before each admission, all registered jobs are reconciled with all-node
   process scans. An unregistered V10k process, stale ambiguous registry entry,
   PID identity mismatch, held unexplained lock or orphan marker stops new
   admission without disturbing already running jobs.
6. At most one V10k runs on a physical node. Eligible nodes are node001--006;
   node007 remains reserved for GPU/Transformer work after the legacy child.
7. Node choice is dynamic. The full existing memory, disk, load, physical-core
   sibling and late stability checks remain fail-closed. No threshold is
   relaxed to fill an empty slot.
8. A launch intent consumes its prefix. Any exception after intent creation is
   reconciled as `UNKNOWN_ACTIVE`; it is never automatically launched again.

Parallel capacity is a ceiling, not a target. Other users' work is never
killed, reweighted, re-affinitized or otherwise changed to admit this batch.

## Three-way pilot and staggered launch

After either exact active-legacy coexistence verification or complete legacy
terminal reconciliation, and after a complete parallel-v3 pure preflight,
launch exactly these three pilot children on three distinct, currently
eligible CPU nodes:

1. `all4_w10_10500000_10531250_recert_r2`, interval
   `[1.05,1.053125]`;
2. `all4_w10_07500000_07750000_recert_r2`, interval `[0.75,0.775]`;
3. `all4_w10_09750000_09875000_recert_r2`, interval `[0.975,0.9875]`.

The launches are staggered. Pilot slot 2 cannot create an intent until slot 1
has produced its first valid heartbeat and exact process, affinity and lock
identities have been verified. Slot 3 is held to the same dependency on slot
2. A heartbeat or connection ambiguity stops further pilot admission.

The active cap remains three until all three pilot children reach terminal
success, their JSON/NPZ/time files pass the scientific gates, and their remote
and non-overwriting local copies have matching SHA-256 values. Only then may
slots 4--6 be enabled. The steady-state hard cap is six, with one job on each
of node001--006. A failed pilot does not discard successful pilots; it keeps
the cap at three and creates a new manifest row only for the failed child's
bisected replacement intervals.

## Dependencies and adaptive failure handling

Different historical parents may run concurrently. Within a parent, child 2
is not admitted until child 1 passes and the shared boundary review finds no
truncated eigenspace block. This conservative dependency is encoded in the
batch CSV. Independent child-1 rows enter the dynamic queue after the pilot
gate; their phase labels retain the P0/P1/P2 scientific priority.

The existing midpoint-first strategy is retained. Wide children are not
pre-emptively expanded to every 0.003125 leaf, because each SLEPc interval
solve has a material fixed factorization cost. If a child fails its residual,
convergence, watchdog or complete-boundary gate, only that failed child is
bisected to 0.003125, then 0.0015625 or smaller as necessary. Replacement rows
must record depth, superseded prefix, exact coverage and a fresh immutable
revision. Successful siblings are never recomputed.

A parent is released only when the union of its successful replacement leaves
is finite, ordered, continuous, non-overlapping, uses identical matrix and
spectral-contract identities, and does not split an eigenspace block. Mode
count and modal energy are compared with the historical parent as diagnostics;
an unexplained discrepancy blocks parent release.

## Monitoring, collection and scientific release

Running solvers may execute in parallel, but collection is strictly serial.
One collector at a time must:

1. prove an unambiguous terminal state and solver exit 0;
2. verify watchdog status, prefix, interval, tolerance and configuration;
3. verify finite ordered eigenpairs and actual NPZ maximum relative residual;
4. verify canonical JSON was published last;
5. obtain remote SHA-256 for JSON, NPZ, time and full logs;
6. pull only to absent D-drive targets and compare every local hash; and
7. atomically update the operational ledger and batch status.

Parent reconciliation is also serialized, followed by one final serialized
fail-closed merge over the complete interval set. No child completion, pilot
completion or individual parent release changes manuscript evidence status.
The arithmetic subtotal **82.37608784754572% remains PROVISIONAL and excluded
from submission evidence** until all 10 historical parents are replaced, the
complete strict merge succeeds, and the subsequent Stage 1 configuration
certification passes.

## Per-launch release checklist

Every individual pilot launch requires, at minimum:

- exact active-legacy coexistence evidence or terminal reconciliation of the
  active legacy child;
- independent review and hashes for a new parallel-v3 runner, dispatcher and
  immutable content manifest;
- negative tests for slot exhaustion, duplicate prefixes, concurrent
  admission, stale registry rows, PID reuse, lock inode replacement,
  heartbeat loss and post-intent connection failure;
- a cross-node NFS lock/registry test from at least two eligible CPU nodes;
- a pure preflight proving all proposed prefixes and targets absent both
  locally and remotely; and
- a final fresh admission check immediately before each staggered launch.
