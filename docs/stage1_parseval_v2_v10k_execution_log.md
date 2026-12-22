# TAMU V10k Stage 1 Parseval-v2 execution log

Last updated: 2026-09-01 08:32 +08:00.

Evidence status: **PROVISIONAL / EXCLUDED FROM SUBMISSION EVIDENCE**.

## Contract and scheduling policy

- Scale: `tamu_voltage_N10000`; subset: `L1+L2+L3+L4`; omega: 10.
- Spectral contract: `parseval_full_lifted_projector_v2`.
- Target: a fail-closed, complete-boundary cumulative energy result at 0.95.
- Per-slice gate: actual NPZ `max(relative_residual) <= 1e-7`; solver tolerance
  `1e-9`.
- Matrix SHA-256:
  `ce40e2cc6a0d160bc7f79b32b43a1d9abeedb91327c813589c4d7cbbfc7a28c1`.
- Canonical result root:
  `figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2`.
- Canonical compute root:
  `/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007`.
- V10k jobs are strictly serial. Before every submission, the full user queue
  must be empty, node007 and the target prefix must be checked, and launcher and
  solver hashes must match the canonical local files. Prefixes are immutable;
  never reuse a failed prefix, overwrite a result or pass `--force`.
- Canonical launcher SHA-256:
  `41c72e9238baecfc55870b31f177d51b226f8a978085f886be9cebd012b8d095`.
  Canonical solver SHA-256:
  `de98d498dda5d67d9247ebe51296f28004b815856cbde2bed5ad5c2b255e6bfb`.
- The two recovered `pre-fcaf978` launcher/solver files are read-only provenance for retained historical slices, not current executables; their hashes and origins are recorded in [the source snapshot index](../_remote_asset_snapshots/20260831/README.md).


## Verified job ledger

| Job | Snapshot state | Interval | Prefix | Resources and monitoring | Evidence at snapshot |
| ---: | --- | --- | --- | --- | --- |
| 19028 | `COMPLETED`, `0:0`, 08:34:53 | `[1.075, 1.0765625]` | `all4_w10_10750000_10765625_diag_r1` | node007; 1 task; 12 CPUs; 64 GiB; 300 s heartbeat; 82,800 s watchdog | 58 eigenpairs; energy increment 0.0034765940171100616; `relative_residual_max=1.6910981266258903e-08`; JSON/NPZ/time/stdout synchronized and hash-verified |
| 19029 | `COMPLETED`, `0:0`, 09:41:55 | `[1.0765625, 1.0796875]` | `all4_w10_10765625_10796875_seq_r1` | node007; 1 task; 12 CPUs; 64 GiB; 300 s heartbeat; 82,800 s watchdog | 115 eigenpairs; energy increment 0.006845176147595015; `relative_residual_max=2.7071702215461084e-08`; JSON/NPZ/time/stdout synchronized and hash-verified |

Job 19029 passed its per-slice checks: Slurm reported `COMPLETED/0:0`; stdout
ends with `job_end status=0`; JSON reports a positive convergence reason and
`status=complete`; all NPZ arrays are finite and ordered in the declared
interval; the actual maximum relative residual is below `1e-7`; and matrix,
command and result identities match. The adjacent observed eigenvalues are
1.076552121017067 and 1.0765867992983713 across the shared boundary. All four
downloaded files match the remote SHA-256 after non-overwriting transfer.

## Provisional energy accounting

The arithmetic progress diagnostic is:

| Component | Captured Parseval energy |
| --- | ---: |
| Probe `[-1e-8, 0.6]` | 33.61562366661455% |
| 23 historical slices `[0.6, 1.075]` | 47.72828716446065% |
| Job 19028 `[1.075, 1.0765625]` | 0.34765940171101% |
| Job 19029 `[1.0765625, 1.0796875]` | 0.6845176147595015% |
| Provisional total | 82.37608784754572% |
| Distance to 95% | 12.62391215245428 percentage points |

This subtotal includes 10 historical slices that fail the current residual
gate. It is not a certified merge, `rho`, `k_star` or manuscript result.
Job 19029 belongs to this arithmetic working set only.

## Legacy residual-recertification queue

Each failed parent is replaced by two newly computed children at the listed
midpoint. Children use new fixed-point `*_recert_r1` prefixes under the `r2`
root. If either child fails, only that child is bisected again; target width is
0.003125, followed by 0.0015625 or further bisection if required. All jobs use
node007/gpu, 1 node, 1 task, 12 CPUs, 64 GiB, 24 h, tolerance `1e-9`, residual
gate `1e-7`, 300 s heartbeat and 82,800 s watchdog. The queue is a plan only;
none of these recertification jobs may start while job 19029 or another V10k
job is active.

| Phase | Historical parent prefix | Parent interval | Old maximum residual | First split |
| --- | --- | --- | ---: | --- |
| P0 pilot | `all4_w10_104375_105000` | `[1.04375, 1.05]` | 1.0896869871575153e-07 | 1.046875 |
| P0 pilot | `all4_w10_105000_105625` | `[1.05, 1.05625]` | 1.7603450353018579e-07 | 1.053125 |
| P1 | `all4_w10_075_080` | `[0.75, 0.8]` | 6.361223717022188e-07 | 0.775 |
| P1 | `all4_w10_0975_1000` | `[0.975, 1.0]` | 5.426303227886662e-07 | 0.9875 |
| P1 | `all4_w10_10125_10250` | `[1.0125, 1.025]` | 4.900140504663089e-07 | 1.01875 |
| P1 | `all4_w10_10250_10375` | `[1.025, 1.0375]` | 5.119625289974417e-07 | 1.03125 |
| P2 | `all4_w10_0900_0925` | `[0.9, 0.925]` | 3.208825507347350e-07 | 0.9125 |
| P2 | `all4_w10_080_0825` | `[0.8, 0.825]` | 1.4057788950456582e-07 | 0.8125 |
| P2 | `all4_w10_0950_0975` | `[0.95, 0.975]` | 1.2468685920143873e-07 | 0.9625 |
| P2 | `all4_w10_10000_10125` | `[1.0, 1.0125]` | 1.1981402390501624e-07 | 1.00625 |

The 10 failed parents contribute 25.68912195175703 percentage points to the
provisional subtotal. Removing them arithmetically would create spectral gaps
and still would not produce a certified result.

## Recertification release gate

A parent is recertified only when all replacement children have
`status=complete`, actual NPZ residuals at or below `1e-7`, the canonical
matrix, spectral contract, configuration identity and Parseval total energy,
continuous non-overlapping coverage, and no boundary intersecting an
eigenspace. Child counts and modal energy are cross-checked against the legacy
parent as a diagnostic; unexplained differences block release. After all 10
parents are replaced, the complete interval set must pass the standard
fail-closed merger. Only that merger output may be considered for submission
evidence and subsequent configuration certification.

## Runtime snapshot: 2026-08-28 19:56 +08:00

A fresh read-only query through the GPU2 jump host showed that job 19029 remained
the only job in the account queue:

| Field | Observed value |
| --- | --- |
| State | RUNNING |
| Node and resources | node007; 1 node; 1 task; 12 CPUs; 64 GiB; 24 h |
| Dependency | singleton |
| Start time | 2026-08-28 10:42:51 +08:00 |
| Runtime at query | 09:13:54 |
| Last heartbeat seen | 2026-08-28 19:52:58 +08:00 |
| Standard output | /home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/logs/s1slepcslice_19029.out; 133,890 bytes |
| Standard error | /home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/logs/s1slepcslice_19029.err; 0 bytes |
| Interval | [1.0765625, 1.0796875] |
| Prefix | all4_w10_10765625_10796875_seq_r1 |

The SLEPc setup had completed and the solve process was using one CPU at 100%
with about 8.14 GB RSS. No final JSON or NPZ existed. The zero-byte time file is
an in-progress placeholder and is not a result. No later V10k job was submitted.

Job 19029 succeeds only if the scheduler reports COMPLETED/0:0; the exact JSON,
NPZ, time record and complete stdout are non-empty; the interval, layer subset,
omega and tolerance match the submitted command; all eigenpairs are finite and
converged; the maximum actual relative residual is at most 1e-7; and every
downloaded file matches its remote SHA-256. Even after those conditions hold,
the slice enters only the arithmetic working set until the 10 historical
residual failures have been replaced and the complete strict merge succeeds.

## Completion snapshot: 2026-08-31 11:46 +08:00

A fresh read-only query through the GPU2 jump host confirmed job 19029 had
completed normally and the account queue was empty:

| Field | Observed value |
| --- | --- |
| State | COMPLETED; ExitCode 0:0 |
| Run interval | 2026-08-28 10:42:51–20:24:46 +08:00 |
| Elapsed | 09:41:55 |
| Node and resources | node007; 1 node; 1 task; 12 CPUs; 64 GiB |
| Eigenpairs | 115 |
| Maximum / median relative residual | 2.7071702215461084e-08 / 1.7483946904080666e-09 |
| Modal-energy increment | 0.006845176147595015 |
| Matrix identity | 40000 x 40000; 67,942,238 nonzeros; SHA-256 ce40e2cc6a0d160bc7f79b32b43a1d9abeedb91327c813589c4d7cbbfc7a28c1 |
| JSON | 1,262 B; SHA-256 a78fe1861c1ffb673a0dc53cb3a6905ac0650d213f380e5dceacfa8188864747 |
| NPZ | 3,558 B; SHA-256 87521e22519b6e73f65c5b36acd5033f6cb08d79ffeaeabde71307e54171c5e0 |
| TIME | 1,170 B; SHA-256 8631f70ac6b28a372c8880f36031b64b10a4278c6b1fa0adfbbbadf6497c9ceb |
| stdout | 142,652 B; SHA-256 8c619646eceb958e7427367b4d6ae9045e10ae6ca4dd80fb376727b7e5f75e13 |
| stderr | 0 B; not transferred |

The JSON, NPZ, time record and stdout were installed only into previously absent
local targets and independently rehashed. The 82.37608784754572% arithmetic
subtotal remains excluded from submission evidence because 10 historical
slices still fail the current residual criterion and the complete fail-closed
merge has not been rerun. No subsequent V10k job was submitted in this action.

## Scheduler preflight blocker: 2026-08-31 14:58 +08:00

The first deterministic P0 child is `[1.04375, 1.046875]`, with width
`0.003125` and the unused prefix
`all4_w10_10437500_10468750_recert_r1`. Local and login-node checks found no
matching result, hidden temporary file, script name or log content. The
launcher and solver hashes remain
`41c72e9238baecfc55870b31f177d51b226f8a978085f886be9cebd012b8d095`
and `de98d498dda5d67d9247ebe51296f28004b815856cbde2bed5ad5c2b255e6bfb`.

At 14:50, the account queue was empty and node007 was Slurm `IDLE` with
`CPULoad=0.01`, 185,781 MiB free memory and four registered GPUs. Nodes
node001–node006 were also labelled `IDLE`, but had non-Slurm CPU loads of
15.95–33.75 and were not accepted merely from scheduler state. Direct
compute-node authentication was unavailable, so an allocated-node read-only
preflight was required before scientific submission.

Interactive Slurm preflight job 19079 was revoked at time zero with
`PrologSlurmctld failed`. Batch preflight job 19080 requested node007, 12 CPUs
and 64 GiB, wrote no log and never entered the compute node. It failed the same
controller prolog twice and was automatically requeued with two-minute
`BeginTime` delays. After exact owner, name, job ID and `PENDING` state
verification, job 19080 was cancelled to prevent an unbounded retry loop.
Other users' jobs 19077 and 19078 simultaneously showed 117–118 restarts,
confirming a cluster-wide
`/cm/local/apps/cmd/scripts/prolog-prejob` failure rather than a project,
resource or target-prefix failure.

No P0 scientific job was submitted and no candidate-prefix file was created.
Release now requires a fresh empty-queue and target-absence check, restoration
of the controller prolog, and one successful batch preflight from allocated
node007 verifying shared roots, dependency hashes and the runtime environment.


## Guarded-direct preparation and connection hold: 2026-08-31 20:16 +08:00

The current execution mode is guarded direct SSH because the Slurm controller
prolog remains unusable and the account owner explicitly authorized direct
compute-node execution. Scientific processes must still run as uid 1004 on a
compute node, never on the login or jump host. The first fixed P0 child remains
`[1.04375, 1.046875]`, width `0.003125`, with the immutable unused prefix
`all4_w10_10437500_10468750_recert_r1`. V10k remains globally serial across
node001--node007. CPU nodes node001--node006 are considered before node007; the
latter remains preferentially available for GPU/Transformer work.

The fail-closed direct bundle passed two independent local P0 reviews plus
negative fault-injection tests for exact process identity, the global and 12
CPU lock descriptors, current lock-path inode identity, residual process-group
termination, non-overwriting launch intent, exact launch-script bytes and
syntax, and ambiguous-launch handling. The identities used for the four
pre-banner attempts recorded below were:

| Artifact | SHA-256 |
| --- | --- |
| Direct runner | `cc8db424a00bc58d0f3e0901172bcd9bdebf3a73da25cbf09789ebcf2a8b6cf4` |
| Direct dispatcher | `76e143200be899e09d1f36ffd7edb8c72df71be7f515338effb6f7f775105845` |
| SLEPc solver | `450459815d115f22a819183c1c8420529ab4c75b51083eea831d62e787d81390` |
| Content bundle manifest | `112b76081153935c95a8c63ddd0dad0fc2b96fbfd25c786aa87be4bd00c0fcfc` |

Four preflight-only dispatcher invocations were made after confirming the local
D-drive cwd and Git top level. Their local run identifiers were
`p0_10437500_10468750_20260831T121343Z_9cddeb5e`,
`p0_10437500_10468750_20260831T121514Z_30a3e33a`,
`p0_10437500_10468750_20260831T122101Z_867061a9`, and
`p0_10437500_10468750_20260831T124345Z_22674de5`. All stopped while reading an
SSH protocol banner, before an authenticated HPC session, cluster audit,
bundle upload, prefix claim, launch intent or scientific process. The third
invocation instrumented the two hops independently and localized the failure
to the GPU2 entry, before the GPU2-to-HPC tunnel was opened. After a further
backoff, an OpenSSH probe established TCP to the GPU2 endpoint but was likewise
closed before receiving the server version string; no credentials or remote
command were sent. This excludes a Paramiko-specific failure. No launch was
attempted, and none of these identifiers is a compute run. No reusable local
GPU2 connection was present. The fourth pure-preflight retry followed about a
fifteen-minute quiet period and produced the same pre-banner close. Automatic
retries are now stopped; restoration of the GPU2 forwarding endpoint is the
external release condition before the complete preflight can be repeated.

The release condition is unchanged: a fresh full-queue and all-node process
scan, absent target prefix and orphan block, cross-node lock test, candidate
CPU/memory/disk admission, content hashes, formal SLEPc interval micro-solve,
and a final immediately pre-launch recheck must all pass in one authenticated
session. Only then may the dispatcher create a unique launch intent and start
the child. The first 300-second heartbeat must certify the supervisor, GNU time
wrapper, Python solver, CPU affinity and all 13 inherited lock identities.

The first-generation adaptive recertification schedule is recorded in
`configs/stage1_v10k_residual_recertification_batch_20260831.csv`: 10 failed
parents map to 20 ordered, non-overlapping children with unique immutable
prefixes. All rows are `planned_not_launched`; local canonical-result collision
count is zero. Each sibling pair must pass boundary and parent reconciliation
before advancing, and a failed child alone is bisected further.

The arithmetic subtotal remains **82.37608784754572% provisional and excluded
from submission evidence**. It still contains the 10 historical parent slices
that exceed the current `1e-7` relative-residual criterion.

## Guarded-direct pure-preflight resource-admission holds: 2026-08-31 23:04--23:10 +08:00

The historical GPU2 forwarding release condition above was subsequently
satisfied. Before the two invocations in this section, the post-hardening
dispatcher was independently reviewed and its exact SHA-256 was
`3d15bceba25500e159281727b606c18b35fa5b08379f2f01a5665257a77edfff`.
The direct runner, SLEPc solver and content-bundle manifest identities remained
`cc8db424a00bc58d0f3e0901172bcd9bdebf3a73da25cbf09789ebcf2a8b6cf4`,
`450459815d115f22a819183c1c8420529ab4c75b51083eea831d62e787d81390`
and `112b76081153935c95a8c63ddd0dad0fc2b96fbfd25c786aa87be4bd00c0fcfc`,
respectively.

Two preflight-only invocations were then made:

- `p0_10437500_10468750_20260831T150418Z_c62125a9`;
- `p0_10437500_10468750_20260831T150832Z_e4802115`.

Both terminated during six-node CPU resource admission because utilization of
candidate physical cores, including their hardware-thread siblings, exceeded
the prespecified admission thresholds. Neither invocation created a launch
intent or scientific process, generated a result, or changed the result
ledger. They are controller preflights, not compute runs.

The arithmetic subtotal therefore remains **82.37608784754572% provisional
and excluded from submission evidence**. It still includes 10 historical
parent slices that do not satisfy the current `1e-7` relative-residual
criterion; the arithmetic gap to 95% remains **12.62391215245428 percentage
points**. A new invocation must start from all gates after shared-core load has
fallen sufficiently; no utilization or numerical-accuracy threshold is to be
relaxed.

## Guarded-direct terminal pre-science launch failure: 2026-09-01 05:54--06:02 +08:00

A read-only six-node sample found `load_1m=10.16` on node004, below the
prespecified monitoring trigger of 18.0. The resulting complete pure-preflight
invocation, `p0_10437500_10468750_20260831T215457Z_66c447a8`, ended with
`preflight_only_complete` and `launch_performed=false`. It verified the exact
dispatcher, runner, solver and bundle identities above; found no V10k process,
target-prefix object, active global lock, orphan block or selected-node queue
entry; passed the cross-node NFS flock test and the SLEPc micro-solve; and
eventually found 12 stable physical cores on node005. This invocation was a
controller preflight, not a scientific computation.

After a fresh local cwd, Git-top-level and dispatcher-hash check, exactly one
formal launch request was made under run identifier
`p0_10437500_10468750_20260831T215742Z_6983d277`. Its independent preflight
selected node004 and CPU set `0,1,2,3,4,5,7,8,10,11,12,13`, reconfirmed the
empty prefix and process state, and created the exclusive launch-intent before
starting the supervisor. The supervisor then terminated before creating a run
directory, prefix claim, durable receipt or scientific solver: the runner's
resource guard measured selected CPU 11 at busy fraction 1.0, exceeding the
unchanged physical-core threshold. It wrote `direct_run_error` followed by
`direct_run_end` with exit code 1. No numerical calculation or result publish
occurred.

Because the failure occurred after the durable launch-intent, the controller
correctly returned `UNKNOWN_ACTIVE` and prohibited automatic retry. Subsequent
strictly read-only reconciliation resolved the operational ambiguity without
removing any artifact:

| Evidence | Reconciled value |
| --- | --- |
| Exclusive intent | present; SHA-256 `7e5f2b65f1481775cc967b30fc1e39a6107ef7ca970ad12d1dc752119536f000` |
| Dispatch directory | present for the run identifier above |
| Supervisor stdout | 1,114 bytes; SHA-256 `30d1b9d0cc99d9c70bebf22bcef3c40468821f130289809058b837c01711f392` |
| Supervisor stderr | 0 bytes; SHA-256 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| Run directory / prefix claim | absent / absent |
| Canonical target-prefix files | none |
| V10k runner or solver processes | none on node001--node007 in a second all-node scan |
| V10k/global/CPU kernel lock holders | none on node001--node007 |

The launch-intent and dispatch diagnostics are deliberately retained. They
must not be deleted, overwritten or treated as retry permission. The admission
monitor is paused pending an explicitly reviewed, non-overwriting recovery
decision. The batch row remains scientifically unlaunched: no eigenpair or
modal-energy evidence was generated.

The arithmetic subtotal therefore remains **82.37608784754572% provisional
and excluded from submission evidence**. Ten historical parent slices still
do not satisfy the current `1e-7` relative-residual criterion, and the gap to
95% remains **12.62391215245428 percentage points**.

## Guarded-direct r2 recovery launch: 2026-09-01 08:14--08:26 +08:00

The account owner explicitly authorized a fresh selection across node001--node007
after the r1-prefixed supervisor attempt had terminated before scientific
execution. The r1 launch-intent and dispatch diagnostics were retained byte for
byte. Their intent, stdout and stderr SHA-256 values were reconfirmed as
`7e5f2b65f1481775cc967b30fc1e39a6107ef7ca970ad12d1dc752119536f000`,
`30d1b9d0cc99d9c70bebf22bcef3c40468821f130289809058b837c01711f392`
and `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`.
The old run and claim directories remained absent.

A separate non-overwriting recovery dispatcher was created at
`scripts/revision/dispatch_stage1_v10k_direct_via_gpu2_r2.py`. Its only
operational changes relative to the archived r1 dispatcher were the immutable
new prefix `all4_w10_10437500_10468750_recert_r2`, eligibility of all seven
nodes under live resource ranking, and explicit predecessor/selection metadata.
The runner, solver and bundle were unchanged. The verified identities were:

| Artifact | SHA-256 |
| --- | --- |
| r2 recovery dispatcher | `a96808f6dff8763214582c2b32546a9f3c34587f7806683cb658209054b9fabf` |
| Direct runner | `cc8db424a00bc58d0f3e0901172bcd9bdebf3a73da25cbf09789ebcf2a8b6cf4` |
| SLEPc solver | `450459815d115f22a819183c1c8420529ab4c75b51083eea831d62e787d81390` |
| Content bundle manifest | `112b76081153935c95a8c63ddd0dad0fc2b96fbfd25c786aa87be4bd00c0fcfc` |

A preliminary read-only sample found node007 at `load_1m=0.03`; all four GPUs
reported zero utilization, 1 MiB driver memory each and no compute application.
The complete no-launch preflight
`p0_10437500_10468750_recert_r2_20260901T001433Z_947278d2` then passed every
identity, seven-node process and queue, target-prefix, cross-node lock, storage,
memory, physical-core/sibling, remote AST and SLEPc micro-solve check. It
selected node007 and ended with `launch_performed=false`.

After another from-scratch cwd, Git-top-level, dispatcher-hash, r2-target and
GPU-idle check, exactly one formal launch was issued. The active direct run is:

| Field | Verified value |
| --- | --- |
| Run identifier | `p0_10437500_10468750_recert_r2_20260901T001715Z_b255e45b` |
| Prefix / interval | `all4_w10_10437500_10468750_recert_r2`; `[1.04375, 1.046875]` |
| Node / CPU set | node007; `6,9,11,12,13,14,15,16,24,27,30,31` |
| Supervisor / GNU time / solver PID | `187479` / `187531` / `187533` |
| Launch-script SHA-256 | `ac980872dfa543264d99700230bd25ff72e18a41e9f198aee6a180c97d754fb1` |
| Launch-intent SHA-256 | `5785871d8adec2a7cadc8713d0f8a7815d69ffe1c11a55904fb6f4cef0782b32` |
| Receipt SHA-256 | `577fe221decc5da0451aed47228b872f1bae794371f0cb4f9617f30fb79ee5e5` |
| Runner-record SHA-256 | `335966f7ac7e15fa1acd52e0a1e6971ad7e1f7b7d2a884ddd35ad82ca36b1073` |
| Dispatch stdout | `/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/.direct_dispatches/stage1_v10k/p0_10437500_10468750_recert_r2_20260901T001715Z_b255e45b/supervisor.stdout.log` |
| Dispatch stderr | same directory, `supervisor.stderr.log`; zero bytes at the snapshot |
| First-heartbeat verification | `2026-09-01T00:25:00Z` controller time |

The first-heartbeat check verified the live supervisor, GNU time wrapper and
SLEPc solver identities, their exact 12-CPU affinity, process-group structure,
and all 13 inherited lock descriptors and path inodes. A subsequent read-only
snapshot found the solver at 100% CPU with 5,262,492 KiB RSS, while
`solver.stderr.log` remained empty. This is a guarded direct run and therefore
has no Slurm job number.

The run is **active, not complete**. It succeeds only if the solver exits zero,
the watchdog is not reached, the exact JSON/NPZ/time outputs are published
without replacement, every eigenpair is finite and converged, the maximum
relative residual is at most `1e-7`, and all transferred files match remote
SHA-256. Until then, `result_published=false`.

The arithmetic subtotal remains **82.37608784754572% provisional and excluded
from submission evidence**. The r2 launch does not change that subtotal unless
and until its strict result gate passes. All 10 historical parent intervals
remain unresolved until this active child and its sibling both pass and the
first parent is reconciled; the remaining nine parents then follow in the
ordered recertification programme.

## Bounded inter-node parallel-v3 preparation: 2026-09-01 11:00--11:45 +08:00

The account owner explicitly requested that the otherwise independent
node001--node006 CPU resources be used to accelerate the 10-parent residual
recertification while the fixed node007 legacy child remains untouched. The
operational rule was therefore amended from terminal-only transition to
strictly verified inter-node coexistence. The node007 child does not consume
one of the parallel-v3 CPU-node slots. It is admitted as a coexistence peer
only when two fresh all-node samples agree on its fixed run/prefix/interval,
boot identity, exact CPU affinity, supervisor/time/solver PID and start ticks,
all 13 inherited locks, and a fresh heartbeat. This amendment changes no
scientific or numerical acceptance criterion.

The parallel manifest contains 20 first-generation midpoint children covering
the 10 historical parents. The bounded pilot capacity is three jobs on three
distinct nodes among node001--node006, one V10k per node and 12 physically
distinct CPU cores per job. The capacity can increase to six only after all
three pilot jobs reach strict terminal success and non-overwriting collection.
Only a failed child is bisected further.

Local negative and contract tests exposed and repaired several pre-launch
fail-closed issues: solver/manifest hash conflation, active-legacy evidence
schema disagreement, an orphan transition-claim retry window, missing
host-key pinning, and the legacy runner's intentionally older durable-record
shape. No correction was applied to a running process or result. GPU2 and HPC
login ED25519 host keys were checked against the existing trusted local record
and are now pinned before password authentication.

Two no-launch invocations reached only the initial global observation stage:

| Pure-preflight run id | Outcome before any launch intent |
| --- | --- |
| `pv3_10500000_10531250_20260901T033043Z_687f2b4f` | stopped on the local legacy solver/manifest constant mismatch |
| `pv3_10500000_10531250_20260901T033653Z_5e5be896` | stopped because the retained, already reconciled `recert_r1` pre-science launch intent was not yet represented in the new global audit |

Neither invocation created a target prefix, transition claim, launch intent,
run directory or scientific process. A separate read-only SFTP check confirmed
the retained `recert_r1` predecessor evidence exactly: intent size 950 bytes
and SHA-256 `7e5f2b65f1481775cc967b30fc1e39a6107ef7ca970ad12d1dc752119536f000`;
supervisor stdout size 1,114 bytes and SHA-256
`30d1b9d0cc99d9c70bebf22bcef3c40468821f130289809058b837c01711f392`;
empty stderr SHA-256
`e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`;
and absent run directory, prefix claim and canonical results. The new audit
may reconcile only this exact fixed predecessor with all absence evidence;
unknown intents remain blocking.

A live node001--node006 resource sample then found `load_1m` values
`159.58, 140.82, 158.12, 162.62, 164.02, 158.67`, respectively, on 192-logical-
CPU nodes. Even the least busy 12 physical cores on each node had hardware-
thread sibling utilization substantially above the unchanged admission
thresholds. Queue entries were absent, but direct workloads were active; no
other process was killed, reweighted, re-affinitized or otherwise disturbed.
Consequently, **no parallel scientific job was launched in this sample**.

After the exact predecessor reconciliation was encoded and its 31 dispatcher
tests passed, a third pure preflight
`pv3_10500000_10531250_20260901T035125Z_fc4ae2bf` successfully passed the
legacy/r1 global-intent observation that had stopped the prior invocation. It
then stopped at the independent CPU-resource admission step, still before
cross-node lock mutation, bundle installation, transition claim, launch intent
or process creation. The contemporaneous node001--node006 `load_1m` values
were `178.05, 199.21, 188.82, 177.88, 174.57, 196.22`; the least-busy physical
cores also failed the unchanged mean and maximum sibling-utilization limits.
This confirms that the remaining admission block is live CPU occupancy, not a
protocol or target-prefix collision.

The latest direct read-only node007 probe at this stage found the fixed three
PIDs `187479/187531/187533` alive with the exact CPU set and 13 locks, heartbeat
`2026-09-01T03:54:06Z`, zero-byte solver and supervisor stderr files, no
canonical JSON/NPZ/time publication, and no exit record. The subtotal
**82.37608784754572% remains provisional and excluded from submission
evidence**, and all 10 historical parents remain uncertified.

## Guarded-direct r2 terminal success and non-overwriting collection: 2026-09-01 19:15--19:41 +08:00

The fixed node007 child terminated normally at `2026-09-01T11:15:14Z`. A
fresh seven-node double sample found no process matching its run identifier or
prefix, no orphan marker and no holder of the legacy global lock. The durable
exit record reports `status=complete`, supervisor exit code 0 and solver return
code 0; the claim completion record reports `state=COMPLETED`, and the
publication record confirms that the canonical JSON was published last. The
watchdog did not trigger, and both solver and supervisor stderr files are
empty.

The four immutable terminal artifacts were then transferred serially through
GPU2 with the repository's non-overwriting pull helper. Every destination was
absent before transfer and was installed exclusively; no existing file was
replaced. Remote and local byte identities are:

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| Scientific JSON | 1,260 | `e62331333e4ac6100a8a57339924da9d60879fa7a621b88d41eb667f9cdb7042` |
| Scientific NPZ | 4,734 | `b17c02473f4a567bf96433c279eb1683f4b820dc1aa1e06eecc2e0f32c6ba755` |
| GNU time record | 1,325 | `20c19c842a5070ac4847fa269b76ae29cae3711aad3ecac5bd41dff2fbc2de06` |
| Full supervisor stdout | 1,487,974 | `9054edaedb8fd4c0000c470f15f156ba29076e5c28fc2db6a146bc2c10db6fa6` |

Independent local validation found 164 finite, ordered eigenpairs spanning
`[1.0437669414677975, 1.0468640654760497]`, captured-energy fraction
`0.009841023230215233`, and maximum relative residual
`2.103822227826948e-08`, which passes the fixed `1e-7` residual gate. The
immutable terminal-record SHA-256 is
`f36a33c5b0ccf3e321f0b26cc9efe6102ad525a966f4da496d163c53e322944e`.
The non-overwriting collection ledger is
`logs/stage1_v10k_collection_ledger_all4_w10_10437500_10468750_recert_r2_20260901T113251Z.json`,
SHA-256 `92028d4140432f38e522976319b3cf765cda44c459237c0758ecca16ec7e8428`.
A fresh collector pass using that ledger classified the child as
`legacy_terminal_success` and retained
`all4_w10_10500000_10531250_recert_r2 [1.05, 1.053125]` as the sole selected
parallel-v3 pilot. Boundary review at the shared midpoint `1.046875` remains
pending before this child's sibling can be released.

The subsequent no-launch parallel-v3 preflight
`pv3_10500000_10531250_20260901T113611Z_e8a33176` passed global identity,
prefix absence, seven-node process absence, cross-node NFS flock, remote bundle,
SLEPc micro-solve and parallel-admission checks. It stopped safely before any
transition claim or launch intent because all three late stability samples on
node005 detected transient physical-core sibling occupancy. No parallel-v3
scientific process or result was created. A post-preflight collector again
reported `active_count=0`, `legacy_terminal_success`, and the same sole selected
pilot. No other user's process or queued job was altered.

The arithmetic subtotal remains **82.37608784754572% provisional and excluded
from submission evidence**. This successful child does not replace its
historical parent until its sibling also passes and the pair is reconciled; all
10 historical parents therefore remain uncertified at this point.

At `2026-09-01T11:46:39Z`, a later pure preflight
`pv3_10500000_10531250_20260901T114639Z_5a67f224` completed successfully on
node006 with CPU set `0,7,8,9,10,11,12,13,14,15,16,19`. A fresh collector then
created the immutable single-use transition
`logs/stage1_v10k_transition_all4_w10_10500000_10531250_recert_r2_20260901T114939Z_e4bc7719.json`,
SHA-256 `81b4055341a5c7c8e1254b149a29eb4d976eedd292daa34b6a7332672172aeb8`.
After another complete local-hash and remote-state check, the single formal
launch request `pv3_10500000_10531250_20260901T115401Z_be159a25` was made. Its
independent resource ranking selected node002, but all three late physical-core
stability samples failed before the transition was claimed or a launch intent
was created. The request therefore stopped safely without a prefix claim,
launch intent, run directory, scientific process or result. A fresh collector
again reported `active_count=0`, `legacy_terminal_success`, no unknown-active
state, and the same sole selected pilot. The transition record is retained and
will not be reused; a future attempt must begin with a new full preflight and a
new evidence snapshot.

At `2026-09-01T12:24:01Z`, the collector had also created transition evidence
`logs/stage1_v10k_transition_all4_w10_10500000_10531250_recert_r2_20260901T122401Z_bc9ab9dd.json`,
SHA-256 `420f299b1f2fa98931fe9474b39b90dfe06fbac35c9c3072a3be005db3b0dda2`,
after the pure preflight
`pv3_10500000_10531250_20260901T122032Z_c7c104a9` completed successfully on
node002. The first local invocation supplied the repository virtual-environment
interpreter, which lacks the dispatcher's pinned Paramiko dependency, and
therefore stopped at the import statement before opening either SSH connection
or executing dispatcher logic. It could not claim the transition or create any
remote state. A fresh collector independently confirmed `active_count=0` and
the unchanged selected pilot. That transition is retained but will not be
reused.

A new complete no-launch preflight
`pv3_10500000_10531250_20260901T123331Z_8909e066`, executed with the verified
controller interpreter `D:\miniconda3\python.exe` and Paramiko 4.0.0, passed
all checks and ended with `preflight_only_complete`,
`launch_performed=false`. Its final node002 CPU set was
`0,1,3,4,5,6,7,8,9,10,11,12`, with `load_1m=1.03` and zero measured maximum
physical-core sibling occupancy. After another exact root and artifact-hash
check, the collector wrote the new O_EXCL transition
`logs/stage1_v10k_transition_all4_w10_10500000_10531250_recert_r2_20260901T123715Z_fd8c1208.json`,
SHA-256 `3207c253b2de40619c2158a4d206046cfbec6b7e1e31bee2a8bfa1afaad2f689`.

The subsequent single formal request
`pv3_10500000_10531250_20260901T124133Z_f7bb612a` selected node005. Its final
preflight initially passed on CPUs `0,3,4,5,6,7,8,9,10,11,12,13`, but the
post-check stability guard then observed one selected physical core at full
sibling occupancy and stopped with `TransientCpuBusyError`. This occurred
before the single-use transition claim and before launch intent; no target
claim, launch intent, run directory, scientific process or result was created.
A fresh collector returned `active_count=0`, `legacy_terminal_success`, no
unknown-active state and the same sole selected pilot. The transition is
retained and will not be reused. No same-cycle retry was made, and no other
process or queue entry was modified.

The arithmetic subtotal remains **82.37608784754572% provisional and excluded
from submission evidence**. All 10 historical parents remain uncertified.

## First bounded parallel-v3 pilot launch: 2026-09-01 20:54--21:17 +08:00

The next complete no-launch preflight
`pv3_10500000_10531250_20260901T125404Z_5605a5ec` passed every global,
transport, prefix-absence, cross-node-lock, bundle, SLEPc micro-solve,
admission and late physical-core stability check. It selected node005 with
CPUs `1,2,8,9,10,11,12,13,14,15,16,17` and ended with
`preflight_only_complete`, `launch_performed=false`. A fresh collector then
created the O_EXCL single-use transition
`logs/stage1_v10k_transition_all4_w10_10500000_10531250_recert_r2_20260901T125810Z_9f11e5f1.json`,
SHA-256 `8bd3355bb8c25ea4042c31a343cf3605092d3fe35b1108c3a73ae0aee45fc328`
and transition identifier
`e9277bcbc64ddf82e661d58a285a5ba347b89dac125911fe7af09cc2191887b7`.

After a new root, Git-top-level, exact artifact-hash, transition-hash and
collector-state check, exactly one formal launch was issued. Its first-ranked
node002 candidate was rejected before mutation when a selected physical core
became occupied. The dispatcher safely continued its built-in node ranking and
accepted node001 only after a fresh candidate check, final preflight and
pre-intent stability check all passed. The active pilot is:

| Field | Verified value |
| --- | --- |
| Run identifier | `pv3_10500000_10531250_20260901T130244Z_9f946a31` |
| Prefix / interval | `all4_w10_10500000_10531250_recert_r2`; `[1.05, 1.053125]` |
| Node / CPU set | node001; `1,2,3,4,6,7,8,9,10,11,12,13` |
| Supervisor PID / start ticks | `257177` / `53428852` |
| GNU time PID / start ticks | `257351` / `53430065` |
| Solver PID / start ticks | `257352` / `53430067` |
| Launch-script SHA-256 | `1495c92e831dab5c7f07c8060e215c3157d2613f20de81e2e577c087078098c1` |
| Transition evidence SHA-256 | `8bd3355bb8c25ea4042c31a343cf3605092d3fe35b1108c3a73ae0aee45fc328` |
| Dispatch stdout | `/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/.direct_dispatches/stage1_v10k/pv3_10500000_10531250_20260901T130244Z_9f946a31/supervisor.stdout.log` |
| Dispatch stderr | same directory, `supervisor.stderr.log` |
| First heartbeat | `2026-09-01T13:12:36Z` |

The controller verified the fixed process identities and start ticks, exact
12-CPU affinity, process-group structure, global identity, and all 13 inherited
node/CPU lock descriptors and inodes. At the first heartbeat the solver was
alive at 100% CPU with approximately 5.0 GiB RSS. The dispatcher returned zero
only after `first_heartbeat_verified` at `2026-09-01T13:14:11Z`.

A subsequent full collector snapshot independently reported `active_count=1`
and no unknown-active state. With the first pilot occupying node001, its next
strictly selected independent candidate is
`all4_w10_07500000_07750000_recert_r2 [0.75, 0.775]`; that observation is not
itself launch evidence. A second slot requires the same complete no-launch
preflight, fresh O_EXCL transition and single formal request.

The active pilot has not yet produced certified scientific evidence. Its
success still requires solver exit zero, no watchdog event, finite and
converged eigenpairs, actual NPZ maximum relative residual at most `1e-7`,
canonical JSON publication last, non-overwriting transfer and matching remote
and local SHA-256 values. The **82.37608784754572% subtotal remains provisional
and excluded from submission evidence**, and all 10 historical parents remain
uncertified.

At `2026-09-01T13:24:29Z`, while slot1 was still verified active, the complete
no-launch preflight for the collector-selected slot2 candidate
`all4_w10_07500000_07750000_recert_r2 [0.75, 0.775]` ran as
`pv3_07500000_07750000_20260901T132429Z_bf6862c3`. It passed the active-peer,
capacity, global identity, prefix absence, cross-node NFS flock, remote bundle,
SLEPc micro-solve, admission and late physical-core checks. The final selection
was node005 with CPUs `0,1,2,3,4,5,6,7,8,9,10,11`, and it ended with
`preflight_only_complete`, `launch_performed=false`.

The immediately following collector call, which was required to revalidate
slot1 and write new slot2 transition evidence, encountered an SSH-channel
`EOFError` during its live read-only snapshot. It reported
`launch_performed=false`, `write_performed=false` and exited 2. A local
absence check confirmed that no transition file for the slot2 prefix was
created. Under the fail-closed transport rule, slot1 was classified
`UNKNOWN_ACTIVE` for this admission cycle and **no slot2 launch was attempted**.
No transition was claimed, no launch intent or target prefix was created, and
no running process or queue entry was modified. A future cycle must begin with
a new successful full collector snapshot before any further admission work.

At `2026-09-01T13:38:13Z`, a new slot2 pure preflight
`pv3_07500000_07750000_20260901T133813Z_422f5eb6` was started only after a
fresh collector had resolved the preceding transport uncertainty: it reported
`active_count=1`, the node001 slot1 process as the sole active parallel-v3 run,
and the same slot2 prefix as selected. The preflight completed successfully on
node004 with CPUs `3,4,5,6,7,8,9,10,11,12,13,14` and ended with
`preflight_only_complete`, `launch_performed=false`. After another root and
artifact-hash verification, the collector wrote the immutable O_EXCL
transition
`logs/stage1_v10k_transition_all4_w10_07500000_07750000_recert_r2_20260901T134300Z_5d9a67c1.json`,
SHA-256 `9ce07e933a8b15d8510b2333cf388ed68c8682ae58c8b0a649e10c07cd6bfc35`
and transition identifier
`8d6644f1846bad8b1c8b4c8b34bc40890583e304d64a09bb2d63033568d81124`.
A second independent collector snapshot again reported `active_count=1`, no
unknown-active state and the same selected slot2 candidate.

Exactly one formal request was then made as
`pv3_07500000_07750000_20260901T134808Z_4dc9dd87`. The dispatcher rejected the
first-ranked node002 and second-ranked node005 candidates when their selected
physical-core siblings became transiently occupied, then selected node004 and
completed its final preflight on CPUs `0,2,3,4,5,6,7,8,9,11,12,13`. The
post-preflight stability guard subsequently observed a selected physical core
at full sibling occupancy and stopped with `TransientCpuBusyError` at
`2026-09-01T13:51:54Z`. This occurred before the single-use transition was
claimed and before launch intent; no slot2 scientific process or result was
created. A fresh fail-closed collector pass returned `active_count=1`, retained
slot2 as the sole selected eligible candidate, and found no unknown-active
state. The transition evidence is retained for audit but will not be reused;
the next attempt must begin with another full pure preflight and a newly
generated transition. No same-cycle retry was made, and no other process,
affinity, priority or queue entry was modified.

The node001 slot1 computation remains the only active parallel-v3 V10k job.
The **82.37608784754572% subtotal remains provisional and excluded from
submission evidence**, and all 10 historical parents remain uncertified.

## Slurm-managed slot3 r3 terminal numerical failure: 2026-09-20 16:30 +08:00

Slurm job `19122`, run
`slot3_09750000_09875000_r3_slurm_20260919T163121Z`, completed its eigensolver
work for interval `[0.975, 0.9875]` but failed the pre-specified numerical
acceptance criterion.  Slurm recorded `FAILED/1:0`; the runner recorded
`solver_failed`, `solver_returncode_1`, with no watchdog event or cleanup
error.  The solver found 267 finite eigenpairs after 30,289.13 seconds of
setup and 27,163.15 seconds of solution time.  Its maximum relative residual
was `1.4489974908017947e-07`, above the required `1e-7` limit.

Independent local inspection of the recovered diagnostic NPZ reproduced the
same maximum.  Five of the 267 residuals exceed `1e-7`; the maximum occurs at
eigenvalue `0.9770237366292945`.  The recovered eigenvalue range is
`[0.9750139233165717, 0.9874919969004644]`.  These diagnostics are retained
to design a narrower follow-up decomposition, but they are not an accepted
spectral result.

No canonical JSON/NPZ/timing triplet was published, and neither
`published.json` nor the claim completion record exists.  The r3 prefix is
consumed and must not be resubmitted.  Eleven small terminal and diagnostic
files were recovered without replacing local files under
`logs/stage1_v10k_slurm_r3_slot3_09750000_09875000_failure_20260920/`; their
transfer declarations are retained in
`logs/stage1_v10k_slurm_r3_slot3_09750000_09875000_failure_manifest_20260920.csv`.
No automatic retry or replacement job was launched.

Static Stage 1 therefore remains `17/18`, all 10 historical TAMU V10k parents
remain uncertified, and the **82.37608784754572% subtotal remains provisional
and excluded from submission evidence**.

## Slurm-managed slot3 r3 launch: 2026-09-20 00:31--00:37 +08:00

The direct slot3 r2 attempt remains a terminal scheduler-conflict failure with
no scientific publication.  Because unreserved direct processes are invisible
to Slurm resource accounting, the replacement uses a scheduler-owned CPU
allocation under the fresh prefix
`all4_w10_09750000_09875000_recert_r3` for interval `[0.975, 0.9875]`.

The CPU-node topology is misreported to Slurm as 192 single-threaded sockets,
while the hardware exposes two logical threads per physical core.  The new
runner therefore requests 24 Slurm CPU IDs, reads the actual package/core
topology inside the allocation and binds the scientific solver to 12 distinct
physical cores.  Thirty focused tests, Ruff, Python compilation and shell
syntax checks passed.  Independent review found no remaining P0/P1 issue.

A first read-only preflight stopped safely because the canonical shared code
directory still contains the historical 19028/19029 solver.  No file or submit
identity was created.  The reviewed recovery was then isolated in the immutable
four-file code snapshot
`code_snapshots/stage1_v10k_slurm_r3_20260920`, leaving the historical solver
untouched.  A second default preflight verified the r2 terminal lineage, empty
r3 result/claim/intent targets, an empty V10k queue, an available global lock
and successful `sbatch --test-only`; it performed no write.

The unique submit operation non-overwritingly installed the four snapshot
files, reverified their identities, repeated `sbatch --test-only` against the
installed launcher, created the r3 submit intent and returned Slurm job
`19122`.  Run
`slot3_09750000_09875000_r3_slurm_20260919T163121Z` entered `RUNNING` on
`node002` with one node, one task, 24 allocated logical CPUs, 64 GiB and a
24-hour limit.  The runner selected CPUs `24-35`, which map to 12 distinct
physical cores, and the time wrapper and solver both retained that exact
affinity.  Heartbeat `000001` was published after 300.75 seconds at
2026-09-19T16:36:04Z; stderr remained empty and the solver had entered SLEPc
setup for the fixed 40,000 by 40,000 operator.

This is a verified scientific launch, not a completed spectral result.  No
canonical JSON/NPZ/time triplet exists yet.  The
**82.37608784754572% subtotal remains provisional and excluded from submission
evidence**, static Stage 1 remains `17/18`, and all 10 historical parents remain
uncertified until strict child reconciliation and the final merge succeed.

## Slot2 r3 terminal recovery: 2026-09-19 +08:00

A fresh slot3 launch invocation first reverified the canonical D-drive
repository and the fixed dispatcher, parallel-runner and eigensolver identities.
It then stopped before any transition claim or launch intent because its frozen
active-peer predicate still expected the slot2 processes on node001.  The
returned state was `BLOCKED` with `automatic_retry_forbidden=false`; no slot3
scientific process or result was created, and the invocation was not retried.

A subsequent read-only terminal reconciliation established that the apparent
process-set mismatch was a completed peer, not an orphaned or ambiguous run.
`all4_w10_07500000_07750000_recert_r3` finished at
`2026-09-14T04:29:38Z` with solver exit code 0, watchdog success, 245 finite
eigenpairs and maximum relative residual
`1.4323793178329385e-08`, below the pre-specified `1e-7` numerical criterion.
The certified interval is `[0.75,0.775]`, with eigensolver tolerance `1e-9`.

The three small canonical outputs were recovered without replacing any local
file.  Their local SHA-256 values match the terminal remote record:

- JSON: `9babf21a46188f3e47eda25542c716546afd5f6754558956ebb72677bd6f0dc2`;
- NPZ: `112f2a87d9d6b0097e68a1356d412886f110f9725c2dd7652d08257ba3141b97`;
- timing: `bc7a72677662d82e20b8c112a6a07edcf129c42ed10c83d309d51d04e2c803c0`.

The local NPZ independently reproduces the reported residual maximum and
contains only `eigenvalues`, `modal_energy` and `relative_residual`.  This is a
valid interval-level numerical result.  It does not yet change the formal
historical-parent count: parent-level accounting and the remaining recovery
intervals must be reconciled together before the provisional subtotal can be
replaced.  The **82.37608784754572% subtotal therefore remains provisional and
excluded from submission evidence**.

The slot3 admission model was then extended locally to distinguish the frozen
slot2 peer's still-running state from its fully certified terminal-success
state.  The running branch retains its process, affinity, inherited-lock and
heartbeat checks.  The terminal branch instead requires all seven nodes to be
free of V10k processes and binds the fixed receipt, runner, intent, claim,
completion, publication, exit and three canonical output records.  Twenty-three
focused tests and Ruff checks passed, and an independent review found no P0/P1.
The reviewed dispatcher SHA-256 is
`15b3459adf6fabcd6dcb8ea98b793e83a321f582c28103620bde715bfe46ce33`;
the parallel runner and eigensolver identities are unchanged.

A subsequent default invocation completed a new read-only slot3 plan with
`write_performed=false`.  It accepted the frozen slot2 terminal evidence,
observed an empty cluster V10k queue and no V10k process on any node, and found
the slot3 target, claims, intent, log, results and orphan state absent.  It
transiently selected node004 CPUs `0-11`; that instantaneous selection is not
reused.  No slot3 launch occurred in this cycle because the earlier pre-claim
blocked invocation had already consumed the cycle's single launch attempt.

## Slot3 r2 start: 2026-09-19 20:33 +08:00

The next cycle reverified the canonical repository and the reviewed dispatcher,
parallel-runner and eigensolver identities, then issued exactly one launch
request.  The fresh admission selected node003 CPUs `0-11` for
`all4_w10_09750000_09875000_recert_r2` over `[0.975,0.9875]`.  Run
`slot3_09750000_09875000_r2_20260919T123351Z` reached `RUNNING` with supervisor,
time-wrapper and solver PIDs `544663/544948/544949`; the process tree, exact CPU
affinity and all 13 inherited resource locks were verified before the admission
mutex was released.  The supervisor start tick is `208746714`.  The fixed
scientific settings remain tolerance `1e-9`, residual criterion `1e-7`, 64 GiB
memory limit, 300 s heartbeat and 82,800 s watchdog.  No second V10k launch was
attempted in this cycle; the first heartbeat and subsequent terminal state are
monitored read-only.

The first post-start heartbeat was subsequently verified at
`2026-09-19T12:48:34Z`.  The supervisor/time-wrapper/solver start ticks are
`208746714/208747902/208747904`; all three identities, the parent-child process
tree, CPU affinity `0-11` and 13 inherited locks remained exact.  Solver stderr
was empty, no orphan marker or canonical output existed, and the run remained
healthy and non-terminal.

## Slot3 r2 scheduler-conflict terminal state: 2026-09-19 23:25 +08:00

The runner later observed Slurm job
`19116|aiyw02|001|RUNNING|node003|node003` on its node and executed its
pre-specified non-interference shutdown.  Run
`slot3_09750000_09875000_r2_20260919T123351Z` finished at
`2026-09-19T15:25:03Z` with terminal status `terminated`, exit code 90 and
solver return code -15.  PETSc recorded receipt of SIGTERM while setting up the
shift-and-invert factorization; this is a scheduler-conflict termination, not a
converged eigensolution.

All three fixed V10k processes are absent, no orphan marker exists, and no
canonical JSON, NPZ or timing output was published.  The transition and prefix
claims are consumed and retain `automatic_retry_forbidden=true`; the prefix is
therefore not reusable and no automatic retry is permitted.  This run provides
no scientific evidence and does not alter the provisional Stage 1 accounting.

Read-only scheduler reconciliation confirmed that job 19116 used 48 CPUs on
node003 from 23:22:58 to 23:29:09 +08:00.  Slurm reported `CPU_IDs=0-47`; the
corresponding cpuset was `0-23,96-119`, which fully overlapped the V10k affinity
`0-11`.  The cluster uses `proctrack/cgroup`, `task/cgroup` and
`ConstrainCores=yes`, whereas a direct SSH process remains in the root cpuset
and is invisible to Slurm resource ownership.  No OOM, kernel kill or Slurm
kill of the V10k PIDs was found: the project runner detected the allocation and
terminated its own solver as designed.  A new long recovery run must therefore
use a Slurm-managed 12-CPU allocation or an administrator reservation; another
unreserved direct launch is not authorized.

## Slot3 bounded-parallel adapter: local preparation on 2026-09-14

To use otherwise-idle CPU capacity without disturbing the active node001
direct run, a narrow adapter was prepared at
`scripts/revision/stage1_v10k_slot3_parallel.py`.  Its only scientific target
is batch sequence 7, `all4_w10_09750000_09875000_recert_r2`, interval
`[0.975,0.9875]`.  It keeps the reviewed parallel-v3 scientific runner
unchanged, excludes node001 from selection, and preserves 12 CPUs, 64 GiB,
82,800 s watchdog, 300 s heartbeat, `tol=1e-9`, and the `1e-7` residual limit.

The adapter admits the frozen node001 slot2 chain only after checking its
intent, prefix claim, durable process identities, process tree, affinity,
thirteen inherited locks, fresh heartbeat, empty stderr, and absence of a
published result.  While a shared admission mutex is held, it repeats the
target-path, all-node process, cluster-wide V10k scheduler, slot2 identity,
capacity, target-resource, and lock-availability checks.  After process
creation it keeps the mutex until the new supervisor, GNU time wrapper, Python
solver, affinity, process tree, and thirteen inherited locks are observed.
All claim, index, intent, log, and final-result paths remain non-overwriting;
any ambiguity after claim creation is non-retryable and requires read-only
reconciliation.

Eleven focused tests, Ruff lint, Ruff format verification, and Python
compilation passed.  Two independent reviews found no remaining P0/P1 after
the cluster-wide V10k queue check and canonical CPU ordering were added.  No
remote preflight or scientific launch was performed in this preparation step.
The next action is a fresh default read-only invocation; `--launch` remains
unauthorized until that independent preflight succeeds.

## Practical slot1 r3 recovery: 2026-09-13

The current global `AGENTS.md` scope assumes a cooperating cluster operator and
forbids adding defensive infrastructure that does not address a reachable
project failure.  The earlier V5/V6 host-key self-attestation work therefore
remains historical audit evidence but is no longer the scientific launch path.
The operational checks retained here are those that change the launch decision:
canonical repository, absence of an active V10k run, unused target prefix,
readable input/runner/solver, free physical CPU cores, sufficient memory, exact
numerical settings, non-overwriting publication and a bounded runtime.

`scripts/revision/stage1_v10k_slot1_r3.py` was added as a fixed recovery entry
for `all4_w10_10500000_10531250_recert_r3`, interval `[1.05,1.053125]`, with
explicit lineage to the terminal scheduler-conflict r2 attempt.  Its default
mode is a zero-write plan; `--launch` is the only launch path.  Eleven focused
tests and Ruff lint/format passed.  The runner retains 12 physical CPU
representatives, a 64 GiB address-space limit, 82,800 s watchdog, 300 s
heartbeat, eigensolver tolerance `1e-9` and maximum accepted relative residual
`1e-7`; `--force` is not supported.

A fresh plan at 2026-09-13 08:31 +08:00 found no V10k process or queue entry and
an unused r3 prefix.  The sole launch selected node002 and created run
`slot1_10500000_10531250_r3_20260913T003238Z`.  Supervisor/time/solver PIDs were
455235/455348/455349 with start ticks 152576389/152577568/152577570.  All three
processes were observed on CPUs 0--11 with the 64 GiB limit and 13 inherited
locks.  The first 300 s heartbeat was published at 2026-09-13T00:37:07Z.

The run completed normally at 2026-09-13T13:14:12Z with solver exit 0,
watchdog inactive and empty stderr.  The interval contains 183 converged
eigenpairs over `[1.0500108342495396,1.053108073677681]`; its modal energy is
174.27502755668303, or 0.010950126054011146 of the Parseval total.  The maximum
relative residual is `8.088184398245415e-09`, below the fixed `1e-7`
requirement.  `/usr/bin/time` records 12:42:04 wall time and exit status 0.

The three canonical outputs were then recovered once with the repository's
non-overwriting transfer helper and installed only because all local targets
were absent.  Independent local size and SHA-256 verification matched the
remote terminal evidence:

| File | Bytes | SHA-256 |
|---|---:|---|
| `all4_w10_10500000_10531250_recert_r3.json` | 1,256 | `1f30bca9f498ba35e820db8c76e1407ee9f482f3705f9435663022711055e768` |
| `all4_w10_10500000_10531250_recert_r3.npz` | 5,190 | `c4434fb960a80099dc7fbd490eeb3a658cb2d066605e049f9bbb16573cc1723b` |
| `all4_w10_10500000_10531250_recert_r3.time.txt` | 1,321 | `caabaf002289ecbbb88fab97e7c6241abd7cb11854df578101c245c0119e334f` |

Local NPZ inspection independently confirmed 183 finite eigenpairs, the same
eigenvalue range and modal-energy sum, and the same maximum relative residual.
No automatic retry or second V10k launch was made.  This certifies the first
child only; sibling `[1.053125,1.05625]` must still pass before the historical
parent `[1.05,1.05625]` can be reconciled.

The **82.37608784754572% subtotal remains provisional and excluded from
submission evidence**.  All 10 historical parents remain uncertified: this
new child passes, but its sibling and parent reconciliation remain outstanding.

### Next fixed recovery entry

Because the reviewed V5 coordination path has no later explicit scientific
release, it was not used.  A second minimal fixed entry,
`scripts/revision/stage1_v10k_slot2_r3.py`, now targets
`all4_w10_07500000_07750000_recert_r3` over `[0.75,0.775]`.  Before any remote
connection it requires the existing claim-only reconciliation ledger for the
consumed r2 identity, including its recorded SHA-256, and the locally recovered
successful slot1-r3 result.  It otherwise retains the released slot1 resource
and numerical settings.  Its default remains read-only and only `--launch`
can start a run.  The new focused suite reported 23 passes; the joint slot1 and
slot2 regression reported 34 passes, with Ruff and Python compilation also
passing.  Independent review found no P0/P1 defect.  The entry deliberately
uses a single-active-V10k rule for this recovery step; a later parallel entry
must identify and admit an already running sibling explicitly rather than
silently weakening that rule.

One default invocation at 2026-09-13T14:13Z completed with exit 0 and no writes.
It found every node001--node007 V10k process and queue set empty, verified the
unused r3 target and both local prerequisites, and selected node002 CPUs
`0,2,3,4,5,6,7,8,10,11,12,13`.  A subsequent authorized `--launch` command was
not created locally because the execution approval review timed out before
process creation.  Consequently no remote connection, upload, launch intent,
run identifier or process was created; this is not an unknown-active state.
No same-cycle retry was made.

A new cycle at 2026-09-13T14:34Z reran the complete read-only plan.  All seven
nodes again had empty V10k process and queue sets, and node001 was selected.
The ensuing single `--launch` invocation succeeded as run
`slot2_07500000_07750000_r3_20260913T143813Z` for prefix
`all4_w10_07500000_07750000_recert_r3`.  The supervisor/time/solver identities
are PID 303005/303030/303031 with start ticks 157649495/157650251/157650253.
All three processes have exact affinity `0,2,3,4,5,6,7,8,9,10,11,12` and each
inherits the same global V10k lock plus 12 node001 CPU locks.  The first 300 s
heartbeat was published at 2026-09-13T14:42:38Z.  Solver stderr was empty,
the solver was using one CPU and about 5.0 GiB RSS, and no canonical JSON, NPZ
or timing output existed at the post-launch check.  This is the sole active
V10k computation and is not yet scientific evidence.

## Distinct-IP/shared-key mapping observation: 2026-09-11

A new unprivileged mapping observer was frozen after two audit findings were
closed.  Its source, tests, embedded helper and fixed-command SHA-256 values
were, respectively,
`dc2aaed840b4911965ad1f5e56d05c9dd8c5fca4ed5cd1bfa536035ebf8a640c`,
`44c3e8dae10cc4caaf0e41f59e9518d24419e5808344a395f6fcd4da1f65cc4a`,
`217ed262e40f849814157a2424ad9994a59f8ab58af604a7541437136dee3ccb`
and `e4415bff44086496b13ceeb7827ea5fe448835ae4c7666f00577ef21b7454b5f`.
The focused suite reported 46 passed tests and the frozen mapping/scope/base
regression reported 246 passed tests.  Ruff, formatting and the isolated
local-only entry passed.  Independent review approved exactly one diagnostic
invocation; that identity is now consumed and must not be replayed.

The invocation completed with process exit 0 and classification
`stable_distinct_mapping_with_shared_presented_keys`.  Controller stdout was
9,647 bytes with SHA-256
`5ffdbd48385f43a7c98d78251a0ee7bb778a4d13bee324e57c935e1866357cc4`;
stderr was empty.  The helper stdout was 41,264 bytes with SHA-256
`c190e4001fb211ffc5c1f7fe670f6aa449561373866332263326c2a093bee475`;
helper stderr was empty.  The helper ran as uid 1004 without sudo.  All outer
clients, transports, command streams and seals reported clean closure; no
retry was allowed or performed and the HPC password was suppressed locally
rather than forwarded to the unprivileged helper.

Both `getent ahosts` rounds mapped node001 through node007 one-to-one to
`10.141.0.1` through `10.141.0.7`.  `/etc/hosts` contained no row for those
names and the observed NSS order was `files dns`.  Name-target and numeric-IP
keyscan results agreed in both rounds.  Every distinct IP presented the same
ECDSA fingerprint,
`SHA256:h70jARBrAh9OmOO5ZuMqGReLWRb+BVCLNOHvtbOg7Fg`, and the same ED25519
fingerprint, `SHA256:H3ukDEpx0AYH4EYeseU7F3QpnlL9MZg5mqa+NEDoLE8`.

This removes the common-IP alias explanation and shows that the previously
stored ECDSA key is still presented by every endpoint.  It therefore supports
the diagnostic inference that the earlier changed-host-key failure on an
ED25519-forced path was an algorithm/record-type mismatch rather than evidence
that the stored ECDSA key had been replaced.  It does not establish why two
host keys are shared across seven machines, authenticate each physical node,
or approve the ED25519 key.  Shared keys authenticate a node group rather than
an individual node unless an additional node-identity mechanism is bound.

The helper made 28 unauthenticated keyscan process invocations; DNS/NSS and
network/log side effects may have occurred and exact connection counts were
not observed.  It did not authenticate to an internal node, execute an
internal command, elevate privilege, edit known_hosts/project files or start
a scientific process.  Before runtime V6 can be released, either independent
administrator/BMC/configuration evidence must explain the shared-key design,
or a separately reviewed group-key plus fixed name/IP plus read-only node
self-identity contract must be established without changing known_hosts.

The **82.37608784754572% subtotal remains provisional and excluded from
submission evidence**, and all 10 historical parents remain uncertified.

## Parallel slot 3 read-only admission: 2026-09-14 01:09 +08:00

The first default invocation stopped before any write because the local peer
validator expected `run_id` and `runner_sha256` in the active direct runner's
`runner.json`.  The production direct-runner schema stores those two fields in
`receipt.json`; `runner.json` stores the wrapper and solver identities, process
group, commands, inherited locks and log paths.  A focused read-only probe
confirmed that the receipt, launch intent, prefix claim, three fixed process
identities, CPU affinity, 13 inherited locks and heartbeat all remained
consistent.  The validator and its fixture were aligned with that actual
schema while retaining the authoritative receipt checks.  Two negative tests
also confirm that changing either receipt field remains blocking.  Thirteen
focused tests and Ruff lint and format checks pass.  The corrected dispatcher's
SHA-256 for the next-cycle identity check is
`1a351727dce6866354e192af90e5cc81dd5968cd157e3303322694f88844708f`.

A fresh default invocation then completed the full read-only admission with
`write_performed=false`.  The active node001 child remained healthy with a
2026-09-13T17:08:20Z heartbeat, and the cluster-wide V10k queue was empty.  The
plan selected node002 CPUs `0,1,2,3,5,6,7,8,9,10,11,12` for
`all4_w10_09750000_09875000_recert_r2` over `[0.975,0.9875]`; no claim, intent,
log, process or result was created.  A launch is eligible only after a new
cycle repeats all decision-changing checks successfully.

The next-cycle launch request reached the lock-held second plan but stopped
before a transition claim with `automatic_retry_forbidden=false`.  Its node002
process scan had counted the admission holder itself because the holder's
command line contained the literal lock basename
`stage1_v10k_admission_v3.lock`.  No scientific runner was started and no
same-cycle retry was made.  The unchanged lock path is now passed to the
holder as URL-safe base64 and decoded internally, so its command line cannot
match the V10k process probe.  Fourteen focused tests and Ruff checks pass;
the corrected dispatcher SHA-256 is
`0af5ebb1ae355295e9b650952a157440b458ea9cd95875ad110752b953594223`.
The next cycle must return to a default read-only preflight before any later
launch attempt.

That new-cycle default preflight completed successfully at 2026-09-14 01:50
+08:00 with `write_performed=false`.  It confirmed no target, claim, intent,
log, result, orphan, cluster-wide queue entry or unexpected V10k process; the
node001 peer heartbeat was 2026-09-13T17:48:32Z and all fixed identities and
locks matched.  The transient plan selected node005 CPUs
`3,4,5,6,7,8,9,10,11,12,13,14`; it created no persistent state and will not be
reused.  Only a subsequent new cycle may make one launch request after
repeating the full checks.

The **82.37608784754572% subtotal remains provisional and excluded from
submission evidence**, and all 10 historical parents remain uncertified.

## V6 group-scoped identity census contract and consumed live diagnostic: 2026-09-11

The two-round node self-identity census completed local adversarial review and
was frozen without live access at source SHA-256
`609f22bda36d7553276b80114217f238ba13f9c1b01534a2e90ed6909d544f9b`
and focused-test SHA-256
`909dafe2d422088ac6a522c833cfc1e6539521f41ac7dddd03e4ccde5eb84b2f`.
The focused, four-module joint and expanded suites reported 91, 337 and 425
passing tests respectively; Ruff, formatting, compilation and both default
zero-action entry points passed. The fixed dependency identities were
reverified immediately before the only live request.

The contract binds the same stable 4,011-byte root `known_hosts` content to
SHA-256 `76c9705d7ea6d49d6e6c2d60f0bf13103559189990c9bd9bfff2d1d8e163cbf0`,
root:root ownership, regular-file type, non-group/world-writable permissions,
and exactly one unmarked historical ECDSA key for each node alias. Fourteen
unique operation challenges bind the master challenge, operation index,
round, node name and numeric IP. Even a complete result is explicitly limited
to shared-credential group corroboration; it cannot prove per-node physical
identity, create an independent trust root or authorize science.

The one live read-only request exited with code 2 and empty stderr. Its
controller stdout was 1,836 bytes with SHA-256
`6dabcb42be9bd7e7cf9bdfe3e0ba3f286ccd45974e3c9ea02c62aa9a78b3bf53`.
The outer compact summarizer failed to retain the response classification, so
the existing evidence cannot locate the stop among local safety, outer
transport or internal-helper stages. The request is treated conservatively as
a consumed indeterminate diagnostic and was not retried. A local post-check
found no remaining census process or repository-venv Python process. No
scientific launcher was available to this diagnostic and no scientific result
was created; SSH, sudo or audit-infrastructure log side effects cannot be
excluded.

Consequently the local census contract remains reusable, but this live result
does not populate a host inventory, does not release V6 admission and does not
authorize a new V10k child. The **82.37608784754572% subtotal remains
provisional and excluded from submission evidence**, and all 10 historical
parents remain uncertified.

## Internal compute-node host-key scope observation: 2026-09-11

No Stage 1 collection, admission, dispatch, or scientific launch was performed
during this observation.  A predecessor observer identity
`da665923d20397559b922d0b408baa2c007f9742ef3c3fba4936e6464d8eae3b`
was invoked without the required isolated-controller flags and stopped locally
before a connection.  Its stdout SHA-256 was
`049f34b90924d4da57ed9977e0f65abff0997df636887afd97cabb7aeaf3dc76`;
the reported remote-exec and stdin-write counts were both zero.  That identity
is consumed and was not replayed.

The corrected observer and its focused tests were frozen at SHA-256
`937fd7dd68d9be20fa81d3ee0e2cc57289f13f0ac95daae5bba38915594b4347`
and `df511b8a1ed39cd2a85433b31d9648609d072da81f14b45a8f2699730334277c`.
The frozen one-round base diagnostic was
`440b0f837cc666bdf00db2e6aadb29474c3b7f5eabbe898c8060fd3421ea6493`.
The fixed remote helper and command identities were
`8781db938502fa1ecf244196ec30a00b56974c6e60aabc7a19355ee897657471`
and `2b3ad7667b3ad237b542b1738853e93b398f3c5f16b9a468dde6a9fa189d8714`.
The focused and frozen-base suites reported 200 passed tests; Ruff, formatting,
and the isolated default local plan passed.  Two independent reviews approved
exactly one diagnostic invocation, but did not approve any host key or
scientific execution.

That single invocation used `D:\miniconda3\python.exe -I -B -S` and completed
with process exit 0.  Controller stdout was 5,869 bytes with SHA-256
`f333b70a683a530050225ee28b2867c4325cebd49e3d34e07cb11cfe2a331478`;
controller stderr was empty with SHA-256
`e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`.
The event was `hpc_internal_hostkey_scope_observation_completed`.  The
remote-helper stdout was 22,197 bytes with
SHA-256 `2965b0596c7b45c6de5c052f4b054f914c3c7bec34640b36184896e82cc654b5`.
The event was classified
`stable_scope_observation_with_differences` and
`diagnostic_complete=true`; retry was neither allowed nor performed.

The `/root/.ssh/known_hosts` snapshot was identical before and after the two
rounds: device 2052, inode 807829040, 4,011 bytes, mtime_ns
1751798334984258041, regular mode 0644, uid/gid 0/0 and content SHA-256
`76c9705d7ea6d49d6e6c2d60f0bf13103559189990c9bd9bfff2d1d8e163cbf0`.
Every name from node001 through node007 had the same unmarked stored ECDSA
fingerprint, `SHA256:h70jARBrAh9OmOO5ZuMqGReLWRb+BVCLNOHvtbOg7Fg`.  Every name also
offered the same ED25519 fingerprint in both keyscan rounds,
`SHA256:H3ukDEpx0AYH4EYeseU7F3QpnlL9MZg5mqa+NEDoLE8`, with no unmarked matching
ED25519 trust entry.

The inspected `/usr/bin/ssh-keygen` identity had inode 1389, size 419,208 and
SHA-256 `67837aedc4a5e33675f31627bcde0235562536b359970feba3940648d05bcc4e`;
the inspected `/usr/bin/ssh-keyscan` identity had inode 1574, size 441,024 and
SHA-256 `1a25c6da37bdc5e9cec837ea4cf41d62eba3ba156982bee1c849ed31d23ed543`.
Both reported device 2052, uid/gid 0/0, mode 33261 and mtime_ns
1565314847000000000.  Password material existed only in the child
`ProcessStartInfo.Environment`, was removed after connection establishment,
and its buffer wipe was attempted.  The outer command channel, GPU2 and HPC
transports, clients and seals all reported closed.

This is diagnostic scope evidence only.  It cannot distinguish shared host
keys from aliasing, a common SSH endpoint, an image-wide key, or a legitimate
or illegitimate rotation, and it is not an independent trust root.  The helper
made 14 `ssh-keyscan` process invocations; network connections may have occurred
and the exact TCP count was not observed.  No authenticated internal SSH or
internal remote command was used, no direct known-hosts or project write was
made, and no scientific process was started.  Infrastructure logging and sudo
credential-cache effects are explicitly not excluded.  The next admissible
step is independent node-name/IP/physical-node mapping and rotation-record
verification from a cluster console, BMC, managed configuration source, or a
separately signed administrator channel.  The observation must not be promoted
to a formal host-key inventory and must not authorize runtime V6.

The **82.37608784754572% subtotal remains provisional and excluded from
submission evidence**, and all 10 historical parents remain uncertified.

## Runtime V6 local contract and node001 host-key diagnostic: 2026-09-11

The Stage 1 V10k runtime V6 contract and its exact 17-suite local regression
passed 439 tests.  This is local control-plane evidence only: no runtime V6
remote admission, dispatch or scientific launch was attempted, and no remote
project object was written.  The frozen local identities are:

- contract `65c965e49ba89db0cfab79ca6b733080539f96f5ae5333b814940864c0fb202e`;
- root helper `3c8237988343dbf12a929dfc2ffab024dfed2815f13ff53f7d702decf35d92a9`;
- driver `30d85214400e9ce7ef4677501983e34a739595eb97947a2f42ab1d2b88811644`;
- supervisor `2f830cca215bb9b77775db5737c26c50dbd021eb27f760c9ec7d70d63bb46749`;
- dispatcher `df0581eeb7441ef52a24d348fb26bbdedb0cfc569895727d655c522d226319c6`;
- coordinator `6f517a68a0ca2b7359a4a07aa8872408d934deb3c6a3d531a0ba44972d39270d`;
- tests `48d9ba20d9edebcbb101fac3ae1f8150eb1abbac04aeacfe4976268e72f9364c`.

The reviewed internal host-key collector v2
`924818a446364bd9c77da2866e983c23df14ea5b10399e4f8e1b5a817e5edcf0`
then failed closed in the live environment; its local assumptions did not
generalize to the current node001 trust state.  The collector was not retried.
A separately reviewed, single-use first-failure diagnostic
`440b0f837cc666bdf00db2e6aadb29474c3b7f5eabbe898c8060fd3421ea6493`
was run exactly once.  It accurately captured
`REMOTE HOST IDENTIFICATION HAS CHANGED`, identified the offending ECDSA entry
as `/root/.ssh/known_hosts:6`, and recorded the currently presented ED25519
fingerprint as `SHA256:H3ukDEpx0AYH4EYeseU7F3QpnlL9MZg5mqa+NEDoLE8`.
This localizes a trust-record mismatch but does not approve the presented key
or establish why it changed.

No automatic or command-level retry, remote project write, Stage 1 scientific
process or result publication occurred.  These observations are operational
diagnostic evidence only and are excluded from scientific and submission
evidence.  The **82.37608784754572% subtotal remains provisional and excluded
from submission evidence**, and all 10 historical parent intervals remain
uncertified.

## Claim-aware controller validation and slot1 terminal diagnosis: 2026-09-08 12:57 +08:00

The claim-aware recovery collector and coordinator were completed without
changing the frozen parallel-v3 dispatcher, runner, solver or base batch.  Two
independent reviews first found and then closed three fail-closed evidence
defects: executable dependencies are now hashed before any project module is
loaded or any SSH session can open; the live claim-only audit is mandatory for
both planning and launch validation; and its SHA-256 is recomputed over the
complete multi-record audit rather than a single extracted record.  Missing or
altered audit objects, unresolved records, a non-unique consumed-r2 record, and
dependency drift all stop before launch.  The final focused suites passed 54
collector/coordinator tests and 17 non-temporary dispatcher tests; Ruff and
Python compilation also passed.  The fixed code identities at the final live
diagnostic were:

- coordinator: `4502adfc8225054dd01edf3ff4433ebba6d68140d39770d1eeaf5437638ed0da`;
- collector: `b92a294a644603f4011a0a988a90986b314ef6d4402b60984f7b970d5fdc3e9b`;
- dispatcher: `d38ff6c0c2f3f62bcf5b668b14a3cc3bdc81b98870a9e27f9a69444efaa9cf3c`.

Four fresh read-only GPU2-to-HPC observations then agreed on zero active V10k
executions, capacity three, a certified consumed-only slot2-r2 claim, a
terminal successful legacy child, and no launchable row.  The final snapshot
SHA-256 was
`3d00652cf564520cd1e9b262f20931bcc88cc869e215bb6fbb760ff0ffb75721`;
the complete live claim-audit SHA-256 was
`b74d36e793608f87831640a24fce9c4a33ec95ca5eb4dc1fc56eeff8bfae4fcd`.
No transition evidence, remote object, process, queue entry or result was
created or changed by these observations.

The sole pilot record is now an unambiguous terminal failure, not an active or
unknown execution.  Its fixed identity and terminal facts are:

| Field | Verified value |
| --- | --- |
| Prefix / interval | `all4_w10_10500000_10531250_recert_r2`; `[1.05, 1.053125]` |
| Run / node | `pv3_10500000_10531250_20260901T130244Z_9f946a31`; node001 |
| Transition ID | `e9277bcbc64ddf82e661d58a285a5ba347b89dac125911fe7af09cc2191887b7` |
| Transition evidence | `8bd3355bb8c25ea4042c31a343cf3605092d3fe35b1108c3a73ae0aee45fc328` |
| Transition claim | `4c8cf966755845cbbc4079d26d4181ea38c2c1709dfdcdbe142b490d3c19b558` |
| Terminal record | `67a8642f7d252486f41e0d7516272d63042b66261d351efc87340c844ae76c68` |
| Exit | status `terminated`; supervisor exit 90; solver return code -15 |
| Scientific publication | absent (`published.json` and `complete.json` absent) |
| Supervisor stderr | empty, SHA-256 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| Solver stderr | 3,035 bytes, SHA-256 `b9a6380345975dfd5169f26dec8826c34bdb1c78d91bd3fd61f7e646c9438332` |

The runner stopped itself after two external jobs owned by `ning` entered
`CONFIGURING` on node001: jobs 19077 and 19078.  Thus the immediate cause was
the shared-cluster scheduler-conflict guard, not a residual-gate or eigensolver
failure.  Earlier immutable transition evidence
`logs/stage1_v10k_transition_all4_w10_07500000_07750000_recert_r2_20260901T152230Z_b684d2e1.json`
(SHA-256
`12a725c2a83ac13423c42d2215df7d66c0efc25ce12b145cfa15b51cbbfde621`)
independently records this run as `running_first_heartbeat_verified`, with a
heartbeat at `2026-09-01T15:18:08Z`.  That proves the launch and isolation
machinery operated before the later infrastructure conflict, but it is not a
successful scientific terminal result.

The failed r2 prefix is permanently consumed and excluded from scientific
evidence.  The current coordinator correctly returns
`pilot_terminal_failure_requires_manual_resolution`; no r3 preflight or launch
was attempted.  Recovery requires an immutable terminal-failure reconciliation
record, a new slot1 prefix and a dependency rebinding that restores a genuine
three-way successful pilot before regular rows are released.

The **82.37608784754572% subtotal remains provisional and excluded from
submission evidence**, and all 10 historical parents remain uncertified.

At the `2026-09-01T13:56:12Z` monitoring cycle, the local repository root and
all fixed dispatcher, runner, coordinator, collector, batch, solver and
collection-ledger hashes were verified before remote access. The required
first read-only collector then failed closed because its live-run probe
returned `rc=-1` with empty stdout and stderr. It reported
`launch_performed=false`, `write_performed=false` and exited 2. This cycle is
therefore classified `UNKNOWN_ACTIVE`: no pure preflight, transition creation
or launch was attempted, and no process, affinity, priority, lock or queue
entry was changed. The next cycle must start with a wholly new collector
snapshot; no conclusion about slot1 liveness or slot2 eligibility is carried
forward from this failed observation.

The next fresh collector at `2026-09-01T14:26Z` resolved that observation
failure. It again found exactly one healthy active parallel-v3 run (slot1 on
node001), no unknown-active state, and selected
`all4_w10_07500000_07750000_recert_r2 [0.75, 0.775]`. The wholly new pure
preflight `pv3_07500000_07750000_20260901T142959Z_74d48949` passed every
transport, identity, prefix-absence, capacity, cross-node-lock, bundle,
SLEPc micro-solve, admission and late CPU-stability check. It ended with
`preflight_only_complete`, `launch_performed=false` on node005, CPUs
`0,1,2,3,4,5,6,7,8,9,10,11`.

A new collector snapshot then wrote the O_EXCL transition
`logs/stage1_v10k_transition_all4_w10_07500000_07750000_recert_r2_20260901T143330Z_a51c9f70.json`,
SHA-256 `e31351fcd71e9537b757eb10f518bd30dafb9f31a671d896f20f90f3546d1e2a`
and transition identifier
`87f2d5620e5b67549a55e819a7cb3457c2ee05db4f52af8e094f1d63b3c66edf`.
After another complete local-hash check and a second independent collector
snapshot, exactly one formal request was made as
`pv3_07500000_07750000_20260901T143904Z_f85e93f1`. It selected node005 and
passed final preflight on CPUs `0,1,2,4,5,6,7,8,9,10,11,12`. The subsequent
post-preflight stability guard observed one selected physical core at full
sibling occupancy and stopped with `TransientCpuBusyError` at
`2026-09-01T14:42:43Z`, before transition claim and before launch intent. No
slot2 process, run directory or scientific result was created. A final
collector confirmed `active_count=1`, no unknown-active state, and the same
slot2 selection. The transition is retained for audit and will not be reused;
no same-cycle retry was made and no other process, affinity, priority, lock or
queue entry was altered.

Static batch-order review confirms that, once slot2 reaches a verified first
heartbeat, the next independent pilot is
`all4_w10_09750000_09875000_recert_r2 [0.975, 0.9875]`. The adjacent slot2
sibling `[0.775, 0.8]` remains dependency-blocked until slot2 has a complete
scientific success, non-overwriting collection and shared-boundary review.
This scheduling fact does not change the scientific status: the
**82.37608784754572% subtotal remains provisional and excluded from submission
evidence**, and all 10 historical parents remain uncertified.

At `2026-09-01T15:18:57Z`, a fresh collector first reconfirmed exactly one
healthy active run (slot1), no state ambiguity and the unchanged slot2
selection. The new slot2 pure preflight
`pv3_07500000_07750000_20260901T151857Z_d6d90a0c` then completed successfully
on node004 with CPUs `3,4,5,6,7,8,9,10,11,12,13,14` and
`launch_performed=false`. A subsequent collector wrote the O_EXCL transition
`logs/stage1_v10k_transition_all4_w10_07500000_07750000_recert_r2_20260901T152230Z_b684d2e1.json`,
SHA-256 `12a725c2a83ac13423c42d2215df7d66c0efc25ce12b145cfa15b51cbbfde621`
and transition identifier
`11583e40e4b1796629df96661df8ba1738714885c5c251f0e22f081099281a01`.
All fixed local identities, the transition hash and a second independent
collector snapshot were reverified before the sole formal request.

The formal request
`pv3_07500000_07750000_20260901T152801Z_1e962d78` selected node003 and reached
the immutable transition-claim point at `2026-09-01T15:33:21Z`, using CPUs
`0,3,4,5,6,7,8,9,10,11,12,13`. The immediately following CPU-stability sample
observed one selected physical-core sibling at full occupancy and stopped with
`TransientCpuBusyError` at `2026-09-01T15:33:43Z`. The dispatcher reported no
launch receipt and `run_may_still_be_active=false`; a subsequent collector
found only slot1 (`active_count=1`) and no slot2 scientific process. However,
because the single-use transition had already been claimed, the protocol
requires this dispatch to remain **UNKNOWN_ACTIVE** and forbids every automatic
retry, even though the current process scan is negative. No launch intent,
run directory or result was reported. Further action is restricted to
read-only reconciliation of the immutable claim, prefix state, all-node process
absence and any terminal evidence; slot2 admission is suspended until that
ambiguity is explicitly resolved.

The **82.37608784754572% subtotal remains provisional and excluded from
submission evidence**, and all 10 historical parents remain uncertified.

## Slot2 claim-only reconciliation: 2026-09-07 19:37--19:48 +08:00

The canonical repository root and the fixed dispatcher, runner, coordinator,
collector, batch and collection-ledger SHA-256 values were reverified before
remote access.  The ordinary read-only collector returned `active_count=0`
and no selected row.  That compact plan is not sufficient to clear the earlier
slot2 ambiguity because the current collector enumerates launch intents but
does not independently enumerate claim-only transition records.

A dedicated read-only GPU2-to-HPC probe then inspected the fixed slot2 identity
`all4_w10_07500000_07750000_recert_r2`, run
`pv3_07500000_07750000_20260901T152801Z_1e962d78`, and transition
`11583e40e4b1796629df96661df8ba1738714885c5c251f0e22f081099281a01`.
The transition claim and its prefix index both remain regular JSON files.  They
have identical payloads and identical SHA-256
`c5658c876e3f8197b69ad557196d796ea9498071d0262a2dc12c98033cd03208`,
which bind interval `[0.75, 0.775]`, node003 and CPUs
`0,3,4,5,6,7,8,9,10,11,12,13`.  The immutable payload itself states
`automatic_retry_forbidden=true`.

Two independent identity samples on every node from node001 through node007
found no process containing the fixed prefix, run ID or transition ID.  The
normal V10k scans and all per-node V10k queue views were empty.  The launch
intent, dispatch directory, run directory, runner prefix-claim directory and
canonical result paths were absent.  No holder was found for the admission
lock, node003 V10k lock or the 12 claimed CPU lock files.  Both SSH host-key
digests matched their pinned values.  Thus there is strong evidence that no
scientific computation was launched, while the single-use prefix ownership is
still durably consumed.

Static code review confirmed that parallel-v3 has no existing safe recovery
entry for the state “transition claimed, launch intent absent”.  Slot2 remains
fail-closed and must not be retried as `recert_r2`; neither claim file may be
deleted, overwritten or ignored, and no launch intent may be synthesized.
Admission and launch remain suspended until a claim-aware, non-overwriting
reconciliation record and corresponding collector/dispatcher handling are
implemented and verified.  Any later scientific retry must use a new revision
identity (at least `recert_r3`) with explicit lineage to this pre-science r2
attempt.

The **82.37608784754572% subtotal remains provisional and excluded from
submission evidence**, and all 10 historical parents remain uncertified.

## Slot2 immutable reconciliation and recovery amendment: 2026-09-08 09:26 +08:00

A new read-only reconciler was added at
`scripts/revision/reconcile_stage1_v10k_claim_only_v1.py`.  Its SHA-256 at the
time of reconciliation was
`d0bc759ce59b070b086c109af53e575826f19235cea5fd9ce081a62454ea739c`.
The fixed dispatcher, runner, coordinator, collector, solver, base batch and
transition-evidence hashes were verified before any remote access; six focused
offline tests and Ruff completed successfully.

The first live invocation used the repository `.venv` and stopped before a
connection because Paramiko was absent.  No remote read or write occurred.
The established D-drive controller interpreter was then used for two complete
read-only GPU2-to-HPC probes.  Both probes verified the exact claim/index
bytes, absence of launch/run/published state, two all-node process samples,
target-lock-holder absence, empty target queue evidence and both pinned SSH
host keys.  Neither probe launched or modified a remote process or object.

The second probe created the local O_EXCL ledger
`logs/stage1_v10k_claim_only_reconciliation_all4_w10_07500000_07750000_recert_r2_v1.json`.
Its file SHA-256 is
`bc77eced7d85ea22ad12e02adefd3e9178a8ca4f21e0b7c11094926413b1d33e`,
its canonical payload SHA-256 is
`72f40182bbff3a57249bb113b95a1d77581caf05564f7915f480443c78974a37`,
and its raw-observation SHA-256 is
`3844225ad00902b313301495dc99112e0a2d1f7f4b375d25e3878cd1136f0a48`.
An independent local readback confirmed the file is read-only, its inner
payload hash recomputes exactly, and both remote claim objects retain SHA-256
`c5658c876e3f8197b69ad557196d796ea9498071d0262a2dc12c98033cd03208`.

The immutable base CSV was not edited.  A separate recovery amendment was
created at
`configs/stage1_v10k_parallel_recovery_amendment_20260908.json`, SHA-256
`e42fe942dfa40bd61d404050e34bb41edb9e2047d2115bdb2a0e7d8a755e4e6f`.
It replaces only logical sequence 5 in the effective in-memory graph with
`all4_w10_07500000_07750000_recert_r3`, preserves every scientific and resource
setting, binds the exact consumed r2 prefix/run/transition/claim, and rebinds
the sequence-6 sibling and sequence-7 pilot predecessor to r3.  The amendment
itself is excluded from submission evidence.  No r3 preflight or launch has
yet been attempted; admission remains blocked until the new claim-aware
collector, coordinator and dispatcher pass their focused and end-to-end
tests.

The **82.37608784754572% subtotal remains provisional and excluded from
submission evidence**, and all 10 historical parents remain uncertified.

## Slot1 terminal-failure ledger: 2026-09-08 18:38 +08:00

The terminal reconciler was revised after two earlier write-mode observations
ended before local publication because of transient SSH transport failures.
The final implementation discards an incomplete whole observation, never
reuses any partial probe, performs no command-level retry, and accepts only a
closed set of transport exceptions. At most four fresh observation attempts
may be used to obtain two complete observations. An independent adversarial
review found and closed an embedded-message spoofing defect before live use.
The frozen identities used for the live reconciliation were:

- reconciler SHA-256
  `be31d4843545035225f544f5b644243be2a29d60d7a9042615b549286db209cc`;
- focused-test SHA-256
  `b29618cf4408776db4fff82a88b841b1426213f472505392e019cf70715c58a2`;
- frozen v2 collector SHA-256
  `b92a294a644603f4011a0a988a90986b314ef6d4402b60984f7b970d5fdc3e9b`.

Forty focused tests, Ruff and Python compilation passed. A default read-only
live invocation then obtained two complete independent observations with zero
discarded transport attempts. It reported snapshot SHA-256 values
`ecac184a812223144a856185b7d8e0b4c36fc2dc7b8bdfcf5225ea51c318cc8f`
and
`bf998218ff3755589bbba08cf36af037f0452d136eba4887d191d0324606695c`;
no local or remote object was written by that invocation.

A separate fresh process reverified the canonical D-drive repository, all
three code identities and target absence, then reacquired two complete
independent observations. They had snapshot SHA-256 values
`d1c4279959e48855746dab242cdd18bd810861151c03d8c1cfe8466f9088f3d8`
and
`409c29c532aeda3d51788bbe6f3b70934cb5e003acd2cca711638c7c71a8ce1c`;
again, zero transport attempts were discarded. Only after both observations
agreed did the process create the O_EXCL local ledger
`logs/stage1_v10k_terminal_failure_reconciliation_all4_w10_10500000_10531250_recert_r2_v1.json`.
Its file SHA-256 is
`c76ef64131bd7b6a704962ebc5dfa141785d2cdf191783d23b5b3ea21abd7713`,
and its recomputed canonical payload SHA-256 equals its declared value
`8b1bdeb6b901733205bad4ed4eb08bc03b12e5a8b6390b8d720fbc7d35ced51b`.
The 22,334-byte ledger is read-only. No launch, process control, remote
persistent mutation or scientific publication occurred.

The ledger confirms that
`all4_w10_10500000_10531250_recert_r2` is a terminal scheduler-conflict run
with no published scientific result. The consumed r2 prefix is permanently
ineligible as a scientific dependency. Any replacement must use a fresh r3
identity and retain lineage to this ledger. The
**82.37608784754572% subtotal remains provisional and excluded from submission
evidence**, and all 10 historical parents remain uncertified pending successful
child reconciliation.

## V5 local control-plane review: 2026-09-10

No remote collection, admission or scientific launch was performed during this
review.  The earlier stale cross-fingerprints, missing `re` import and
non-canonical UTC test fixtures were repaired.  The six focused suites then
reported 175 passed tests; Ruff lint and format checks passed.  The current
local candidate identities are:

- collector v1 `21ee873a52a70e4191e9fac706556962af4b3467aaab6577e4b37f0762f3f606`;
- collector v2 `844a36d637274caa88652324055996f4f481f5e050430fd60a16c3f22ebe1134`;
- collector v3 `4c5ac9453b705bc6cde6d55b72f3fa7c6833998e5162850867d0e0f0180f87b0`;
- isolated bootstrap `9a4288b68283b3896edbe85903286e1a2a66c70a3641755e076a041bdc04f454`;
- dispatcher `46a0fdee4efeef8189ce9cd92b48d46c0fae77d7421932620e66f0747cc00d5e`;
- coordinator `6e1a59e35794524b0baf92482b6e2cd8a1be6d350d9347875c523f85e8c81d8a`;
- runner `e93087dfecd3b55bda83ba68e254566892f174e416eef9309dec0646aafa1455`.

An independent adversarial review did not release this candidate.  Its proposed
held-file-descriptor wrapper still invokes an unpinned `/usr/bin/env` and Bash
before the wrapper can verify them, and asks the not-yet-trusted `sha256sum`
binary to attest to itself and the target executable.  That is a circular trust
bootstrap and remains release-blocking even if the empty identity constants are
later filled.  The empty constants do currently stop execution before a remote
connection or invocation-claim consumption, so the candidate remains safely
fail-closed.  Only a separately designed, read-only identity-acquisition and
trust-bootstrap repair is authorized next; no Stage 1 scientific launch is
authorized from these files.

The **82.37608784754572% subtotal remains provisional and excluded from
submission evidence**, and all 10 historical parents remain uncertified.

## Slot3 lower-half r4 recovery running: 2026-09-21 10:09 +08:00

The r3 interval `[0.975,0.9875]` failed its prespecified residual test in
Slurm job `19122`: 5 of 267 eigenpairs exceeded `1e-7`, with maximum
`1.4489974908017947e-7`; no canonical result was published. Its consumed
prefix was not reused. The immutable recovery decomposition is recorded in
`configs/stage1_v10k_slot3_r4_split_20260920.json`. It follows the existing
midpoint-first rule: compute `[0.975,0.98125]` first, then its sibling
`[0.98125,0.9875]` only after the first child passes and the shared boundary
has been reviewed.

Fresh lower-child prefix `all4_w10_09750000_09812500_recert_r4` was submitted
once after the default read-only preflight found the target absent, the r3
terminal-failure lineage intact, no conflicting V10k queue entry, an available
global lock, and successful Slurm `test-only` admission. The submission path
installed its separate five-file snapshot without replacement, repeated
preflight on that installed snapshot, and created one submit intent. Slurm job
`19140` is `RUNNING` on `node001`; run ID is
`slot3_09750000_09812500_r4_slurm_20260920T232334Z`. Scheduler resources are
one CPU node, one task, 24 allocated logical CPUs, and 64 GiB for 24 hours,
with `singleton` and `no-requeue`. The solver is bound to 12 distinct physical
cores through logical CPUs `24-35`, with `tol=1e-9`, residual limit `1e-7`,
300-second heartbeat, and 82,800-second watchdog.

The run receipt and heartbeat `000032` were read directly from its remote run
directory; the latter was timestamped `2026-09-21T02:03:38Z`. At the same
check, solver PID `325658` was alive, running, and had `Cpus_allowed_list:
24-35`; solver stderr was empty. Scheduler stdout/stderr paths are
`logs/slot3_09750000_09812500_r4_slurm_20260920T232334Z_19140.{out,err}`
under the remote canonical root. No scientific result is yet published or
accepted. The historical `82.37608784754572%` subtotal remains provisional
and excluded from submission evidence; static Stage 1 remains `17/18` and all
10 old TAMU V10k parent intervals remain uncertified pending full replacement
and merge.

## Slot3 lower-half r4 terminal numerical failure: 2026-09-21 19:46 +08:00

Slurm job `19140` left the queue after `12:23:24` and is recorded by `sacct` as
`FAILED`, exit code `1:0`, on `node001`. The runner completed its cleanup and
published an `exit.json` with `status=solver_failed`,
`reason=solver_returncode_1`, and no cleanup error. The watchdog did not fire.
No canonical JSON, NPZ or timing result and no publication marker were created,
so this run contributes no accepted Stage 1 evidence.

The solver converged 129 eigenpairs across `[0.975,0.98125]` in seven
iterations, but its prespecified residual test failed: maximum relative
residual was `1.2031422414026325e-7`, above `1e-7`. Independent inspection of
the finite staging arrays found exactly two exceedances, at eigenvalues
`0.9761914447340567` and `0.9764690596360684`, with relative residuals
`1.2031422414026325e-7` and `1.1920358660651088e-7`. Both lie in the lower
grandchild `[0.975,0.978125]`; no exceedance lies in
`[0.978125,0.98125]`.

Eleven compact terminal-evidence files were recovered without replacing any
local file and were revalidated against the remote sizes and SHA-256 values.
The transfer declaration is
`logs/stage1_v10k_slurm_r4_slot3_09750000_09812500_failure_manifest_20260921.csv`;
the matching files are under
`logs/stage1_v10k_slurm_r4_slot3_09750000_09812500_failure_20260921/`.
The consumed r4 prefix will not be reused.

The next scientific recovery is a fresh r5 computation of
`[0.975,0.978125]` with unchanged `tol=1e-9` and residual limit `1e-7`. Only if
that child passes and its `0.978125` boundary is reviewed may its sibling
`[0.978125,0.98125]` be run; both must pass and reconcile before
`[0.98125,0.9875]` is released. No r5 job was submitted during terminal
recovery. The historical `82.37608784754572%` subtotal remains provisional
and excluded from submission evidence; static Stage 1 remains `17/18`, and
all 10 old TAMU V10k parent intervals remain uncertified.

## Slot3 lower-grandchild r5 recovery running: 2026-09-23 17:38 +08:00

Fresh prefix `all4_w10_09750000_09781250_recert_r5`, interval
`[0.975,0.978125]`, was submitted once after a read-only preflight and a
second fresh preflight found the r4 failure evidence intact, the target and
submit intent absent, the Slurm queue empty, and `node003` eligible. Slurm
job `19146`, run ID
`slot3_09750000_09781250_r5_slurm_20260923T092556Z`, is running on
`node003` with one task, 24 allocated logical CPUs, 64 GiB, a 24-hour limit,
an 82,800-second watchdog, and a 300-second heartbeat. The solver uses 12
distinct physical cores through logical CPUs `0-11`; `tol=1e-9` and the
prespecified residual limit `1e-7` are unchanged.

At the live check, heartbeat `000002` was timestamped
`2026-09-23T09:35:41Z` at 601.6 seconds. Solver PID `175724` was alive with
`Cpus_allowed_list: 0-11`; scheduler stderr was empty. No exit record,
publication marker, canonical result, or staging result existed. Scheduler
stdout and stderr are
`logs/slot3_09750000_09781250_r5_slurm_20260923T092556Z_19146.{out,err}`
under the remote canonical root.

A release review also confirmed that idle CPU capacity on other nodes does
not yet authorize another Stage 1 V10k interval. The frozen pilot protocol
requires all three pilot branches to reach terminal scientific success and
complete their shared-boundary reviews before post-pilot siblings are
released. Therefore the idle `node004`--`node006` capacity was not consumed
by a dependency-blocked sibling. If job `19146` succeeds, the next scientific
action is the `0.978125` boundary review followed by
`all4_w10_09781250_09812500_recert_r5`; if it fails, only the failed leaf is
split again. The `82.37608784754572%` subtotal remains provisional and
excluded from submission evidence, static Stage 1 remains `17/18`, and all
10 historical TAMU V10k parents remain uncertified.

## Slot3 lower-grandchild r5 terminal success: 2026-09-24 02:14 +08:00

Slurm job `19146` completed on node003 after `08:49:14` with scheduler exit
`0:0`, solver exit 0 and no watchdog or cleanup error. The published run
identity is `slot3_09750000_09781250_r5_slurm_20260923T092556Z`, prefix
`all4_w10_09750000_09781250_recert_r5`, interval `[0.975,0.978125]`,
`tol=1e-9` and residual limit `1e-7`. The publication record confirms that
the canonical JSON was committed after the NPZ and timing payloads.

The SLEPc solve converged 63 finite eigenpairs in four iterations. Their
eigenvalues span `0.9750139233221564` to `0.9780691624241095`; the maximum
relative residual is `2.3715809721867564e-9`, below the prescribed `1e-7`
limit. The interval contributes `63.442994368184145` modal-energy units, or a
captured-energy fraction of `0.003986278443419446`. All eigenvalues, modal
energies and residuals in the NPZ are finite.

The three canonical result files were recovered to the D-drive repository by
the non-overwriting transfer manifest
`logs/stage1_v10k_slurm_r5_slot3_09750000_09781250_success_manifest_20260924.csv`.
Independent local readback reproduced the remote byte counts and SHA-256
values:

- JSON: 1,256 bytes,
  `19cf36bb24ba8a94b2da2928ab8b0044a19e0691388f8b1fe3d4c636c92bffe0`;
- NPZ: 2,310 bytes,
  `a7db4c58b8929f82b0449386813ba163ef332d24ad5651834a9f153d9b5bf32d`;
- timing: 1,310 bytes,
  `4cb3f241a85377bd245f2a6c4cf1edc8680fb891f1268616b05cfb8406c2656f`.

This successful leaf does not by itself certify its historical parent. The
shared boundary at `0.978125` must be reviewed before sibling
`[0.978125,0.98125]` can be released, and both children must pass before
`[0.98125,0.9875]` becomes eligible. Static Stage 1 therefore remains
`17/18`; all 10 historical TAMU V10k parents remain uncertified, and the
historical `82.37608784754572%` subtotal remains provisional and excluded from
submission evidence.

## Slot3 upper-grandchild r5 recovery running: 2026-09-24 08:15 +08:00

The `0.978125` boundary review found a clear separation between the 63 accepted
lower-child eigenpairs and the 66 diagnostic upper-child eigenpairs in the
failed r4 staging result. Fresh prefix
`all4_w10_09781250_09812500_recert_r5`, interval `[0.978125,0.98125]`, was
therefore submitted once after the local contract tests and two remote
preflights confirmed the r4 failure lineage, the lower r5 terminal success,
the absent target identity, an empty project queue, available locks, eligible
node003 resources, and successful Slurm test-only admission.

Slurm job `19162`, run ID
`slot3_09781250_09812500_r5_slurm_20260924T001032Z`, is running on node003
with one task, 24 allocated logical CPUs, 64 GiB, a 24-hour limit, an
82,800-second watchdog, and a 300-second heartbeat. The SLEPc solver is bound
to 12 distinct physical cores through logical CPUs `0-11`; `tol=1e-9` and the
prespecified relative-residual limit `1e-7` are unchanged. Heartbeat `000001`
was timestamped `2026-09-24T00:15:15Z` at 300.9 seconds, solver PID `317530`
remained running, and scheduler stderr was empty. Scheduler stdout and stderr
are `logs/slot3_09781250_09812500_r5_slurm_20260924T001032Z_19162.{out,err}`
under the remote canonical root.

No scientific result from this upper child is yet accepted. It must complete
with finite, ordered eigenpairs and maximum relative residual no greater than
`1e-7`, then reconcile against the r4 upper diagnostic spectrum before the two
r5 children can certify the historical parent. Static Stage 1 remains
`17/18`; all 10 historical TAMU V10k parents remain uncertified, and the
historical `82.37608784754572%` subtotal remains provisional and excluded from
submission evidence.

## Slot3 upper-grandchild r5 terminal success: 2026-09-24 16:58 +08:00

Slurm job `19162` completed on node003 after `08:48:11` with scheduler exit
`0:0`, solver exit 0, no watchdog event and no cleanup error. The published
run identity is `slot3_09781250_09812500_r5_slurm_20260924T001032Z`, prefix
`all4_w10_09781250_09812500_recert_r5`, interval
`[0.978125,0.98125]`, `tol=1e-9` and residual limit `1e-7`. The canonical
JSON was committed last after the NPZ and timing payloads.

The solve converged 66 finite, strictly ordered eigenpairs in five iterations.
Their eigenvalues span `0.9781340109910466` to `0.9812289724741643`; the
maximum relative residual is `8.870334451789235e-10`, well below the
prespecified limit. The interval contributes `65.64772481771604`
modal-energy units, or a captured-energy fraction of
`0.004124807047752266`.

The three canonical files were recovered without replacing any local file by
the transfer declaration
`logs/stage1_v10k_slurm_r5_slot3_09781250_09812500_success_manifest_20260924.csv`.
Local readback reproduced the remote byte counts and SHA-256 values:

- JSON: 1,258 bytes,
  `7879658985d143109de56cc6accac9a354c0e9b4fe44e9f2b52c05d80a2120b6`;
- NPZ: 2,382 bytes,
  `3a83f3983c6e60cff828af804381b7790004d0ca5e4bd72b6caa8b35f3bfbdf6`;
- timing: 1,314 bytes,
  `9a378882ea7adb04b51b29098d711aefbdcca4765d79226c810fb39c6fc02adc`.

Independent reconciliation joined the accepted lower r5 child's 63
eigenpairs with this upper child's 66 eigenpairs. The resulting 129 values
are strictly ordered; the shared-boundary separation is
`6.48485669371146e-05`. The upper child's eigenvalues reproduce the r4 upper
diagnostic values exactly and its modal energies differ by at most
`1.7763568394002505e-15`. Across the full joined lower-half interval, the
maximum eigenvalue and modal-energy differences from the r4 diagnostic arrays
are respectively `6.078870740111597e-11` and
`2.5961205252222896e-07`. The joined energy is
`129.09071918590018`, a fraction of `0.008111085491171711`.

Both r5 grandchildren therefore pass the unchanged residual criterion and
reconcile with the 129-pair r4 diagnostic spectrum. This certifies the
replacement of `[0.975,0.98125]` and permits a separate release review for
`[0.98125,0.9875]`; no new V10k job was submitted automatically. The full
historical slot and the other old TAMU V10k parent intervals are still not
certified. Static Stage 1 remains `17/18`, and the historical
`82.37608784754572%` subtotal remains provisional and excluded from
submission evidence.

## Slot3 r4 upper sibling running: 2026-09-27 +08:00

The independent `[0.98125,0.9875]` child was released only after the two
published r5 grandchildren reproduced the 129-pair lower half of the failed
r3 diagnostic spectrum and cleared the `0.98125` boundary. The 138 r3 upper
diagnostic pairs are a comparison target, not accepted output from the failed
parent. A fresh prefix, `all4_w10_09812500_09875000_recert_r4`, preserves all
earlier attempts.

Live Slurm admission showed node001 idle but below the retained 96-GiB free
memory criterion, so its pure preflight stopped before intent. Node005 had
about 108 GiB free and load 2.85–2.90. Its full read-only preflight passed:
lineage, queue, target absence, two available locks, code identity, Bash
syntax and Slurm test-only. The sole `--submit` invocation installed and
verified the seven-file non-overwriting snapshot, repeated the preflight,
then submitted job `19194` with run ID
`slot3_09812500_09875000_r4_slurm_20260926T173133Z` on node005. The job
requests one task, 24 allocated logical CPUs, 64 GiB and 24 hours; the
SLEPc solver uses 12 distinct physical cores, `tol=1e-9`, relative-residual
limit `1e-7`, a 300-second heartbeat and an 82,800-second watchdog.

Job `19194` entered `RUNNING`. Heartbeat `000001` appeared at
`2026-09-26T17:36:37Z`, 300.71 seconds after solver start, with CPUs `0–11`.
The live supervisor/time/solver process chain was `80881/80930/80931`; the
solver's kernel affinity was exactly `0–11`, and the supervisor held the
legacy shared and node005 V10k lock descriptors. Scheduler and solver stderr
were empty; the account queue contained this V10k job only. Remote logs are
`logs/slot3_09812500_09875000_r4_slurm_20260926T173133Z_19194.{out,err}`
under the canonical HPC root. No spectral result has yet been accepted.
Static Stage 1 remains `17/18`; all historical V10k parents remain pending
full reconciliation. The `82.37608784754572%` subtotal is provisional and
excluded from submission evidence.

## Slot3 r4 upper sibling terminal success and parent reconciliation: 2026-09-27 12:50 +08:00

Slurm job `19194` completed on node005 with scheduler exit `0:0` after
`10:58:16`. The run's terminal record reports solver exit 0 and
`scientific_result_published`; the 82,800-second watchdog did not fire.
Scheduler and solver stderr were empty. Its canonical interval is
`[0.98125,0.9875]` with `tol=1e-9` and maximum permitted relative residual
`1e-7`. The publication and completion records identify the same run and
three file hashes and report that the canonical JSON was linked last, after
the NPZ and timing files. File modification times are not a valid publication
ordering test here because the publisher hard-links previously staged files.

The result contains 138 finite, strictly ordered eigenpairs from
`0.981321758972615` to `0.9874919969004644`. Maximum relative residual is
`5.700785702340849e-09`; modal energy is `138.06350179766687`, a captured
fraction of `0.008674867359587298`. It reproduces the 138-pair upper segment
of the failed r3 diagnostic with zero maximum eigenvalue difference and
`6.661338147750939e-16` maximum modal-energy difference. The diagnostic's
upper-segment maximum residual is likewise `5.700785702340849e-09`.

The three canonical files were recovered to the D-drive repository with the
non-overwriting transfer declaration
`logs/stage1_v10k_slurm_r4_upper_success_manifest_20260927.csv`. Local byte
counts and SHA-256 values match the remote values:

- JSON: 1,256 bytes,
  `64903c826786d6444b31b5f954aa6bad58c6ef0bdbd1f5fdd6a290da4a585df3`;
- NPZ: 4,110 bytes,
  `d1a672a11bd36fc35d21f12563db4d5a1a1401853035b50248a99968f8d5a11c`;
- timing: 1,322 bytes,
  `d16cfd9bd9db16512eb500d4877ae81505b6b611abfdcf67a27fd0ea761b1c36`.

Independent local reconciliation joins the 63- and 66-pair accepted r5 lower
grandchildren with this 138-pair upper sibling. All 267 pairs are finite and
strictly ordered; the two shared-boundary gaps are
`6.48485669371146e-05` and `9.278649845068099e-05`. Their maximum relative
residual is `5.700785702340849e-09`; joined modal energy is
`267.15422098356703`, a captured fraction of `0.016785952850759008` for
the historical `[0.975,0.9875]` parent interval. Together with the prior
lower-half reconciliation and this upper-half comparison, that historical
parent now has a numerically accepted replacement. Nine historical TAMU V10k
parent intervals remain uncertified; Static Stage 1 remains `17/18`. The
historical `82.37608784754572%` subtotal is still provisional and excluded
from submission evidence pending the remaining parent replacements and a
complete non-overlapping energy merge. No additional V10k job was launched.

## Historical-parent scope correction and continuation: 2026-10-06

The frozen `configs/stage1_v10k_parallel_batch_20260901.csv` defines the
historical parent of sequence 7 as `[0.975,1.0]`. The accepted 267-pair
replacement documented above covers only its lower child `[0.975,0.9875]`;
sequence 8, `[0.9875,1.0]`, is still unfinished. Thus the preceding statement
that nine historical parents remain is a scope-counting error, not a change
to the accepted numerical result. All ten full historical parents still need
complete replacements. Their sixteen unfinished initial children comprise
the four pilot siblings and both children of the remaining six parents.

The human requested sustained Stage 1 and Stage 2 continuation on this date,
including routine preparation, focused verification and server experiments
without repeated authorization. The next frozen Stage 1 target is sequence 2,
`[1.046875,1.05]`; the existing accepted lower interval and three accepted
pilot results must be explicitly bound to the post-pilot release, with the
shared boundary reviewed before execution. Existing Slurm entries target
already consumed slot3 intervals and are not reused as new scientific jobs.
A new target-specific continuation entry is being prepared, retaining the
original solver, tolerances, midpoint splitting and per-node allocation.
No new Stage 1 submission or scientific calculation has occurred in this
preparation. Accepted results and unsuccessful attempts remain untouched.
Static Stage 1 remains `17/18`; `82.37608784754572%` remains provisional and
excluded from submission evidence until complete non-overlapping reconciliation.

The new post-pilot release constructor passed 21 focused contracts and independent
narrow review. Eighteen small terminal/publication/completion JSONs (28,531 bytes)
were copied exclusively into
`logs/stage1_v10k_post_pilot_terminal_evidence_20261006_r1`; all copied byte counts
and SHA-256 values match the remote readback. The previously unreleased shared
boundaries at 1.046875, 1.053125, 0.775 and 0.9875 have clear spectral separation,
with gaps 1.2013213957606794e-05, 2.092613583926095e-05,
1.0703277953150181e-04 and 3.4496895125357696e-05. Existing per-mode spectral
and energy comparison requirements are unchanged. No accepted residual calculation
or eigensolver was rerun. The true sequence7 replacement is explicitly bound to
the three already accepted leaves, totalling 267 pairs.

After read-only construction passed, the complete sequence2 release was published
once, exclusively, at `logs/stage1_v10k_post_pilot_sequence2_release_20261006_r1.json`.
Its 45 small source bindings support the next explicit-task Slurm entry. This is
dependency preparation, not completion of sequence2 or a historical full parent.

The new explicit sequence2 worker, launcher and once-only submitter passed 22
focused mocked contracts and independent narrow review. They preserve the
accepted solver and fixed scientific dependencies, 24 allocated logical CPUs
mapped to 12 physical cores, 64 GiB, 300-second heartbeat and 82,800-second
watchdog. Shared legacy, node and twelve CPU locks remain inherited by the
validated compute chain; unsuccessful runs cannot publish. Preparation checks
only the existing large-cache byte count, while the unchanged original dependency
guard runs once inside the scientific allocation. Next is the named entry's
read-only admission on node005, then one actual submission only if fresh checks
still pass. No actual sequence2 submission has yet occurred.

The first real default preflight returned `BLOCKED` at 15:40 +08:00 before any
installation, submit intent, `sbatch` or scientific execution. The Windows
controller converted the canonical Linux root with `str(Path)`, producing
backslashes in the remote argument. Authentication/transport succeeded; this
is an entry-path formatting defect, not a numerical failure or resource outage.
The small generated response is retained at
`logs/stage1_v10k_postpilot_seq2_preflight_20261006_074002_blocked.json`.
A minimal POSIX-argument correction and focused regression review precede the
next default preflight. The sole actual `--submit` has not been invoked.

The POSIX argument correction passed its focused regression and independent
narrow review. A second default preflight at 15:42 +08:00 identified one absent
control file: the frozen original batch CSV had only been used locally by the
earlier dispatcher. A small presence/size inventory found all other 44 release
bindings present with their expected byte counts. No installation, submit intent,
`sbatch` or numerical computation occurred. Responses are retained under
`logs/stage1_v10k_postpilot_seq2_preflight_20261006_074154_missing_control.json`
and `logs/stage1_v10k_postpilot_seq2_binding_presence_20261006_0744.json`.

The new submitter now carries only that fixed, byte-verified control CSV as a
prepared file; its default remains read-only and allows no missing scientific
evidence. Actual submission installs the CSV exclusively at its canonical path,
then requires every actual release binding. Seven affected focused contracts
passed (19 deselected), and independent narrow review found no issue. The release,
worker, launcher and original scientific files were unchanged.

The corrected default preflight passed at approximately 15:48 +08:00. Node005
was idle with an empty queue, live MemAvailable 188,477,860 KiB, load 0.0 and
192 logical CPUs; no unreconciled V10k process, prior target attempt or output
was found. Existing source/dependency and shared-lock admission passed.

The actual named entry was then invoked once. Fresh admission, exclusive control
CSV/snapshot installation and post-install validation completed, followed by the
single `sbatch`. Confirmed job `19254` targets node005, run identity
`seq2_10468750_10500000_r2_slurm_20261006T074837Z`, interval [1.046875,1.05].
The small response is retained at
`logs/stage1_v10k_postpilot_seq2_confirmed_submit_20261006_r1.json`.
Do not invoke `--submit` again; future checks reconcile this job read-only.
Submission is not scientific acceptance or completion of the historical parent.

Initial read-only accounting and heartbeat confirmed job19254 `RUNNING` on
node005, scheduler start 15:49:28 +08:00. The worker started at 15:49:40 and its
first compute-chain heartbeat at 15:49:41 bound the requested interval, 24
allocated logical CPUs and 12 physical cores. Solver and time-wrapper affinity
matched, with all 13 node/CPU resource-lock identities inherited consistently.
Small stderr tails were empty. The generated observation summary is retained at
`logs/stage1_v10k_postpilot_seq2_initial_observation_20261006_r1.json`.
The job is healthy, not terminal or scientifically accepted; no old accepted
result was revalidated.

The three remaining post-pilot siblings (sequences4/6/8) have a distinct fixed-
coordinate configuration, explicit-task Slurm worker/launcher/submitter and
38 focused mocked contracts, with independent narrow review PASS. They consume
the already accepted three-pilot relationships and existing four-boundary release
without changing its original target or rerunning its accepted calculations.
Current seq2 sources and running snapshot remain untouched. The new entries
preserve the original solver, tolerances, per-node allocation, inherited locks
and once-only receipt family. These siblings may run in parallel with19254;
initial admission is planned on node001 then node006, retaining node004 first
for the short software-only installation before its third sibling.

Sequence4 default admission passed and its actual named extension was invoked
once. Confirmed job19261 targets node001 with run identity
`seq4_10531250_10562500_r2_slurm_20261006T080942Z`, interval[1.053125,1.05625].
The response is retained at
`logs/stage1_v10k_postpilot_sibling4_confirmed_submit_20261006_r1.json`.
Never submit sequence4 again. Sequence6's node006 default admission also passed;
its sole actual request is now pending. Submission does not establish terminal
scientific acceptance of either child or its historical full parent.

That sequence6 entry invocation returned `BLOCKED`, exit2, with an empty error
string and all installation, intent and `sbatch` flags false. The incomplete
observation precedes those calls; the response does not identify the exception
type or establish remote target absence. It is not a numerical shard failure.
Small evidence is retained at
`logs/stage1_v10k_postpilot_sibling6_entry_observation_failed_20261006_r1.json`.
No reconnection or replay follows within this run. The next normal scheduled
read-only observation must reconcile target intent/receipt, snapshot/output,
claims and accounting before any further action; any uncertain actual attempt
remains held. Sequence8 has not been invoked. Job19261 is confirmed submitted;
its initial heartbeat and scientific terminal evidence have not yet been read.

Only the new sibling controller's failure response now includes `error_type`.
One focused empty-EOF mocked regression passed, followed by independent narrow
review PASS; all attempt/state expressions and scientific worker bytes are
unchanged. This improves subsequent observations without retrospectively assigning
a cause to the retained sequence6 response. No remote call or retry occurred.

The next normal heartbeat's 16:35 +08:00 small read-only observation succeeded.
Jobs19254/node005 and19261/node001 were RUNNING; latest heartbeats were08:34:48Z
and08:31:18Z, with10 and5 records respectively. Sequence4's first observed
execution chain matches its fixed interval,24 logical/12 physical CPUs and13
inherited resource locks; independent focused readback found no issue. Both
stderr tails were empty and no exit/publication existed. Sequence6 had no target
intent/receipt, claim, snapshot, output, log, run or accounting record. This
supports preparation of an explicit unattempted continuation, not replay of its
old request. Evidence: `logs/sensing_continuation_observation_20261006_1635_r1.json`.

The same sibling submitter now has explicit `--continue-unattempted`, fixed only
to sequence6/node006. Seven new mocked cases passed and independent narrow
review PASS. It consumes the original no-science-attempt response and real
absence record, retains separate exclusive local continuation records and uses
the original fresh-admission/installation/once-only submission block. Original
sequence6 `--submit` is held; sequence4/8/default and scientific worker bytes
are unchanged. A related empty-EOF diagnostic fixture was moved to unconsumed
sequence8 after its old sequence6 fixture correctly met the new consumed-entry
hold; only that affected case was checked, passed and independently reviewed.
No old suite, remote call or actual continuation occurred. Additional dispatch
is deferred while software job19264 reports the account CPU constraint; wait
for its terminal state and sufficient scheduler capacity before fresh admission.

At17:01 +08:00 normal-interval read-only observation found19254/node005 and
19261/node001 still RUNNING, with latest heartbeats08:59:53Z and09:01:23Z
(15 and11 records). Both stderr tails remained empty, with no exit or terminal
publication. Small generated observation:
`logs/sensing_continuation_observation_20261006_1701_r1.json`. The queued software
job19264 still reported the account CPU constraint, so no additional scientific
dispatch, accepted-result audit or manuscript change occurred.

The remaining fixed rows9--20 now have a separate configuration and pure
in-memory preparation constructor:
`configs/stage1_v10k_remaining_children_binding_20261006.json` and
`scripts/revision/prepare_stage1_v10k_remaining_children_binding_20261006.py`.
Ten new focused in-memory contracts passed; independent narrow review PASS.
Rows9/11/13/15/17/19 consume the settled pilot-release metadata and may enter
focused execution integration. Rows10/12/14/16/18/20 remain held for their own
preceding accepted child and new shared-boundary evidence; no future acceptance
record or dependency schema was fabricated. The constructor reads no scientific
payload, has no execution API and installs nothing. Existing release, sibling
entries and scientific settings remain unchanged. Next is the target-aware worker/
launcher and same scheduler integration for the six first children, not passing
these rows to the existing4/6/8-only entry or starting science from this constructor.

At17:31 +08:00 the next small read-only observation found19254/node005 and
19261/node001 RUNNING, with latest heartbeats09:29:57Z and09:31:28Z (21 and17
records). Small stderr tails were empty; neither exit nor terminal publication
existed. Evidence: `logs/sensing_continuation_observation_20261006_1731_r1.json`.
Software19264 remained PENDING/QOSMaxCpuPerUserLimit. No settled acceptance or
initial allocation/lock audit was repeated and no additional Stage1 dispatch
occurred.

The six first-child rows9/11/13/15/17/19 now have a separate explicit worker,
launcher and named entry:
`scripts/revision/stage1_v10k_remaining_first_children_slurm_runner_20261006.py`,
`scripts/revision/launch_stage1_v10k_remaining_first_children_slurm_20261006.sh`
and `scripts/revision/submit_stage1_v10k_remaining_first_children_slurm_20261006_via_gpu2.py`.
The original solver, released coordinate relationships,24 logical/12 physical
CPUs,64GiB address-space bound, watchdog, heartbeat and numerical requirements
are retained. The12-source execution closure covers actual imports; no old
worker, launcher, controller, accepted release or installed snapshot was changed.

Thirty new worker/launcher mocked contracts passed. The new controller initially
passed29 of38 cases; the nine failures exposed an incorrect local run-identity
helper reference, corrected to the existing explicit-worker helper. Only those
nine affected cases were rerun and passed. Independent narrow review found a
reachable old-generation intent-only target omitted from reconciliation; the
new entry now holds on prior coordinate-family intent/receipt/claim/output
records, and one added focused case passed. Thus69 new focused cases passed in
aggregate, with final independent review PASS; no broad or settled suite was
repeated.

Both new modes remain NOT_INVOKED remotely: no installation, intent, Slurm job
or science was created. Actual dispatch stays deferred while the software job
reports the account CPU constraint. After its terminal outcome and fresh account
capacity, retain sequence6/8 execution order before the frozen remaining rows,
reconcile each target including older coordinate identities, and use fresh
node001--node006 admission, exclusive intent and a sole submission. Even rows
remain held for their own preceding scientific acceptance and new boundary
evidence. These preparations do not change StaticStage1=17/18 or warrant a
manuscript result.

At18:02 +08:00 small scheduler/accounting observation found19254/node005 and
19261/node001 still RUNNING. Sequence2's visible latest heartbeat was10:00:02Z
(27 records). Sequence4's returned tail showed RUNNING, empty solver/Slurm stderr
and no exit/publication/claim completion. The local tool truncated the middle of
the heartbeat return, so sequence4's latest time/count and sequence2's terminal
fields are not retained in this partial generated summary:
`logs/sensing_continuation_observation_20261006_1802_r1.json`.
Transport succeeded; this capture limitation is not a scientific or SSH failure.
No within-run repeat connection or submission occurred. The next scheduled
observation should return only heartbeat time/state/run/job/node/interval/count
and bounded stderr/terminal summaries, omitting settled CPU/lock-chain details.
Software19264 and all19271 elements remain pending under the account CPU limit;
no additional Stage1 dispatch or scientific completion is recorded.

At18:31 +08:00 the next scheduled read-only return used compact heartbeat fields
and was captured completely. Jobs19254/node005 and19261/node001 remained RUNNING,
with latest heartbeats10:30:07Z and10:31:37Z (33 and29 records), empty small stderr
tails and no exit/publication/claim completion. Evidence:
`logs/sensing_continuation_observation_20261006_1831_r1.json`.
No settled CPU/lock-chain or scientific acceptance audit was repeated. The account
CPU constraint still holds19264 and19271 pending; no additional dispatch occurred.

At19:03 +08:00 normal compact read-only observation again found19254/node005 and
19261/node001 RUNNING. Latest heartbeats were11:00:12Z and11:01:42Z (39 and35
records), with empty solver/Slurm stderr and no exit/publication/claim completion.
The complete generated summary is
`logs/sensing_continuation_observation_20261006_1903_r1.json`.
Two local observer setup issues (credential search window and import path) were
resolved before SSH; exactly one pinned remote observation then succeeded, with
no authentication rejection, host mismatch or reconnection. No active worker or
settled source was changed. Software19264 and all19271 elements remain pending
under the account CPU policy; no additional Stage1 dispatch or acceptance occurred.

At19:31 +08:00 a complete compact read-only observation found19254/node005 and
19261/node001 RUNNING, with latest heartbeats11:30:16Z and11:26:46Z (45 and40
records). Solver/Slurm stderr remained empty and no terminal/publication/claim
completion existed. Evidence:
`logs/sensing_continuation_observation_20261006_1931_r1.json`.
The single pinned observation succeeded without authentication/host-key failure;
no worker, numerical/resource setting, settled audit or submission was changed.
Software19264 and all19271 elements still wait under the account CPU policy;
additional Stage1 dispatch remains deferred and StaticStage1 remains17/18.

At20:03 +08:00 a single complete compact read-only observation found19254/node005
and19261/node001 still RUNNING. Latest heartbeats were12:00:22Z and12:01:50Z
(51 and47 records), with empty solver/Slurm stderr and no exit, publication or
claim completion. Evidence:
`logs/sensing_continuation_observation_20261006_2003_r1.json`.
Software19264 and all19271 elements remain pending under the account CPU policy;
no admission, additional dispatch, settled audit or worker change occurred.
StaticStage1 remains17/18, with the TAMU full-parent recertification incomplete.

At20:31 +08:00 a single complete compact pinned read-only observation found
19254/node005 and19261/node001 RUNNING, with latest heartbeats12:30:27Z and
12:26:54Z (57 and52 records). Both small stderr tails were empty; no terminal,
publication or claim completion existed. Generated evidence:
`logs/sensing_continuation_observation_20261006_2031_r1.json`.
Software19264 and all19271 elements remain account-CPU-held; no additional
admission/dispatch, worker change or settled audit occurred. StaticStage1 is17/18.

At21:01 +08:00 one complete compact pinned read-only observation found19254 and
19261 RUNNING, with heartbeats13:00:31Z/12:56:59Z (63/58 records), empty stderr
and no terminal publication. Evidence:
`logs/sensing_continuation_observation_20261006_2101_r1.json`.
Software19264 and19271 remain account-CPU-held; no new admission, dispatch,
settled audit or scientific acceptance occurred. StaticStage1 remains17/18.

At21:30 +08:00 one complete compact pinned read-only observation found19254 and
19261 RUNNING, with heartbeats13:30:36Z/13:27:05Z (69/64 records), empty stderr
and no terminal publication. Generated evidence:
`logs/sensing_continuation_observation_20261006_2130_r1.json`.
Software19264 and19271 remain account-CPU-held. No admission, dispatch, worker
change or settled audit was repeated; StaticStage1 remains17/18.

At22:00 +08:00 the sole compact pinned read-only observation found19254 and19261
RUNNING, with heartbeats14:00:41Z/13:57:10Z (75/70 records), empty stderr and no
terminal publication. Evidence:
`logs/sensing_continuation_observation_20261006_2200_r1.json`.
Software19264 and19271 remain account-CPU-held; no admission, additional dispatch
or settled audit occurred. StaticStage1 remains17/18.

At22:30 +08:00 the sole compact pinned read-only observation found19254 and19261
RUNNING, with heartbeats14:30:45Z/14:27:14Z (81/76 records), empty stderr and no
terminal publication. Evidence:
`logs/sensing_continuation_observation_20261006_2230_r1.json`.
Software19264 and19271 remain account-CPU-held; no additional admission/dispatch
or settled audit occurred. StaticStage1 remains17/18.

The23:00 +08:00 normal read-only observation ended with EOFError and an empty
error message, without a new scheduler/worker readback. Evidence:
`logs/sensing_continuation_observation_failed_20261006_2300_r1.json`.
No within-run reconnection, scientific retry or worker change occurred. The
22:30 successful readback is historical, not a newly confirmed23:00 state;
this observation failure establishes no scientific job failure or acceptance.
Next is the existing normal-interval read-only observation. StaticStage1 is17/18.

At23:31 +08:00 the next normal-interval single pinned observation succeeded.
Jobs19254/19261 remain RUNNING with heartbeats15:30:55Z/15:27:24Z (93/88 records),
empty stderr and no terminal publication. Complete generated evidence:
`logs/sensing_continuation_observation_20261006_2331_r1.json`.
The23:00 EOF record is retained; no within-run reconnection or scientific replay
occurred. Software19264/array19271 still wait under the account CPU policy.
No additional admission/dispatch or settled audit occurred; StaticStage1 is17/18.

At2026-10-07 00:03 +08:00 the normal-interval single pinned read-only observation
succeeded. Jobs19254/19261 remain RUNNING with heartbeats16:01:00Z/16:02:29Z
(99/95 records), empty solver/Slurm stderr and no exit, publication or claim
completion. Complete generated evidence:
`logs/sensing_continuation_observation_20261007_0003_r1.json`.
Software19264 and all eight19271 elements remain PENDING/QOSMaxCpuPerUserLimit.
No admission, submission, settled audit or payload read occurred; StaticStage1
remains17/18. Additional dispatch remains deferred under the unchanged account
CPU constraint.

At2026-10-07 00:30 +08:00 one normal-interval pinned read-only observation
succeeded. Jobs19254/19261 remain RUNNING; heartbeats16:26:03Z/16:27:32Z
(104/100 records) are within the unchanged300s cadence. Solver/Slurm stderr
remain empty, with no exit, publication or claim completion. Complete generated
evidence: `logs/sensing_continuation_observation_20261007_0030_r1.json`.
Software19264 and all eight19271 elements still wait under
QOSMaxCpuPerUserLimit. No admission, dispatch, settled audit or scientific payload
read occurred. Additional dispatch remains deferred; StaticStage1 remains17/18.

At2026-10-07 01:00 +08:00 one complete normal-interval pinned read-only observation
succeeded. Jobs19254/19261 remain RUNNING, with heartbeats16:56:08Z/16:57:36Z
(110/106 records), empty solver/Slurm stderr and no exit, publication or claim
completion. Complete generated evidence:
`logs/sensing_continuation_observation_20261007_0100_r1.json`.
Software19264 and all eight19271 elements remain PENDING/QOSMaxCpuPerUserLimit.
No admission, dispatch, settled audit or payload read occurred; additional
dispatch remains deferred and StaticStage1 remains17/18.

At2026-10-07 01:30 +08:00 the single normal-interval pinned read-only observation
succeeded. Jobs19254/19261 remain RUNNING with heartbeats17:26:13Z/17:27:41Z
(116/112 records), empty solver/Slurm stderr and no exit, publication or claim
completion. Complete generated evidence:
`logs/sensing_continuation_observation_20261007_0130_r1.json`.
Software19264 and all eight19271 elements remain PENDING/QOSMaxCpuPerUserLimit.
No admission, dispatch, settled audit or payload read occurred. Additional
dispatch remains deferred; StaticStage1 remains17/18.

At2026-10-07 02:00 +08:00 one complete normal-interval pinned read-only observation
succeeded. Jobs19254/19261 remain RUNNING with heartbeats17:56:19Z/17:57:47Z
(122/118 records), empty solver/Slurm stderr and no exit, publication or claim
completion. Complete generated evidence:
`logs/sensing_continuation_observation_20261007_0200_r1.json`.
Software19264 and all eight19271 elements remain PENDING/QOSMaxCpuPerUserLimit.
No admission, dispatch, settled audit or scientific payload read occurred.
Additional dispatch remains deferred; StaticStage1 remains17/18.

At2026-10-07 02:30 +08:00 the single normal-interval pinned read-only observation
succeeded. Jobs19254/19261 remain RUNNING with heartbeats18:26:24Z/18:27:51Z
(128/124 records), empty solver/Slurm stderr and no exit, publication or claim
completion. Complete generated evidence:
`logs/sensing_continuation_observation_20261007_0230_r1.json`.
Software19264 and all eight19271 elements remain PENDING/QOSMaxCpuPerUserLimit.
No admission, dispatch, settled audit or scientific payload read occurred.
Additional dispatch remains deferred; StaticStage1 remains17/18.

At2026-10-07 03:00 +08:00 one complete normal-interval pinned read-only observation
succeeded. Jobs19254/19261 remain RUNNING with heartbeats18:56:28Z/18:57:56Z
(134/130 records), empty solver/Slurm stderr and no exit, publication or claim
completion. Complete generated evidence:
`logs/sensing_continuation_observation_20261007_0300_r1.json`.
Software19264 and all eight19271 elements remain PENDING/QOSMaxCpuPerUserLimit.
No admission, dispatch, settled audit or scientific payload read occurred.
Additional dispatch remains deferred; StaticStage1 remains17/18.

At2026-10-07 03:31 +08:00 the single normal-interval pinned read-only observation
succeeded. Jobs19254/19261 remain RUNNING with heartbeats19:26:31Z/19:28:02Z
(140/136 records), empty solver/Slurm stderr and no exit, publication or claim
completion. Complete generated evidence:
`logs/sensing_continuation_observation_20261007_0331_r1.json`.
Software19264 and all eight19271 elements remain PENDING/QOSMaxCpuPerUserLimit.
No admission, dispatch, settled audit or scientific payload read occurred.
Additional dispatch remains deferred; StaticStage1 remains17/18.

At2026-10-07 04:00 +08:00 one complete normal-interval pinned read-only observation
succeeded. Jobs19254/19261 remain RUNNING with heartbeats19:56:35Z/19:58:06Z
(146/142 records), empty solver/Slurm stderr and no exit, publication or claim
completion. Complete generated evidence:
`logs/sensing_continuation_observation_20261007_0400_r1.json`.
Software19264 and all eight19271 elements remain PENDING/QOSMaxCpuPerUserLimit.
No admission, dispatch, settled audit or scientific payload read occurred.
Additional dispatch remains deferred; StaticStage1 remains17/18.

At2026-10-07 04:30 +08:00 the normal pinned observation found jobs19254/19261
COMPLETED0:0 on node005/node001 (ends04:02:30/04:24:31). Necessary terminal
JSON/time/log records were copied exclusively; the combined Stage1/software
copy contains32 files116,983B with complete source/local byte agreement.
Independent focused new-record review PASS: sequence2 has197 pairs and maximum
relative residual4.82038026053227e-8; sequence4 has175 pairs and maximum relative
residual2.5504800477216273e-8. Both retain the frozen interval, tol1e-9 and
residual gate1e-7; original compute-node worker validation, publication/claim,
canonical JSON/time and empty stderr agree. Fixed endpoints remain excluded
by more than1e-8 using new extrema and settled shared-boundary relationships.
The optional solver validation was not requested; the reviewed outer worker's
actual all-record validation did run before publication. No arrays were pulled
or residuals recomputed locally.

Full per-mode historical-parent reconciliation is still PENDING. These are
confirmed child terminal validations, not complete parent recertification;
StaticStage1 remains17/18 and the provisional captured energy remains excluded
from submission evidence. Do not re-audit these settled child terminal records.
Evidence: `logs/sensing_continuation_observation_20261007_0430_r1.json`,
`logs/sensing_new_terminals_20261007_0433_r1/copy_inventory.json` and
`logs/sensing_new_terminals_focused_readback_20261007_r1.json`.
Software19264 now has independently accepted SOFTWARE_ONLY runtime evidence;
PeMS19271_0/_1 are RUNNING, with2-7 PENDING/JobArrayTaskLimit. Fresh sequence6
target reconciliation and unchanged admission may proceed in the released order;
this observation itself made no admission or submission and accepted no Stage2
science. Allocation-local root authority and dependent isolation requirements
remain held; manuscripts are unchanged.

At04:39-04:42 +08:00 fresh sequence6/node006 read-only reconciliation found no
current/earlier coordinate-family intent, receipt, claim, run, snapshot, output,
log or target accounting record. node006 was idle and only two12CPU PeMS shards
were allocated. The unchanged named default admission passed, including actual
memory/load/locks, released peer bound and Slurm test-only. Its reviewed sole
`--sequence 6 --node node006 --continue-unattempted` invocation then confirmed
job19280, run_id `seq6_07750000_08000000_r2_slurm_20261006T204120Z`, interval
`[0.775,0.8]`. Both original submit and this continuation are consumed; invoke
neither again, including after an uncertain later response.

Initial04:42 small readback confirms RUNNING/node006 (scheduler start04:41:38),
correct fixed coordinate,24 allocated logical CPUs mapped to12 physical cores,
original64GiB virtual limit/tolerance/residual/watchdog/heartbeat and13 matched
inherited resource locks; solver/time-wrapper affinities agree and stderr is
empty. This is initial execution evidence, not scientific acceptance; future
normal observations return compact heartbeat/terminal summaries only.
Evidence: `logs/stage1_v10k_postpilot_sibling6_reconciliation_20261007_0439_r1.json`,
`logs/stage1_v10k_postpilot_sibling6_preflight_20261007_r1.json`,
`logs/stage1_v10k_postpilot_sibling6_continuation_confirmed_submit_20261007_r1.json`
and `logs/stage1_v10k_postpilot_sibling6_initial_observation_20261007_r1.json`.
Current allocation is48 CPUs (Stage1 24 plus PeMS 12+12); sequence8 remains
unattempted until fresh actual account capacity permits, followed by frozen odd
rows9/11/13/15/17/19 in order. No allocation or policy was changed. Full parent
reconciliation remains pending; StaticStage1=17/18, FormalStage2=0/18.

The new `stage1_v10k_postpilot_parent_comparison_20261007.py` pure in-memory
helper is PREPARATION_ONLY:27 new synthetic contracts passed (0.27s), independent
narrow review PASS. It fixes seq2/4, reuses settled lower comparison records,
compares the new upper modes with the historical upper diagnostic, and retains
boundary/spectral1e-8 and per-mode modal1e-6 requirements. Aggregate energy
differences are diagnostic only. No actual arrays, residual recertification,
file I/O, CLI, SSH or Slurm execution occurred; no parent acceptance is returned.
Actual HPC input binding, guarded compute entry and reviewed one-shot scheduling
integration remain the next preparation. Evidence:
`logs/stage1_v10k_postpilot_parent_comparison_preparation_20261007_r1.json`.

At2026-10-07 05:01 +08:00 one normal pinned compact observation succeeded.
Only active19280 and19271 were queried. Stage1 19280 remains RUNNING/node006,
latest heartbeat20:56:54Z (4 records), empty solver/Slurm stderr and no exit,
publication or claim completion. Current allocations remain48CPU; sequence8
is unattempted and no admission/submission was replayed. Complete generated
evidence: `logs/sensing_continuation_observation_20261007_0501_r1.json`.
PeMS has bounded file-publication progress, not scientific acceptance. Settled
child/software records and compute/CPU/lock chains were not re-audited. No
payload content was pulled; StaticStage1 remains17/18, FormalStage2=0/18.

The new `stage1_v10k_postpilot_parent_file_worker_20261007.py` is prepared only.
Its15 new independent mocked cases passed (initial14, then only3 affected/new
output cases); independent narrow review and main readback PASS. Slurm CPU-node
and UID1004/GID1008 guards precede source/input/NumPy loads. Four explicit source
files and seven input files bind the frozen lower records, historical parent,
and original new-upper publication; lower NPZ and residual recertification are
excluded. Only parent/new-upper scalar mode arrays are compared, with an
exclusive small JSON report and full-parent/Stage1 acceptance still pending.
The settled pure comparator and its27 tests were unchanged and not rerun.
Separate read-only stat evidence shows the four target NPZ files total29376B;
no content was read or pulled. No production binding, launcher, installation,
submission or scientific execution occurred. Next: actual independently reviewed
file/source/runtime binding and target-aware one-shot HPC scheduling integration.
Evidence: `logs/stage1_v10k_postpilot_parent_file_worker_preparation_20261007_r1.json`
and `logs/stage1_v10k_postpilot_parent_input_sizes_20261007_r1.json`.

The existing heartbeat was updated with05:01 file-publication progress and this
prepared worker, retaining ACTIVE status and the unchanged30-minute cadence.
No duplicate monitor, scientific admission or submission was created.

The05:30 heartbeat made one pinned read-only command request, but its local
consumer used dictionary subscription on the transport's Result object and
failed before retaining stdout or exit status. This is incomplete observation
capture, not evidence of a scientific job failure or a new submission state.
No reconnection or repeated remote observation occurred in this run. The last
complete observation remains05:01; current job states were not inferred from it.
The consumer was corrected to the existing stdout/stderr/returncode attributes;
two NEW local mock-only cases passed with one call in each case. Session and
remote observer bytes were unchanged. Normal checks remain active for the next
interval. Evidence: `logs/sensing_continuation_observation_20261007_0530_capture_failed_r1.json`.

Independent narrow qualification PASS: the record establishes only incomplete
local capture, with remote exit status unknown, and the attribute correction
matches the existing Result interface. No extra remote check was performed.

The NEW `prepare_stage1_v10k_postpilot_parent_file_binding_20261007.py` pure
constructor and its NEW test file passed18 synthetic contracts on the first run
(0.06s); independent narrow review and main readback PASS. It binds only seq2/4,
seven fixed input roles, existing release/upper-publication identities and four
explicit source observations with a supplied Python executable/Python/NumPy
identity. Missing observations hold without inventing paths or versions. It has
no I/O, SSH, array/runtime/science execution, and every candidate remains
PREPARATION_ONLY, reviewed=False and scientific_execution_authorized=False.
No real production binding was constructed; old worker/comparator and their
settled15/27 tests were unchanged and not rerun. Next: actual source/file/runtime
observations, independent production binding review and one-shot HPC integration.
Evidence: `logs/stage1_v10k_postpilot_parent_file_binding_preparation_20261007_r1.json`.
The incomplete05:30 capture adds no current scheduler or scientific result.
StaticStage1=17/18, FormalStage2=0/18 and manuscripts remain unchanged.

The same heartbeat remains ACTIVE at the unchanged30-minute cadence, updated
for the incomplete05:30 capture and new binding preparation. Its next normal
read uses Result attributes; this run performed no further remote request.

At2026-10-07 06:01 +08:00 the next normal pinned read completed with the
corrected Result-attribute consumer and preserved exit status. The earlier
incomplete05:30 record remains unchanged. Only19280/19271 were observed.
19280 remains RUNNING/node006; latest heartbeat21:57:03Z,16 records, empty
small solver/Slurm stderr and no exit/publication/claim completion. The queue
allocates48CPU (24 plus12+12); sequence8 remains unattempted and no new resource
admission or submission occurred. Settled jobs, chain details and tests were
not repeated. Evidence: `logs/sensing_continuation_observation_20261007_0601_r1.json`.
StaticStage1 remains17/18; parent reconciliation has not run.

The NEW `stage1_v10k_postpilot_parent_hpc_entry_20261007.py`, explicit-parameter
`launch_stage1_v10k_postpilot_parent_comparison_20261007.sh` and NEW tests are
prepared only. First mock report was9 failed/5 passed/2 errors (0.28s), due to
the author test fixture's global Path mock and byte-parameter IDs. Only those
fixtures changed;10 affected cases then passed,5 deselected (0.05s), covering
15 distinct cases in aggregate. Production entry/launcher were unchanged after
first write. Independent narrow review and main readback PASS. CPU Slurm and
UID1004/GID1008 guards precede the small binding read; reviewed=False candidates
hold, and only the fixed worker is called once with its report unchanged. The
launcher receives three explicit absolute paths and neither selects resources
nor installs/submits/falls back. No actual binding, installation or scientific
execution occurred. Existing worker/constructor/comparator and settled tests
were untouched. Next: actual source/file/runtime binding, fresh allocation and
named exclusive one-shot scheduling control. Evidence:
`logs/stage1_v10k_postpilot_parent_hpc_entry_preparation_20261007_r1.json`.

The same heartbeat was updated for complete06:01 observation and the prepared
HPC entry, retaining ACTIVE status and its30-minute cadence without a duplicate.
The incomplete05:30 evidence remains preserved; no new scientific execution or
completion claim was made.

At2026-10-07 06:33 +08:00 one normal pinned compact read completed fully.
19280 remains RUNNING/node006, latest heartbeat22:32:08Z with23 records,
empty small solver/Slurm stderr and no exit/publication/claim completion.
The current queue allocates48CPU (24 plus12+12); sequence8 and later frozen
odd targets remain unattempted, pending actual capacity and target admission.
No admission/submission, settled-result or CPU/lock-chain audit was repeated.
Evidence: `logs/sensing_continuation_observation_20261007_0633_r1.json`.
Full parent reconciliation remains pending; StaticStage1=17/18.

The07:01 parent-binding readiness readback reuses the original executable path
from terminal run_solver/time metadata: `/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python`.
Exact Python/NumPy versions remain unobserved; no runtime or allocation is guessed.
Existing frozen release/publication pins can be reused without child residual
revalidation. The NEW39-line next-normal metadata increment checks only seven
fixed seq2/4 paths, NPZ stat and five bounded small-JSON identities; it reads no
arrays and returns no JSON contents. Four NEW synthetic contracts passed;
independent actual-increment review and NEW07:01 observation qualification PASS.
The original observer/consumer are retained; Result attributes and exit cleanup
are unchanged. No added remote request, source installation, real binding,
production review flag promotion, admission or submission occurred this run.
Evidence: `logs/stage1_v10k_postpilot_parent_binding_metadata_readiness_20261007_r1.json`.
Actual runtime identity, real production binding, fresh capacity-derived allocation
and target-specific reconciliation remain pending in the established order.

The NEW `submit_stage1_v10k_postpilot_parent_comparison_20261007_via_gpu2.py`
and NEW tests are prepared only;28 distinct new contracts passed, independent
narrow review and main readback PASS. First collection had1 error (0.39s) from
the new import bootstrap; only that new entry was corrected, then26 passed
(0.71s). Only the2 added actual-admission-body mock cases ran next:2 passed,
26 deselected (0.26s). No settled source or test was changed/repeated.
The seq2/4 controller consumes a real reviewed supplied binding and explicit
allocation, without guessing runtime, resource or installed paths. It reuses
pinned Session and exclusive installation, with its own local-before-connection
intent and remote once-only intent/sbatch/receipt family. Receipt-save errors
retain UNKNOWN state, job identity and attempt flags without overwriting prior
records or replay. Actual preflight-body mocks prove over-quota hold and NPZ
stat-only metadata admission. Six source members plus binding use the existing
guarded entry; no solver, lower NPZ, global merger or acceptance promotion occurs.
No production request/binding/allocation was constructed, no remote default,
installation, submit or science occurred. Next: actual file/source/runtime
observations and independent production binding, then fresh capacity-derived
allocation and target reconciliation in the established scientific order.
Evidence: `logs/stage1_v10k_postpilot_parent_controller_preparation_20261007_r1.json`.
StaticStage1=17/18; full parent acceptance and manuscript results are unchanged.

The same heartbeat was updated for06:33 progress and this NEW prepared controller,
retaining ACTIVE status and the unchanged30-minute cadence. No duplicate monitor
or scientific mode was invoked; the next normal read retains all once-only holds.

At2026-10-07 07:01 +08:00 one normal pinned compact read completed fully;
the complete stored return parsed successfully before evidence publication.
19280 remains RUNNING/node006, latest heartbeat22:57:13Z with28 records,
empty solver/Slurm stderr and no exit/publication/claim completion. Account
allocation remains48CPU (24 plus12+12); sequence8 and later fixed odd targets
remain unattempted. No new admission/submission or settled-record/chain/test
audit occurred. Evidence: `logs/sensing_continuation_observation_20261007_0701_r1.json`.
Full parent reconciliation remains pending; StaticStage1=17/18.

The07:30 normal request made one pinned remote observation call, then failed in
the NEW metadata increment before final JSON: bare `Path` was undefined because
the existing observer imports `pathlib`. This is an observation-script integration
failure, not transport/authentication or scientific job failure. No reconnect or
repeat read occurred. Current queue/progress/terminal and parent metadata were not
captured;07:01 remains the last complete observation and its48CPU is not fresh
capacity evidence. No admission/submission or parent acceptance is inferred.
The NEW hook changes only `Path(...)` to `pathlib.Path(...)`; one NEW actual-import-
shape synthetic contract passed, with no bare Path, filesystem, SSH, NumPy or
array access. Original four mock checks were not repeated. The correction is
prepared for the NEXT normal interval, not remotely executed this run.
Evidence: `logs/sensing_continuation_observation_20261007_0730_metadata_capture_failed_r1.json`
and `logs/stage1_v10k_postpilot_parent_metadata_observer_import_correction_20261007_r1.json`.
Actual runtime identity/binding/capacity and full parent comparison remain pending.
StaticStage1=17/18; manuscripts are unchanged.

Independent NEW actual-import-delta review PASS. The corrected stored consumer
retains Result.stdout/stderr/returncode and temporary credential cleanup; the
failed consumer and all prior evidence remain preserved. The correction is
next-normal-interval only. No settled mock/source/science audit was repeated.

At2026-10-07 08:01 +08:00 the next-normal single pinned request completed fully
with the corrected pathlib import, Result attributes and actual Python exit0
retained after temporary credential cleanup.19280 remains RUNNING/node006,
latest HB23:57:23Z,40records, empty solver/Slurm stderr, no exit/publication/claim
completion. Current account allocation is48CPU (24+12+12); sequence8 and later
fixed odd targets remain unattempted. No new admission/submission occurred.
The NEW parent metadata readback independently agrees with existing pins for
eight small JSONs; four NPZ paths exist with sizes9462/9390/5526/4998B and were
stat-only, not read or hashed. The fixed ROOT/logs release path is absent for
both targets, so seven-input bindings remain incomplete. Exact Python/NumPy
versions, real source binding and allocation remain pending; no production
review flag or parent acceptance was generated. No child residual or settled
scientific/CPU-lock/source/test audit was repeated.07:30 failure is preserved;
08:01 supersedes only current observation freshness, not old scientific records.
Evidence: `logs/sensing_continuation_observation_20261007_0801_r1.json` and
`logs/sensing_continuation_observation_20261007_0801_focused_readback_r1.json`.
StaticStage1=17/18; full-parent reconciliation and manuscripts remain unchanged.

The NEW parent worker release-path preparation changes only RELEASE to the
original seq2 snapshot/logs frozen copy shared by seq2/4, as bound by the old
seq2 entry. Its6270B original was preserved with direct byte agreement; current
worker6321B. The constructor/controller production bytes, scientific rules and
existing snapshots are unchanged. Three NEW path/candidate contracts passed
(0.06s) after correcting only a new-test import fixture; the initial collection
error is retained. Independent actual one-line delta review PASS.
Current snapshot release existence/identity remains unobserved. Two NEW
synthetic single-release observer contracts and independent actual-source
review PASS; the stored consumer now replaces the completed seven-input hook
with this unique <=65536B small-JSON observation at the NEXT normal interval
only. Old consumer and07:30 failure are preserved. No fallback/root copy,
runtime/array read, production binding, installation, parent remote mode or
scientific result occurred. Exact runtime/source/allocation and real binding
review remain pending. No old tests or settled scientific checks were repeated.
Evidence: `logs/stage1_v10k_postpilot_parent_release_snapshot_preparation_20261007_r1.json`.
Next: observe only the existing frozen release, then hold on any missing or
changed identity; retain established sequence8/odd-target order and capacity
requirements. StaticStage1=17/18; manuscripts remain unchanged.

At2026-10-07 08:31 +08:00 one normal pinned request completed with local Python
exit0 retained after credential cleanup.19280 remains RUNNING/node006,46HB,
latest00:27:28Z, empty solver/Slurm stderr, no exit/publication/claim completion.
Account48CPU=24+12+12; sequence8 and later odd targets remain unattempted.
The original seq2 snapshot release exists25555B; its identity was observed,
but agreement with the original independent release pin remains UNKNOWN.
No old release digest or child science was recomputed. The old confirmed-submit
record binds the installed configs/sequence2_execution.json; its small files map
can supply that original release pin. A NEW next-normal-only bounded manifest
observer passed5 synthetic contracts(0.00193s) and independent actual-source
review. It verifies the existing submission manifest pin before parsing only
the release member identity. It replaces the completed release-only hook;
original consumers/evidence are preserved. No remote replay, array/runtime read,
production binding, installation/admission/submission or scientific result.
Exact direct Python/NumPy identity still needs a legitimate reviewed compute
software-observation route; package metadata does not satisfy the real worker
contract. Actual source/file/allocation binding and established execution order
remain held. Scientific counts and manuscripts are unchanged.
Evidence: `logs/sensing_continuation_observation_20261007_0831_r1.json`,
`logs/sensing_continuation_observation_20261007_0831_focused_readback_r1.json`,
`logs/stage1_v10k_postpilot_parent_original_manifest_pin_observer_preparation_20261007_r1.json`.

### 2026-10-07 09:00 observation and completed parent identity chain

The sole normal pinned request captured19280 RUNNING/node006 with52 heartbeats,
latest00:57:33Z, empty solver/Slurm stderr and no terminal publication or claim
completion. Its settled CPU/lock chain was not revisited. At that observation,
account48CPU comprised19280 plus19271_1/_2; sequence8 remained unattempted.
Processing later resumed with a16:28 local clock, so09:00 queue/capacity is only
last-known evidence, not fresh admission. No compensating remote request occurred.

The original38919B seq2 execution manifest matches its confirmed submission
pin and supplies the original release pin matching the retained08:31 identity
of the25555B frozen release. Independent new-record qualification PASS. This
completes only the input identity chain; exact direct Python/NumPy identity,
real reviewed source/file/runtime binding, allocation and target reconciliation
remain pending. No parent science, new binding, installation or submission.
The completed parent metadata hooks are retired; next normal scope retains only
19280 and the remaining baseline shards. Two NEW scope contracts and independent
actual-delta review passed, with no remote invocation or old test repetition.
StaticStage1 remains17/18; the provisional energy and manuscript are unchanged.
Evidence: `logs/sensing_continuation_observation_20261007_0900_r1.json`,
`logs/sensing_continuation_observation_20261007_0900_focused_readback_r1.json`,
`logs/sensing_heartbeat_processing_delay_qualification_20261007_0900_r1.json` and
`logs/sensing_remaining_baseline_observer_scope_accepted_20261007_0900_r1.json`.

### 2026-10-07 16:38 normal observation and baseline terminal acceptance

The sole normal pinned request captured19280 RUNNING/node006 with144 heartbeats,
latest08:38:41Z, empty solver/Slurm stderr and no exit/publication/claim completion.
No settled initial CPU/lock/source chain was reread. The user queue freshly
allocates48CPU:19280 has24 and baseline19271_3/_4 have12 each. Sequence8/node004
therefore remains NOT_INVOKED, then odd9/11/13/15/17/19 only after fresh capacity
and full target reconciliation/admission in that order. No additional admission,
installation or scientific submission occurred.

NEW baseline_1/_2 terminal scientific readback passed and is separately recorded
in the Stage2 log; their recovery did not access Stage1 arrays or accepted children.
Next normal observer preparation retains19280 and only unaccepted baseline_3–_7.
All parent metadata hooks remain retired. Exact direct Python/NumPy identity,
actual independently reviewed parent source/file/runtime binding, allocation and
target-family reconciliation remain pending; no parent binding, runtime import,
parent comparison or full-parent acceptance was generated. Paired/selection/future
authority holds are unchanged. StaticStage1=17/18; provisional energy and both
manuscripts remain unchanged.
Evidence: `logs/sensing_continuation_observation_20261007_1638_r1.json`,
`logs/sensing_continuation_observation_20261007_1638_focused_readback_r1.json` and
`logs/sensing_remaining_baseline_observer_scope_preparation_20261007_1638_r1.json`.

Next-normal scope is now independently accepted and the original heartbeat's
ACTIVE30-minute phase update has exact readback agreement; no new remote request.
The corrected generated observation qualification is the r2 record, preserving
r1's identifier-only error. See
`logs/sensing_remaining_baseline_observer_scope_accepted_20261007_1638_r1.json`,
`logs/sensing_continuation_observation_20261007_1638_focused_readback_r2.json` and
`logs/sensing_heartbeat_phase_update_20261007_1638_r1.json`.

### 2026-10-07 17:08 new seq6 child acceptance and consumed seq8 transport failure

The sole normal pinned observation found19280 COMPLETED0:0, ending16:54:26
on node006 after12:12:48. Nine necessary original small files16487B were copied
exclusively with complete byte agreement. Main and independent NEW-terminal
readback PASS:207 pairs, max relative residual4.399238037066085e-9 below1e-7,
unchangedtol1e-9, fixed interval[0.775,0.8], shared-boundary exclusion1e-8,
canonical/publication/claim/time/stdout agreement and empty stderr. Original
compute-node all-record validation precedes JSON-last publication. Canonical
optional solver validation.performed:false and inherited exit.state:RUNNING are
not missing worker validation or contradictory terminal status. This child is
scientifically accepted; full historical-parent reconciliation remains pending.
Accepted19280 is removed from future routine observation and not revalidated.

At17:08 only baseline_3/_4 allocated24CPU. Fresh17:11 seq8/node004 reconciliation
found no old/current target claim/intent/receipt/snapshot/run/output/log/accounting;
node004 was idle. The original named default passed unchanged source/release,
node/process/lock/resource and Slurm test-only admission. A separate exclusive
local actual intent then preceded the sole --sequence8 --node node004 --submit.
That invocation returned BLOCKED/exit2/SSHException:Error reading SSH protocol
banner, with installation/remote-intent/sbatch flags false and no confirmed job.
These local flags are not proof of current remote absence. The actual invocation
is consumed; never replay it. This is changed transport access, not numerical,
authentication or host-key failure. No reconnect or additional remote request
followed. Next normal interval performs only read-only seq8 target reconciliation
alongside unaccepted baseline_3–_7; further scientific dispatch remains held.

The new software-only runtime identity worker/launcher is PREPARATION_ONLY.
19 focused mocked cases and independent narrow review PASS, with no real local
NumPy import. Initial Windows temp-fixture permission failure is retained; only
the new fixture changed. No software route installation/admission/submission or
runtime identity observation occurred. Real exact Python/NumPy and parent bindings
remain pending; known paired/selection/future authority holds are unchanged.
StaticStage1=17/18; provisional energy and both manuscripts remain unchanged.
Evidence: `logs/stage1_v10k_postpilot_sibling6_19280_terminal_20261007_r1/terminal_acceptance.json`,
`logs/stage1_v10k_postpilot_sibling8_reconciliation_20261007_1711_r1.json`,
`logs/stage1_v10k_postpilot_sibling8_preflight_20261007_r1.json`,
`logs/stage1_v10k_postpilot_sibling8_actual_dispatch_20261007_r1.json`,
`logs/stage1_v10k_postpilot_sibling8_entry_transport_failed_20261007_r1.json` and
`logs/stage1_v10k_parent_runtime_identity_preparation_20261007_r1.json`.

Two NEW next-normal scope contracts and independent actual-delta/failure
qualification review PASS. Accepted19280 is excluded; baseline_3–_7 remain and
the seq8 hook is path/name/scheduler-only, without an additional SSH request.
Even a future absence observation cannot replay the consumed original seq8
default/--submit. The same ACTIVE30-minute heartbeat update has exact readback
agreement; all non-prompt fields are unchanged. New scope was not remotely invoked.
Evidence: `logs/sensing_remaining_scope_seq8_reconciliation_accepted_20261007_1717_r1.json`
and `logs/sensing_heartbeat_phase_update_20261007_1724_r1.json`.

### 2026-10-07 17:37 post-failure sequence8 reconciliation

The single next-normal pinned observation completed with Python exit0 and the
original Result-attribute consumer. In the reviewed eight current/earlier target
families, exact snapshot/result/log names and target-filtered own accounting,
sequence8 had no remote record. Node004 was idle. Main and independent new-record
qualification PASS. This resolves the observed post-failure absence within that
scope; it neither reverses the consumed original default/--submit nor authorizes
another actual call. A distinct once-only recovery authority was requested from
the human and has not been received. Further scientific dispatch stays held in
sequence8 then odd9/11/13/15/17/19 order. The earlier SSH failure remains preserved.

At17:37:53+08 only baseline_3/_4 allocated24CPU; this is not subsequent admission
capacity. Accepted19280 and every settled child/software run were excluded. No
admission, installation, submission or scientific/runtime execution occurred.
The completed seq8 hook is being retired from routine baseline observation while
the consumed route waits for direction. StaticStage1=17/18; full-parent comparison,
provisional energy and manuscripts remain unchanged.
Evidence: `logs/sensing_continuation_observation_20261007_1737_r1.json` and
`logs/sensing_continuation_observation_20261007_1737_focused_readback_r1.json`.

The new software-identity controller is prepared only:260 lines,21 new mocked
contracts PASS on first run (0.161s), independent narrow review and main new-source
readback PASS. It reuses the pinned Session lazily and only the existing INSTALL_FILE
literal, avoiding the old controller's reachable top-level scientific import.
Real software request/source/allocation and future live admission remain absent;
default/installation/--submit are NOT_INVOKED, exact runtime versions UNOBSERVED.
This preparation does not provide seq8 recovery authority or parent certification.
Existing worker/launcher and their19 settled tests were unchanged and not rerun.
Evidence: `logs/stage1_v10k_parent_runtime_identity_controller_preparation_20261007_r1.json`.

The next-normal baseline-only observer was activated after two NEW scope contracts
and independent exact-delta review PASS. Only the completed1669B seq8 hook was
removed; baseline_3–_7, empty Stage1 scope and Result handling are unchanged. It has
not been invoked remotely. Sources and prior consumer are preserved at
`logs/sensing_baseline_only_observer_scope_preparation_20261007_1737_r1.json` and
`logs/sensing_baseline_only_observer_scope_accepted_20261007_1737_r1.json`.

The SAME heartbeat remains ACTIVE30min; updated phase has exact prompt readback
agreement with every non-prompt field unchanged. No new monitor or remote request.
Evidence: `logs/sensing_heartbeat_phase_update_20261007_1737_r1.json`.

18:07 heartbeat (captured18:08:20+08) observed only remaining baseline3–7.
Stage1/seq8/parent hooks stayed retired; no admission, recovery or software/runtime
mode was invoked. Human status questions did not grant new once-only seq8 recovery
authority; original modes remain consumed and later odd-child dispatch held in
order. No repeated pending-authority or known-root notification. Latest24CPU is
an observation-time resource fact only. StaticStage1=17/18 and all parent/software
binding prerequisites remain unchanged. Evidence:
`logs/sensing_continuation_observation_20261007_1807_focused_readback_r1.json`.

18:37 heartbeat observed only remaining baseline shards; no Stage1,seq8 or
parent hook, admission, recovery, software/runtime or scientific mode ran.
NEW baseline_4 acceptance changes Stage2 extension4/8 only. Originalseq8 modes
remain consumed and recovery authority REQUESTED_NOT_RECEIVED; status questions
did not grant it. StaticStage1=17/18 and full historical-parent requirements remain
unchanged. Same ACTIVE30-minute monitor continues with no duplicate or repeated
pending-authority/root notification. See the18:37 Stage2 terminal acceptance and
heartbeat phase readback reconciliation records.

### 2026-10-09 08:40 human-delegated sequence8 recovery preparation

After the three necessary actions were explicitly listed, the human said
“请你处理好，我不知道怎么处理”. Main and independent scope judgment accept
this as authority for a distinct once-only seq8/node004 recovery, not replay of
the consumed original modes. The same sibling entry now adds
`--recover-seq8-once`; original21884B source is preserved with direct byte agreement.
All62 NEW mocked contracts passed first run0.46s/exit0, and independent actual-code
review PASS after the initial fresh reconciliation was placed before original admission.
Scientific worker/config/release, seq6 and numerical/resource settings are unchanged.

Exclusive local recovery intent precedes connection; cross-generation target,
account and node checks precede installation, and are repeated after original
postinstallation admission before the sole remote intent/sbatch/receipt chain.
Any attempted or uncertain recovery remains consumed. No actual new recovery,
admission, installation, submission or science occurred: the single existing loader
check still lacked credentials, SSH0. StaticStage1=17/18 and manuscripts unchanged.
Evidence: `logs/stage1_v10k_seq8_once_recovery_preparation_20261009_r1.json`.

### 2026-10-09 11:43 same-source credential reader repair

The human requested fixing the diagnosed local reader. The original128MiB-tail
loader is preserved; a43-line streaming reader retains the same transcript,
human-message filters and exact matching rules. Six new synthetic cases and
independent actual-code review PASS. One pinned read-only request succeeded;
no Stage1 admission/recovery/submission ran. The reviewed distinctseq8 recovery
may proceed only after its fresh target/account/node reconciliation and original
admission. Empty own queue at11:43 is not future capacity. StaticStage1=17/18;
parent and allocation-local authority prerequisites and manuscripts unchanged.
Evidence: `logs/sensing_credential_reader_repair_20261009_r1.json`.

### 2026-10-09 14:36 read-only seq8 eligibility incomplete; recovery unconsumed

Complete nine-family reconciliation and original admission passed at11:55, but
were stale before actual action. A separate fresh read-only request found no target
records/logs/accounting, empty node004 queue, idle node004 and account0CPU at
06:36:06Z only. Its following original admission raised EOFError/empty message;
actual Python exit2 was retained after temporary credential cleanup. No reconnect,
installation, scientific submission or new recovery invocation followed. The
partial reconciliation does not establish complete current eligibility; no numerical,
authentication or host-key failure is inferred. Main and independent new-failure
qualification PASS. Distinct recovery intent remains unconsumed; original modes
remain consumed. Next normal interval uses only the same reviewed functions for
fresh read-only eligibility before any sole recovery. Seq8 then odd9/11/13/15/17/19
order, parent pending state, StaticStage1=17/18 and manuscripts are unchanged.
Evidence: `logs/stage1_v10k_seq8_once_recovery_prerequisites_20261009_1155_r1.json`
and `logs/stage1_v10k_seq8_once_recovery_prerequisites_20261009_1436_capture_failed_r1.json`.

### 2026-10-09 14:42 normal interval — unchanged transport hold

One next-normal same-source/pinned read-only eligibility request ended at connection
with SSH banner diagnostic and SSHException/No existing session, Python exit2.
No target/account/node/scheduler state was captured; no reconnect, installation,
submission or actual recovery/intent consumption occurred. The preceding diagnostic
required local parsing of the retained final JSON line only; no source or request
was repeated. This is the same reported access outage, not numerical failure or
new authentication/host-key rejection. Current eligibility remains unknown;
same ACTIVE30-minute scope and all scientific/manuscript states unchanged.
Evidence: `logs/stage1_v10k_seq8_once_recovery_prerequisites_20261009_1442_transport_failed_r1.json`.

### 2026-10-09 15:15 sole seq8 recovery consumed; next observation is reconciliation only

The next-normal read-only request completed at07:12:14Z with complete nine-family
reconciliation and original admission PASS; independent new-record qualification
PASS. Account0CPU/node004 idle applies to that capture only. The sole authorized
same-entry `--sequence 8 --node node004 --recover-seq8-once` then consumed its
exclusive local intent and returned BLOCKED/exit2 at pinned connection:
SSHException/Error reading SSH protocol banner, run_id
`seq8_09875000_10000000_r2_slurm_20261009T071512Z`, no confirmed job. Local and remote
dispatch flags are retained; local false installation/sbatch flags do not prove
fresh remote absence. This is transport failure, not numerical, authentication or
host-key failure. No within-run reconnect or further remote action followed.

Original and distinct recovery modes are now consumed and cannot be replayed.
Main and independent new-failure qualification PASS. The next-normal consumer
uses the unchanged nine-family remote reconciliation only, retaining all Result
attributes including complete return20 captures. Three NEW local AST/mocked
contracts and independent narrow delta review PASS; this scope was not remotely
invoked here. No admission, installation, submission or retry is reachable.
Seq8 then odd9/11/13/15/17/19 dispatch stays held; a new actual action requires
genuinely new direction after read-only uncertainty reconciliation. Parent runtime
and full-parent binding remain pending; StaticStage1=17/18 and manuscripts unchanged.
The SAME ACTIVE30-minute monitor was updated, with exact saved-prompt readback and
unchanged non-prompt settings. Evidence: `logs/stage1_v10k_seq8_once_recovery_actual_dispatch_20261009_1515_r1.json`,
`logs/sensing_seq8_consumed_recovery_reconciliation_scope_accepted_20261009_1515_r1.json`
and `logs/sensing_seq8_consumed_recovery_heartbeat_update_20261009_r1.json`.

### 2026-10-09 15:42 normal read-only reconciliation — same transport hold

One repaired same-source/pinned Session connection ended at the SSH banner with
SSHException/No existing session, actual Python exit2. No remote command result or
new target/account/node state was captured; no reconnect, admission, installation
or actual mode followed. Main and independent NEW-capture qualification PASS.
This is the same reported transport observation outage, not scientific failure.
Recovery remains consumed and dispatch held; the SAME ACTIVE30-minute next-normal
reconciliation-only scope is unchanged. No accepted result was revisited.
Evidence: `logs/stage1_v10k_seq8_consumed_recovery_reconciliation_20261009_1542_transport_failed_r1.json`.

### 2026-10-09 16:12 normal consumed-target reconciliation — same transport hold

The sole repaired same-source/pinned Session attempt ended at08:17:18.252244Z
with actual Python exit2, SSHException/No existing session at pinned_connection.
No remote result or new target/account/node state was captured. Main and
independent NEW-capture qualification PASS; no reconnect, admission, installation
or actual mode followed. This remains the already reported transport observation
outage, not scientific failure. Both seq8 attempts stay consumed; next-normal
scope remains the exact reviewed read-only nine-family reconciliation only.
No settled result was revisited, scientific counts and manuscripts unchanged.
Evidence: `logs/stage1_v10k_seq8_consumed_recovery_reconciliation_20261009_1612_transport_failed_r1.json`
and its independent qualification.

### 2026-10-09 16:42 complete post-failure reconciliation — new direction pending

One normal repaired same-source/pinned request completed at08:42:18.393779Z,
Python/remote exit0 and empty remote stderr; zndx/UID1004/GID1008 agree. Within
the reviewed nine-family scope, target paths, matching logs/queue/accounting and
node004 queue were empty. Node004idle/account0CPU are AS_OF that capture only,
not an admission or future capacity. Main and independent NEW-record qualification
PASS; no reconnect, admission, installation, submission or science followed.

Both previous seq8 actual identities remain consumed. The human was asked once
for genuinely new direction for a distinct reviewed same-entry one-shot recovery;
authority is REQUESTED_NOT_RECEIVED. Observed absence is not replay permission.
The completed reconciliation consumer is retired/null with original preserved;
do not routinely repeat it while awaiting the decision. Scientific dispatch order,
counts, provisional status and manuscripts unchanged. The SAME ACTIVE30-minute
heartbeat was updated through the app and its full saved prompt/non-prompt fields
agree, with no duplicate, stop or cadence change.
Evidence: `logs/stage1_v10k_seq8_consumed_recovery_reconciliation_20261009_1642_r1.json`,
its independent qualification, `logs/stage1_v10k_seq8_new_recovery_direction_request_20261009_1642_r1.json`
and `logs/sensing_seq8_reconciliation_retirement_heartbeat_update_20261009_r1.json`.

### 2026-10-09 17:08 human-requested backup jump chain

The existing pinned Session now establishes GPU2, then GPU1, then 311linux,
once per route, before any command. Prior operator backup host identities are
pinned; missing credentials, authentication, identity or channel-policy failures
stop. Established commands are never replayed. Original transport bytes are
preserved; 30 new mocked transport and 16 new same-source reader cases passed
on their first runs, with independent narrow review PASS. One small GPU2-to-HPC
identity read passed; backup availability was not tested live. All credentials
were temporary and cleared. No science or submission occurred; consumed seq8
identities, pending new direction and scientific order remain unchanged. The
same ACTIVE30-minute heartbeat saved the new transport rules without other
field changes. Evidence: `logs/sensing_hpc_jump_chain_implementation_20261009_r1.json`,
its identity-smoke qualification and heartbeat-update record.

### 2026-10-09 18:46 renewed continuation; second Seq8 recovery held before action

The direct human continuation request authorizes one distinct same-entry Seq8/node004
second recovery, not replay of either consumed recovery or original mode. The old
34746-byte controller is preserved. The new fixed `--recover-seq8-second-once`
route passed 26 new focused cases on its first run and independent narrow review;
scientific settings, worker and original admission remain unchanged.

One new read-only eligibility request selected GPU2. Nine-family reconciliation
completed at 10:46:40Z with no target record; original admission then raised
EOFError and Python exited 2. This incomplete prerequisite is not scientific
failure or current complete capacity. No second-recovery actual mode, intent,
installation or submission occurred; no reconnect followed. Next normal interval
requires complete fresh reconciliation and original admission before any sole
actual action. Old consumed modes remain consumed. Stage1 counts, provisional
energy and manuscripts are unchanged.
Evidence: `logs/stage1_v10k_seq8_second_recovery_preparation_20261009_r1.json`,
the `1846_capture_failed_r1.json` prerequisite record and its independent qualification,
and `logs/sensing_seq8_second_recovery_readonly_scope_20261009_r1.json`.

### 2026-10-09 18:58–19:08 Seq8 second recovery submitted; new initial observation

Complete fresh eligibility passed at 10:55:55Z and original admission completed
at 10:56:45Z. The authorized second-recovery mode was invoked exactly once and
confirmed job19337/node004, run `seq8_09875000_10000000_r2_slurm_20261009T105808Z`,
interval [0.9875,1.0]. Both internal reconciliations, exclusive installation and
local/remote intent/receipt records agree. The initial connection trace is retained;
no scientific command was replayed. This mode and every earlier Seq8 mode are now
consumed permanently. Main and independent submission readback passed.

One new bounded initial observation at 11:08:29Z confirms RUNNING on node004,
24 logical CPUs mapped to 12 physical cores, 64GiB virtual-address protection,
13 matching inherited resource locks, correct receipt and two heartbeats. Both
small stderr tails are empty. Main and independent initial-chain readback passed;
these settled initial details will be omitted from routine observation. This is
runtime progress only, not child or historical-parent scientific acceptance.
Next interval admission follows frozen sequence9; no later child is dispatched
before fresh target/account/node admission. Static Stage1 and manuscripts remain
unchanged.

Evidence: `logs/stage1_v10k_seq8_second_recovery_actual_dispatch_20261009_1858_r1.json`,
its original output, confirmed receipt and independent qualification;
`logs/stage1_v10k_seq8_job19337_initial_observation_20261009_r1.json` and its
independent qualification. The prerequisite consumer is retired.

At 11:15:07Z, the new sequence9 prerequisite consumer stopped after connection
establishment on a local `selected_jump` AttributeError, before any queue or
original-admission request. No actual-mode intent was consumed; eligibility is
unknown and no retry followed. The sole correction uses the real existing
`selected_gateway` field. One new actual-field synthetic contract and independent
delta/failure review passed. Only the corrected source may run next normal
interval; original scientific entries and settings are unchanged.
Evidence: `logs/stage1_v10k_remaining_seq9_prerequisites_20261009_1915_capture_failed_r1.json`,
the distinct readonly-scope correction, field contract and independent qualification.

The same ACTIVE30-minute heartbeat now retires all consumed Seq8 recovery modes,
uses only the reviewed normal new-job scope, and schedules corrected sequence9
prerequisites before any unconsumed actual action. Its original prompt and other
fields were preserved. Evidence:
`logs/sensing_parallel_continuation_heartbeat_phase_update_20261009_1920_r1.json`.

### 2026-10-09 19:25–19:40 sequence9 admitted and submitted once

The corrected prerequisite consumer completed the original admission: node001
idle/empty, released relationships and source/dependency/resource checks intact,
with account24 CPU. Its returned evidence lacked target log/accounting records;
that limitation was retained, not treated as full qualification. A separate
necessary small read at 11:32:23Z found no matching sequence9 log, accounting or
queue record and refreshed account24 CPU. Three new observer contracts and
independent scope/capture readback passed; the scientific controller was unchanged.

The existing sequence9 `--submit` entry was then invoked exactly once, confirming
job19347/node001, run `seq9_10125000_10187500_r2_slurm_20261009T113448Z`, interval
[1.0125,1.01875]. Its exclusive local intent/receipt and captured output agree;
independent new-submit readback passed. This actual mode is permanently consumed,
and both prerequisite consumers are retired. No next odd interval was submitted.

One new initial capture at 11:40:22Z shows19347 RUNNING with24 logical/12 physical
CPUs,64GiB virtual-address protection,13 matching inherited locks, fixed receipt
and first heartbeat, empty small stderr, and no terminal exit. This is runtime
progress, not child or historical-parent acceptance. Initial details are excluded
from subsequent normal observation after independent readback. Science settings,
static Stage1 counts, provisional energy and manuscripts remain unchanged.

Evidence: `logs/stage1_v10k_remaining_seq9_prerequisites_20261009_1925_r1.json`,
the distinct1932 target observation and preactual qualification;
`logs/stage1_v10k_remaining_seq9_actual_dispatch_20261009_1934_r1.json` and original
output/local records; `logs/stage1_v10k_seq9_job19347_initial_observation_20261009_r1.json`.

New initial-chain independent qualification passed. The same 30-minute heartbeat
now uses the reviewed joint normal caller for19337/19347; three new caller contracts
and independent review passed, without a remote invocation of that normal scope.
Phase update: `logs/sensing_parallel_continuation_heartbeat_phase_update_20261009_1945_r1.json`.

### 2026-10-09 20:34 normal observation

One pinned Session observed only19337/node004 and19347/node001 in normal phase.
Both remain RUNNING with24 CPUs each; heartbeat counts are19/12, latest
12:29:33Z/12:30:36Z. Bounded solver/Slurm stderr are empty, no exit is published.
Main and independent new-capture readback passed. Initial chains and accepted
results were not reaudited. No admission or submission followed; these two
allocations already fill the48-CPU policy at this capture, not future capacity.
No child/full-parent acceptance, count or provisional-energy promotion occurs.
Evidence: `logs/sensing_stage1_joint_normal_observation_20261009_2034_r1.json`
and its independent qualification.

### 2026-10-09 21:04 normal observation

The reviewed joint normal caller captured19337/node004 and19347/node001 once
through one pinned Session, Python/remote exit0. Both remain RUNNING with24 CPUs;
heartbeats25/18, latest12:59:38Z/13:00:41Z, no exit and empty bounded stderr.
Main and independent new-capture qualification passed. No initial-chain or
accepted-result audit, admission, submission or scientific acceptance followed.
The48-CPU allocation applies only to this capture; later ordered targets wait.
Evidence: `logs/sensing_stage1_joint_normal_observation_20261009_2104_r1.json`
and its independent qualification. Static counts and provisional energy are unchanged.

### 2026-10-09 21:33 normal observation

The same joint caller observed only19337/node004 and19347/node001 through one
pinned Session, Python/remote exit0. Both remain RUNNING with24 CPUs; heartbeat
counts31/24, latest13:29:44Z/13:30:46Z, no terminal exit and empty bounded stderr.
Main and independent new-capture qualification passed. No initial-chain or
accepted-result audit, admission, submission or scientific acceptance occurred.
The observed allocations are not future capacity admission. Static counts,
full-parent reconciliation status and provisional-energy exclusion are unchanged.
Evidence: `logs/sensing_stage1_joint_normal_observation_20261009_2133_r1.json`
and its independent qualification.

### 2026-10-09 22:07 normal observation

One pinned Session observed only19337/node004/seq8 and19347/node001/seq9,
each exact normal scope once, with Python and both remote exits0. Both are
RUNNING with24 CPUs; heartbeats38/31, latest14:04:49Z/14:05:50Z, terminal
exit records absent and bounded stderr empty. Main and independent new-capture
qualification passed. No initial-chain or accepted-result audit, admission,
submission or scientific acceptance occurred. These observations do not provide
future account/node admission; all consumed identities and the fixed next-odd
order remain unchanged. Static17/18, full-parent reconciliation and provisional
energy exclusion are unchanged.
Evidence: `logs/sensing_stage1_joint_normal_observation_20261009_2207_r1.json`
and its independent qualification.

### 2026-10-09 22:33 normal observation

The unchanged joint caller used one pinned Session and each fixed normal scope
once. Python and both remote exits0;19337/node004 and19347/node001 remain
RUNNING with24 CPUs each, heartbeats43/36 and latest14:29:53Z/14:30:54Z.
Exit records are absent and bounded solver/Slurm stderr is empty. Main and
independent new-capture qualification passed. No scientific acceptance,
admission, submission or initial-chain/accepted-result audit occurred.
These time-specific records are not future capacity admission. All consumed
identities, next-odd order, static17/18 and provisional-energy exclusion remain.
Evidence: `logs/sensing_stage1_joint_normal_observation_20261009_2233_r1.json`
and its independent qualification.

### 2026-10-09 23:03 normal observation

One unchanged joint normal caller used one pinned Session and each exact-job
source once, selectedGPU2; Python and both remote exits0. At15:03:39Z,
19337/node004 and19347/node001 remain RUNNING24CPU each with49/42 heartbeats,
latest14:59:58Z/15:00:59Z. Exit records are absent and bounded stderr is empty.
Main and independent new-capture qualification passed. This is time-specific
healthy observation only, not child/full-parent acceptance or future capacity
admission. No initial-chain/accepted-result audit or new scientific submission
occurred. All consumed identities, fixed next-odd order, static17/18 and
provisional-energy exclusion remain unchanged.
Evidence: `logs/sensing_stage1_joint_normal_observation_20261009_2303_r1.json`
and its independent qualification.

### 2026-10-09 23:33 normal observation

The unchanged joint normal caller used one pinned Session and each exact source
once, selectedGPU2; Python and both remote exits0. At15:33:22/24Z,
19337/node004 and19347/node001 remain RUNNING24CPU each with55/48 heartbeats,
latest15:30:02Z/15:31:03Z. Exit records are absent and bounded stderr is empty.
Main and independent new-capture qualification passed. The initial main absent
job_observations-key projection error is retained; only its local key was
corrected to the actual jobs schema, without replaying a remote request.
This is time-specific observation, not child/full-parent acceptance or future
resource admission. No initial-chain/accepted-result audit or new submission.
All consumed identities, next-odd order, static17/18 and energy exclusion remain.
Evidence: `logs/sensing_stage1_joint_normal_observation_20261009_2333_r1.json`
and its independent qualification.

### 2026-10-10 00:04 normal observation

The same joint caller used one pinned Session and each unchanged fixed source
once, selectedGPU2; Python and both remote exits0. At16:04:02/03Z,
19337/node004 and19347/node001 remain RUNNING24CPU each, heartbeat61/54,
latest16:00:07Z/16:01:06Z. Exit records are absent and bounded stderr is empty.
Main and independent new-capture qualification passed. These are time-specific
observations, not terminal child/full-parent acceptance or future account
capacity. No new admission/submission, initial-chain or accepted-result audit
occurred. All consumed identities, fixed next-odd order and static17/18 remain.
Evidence: `logs/sensing_stage1_joint_normal_observation_20261010_0004_r1.json`
and its independent qualification.

### 2026-10-10 00:33 normal observation

The unchanged joint caller used one pinned Session and each fixed normal source
once, selectedGPU2; Python and both remote exits0. At16:33:25/26Z,
19337/node004 and19347/node001 remain RUNNING24CPU each, heartbeat67/60,
latest16:30:11Z/16:31:12Z. Exit records are absent and bounded stderr is empty.
Main and independent new-capture qualification passed. No terminal child or
full-parent acceptance, future capacity admission or new dispatch is inferred.
All consumed identities, fixed next-odd order and static17/18 remain unchanged.
Evidence: `logs/sensing_stage1_joint_normal_observation_20261010_0033_r1.json`
and its independent qualification.

### Oct10 01:06 continuation — joint normal capture

The unchanged joint caller used one pinned Session and each fixed normal source
once, selectedGPU2; Python and both remote exits0. At17:06:26/27Z,
19337/node004 and19347/node001 remain RUNNING24CPU each, heartbeat74/67,
latest17:05:16Z/17:06:18Z. Exit records are absent and bounded stderr is empty.
Main and independent new-capture qualification passed. No terminal child or
full-parent acceptance, fresh account admission or new dispatch is inferred.
Both actual identities remain consumed; later odd11/13/15/17/19 retain the
fixed order and genuinely fresh complete reconciliation and original admission.
Static17/18, provisional-energy exclusion and manuscripts remain unchanged.
Evidence: `logs/sensing_stage1_joint_normal_observation_20261010_0103_r1.json`
and `logs/sensing_stage1_joint_normal_observation_independent_qualification_20261010_0103_r1.json`.

### Oct10 01:33 continuation — joint normal capture

The unchanged joint caller used one pinned Session and both fixed normal sources
once, selectedGPU2; Python and both remote exits0. At17:33:35/36Z,
19337/node004 and19347/node001 remain RUNNING24CPU each, heartbeat79/72,
latest17:30:21Z/17:31:22Z. Exit records are absent and bounded stderr is empty.
Main and independent new-capture qualification passed. This is not terminal
child/full-parent acceptance or future account admission. Both actual identities
remain consumed; later odd11/13/15/17/19 retain fixed order and genuinely fresh
complete reconciliation plus original admission. Static17/18 and manuscripts
remain unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_0133_r1.json` and
`logs/sensing_stage1_joint_normal_observation_independent_qualification_20261010_0133_r1.json`.

### Oct10 02:03 continuation — joint normal capture

One unchanged joint caller/Session read both fixed normal sources once viaGPU2,
Python/both remote exits0. At18:03:30/31Z,19337/node004 and19347/node001 are
RUNNING24CPU each, heartbeat85/78/latest18:00:26Z/18:01:27Z. Exit records remain
absent and bounded stderr empty. Main and independent new-capture qualification
passed. No terminal scientific acceptance, full-account admission or new dispatch
is inferred. Actual identities remain consumed, fixed later-odd order and original
fresh reconciliation/admission remain required; static17/18 and manuscripts unchanged.
Evidence: `logs/sensing_stage1_joint_normal_observation_20261010_0203_r1.json`
and `logs/sensing_stage1_joint_normal_observation_independent_qualification_20261010_0203_r1.json`.

### Oct10 02:36 continuation — joint normal capture

One unchanged joint caller/Session observed each fixed normal source once via GPU2,
Python/both remote exits0. At18:36:06Z,19337/node004 and19347/node001 remain
RUNNING24CPU each, heartbeat92/84/latest18:35:32Z/18:31:32Z. Exit records are
absent and bounded stderr empty; main and independent new-capture qualification
passed. This is not child/full-parent acceptance, full-account or future admission.
Consumed identities, later-odd order and original fresh admission remain unchanged;
static17/18 and manuscripts unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_0233_r1.json` and
`logs/sensing_stage1_joint_normal_observation_independent_qualification_20261010_0233_r1.json`.

### Oct10 03:03 continuation — normal capture and seq8 solve phase

The unchanged joint caller used one pinned Session and each exact-job normal
source once via GPU2, Python/both remote0. At19:03:32/33Z,19337/node004 and
19347/node001 remain RUNNING24CPU each, heartbeat97/90/latest19:00:36Z/19:01:36Z,
exits absent and bounded stderr empty. Newly captured seq8 solver stdout records
setup_complete and solve_start at18:52:30Z, setup_time_s28335.614469463006.
Main and independent new-capture qualification passed: computational phase
progress is not child/full-parent acceptance or full-account/future admission.
All actual identities and later-odd order/fresh admission remain unchanged;
static17/18, provisional-energy exclusion and manuscripts unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_0303_r1.json` and
`logs/sensing_stage1_joint_normal_observation_independent_qualification_20261010_0303_r1.json`.

### Oct10 03:33 continuation — seq9 entered the solve phase

One unchanged joint normal caller used one pinned Session and both fixed sources
once via GPU2, Python/both remote0. At19:33:22Z,19337/node004 and19347/node001
remain RUNNING24CPU each, heartbeat103/96/latest19:30:40Z/19:31:40Z, exits absent
and bounded stderr empty. Newly captured seq9 solver stdout records setup_complete
and solve_start at19:27:58Z, setup_time_s28297.255756384693. Independent NEW capture
qualification passed. This is computational phase progress only, not child/full-parent
acceptance or full-account/future admission. No additional admission or submission
occurred; all consumed identities, later-odd order, static17/18, provisional-energy
exclusion and manuscripts remain unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_0333_r1.json` and
`logs/sensing_stage1_joint_normal_observation_independent_qualification_20261010_0333_r1.json`.
### Oct10 04:05 continuation — normal solve observation

One unchanged joint normal caller used one pinned Session via GPU2, Python and both
remote exits0. At20:05:52Z,19337/node004 and19347/node001 remained RUNNING24CPU
each, heartbeat110/102/latest20:05:45Z/20:01:44Z, terminal exits absent and bounded
stderr empty. No scientific terminal outcome, admission, submission or runtime
identity observation occurred. Stage2 preparation has no new executable step that
can resolve the missing actual runtime/binding/allocation-local authority; the
prepared py310 prerequisite caller remains dormant. All consumed identities and
settled scopes stay retired; static17/18, formal0/18 and manuscripts are unchanged.
The existing ACTIVE30-minute heartbeat phase/cadence is unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_0403_r1.json`.
Independent thin qualification of this new capture passed; no settled checks were repeated.

### Oct10 04:33 continuation — unchanged normal solve state

One unchanged joint normal caller via GPU2 captured19337/node004 and19347/node001
at20:33:14Z: RUNNING24CPU each, heartbeat115/108/latest20:30:48Z/20:31:48Z,
terminal exits absent and bounded stderr empty. No new scientific terminal outcome,
admission or submission occurred. Stage2 preparation and the existing heartbeat
phase/cadence are unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_0433_r1.json`.
Its delayed independent thin qualification arrived in the05:03 heartbeat and passed;
the original capture was retained unchanged and no repeat check was requested.

### Oct10 05:03 continuation — normal solve observation

The same joint caller via GPU2 captured both fixed jobs at21:03:15Z, RUNNING24CPU
each; heartbeat121/114/latest21:00:53Z/21:01:52Z, exits absent and bounded stderr
empty. No new terminal outcome, admission or submission. Stage2 preparation and
the existing heartbeat phase/cadence are unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_0503_r1.json`.
Its delayed independent thin qualification arrived in the05:33 heartbeat and passed;
the original capture was retained unchanged and no repeat check was requested.

### Oct10 05:35 continuation — normal solve observation

The same joint caller via GPU2 captured both fixed jobs at21:35:03Z, RUNNING24CPU
each; heartbeat127/120/latest21:30:57Z/21:31:56Z, exits absent and bounded stderr
empty. No new terminal outcome, admission or submission. Stage2 preparation and
the existing heartbeat phase/cadence are unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_0533_r1.json`.
Its delayed independent thin qualification arrived in the06:03 heartbeat and passed;
the original capture was retained unchanged and no repeat check was requested.

### Oct10 06:03 continuation — normal solve observation

The same joint caller via GPU2 captured both fixed jobs at22:03:06Z, RUNNING24CPU
each; heartbeat133/126/latest22:01:02Z/22:01:59Z, exits absent and bounded stderr
empty. No new terminal outcome, admission or submission. Stage2 preparation and
the existing heartbeat phase/cadence are unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_0603_r1.json`.
Its delayed independent thin qualification arrived in the06:33 heartbeat and passed;
the original capture was retained unchanged and no repeat check was requested.

### Oct10 06:33 continuation — normal solve observation

The same joint caller via GPU2 captured both fixed jobs at22:33:12Z, RUNNING24CPU
each; heartbeat139/132/latest22:31:08Z/22:32:02Z, exits absent and bounded stderr
empty. No new terminal outcome, admission or submission. Stage2 preparation and
the existing heartbeat phase/cadence are unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_0633_r1.json`.
Its delayed independent thin qualification arrived in the07:03 heartbeat and passed;
the original capture was retained unchanged and no repeat check was requested.

### Oct10 07:03 continuation — normal solve observation

The same joint caller via GPU2 captured both fixed jobs at23:04:44Z/23:04:45Z,
RUNNING24CPU each; heartbeat145/138/latest23:01:13Z/23:02:07Z, exits absent and
bounded stderr empty. No new terminal outcome, admission or submission. Stage2
preparation and the existing heartbeat phase/cadence are unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_0703_r1.json`.
Its delayed independent thin qualification arrived in the07:54 heartbeat and passed;
the original capture was retained unchanged and no repeat check was requested.

### Oct10 07:54 continuation — new seq9 scheduler terminal

The unchanged joint caller via GPU2 captured19337 RUNNING24CPU and19347
COMPLETED0:0 at23:54:48Z/23:54:49Z.19347's original exit records successful
publication; stdout reports202 pairs. This is not yet scientific acceptance.
19337 has155 heartbeats/latest23:51:21Z, no exit and empty bounded stderr.
Only the newly terminal19347 proceeds to necessary small-file recovery/readback;
no actual submission was repeated. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_0754_r1.json`.

New19347 child readback passed main and independent review:202 pairs, max relative
residual4.774611842447442e-8 under1e-7, unchangedtol1e-9; lower/upper boundary
gaps3.471368075103065e-5/2.085163997689321e-6 exceed1e-8. Nine original small
files23322B were copied exclusively with complete byte agreement; original
compute-node all-record validation, canonical/publication/claim/exit/time/logs
agree. No NPZ/array content was read locally/login/jump. This accepts CHILD_ONLY,
not its full historical parent, final Stage1 merge or provisional energy.
`logs/stage1_v10k_remaining_seq9_19347_terminal_20261010_r1/terminal_acceptance.json`
is authoritative;19347 is retired. The new19337-only caller has a reviewed exact
tuple removal and two FIRST memory contracts PASS; no new remote invocation.

The shared py310 prerequisite returned account24CPU but original measured-node
capacity admission held (ValueError/Python2); numeric capacity details were not
returned, so no specific memory/load cause or fresh eligibility is inferred.
No actual software intent/install/job was consumed; no subsequent remote request
occurred. Next intervals retain the original admission/settings and frozen odd
dispatch order. Evidence:
`logs/sensing_py310_runtime_identity_prerequisites_20261010_0802_held_r1.json`.

### Oct10 08:26 continuation — remaining seq8 normal observation

The reviewed19337-only normal caller viaGPU2 captured RUNNING24CPU at00:26:09Z,
161 heartbeats/latest00:21:27Z, no exit and empty bounded stderr. Main and
independent new-capture qualification PASS; no terminal child or parent acceptance
or full-account capacity is inferred. The original complete tool output was
retained from the exact current-session completion after a local payload-type
projection correction, without a remote reread. Evidence:
`logs/sensing_stage1_remaining_normal_observation_20261010_0826_r1.json`.

The sharedpy310 prerequisite again retained account24CPU then held on the unchanged
measured-node capacity admission, ValueError/Python2 at00:29:03Z. No concrete
capacity values were returned; software actual opportunity remains unconsumed,
runtime versions unobserved, and no further remote request followed this run.
Next frozen odd target11 uses only the original reviewed entry, after complete
fresh target/account/node/locks/log/accounting and original admission. Its new
readonly caller is being prepared separately, not remotely invoked or submitted.

That exact seq11/node001 proposed readonly scope is now independently reviewed;
five new memory-only contracts passed FIRST run0.001636s/Python0. It adds only
missing target log/accounting and original own-account CPU evidence before the
unchanged preflight. No original controller/worker/settings changed; no real
admission, installation or actual mode occurred. Next normal interval may use
`logs/stage1_v10k_remaining_seq11_readonly_scope_accepted_20261010_r1.json` once;
current node/account/target eligibility remains unobserved. Complete fresh PASS
alone permits the original sole seq11 submission; any actual uncertainty holds.

### Oct10 09:01 — sequence11 sole submission confirmed

The new readonly target/account capture at00:57:07Z and original admission
completed00:57:48Z passed main and independent focused readback. Exact seq11
logs/accounting/queue and local attempts were absent; own account allocated24CPU,
node001 was idle/empty, and unchanged source/release/resource/lock admission passed.
These observations were admission evidence only, not scientific acceptance.

The original named remaining-first-children entry was invoked once with
`--sequence 11 --node node001 --submit`, confirming19372/node001,
`seq11_10250000_10312500_r2_slurm_20261010T005910Z`, interval[1.025,1.03125].
Python0, exclusive intent/receipt and new independent submission readback agree.
The seq11 actual opportunity is consumed forever; its prerequisite consumers are
retired. The selected jump is absent from the actual receipt and is not inferred.
New bounded initial-chain/normal observation is being prepared separately; no
running state, child acceptance or historical-parent certification is inferred.
Evidence: `logs/stage1_v10k_remaining_seq11_actual_dispatch_20261010_0901_r1.json`
and its original exclusive intent/receipt. Later odd13/15/17/19 retain their fixed
order and fresh complete target/account/node admission; no quota bypass or replay.
StaticStage1=17/18 and provisional energy exclusion are unchanged.

The new19372 initial-only read at01:04:12Z returned RUNNING/node001/24CPU,
one heartbeat/first00:59:30Z, fixed receipt and interval,24 allocated logical CPUs
mapped to12 selected physical-core CPUs, matching13 inherited resource locks,
64GiB virtual limit, wrapper/solver affinity and process lineage, and empty
bounded stderr. Main new-chain readback PASS; independent new-chain qualification
is pending. This is runtime evidence only, not child/parent scientific acceptance.
The new fixed-source/initial/joint caller preparation passed three FIRST
memory-only constant/Result/two-target-success contracts; old bounds/failure
mechanism suites were not repeated. Joint19337+19372 normal activation remains
held for independent new-chain readback. Evidence:
`logs/stage1_v10k_seq11_job19372_initial_observation_20261010_r1.json`.

Independent NEW initial-chain readback PASS; this chain is now settled and
excluded from later normal observation. The three new memory contracts also
passed independent thin result/code qualification without rerun. The reviewed
joint19337+19372 normal caller is active for the next normal interval only,
not invoked in this run. Former19337 singleton stores are retired. Source:
`logs/stage1_v10k_confirmed_19337_19372_normal_scope_accepted_20261010_r1.json`.

The long same-heartbeat phase update was acknowledged but saved with interior
truncation (140001 characters instead of the requested276927). Full prior
instructions are preserved in the new non-overwriting heartbeat backup. A
coherent18072-character current prompt passed independent review and was saved
exactly on the same ACTIVE30-minute heartbeat, retaining all other settings.
No scientific action was replayed. Evidence:
`logs/sensing_heartbeat_compact_prompt_installed_20261010_0915_r1.json`.

### Oct10 09:25 — first joint19337/19372 normal capture

One reviewed pinned Session viaGPU2 captured both unchanged fixed normal scopes,
Python/both remote0. At01:25:35Z19337/node004 was RUNNING24CPU with173 heartbeats,
latest01:21:37Z; at01:25:36Z19372/node001 was RUNNING24CPU with6 heartbeats,
latest01:24:34Z. Both exit records were absent and bounded stderr empty. No
initial-chain readback, settled-result audit, additional admission/submission or
scientific payload read occurred. Main qualification PASS_HEALTHY_NORMAL_ONLY;
independent new-capture qualification is pending. This is not terminal science
or fresh whole-account admission. Existing Stage2 holds and science counts remain
unchanged; no new wrapper/runtime attempt or manuscript change. Same normal
scope/cadence continues; no scientific phase transition or automation edit.
Evidence: `logs/sensing_stage1_joint_normal_observation_20261010_0925_r1.json`.

Independent NEW-capture qualification PASS; raw captures were unchanged and no
remote reread occurred. An initial reviewer string projection treated JSON1 and
1.0 as unequal; only that local comparison was corrected to numeric equality.
The verdict remains healthy normal progress only, not terminal science or
whole-account admission. Same reviewed joint scope continues unchanged.

### Oct10 10:05 — unchanged joint normal scope, healthy new capture

One pinned Session viaGPU2 captured the two fixed normal scopes once, Python/both
remote0. At02:05:14Z19337/node004 was RUNNING24CPU,181 heartbeats/latest02:01:44Z;
at02:05:15Z19372/node001 was RUNNING24CPU,14/latest02:04:38Z. Both exit records
were absent and bounded stderr empty. Main new-capture qualification PASS;
independent qualification is pending. No initial-chain or accepted-result audit,
additional admission/submission, runtime action or scientific payload read occurred.
This is not terminal acceptance or fresh whole-account admission. Stage2 has no
new eligible action without real runtime/binding and allocation-local authority;
no wrapper, repeated test or candidate promotion was substituted. Counts and
manuscripts remain unchanged; same scope and heartbeat cadence continue.
Evidence: `logs/sensing_stage1_joint_normal_observation_20261010_1005_r1.json`.

Independent NEW-capture qualification PASS with numerical JSON value agreement;
no errors, reread or edits to original captures. Both jobs remain healthy normal
progress only. Same joint scope continues; Stage1/Stage2 scientific counts and
all actual production prerequisites remain unchanged.

### Oct10 10:34 — new seq8 numerical failure; seq11 remains active

One reviewed joint normal capture viaGPU2 returned Python/both remote0. Job19337
ended FAILED1:0 at02:30:53Z after15:31:51. The full small solver stdout1901B
reports326 eigenpairs,tol1e-9 and maximum relative residual5.348962100441869e-7,
above the unchanged1e-7 gate; full563B stderr reports the matching RuntimeError.
Exit solver_returncode1/accounting/logs agree. This is a numerical scientific
failure, not an access failure. Inherited receipt.state RUNNING is initial
metadata. Main and independent new-failure qualification PASS; the generated
Result capture already retains the complete small failure logs and terminal
exit, so no redundant remote recovery was made or mislabeled a verified copy.
All seq8 actual identities stay consumed, no retry/tolerance change/acceptance,
and dependent parent science stays held. The failed job leaves normal monitoring.

At02:34:21Z19372/node001 remained RUNNING24CPU with19 heartbeats/latest02:29:42Z,
exit absent and bounded stderr empty. This is not fresh whole-account admission.
No new scientific/software dispatch followed. Next normal scope is being reduced
to19372 only; initial chains, old joint and accepted-job scopes remain retired.
Stage2 production/root holds, StaticStage1=17/18,FormalStage2=0/18 and manuscripts
are unchanged. Evidence:
`logs/sensing_stage1_new_seq8_failure_observation_20261010_1034_r1.json`.

The19372-only caller removes only the failed19337 target tuple; two FIRST new
memory-only contracts PASS, independent source/result review PASS. The unchanged
19372 normal source/Result/failure handling is active for the next interval, not
remotely invoked again here. Old joint stores are retired. The same ACTIVE30min
heartbeat now contains the independently reviewed failure phase exactly, with
all other settings preserved. No scientific/software actual mode, recovery copy,
privilege probe or manuscript change followed the failure.
Evidence: `logs/stage1_v10k_remaining_19372_normal_scope_accepted_20261010_r1.json`
and `logs/sensing_heartbeat_seq8_failure_phase_installed_20261010_r1.json`.

### Oct10 11:35 —19372-only normal observation

One existing pinned Session viaGPU2 captured the unchanged fixed19372 scope once,
Python/remote0. At03:35:07Z19372/node001 was RUNNING24CPU after02:35:46, with32
heartbeats/latest03:34:51Z, exit absent and bounded stderr empty. Main readback
PASS_HEALTHY_NORMAL_ONLY; no terminal science or full-account admission is inferred.
Failed19337 and all accepted jobs remain retired; no initial-chain or settled
source/scientific checks repeated. Same normal scope continues. Evidence:
`logs/sensing_stage1_remaining_normal_observation_20261010_1135_r1.json`.

### Oct10 12:05–12:16 — independent frozen seq13 submitted and initially running

The unchanged19372 normal scope completed once viaGPU2/Pythonremote0 at04:05:19Z:
RUNNING24CPU,38 heartbeats/latest04:04:54Z, exit absent and bounded stderr empty.
Main and independent new-capture qualification passed; this is not terminal science
or full-account admission. Failed19337 and settled initial chains were not observed.

Next frozen odd13/[0.9,0.9125] is independent of failedseq8/unfinishedseq11.
Its constant-only readonly consumer passed independent pre-first review and two
new memory contracts (0.003s). Fresh04:08:52Z target/account reconciliation found
24 allocated CPUs and no seq13 target evidence; original04:09:30Z admission passed
on idle/empty node004 with unchanged resources/locks and Slurm test-only. The sole
original named-entry --sequence13 --node node004 --submit returned Python0/SUBMITTED,
confirming19376 and run_idseq13_09000000_09125000_r2_slurm_20261010T041036Z. Original
exclusive intent/receipt and independent new-submit review agree. Actual selected
jump was unrecorded and is not inferred. Seq13 actual opportunity is consumed forever.

New exact-job source/callers change only confirmed constants/path and append the
normal tuple. Independent review preceded FIRST3new memory tests, PASS0.002s.
One initial read viaGPU2/Pythonremote0 at04:15:58Z found19376 RUNNING24CPU,
first heartbeat04:11:09Z, matching interval/receipt,24logical/12physical-core CPUs,
13 matched inherited locks,64GiBAS and correct affinity/lineage; stderr empty,
exit absent. Main and independent PASS_INITIAL_RUNTIME_CHAIN_ONLY; this chain
is now settled. A local btoa construction error preceded any remote initial request
and was corrected locally; only one actual initial request occurred.

Next interval uses only the accepted19372+19376 joint normal caller; it has not
been invoked remotely here. Former singleton/seq13 prerequisite callers retire.
Next frozen odd is15 then17/19 after fresh complete original admission; no additional
science/software actual mode followed. Scientific counts, failed-child hold,
full-parent reconciliation, tolerances and manuscripts remain unchanged. Records:
`logs/stage1_v10k_remaining_seq13_actual_dispatch_confirmed_20261010_1212_r1.json`,
`logs/stage1_v10k_seq13_job19376_initial_observation_20261010_r1.json` and
`logs/stage1_v10k_confirmed_19372_19376_normal_scope_accepted_20261010_r1.json`.

Independent exact phase-delta review passed; the same ACTIVE30-minute heartbeat
now retains the complete22437-character current prompt exactly on readback,
with identity/thread/cadence/creation time unchanged. No duplicate or extra
remote observation was created. Evidence:
`logs/sensing_heartbeat_seq13_phase_installed_20261010_r1.json`.

### Oct10 12:35 — first unchanged19372/19376 joint normal capture

One reviewed pinned Session viaGPU2 completed both fixed normal requests once,
Python/both remote0. At04:35:13/14Z19372/node001 and19376/node004 were RUNNING24CPU
each, with44/5 heartbeats/latest04:34:59Z/04:31:11Z; exit records absent and bounded
stderr empty. Main new-capture qualification PASS_HEALTHY_NORMAL_ONLY. This is not
terminal science or fresh whole-account admission. No initial-chain/source/science
audit, admission/submission, software-family poll or scientific payload read occurred.
Stage2 binding/isolation holds, scientific counts and manuscripts remain unchanged;
same joint scope and ACTIVE30-minute cadence continue without a phase edit.
Evidence: `logs/sensing_stage1_joint_normal_observation_20261010_1235_r1.json`.

Independent NEW-capture qualification PASS with raw/parsed value agreement;
no reread or settled tests. Record:
`logs/sensing_stage1_joint_normal_observation_20261010_1235_independent_qualification_r1.json`.

### Oct10 13:05 — unchanged joint normal observation

One existing pinned Session viaGPU2 completed both fixed normal requests once,
Python/both remote0. At05:05:14/15Z19372/node001 and19376/node004 were RUNNING24CPU
each, with50/11 heartbeats/latest05:05:04Z/05:01:16Z; exits absent and bounded stderr
empty. Main new-capture qualification PASS_HEALTHY_NORMAL_ONLY. No terminal science,
fresh whole-account admission, repeated initial/source/science audit or additional
remote/admission action is inferred. Stage2 known holds/counts/manuscripts and the
same ACTIVE30-minute monitoring scope remain unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_1305_r1.json`.

Independent NEW-capture qualification PASS; no reread or tests. Record:
`logs/sensing_stage1_joint_normal_observation_20261010_1305_independent_qualification_r1.json`.

### Oct10 13:35 — healthy unchanged joint normal scope

One pinned Session viaGPU2 completed the two unchanged fixed normal requests,
Python/both remote0. At05:35:11/12Z19372/node001 and19376/node004 were RUNNING24CPU
each,56/17 heartbeats/latest05:35:10Z/05:31:21Z, exits absent and bounded stderr empty.
Main new-capture qualification PASS_HEALTHY_NORMAL_ONLY; no terminal science or fresh
whole-account admission. No initial-chain/source/science audit, extra remote request,
admission/submission or scientific payload read occurred. Stage2 known conditions,
scientific counts, manuscripts and same ACTIVE30-minute monitor remain unchanged.
Evidence: `logs/sensing_stage1_joint_normal_observation_20261010_1335_r1.json`.

Independent NEW-capture qualification PASS, without reread or tests. Record:
`logs/sensing_stage1_joint_normal_observation_20261010_1335_independent_qualification_r1.json`.

### Oct10 14:05 — unchanged normal observation, no new terminal state

One pinned Session viaGPU2 completed both fixed normal requests once,
Python/both remote0. At06:05:14Z19372/node001 and19376/node004 were RUNNING24CPU
each,61/23 heartbeats/latest06:00:13Z/06:01:26Z; exits absent and bounded stderr empty.
Bounded solver stdout still contains setup_start only for both. Main new-capture
qualification PASS_HEALTHY_NORMAL_ONLY, not terminal science or fresh full-account
admission. No initial-chain/source/science audit, additional remote request,
admission/submission or payload read. Stage2 known conditions, scientific counts,
manuscripts and same ACTIVE30-minute monitoring scope remain unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_1405_r1.json`.

Independent NEW-capture qualification PASS, without reread or tests. Record:
`logs/sensing_stage1_joint_normal_observation_20261010_1405_independent_qualification_r1.json`.

### Oct10 14:35 — unchanged joint normal progress

One pinned Session viaGPU2 completed both fixed normal requests once,
Python/both remote0; local polling only awaited the same command. At06:35:18Z
19372/node001 and19376/node004 were RUNNING24CPU each,68/29 heartbeats/latest
06:35:16Z/06:31:31Z, exits absent and bounded stderr empty. Solver stdout remains
setup_start only. Main qualification PASS_HEALTHY_NORMAL_ONLY; no terminal science
or fresh full-account admission. No repeated initial/source/science audit, additional
remote request, admission/submission or payload read. Stage2 known conditions,
scientific counts/manuscripts and same ACTIVE30-minute scope remain unchanged.
Evidence: `logs/sensing_stage1_joint_normal_observation_20261010_1435_r1.json`.

Independent NEW-capture qualification PASS, without reread or tests. Record:
`logs/sensing_stage1_joint_normal_observation_20261010_1435_independent_qualification_r1.json`.

### Oct10 15:05 — unchanged joint normal progress

One pinned Session viaGPU2 completed both fixed normal requests once,
Python/both remote0. At07:05:20/21Z19372/node001 and19376/node004 were RUNNING24CPU
each,73/35 heartbeats/latest07:00:21Z/07:01:36Z; exits absent and bounded stderr empty.
Solver stdout remains setup_start only. Main and independent new-capture qualification
PASS_HEALTHY_NORMAL_ONLY, not terminal science or fresh full-account admission.
No initial/source/science audit, additional remote/admission action or payload read.
Stage2 known conditions/counts/manuscripts and same ACTIVE30-minute scope unchanged.
Evidence: `logs/sensing_stage1_joint_normal_observation_20261010_1505_r1.json` and
`logs/sensing_stage1_joint_normal_observation_20261010_1505_independent_qualification_r1.json`.

### Oct10 15:35 — unchanged joint normal progress

One pinned Session viaGPU2 completed both fixed normal requests once,
Python/both remote0; local polling only awaited the same command. At07:37:53/56Z
19372/node001 and19376/node004 were RUNNING24CPU each,80/42 heartbeats/latest
07:35:27Z/07:36:41Z; exits absent and bounded stderr empty. Solver stdout remains
setup_start only. Main qualification PASS_HEALTHY_NORMAL_ONLY, not terminal science
or fresh full-account admission. No repeated initial/source/science audit, additional
remote/admission action or payload read. Stage2 known conditions/counts/manuscripts
and the same ACTIVE30-minute scope remain unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_1535_r1.json`.

Independent NEW-capture qualification PASS, without remote reread or settled tests.
Record: `logs/sensing_stage1_joint_normal_observation_20261010_1535_independent_qualification_r1.json`.

### Oct10 16:05 — unchanged joint normal progress

One pinned Session viaGPU2 completed both fixed normal requests once,
Python/both remote0. At08:05:15/16Z19372/node001 and19376/node004 were RUNNING24CPU
each,85/47 heartbeats/latest08:00:31Z/08:01:45Z; exits absent and bounded stderr empty.
Solver stdout remains setup_start only. Main qualification PASS_HEALTHY_NORMAL_ONLY,
not terminal science or fresh full-account admission. No initial/source/science audit,
additional remote/admission action or payload read. Stage2 known conditions/counts/
manuscripts and the same ACTIVE30-minute scope remain unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_1605_r1.json`.

Independent NEW-capture qualification PASS, without remote reread or settled tests.
Record: `logs/sensing_stage1_joint_normal_observation_20261010_1605_independent_qualification_r1.json`.

### Oct10 16:35 — unchanged joint normal progress

One pinned GPU2 Session, both fixed normal requests once, Python/both remote0;
local polling only awaited that command. At08:35:16Z19372/node001 and19376/node004
were RUNNING24CPU each,91/53 heartbeats/latest08:30:36Z/08:31:50Z, exits absent,
bounded stderr empty and solver stdout setup_start only. Main qualification
PASS_HEALTHY_NORMAL_ONLY; no scientific acceptance or fresh full-account admission.
No additional remote/admission/science/payload action; Stage2 holds, counts,
manuscripts and same ACTIVE30-minute scope unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_1635_r1.json`.

Independent NEW-capture qualification PASS, without remote reread or settled tests.
Record: `logs/sensing_stage1_joint_normal_observation_20261010_1635_independent_qualification_r1.json`.

### Oct10 17:05 — healthy normal observation; seq11 solve started

One pinned GPU2 Session completed both fixed normal requests once, Python/both remote0.
At09:05:17/18Z19372/node001 and19376/node004 were RUNNING24CPU each,97/59 heartbeats/
latest09:00:41Z/09:01:56Z, exits absent and bounded stderr empty. NEW19372 solver log
records setup_complete after28168.006s and solve_start at08:49:53Z;19376 remains
setup_start. This is internal running progress only, not terminal science, acceptance
or fresh account admission. No new remote/admission/science/payload action; Stage2
holds, counts/manuscripts and current normal scope unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_1705_r1.json`.

Independent NEW-capture qualification PASS_NORMAL_INTERNAL_PROGRESS_ONLY; no remote
reread or settled tests. Record:
`logs/sensing_stage1_joint_normal_observation_20261010_1705_independent_qualification_r1.json`.

### Oct10 17:35 — unchanged healthy joint normal progress

One pinned GPU2 Session completed both fixed normal requests once, Python/both remote0.
At09:35:11/12Z19372/node001 and19376/node004 were RUNNING24CPU each,103/65 heartbeats/
latest09:30:45Z/09:32:00Z; exits absent and bounded stderr empty. Solver logs remain
seq11 solve_start/seq13 setup_start. Main qualification PASS_HEALTHY_NORMAL_ONLY;
no terminal science or fresh account admission. No additional remote/admission/science/
payload action; Stage2 holds, counts/manuscripts and current normal scope unchanged.
Evidence: `logs/sensing_stage1_joint_normal_observation_20261010_1735_r1.json`.

Independent NEW-capture qualification PASS, without remote reread or settled tests.
Record: `logs/sensing_stage1_joint_normal_observation_20261010_1735_independent_qualification_r1.json`.

### Oct10 18:05 — unchanged healthy joint normal progress

One pinned GPU2 Session completed both fixed normal requests once, Python/both remote0.
At10:05:15/16Z19372/node001 and19376/node004 were RUNNING24CPU each,109/71 heartbeats/
latest10:00:50Z/10:02:05Z; exits absent, bounded stderr empty, solver logs unchanged
at seq11 solve_start/seq13 setup_start. Main qualification PASS_HEALTHY_NORMAL_ONLY;
no terminal science or fresh account admission. No additional remote/admission/science/
payload action; Stage2 holds, counts/manuscripts and current normal scope unchanged.
Evidence: `logs/sensing_stage1_joint_normal_observation_20261010_1805_r1.json`.

Independent NEW-capture qualification PASS, without remote reread or settled tests.
Record: `logs/sensing_stage1_joint_normal_observation_20261010_1805_independent_qualification_r1.json`.

### Oct10 18:35 — unchanged healthy joint normal progress

One pinned GPU2 Session completed both fixed normal requests once, Python/both remote0.
At10:35:10Z19372/node001 and19376/node004 were RUNNING24CPU each,115/77 heartbeats/
latest10:30:55Z/10:32:10Z; exits absent, bounded stderr empty, solver logs unchanged
at seq11 solve_start/seq13 setup_start. Main qualification PASS_HEALTHY_NORMAL_ONLY;
no terminal science or fresh account admission. No additional remote/admission/science/
payload action; Stage2 holds, counts/manuscripts and current normal scope unchanged.
Evidence: `logs/sensing_stage1_joint_normal_observation_20261010_1835_r1.json`.

Independent NEW-capture qualification PASS, without remote reread or settled tests.
Record: `logs/sensing_stage1_joint_normal_observation_20261010_1835_independent_qualification_r1.json`.

### Oct10 19:05 — healthy normal capture viaGPU1; local framing diagnostic retained

The unchanged consumer completed both fixed requests once through one selected GPU1
Session, Python/both remote0. Original local output retains an SSH-banner/WinError10054
diagnostic before its unique final complete JSON report; the exact failed hop was not
observed. Whole-output parsing initially failed locally; only the retained final JSON
line was then parsed, with no remote reconnect/replay/additional request. Local polling
only awaited the original command. At11:05:29Z19372/node001 and19376/node004 were
RUNNING24CPU each,121/83 heartbeats/latest11:00:59Z/11:02:15Z, exits absent and bounded
stderr empty. Solver logs remain seq11 solve_start/seq13 setup_start. This is healthy
normal evidence, not scientific failure/acceptance or fresh account admission. Stage2
holds, counts/manuscripts and current normal scope unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_1905_r1.json`.

Independent NEW-capture qualification PASS_HEALTHY_NORMAL_WITH_RETAINED_DIAGNOSTIC,
without remote reread or settled tests. Record:
`logs/sensing_stage1_joint_normal_observation_20261010_1905_independent_qualification_r1.json`.

### Oct10 19:35 — unchanged healthy joint normal progress

One pinned GPU2 Session completed both fixed normal requests once, Python/both remote0,
with no leading transport diagnostic. At11:35:15Z19372/node001 and19376/node004 were
RUNNING24CPU each,127/89 heartbeats/latest11:31:02Z/11:32:20Z; exits absent, bounded
stderr empty and solver logs unchanged at seq11 solve_start/seq13 setup_start.
Main qualification PASS_HEALTHY_NORMAL_ONLY, not scientific acceptance or fresh
account admission. No additional remote/admission/science/payload action; Stage2
holds, counts/manuscripts and current normal scope unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_1935_r1.json`.

Independent NEW-capture qualification PASS, without remote reread or settled tests.
Record: `logs/sensing_stage1_joint_normal_observation_20261010_1935_independent_qualification_r1.json`.

### Oct10 20:05 — healthy normal observation; seq13 solve started

One pinned GPU2 Session completed both fixed normal requests once, Python/both remote0;
local polling only awaited the same command. At12:05:26/27Z19372/node001 and19376/node004
were RUNNING24CPU each,133/95 heartbeats/latest12:01:07Z/12:02:24Z, exits absent and
bounded stderr empty. NEW19376 solver log records setup_complete after28074.068s and
solve_start at11:59:58Z;19372 remains in solve. This is internal running progress only,
not terminal science/acceptance or fresh account admission. No additional remote/
admission/science/payload action; Stage2 holds, counts/manuscripts and normal scope
unchanged. Evidence: `logs/sensing_stage1_joint_normal_observation_20261010_2005_r1.json`.

Independent NEW-capture qualification PASS_NORMAL_INTERNAL_PROGRESS_ONLY; no remote
reread or settled tests. Record:
`logs/sensing_stage1_joint_normal_observation_20261010_2005_independent_qualification_r1.json`.

### Oct10 20:35 — unchanged healthy joint normal progress

One pinned GPU2 Session completed both fixed normal requests once, Python/both remote0;
local polling only awaited that command. At12:35:17Z19372/node001 and19376/node004 were
RUNNING24CPU each,139/101 heartbeats/latest12:31:11Z/12:32:29Z, exits absent, bounded
stderr empty and both solver logs unchanged in solve. Main qualification
PASS_HEALTHY_NORMAL_ONLY, not scientific acceptance or fresh account admission.
No additional remote/admission/science/payload action; Stage2 holds, counts/manuscripts
and current normal scope unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_2035_r1.json`.

Independent NEW-capture qualification PASS, without remote reread or settled tests.
Record: `logs/sensing_stage1_joint_normal_observation_20261010_2035_independent_qualification_r1.json`.

### Oct10 21:05 — unchanged healthy joint normal progress

One pinned GPU2 Session completed both fixed normal requests once, Python/both remote0;
local polling only awaited that command. At13:07:45Z/13:07:46Z19372/node001 and
19376/node004 were RUNNING24CPU each,146/108 heartbeats/latest13:06:16Z/13:07:35Z,
exits absent, bounded stderr empty and both solver logs unchanged in solve.
Main qualification PASS_HEALTHY_NORMAL_ONLY, not scientific acceptance or fresh
account admission. No additional remote/admission/science/payload action; Stage2
holds, counts/manuscripts and current normal scope unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_2105_r1.json`.

Independent NEW-capture qualification PASS, without remote reread or settled tests.
Record: `logs/sensing_stage1_joint_normal_observation_20261010_2105_independent_qualification_r1.json`.

### Oct10 21:35 — unchanged healthy joint normal progress

One pinned GPU2 Session completed both fixed normal requests once, Python/both remote0;
local polling only awaited that command. At13:35:24Z19372/node001 and19376/node004
were RUNNING24CPU each,151/113 heartbeats/latest13:31:19Z/13:32:39Z, exits absent,
bounded stderr empty and both solver logs unchanged in solve. Main qualification
PASS_HEALTHY_NORMAL_ONLY, not scientific acceptance or fresh account admission.
No additional remote/admission/science/payload action; Stage2 holds, counts/manuscripts
and current normal scope unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_2135_r1.json`.

Independent NEW-capture qualification PASS, without remote reread or settled tests.
Record: `logs/sensing_stage1_joint_normal_observation_20261010_2135_independent_qualification_r1.json`.

### Oct10 22:05 — unchanged healthy joint normal progress

One pinned GPU2 Session completed both fixed normal requests once, Python/both remote0;
the local command completed on its first call. At14:05:15Z19372/node001 and19376/node004
were RUNNING24CPU each,157/119 heartbeats/latest14:01:22Z/14:02:44Z, exits absent,
bounded stderr empty and both solver logs unchanged in solve. Main qualification
PASS_HEALTHY_NORMAL_ONLY, not scientific acceptance or fresh account admission.
No additional remote/admission/science/payload action; Stage2 holds, counts/manuscripts
and current normal scope unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_2205_r1.json`.

Independent NEW-capture qualification PASS, without remote reread or settled tests.
Record: `logs/sensing_stage1_joint_normal_observation_20261010_2205_independent_qualification_r1.json`.

### Oct10 22:35 — unchanged healthy joint normal progress

One pinned GPU2 Session completed both fixed normal requests once, Python/both remote0;
local polling only awaited that command. At14:35:25Z19372/node001 and19376/node004
were RUNNING24CPU each,163/125 heartbeats/latest14:31:25Z/14:32:49Z, exits absent,
bounded stderr empty and both solver logs unchanged in solve. Main qualification
PASS_HEALTHY_NORMAL_ONLY, not scientific acceptance or fresh account admission.
No additional remote/admission/science/payload action; Stage2 holds, counts/manuscripts
and current normal scope unchanged. Evidence:
`logs/sensing_stage1_joint_normal_observation_20261010_2235_r1.json`.

Independent NEW-capture qualification PASS, without remote reread or settled tests.
Record: `logs/sensing_stage1_joint_normal_observation_20261010_2235_independent_qualification_r1.json`.

### Oct10 23:05 — new19372 terminal candidate; normal pair retired

One pinned GPU2 Session made only the first fixed normal request.19372/node001,
seq11 `[1.025,1.03125]`, was COMPLETED0:0 after13:42:51; worker/solver exit0,
status complete and scientific_result_published at14:42:12Z. Complete1895B solver
stdout reports246 pairs, tol1e-9, max residual6.708578009688178e-8 below1e-7,
and validation.performed false. This is a terminal candidate, not child acceptance.
The exact queue request returned1/empty/Invalid job id specified for the completed
job; accounting and worker exit agree. Remote0/stderr empty, but capture_complete
false caused local Python2 and stopped BEFORE19376. This is neither a transport/
authentication failure nor a solver failure. No further remote request occurred.
19376 is UNOBSERVED THIS RUN, not newly confirmed healthy or fresh capacity.

Main and independent NEW-capture disposition PASS_TERMINAL_CANDIDATE_HOLD. Records:
`logs/sensing_stage1_joint_normal_observation_20261010_2305_r1.json` and
`logs/sensing_stage1_joint_normal_observation_20261010_2305_independent_qualification_r1.json`.
These are generated retained Result captures, not copied-byte-verified originals.
Necessary exclusive small-file original-worker readback, unchanged compute-node
all-record validation and independent focused acceptance remain pending. No rerun,
payload copy, parent/energy promotion, capacity/admission or dispatch occurred.

19372 routine observation and the19372+19376 normal pair are now retired; historical
copies and all consumed actual identities remain preserved. A narrow future19376-only
consumer removes only the newly terminal tuple; independent consumer-delta review PASS.
Fallback: `logs/stage1_v10k_confirmed_19376_normal_scope_accepted_20261010_2305_r1.json`.
It was not remotely invoked this run. No initial chain or settled test was repeated.
Stage2 holds, StaticStage1=17/18, formalStage2=0/18 and manuscripts remain unchanged.

Independent phase/peer-envelope review PASS; original credential/cleanup/exit envelope
is preserved and decoded consumer equals the reviewed19376-only source. The SAME
heartbeat phase update was installed ACTIVE at30-minute cadence; exact single readback
confirmed prompt/id/thread/cadence/created_at unchanged except the reviewed phase delta.
Records: `logs/sensing_stage1_seq11_terminal_phase_and_peer_independent_review_20261010_2305_r1.json`
and `logs/sensing_heartbeat_seq11_terminal_phase_installed_20261010_2305_r1.json`.

### Oct10 23:35 — new19376 terminal candidate; all normal scopes retired

The sole19376 normal request completed through selected pinned GPU1, remote0 and
correct zndx/UID1004/GID1008 at15:35:53Z. A retained leading Paramiko banner-reset
diagnostic belongs to pre-command establishment; the failed hop is unobserved.
19376/node004, seq13 `[0.9,0.9125]`, was COMPLETED0:0 after11:07:52; worker/solver0,
complete/scientific_result_published at15:18:51Z. Complete1889B solver stdout reports
157 pairs, tol1e-9 and max residual9.181780634066057e-9 below1e-7. The optional
solver validation.performed false does not describe the original worker's separate
all-record validation before publication. No scientific child acceptance is inferred.

Exact squeue returned1/empty/Invalid job id specified, while accounting/worker exit
agree on terminal completion. capture_complete false/local Python2 ended this run;
no further remote request, SFTP/readback, admission or dispatch occurred. This is
neither selected-session transport/authentication failure nor solver failure. Raw
output was retained before a local JSON parsing repair; no remote replay occurred.
Main and independent disposition PASS_NEW19376_TERMINAL_CANDIDATE_HOLD. Evidence:
`logs/sensing_stage1_peer_normal_observation_20261010_2335_r1.json` and
`logs/sensing_stage1_peer_normal_observation_20261010_2335_independent_qualification_r1.json`.
These are generated Result captures, not copied-byte-verified original files.

19376 routine observation is retired, as are all previous normal scopes. Both19372
and19376 await necessary original small-file readback and independent focused child
acceptance. Two new fixed nine-file preparations retain the existing65536B/file,
262144B aggregate and non-overwriting helper limits; neither was remotely invoked.
Readback is19372 first and19376 at a later interval, only after independent scope
review. Reconcile original published.validation with canonical/claim/exit/time/log
evidence; do not launch another validator, rerun science or read/copy NPZ/arrays.
Preparations: `logs/stage1_v10k_seq11_19372_terminal_readback_preparation_20261010_2335_r1.json`
and `logs/stage1_v10k_seq13_19376_terminal_readback_preparation_20261010_2335_r1.json`.
No fresh whole-account capacity is inferred from these separate terminal captures.
Stage2 holds, StaticStage1=17/18, formalStage2=0/18, provisional energy exclusion
and manuscripts remain unchanged.

Independent narrow review PASS for both NEW readback preparations and the actual
heartbeat phase delta, without remote requests or tests. The SAME monitor was
updated ACTIVE at30-minute cadence; one exact local readback confirmed the reviewed
prompt and preserved identity/thread/cadence/created_at. Records:
`logs/sensing_stage1_both_terminal_phase_and_readback_independent_review_20261010_2335_r1.json`
and `logs/sensing_heartbeat_both_terminal_phase_installed_20261010_2335_r1.json`.

### Oct11 00:05 —19372 scientifically accepted, child only

The reviewed NEW19372 terminal readback ran once through pinned GPU2, Python/metadata0.
Nine original small files,23330B total, were exclusively copied and byte verified;
no NPZ/arrays or new science was read/run. Canonical/publication/identical claim/
worker exit/GNU time/log evidence agrees on seq11/node001/run/prefix/[1.025,1.03125].
Original compute-node all-record validation agrees with the canonical result:
246 eigenpairs, tol1e-9, max residual6.708578009688178e-8 below1e-7; both boundary
distances1.2713392651964028e-6 and1.6159144724525731e-6 exceed1e-8. Optional solver
validation false and inherited initial exit.state RUNNING are not terminal failures.
Main and independent focused review PASS;19372 is SCIENTIFICALLY_ACCEPTED_CHILD_ONLY.
No copy rehash, settled test, remote source audit or additional validator was used.

Readback evidence: `logs/sensing_stage1_seq11_19372_terminal_readback_20261011_0005_r1.json`.
Acceptance: `logs/stage1_v10k_seq11_19372_scientific_child_acceptance_20261011_0005_r1.json`.
All19372 observation/readback consumers are retired and all original actual identities
stay consumed. Historical parent[1.025,1.0375], final merge, Stage1 energy and seq12
target-aware shared-boundary integration remain unaccepted/unperformed. No fresh
whole-account capacity or dispatch eligibility is inferred.19376 remains a terminal
candidate for its separately reviewed nine-file readback at the next normal interval;
no19376 request occurred this run. Stage2 holds, StaticStage1=17/18, formalStage2=0/18,
provisional energy exclusion and manuscripts remain unchanged.

Independent phase/envelope review PASS; the next19376 command differs only in its
reviewed consumer payload and was not invoked. Sole future command store:
`sensing_stage1_seq13_19376_terminal_readback_command`; exact fallback:
`logs/stage1_v10k_seq13_19376_terminal_readback_execution_accepted_20261011_0005_r1.json`.
The SAME heartbeat child-acceptance phase was installed ACTIVE at30-minute cadence;
one exact local readback confirmed prompt/id/thread/cadence/created_at preservation.
Record: `logs/sensing_heartbeat_seq11_child_acceptance_phase_installed_20261011_0005_r1.json`.

### Oct11 00:35 —19376 scientifically accepted, child only

The reviewed NEW19376 readback ran once through pinned GPU2, Python/metadata0;
nine original small files,23306B total, were exclusively copied and byte verified.
No NPZ/arrays, new science/validator or accepted-job readback was used. Canonical/
publication/identical claim/worker exit/GNU time/log agree on seq13/node004/run/
prefix/[0.9,0.9125]. Original compute-node all-record validation confirms157 pairs,
tol1e-9 and max residual9.181780634066057e-9 below1e-7. Both boundary distances
3.527866327002194e-5 and1.2270443662143471e-5 exceed1e-8; stderr is empty.
Main and independent focused review PASS: SCIENTIFICALLY_ACCEPTED_CHILD_ONLY.
Readback: `logs/sensing_stage1_seq13_19376_terminal_readback_20261011_0035_r1.json`.
Acceptance: `logs/stage1_v10k_seq13_19376_scientific_child_acceptance_20261011_0035_r1.json`.

All19376 observation/copy/readback/revalidation consumers are retired forever;
all original actual identities remain consumed. No parent[0.9,0.925] acceptance,
final merge/energy promotion, seq14 integration or fresh capacity follows from
this child. No additional remote/admission/submission occurred this run. Next
independent odd target remains15 then17/19 through the original named entry and
genuinely fresh complete admission. Local NEW15 readiness preparation does not
grant actual authority or capacity. Stage2 holds, StaticStage1=17/18, formalStage2=0/18,
provisional energy exclusion and manuscripts remain unchanged.

NEW15 constant-only read-only prerequisite scope and unchanged credential envelope
passed main and independent narrow review; no tests, remote request or actual15
mode ran. Node004 remains a proposal/NOT_OBSERVED. Original local-attempt hold,
fresh exact-target/full-account capture and original preflight(installed=False)
remain required. Scope: `logs/stage1_v10k_remaining_seq15_readonly_scope_preparation_20261011_0035_r1.json`.
Sole future command store: `sensing_stage1_seq15_20261011_readonly_prerequisite_command`;
fallback: `logs/stage1_v10k_remaining_seq15_readonly_execution_accepted_20261011_0035_r1.json`.
Both terminal readback consumers and every prior normal observer remain retired.
The SAME heartbeat phase was updated ACTIVE at30-minute cadence; one exact local
readback confirmed prompt/id/thread/cadence/created_at preservation. Record:
`logs/sensing_heartbeat_seq13_child_acceptance_and_seq15_readonly_phase_installed_20261011_0035_r1.json`.

### Oct11 01:05 — independent frozen15 sole original submission confirmed19391

The reviewed NEW15 prerequisite caller completed through pinned GPU2, Python/remote0.
Fresh17:05:38Z complete own-account capture had0 allocated CPUs and empty exact
target logs/accounting/queue; unchanged original preflight PASS on node004, with
locks available and the intended12 snapshot members uninstalled. Main and
independent NEW-capture qualification PASS. This was not yet submission.

The sole original entry then ran once: `--sequence 15 --node node004 --submit`.
Python0/SUBMITTED and original new local intent/receipt agree on job19391, run
`seq15_08000000_08125000_r2_slurm_20261010T170942Z`, prefix
`all4_w10_08000000_08125000_recert_r2`, interval[0.8,0.8125]. Main and independent
NEW-dispatch qualification PASS; installation/submit-intent/sbatch and permanent
consumption are recorded. Actual selected gateway was not recorded, not inferred
from the prerequisite. Evidence: `logs/stage1_v10k_remaining_seq15_actual_dispatch_confirmed_20261011_0105_r1.json`.
Original15 actual opportunity and its prerequisite caller are consumed/retired
forever; no default/submit/recovery replay or submitter switch is allowed.

No19391 runtime observation or scientific acceptance occurred. Earlier accepted
children remain retired; no seq8 recovery, parent/energy promotion, even-target
integration or additional scientific/software actual action occurred. Pre-submit0CPU
is time-specific and not a current account total. Next initial19391 observation
requires reviewed fixed scope/envelope; next independent scientific target is17
then19 after genuinely fresh complete original admission. Stage2 holds and the
17/18 Stage1 and0/18 formalStage2 totals remain unchanged; manuscripts unchanged.

NEW19391 initial source/consumer and credential envelope passed main and independent
narrow review; only confirmed target constants and the single consumer payload
changed. No tests or initial remote request ran. Sole future command store:
`sensing_stage1_seq15_19391_initial_command`; exact fallback:
`logs/stage1_v10k_seq15_job19391_initial_execution_accepted_20261011_0105_r1.json`.
The19391 initial chain remains NOT_OBSERVED; phase-normal consumer remains NULL.
The SAME heartbeat submission/initial phase was updated ACTIVE at30-minute cadence;
one exact local readback confirmed prompt/id/thread/cadence/created_at preservation.
Record: `logs/sensing_heartbeat_seq15_submission_initial_phase_installed_20261011_0105_r1.json`.

### Oct11 01:35 —19391 healthy initial chain settled; future normal and17 prerequisites prepared

The sole reviewed NEW19391 initial request completed through pinned GPU2,
Python/remote0 at17:35:33Z. Exact seq15/node004/run/prefix/[0.8,0.8125]
and host identity agree. Queue/accounting RUNNING24CPU;6 heartbeats/latest17:35:00Z,
exit absent and both bounded stderr empty. Initial24logical→12physical-core CPUs,
13matched inherited locks,64GiB AS,affinity and process lineage agree. Main and
independent NEWinitial qualification PASS_INITIAL_RUNTIME_CHAIN_ONLY. Evidence:
`logs/stage1_v10k_seq15_job19391_initial_observation_20261011_0135_r1.json`.
Initial chain/consumer is now settled/retired forever; original15 actual and
prerequisite identities remain consumed. This is not child acceptance or fresh
complete own-account capacity. No additional remote request ran this turn.

New19391 normal consumer changes only phase/diagnostic labels and excludes the
settled initial chain. New seq17 read-only scope changes only frozen target
constants to[0.95,0.9625]/all4_w10_09500000_09625000_recert_r2 and proposed node005;
its availability remains NOT_OBSERVED. Original local-attempt hold, fresh exact
target/full-account capture and original preflight(installed=False) remain required.
Main and separate independent scope/envelope/phase reviews PASS; no tests, source
controller changes, normal request,17 request/admission/installation/intent/actual
call or submission occurred. Future fallback commands:
`logs/stage1_v10k_seq15_job19391_normal_execution_accepted_20261011_0135_r1.json` and
`logs/stage1_v10k_remaining_seq17_readonly_execution_accepted_20261011_0135_r1.json`.
Any selected-session failure/uncertainty stops all subsequent remote action that run.
Next independent odd order remains17 then19, with genuinely fresh complete original
admission before any sole actual opportunity. No capacity or new authority is inferred.

The SAME heartbeat phase is ACTIVE at30-minute cadence; one update and exact local
readback preserved id/thread/cadence/created_at and all non-prompt settings. Record:
`logs/sensing_heartbeat_19391_initial_normal_seq17_phase_installed_20261011_0135_r1.json`.
Stage2 known holds, StaticStage1=17/18, formalStage2=0/18, provisional energy exclusion,
parent/even-target holds and manuscripts remain unchanged.

### Oct11 02:05 — healthy19391 normal; independent frozen17 submitted once as19395

The sole unchanged19391 normal request completed through pinned GPU2, Python/remote0
at18:05:55Z: RUNNING24CPU,12heartbeats/latest18:05:06Z, exit absent and bounded stderr
empty. Main and independent NEWnormal qualification PASS_HEALTHY_NORMAL_ONLY;
the initial chain stayed retired. Evidence:
`logs/stage1_v10k_seq15_job19391_normal_observation_20261011_0205_r1.json`.

NEW17 prerequisites then completed once through pinned GPU2, Python/remote0.
Fresh18:06:44Z whole-own-account capture had24allocated CPUs and empty exact17
logs/accounting/queue/local attempts. Original preflight PASS node005idle/empty
queue/available locks, live load0.1/MemAvailable188363760KiB/192logical/no V10k,
release bound and12intended snapshot members uninstalled. Main and independent
qualification PASS. The sole ORIGINAL entry then ran once with
`--sequence 17 --node node005 --submit` after separate credential-envelope review.
Python0/SUBMITTED and original intent/receipt agree on job19395, run
`seq17_09500000_09625000_r2_slurm_20261010T180931Z`, prefix
`all4_w10_09500000_09625000_recert_r2`, frozen interval[0.95,0.9625]. Main and
independent NEWsubmit qualification PASS; actual selected gateway was unrecorded,
not inferred from prerequisites. Evidence:
`logs/stage1_v10k_remaining_seq17_actual_dispatch_confirmed_20261011_0205_r1.json`.
Original17 actual/prerequisite identities are consumed/retired forever. No replay,
submitter switch or recovery is allowed; no additional remote request followed.

Submission is not runtime/initial-chain acceptance, child acceptance or a fresh
post-submit account total. New19395 initial source/consumer/envelope differ only
in confirmed constants/path/labels/payload; main and separate independent narrow
reviews PASS, with no tests, source-controller changes or initial remote request.
Initial chain remains NOT_OBSERVED. Sole future command store:
`sensing_stage1_seq17_19395_initial_command`; fallback:
`logs/stage1_v10k_seq17_job19395_initial_execution_accepted_20261011_0205_r1.json`.
19391 normal remains a later safe-peer scope, never recovery after uncertainty.
Next independent odd target is19 after genuinely fresh complete original admission.

The SAME heartbeat remains ACTIVE at30-minute cadence. One update and exact local
readback preserved id/thread/cadence/created_at and all non-prompt settings. Record:
`logs/sensing_heartbeat_seq17_submission_initial_phase_installed_20261011_0205_r1.json`.
Stage2 known holds, StaticStage1=17/18, formalStage2=0/18, provisional energy exclusion,
parent/even-target holds and manuscripts remain unchanged.

### 2026-10-11 02:35+08 —19395 initial runtime chain settled; later joint normal only

The sole reviewed19395 initial request completed once through pinnedGPU2,
Python/remote0 at18:35:33.210464Z. Exact17/node005/run/prefix/[0.95,0.9625]
and host identity agree. RUNNING24CPU,6heartbeats/latest18:34:43Z, exit absent,
bounded stderr empty. Initial24logical→12physical-core CPUs,13matched inherited
locks,68719476736B AS and affinity/wrapper-solver lineage agree. Main and separate
independent qualification PASS_INITIAL_RUNTIME_CHAIN_ONLY. Capture:
`logs/stage1_v10k_seq17_job19395_initial_observation_20261011_0235_r1.json`;
independent qualification:
`logs/stage1_v10k_seq17_job19395_initial_independent_qualification_20261011_0235_r1.json`.
19395 initial chain/consumer/command are now settled/consumed/retired forever.
19391 was not observed this run; neither scientific acceptance nor fresh
whole-account capacity follows from these separate exact-job observations.

The future joint normal consumer changes only the fixed target tuple of a
retired local template to19391/node004/15 then19395/node005/17. Separate narrow
scope and credential-envelope/phase reviews PASS, with no tests repeated.
One pinned Session, unchanged per-target sources in phase normal, Result retention
before parsing and fail-stop preservation remain; both initial chains are excluded.
The new joint scope was not remotely invoked.19391 singleton is now retired.
Sole accepted future consumer/command fallback:
`logs/stage1_v10k_confirmed_19391_19395_normal_scope_accepted_20261011_0235_r1.json`.
No other remote request, admission,19 prerequisite or scientific/software actual
action occurred. All original actual/prerequisite identities remain consumed.

The SAME heartbeat remains ACTIVE at30-minute cadence. One prompt update and one
exact local readback preserved all non-prompt settings; installed record:
`logs/sensing_heartbeat_19395_initial_joint_normal_phase_installed_20261011_0235_r1.json`.
Stage2 known holds, StaticStage1=17/18, formalStage2=0/18, provisional energy exclusion,
parent/even-target holds and manuscripts remain unchanged.

### 2026-10-11 03:05+08 — unchanged joint normal observation, both jobs healthy

One pinnedGPU2 Session completed the two fixed normal requests in order19391 then
19395, Python0/both remote0. At19:05:34.279302Z,19391/node004/seq15 remains
RUNNING24CPU with24heartbeats/latest19:05:15Z. At19:05:35.942723Z,19395/node005/
seq17 remains RUNNING24CPU with12heartbeats/latest19:04:48Z. Exact run/prefix/
receipt intervals and host identities agree; both exits are absent and bounded
stderr empty. Main and independent new-capture qualification PASS_HEALTHY_NORMAL_ONLY.
Retained generated Result capture (not copied-byte-verified remote originals):
`logs/sensing_stage1_joint_normal_observation_20261011_0305_r1.json`;
independent qualification:
`logs/sensing_stage1_joint_normal_independent_qualification_20261011_0305_r1.json`.

Both initial chains remain settled/retired and were not reread. These are exact-job
time-specific progress observations, not child acceptance or a fresh whole-account
total. No further remote request,19 prerequisite, account admission, readback,
scientific/software actual action, source audit or settled test occurred. No useful
new Stage2 preparation is ready without the already-recorded runtime/control and
administrator isolation authority; no known hold was reprobed. The same reviewed
joint normal scope and ACTIVE30-minute heartbeat remain unchanged. StaticStage1=
17/18, formalStage2=0/18, provisional energy exclusion and manuscripts are unchanged.

### 2026-10-11 03:35+08 — healthy joint normal progress, unchanged phase

One unchanged pinnedGPU2 Session completed19391 then19395, Python0/both remote0.
At19:35:24.124847Z/19:35:24.629750Z both exact jobs remain RUNNING24CPU;
30/18heartbeats latest19:35:19Z/19:34:53Z, exits absent and bounded stderr empty.
Main and independent new-capture qualification PASS_HEALTHY_NORMAL_ONLY. Generated
retained Result capture:
`logs/sensing_stage1_joint_normal_observation_20261011_0335_r1.json`;
independent qualification:
`logs/sensing_stage1_joint_normal_independent_qualification_20261011_0335_r1.json`.
No initial chain, accepted science, source audit or settled test was repeated;
no other remote request,19/software prerequisite, admission, submission or original
small-file readback occurred. This is exact-job progress, not child acceptance or
fresh whole-account capacity. The same joint normal scope/ACTIVE30-minute heartbeat,
Stage2 holds, StaticStage1=17/18, formalStage2=0/18 and manuscripts remain unchanged.

### 2026-10-11 04:05+08 — healthy joint normal progress, unchanged phase

One unchanged pinnedGPU2 Session completed19391 then19395, Python0/both remote0.
At20:05:19.415164Z/20:05:19.899415Z both exact jobs remain RUNNING24CPU;
35/24heartbeats latest20:00:24Z/20:04:59Z, exits absent and bounded stderr empty.
Main and independent new-capture qualification PASS_HEALTHY_NORMAL_ONLY. Generated
retained Result capture:
`logs/sensing_stage1_joint_normal_observation_20261011_0405_r1.json`;
independent qualification:
`logs/sensing_stage1_joint_normal_independent_qualification_20261011_0405_r1.json`.
No initial chain, accepted science, source audit or settled test was repeated;
no other remote request,19/software prerequisite, admission, submission or original
small-file readback occurred. This is exact-job progress, not child acceptance or
fresh whole-account capacity. Joint normal scope, ACTIVE30-minute heartbeat,
Stage2 holds, StaticStage1=17/18, formalStage2=0/18 and manuscripts are unchanged.

### 2026-10-11 04:35+08 — healthy joint normal progress, unchanged phase

One unchanged pinnedGPU2 Session completed19391 then19395, Python0/both remote0.
At20:35:21.954512Z/20:35:22.404281Z both exact jobs remain RUNNING24CPU;
41/30heartbeats latest20:30:28Z/20:35:04Z, exits absent and bounded stderr empty.
Main and independent new-capture qualification PASS_HEALTHY_NORMAL_ONLY. Generated
retained Result capture:
`logs/sensing_stage1_joint_normal_observation_20261011_0435_r1.json`;
independent qualification:
`logs/sensing_stage1_joint_normal_independent_qualification_20261011_0435_r1.json`.
No initial chain, accepted science, source audit or settled test was repeated;
no other remote request,19/software prerequisite, admission, submission or original
small-file readback occurred. This is exact-job progress, not child acceptance or
fresh whole-account capacity. Joint normal scope, ACTIVE30-minute heartbeat,
Stage2 holds, StaticStage1=17/18, formalStage2=0/18 and manuscripts are unchanged.

### 2026-10-11 05:05+08 — healthy joint normal progress, unchanged phase

One unchanged pinnedGPU2 Session completed19391 then19395, Python0/both remote0.
At21:05:20.106971Z/21:05:20.510999Z both exact jobs remain RUNNING24CPU;
47/36heartbeats latest21:00:33Z/21:05:09Z, exits absent and bounded stderr empty.
Main and independent new-capture qualification PASS_HEALTHY_NORMAL_ONLY. Generated
retained Result capture:
`logs/sensing_stage1_joint_normal_observation_20261011_0505_r1.json`;
independent qualification:
`logs/sensing_stage1_joint_normal_independent_qualification_20261011_0505_r1.json`.
No initial chain, accepted science, source audit or settled test was repeated;
no other remote request,19/software prerequisite, admission, submission or original
small-file readback occurred. This is exact-job progress, not child acceptance or
fresh whole-account capacity. Joint normal scope, ACTIVE30-minute heartbeat,
Stage2 holds, StaticStage1=17/18, formalStage2=0/18 and manuscripts are unchanged.

### 2026-10-11 05:35+08 — healthy joint normal progress, unchanged phase

One unchanged pinnedGPU2 Session completed19391 then19395, Python0/both remote0.
At21:35:24.987700Z/21:35:26.440972Z both exact jobs remain RUNNING24CPU;
53/42heartbeats latest21:30:38Z/21:35:14Z, exits absent and bounded stderr empty.
Main and independent new-capture qualification PASS_HEALTHY_NORMAL_ONLY. Generated
retained Result capture:
`logs/sensing_stage1_joint_normal_observation_20261011_0535_r1.json`;
independent qualification:
`logs/sensing_stage1_joint_normal_independent_qualification_20261011_0535_r1.json`.
No initial chain, accepted science, source audit or settled test was repeated;
no other remote request,19/software prerequisite, admission, submission or original
small-file readback occurred. This is exact-job progress, not child acceptance or
fresh whole-account capacity. Joint normal scope, ACTIVE30-minute heartbeat,
Stage2 holds, StaticStage1=17/18, formalStage2=0/18 and manuscripts are unchanged.

### 2026-10-11 06:05+08 — healthy joint normal progress, unchanged phase

One unchanged pinnedGPU2 Session completed19391 then19395, Python0/both remote0.
At22:05:21.347021Z/22:05:21.840792Z both exact jobs remain RUNNING24CPU;
59/48heartbeats latest22:00:43Z/22:05:19Z, exits absent and bounded stderr empty.
Main and independent new-capture qualification PASS_HEALTHY_NORMAL_ONLY. Generated
retained Result capture:
`logs/sensing_stage1_joint_normal_observation_20261011_0605_r1.json`;
independent qualification:
`logs/sensing_stage1_joint_normal_independent_qualification_20261011_0605_r1.json`.
No initial chain, accepted science, source audit or settled test was repeated;
no other remote request,19/software prerequisite, admission, submission or original
small-file readback occurred. This is exact-job progress, not child acceptance or
fresh whole-account capacity. Joint normal scope, ACTIVE30-minute heartbeat,
Stage2 holds, StaticStage1=17/18, formalStage2=0/18 and manuscripts are unchanged.

### 2026-10-11 06:35+08 — healthy joint normal progress, unchanged phase

One unchanged pinnedGPU2 Session completed19391 then19395, Python0/both remote0.
At22:35:30.841764Z/22:35:31.321752Z both exact jobs remain RUNNING24CPU;
65/54heartbeats latest22:30:48Z/22:35:24Z, exits absent and bounded stderr empty.
Main and independent new-capture qualification PASS_HEALTHY_NORMAL_ONLY. Generated
retained Result capture:
`logs/sensing_stage1_joint_normal_observation_20261011_0635_r1.json`;
independent qualification:
`logs/sensing_stage1_joint_normal_independent_qualification_20261011_0635_r1.json`.
No initial chain, accepted science, source audit or settled test was repeated;
no other remote request,19/software prerequisite, admission, submission or original
small-file readback occurred. This is exact-job progress, not child acceptance or
fresh whole-account capacity. Joint normal scope, ACTIVE30-minute heartbeat,
Stage2 holds, StaticStage1=17/18, formalStage2=0/18 and manuscripts are unchanged.

### 2026-10-11 07:05+08 — healthy joint normal progress, unchanged phase

One unchanged pinnedGPU2 Session completed19391 then19395, Python0/both remote0.
At23:05:26.108997Z/23:05:26.637116Z both exact jobs remain RUNNING24CPU;
71/59heartbeats latest23:00:52Z/23:00:26Z, exits absent and bounded stderr empty.
The19395 heartbeat age300.637s is near its nominal300s cadence, not a new stall.
Main and independent new-capture qualification PASS_HEALTHY_NORMAL_ONLY. Generated
retained Result capture:
`logs/sensing_stage1_joint_normal_observation_20261011_0705_r1.json`;
independent qualification:
`logs/sensing_stage1_joint_normal_independent_qualification_20261011_0705_r1.json`.
No initial chain, accepted science, source audit or settled test was repeated;
no other remote request,19/software prerequisite, admission, submission or original
small-file readback occurred. This is exact-job progress, not child acceptance or
fresh whole-account capacity. Joint normal scope, ACTIVE30-minute heartbeat,
Stage2 holds, StaticStage1=17/18, formalStage2=0/18 and manuscripts are unchanged.

### 2026-10-11 07:35+08 — healthy joint normal progress, unchanged phase

One unchanged pinnedGPU2 Session completed19391 then19395, Python0/both remote0.
At23:35:23.398525Z/23:35:23.926856Z both exact jobs remain RUNNING24CPU;
77/65heartbeats latest23:30:57Z/23:30:30Z, exits absent and bounded stderr empty.
Main and independent new-capture qualification PASS_HEALTHY_NORMAL_ONLY. Generated
retained Result capture:
`logs/sensing_stage1_joint_normal_observation_20261011_0735_r1.json`;
independent qualification:
`logs/sensing_stage1_joint_normal_independent_qualification_20261011_0735_r1.json`.
No initial chain, accepted science, source audit or settled test was repeated;
no other remote request,19/software prerequisite, admission, submission or original
small-file readback occurred. This is exact-job progress, not child acceptance or
fresh whole-account capacity. Joint normal scope, ACTIVE30-minute heartbeat,
Stage2 holds, StaticStage1=17/18, formalStage2=0/18 and manuscripts are unchanged.

### 2026-10-11 08:05+08 — healthy joint normal progress, unchanged phase

One unchanged pinnedGPU2 Session completed19391 then19395, Python0/both remote0.
At2026-10-11T00:05:23.681410Z/00:05:24.197307Z both exact jobs remain RUNNING24CPU;
83/71heartbeats latest00:01:02Z/00:00:35Z, exits absent and bounded stderr empty.
Main and independent new-capture qualification PASS_HEALTHY_NORMAL_ONLY. Generated
retained Result capture:
`logs/sensing_stage1_joint_normal_observation_20261011_0805_r1.json`;
independent qualification:
`logs/sensing_stage1_joint_normal_independent_qualification_20261011_0805_r1.json`.
No initial chain, accepted science, source audit or settled test was repeated;
no other remote request,19/software prerequisite, admission, submission or original
small-file readback occurred. This is exact-job progress, not child acceptance or
fresh whole-account capacity. Joint normal scope, ACTIVE30-minute heartbeat,
Stage2 holds, StaticStage1=17/18, formalStage2=0/18 and manuscripts are unchanged.

### 2026-10-11 08:35+08 — access held before Session

Cwd and Git root verified. A presence-only local check found all four temporary
credential variables absent. No private transcript, credential loader, normal
consumer, Session or remote request was used. Absence in a fresh process does not
show credentials were revoked: earlier envelopes loaded and cleared them. The
legacy transcript-based envelope is held until supported secure provisioning and
its narrow envelope review are available.19391/19395 are unobserved this interval;
08:05 remains their last verified healthy capture. This is no scientific failure.

Record: `logs/sensing_remote_credential_access_hold_20261011_0835_r1.json`.
Independent access/prompt-delta review passed. The same ACTIVE30-minute heartbeat
was updated through the app and its exact candidate read back; one access notice
is due, subsequent unchanged holds stay quiet. Fixed normal scope, scientific
constraints, Stage2 holds, StaticStage1=17/18, formalStage2=0/18 and manuscripts
remain unchanged. Installation record:
`logs/sensing_heartbeat_credential_access_phase_installed_20261011_0835_r1.json`.

### 2026-10-15 — scheduler key observation preparation and queued control task

The human requested continuation through scheduleurm. The existing fixed normal
scope remains19391 then19395; only an observation-specific explicit-key Session
factory was added. Original transport pins, normal sources, Result retention,
first-failure stop and password-environment cleanup remain unchanged. Fifteen new
mock cases passed; independent narrow review permits this fixed read-only control
task with an exclusive intent created before any Session. It does not qualify
the old scheduler lifecycle for scientific submissions.

Scheduleurm task t0094 is fixed to local with the project cwd and no launch
staging. Its first targeted dispatch waited for the existing local concurrency
slot; no intent/output or remote job observation had occurred at that snapshot.
19391/19395 current scientific states remain unobserved, not inferred from node
software checks. Review: `logs/sensing_stage1_scheduler_key_observer_review_20261015_r1.json`.
No scientific submission, admission, accepted-child readback or initial-chain
repetition occurred. StaticStage1=17/18 and provisional energy exclusion remain.

### 2026-10-15 — seq15 accepted child; seq17 newly observed numerical failure

The retained t0094 capture contains only19391: COMPLETED0:0 and complete solver
stdout93pairs, residual1.938411112138106e-8. Exact terminal squeue returned1,
so the fixed consumer correctly stopped before19395. Scheduler clones t0101 and
t0102 returned consumed without a Session. The old joint scope is retired.

The new19391 nine-file readback completed once via pinnedGPU2, metadata0 and
Python0;23284B were exclusively copied and byte verified. Canonical/publication/
identical claim/exit/GNUtime/log and original outer published.validation agree.
Main and independent focused acceptance PASS_CHILD_ONLY: interval[0.8,0.8125],
93pairs, tol1e-9, maximum residual1.938411112138106e-8; boundary distances
1.3664050471140499e-4/1.6075791485148372e-4 exceed1e-8. Original optional inner
validationFalse and inherited exit.state RUNNING do not negate outer publication.
Acceptance: `logs/stage1_v10k_seq15_19391_scientific_child_acceptance_20261015_r1.json`.
19391 is retired from all observation, copy and revalidation. Parent[0.8,0.825]
and seq16 target-aware integration remain pending; no global energy promotion.

A separately reviewed new peer-only19395 request then completed remote0 viaGPU2
with correct identity. It establishes FAILED1:0 after13:37:02, worker/solver1 at
2026-10-11T07:46:32Z. Complete1906B stdout and571B stderr agree on219reported
pairs and max residual1.0330246669932793e-6 above unchanged1e-7. This is numerical
scientific failure, not authentication or transport failure. Exact squeue1 also
made capture incomplete, and all further remote actions in this run stopped.
Retained capture: `logs/sensing_stage1_scheduler_key_peer19395_normal_20261015_r1.json`;
independent failure disposition:
`logs/stage1_v10k_seq17_19395_failure_independent_qualification_20261015_r1.json`.
No redundant copy is needed.19395 and its peer observer are retired; original17
actual/prerequisite identities remain consumed. Do not accept partial pairs/energy,
replay original17 or execute new recovery without direct human direction.
Dependent parent/seq18 work remains held. StaticStage1=17/18 and formalStage2=0/18.

The scheduler now excludes local. Its readback-controller submission was rejected
at argument validation before any intent or Session. Necessary read-only control
used the reviewed direct key Session; no node-table change or scientific dispatch
bypass occurred. No new19 admission or actual scientific submission occurred.

### 2026-10-15 — new seq17 recovery direction confirmed, route not yet executable

The human directly confirmed the new failed-child bisection work order. The
preparation fixes ordered[0.95,0.95625] then[0.95625,0.9625], distinct prefixes,
unchanged solver/settings/resources and real half1 acceptance/midpoint evidence
before half2. Main narrow review agrees with original64G Slurm memory,64GiB AS,
24logical/12physical, live memory96GiB/load18,24h/watchdog82800 and account48CPU.
Config/document:
`configs/stage1_v10k_seq17_failed_child_bisection_20261015_r1.json`;
`docs/stage1_v10k_seq17_failed_child_bisection_work_order_20261015_r1.md`.
First JSON/coordinate checks passed; this is not an executable recovery entry.

Independent inspection establishes that installed scheduleurm deliberately
removed Slurm launch/management, has no external-job registration, and cannot
follow or cancel a newly submitted Slurm job. local is absent and hpc-login is
monitor-only. Do not substitute direct process launch, copy keys to gateways,
hand-fill job IDs, or mark a short submitter completed as scientific completion.
The recovery direction does not need another confirmation; actual dispatch
requires an approved project-scoped scheduler integration or reviewed alternative
route. No new actual intent, installation, admission, submission or science ran.
Readiness: `logs/sensing_seq17_recovery_route_readiness_20261015_r1.json`.

### 2026-10-15 — direct scheduler route selected; new half1 preparation held before installation

The human explicitly selected scheduleurm-managed direct compute processes, without
Slurm management. This supersedes the preceding route-choice hold, not any consumed
scientific identity. New fixed half1 worker/controller and focused synthetic checks
passed narrow review; original solver, numerical standards, CPU/locks, address-space
limit, heartbeat/watchdog and outer publication checks are retained. Half2 remains held.
Review: `logs/stage1_seq17_direct_preparation_review_20261015_r1.json`.

One new preparation intent was consumed before the pinned-key Session. GPU2 returned
eight complete small account/node captures with the correct account/hosts. Preinstall
admission held on node001 PID358295: another same-user native-transit compute process
was not reconciled to a current scheduler resource reservation. No own-user legacy
allocation appeared, but that cannot establish zero direct account occupancy.
No source/manifest installation, scientific submit or solver execution followed; no
process was killed/adopted and no further remote request occurred after the hold.
Evidence: `logs/stage1_seq17_direct_half1_install_20261015_r1.json` and its exclusive intent.
This is incomplete resource accounting, not authentication, environment or numerical
science failure. The preparation consumer is consumed; any later fresh observation
uses a new reviewed purpose, never replays this installation identity.
All old accepted/failed evidence, parent/half2 holds and StaticStage1=17/18 are unchanged.

### 2026-10-15 — current account observation and direct lifecycle repair

A new read-only account-purpose capture completed eight requests viaGPU2, each
remote0 with empty stderr, but PID358295/node001 remains unreconciled to a scheduler
reservation. No installation, scientific submission, peer interference or further
remote action followed. The new capture is consumed; no old installation caller was
replayed. Disposition: `logs/stage1_seq17_direct_account_reconciliation_disposition_20261015_r1.json`.

Actual scheduler code review exposed two new-worker draft defects before any run:
its separate solver session could survive outer-group cancellation, and its14-lock
tuple contradicted the unchanged13-lock verifier. Project-only repairs keep the
scientific subtree in the real scheduler group and retain the original resource
checks; additional account/guard FDs remain inherited. Signal arrival during discovery
or wrapper exit is now termination143, not numerical failure. Focused checks and
independent changed-path review passed; shared scheduler and original solver were not
modified. Evidence: `logs/stage1_seq17_direct_lifecycle_delta_review_20261015_r1.json`.
This supersedes the earlier draft's corresponding review portions without changing
old accepted/adverse evidence. Actual runtime/import/installation/dispatch remains
unperformed; half2, parent reconciliation, energy promotion and counts stay held.

### 2026-10-15 direct continuation: completed small observations, no new computation

The new compact node001 kernel capture returned remote0/389B with no own-user
processes; former PID358295 was absent. The new r2 preparation then retained eight
successful account/node captures but held before runtime/import/installation because
its initial scheduler record could not be reconciled. Its exact historical task was
not retained and remains unidentified. A controller-only before/after queue fold now
handles observed completion conservatively without adding remote sweeps; five first
new tests and root review passed. See
`logs/stage1_seq17_direct_scheduler_snapshot_delta_review_20261015_r1.json`.

A later independent mechanism admission observed four other-project scheduler groups
on node007, missing from the local queue. The necessary complete kernel capture found
all-thread eligibility of64 logical CPUs per group and no finite bandwidth quota;
this is not64 allocated/busy CPUs or256 summed CPUs. The retained48-logical policy
cannot currently establish room. No subsequent Stage1 installation or scientific
dispatch occurred; first-half actual opportunity remains unattempted. Policy direction
has been requested, without peer interference or revival of consumed identities.
See `logs/sensing_cross_scheduler_account_hold_20261015_r1.json`. Half2, parent,
energy promotion and StaticStage1=17/18 remain unchanged.

### 2026-10-15 measured CPU resources: actual first-half solver running

Human explicitly replaced the historical48-logical project cap with measured
node001-node006 resource-aware Scheduleurm placement. Original numerical tolerances,
24logical/12physical cores,64GiB,96GiB minimum,load18,watchdog82800,heartbeat300 and
one V10k per node/six released intervals were retained. The original numerical
installation was preserved. A local argparse refusal created no task; subsequent
t0247 failed on missing compute-node squeue before run_science/claim/Popen and is
retired, not a numerical failure. Its exact evidence and terminal no-retry record
bound a new control-only correction, with no overwrite or restart.

The sole new t0264 on node005 now runs
`seq17_09500000_09562500_r2_direct_control3_20261015T140138Z`, interval[0.95,0.95625].
One new pinnedGPU2 initial capture remote0 shows receipt/first heartbeat, no exit,
empty solver stderr and original SLEPc setup. Logical CPUs0-11/96-107 map to physical
cores0-11; wrapper246458→solver246459 share PGID/SID246428 and thirteen inherited
resource FD identities. Root and independent disposition is
PASS_INITIAL_RUNTIME_CHAIN_ONLY. Initial observation/chain is now settled/retired;
only later exact-task normal metadata/tails may be observed, without repeated initial
checks or old accepted/failed hooks. Acceptance record:
`logs/stage1_seq17_direct_t0264_initial_qualification_20261015_r1.json`.

This is actual computation, not scientific child acceptance. Half2 requires complete
accepted half1 and real shared-boundary comparison; parent/full merge/energy and
StaticStage1=17/18 remain unchanged. No automatic replay or new heartbeat was created.

### 2026-10-16 — t0264 first half scientifically accepted; real midpoint comparison next

The new normal terminal observation found t0264/node005 complete, worker/solver0,
published at2026-10-16T00:47:05Z. Its normal observer is now retired. A separately
reviewed fixed readback then copied seven necessary original small files,16672B,
through pinnedGPU2 with remote0/Python0 and the existing copied-byte verifier.
No NPZ, arrays, original matrix, initial runtime chain or retired job was reread.

Canonical/final stdout, original outer all-record published.validation, identical
claim completion, worker exit and GNU time agree. Root and independent focused
acceptance passed for105 eigenpairs, tol1e-9, maximum residual1.064051800870365e-8
below1e-7. Endpoints0.9500689151900381/0.956191224430094 have boundary gaps
6.89151900381546e-5/5.8775569906077685e-5, both above1e-8. The optional inner
validation=False is not the completed outer worker validation. Acceptance:
`logs/stage1_t0264_scientific_child_acceptance_20261016_r1.json`; independent:
`logs/stage1_t0264_child_independent_qualification_20261016_r1.json`.

This accepts half1 only. Its actual identity, normal observation, original readback
and acceptance are consumed/retired; do not repeat them. The next necessary science
is a new CPU-node scalar spectrum/modal comparison with historical diagnostic parent
all4_w10_0950_0975 at0.95625 under unchanged1e-8/1e-6 rules. Existing seq2/4-only
Slurm comparators cannot be replayed or monkeypatched. Half2 needs that real record
and reviewed target-specific direct integration. Parent/full-Stage1 energy and
StaticStage1=17/18 remain held; formalStage2=0/18 is unchanged.

### 2026-10-16 — midpoint source installed; node visibility held before submission

The new fixed direct comparator and controller passed focused source review, five
first synthetic scalar cases and one new adverse-message case. The original1e-8
spectral/boundary and1e-6 per-mode energy rules were retained;1physical core,1GiB AS,
300seconds and actual target-node/core/runtime admission were defined. This is not
a replay of the seq2/4-only Slurm builder or any old scientific task.

Preinstall node005 capture passed with runtime Python3.10.14/NumPy2.1.3,load0.08,
MemAvailable188039488KiB, idle SMT pair[0,96] and no competing own compute. The sole
login-route installer returned remote0 and two exclusive new members totaling19013B.
The following exact node005 postinstall request returned remote1/empty stdout:
`RuntimeError: new midpoint source installation state differs`. It failed before
runtime/resource/scalar reads. Login installation receipt and expected compute-node
directory visibility disagree; underlying path/filesystem cause is not yet observed.

All remote activity stopped immediately, with no reconnect, reinstall or replay.
No Scheduleurm submit occurred and no scalar comparison ran. The preparation and
installation identities are consumed/retired; do not overwrite, use a new destination
as recovery or rerun this controller. A later necessary new bounded source-visibility
diagnosis must precede any reviewed target-node delivery/fresh admission. Record:
`logs/stage1_seq17_midpoint_preparation_failure_disposition_20261016_r1.json`.
This is deployment-readiness failure, not numerical/transport/authentication failure.
Accepted t0264, half2/parent/energy holds and both scientific completion counts remain
unchanged. No further remote action occurred in this run.

### 2026-10-16 — visibility repaired; file-kind error corrected; fresh resource hold

A new bounded diagnosis confirmed that login and node005 see the same NFS source,
resolved paths and two installed file inodes/sizes. The earlier absence was
transient; the exact cache mechanism is unproven. The reviewed continuation now
waits at most15s within one request for those exact members. No original member
was reinstalled or overwritten. The first continuation stopped locally because
it excluded any peer scheduler task; that coarse exclusion was removed under the
human's measured-resource policy, leaving actual core/affinity/memory/load/locks
and the installed worker unchanged. Three new local eligibility cases passed.

The next fresh node005 request passed: exact original members, SMTpair[0,96],
Python3.10.14/NumPy2.1.3,load0.26,MemAvailable187975868KiB and selected-core busy0.
These are time-specific observations. A local sandbox permission refusal occurred
before Scheduleurm acquired its state lock or created a task. Source-order review
and the absent scientific signature established definite prequeue refusal; an
independently reviewed, authorized queue write then submitted only t3842,1CPU/
1024MiB,protected,max_auto_retry0. No controller/Session replay or source reinstall.

t3842 ended exit1 at the parent FILE binding before np.load or numerical comparison.
The new comparator had mistakenly used the frozen CSV's parent_json_sha256 as an
NPZ digest. This is a real implementation error, not eigensolver failure or a
negative spectral/modal result. Historical JSON8d7b... is unchanged. One necessary
new bounded server-side file-byte observation confirmed that JSON1023B and the
current diagnostic NPZ11886B/d88aa... are distinct; no array decoding or payload
return occurred. The new corrected worker binds each file separately and checks
the original JSON against the bound diagnostic summary. The current NPZ identity
is not mislabeled as a recovered historical pin. Original numerical comparison and
resource functions are unchanged. Three first file-kind cases and one Windows
POSIX-path case passed, with independent actual-delta review. Failed t3842 and its
original installed files/output remain preserved and retired.

The corrected r2 preparation ran once but its FIRST node005 admission returned
remote1/empty stdout: `midpoint target memory/load admission held`. It supplied no
current numeric load or memory values; the earlier0.26 capture cannot explain this
new hold. All remote action stopped: no corrected-source installation, actual
submit intent, Scheduleurm submit, np.load or comparison. The r2 preparation
consumer is consumed; its corrected scientific opportunity remains UNATTEMPTED.
No replay, alternate-node bypass or threshold change occurred. A later genuinely
fresh reviewed admission is needed before installing/submitting that corrected
source. Evidence: `logs/stage1_seq17_midpoint_file_kind_correction_review_20261016_r2.json`
and `logs/stage1_seq17_midpoint_bindingfix_dispatch_20261016_r2.preinstall_admission.json`.
Accepted t0264 is unaffected. Half2, parent/full energy and StaticStage1=17/18 remain
held; formalStage2=0/18 and manuscripts are unchanged.

### 2026-10-16 — parallel continuation: measured core placement installed, visibility pending

Human renewed parallel progression. A new exact node005 passive observation showed
MemAvailable169316692KiB/load30.91 and pair[0,96] busy0, but54 own compute processes
could execute on that pair. This is not disjoint capacity. Independent policy review
confirmed that a1CPU comparison should record aggregate load rather than require
the96-physical-core node's total load<=1. Controller and worker now retain actual
core utilization, all-thread own-affinity exclusion, core locks,2GiB minimum free
memory,1GiB AS/1CPU/300s and all original numerical rules. Old sources are untouched.

The new reviewed fixed candidate scope was001/002/003/004/006, stopping at the first
eligible complete observation. The first node001 request returned remote0 with
UID1004/GID1008, Python3.10.14/NumPy2.1.3, pair[48,144], busy0, no own compute and
MemAvailable172523248KiB/load96.62. Thus no other candidate was queried. The execution
node/pair were frozen; t0264's accepted provenance stays node005. Two exclusive new
members were installed via login,15067B worker+4872B binding=19939B, remote0.

The same selectedGPU2 Session's node001 post-install request returned remote1 with
empty stdout: both exact members were absent throughout the original15s wait.
This is unresolved compute-node visibility, not a global installation absence,
authentication failure or numerical failure; an exact NFS cache cause is unproven.
All remote action stopped immediately. There was no actual submit intent, CLI or
array comparison. Independent new-capture disposition passed. The source installation
and preparation are consumed; the capacity comparison scientific identity is still
UNATTEMPTED. Record: `logs/stage1_seq17_midpoint_capacity_dispatch_20261016_r3.postinstall_admission.json`.

A separately reviewed installed-only continuation is prepared for a LATER independent
run: `scripts/revision/continue_stage1_seq17_midpoint_capacity_installed_20261016.py`.
It keeps node001/pair[48,144], original r3 source/output/signature and15s limit; one
new exact request must confirm existing-file visibility and current same-core resources
before the sole protected/no-auto-retry submit. It does not reinstall or execute in
this failed-request run. Accepted results, half2/parent/energy holds,17/18 and0/18
remain unchanged. No new automation was created.

### 2026-10-16 — later installed-only scope submitted t4112 via Scheduleurm

After the human's new direction to use scheduler dispatch, the separately reviewed
installed-only continuation ran once. New pinnedGPU2 remote0 showed both original
r3 members visible, same runtime, fixed node001/pair[48,144], busy0/no own compute,
MemAvailable172523204KiB/load96.76. This does not establish future queue-time capacity.
No source was installed or overwritten and no earlier failed consumer was replayed.

The sole protected/max_auto_retry0 Scheduleurm submit created t4112,1CPU/1024MiB,
hard node001 and the ORIGINAL capacity-r3 scientific signature/output. Independent
actual-submit qualification passed. Scheduler observation is QUEUED, not running:
its latest placement reported node001 need1/free0 of96/reserve1. No force, rerouting,
duplicate submit or peer interference occurred. The worker will repeat actual-core
admission after dispatch. Record: `logs/stage1_seq17_midpoint_t4112_submit_qualification_20261016_r1.json`.
The actual opportunity is consumed once by t4112; scientific comparison/acceptance,
half2 and all parent/full-energy promotion remain pending. Counts remain17/18 and0/18.

### 2026-10-16 — same t4112 placed on node006; midpoint comparison accepted

Human requested using other ready nodes. The avoidable queue constraint was hard
node001 placement, whose scheduler load-derived budget was0; this was not proof
that every physical core was occupied. A second project admission error treated
full-domain thread affinity as a reservation of every eligible CPU. The narrow
correction distinguishes unbound eligibility from explicit pinned masks, including
mixed-thread cases, while retaining measured core utilization, explicit overlap
exclusion, core locks, scheduler budget, memory/AS limits and every numerical rule.
New focused cases and independent source reviews passed; no peer was modified.

One new preparation verified the original inputs and Python3.10.14/NumPy2.1.3 on
all six CPU nodes. No environment reinstall was needed. Two new small controls
were installed exclusively, leaving prior sources/binding/output identity intact.
Under Scheduleurm's state lock, the same still-unstarted t4112 was atomically changed
from hard node001 to the verified node001–node006 pool, preserving its scientific
signature,1CPU/1024MiB,max_auto_retry0 and attempt history; no cancel/resubmit occurred.
Scheduleurm placed it on node006 and recorded done/exit0. Actual pair[0,96],affinity[0],
1GiB AS and300s limit agree with the original runtime record. Unbound peers may share
CPUs; this is normal shared scheduling, not a claim of exclusive whole-node capacity.

Three original small JSON records,2482B total, were copied once and byte verified.
Main and independent focused acceptance agree:105 accepted lower modes match the
diagnostic parent's105 lower/357 upper modes, spectral difference2.3544166616318307e-11
<1e-8 and modal-energy difference4.1840899411837995e-8<1e-6. Around0.95625,
left_max0.956191224430094/right_min0.9562746058257933 give gap8.338139569930014e-5;
both boundary distances exceed1e-8. Disposition is SCIENTIFICALLY_ACCEPTED_MIDPOINT_ONLY,
not parent acceptance or full-energy promotion. The parent's adverse residual and
t0264's original node005 provenance remain unchanged. No local arrays/checkpoints,
new residual validator or accepted-child revalidation occurred.

Acceptance: `logs/stage1_seq17_half1_midpoint_scientific_acceptance_20261016_r1.json`;
independent: `logs/stage1_t4112_midpoint_independent_qualification_20261016_r1.json`.
t4112 and its observation/readback/acceptance are settled and retired. The next
scientific step is target-aware direct integration for[0.95625,0.9625], followed by
fresh measured Scheduleurm admission; the accepted comparison does not itself
dispatch half2. Parent/full-energy holds,StaticStage1=17/18,formalStage2=0/18 and
manuscripts remain unchanged. No automation was created.

### 2026-10-16 — new half2 t4123 dispatched; actual-core admission rejected

Human requested continued dispatch. New half2 target-aware control binds the accepted
t0264 child and real t4112 midpoint, interval[0.95625,0.9625] and prefix
all4_w10_09562500_09625000_recert_r2. The parent's357 upper diagnostic modes are not
a half2 expected count. Original numerical libraries/solver/outer validation remain
installed in place. New six-node prerequisite requests completed remote0: actual
Python3.10.14/NumPy2.1.3/PETSc3.14.0/SLEPc3.14.2 and original input/source stats passed,
MemAvailable141383024–172569196KiB, no own V10k, node locks available. An establishment
banner diagnostic preceded the selectedGPU1 successful prerequisite Session; it
does not identify a failed hop or prove a node outage.

Actual load78.56–146.52 would make the old whole-node18 limit reject every CPU node.
The explicitly reviewed new half2-only resource policy
`configs/sensing_direct_cpu_resource_policy_20261016_r3.json` replaces that independent
veto with unchanged Scheduleurm budgeting plus measured selected cores. Load is still
recorded;12complete SMT pairs/24logical,96GiB available memory,64GiB AS, original disk,
core-busy/locks/watchdog and all numerical rules remain. The five first new target
contracts and one new resource-delta case passed; settled cases were not repeated.
Independent integration/resource-delta reviews passed; old r2 and old attempts remain.

One new pinnedGPU2 preparation exclusively installed only30363B control+7860B binding,
38223B total. All selected-session requests returned0. Postinstall node001/002/003/005/006
were preparation-ready;node004 was excluded because a newly sampled selected CPU was
91% busy. Final exact target/account/current-and-earlier coordinate-name reconciliation
passed. The sole official CLI submission created t4123 with that five-node pool,
no hard node,12physical CPU/65536MiB/VRAM0,protected/max_auto_retry0 and no result sync.
Record: `logs/stage1_seq17_half2_dispatch_20261016_r1.receipt.json`.

The first queue capture was queued with cached outer-login timeout for all HPC nodes,
not proof of individual compute-node failure. A requested MCP dispatch's permission
review timed out; it is not counted as a confirmed executed dispatch. The existing
scheduler subsequently recorded t4123 on node006,PID424823,then failed/exit1. A later
new local scheduler diagnosis contains the worker selected-core admission exception:
load78.37,MemAvailable161219144KiB,selected mean_busy0.5/max_busy1.0. These exceed the
unchanged fresh core rules. This is evidence of resource admission rejection, not an
accepted result or demonstrated numerical solver failure. Original worker intent,
receipt,exit and solver logs have not yet been observed; do not certify their absence.

The sole requested45-line remote scheduler-log read returned empty tail and connection
timeout. All subsequent remote action stopped: no alternative Session/reconnect,
log replay,initial observation or resubmission. Preserve the initial unknown-terminal
capture and the later local-trace refinement:
`logs/stage1_t4123_terminal_and_log_access_hold_20261016_r1.json`,
`logs/stage1_t4123_new_local_failure_trace_20261016_r1.json` and independent disposition
`logs/stage1_t4123_dispatch_and_observation_independent_disposition_20261016_r1.json`.
The sole submit/preparation identity is consumed. The unused/unreviewed initial
observer is held and must not run for this terminal task. A later separately reviewed
small original failure-log observation must precede any recovery-class decision.
t0264/t4112 acceptance,parent/full-energy holds,StaticStage1=17/18,formalStage2=0/18,
Stage2 dependencies and manuscripts are unchanged; no automation was created.

### 2026-10-16 — t4123 pre-science failure resolved; new t4124 actually computing

Human explicitly requested dispatch of unfinished work. One new pinnedGPU2/node006
request returned0/empty stderr and retained the complete3791B original t4123 log,
with visible shared root/results and exact old run/claim/canonical/oldPID all absent.
Main and independent qualification establish PRE_SCIENCE_RESOURCE_REJECTION, not
numerical failure; the source creates science identity/solver only after this failed
check. Evidence: `logs/stage1_t4123_prescience_failure_observation_20261016_r1.qualification.json`
and `logs/stage1_t4123_prescience_failure_independent_qualification_20261016_r1.json`.
These are complete bounded original-log Result captures, not copied-byte-verified
files. No redundant copy/rehash or arrays were needed; t4123 and this observer retire.

The new freshcore worker completes unchanged original dependency verification under
64GiB AS BEFORE selecting cores, then retains selection/locks/fresh admission/binding/
solver in a short sequence. This removes the observed at-least7s verification delay,
without claiming it was the sole cause or adding retries/reselection loops. New
worker/snapshot/protocol/run/signature and original-failure-proof binding were reviewed;
all scientific functions and resource thresholds are unchanged. Only first new
proof/order and controller/initial-scope checks were run; settled suites were not.

One new pinnedGPU2 preparation installed only31112B worker+8652B binding=39764B,
exclusively; original numerical installation/environment stay in place. Fresh actual
runtime/input-stat/core/locks checks on all six CPU nodes passed, and fresh target plus
current/earlier coordinate-name accounting passed before/after installation. The sole
official Scheduleurm CLI created t4124 with all six nodes allowed,no hard pin,
12physical CPU/65536MiB/VRAM0,protected/max_auto_retry0 and no result synchronization.
New run: seq17_09562500_09625000_r2_freshcore_20261016T064331Z,half2[0.95625,0.9625].
Independent actual-submit qualification passed; original t4123 was not resubmitted.

Scheduleurm selected node004. The ONE new initial request completed Python0/remote0
viaGPU2 at06:47:49Z: correct node004/UID1004/GID1008/task/run/prefix/interval, one
heartbeat at06:44:28Z,exit absent and solver stderr empty.24logical[0–11,96–107] map
to12physical0–11; time177310→solver177311 share PGID/SID177247, correct affinity/argv
and13 matching inherited resource lock identities. The unchanged64GiB limit is
supported by receipt plus reviewed setrlimit/inheritance, not a claimed new limits
read. Original solver stdout shows actual SLEPc setup at06:45:23Z for40000x40000,
nnz67942238 and the intended interval. Main and independent initial-chain PASS:
`logs/stage1_t4124_freshcore_initial_qualification_20261016_r1.json` and
`logs/stage1_t4124_freshcore_initial_independent_qualification_20261016_r1.json`.

t4124 is actually computing, NOT completed or scientifically accepted. Initial
consumer/CPU/lock/lineage chain are now settled/retired; sole dispatch is consumed.
Only a later exact-task normal small observation may follow, excluding initial
chain and every retired task. All parent/full-energy/seq18 and Stage2 holds,
StaticStage1=17/18,formalStage2=0/18 and manuscripts remain unchanged. No automation.

### 2026-10-17 — t4124 terminal numerical failure, second half not accepted

Human asked whether the second half had finished. t4123 remains the retired
pre-science failure; actual continuation t4124/node004 is now scheduler FAILED/exit1
after41227s. The new reviewed ONE exact-node terminal request completed Python0/
remote0 viaGPU2,UID1004/GID1008,retaining complete bounded receipt/exit/solver stdout/
stderr/GNU time and latest-heartbeat metadata only. Initial chain and scientific
arrays were not inspected or revalidated. These generated retained Result captures
are not relabelled copied-byte-verified originals; no redundant copy is needed.

Original worker exit is solver_failed/solver_returncode1,cleanup_error null,finished
2026-10-16T18:10:12Z (2026-10-17 02:10:12 Asia/Shanghai). GNU time is11:25:42.
Complete solver stdout reports114 pairs,tol1e-9,eps reason1/7iterations but status
quality_gate_failed: maximum relative residual3.4260541076948427e-7 exceeds the
unchanged1e-7 requirement. Full stderr has the matching RuntimeError. Setup took
31826.847008609213s and solve9239.874713287689s. Positive convergence and the small
median residual do not override the failed maximum-residual requirement. This is
numerical scientific failure, not transport/authentication or startup resource failure.
Inherited exit.state RUNNING is initial receipt metadata, not terminal state.

Main and independent focused failure classification PASS. Records:
`logs/stage1_t4124_numerical_failure_disposition_20261017_r1.json` and
`logs/stage1_t4124_numerical_failure_independent_qualification_20261017_r1.json`.
The114 failed pairs and claimed modal energy are not accepted or merged. t4124 and
its terminal observer retire; sole actual submission remains consumed forever.
No additional remote request,source audit,new validator,account admission,submission,
tolerance change or recovery occurred. Any new actual failed-child recovery requires
direct human direction and target-specific review; this status request grants none.
Accepted t0264/t4112,parent/full-energy/seq18 and Stage2 holds,StaticStage1=17/18,
formalStage2=0/18 and manuscripts remain unchanged; no automation was created.

### 2026-10-17 — failed-half scalar diagnostic preparation, no new solve

Following the human's threshold-origin discussion and next-step request, prepared
`docs/stage1_t4124_residual_diagnostic_work_order_20261017_r1.md` and a pure scalar
diagnostic function. Its purpose is to locate offending modes and possible endpoint
ambiguity before deciding whether a targeted reference solve is worthwhile. This is
not threshold relaxation, scientific acceptance, or another bisection. Failed-mode
energy share is not a projection-error bound; saved scalars cannot establish vector
orthogonality or projector stability. No remote request, array read, installation or
submission occurred. Accepted children remain retired; all actual dependency holds,
StaticStage1=17/18,formalStage2=0/18 and manuscripts remain unchanged.

### 2026-10-17 — new t6241 failed-scalar diagnosis executed, no eigensolve

The new helper/worker and one-shot entry received focused independent review; only
12 new synthetic scalar cases were run. Two files (10,312B) were installed once via
pinnedGPU2/remote0. Sole Scheduleurm t6241 used1CPU/1024MiB/all six CPU nodes/
max_auto_retry0/no result sync and ran onnode004 under original3.10.14/NumPy2.1.3.
Only the fixed t4124 staging metadata and three scalar arrays were read on-node.

The6,810B returned result log reports13/114 residuals>1e-7,zero endpoint-neighbourhood
crossings and zero adjacent residual-neighbourhood overlaps. Offending-mode energy
fraction0.0008172623997495599 is descriptive, NOT an energy-error bound. It supplies
no orthogonality, projector, completeness or child-acceptance evidence. Summary:
`logs/stage1_t6241_scalar_diagnostic_summary_20261017_r1.json`; raw small MCP capture
retained separately, not relabelled copied-byte-verified original files.

One new exact original Scheduleurm exit-file read viaGPU2 returnedremote0/empty
stderr and originalexit0 with matching launch token. The local queue's then-last
running/exitnull was not promoted to terminal or manually changed; cross-host clocks
were not subtracted for duration. This confirms diagnostic execution, not science.
No original solver/accepted child/NPZ download/threshold change/merge/recovery occurred.
Do not replay the new analysis or its exit read. Next numerical work is targeted
reference-solve design, not automatic finer bisection. All scientific holds and
StaticStage1=17/18,formalStage2=0/18 and manuscripts remain unchanged; no automation.

### 2026-10-17 — reference preparation and t6373 small fixture failed before TAMU

Prepared a separate reference solver/worker/helper/control and the interval-reference
work order. Independent numerical/control review and20new numerical+6control cases
passed; settled suites were not repeated. Original tol1e-9/residual1e-7/boundary1e-8
remain unchanged. Reference scalars would stay remote in a new diagnostic-only NPZ;
no vectors/canonical publication or old accepted results are involved.

ONE pinnedGPU2 preparation installed four new assets52,194B, all six CPU-node fresh
preparations passed, and sole Scheduleurm t6373 submitted1CPU/1024MiB/zeroauto/no sync.
The small synthetic fixture onnode004 failed: originalexit15/tokenmatch; complete
1,620B log shows signal11 during EPSDestroy/Reset before the first setup event.
No TAMU inputs or expensive solve were started. A new read-only class-capability
request succeeded and confirmed exact frozen runtime, but
EPS.getKrylovSchurInertias is absent. This is a new r1 interface-assumption failure,
not another scientific residual failure or proof the accepted environment is broken.

A subsequent targeted supported-API source/docstring request failed return1 with
CXXABI_1.3.8 ImportError before source reading. Its import order differed from the
successful NumPy-first probe; causality remains unverified. All subsequent remote
action in this run stopped: no reconnect/replay/reinstall/node switch or long submit.
Retain/retire r1 installation and t6373; reference actual remains UNATTEMPTED_HELD.
Next is a genuinely new supported-count semantics read and distinct corrected source/
small-fixture identity, not fabricated endpoint counts. Evidence is in
`logs/stage1_reference_current_access_disposition_20261017_r1.json` and original
small captures. All parent/energy/seq18 holds,17/18,0/18 and manuscripts unchanged.

### 2026-10-17 — supported-count interface lifecycle resolved in a new tiny fixture

Retained source inspection established that the supported SubcommInfo count comes
from sr.numEigs (endpoint-inertia difference under the recorded semantics), not two
observed absolute inertias. New t7135 failed before solve because that binding also
requests a BV vector unavailable at that time. Its original exit1/token and small
failure log agree; no TAMU data was read. Preserve/retire t7135, not a science failure.

Distinct t7156 uses the supported getter after solve/before eigenpair extraction and
destroys its returned vector. Sole1CPU/1GiB Scheduleurm submission under the unchanged
numerical runtime returned12 analytically expected modes, eigenvalue difference
5.55e-17 and independently recomputed relative residual1.57e-15. The small log is
retained at `logs/stage1_t7156_postsolve_fixture_small_log_20261017_r1.json`; this is
software-interface evidence only. Its count and nconv are NOT independent witnesses.
No long reference, bisection, TAMU array download, child acceptance or energy merge
was performed. Original1e-9/1e-7/1e-8 requirements,17/18 and0/18 remain unchanged.

Parallel Stage1B preparation progressed independently: EEA t7160 training boundary
accepted from five new byte-verified JSONs; EPA four fitting-view graph tasks
t7161–t7164 submitted; WebTRIS fixed existing raw-source transfer completed. See
the parallel workplan section9 for current dependencies and resource waiting.

### 2026-10-17 — new noncanonical interval reference submitted once

The supported after-solve getter from accepted software fixture t7156 is now used
in a distinct reference scope, not a replay of t4124 or either failed fixture.
Independent source/math review passed for the new diagnostic, solver, worker and
controller. Original tol1e-9, residual1e-7, boundary1e-8 and modal1e-6 rules remain.
The count and nconv share sr.numEigs; endpoint absolute inertias and nonsingularity
were not observed. The polar-basis energy bound is a conditional mathematical
formula, not proof of its spectral assumptions or outward-rounded certification.

Four new assets56,601B were exclusively installed. Fresh new-target/dependency/
resource preparation returned ready nodes001/003 and resource-held other nodes.
The sole Scheduleurm submission is t7280, run
`t4124_reference_postsolve_20261017_20261017T064059Z`, prefix
`t4124_reference_postsolve_20261017_r2`, interval[0.95625,0.9625],12CPU/64GiB,
zero automatic retry and no result-directory sync. Latest local queue is QUEUED:
both allowed nodes have load-derived scheduler CPU budget0, not missing software.
Preparation is time-specific and does not reserve cores or bypass that budget.

The new initial observer is prepared and independently reviewed, but remains
unconsumed while queued. No reference runtime or numerical result is accepted.
Its eventual purpose is true residual/Gram/QR-Ritz/subspace-impact diagnosis;
it cannot publish canonical science or automatically release bisection. Accepted
first half/midpoint, failed second half, all parent/energy/seq18 holds and17/18,
0/18 remain unchanged. Evidence: `logs/stage1_t4124_postsolve_reference_source_independent_review_20261017_r2.json`
and `logs/stage1_t4124_reference_postsolve_preparation_20261017_r2.receipt.json`.

### 2026-10-17 — t7280 terminal startup rejection, not a residual result

New status reconciliation supersedes the preceding queued snapshot: t7280 is
failed/exit1 on node006. A successful purpose-built Scheduleurm small task-log
read shows fresh.observe_cpu_placement/select_idle_pairs rejected fewer than12
live idle complete SMT pairs after dependency checks, before solver execution.
No numerical reference or child/parent result is accepted and no retry occurred.

Current queue adds node006 to the original001/003 pool and changes cwd/command to
the node007 project root. The change source is not established; original receipts
are preserved, not silently rewritten. The prepared original initial observer
was never invoked and is inapplicable to this terminal changed configuration.
Evidence: `logs/stage1_t7280_new_terminal_resource_rejection_20261017_r1.json`.
Accepted independent EPA/EEA/WebTRIS work is unaffected; all original numerical,
failed-half, parent/energy/seq18 holds and stage counters remain unchanged.

### 2026-10-17 — existing retry t7322 is actually running; no duplicate submitted

New queue lineage identifies t7322(parent7280,retry1) on node003 with the same
whole failed-half[0.95625,0.9625] reference command/run. One newly scoped read-only
capture at08:52:38Z confirmed original receipt/solver/latest heartbeat identity,
19heartbeats/latest08:50:28Z,exit absent and stderr0B. Complete72B solver stdout
reports reference_slepc_setup_start. This is actual setup/runtime progress,not a
completed solve or numerical acceptance; no initial live process/lock chain was
revalidated. Existing retry fulfills the current re-dispatch direction,so this
turn submitted no third reference and did not modify the running task.

Correction to the preceding audit: original prepared command/worker/manifest
already used the node007 project root; it was not proven to be a later root
change. The observed7280 pool expansion to006 is real. Current7322 is node003-pinned
and does not explicitly retain the original protection=true field; preserve these
differences without claiming an unchanged execution contract or altering the task.

Further failed-half bisection at0.959375 remains possible but unexecuted: no actual
tasks/receipts found for[0.95625,0.959375] or[0.959375,0.9625]. Await the current
reference diagnosis,then choose a concrete midpoint-first failed-child recovery;
do not run a redundant overlapping solve or guarantee bisection accuracy.
Evidence: `logs/stage1_t7322_current_reference_disposition_20261017_r1.json`.

### 2026-10-18 — t7322 completed its diagnosis but failed true residual precision

New terminal capture retained complete original scheduler exit/token,worker exit,
6748B diagnostic JSON,empty stderr and1440B GNU time; one pinnedGPU2/node003 request,
remote0. Worker finished04:10:26+08 after12:50:10 solver wall time,exit1 with
reference_residual_failed. Main and independent focused disposition agree; this
is a completed numerical diagnosis,not a transport/startup failure or acceptance.

All114 pairs and full rank were diagnosed. Raw true residual max3.426054107694825e-7
with13 failures is reproduced. QR/Ritz improves Gram defect8.575939524553496e-8
to4.161010063607976e-15 but leaves13 failures/max3.426053716507003e-7,above unchanged1e-7.
Same-span energy fraction changes only3.003951254409998e-13; that is not a true
subspace-error bound. Conditional beta0.009485425 and energy-fraction interval
[0,0.0167108821] depend on the same-source count and unverified endpoint assumptions;
they do not supersede the failed residual rule or certify full-spectrum energy.

Do not repeat the same reference. Next recommended recovery is midpoint0.959375,
failed-child-only[0.95625,0.959375] then[0.959375,0.9625],with actual midpoint/lower
acceptance before dependent upper-child release. No bisection was submitted in
this status turn and improvement is not guaranteed. All original tolerances,
accepted first half/midpoint,failed-half/parent/energy/seq18 holds and stage counts
remain. t7322 and this complete terminal scope are retired; preserve all outputs.
Evidence: `logs/stage1_t7322_terminal_reference_disposition_20261018_r1.json` and
`logs/stage1_t7322_reference_numerical_diagnostic_independent_qualification_20261018_r1.json`.

### 2026-10-18 — explicitly authorized new cut accepted; lower leaf submitted

Human direction now authorizes one failed-leaf bisection at0.959375. New midpoint
t8400/node001 finished exit0. Three small originals2969B were first-copy verified;
main and independent focused review accept conditional boundary readiness only.
The55/59 split uses the same-source114 conditional count,not independent completeness.
Nearest residual enclosure is2.7822954061760962e-5 from the cut; no crossing/touch.
Old failed modes,accepted prior half and prior midpoint remain untouched.

New lower[0.95625,0.959375] was submitted ONCE as t8405/run
`t4124_cut09593750_lower_20261018_20261018T011620Z`,prefix
`all4_w10_09562500_09593750_recert_r3`. Fresh measured preparation permits001/003;
worker must reobserve12physical/24SMT,96GiB available and inherited locks before
science,retaining64GiBAS/tol1e-9/residual1e-7/boundary1e-8/modal1e-6.
Submission is not runtime or child acceptance. Upper[0.959375,0.9625] is NOT
submitted;actual accepted lower and real spectral/modal shared-boundary comparison
must precede it. No deeper automatic split,parent/full-energy promotion or Stage2.
Evidence: `logs/stage1_t4124_cut09593750_midpoint_acceptance_20261018_r1.json`,
independent qualification,and `logs/stage1_t4124_bisect_20261018_r1.lower.receipt.json`.

First lower runtime capture subsequently completed Python0/remote0 viaGPU2/node001.
Worker start09:19:17+08/first heartbeat09:19:18,24logical/12physical CPUs,13matching
inherited locks on both wrapper and solver,lineage and64GiBAS agree. Live available
memory159616280KiB;exit absent and solver stderr empty. Independent qualification
PASS_INITIAL_RUNTIME_CHAIN_ONLY. This is a retained generated Result,not a copied
original or accepted numerical leaf. Initial chain/consumer now settled and retired;
do not replay it. Evidence: `logs/stage1_t8405_lower_initial_observation_20261018_r1.disposition.json`
and `logs/stage1_t8405_lower_initial_independent_qualification_20261018_r1.json`.

One new normal-only t8405 request subsequently completed viaGPU2,Python0/remote0.
At01:39:57Z it retained five heartbeat records/latest01:39:21Z;original scheduler
exit and worker exit were absent,solver stderr empty,complete stdout289B. Exact
task/run/node001/interval agree. Main and independent qualification PASS_NORMAL_ONLY;
this is time-specific runtime evidence,not numerical acceptance or future capacity.
No initial chain was reread. This normal caller/record is now consumed and retired.
Evidence: `logs/stage1_t8405_lower_normal_observation_20261018_r1.disposition.json`
and `logs/stage1_t8405_lower_normal_independent_qualification_20261018_r1.json`.

### 2026-10-18 lower t8405 terminal child acceptance

The original lower child completed onnode001 at12:22:20Z,solver GNU wall11:03:01.
Seven necessary original small files,total21,267B,were first copied exclusively
and byte verified;original launch exit0,worker/solver0,complete publication,
identical claim,GNU time and complete stdout/empty stderr agree. Main and
independent focused review accept ONLY[0.95625,0.959375]:55pairs,max relative
residual3.72687921582454e-9 below unchanged1e-7,tol1e-9. Actual endpoint gaps
2.4605831269397527e-5 and4.2053762865257305e-5 exceed1e-8. Original outer
compute-node all-record validation agrees;optional inner validationFalse does not
negate it. No arrays,new validator,initial chain or settled copy were reread.

This accepted child,its terminal readback and acceptance scopes are retired.
Upper[0.959375,0.9625] remains NOT_SUBMITTED,pending real shared-boundary
spectral/modal agreement. No parent/full-energy,Stage1A count or Stage2 promotion.
This status run submitted no computation. Evidence:
`logs/stage1_t8405_lower_scientific_child_acceptance_20261018_r1.json` and
`logs/stage1_t8405_lower_child_independent_qualification_20261018_r1.json`.

### 2026-10-18 new shared-boundary preparation failed before science

The new scalar comparator was not submitted. Its local Windows controller sent
backslash-serialized Linux paths: the login installation returned0, but the
node001 visibility request returned1. The intended absolute source installation
is therefore unconfirmed; preserve the actual installation and adverse capture.
This is a controller path error, not lower-child numerical failure or a new
server authentication/permission-policy event. All later remote/CLI actions in
this run stopped; the earlier independent PeMS task t9762 is preserved.

The POSIX serialization repair and one new regression case passed locally and
received independent delta review. The consumed original preparation must not
be replayed. A distinct exact-path read-only reconciliation precedes any new
corrected continuation. Upper[0.959375,0.9625] remains NOT_SUBMITTED; accepted
t8405 and all numerical requirements remain unchanged. The upper preparation's
lower reference now points at the actual t8405 acceptance, not a duplicate alias.
Evidence: `logs/stage1_t4124_shared_boundary_pre_science_path_failure_20261018_r1.json`
and `logs/stage1_t4124_shared_boundary_posix_delta_independent_review_20261018_r1.json`.

### 2026-10-19 actual shared-boundary acceptance and upper submission

The corrected scalar comparison t10388 completed and its original small records
were independently accepted at
`logs/stage1_t4124_bisect_shared_boundary_acceptance_20261018_r1.json`.
This accepts the real shared-boundary predecessor only, not the failed reference
or the parent. After explicit human authority, the unrelated shared launch-ACK
retry defect was repaired and the controller safely reloaded without restarting
running experiments. The original unattempted upper preparation then passed
fresh six-node checks and independent review; node005 was held for selected-core
activity and excluded. The sole original upper submission is t10575, interval
[0.959375,0.9625], prefix all4_w10_09593750_09625000_recert_r3, run_id
t4124_cut09593750_upper_20261018_20261019T082056Z. Scheduleurm subsequently
reported running on node006. Preserve 12 physical cores/64GiB virtual protection,
tol1e-9, residual1e-7 and the original boundary/modal comparisons. Submission
and runtime are not numerical acceptance; no parent or energy promotion occurs.
Evidence: `logs/stage1_t4124_bisect_20261018_r1.upper.receipt.json` and
`logs/stage1_t4124_upper_actual_preparation_independent_qualification_20261019_r1.json`.

### 2026-10-20 upper t10575 accepted as a child only

The new terminal observation was done/exit0. One pinned GPU2 request returned0
with empty stderr and first-copied seven original small files,20128B. Worker and
solver exits0, canonical publication, identical claim, GNU-time exit0 and the
original compute-node all-record validation agree. The upper child contains59
eigenpairs, maximum relative residual2.4120860841059333e-8 below the unchanged
1e-7 limit; both actual endpoint gaps exceed1e-8. Solver wall time11:49:19;
worker completed2026-10-20 04:13:46+08. Main and independent child acceptance
passed. No array, new validator, old accepted-child readback or new experiment
was run. Preserve optional inner-validation False and initial metadata state;
neither contradicts the completed outer publication. This settles t10575 and
its successful readback permanently, but does not accept a sibling/parent
reconciliation, full Stage1 completeness or energy promotion. Evidence:
`logs/stage1_t10575_upper_scientific_child_acceptance_20261020_r1.json` and
`logs/stage1_t10575_upper_child_independent_qualification_20261020_r1.json`.

### 2026-10-20 two fixed historical parent reconciliations accepted

Scheduleurm tasks t11429/node002 and t11430/node003 completed the new seq2/4
scalar comparisons using the unchanged pure mathematics and settled lower
comparisons. Both original scheduler exits/tokens were0; first-copy originals
total2944B. Counts361/358, upper spectral differences0, per-mode energy
differences1.0613732115416497e-13/5.551115123125783e-16 and real shared-boundary
gaps1.2013213957606794e-5/2.092613583926095e-5 satisfy the original rules.
Main and independent acceptance pass for these two historical parents only.
No new eigenproblem, lower NPZ read, residual validator or input rehash occurred.
These comparisons/readbacks are retired. Seq6 and the nested seq17 tree remain
target-aware successors; all remaining interval and global merge dependencies
remain. Static17/18 and provisional energy exclusion are unchanged. Evidence:
`logs/stage1_v10k_parent_reconciliation_scientific_acceptance_20261020_r1.json`.

### 2026-10-20 seq6 accepted-child union reconciled; seq17/19 not promoted

The sole new scalar task t12087/node006 has original exit0 with the matching
launch token. Its1473B complete.json was first-copied in the six-original
collection, and main/independent focused acceptance passed:245+207=452modes,
parent diagnostic count452, real0.775boundary gap1.0703277949297707e-4,
spectral difference3.852473895449293e-14 and per-mode modal difference
3.580957752546965e-10 satisfy the unchanged1e-8/1e-6 rules. The settled
lower comparison was reused; no eigenproblem, residual validator or source
rehash was repeated. This is the third historical-parent reconciliation, not
acceptance of adverse historical science or the full Stage1 spectrum/energy.
Task/readback/scoped acceptance are retired. Evidence:
`logs/sensing_seq6_and_five_guidance_main_acceptance_20261020_r3.json` and
`logs/sensing_seq6_and_five_guidance_independent_qualification_20261020_r3.json`.

The new seq17 replacement-tree comparison passed source/dependency preparation
on six nodes; its sole CLI registration request is pending the occupied shared
state lock, with no confirmed task ID. Preserve that attempt without replay.
The independent seq19 worker/config were installed once, but no formal prepared
record or actual submission exists: fresh account reconciliation retained an
unknown original task exit and stopped. Noncandidate node007 UNKNOWN records
are not promoted to terminal evidence or resource release. Neither hold is a
new eigensolver failure. Keep static17/18, original numerical rules and the
provisional energy exclusion. Full current state:
`logs/sensing_stage1ab_actual_parallel_wave_20261020_r3.json`.

The delayed seq17 CLI acknowledgement was subsequently reconciled locally to
the sole actual task t12241 with the original exact command/resources. Its
previously absent receipt was created once without resubmission; the original
timeout/HOLD capture remains. This establishes submission only. The33 L5
successors also now have complete sole-submission receipts, not numerical
acceptance. See`logs/sensing_stage1ab_actual_parallel_wave_20261020_r3_followup.json`.

### 2026-10-20 seq17 replacement subtree and actual0.9625 boundary accepted

The old t12241 failed before comparison because its binding required a matrix
digest absent from the actual diagnostic summary. Linked task t13261 binds the
observed source/cache/shape/nnz/settings/runtime without inventing that field.
Original exit/token0 and the first6761B original support main/independent
acceptance of105+55+59=219 modes and the actual219/243 historical split at0.9625.
The two new spectral/modal comparisons satisfy1e-8/1e-6; the actual gap is
8.041170914419027e-5. Existing lower comparisons were reused, not recomputed.
The failed reference is diagnostic only; the historical462-mode parent still
has residual1.2468685920143873e-7 and is not accepted. This comparison/readback
scope is retired. Seq18 requires its own reviewed target-aware integration and
fresh original admission; no eigensolve or automatic submission occurred here.
Static17/18 and provisional-energy exclusion remain. Evidence:
`logs/stage1_v10k_seq17_replacement_tree_scientific_acceptance_20261020_r4.json`.

### 2026-10-20 seq18 sole target-aware Scheduleurm submission

After main and independent review of the new fixed entry, six-node actual
account/process evidence, original dependency visibility and measured core,
memory, locks and legacy-target admission passed. Two new source members were
installed exclusively, including the real run manifest. The only submission is
t13492, run_id seq18_09625000_09750000_r2_scheduleurm_20261020T145819Z,
interval[0.9625,0.975]. Allowed nodes were node004/005/006; retained UNKNOWN
node001 was excluded, not declared terminal. The scheduler subsequently
recorded RUNNING on node004. The original12 physical/24 logical cores,
64GiB virtual protection, tolerance1e-9, residual1e-7 and all boundary/modal
rules remain unchanged. This is submission/runtime state, not numerical child,
parent or full-spectrum acceptance. Static17/18 and provisional-energy
exclusion remain. No accepted leaf or failed reference was recomputed.
Evidence: logs/stage1_v10k_seq18_scheduleurm_20261020_r6.dispatch.receipt.json
and logs/stage1_v10k_seq18_sole_entry_main_review_20261020_r6.json.

The sole new initial request subsequently retained a matching receipt, two
heartbeats, SLEPc setup at15:00:23Z and empty solver stderr, with scheduler and
worker exits absent. It returned2 because the observer incorrectly equated
the GNU-timeout child pgid640681 with the launch/session identifier640673.
This is an observation-condition error, not a solver or transport/authentication
failure. The request is consumed; no replay/reconnection, process change or
resubmission followed. CPU-time advance and live inherited-fd checks were not
reached, so the initial chain is not marked passed. Preserve the retained
Result at logs/stage1_t13492_seq18_initial_observation_20261020_r6.result.json;
future normal small observations or a genuinely terminal capture remain
separate. No numerical acceptance or counter change follows.

## 2026-10-21 seq18 terminal failure, first lower child and independent seq19

The retained original terminal capture of t13492 reports243 eigenpairs and
maximum relative residual1.2468685920143873e-7, above the unchanged1e-7 limit.
That failed parent is not accepted. The human-confirmed midpoint0.96875 lower
child [0.9625,0.96875] was prepared under a new exclusive identity. A measured
installed-source continuation removed only the erroneous foreign-user Slurm
whole-node veto; own-account, core, memory and lock checks remained in force.
The sole submission t18098/node002 exited1 before worker receipt/heartbeat or
solver creation: CPU44 measured1.0 during final admission, exceeding the
original0.90 busy limit. This is pre-science resource rejection, not another
residual failure. The task identity is consumed; do not replay it or subdivide
an unsolved interval. A newly reviewed linked opportunity must retain all gates
and avoid the observed placement-to-admission gap across dependency checking.

Independent original seq19 was submitted once as t18093/node006 using the
already-installed worker/manifest. A new normal request retained its matching
receipt, four heartbeats/latest10:21:15Z, SLEPc setup and empty solver stderr;
both exits were absent. This is runtime progress only. The joint observation
also retained t18098's matching original exit/token and bounded cause; neither
old initial process chain nor accepted numerical result was reread.
Evidence: logs/sensing_stage1ab_parallel_continuation_20261021_r1.json and
logs/stage1_seq18_lower1_t18098_prescience_resource_failure_qualification_20261021_r1.json.
StaticStage1A17/18, full-parent/full-spectrum holds and provisional-energy
exclusion remain unchanged.

## 2026-10-22 read-only round status and seq19 child acceptance

The human requested status, not dispatch or repair. All ten original round
tasks are now terminal: five scheduler exit0, five exit1. The previously
running seq19 t18093/node006 is newly complete. Its seven original small files
(19979B) were first copied exclusively and byte-compared through one selected
node request; no NPZ/arrays or accepted prior result was reread. Worker and
solver exit0, GNU time exit0, identical publication/claim, canonical metadata,
full solver stdout and empty stderr agree. Original compute-node all-record
validation preceded publication. Main and independent focused review accept
191 pairs in[1.0,1.00625], tol1e-9, maximum relative residual
6.91403914519394e-8 below1e-7; endpoint gaps1.4067544717999425e-6 and
8.027357474960084e-6 exceed1e-8. Optional inner validationFalse and inherited
initial stateRUNNING do not negate outer validation and terminal completion.

This is SCIENTIFICALLY_ACCEPTED_CHILD_ONLY. The task, its successful terminal
readback and acceptance scope are retired; never replay them. Parent/full
spectrum/energy and seq20 execution are not promoted or released. Static17/18
and provisional-energy exclusion remain. Seq18 t18098 is still a pre-science
resource rejection, not a solved or newly residual-failed child. The other
four exit0 tasks are source metadata/diagnostics only; the remaining five
exit1 scopes have not been corrected or rerun. Evidence:
logs/stage1_v10k_seq19_scientific_child_acceptance_20261022_r1.json and
logs/sensing_stage1ab_round_status_20261022_r1.json.

## 2026-10-22 authorized successor preparation, no new V10k submission

The new verifiedfirst seq18 lower-child worker/config/controller passed main
and independent narrow review. It moves unchanged mandatory dependency
verification before fresh CPU selection, retaining all numerical/resource/lock
rules and requiring original t18098 exit1/token plus absent old scientific run.
No source installation, fresh admission, run_id or submission occurred. The
upper child stays held. Seq20 separately needs actual historical-parent subset
comparison and right-side boundary evidence; accepted seq19 is not reread.
A TAMU software metadata command returned1 before any cache/numerical work,
ending subsequent remote/CLI actions this turn. All old identities and evidence
remain intact. Current entry: workplan section28 and
logs/sensing_stage1ab_four_route_preparation_and_access_20261022_r2.json.
Static17/18 and full-spectrum/provisional-energy exclusions remain.

### 2026-10-22 new verified-first seq18 lower actually running

The separately reviewed new lower opportunity was prepared and submitted once
as t18549/node002, interval[0.9625,0.96875], run
seq18_lower1_verifiedfirst_09625000_09687500_r2_scheduleurm_20261022T022519Z.
Original numerical/resource settings remain. The first02:40:45Z capture had3
heartbeats, latest02:38:31Z, solver startup and empty bounded stderr; original
exits were absent. Main/independent qualification accepts only that runtime
snapshot. Its initial chain/observer are retired. A later normal-only scope is
reviewed but unexecuted because a separate EPA CLI refusal stopped subsequent
remote/CLI actions this turn. No child, upper, parent or full-spectrum acceptance
is inferred. Workplan30 and logs/sensing_stage1ab_actual_parallel_continuation_20261022_r4.json
hold the new actual state; old failures/identities and static17/18 remain intact.

### 2026-10-23 seq18 lower accepted; new midpoint prerequisite submitted

t18549/node002 lower[0.9625,0.96875] is now main/independently accepted CHILD_ONLY:
seven original small files34449B first copied;119 pairs, max residual7.561279756505327e-8,
unchanged1e-7 residual and1e-8 boundary rules. All observation/copy/acceptance scopes retire.
[Main acceptance](D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/logs/stage1_v10k_seq18_lower1_t18549_scientific_child_acceptance_20261023_r1.json) and its linked independent acceptance preserve the original adverse evidence.
New t19682 is the sole119-mode/historical-parent scalar and actual0.96875-neighbor
prerequisite,1CPU/1GiB/300s, pool002/003/006; [receipt](D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/logs/stage1_v10k_seq18_midpoint_scalar_20261023_r1.dispatch.submission_receipt.json) is submission only.
Its [small-original consumer](D:/FFFFFFFFFFFFFFF/NaturePaper_SensorCompress/sensing-compressibility/logs/stage1_v10k_seq18_midpoint_t19682_readback_preparation_20261023_r1.json) passed its first3 RAM/AST cases but has not executed.
Actual scalar agreement and independent acceptance precede any upper preparation;
exit0/comparisonFalse remains adverse/HOLD, and right count124 is not assumed.
No parent/full-spectrum/energy promotion; static17/18 and old consumed identities remain.

### 2026-10-25 midpoint t19682 original result accepted, not an upper solve

The original task completed exit0/token-matched on node003. Its4217B scalar original
was first returned once; main and independent limited acceptance pass:119 modes,
spectral difference2.368242268957488e-10<=1e-8 and modal difference3.043289604764965e-7<=1e-6.
The actual0.96875 right neighbor is0.9687598662728427, gap9.866272842717905e-6>1e-8;
no near-boundary modes. Historical219+119+124=462 remains diagnostic, not an upper
expected count or independent completeness witness. This scalar task/readback retires.
New upper preparation/admission/solve, parent and full-spectrum reconciliation remain;
no failed parent or energy promoted. Workplan32 and logs/sensing_stage1ab_round_status_20261025_r1.json
record the status-only check; no new task or science was dispatched.

### 2026-10-25 new seq18 upper uniquely started through Scheduleurm

New t19717/node003 solves [0.96875,0.975] after the accepted lower and actual
midpoint prerequisites. The first07:52:31Z capture has3 heartbeats, no worker or
token-owned scheduler exit, empty solver stderr and matching original saved
24logical/12physical CPU,64GiB,13-lock/affinity/parent-chain metadata. This is saved
runtime evidence only, not a new live-chain audit or child acceptance. The actual
prepare/submit and first-runtime identities are consumed; no old leaf/test/copy
was repeated. Five other parent JSON/NPZ pairs have their first exact kind/size
metadata only; compute comparisons and real cuts still precede right-child work.
See workplan34 and logs/sensing_stage1ab_actual_parallel_continuation_20261025_r3.json.
No parent/full-spectrum/energy promotion; static17/18 remains unchanged.

The five new comparisons t19720–24 subsequently completed original exit0 and
token-matched; first small originals total20836B. Main and independent dispositions
accept scalar prerequisites for14/16/20 only. Seq10/12 have matching counts,
spectra and cut geometry but modal differences1.4509664816308998e-6 and
1.1865298037427863e-6 exceed the unchanged1e-6 rule; their right routes remain held.
Accepted left children are not revoked and the adverse old parents are not
promoted. All five comparison/readback identities retire. New right workorders
bind the three actual accepted scalar results, but no right solver was submitted;
target-aware entries and fresh per-target resources still precede execution.
See logs/stage1_v10k_five_parent_scalar_main_disposition_20261025_r1.json and its
independent_disposition peer. No arrays or old validation/copy were repeated.

## 2026-10-26: new diagnostics submitted; lower2 measured-core hold

The preceding complete small terminal capture establishes t19717 as a numerical
quality-gate failure:124 candidates, maximum relative residual3.486538022683295e-7
against the unchanged1e-7 requirement, solver/worker exit1. This turn records that
disposition without contacting the retired task or recovering failed arrays.
Only its failed[.96875,.975] child is newly split at.971875, lower first; the
accepted119-mode lower and actual.96875 boundary remain unchanged. No upper2
release precedes new lower acceptance and actual midpoint evidence.

New signed-location scalar diagnostics10/12 were uniquely submitted through
Scheduleurm as t21101/t21102,1CPU/1GiB/300s each. A prior local state/.lock
permission refusal occurred before task construction or queue write; preserved
trace/source and exact current/archive reconciliation support the reviewed
same-signature linked submission under approved original-state write permission.
Both actual linked CLI exits were0. Last exact local cache03:27:45Z was queued
for both, with node/exit/token unobserved; no originals or scientific acceptance.
Original adverse comparisons and accepted-left residual dispositions stand.

The four new target-aware routes and actual predecessor bindings passed main and
independent source review and FIRST new-delta contracts. Sole seq18_lower2 prepare
completed all15 selected requests remote0/empty stderr, full account/family
reconciliation and the new two-member source installation. On002/003/006 the
original live placement found fewer than12 idle complete SMT pairs; retained
UNKNOWN001/004/005 remain excluded. No numeric idle-pair count was returned.
No prepared/submission intent or new spectrum task exists. Python2 here records
a conclusive resource hold, not transport or scientific failure. No later remote
or CLI followed; original prepare is consumed. Reuse this installation only via
a newly reviewed narrow admission continuation. Right14/16/20 actual preparation
and submission remain unattempted; preserve their release order. Conditional
minimum remaining solves is9 if no further failure, not9 ready tasks or a
completeness witness. Global17/18 and provisional-energy exclusion remain.
See logs/sensing_stage1ab_actual_parallel_continuation_20261026_r1.json.

## 2026-10-26 evening: both new location diagnostics complete

t21101/node006 and t21102/node003 completed exit0 at16:08:46 and18:04:32+08.
First small originals6581/6057B were exclusively returned with original exit/token
agreement and byte-copy verification, collector Python/remote0. Main and independent
limited diagnostic acceptance PASS:2/202 and1/246 modal energies exceed the unchanged
1e-6 comparison requirement; maxima reproduce the original adverse comparisons.
This locates mismatches, not their cause or a new acceptance rule. No residual
validator, grouping, eigensolve, accepted-leaf change or right10/12 release occurred.
Both successful diagnostic/readback scopes retire. Remaining four new spectrum
routes and TAMU relay/install remain unsubmitted by exact local receipt/current/
archive reconciliation; prior resource measurements are not current capacity.
Static17/18 and energy exclusion stand. Status record:
logs/sensing_stage1ab_round_status_20261026_2033_r1.json; independent:
logs/stage1_v10k_modal_location_independent_diagnostic_acceptance_20261026_r1.json.

## 2026-10-26 later continuation: account observation limit, no new solve

The installed lower2 identity/run was reused by a separately reviewed linked
admission entry, with FIRST3 passing and no installation or scientific rerun.
The exact target request returned0 with an empty coordinate family. The next
node001 account request returned2/empty stderr: the original256-process bound
rejected the257th record, leaving observation_complete=false and136776B stdout.
No other node/resource request, prepared state, actual intent or spectrum task
followed. This is a complete-account metadata limit, not transport/authentication
or numerical failure. All subsequent remote/CLI actions stopped; the r2 observer
is consumed, the original scientific actual opportunity remains unattempted.
The new local source fragment only removes that cardinality rejection and uses
compact JSON, preserving all fields/noenviron/512KiB total bound. Main/independent
review and FIRST2 pass; explicit512KiB caller integration is still required.
Right14/16/20 remain unattempted and10/12 unchanged pending separate review.
See logs/sensing_stage1ab_actual_parallel_continuation_20261026_r2.json.

## 2026-10-28 complete account integration and three new running solves

The reviewed512KiB account caller is now integrated without changing the
original numerical core or source. Fresh per-target six-node account, target
family, locks/dependencies and measured resources preceded unique submissions:
lower2 t21122/node002 [0.96875,0.971875], right14 t21124/node003
[0.9125,0.925], then right16 t21125/node006 [0.8125,0.825]. Lower2 reused its
original installed run; the other two first installed only their worker/manifest.
Each keeps12physical/24logical,64GiB and the unchanged numerical requirements.
Three first-runtime Results returned0/empty stderr; each has2 heartbeats, no
worker/original exit and0B solver stderr. Saved CPU/AS/13-lock/affinity/parent
metadata agree in main and independent qualification; no fresh live/proc claim
or scientific acceptance. Actual and first-observation identities are retired.
Right20 preparation/actual remain untouched while the three eligible-node
reservations are occupied; original001/004/005 UNKNOWN exclusions persist.
Upper2 still needs accepted lower2 plus its actual midpoint predecessor.
10/12 only received a focused scientific-role review, not a new release rule.
Actual evidence: logs/sensing_stage1ab_actual_parallel_continuation_20261028_r1.json
and workplan37. Static17/18 and provisional energy exclusion remain unchanged.

## 2026-10-29 terminal child acceptance, two residual failures and local seq20 refusal

The fixed three first terminal requests returned0 and exclusively copied13
small originals totaling67717B. Main/independent disposition accepts only
t21122 [0.96875,0.971875]: observed62 pairs, maximum residual
1.1013422844820273e-8; boundary distances9.866266062474871e-6 and
4.448527390032986e-5 exceed1e-8. Original worker/publication/claim/canonical,
GNUtime and original compute-node all-record validation agree. No new arrays
or validator were used and62 is not an inferred completeness prior.

t21124 and t21125 normally converged before their unchanged residual check
failed:3.5605861753788846e-7 and1.4057788950456582e-7 versus1e-7.
Original matching RuntimeErrors and worker/solver1 classify numerical failure,
not transport/dependency/watchdog failure. All three actual/initial/terminal
copy identities are consumed and these focused dispositions are settled.
Upper2 needs an actual0.971875 predecessor; only failed14/16 may next be
prepared for lower-first bisection at0.91875/0.81875, with new identities.
No parent/full-Stage1/energy promotion or tolerance change occurred.

Independent seq20 first fresh preparation passed complete six-node account,
target family and original measured resources onnode002; only its two source
members were first installed. Sole submit then failed touching canonical
local Scheduleurm state/.lock, before task construction or queue mutation.
CLI1/Python2 and independent queue/archive/source reconciliation confirm no
new task. Preserve consumed original intent/result and installed source; no
following remote/CLI or original retry in this run. A separately reviewed
same-namespace continuation needs approved original-state write access and
fresh admission, not a tool/state/permission-policy workaround.
See logs/sensing_stage1ab_actual_parallel_continuation_20261029_r1.json and
the main/independent three-terminal dispositions. StaticStage1A17/18 and
provisional energy exclusion remain unchanged.

## 2026-10-29 subsequent same-state seq20 launch and midpoint2 acceptance

The specific proven local pre-creation refusal was followed by one reviewed
same-state continuation under approved execution access. Fresh six-node account,
target family and original measured resources preceded sole CLI0/Python0
submission t22203/node002, retaining original run020009Z and installed members.
No ACL, state path, route, environment or numerical-worker change occurred.
Initial exact request remote0 retained28714B: one heartbeat02:17:28Z, solver
setup_start02:18:35Z, no worker/original exit, empty solver stderr; saved
24logical/12science/64GiB/13-lock/affinity/parent chain passed main and
independent runtime qualification only. The initial consumer/chain is retired;
later observations need a distinct normal/terminal small scope.

New1CPU/1GiB/300s midpoint2 t22204/node006 uniquely ran after six original
input/source paths were first bounded-statted, two new members installed and
using-node dependencies checked. Original exit0/token and4238B first original
support main/independent SCALAR_PREDECESSOR_ONLY acceptance: spectral maximum
7.313527561336741e-11, modal maximum4.2845899761445594e-7, actual0.971875
neighbors0.9718305147258891/0.9718950808123351, accepted-left maximum
0.9718305147260997, all required boundary distances>1e-8, near counts0.
Diagnostic124/62/62 is not a completeness witness or expected upper count.
Failed t19717 remains unaccepted; no new eigensolve/array validator was used.
The new scalar task, successful copy and focused acceptance are now retired.

Upper2 numerical prerequisites are bound in
configs/stage1_v10k_seq18_upper2_predecessor_20261029_r1.json; its new executable
integration, independent review and fresh admission are still required, as for
the failed-only lower-first14/16 bisections. None of those new solves was
submitted this run. StaticStage1A17/18 and provisional energy exclusion remain.
Actual record: logs/sensing_stage1ab_actual_parallel_continuation_20261029_r2.json.

## 2026-10-30 seq20 numerical rejection and three new child solves

One new t22203 terminal Result retained all11800B small worker/stdout/stderr
and the matching original scheduler exit1/token. The solver converged190 pairs
but max residual1.1981402390501624e-7 exceeded unchanged1e-7; matching
RuntimeError and worker/solver1 confirm numerical rejection, not transport or
watchdog failure. Main/independent failure classification passed only. The
generated Result is not mislabeled as copied-byte-verified recovered originals;
no redundant remote read, array validation or failed-result promotion followed.
See logs/stage1_v10k_seq20_t22203_terminal_failure_disposition_20261030_r1.json.

Following direct human approval, the new fixed target-aware integration uses
the retained numerical/publication functions without invoking old consumers.
Fresh per-target six-node account, coordinate family, dependencies and original
measured resources preceded sole submissions t23092/002 upper2[.971875,.975],
t23093/003 lower14[.9125,.91875], t23094/006 lower16[.8125,.81875]. One new
initial Session completed3 exact requests remote0; saved runtime metadata
passed main/independent24logical/12science,64GiB,13-lock/affinity/parent-chain
comparison. Original/worker exits were absent; no scientific acceptance.
Initial scopes/CPU chains retire. node003's earlier DOWN scheduler cache
recovered and the same queued task started; no route or task identity changed.

New lower20[1.00625,1.009375] is locally integrated but no preparation Session,
installation or actual submit was attempted: approved candidates002/003/006
are reserved, original UNKNOWN exclusions001/004/005 remain. Its upper awaits
new accepted lower and actual midpoint; failed190 is not an expected count.
seq8,10/12,other shared-boundary/parent/full-spectrum and staticL5 holds remain.
Actual record: logs/sensing_stage1ab_actual_parallel_continuation_20261030_r1.json.

## 2026-10-30 later child acceptance, new scalar disagreement and two new solves

Current state is logs/sensing_stage1ab_actual_parallel_continuation_20261030_r2.json.
The preceding t23092/93/94 first terminal originals,21files/110939B,passed main
and independent CHILD_ONLY acceptance:62/81/52pairs,residuals4.234822311114096e-9,
2.732336324925849e-8,1.7618292724909652e-9 and unchanged boundary exclusion.
Those task/readback/acceptance scopes retire; no parent or energy promotion.

New lower20[1.00625,1.009375] preparation installed two new members and passed
the original measured admission. The sole CLI was locally refused at original
state/.lock touch before task construction,append or save; queue/archive had
zero matching identity. After direct human same-run continuation authority and
tool-approved access to the original state,a distinct one-shot continuation
reconciled all six accounts,target family and measured resources again,without
reinstallation,ACL/config/state/route or numerical changes. CLI0/Python0 uniquely
created t23150/node002,run seq20_lower1_verifiedfirst_10062500_10093750_r3_scheduleurm_20261030T122828Z.
Old refusal intent/results remain consumed. First saved-runtime request passed
main/independent INITIAL_RUNTIME_ONLY;2heartbeats/latest12:41:06Z,solver setup
12:37:12Z,original/worker exits absent,stderr empty. No scientific acceptance.

New scalar tasks t23151/52/53 exited0;three original summaries totaling13426B
were first copied and independently interpreted. seq14 spectral/geometry/count
agreement did not override modal1.6428476135033065e-6>unchanged1e-6:upper HOLD,
accepted lower retained. seq16 spectral6.974487654076711e-11/modal4.939235667134056e-7
and real midpoint passed SCALAR_PREDECESSOR_ONLY. seq18 upper2 spectral0/modal
2.220446049250313e-16 plus reused settled t22204 lower match and accepted gap
6.456608623539584e-5 support inner scalar consistency only;outer tree pending.
No old comparison,accepted solve,residual validator or local array read repeated.

Only after the new seq16 predecessor acceptance,the new fixed upper1[.81875,.825]
source and fresh six-account/source/resource admission uniquely submitted
t23168/node003,run seq16_upper1_verifiedfirst_08187500_08250000_r3_scheduleurm_20261030T124935Z.
Live t23150 reserved node002 and was excluded. First saved-runtime request was
remote0,main/independent INITIAL_RUNTIME_ONLY,HB1/12:51:00Z,setup12:51:49Z,
both exits absent and stderr empty. Both initial scopes retire;later use only
new normal/terminal scopes. Expected child counts remain null. Static17/18,
original numerical/resource requirements and provisional energy exclusion hold.

### 2026-10-31 new terminal children, scalar dispositions and upper20 dispatch

t23150/t23168 were first terminal-read back and independently accepted CHILD_ONLY:
95/52 eigenpairs, max residual1.455311877147041e-9/7.052307510802371e-8;
14 original small files70425B, no arrays or new residual validator.
The new four scalar tasks t24648–51 each exited0;18031B of original small
summaries were exclusively copied once and byte-compared. Main and independent
dispositions accept seq16 replacement-tree and seq18 outer-tree scalar
consistency only;seq20 actual1.009375 midpoint predecessor passed at
spectral2.460209813648362e-11/modal2.341725180432519e-7. Seq14 localized three
adverse modal differences at indices75/61/33;the original1e-6 hold remains.
Old matches and accepted solves were not repeated. See
logs/stage1_v10k_four_followup_scalars_main_disposition_20261031_r1.json and
logs/stage1_v10k_four_followup_scalars_independent_disposition_20261031_r1.json.

New upper20[1.009375,1.0125] was uniquely submitted as t24653/node002 after
the actual scalar acceptance,new source review,FIRST3 and fresh complete
six-node account/source/target/resource admission. Run:
seq20_upper1_verifiedfirst_10093750_10125000_r3_scheduleurm_20261031T090646Z.
Measured preparation selected12 physical/24 logical CPUs and167999072KiB
MemAvailable,above the unchanged96GiB admission. Original64GiB AS,13locks,
24h/82800s/300s,tol1e-9/residual1e-7,retry0/syncFalse remain. Submission is
not runtime or child acceptance;expected_count stays null. seq8,10/12,14,
full-parent/global coverage and energy remain held;staticStage1A17/18.

The sole first saved-runtime request for t24653 subsequently returned remote0
viaGPU2,complete,with main/independent INITIAL_RUNTIME_ONLY acceptance:
24logical/12science CPUs,13matched inherited locks,64GiB AS and saved affinity/
parent chain agree;HB1/09:08:28Z,solver setup09:09:37Z,exits absent,stderr empty.
This initial scope is SETTLED/CONSUMED/RETIRED;it is not child acceptance.
Current actual rollup:logs/sensing_stage1ab_actual_parallel_continuation_20261031_r1.json.

### 2026-11-01 Upper20 terminal failure and next research plan

The new retained terminal capture confirms t24653[1.009375,1.0125] failed the
unchanged relative-residual1e-7 criterion: maximum1.1981402390501624e-7,
tol1e-9,95 diagnostic pairs,converged_reason1,solver/worker/scheduler exits1.
Original worker finish2026-10-31T21:58:08Z is distinct from the later cached
scheduler finish. Complete small solver stdout/stderr are retained; this is
numerical rejection,not transport/environment failure or scientific acceptance.
Accepted lower t23150 remains valid. All original t24653 scopes are retired.
See logs/sensing_stage1ab_round_status_20261101_r1.json and its independent
disposition. No redundant original copy or array read is needed for this failure.

The next plan is failed-child-only midpoint1.0109375: a new lower child first,
then real boundary comparison and only then a new upper child. New identities,
review and original resource admission are prerequisites,not accomplished work.
seq16/18 small parent packages can proceed independently using settled evidence;
seq8,10/12,14 and global coverage/energy remain held. No actual task,resource
probe or science ran in this planning turn;staticStage1A stays17/18.

### 2026-11-01 Authorized new lower2 actual submission and first runtime

The new failed-child lower[1.009375,1.0109375] uniquely submitted as t26107/node002,
run seq20_lower2_verifiedfirst_10093750_10109375_r3_scheduleurm_20261101T014843Z,
after fresh six-node account/target/source and original96GiB/12physical admission.
One saved-runtime request returned remote0 with HB1/01:51:12Z,24logical/12physical,
64GiB AS,13matched inherited locks and matching saved affinity/parent chain.
Exits absent,solver stderr empty,interval header present;no setup event claimed.
Main/independent INITIAL_RUNTIME_ONLY passed;initial scope is retired,not child
acceptance. The upper waits for accepted lower and actual midpoint comparison.
seq16/18 local scalar-lineage packages saved;energy ledger remains incomplete.
Reference:logs/sensing_stage1ab_actual_parallel_continuation_20261101_r1.json.
After the separate EPA first-original-failure capture,no further remote/CLI was
performed this run. Numerical settings,global holds andstaticStage1A17/18 remain.

### 2026-11-02 t26107 original terminal child acceptance

One fixed GPU2/node002 request copied seven small originals,41210B,once with
exclusive first-copy byte comparison. Original scheduler/worker/solver/GNU time
exits0,publication/claim/canonical/stdout and original outer all-record validation
agree. Main and independent accept CHILD_ONLY:46 observed pairs,tol1e-9,
max residual3.5604020820402133e-9,interval[1.009375,1.0109375],endpoints
1.0093976698040044/1.0108673283946012;boundary gaps2.266980400444929e-5/
7.017160539879441e-5 exceed1e-8. Optional inner validationFalse differs from
completed outer validation;inherited initial state is not current terminal state.
No arrays,new validator,hash or settled-copy check was repeated.

The child and first original scope are retired. Next is a new actual1.0109375
midpoint/per-mode comparison under spectral1e-8/modal1e-6,then a separately
reviewed fresh one-shot upper[1.0109375,1.0125] admission. No upper count is
inferred from a failed-parent diagnostic count. Failed-parent,seq8/10/12/14,
parent/global coverage and provisional-energy holds persist;staticStage1A17/18.
No new science submission occurred. See the t26107 main/independent acceptance
records in logs and parallel workplan section51.

## 2026-11-02: actual second midpoint accepted; new upper2 running

New t26956 original4037B/exit0 was first recovered and independently accepted
only as the1.0109375 boundary/restricted-mode predecessor. Lower46 match the
actual failed-parent lower subset: spectral max4.696509847690322e-11 and modal
max1.5849969514647455e-7 satisfy the unchanged1e-8/1e-6 comparisons; actual
midpoint neighbors exclude the1e-8 boundary zone. Diagnostic95/49 are not counts
prescribed for a new child; failed parent and ancestor remain unaccepted.

Only after separate original fresh complete-account/family/node/resource
admission, new upper[1.0109375,1.0125] was uniquely submitted as t26965/node002,
run seq20_upper2_verifiedfirst_10109375_10125000_r3_scheduleurm_20261102T032937Z.
Original12physical/24logical,64GiB AS,96GiB live-memory,13locks and numerical
settings remain. The sole saved initial capture was remote0 viaGPU2,2heartbeats
latest03:36:42Z,matching saved resource/affinity/parent/lock chain and solver
setup; no terminal exit/count/residual yet. Submission and initial scopes are
retired,not the running solve. Parent/global energy,other family holds and
staticStage1A17/18 remain unchanged. See parallel workplan53 and
logs/sensing_stage1ab_actual_parallel_continuation_20261102_r3.json.

## 2026-11-03: t26965 first terminal originals and child acceptance complete

One new fixed terminal request recovered seven original small files39726B,
with original scheduler/worker/solver/GNU-time exit0 and matching publication,
claim,canonical,complete stdout and original outer all-record validation.
Main and independent accept only this child:49 observed pairs,count unprescribed,
max relative residual4.6472475363853825e-8<1e-7,tol1e-9,endpoints
1.0109434486280962/1.0124817190073736,boundary distances
5.948628096108521e-6/1.8280992626351633e-5>1e-8. Optional inner validationFalse
does not negate completed outer validation; initial RUNNING metadata is not
terminal status. Finished2026-11-02 22:03:05+08:00.

This closes the last task in the sixteen-task round,not parent/global coverage
or energy. t26965 and successful copy/acceptance scopes are retired;failed
parents and other holds remain,staticStage1A17/18 unchanged. No successor task,
array read,new numerical validator or source hash was performed. See parallel
workplan54 and logs/sensing_stage1ab_round_complete_20261103_r1.json.

### 2026-11-03 successor preparation stopped before Scheduleurm creation

The new seq20 three-relationship scalar worker/config passed its first narrow
contracts and independent source review,then its PurePosixPath source install
completed throughGPU2. No comparison ran. The first EPA-guidance node admission
in the shared continuation failed because the Windows controller serialized
backslash paths; all later remote/CLI actions stopped before any task creation.
The eight exact new signatures have no queue/archive records. The local path
fix and two new targeted contracts passed; intended EPA source placement and
actual continuation remain unobserved. Two additional existing seq16/18 leaf
numerators were linked without reading retired originals;five links remain.
No scientific acceptance or count changed. See parallel workplan56 and
logs/sensing_stage1ab_actual_parallel_continuation_20261103_r1.json.

### 2026-11-03 named POSIX continuation completes new seq20 relationships

The separately named continuation correctly placed the two EPA source pairs,
reused the existing correct seq20 source,and uniquely submitted eight tasks
after real selected-node input/runtime/resource admission. Original t28490
on node005 completed exit0;its first8144B small original and original exit/token
were retained. Main and independent accept only three new scalar replacement
relationships and the real shared joins:maximum spectral difference
4.696509847690322e-11 and modal difference2.341725180432519e-7 pass unchanged
1e-8/1e-6. The four accepted leaves have381 observed modes and interval energy
372.815501434147 under15915.344416774478 for[1.0,1.0125] only;failed parent,
ancestor and historical energies are excluded. No independent completeness
witness or global spectrum/energy acceptance follows. Original comparisons
t26956/t24650/t19724 were referenced,not repeated. Successful t28490 and its
copy/acceptance scopes are retired. All eight tasks in this batch completed
their respective scopes;remaining8/10/12/14 and five energy links remain.
See parallel workplan57 and the actual20261103_r2 record. Static17/18 persists.

## 2026-11-03 Five missing energy links supplied by the new scalar-only task

Original Scheduleurm t28568/node002 completed exit0. Its first9576B original,
original exit/token and focused main/independent dispositions agree. The five
previously unaggregated canonical energy fields are now linked;seq16's three
unique accepted leaves tile[0.8,0.825] with numerator217.12470210137118,and
seq18's six tile[0.95,0.975] with numerator466.2203507912389,both under
15915.344416774478. No failed-parent/subtree energy or unrelated seq20 sum is
added. This closes two interval/energy ledgers,not independent global spectral
completeness,unresolved8/10/12/14 or final Stage1A. No old scientific comparison,
eigensolve,array or settled copy check was repeated. The new successful task,
first copy and focused acceptance scopes are retired. See workplan59 and
logs/sensing_stage1ab_actual_parallel_continuation_20261103_r3.json.

## 2026-11-04 Unresolved spectral paths made explicit, no new V10k solve

The new seq8 direction workorder fixes0.99375 lower-first bisection of only
the failed[0.9875,1.0] child;the direct new actual direction is awaiting the
separate human choice. No old recovery or accepted leaf is replayed. The
seq10/12/14 workorder separates new-child quality,independent interval
completeness and historical1e-6 modal reproducibility;the original adverse
verdicts remain. A real supported inertia interface/backend and an explicit
reference-role decision are still required,not inferred from PCCHOLESKY or
count agreement. No factorization,solver,resource relaxation or new spectral
acceptance occurred. Workplan61 links both exact workorders. Static17/18 and
provisional global energy exclusion persist.

### 2026-11-04 Planning correction: reuse the already-established conditional count

The retained installed-source assignment chain and original independent r3
review establish that single-partition setup derives sr.numEigs from endpoint
inertia differences;solve then assigns nconv from that count. The supported
postsolve getter is not a recount of extracted eigenpairs. Getter/nconv are
also not two independent checks. It is therefore an overbroad prerequisite to
require a wholly new counting API/algorithm or repeat the settled fixture.
Reuse that known conditional semantics and identify only genuinely missing
case-specific observations. This does not supply unknown endpoint counts,
factorization states or1e-6 modal reproducibility,and does not authorize a
new recovery or reference-role change. All previous evidence stays in place.
See logs/stage1_v10k_count_semantics_reconciliation_20261104_r1.json and
parallel workplan62. No remote request,EPS construction,test or solve occurred.

### 2026-11-04 New seq8 lower direction and metadata-only continuation

Direct human direction released a new lower-first child[0.9875,0.99375],
retaining the actual accepted seq7/19194 starting boundary and failed19337.
The first new task t28708 exited1 before solver start because the retained
receipt constructor expected scalar.task_id for a predecessor that is an
Oct6 release record. Original exit/token, traceback and absent solver files
support the independently qualified pre-solver interface failure; it is not
a numerical residual failure. Preserve and retire the task/source/observer.

After separate direct human authorization, a new named continuation used
explicit null comparison task plus the true source_record, unchanged solver
and resource settings, and new fresh account/core/memory/lock admission.
Original Scheduleurm t28714/node002 was submitted once. Its sole first
capture confirms real receipt, saved heartbeat at08:08:09Z, solver560859
under wrapper560858,12scientific/24allocated logical CPUs,13matched inherited
locks each and64GiB AS. The285B stdout reports the40000-by40000 setup start
at08:09:19Z;stderr is empty and no exit is present. Main and independent
qualification accept saved first-runtime metadata only,not live/proc audit
or scientific results. The initial chain is retired;await a genuinely new
normal/terminal state without replay. Upper release still needs accepted
lower and real midpoint evidence. Static17/18 and global energy exclusion
remain. See workplan63 and the actual20261104_r2 runtime addendum.

### 2026-11-05 t28714 terminal numerical failure

One new exact bounded diagnostic through GPU2 completed remote0/Python0.
Original exit/token, worker exit and complete small solver stdout/stderr/time
agree: solve completed with150 pairs, but maximum relative residual
1.0121092259244494e-7 exceeds the unchanged1e-7 criterion (tol1e-9).
The corresponding residual RuntimeError caused solver/worker/scheduler exit1
at2026-11-04T20:51:25Z. Main and independent failure classification agree.
This is not the old pre-solver metadata failure or a transport failure.
Preserve the failed numerical evidence; no child/energy acceptance, upper
release, retry or new submission occurred. Eight accepted short tasks and
the initial resource chain were not revalidated. Static17/18 remains.
See logs/stage1_v10k_t28714_numerical_failure_disposition_20261105_r1.json.

### 2026-11-05 Authorized new lower2 t28740: first saved solver start only

Direct new lower-first direction released only[.9875,.990625], preserving
t28714/19337 failures, tol1e-9/residual1e-7 and original allocation/locks.
New reviewed source and fresh full-account/node/resource admission produced
one Scheduleurm t28740/node002. The first bounded capture confirms saved
solver setup,12science/24logical CPUs,13matching inherited locks and64GiB AS;
stderr is empty and no exit exists at that capture. Main and independent
accept only first-runtime metadata, not child or global energy. Initial
observer/chain are retired. Both upper descendants remain unreleased.

Direct human agreement also resolves the seq10/12/14 reference role: failed
parents remain diagnostics; old1e-6 modal adverse outcomes remain adverse.
The new-child quality/interval-completeness route will retain the supported
source-bound conditional count in the same solve before extraction, not
repeat accepted left solves or run count-only work. Absolute endpoint and
factorization observations are not invented. New target integration remains
preparation, not submission. See workplan65 and the actual20261105_r1 record.
Static17/18 and global provisional energy exclusion remain unchanged.

The new stage1_v10k_supported_count_solver_20261105_r1 pure segment is now
prepared and independently reviewed. Three distinct new contracts passed;
the first missing-nnz mock failure and test-only two-case repair are retained.
Its extra eighth return item needs an explicitly new summary/target entry:
the original seven-item main cannot consume it, and existing outer validation
does not automatically validate new count fields. No standalone CLI, target
worker, count-only science or new right-child submission was introduced.
See its preparation/source_independent_review records in logs.

### 2026-11-05 t28740 terminal numerical rejection, not child acceptance

A new reviewed exact small diagnostic completed GPU2 remote0/Python0 once.
Complete1913B stdout,553B stderr and1389B GNUtime agree with worker/original
exit1 and matching token: EPS reason1 returned73pairs, but maximum relative
residual3.1792012737253024e-7 exceeds unchanged1e-7 (tol1e-9), causing the
explicit residual RuntimeError. Original finish is12:04:51Z/20:04:51Beijing.
Main and independent failure qualification agree; inherited state RUNNING
is initial metadata, not current status. This is not metadata/transport or
timeout failure. Retain the diagnostic pairs/energy without acceptance.
Actual, first-runtime and terminal-observation identities are retired; no
new recovery, submission, array read or upper release occurred. Static17/18
and provisional global energy exclusion remain. See workplan66 and
logs/stage1_v10k_t28740_numerical_failure_disposition_20261105_r1.json.

### 2026-11-06 Two independent counted right slices actually submitted

New reviewed worker/entry/config/controller preserves the original operator,
centering, tol1e-9/residual1e-7, real1e-8 cuts and all-record publication.
The conditional same-solve count is now explicitly retained in canonical JSON;
it is not independent of nconv and diagnostic parent counts are not expected
new counts. Old modal1e-6 disagreements remain adverse under the authorized
diagnostic-reference role. Fresh original complete-account/node/source/core/
memory/lock admission and sole retry0/protected/sync-off CLI yielded:
t28940/node002 seq10_right[1.01875,1.025] and
t28941/node003 seq12_right[1.03125,1.0375]. Last local records are running,
not first-runtime-chain or scientific child acceptance. Original watcher used;
no manual dispatch or old accepted/failed solve replay.

seq14_upper1[.91875,.925] was held before installation/submission: six
remote0 account captures are about8.3s apart, but remote wall clocks are
about0.375s ahead of local writes. Cross-host subtraction made age negative,
triggering the original generic expired message; this is not a measured
120s overrun, transport failure or numerical solve. Preserve its consumed
preparation. All later remote/CLI stopped this turn. A new named continuation
needs explicit direction and same120s local-monotonic request timing, not
replay or clock tolerance. Seq8 software query remains unattempted; no new
recovery chosen. See workplan68, actual_parallel_continuation_20261106_r1 and
stage1_v10k_seq14_preinstall_clock_domain_hold_20261106_r1 in logs.
Static17/18 and provisional global energy exclusion remain.

### 2026-11-07 Two new right children scientifically accepted, not full parents

t28940/node002 [1.01875,1.025] and t28941/node003 [1.03125,1.0375]
are original scheduler/worker/solver/GNU exit0. One new GPU2 Session first
recovered seven small originals each,38270+38416=76686B, with exact exits/
tokens and first exclusive byte comparison. Main and independent focused
acceptance both PASS_CHILD_ONLY:221pairs/max residual1.9848992249923075e-8
and278pairs/5.9338945401985053e-8. Original tol1e-9/residual1e-7,
endpoint1e-8, true accepted-left joins, canonical/stdout/publication/claim
and original all-record outer validation agree. New same-solve conditional
counts equal extracted/published pairs but are not independent of nconv;
historical221/278 diagnostics were not expected counts. Old modal1e-6
disagreements and failed historical-parent diagnostic roles remain.

Successful task/terminal-readback/acceptance identities are now retired;
do not observe, recopy, revalidate or rerun them, including their previously
unobserved initial chains. No full-parent/full-spectrum/global energy or
Stage1 promotion. seq14 remains unsubmitted and seq8 unresolved; no new
dispatch/recovery in this status check. See workplan69 and
logs/sensing_stage1ab_round_status_20261107_r1.json.

### 2026-11-07 New seq14 continuation submitted; two interval ledgers joined

The human-approved singleton local-monotonic continuation preserved120s,
the original worker/configuration, precision and resource rules. Six account
captures, first installation and node002 measured preparation passed; sole
Scheduleurm submission t30639 covers[.91875,.925], run004114Z. Its last
pre-stop cache was running/PID52370, not a verified initial chain, solver
start or accepted child. Old seq14 preparation and accepted peers were not
replayed. New submission independent qualification is PASS.

seq10/12 accepted-leaf-only ledgers now independently aggregate423/524pairs
and modal energies410.4585343590938/504.90584226749456 over their original
common15915.344416774478 denominator. Failed parents and old modal adverse
differences remain excluded/preserved; no child revalidation or global
energy promotion. seq8 software observation found float64 and no explicit
inner true-residual transfer in the two queried C sources. A new separate
environment and one failed-leaf solve are now human-authorized only after
construction/interface/library binding and review; neither occurred.

A later Stage1B Web Session establishment raised AuthenticationException/
EOF, ending all subsequent remote/CLI actions this run. No reconnection,
rerun or task interference. Static17/18 and global energy exclusion remain.
See workplan71 and actual_parallel_continuation_20261107_r1 in logs.

### 2026-11-07 t30639 new terminal numerical failure, not still running

One new exact GPU2 terminal diagnostic returned remote0 with original
exit/token and worker/solver/GNU exit1. Complete4427B stdout and979B stderr
show87 diagnostic pairs, tol1e-9 and maximum residual2.326306519521382e-7
above unchanged1e-7; the quality check deliberately rejected the result.
Worker ended19:09:34+08, solver-process elapsed10:25:38. Main and independent
failure classification PASS;87pairs/energy are not accepted despite the
real boundary join. The inherited RUNNING field is initial metadata only.
No recovery, new solve, initial-chain replay or array read. Original actual
and this terminal scope are retired. Static17/18/global energy exclusion
remain; see workplan72 and logs/sensing_stage1ab_round_status_20261107_r2.json.

### 2026-11-07 seq8 build-facts request stopped before software facts

The sole reviewed data-free node002 request selected GPU2 and returned1.
slepc4py initialization failed importing PETSc because the reported system
libstdc++ lacked CXXABI_1.3.8 required by conda ICU73. Complete small Result
and independent failure classification are retained; this is not a new
residual/scientific, transport or authentication failure. No header/compiler
or mapped-library facts, build or solve occurred. The original query/intent
is consumed; all later executor remote/CLI stopped. Local comparison found
the same configured ENV but a missing NumPy-first import used by the prior
successful query/solver. A new named software-only initialization-order
test is proposed, not executed or a proven fix. No old environment/library
path was changed and seq14 recovery remains separately held. See workplan74
and logs/sensing_stage1ab_actual_parallel_continuation_20261107_r2.json.

### 2026-11-08 new NumPy-first build-facts entry prepared, not executed

A distinct named software-only query restores NumPy import before
slepc4py.init, matching the prior successful initialization order, and
records actual mapped libstdc++/ICU plus PETSc/SLEPc libraries and the
previously unobserved header/compiler facts. The original environment,
node002, one bounded request and no-array/no-solver scope are unchanged.
FIRST3 local focused tests and independent source/caller review passed.
The new entry and intent remain unattempted because the PeMS local
scheduler-state failure ended all later remote/CLI activity this run.
This does not establish a repaired loader, completed numerical environment,
effective inner true-residual flag or accepted solve. Old query/failure
records remain preserved; seq14 has no new recovery authority. Static17/18
and provisional global-energy exclusion remain. See workplan77 and
logs/sensing_stage1ab_actual_parallel_continuation_20261108_r1.json.

### 2026-11-08 new software query reached imports but failed at config API

The sole NumPy-first request selected GPU2 and returned1 with empty stdout.
Complete small stderr identifies AttributeError: slepc4py has no get_config.
Source order establishes completed NumPy/SLEPc initialization and extension
imports, bounded header read and PETSc configuration evaluation before this
statement; their values were not emitted. Actual library maps, compiler
variables and complete facts remain unobserved. Main and independent failure
classification agree: post-import software metadata interface failure, not
a new residual failure or selected-session transport/authentication failure.

The query identity is consumed and preserved. All later remote/CLI stopped;
three previously submitted PeMS/EPA tasks were not changed. A new named
local preparation removes only the unused unsupported SLEPc configuration
item, retaining PETSc configuration and the original facts scope. No new
request, environment build, effective inner-flag validation or solve occurred.
Seq14 recovery is unchanged. Static17/18 and global energy exclusion remain.
See workplan79 and actual_parallel_continuation_20261108_r2.json.

### 2026-11-08 new PETSc-config software facts successfully observed

The authorized named query selected GPU2 and returned remote0/Python0.
Actual mapped libraries, headers and PETSc/MPI build configuration were
retained and independently qualified in
logs/stage1_v10k_seq8_numpyfirst_petscconfig_new_build_facts_independent_qualification_20261108_r1.json.
No build or solve occurred. The next independent SLEPc build must use these
observed facts; the old extension RUNPATH still references old libraries,
so actual library maps and the inner getter remain necessary after building.
Do not repeat the completed facts query. Static17/18 and global provisional
energy exclusion remain. See workplan81 and actual_parallel_continuation_20261108_r3.json.

### 2026-11-09 synchronization of accepted Nov8 software results

The later records supersede the preceding not-built snapshot: t30790 completed
the independent SLEPc build, and t30793 completed the fixed synthetic inner
interface. Both original exits were0 with first small-copy and main/independent
software acceptance; t30793 observed the new library, real outer/inner flags1/1
and four correct known eigenvalues. These completed scopes are retired.
See logs/sensing_stage1ab_round_status_20261108_r4.json and r5.json, workplan85-87.
No scientific failed-leaf solve followed. The new scientific source/environment,
actual-process marker, publication and known failed-lineage admission still
need binding before the authorized[0.9875,0.990625] solve. Seq14 and dependent
upper leaves remain separate unfinished work. Static17/18 and global provisional
energy exclusion remain; this synchronization adds no experiment or acceptance.

### 2026-11-09 authorized real failed leaf submitted and started with new library

The new scientific worker/solver/manifest binds only[0.9875,0.990625], the
accepted independent SLEPc environment, actual-process library/inner marker and
the retained failed lineage. Independent source/controller review and FIRST7
new local tests passed; no accepted build or synthetic test was repeated.
After six-node account reconciliation and fresh node002 CPU/memory/input
admission, the three new source members were installed once and Scheduleurm
created only t30819, run seq8_inner_true_residual_09875000_09906250_r4_scheduleurm_20261109T033917Z.
Original tol1e-9, residual<=1e-7,64GiB AS,12 physical scientific CPUs and
worker-side fresh admission remain. The preparation and submission identities
are consumed; no automatic retry or result-directory sync is enabled.

Post-submission review found an actual Windows path-serialization defect in
the outer LD_LIBRARY_PATH, missed by the earlier review/test. Those original
records are retained without retrospective revision. The task was not edited,
restarted or resubmitted. One new independently reviewed small-log observation,
after FIRST3 new contracts passed, completed viaGPU2/Python0/remote0 at
2026-11-09T03:53:19.786329Z. The762B actual solver log shows the new SLEPc and
original PETSc mappings and the real C outer=1 inner=1 marker. Thus the Linux
worker's subprocess environment supplied the intended libraries for this run;
the command-source defect remains recorded. Stderr is empty, original exits
are absent, and the first saved heartbeat at03:51:23Z agrees on the original
CPU/AS/lock/affinity lineage. The observed phase is setup, not terminal success.
Evidence: logs/stage1_v10k_seq8_t30819_first_runtime_20261109_r1_main_qualification.json.

This accepts only the new actual library/inner runtime observation, not residual
improvement or a scientific child. The first-runtime scope and saved chain are
retired; later normal observation must not replay them. Necessary original
terminal publication, numerical quality and real shared-boundary acceptance
still precede dependent upper leaves. Seq14 remains separate. Static17/18 and
global provisional-energy exclusion remain unchanged.

### 2026-11-10 t30819 terminated by the unchanged23h watchdog

One new fixed terminal diagnostic completed viaGPU2/Python0/remote0, without
replaying the retired initial scope. Original scheduler124/token agrees with
worker status=terminated, reason=watchdog_timeout, solver_returncode=-15 and
cleanup_error=null; finished2026-11-10T02:51:25Z. The inherited state=RUNNING is
initial metadata, not current status. Complete944B stdout shows setup finished
in31383.952s and eigensolve started2026-11-09T12:35:24Z, but no solve-complete
event or final residual. Complete3730B stderr records SIGTERM15 and consequent
PETSc/MPI termination; the scheduler tail matches the watchdog. The GNU-time
file is empty. This is unfinished computation terminated at82800s, not a new
residual-gate rejection, library-loading failure or demonstrated OOM.

The original small failure capture is sufficient for this disposition; no
array, source, initial chain or duplicate original-file copy was requested.
Submission, first-runtime and terminal-diagnostic identities remain consumed;
t30819 is retired from routine observation. No retry, longer allocation,
new bisection or tolerance/environment change occurred. Dependent upper leaves,
static17/18 and provisional-energy exclusion remain. See
logs/stage1_v10k_t30819_watchdog_failure_disposition_20261110_r1.json and
logs/sensing_stage1ab_round_status_20261110_r1.json. Scheduler dispatch_attempt_count2
is not evidence of two scientific executions. EPA acceptance is unaffected.

### 2026-11-10 two adopted lower-only successors submitted

Following adoption of parallel workplan97, seq8[0.9875,0.9890625] was submitted once as t30917/node002, and independent seq14[0.91875,0.921875] as t30918/node003. New source/controller review and FIRST6 passed; each route retained fresh full-account/target/resource reconciliation, exclusive new installation and postinstall admission. Original tolerances, residual/boundary criteria,12physical/24logical CPUs,64GiB AS and82800s watchdog remain. Later task caches show running with process IDs, not original numerical acceptance. Upper children remain dependent on accepted real lower results and boundaries. Old tasks and failures are preserved, not replayed. See logs/stage1_v10k_two_lower_new_submit_independent_qualification_20261110_r1.json and logs/sensing_stage1ab_actual_parallel_execution_20261110_r2.json. Static17/18 and provisional-energy exclusion remain.

### 2026-11-11 original lower-child terminal disposition

t30917/node002 original scheduler and worker exit124 agree with watchdog_timeout at2026-11-11T08:15:23Z. Full small stdout945B records34221.0004s setup followed by solve_start; full stderr2343B records SIGTERM15 during residual-norm/Krylov operations. There is no final residual/count: computation is incomplete, not a completed residual rejection. The captured worker state RUNNING is inherited initial metadata; terminal status is terminated. Main and independent failure disposition pass; task and terminal observer are retired. See logs/stage1_v10k_t30917_watchdog_failure_disposition_20261111_r1.json.

t30918/node003 original scheduler/worker/solver/GNU exits are0. Seven original files50639B were first copied once viaGPU2; main and independent child acceptance pass for[0.91875,0.921875],43pairs,max residual2.4326998210639583e-9,endpoint gaps3.356613559368782e-5/1.540839276026329e-5 and real accepted-left gap6.881999737740063e-5. Publication=claim,canonical=stdout and original outer validation agree with the actual counted entry. Conditional postsolve count43 is not an independent inertia proof; expected_count remains null and historical modal adverse evidence is retained. See logs/stage1_v10k_t30918_scientific_child_acceptance_20261111_r1.json. This task/copy/child review is retired; upper-child, parent and global closure remain pending. No retries, new science, arrays, source reinstall or resource/tolerance changes occurred; static17/18 and global-energy exclusion remain.

### 2026-11-11 new seq14 cut prerequisite and seq8 source diagnosis

t30929/node006 completed the sole diagnostic-parent eigenvalue cut extraction; original exit/token0,2736B first copy and main/independent diagnostic acceptance agree. At0.921875, near-cut count is0, accepted lower max is0.9218595916072397 and diagnostic right neighbor0.9219279644261584, both outside1e-8. The candidate gap6.8372818919e-5 is not an observed new-child join or inertia proof. Failed parent remains diagnostic; upper count stays unknown, not87-43. Successful extraction/copy is retired. See logs/sensing_three_prerequisites_terminal_acceptance_20261111_r1.json.

The sole new installed-source query resolved the actual inner true-residual candidate work and lack of a demonstrated standard monitor call in the captured slice path. It does not establish the cause of all elapsed time, stagnation or completion ETA. No library/build/solve/backend/tolerance/time-limit change occurred; a new diagnostic numerical route needs a separate explicit decision. See logs/stage1_v10k_seq8_inner_convergence_source_disposition_20261111_r1.json. Static17/18 and global-energy exclusion remain.

### 2026-11-11 new seq14 upper submitted, first launch pre-exec timeout

New upper[0.921875,0.925] was uniquely submitted as t30933/allowed node002 after source/controller independent review, first3 binding tests0.087s/Python0, complete six-node account reconciliation and measured admission. The original receipt binds run seq14_upper2_09218750_09250000_r3_scheduleurm_20261111T124951Z, accepted t30918 lower and diagnostic-only t30929 cut; expected_count remains null, never87-43. New source members11018/7414/8518B, original12 physical/24 logical CPUs,64GiB AS,82800s watchdog and tolerance/residual rules are retained. Main and independent actual submission qualification pass only the submission chain.

At20:55+08 the readonly queue still showed queued, no started_at/PID/log_path and launch attempt1/3 SSH_PRE_EXEC_FAILED banner timeout. This is not numerical failure; the failed gateway is unobserved. No manual replay, reconnect, global dispatch, task/config change or scientific acceptance followed. Preserve the original task and inspect its existing state at the next ordinary opportunity. See logs/sensing_stage1ab_parallel_close_status_20261111_r1.json. Static17/18 and provisional global-energy exclusion remain.

### 2026-11-11 t30933 terminal metadata-interface failure before solver launch

The same task subsequently launched on node002 and the scheduler recorded exit1/backend completion1794402246. The original task log identifies KeyError:'scalar' at retained core.run_science line131 during receipt construction: the new binding has diagnostic_cut/historical_scalar but no required scalar.task_id. Solver command construction and Popen occur at153/157 and were not reached. This call-order conclusion is not an extra remote absence scan. Dependency byte verification had run; no new numerical solution or residual was produced. The earlier banner timeout is no longer the terminal cause.

Main and independent causal interpretation agree; see logs/stage1_v10k_t30933_failure_interpretation_20261111_r1.json and the retained task_log response it references. The earlier narrow review/three tests missed this actual receipt-field consumer. No source fix, test rerun or submission occurred in this status audit. Preserve the failed identity; a corrected actual interface and a focused real-call-path test precede any separately reviewed new continuation. Static17/18 and global-energy exclusion remain.

### 2026-11-12 seq14 actual interface corrected; new t30934 submitted

The user adopted the narrow next step. New20261112 sources supply scalar as the exact historical comparison t23151 while retaining separate diagnostic_cut t30929, accepted lower t30918 and all adverse reference evidence. Numerical functions and resources are unchanged. Independent source/controller review passes; all four new interface cases pass, including the actual unchanged run_science through mocked Popen. Three initial local TemporaryDirectory permission errors were retained and only those affected cases rerun with approved local access; no ACL or source change occurred.

One pinned GPU2 preparation completed16 requests with remote0/empty stderr: fresh target-family checks, the newly necessary t30933 original exit1/token, six-node account reconciliation, exclusive new three-member installation12109/7414/9108B and measured dependency/resource checks. node002 was selected with12 physical/24 logical CPUs, sampled selected-core busy0 and MemAvailable165747372KiB; the worker must reobserve and hold resources. Sole original-state Scheduleurm submission returned0 and task t30934, run seq14_upper2_interface_09218750_09250000_r3_scheduleurm_20261112T010743Z, interval[0.921875,0.925]. No global dispatch, environment change or old-task replay occurred. Original tolerance/residual/boundary/watchdog rules remain.

First readonly cached status at09:08+08 was queued, not runtime or scientific acceptance. Follow this identity only; original terminal publication and numerical/actual-boundary acceptance precede replacement-group reconciliation. Accepted prerequisites are not repeated and static17/18/global-energy exclusion remain. See logs/stage1_v10k_seq14_upper2_20261112_r1_actual_execution.json and its original dispatch receipt.

### 2026-11-12 t30934 completed and scientifically accepted as upper child only

Original scheduler/worker/solver/GNU exits0 agree, completed2026-11-12T11:45:09Z. One new reviewed GPU2 request/Python0 first-copied seven small originals59325B with initial byte comparison. Main and independent child acceptance pass:44pairs, max relative residual2.2627047580836978e-8 below1e-7, extrema0.9219279644261584/0.9249754428095376, endpoint gaps5.2964426158430555e-5/2.4557190462459744e-5 above1e-8 and actual accepted-left join6.837281891869385e-5. Canonical equals final stdout, publication equals claim, original outer all-record validation and actual new counted-entry GNU command agree. Optional inner validationFalse and inherited RUNNING metadata are not the terminal disposition.

The same-solve conditional count44 is not independent endpoint inertia and was not inferred by subtraction. Historical adverse modal evidence and t30933 remain preserved. t30934, its first-copy scope and child acceptance are retired; replacement-group/parent/full-spectrum reconciliation remains pending. No scientific array read, new validator, old acceptance repeat, submission or global-energy promotion occurred in this status turn. See logs/stage1_v10k_t30934_scientific_child_acceptance_20261112_r1.json and logs/stage1_v10k_t30934_child_independent_qualification_20261112_r1.json. Static17/18 remains unchanged.

### 2026-11-12 seq14 local unique-leaf ledger and authorized seq8 diagnostic preparation

The four accepted leaves19376/t23093/t30918/t30934 now form a main/independently accepted local scalar ledger for[0.9,0.925]:325pairs, numerator335.35414730955426 over15915.344416774478, fraction0.021071120958971973. Actual three joins and unique leaf order agree. Failed parents and nested totals are excluded from summation; old child validation and array reads were not repeated. Historical modal difference1.6428476135033065e-6 above1e-6 remains adverse, and no independent inertia completeness or global-energy promotion follows. See logs/stage1_v10k_seq14_unique_leaf_energy_independent_acceptance_20261112_r1.json.

The human separately authorized an independent bounded inner-progress environment and one diagnostic solve of[0.9875,0.9890625], with original precision/resources/watchdog. The new build bundle passed independent source/controller review and focused text/mock tests. It preserves the original convergence call, samples existing errors and entry/return times with bounded output, and leaves the previous environment untouched. Actual C compilation/import/library mapping and the downstream bound diagnostic solve are NOT_RUN. After the independent TAMU service admission timed out before CLI, all further remote actions stopped this run; the seq8 build was not installed or submitted. See logs/sensing_stage1ab_parallel_execution_20261112_r1.json. Static17/18 and provisional global-energy exclusion remain.

### 2026-11-13 seq8 software build submitted; original launch unresolved

The original reviewed new build worker/config was exclusively installed and fresh node004 admission confirmed11input/toolchain roles, load35.36, MemAvailable182086376KiB and192affinity CPUs. Sole Scheduleurm CLI/Python0 created t30950,4CPU/8GiB/7200s,retry0/no sync; independent new-submit qualification agrees. This is software-build submission only, not the authorized numerical diagnostic solve. Original environments, tolerance and watchdog remain unchanged.

The closing local queue retains t30950/node004 as launching with launch_ack_uncertain, no confirmed start or worker exit and no matched process/exit sentinel in its reported reconciliation. One bounded original log request returned /tmp/sched_t30950.log missing. Absence does not establish that the task never started; no replay, new identity, reinstallation or route change followed. All subsequent remote actions stopped this run. The next normal opportunity must reconcile the original task/node/token read-only before any downstream build acceptance or solver binding. See logs/sensing_webtris_localization_and_parallel_execution_20261113_r1.json and logs/seq8_progress_build_webtris_diagnostic_launch_hold_independent_qualification_20261113_r1.json. Static17/18 and global-energy exclusion remain.

### 2026-11-13 build failure resolved in scope; minimal declaration repair submitted

Current exact t30950 records establish node004/PID316063, start19:59:30+08 and original exit1 at19:59:54+08. The original collector obtained matching current exit/token and a bounded tail from the10179B log, selectedGPU2/remote0/empty stderr. Local Python2 reports the known build failure, not a transport/capture failure. The make compiler could not see struct timespec, clock_gettime or CLOCK_MONOTONIC in the new instrumentation prelude. No numerical solver ran. Multiple dispatch attempts and token changes remain in the audit, not relabeled as multiple scientific executions.

Under the current unfinished-work direction, a separately named exclusive source copy now declares _POSIX_C_SOURCE>=200809L before every include. This follows https://man7.org/linux/man-pages/man3/clock_gettime.3.html and https://man7.org/linux/man-pages/man7/feature_test_macros.7.html. All numerical calls, accepted true-residual source, monotonic clock, sample rules, original PETSc and4CPU/8GiB/7200s resources are unchanged; no global compiler flags, failed tree or old entry was modified. First3worker/4controller delta contracts and independent source review pass.

New16556B worker/2387B config were exclusively installed. Fresh node002 admission observed11ready source/tool roles,load39.56,MemAvailable180360504KiB and192affinity CPUs; sole CLI/Python0 submitted t30952, with retry0/no sync. Main and independent new-submit qualification pass. Initial local queued status is not build/import acceptance; follow only this new original task. The successful old failure collection and known exit1 do not prohibit this scoped new software repair, while any new failed/uncertain selected request still stops further actions. A numerical diagnostic solve remains unreleased pending actual new-library acceptance and its reviewed binding. See logs/stage1_v10k_seq8_inner_progress_posix_clock_build_20261113_r1_workorder.json and its new dispatch/independent records. Static17/18 and provisional energy exclusion remain.

The later exact local queue records t30952/node002/PID414006 as running since20:24:08+08, dispatch_attempt_count1, no launch uncertainty and no exit/backend completion. This confirms its start only; compilation/link/import acceptance and any numerical diagnostic remain pending. See logs/sensing_t30950_t30951_terminal_and_repaired_build_20261113_r1.json.

### 2026-11-13 t30952 compile, link and import accepted

The original t30952 worker ended on node002 at 20:29:51+08 with exit 0. The original collector matched the task's exit token and first copied the 4,313-byte complete summary, verifying the copied bytes. Both configure and make exited 0. The import process actually mapped the new POSIX-clock SLEPc 3.14.2 shared library and the unchanged PETSc 3.14.0 library; NumPy 2.1.3 loaded first and both true-residual interfaces were callable. Main and independent software acceptance passed. The build and first-copy scope are retired; t30950 and t30917 remain preserved. This result did not construct a scientific matrix or exercise the diagnostic hook, and it supplies no numerical acceptance. See logs/stage1_v10k_seq8_inner_progress_posix_clock_build_20261113_r1_software_acceptance.json and the corresponding independent acceptance.

### 2026-11-13 original single seq8 diagnostic submitted as t30953

After software acceptance, the separately named diagnostic was bound to the actual new library for [0.9875,0.9890625]. New focused worker and controller contracts and independent review passed, including scalar receipt construction, successful and censored paths, preservation of original history and no replay. The scalar stdout reader accepts the approved progress volume without increasing any retired observer or installer limit. The original numerical method, tol 1e-9, residual limit 1e-7, boundary exclusion 1e-8, 82800s watchdog, 24 logical/12 physical placement and 64GiB virtual protection are unchanged.

Fresh six-node account checks, exact t30917 historical occupancy, exclusive three-member source installation and postinstall checks passed via GPU2. Node003 admitted the measured resources (MemAvailable 180041732 KiB), with worker-side readmission still required. The sole Scheduleurm command returned exit 0 and produced t30953, node003 only, 12 scheduler CPUs/65536 MiB, no retry or result-directory sync. The first exact queue capture was queued at 21:38:32+08, not a confirmed start. Neither t30952 nor t30917 was replayed. See logs/stage1_v10k_seq8_inner_progress_diagnostic_20261113_r1.dispatch.receipt.json. No solver timing, residual, count, child acceptance or upper release is inferred from submission.

At 21:39:28+08 the exact queue still showed queued, no node assignment/start/PID/exit, dispatch_attempt_count=1 and a no-fit reason reporting node003=DOWN. This was the scheduler's placement/availability report, not proof of a physical node failure or a worker failure. The original admitted-node set and sole task were retained without manual dispatch, reroute or resubmission.

### 2026-11-14 t30953 terminal watchdog and bounded diagnostic

The original task started on node003 at 21:47:10+08 on November 13 and terminated at 20:47:28+08 on November 14. The one bounded original readback matched the scheduler token, worker exit 124/watchdog_timeout and solver return -15; no publication was present. It confirmed the actual new SLEPc and original PETSc mapping and the runtime true-residual marker. The sole task and its terminal readback are retired. This is an incomplete eigensolve, not a final residual rejection.

Setup took 30473.56 s (8.46 h); the solve then ran about 52268 s (14.52 h) to termination. Through the last sampled return at approximately 52000 s after solve entry, 796 timed calls had completed, totaling 10149.10 s (2.82 h, about 19.5% of that observation window); the longest recorded completed call was 35.39 s. There are 149 matched sampled entry/return pairs and no unmatched sampled call; 268 s between the last sampled return and termination remain unaccounted at this sampling resolution. Internal counts are not accepted eigenpair counts. The original bounded stack contains STApply/BVMatLanczos but does not apportion time in those routines. No final child, dependent upper interval or global energy was accepted. See logs/stage1_v10k_t30953_watchdog_diagnostic_disposition_20261114_r1.json; the original stdout remains server-side.

### 2026-11-17 small-reference metadata: partial facts and query-environment correction

The sole new metadata request reached node003 through GPU2 with UID1004/GID1008. Its retained result contains the complete MatGetInertia wrapper (original matrix.c lines8543–8555); no explicit PETSc logging-event begin/end occurs in that wrapper. Backend timing is not inferred. The separate import child failed before PETSc loading because this new query omitted the PYTHONPATH explicitly used by accepted t30952. Remote return2 and local Python1 describe our query-environment omission, not a transport, build or numerical failure. No matrix or solver was run; the original request and its Result are preserved and will not be replayed.

See logs/stage1_v10k_seq8_reference_remaining_api_disposition_20261117_r1.json. A new Log-only query is locally prepared with the original explicit package path and accepted runtime/library bindings, without rereading the now-observed inertia body. Root narrow review and two new source-to-child-environment contracts passed (Python0,0.007s,chunk c564ad); it was not remotely executed. All later remote actions stopped this execution run. The 255-dimensional,32-mode reference and any new long solve remain unexecuted; static17/18 and global-energy exclusion are unchanged.

### 2026-11-17 corrected single Log metadata request completed

Under the next explicit continuation, the new Log-only request completed once through GPU2/node003, UID1004/GID1008, with local, remote and child exit0 and empty stderr. The observed Python and petsc4py extension used the original slepc314-current package path and mapped the unchanged PETSc3.14.0 library. Actual callable metadata covers Log.Event/Stage/begin/getTime, LogEvent.begin/end/getActive/getPerfInfo(stage=None), and LogStage.getActive. See logs/stage1_v10k_seq8_reference_log_binding_20261117_r1.observed.json and the retained Result; chunk1f851a.

The new software query is complete and retired. No event or matrix was constructed, no source modified, no inertia body reread, and no build or solve performed. Registered event names and runtime statistics/flush semantics still need the fixed small reference; metadata availability does not establish phase timing, convergence or spectral acceptance. Original failure evidence, static17/18 and global-energy exclusion remain.
