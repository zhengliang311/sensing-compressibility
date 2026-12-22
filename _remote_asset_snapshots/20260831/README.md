# Remote provenance snapshots

Recovered non-overwriting on 2026-08-31 for provenance review. Nothing below is automatically promoted into current code or configuration.

## Train-only registries

The US and EU files have the same remote relative path but different content and coverage. They must remain source-isolated and must not overwrite or be silently merged into the current registry.

| Snapshot | Origin root | Rows | SHA-256 |
|---|---|---:|---|
| `hpc_us/configs/stage2_train_only_systems_registry.csv` | `/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007` | 9 | `1f0d08a466f1e3c5790d18dab4cb16b9db688d7bbe6955a64f248b4dd23df05e` |
| `hpc_eu/configs/stage2_train_only_systems_registry.csv` | `/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris` | 9 | `4925ad67f976c2fbd1cd8a5a6ee4d11bfb3408a93c7396d6315b68cd3ea9d05d` |

The `cache_path` values in each snapshot are relative to its originating root. Future 18-scale work must resolve US and EU assets against the correct shared root and verify the registered file identity from the allocated Slurm node.

## Critical Stage 1 source provenance

| Snapshot | Origin root | Bytes | SHA-256 |
|---|---|---:|---|
| `hpc_us/scripts/revision/launch_stage1_slepc_slice_node007.sh.pre-fcaf978` | `/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007` | 1,925 | `39a78cf1ee39dc7f7e20eced737e14ed7bfe2cbd8a824473c4a442b36435d18a` |
| `hpc_us/scripts/revision/stage1_slepc_spectrum_slice.py.pre-fcaf978` | `/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007` | 12,064 | `115c86990b4cfb6e47c2a263434a846b11b6883a74028cba489aff1f5febcf28` |
| `hpc_eu/scripts/revision/launch_stage1_webtris_l2_node007.sbatch` | `/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris` | 1,319 | `faa7f0483a73a26494d0a470a06c0476cedeb9dffc95c0f8a7b4c77a10f932c2` |

The two `pre-fcaf978` files preserve the execution lineage of retained historical V10k slices. The WebTRIS launcher preserves the lineage of a reusable Stage 1 asset. They are read-only source snapshots, not approved current launchers.

Six additional remote-only Stage 2 diagnostic and scheduling wrappers remain on HPC as provenance-only assets because they predate the unified train-only Stage 2 design and do not block current execution.
