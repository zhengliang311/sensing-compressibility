# PeMS L1 retained Transformer: GPU namespace interface

Preparation only. This note specifies the missing interface, not an executable
binding, future work order, allocation request or scientific result. The existing
retained worker and metadata handoff remain unchanged.

## Three distinct inputs

1. Regular source, runtime and retained-input files use the existing explicit
   `FileIdentity` interface. The runtime closure must include the dedicated
   Python/Torch/CUDA files and the actually required host driver libraries at
   their reviewed virtual load paths. Version strings alone do not establish
   that closure; no directory-wide runtime or host-root mount is substituted.
2. GPU character devices require separate observed path, device/inode,
   character-device major/minor, ownership and permission records. These are
   allocation-local observations, not regular-file payloads or file hashes.
   The observed set must identify the single assigned GPU and its required
   shared driver devices without exposing other GPUs or the entire host `/dev`.
   Access must work as UID1004/GID1008 with supplementary groups empty; the
   controller must not repair access by changing device permissions or groups.
3. The compute process's inherited Slurm GPU visibility and its relationship to
   the assigned device set must be retained exactly. Logical CUDA index zero is
   not a physical-device path. Slurm can renumber a physical GPU inside the job's
   device constraint, so the controller must not derive `/dev/nvidiaN` from
   `CUDA_VISIBLE_DEVICES` or replace the inherited value. See
   [Slurm GPU management](https://slurm.schedmd.com/gres.html#GPU_Management).

## Required integration

The new node007 controller must keep the existing root/Slurm guard, private
namespace, chroot, inherited-FD closure, UID/GID and irreversible capability
drop. Regular files remain read-only. Character devices need a distinct mounting
operation: the existing regular-file opener rejects them and `MS_NODEV` prevents
their use. Required GPU device and driver-library visibility are separate
components; [NVIDIA's runtime documentation](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/docker-specialized.html#driver-capabilities)
describes this separation but does not establish node007's actual closure or
authorize installing or using that toolkit here.

Any CUDA-required auxiliary filesystem paths must be explicitly identified and
reviewed; do not add broad `/proc`, `/sys` or host-directory mounts to compensate
for an incomplete runtime. Forbidden scientific paths must remain unreadable
after the privilege drop, immediately before direct execution in that same
namespace. A separate mechanism proof followed by an ordinary worker is not
the integrated execution route.

## Remaining facts and next step

Actual allocation-local device mapping, post-drop access, complete driver/runtime
closure and administrator-confirmed allocation-local bootstrap authority are
unprovided. No GPU opener or mount implementation is released by this note.
After those facts are available, implement the distinct controller and review
only its new contracts, including unchanged visibility, assigned-device access,
forbidden-path denial and failed-child publication. Frozen validation selection,
reviewed release-child exit/input binding and one-shot future scheduling remain
required. No scientific worker, runtime probe, namespace or submission was run.
