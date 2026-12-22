"""Upload the latest unified pipeline scripts and docs to the HPC workspace.

This intentionally skips large caches and experiment results. Use the specific
deployment scripts when a run also needs cache transfer.
"""

from __future__ import annotations

import argparse
import shlex
import sys

from deploy_stage2_masked_st_transformer_unified_to_hpc import (
    REPO_ROOT,
    connect_client,
    env_secret,
    run,
    upload_file,
    upload_tree,
)

PIPELINE_FILES = [
    "configs/fullscale_systems_registry.csv",
    "docs/fullscale_unified_stage1_to_stage2_pipeline.md",
    "docs/webtris_12week_execution_log.md",
    "docs/eea_pm25_execution_log.md",
    "docs/nonlinear_stage2_reconstruction_execution_manual.md",
    "docs/l5_stage1_guided_stage2_execution_manual.md",
    "scripts/revision/webtris_12week_cache.py",
    "scripts/revision/eea_pm25_hourly_cache.py",
    "scripts/revision/run_eea_hourly_pipeline.py",
    "scripts/revision/epa_pm25_hourly_cache.py",
    "scripts/revision/run_epa_hourly_pipeline.py",
    "scripts/revision/launch_epa_hourly_pm25_node007.sh",
    "scripts/revision/build_epa_hourly_paper_ready.py",
    "scripts/revision/stage1_fullscale_sweep.py",
    "scripts/revision/merge_stage1_parseval_shards.py",
    "scripts/revision/stage1_parseval_continuation.py",
    "scripts/revision/plan_stage1_parseval_continuation.py",
    "scripts/revision/launch_stage1_parseval_v2_continuation_node007.sh",
    "scripts/revision/stage1_slepc_spectrum_slice.py",
    "scripts/revision/merge_stage1_slepc_slices.py",
    "scripts/revision/launch_stage1_slepc_slice_node007.sh",
    "scripts/revision/validate_stage1_solver_equivalence.py",
    "scripts/revision/launch_stage1_solver_validation_node007.sh",
    "scripts/revision/stage1_l5_ablation.py",
    "scripts/revision/stage1_l5_temporal_block_ablation.py",
    "scripts/revision/stage2_temporal_split.py",
    "scripts/revision/stage2_stage1_guided.py",
    "scripts/revision/stage2_graph_regularized_reconstruction.py",
    "scripts/revision/stage2_train_only_prior.py",
    "scripts/revision/run_stage2_train_only_prior_pipeline.py",
    "scripts/revision/verify_submission_evidence_contract.py",
    "scripts/revision/launch_stage2_train_only_prior_node007.sh",
    "scripts/revision/launch_stage1_parseval_v2_scale_node007.sh",
    "scripts/revision/launch_stage1_l5_parseval_v2_scale_node007.sh",
    "scripts/revision/stage2_hybrid_graph_reconstruction.py",
    "scripts/revision/stage2_masked_st_transformer.py",
    "scripts/revision/stage2_metric_distribution_audit.py",
    "scripts/revision/validate_screened_mi_equivalence.py",
    "scripts/revision/run_stage2_masked_st_transformer_unified_batch.py",
    "scripts/revision/run_stage2_submission_18scale_batch.py",
    "scripts/revision/run_stage2_fullscale_batch.py",
    "scripts/revision/deploy_stage2_masked_st_transformer_unified_to_hpc.py",
    "scripts/revision/deploy_stage2_masked_st_transformer_webtris_to_hpc.py",
    "scripts/revision/deploy_stage2_masked_st_transformer_webtris_l1_to_hpc.py",
    "scripts/revision/audit_webtris_hpc_files.py",
    "scripts/revision/upload_unified_pipeline_to_hpc.py",
    "scripts/revision/transfer_eea_data_gpu2_to_hpc.py",
    "scripts/revision/launch_eea_hourly_cache_node007.sh",
    "scripts/revision/launch_stage2_masked_st_transformer_unified_node007.sh",
    "scripts/revision/launch_stage2_masked_st_transformer_webtris_node007.sh",
    "scripts/revision/launch_stage2_masked_st_transformer_webtris_l1_node007.sh",
]

DEFAULT_REMOTE_ROOT = (
    "/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris"
)
DEFAULT_PYTHON_BIN = (
    "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
)

PYTHON_CHECK_FILES = [
    "scripts/revision/stage1_fullscale_sweep.py",
    "scripts/revision/merge_stage1_parseval_shards.py",
    "scripts/revision/stage1_parseval_continuation.py",
    "scripts/revision/plan_stage1_parseval_continuation.py",
    "scripts/revision/stage1_slepc_spectrum_slice.py",
    "scripts/revision/merge_stage1_slepc_slices.py",
    "scripts/revision/validate_stage1_solver_equivalence.py",
    "scripts/revision/stage2_graph_regularized_reconstruction.py",
    "scripts/revision/stage2_masked_st_transformer.py",
    "scripts/revision/run_stage2_submission_18scale_batch.py",
    "scripts/revision/stage2_train_only_prior.py",
    "scripts/revision/run_stage2_train_only_prior_pipeline.py",
    "scripts/revision/verify_submission_evidence_contract.py",
    "scripts/revision/stage2_metric_distribution_audit.py",
    "scripts/revision/webtris_12week_cache.py",
    "scripts/revision/eea_pm25_hourly_cache.py",
    "scripts/revision/run_eea_hourly_pipeline.py",
    "scripts/revision/epa_pm25_hourly_cache.py",
    "scripts/revision/run_epa_hourly_pipeline.py",
    "scripts/revision/build_epa_hourly_paper_ready.py",
]

SHELL_CHECK_FILES = [
    "scripts/revision/launch_stage1_slepc_slice_node007.sh",
    "scripts/revision/launch_stage1_parseval_v2_continuation_node007.sh",
    "scripts/revision/launch_stage1_solver_validation_node007.sh",
    "scripts/revision/launch_stage2_masked_st_transformer_webtris_node007.sh",
    "scripts/revision/launch_stage2_masked_st_transformer_unified_node007.sh",
    "scripts/revision/launch_epa_hourly_pm25_node007.sh",
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway-host", default="tf290q6n.zjz-service.cn")
    parser.add_argument("--gateway-port", type=int, default=23035)
    parser.add_argument("--gateway-user", default="erzhu419")
    parser.add_argument("--gateway-password-env", default="GPU2_PASSWORD")
    parser.add_argument("--hpc-host", default="202.197.46.16")
    parser.add_argument("--hpc-port", type=int, default=22)
    parser.add_argument("--hpc-user", default="zhengliang01")
    parser.add_argument("--hpc-password-env", default="HPC_PASSWORD")
    parser.add_argument("--remote-root", default=DEFAULT_REMOTE_ROOT)
    parser.add_argument("--python-bin", default=DEFAULT_PYTHON_BIN)
    args = parser.parse_args()

    gpu2_password = env_secret(args.gateway_password_env)
    hpc_password = env_secret(args.hpc_password_env)
    gateway = connect_client(
        args.gateway_host, args.gateway_port, args.gateway_user, gpu2_password
    )
    try:
        sock = gateway.get_transport().open_channel(
            "direct-tcpip",
            (args.hpc_host, args.hpc_port),
            ("127.0.0.1", 0),
        )
        hpc = connect_client(
            args.hpc_host, args.hpc_port, args.hpc_user, hpc_password, sock=sock
        )
        try:
            remote_setup_command = (
                f"mkdir -p {shlex.quote(args.remote_root)} "
                f"&& cd {shlex.quote(args.remote_root)} && pwd"
            )
            remote_root = (
                run(hpc, remote_setup_command, check=True).strip().splitlines()[-1]
            )
            print(f"remote_root={remote_root}", flush=True)
            sftp = hpc.open_sftp()
            try:
                uploaded, skipped = upload_tree(
                    sftp, REPO_ROOT, remote_root, "sensingcompress"
                )
                print(
                    f"uploaded sensingcompress files={uploaded} skipped={skipped}",
                    flush=True,
                )
                for rel in PIPELINE_FILES:
                    chmod = 0o755 if rel.endswith(".sh") else None
                    changed = upload_file(
                        sftp, REPO_ROOT, remote_root, rel, force=True, chmod=chmod
                    )
                    print(
                        f"upload {'changed' if changed else 'same'} {rel}", flush=True
                    )
            finally:
                sftp.close()
            py = shlex.quote(args.python_bin)
            compile_command = f"{py} -m py_compile " + " ".join(
                shlex.quote(path) for path in PYTHON_CHECK_FILES
            )
            shell_check_command = " && ".join(
                f"bash -n {shlex.quote(path)}" for path in SHELL_CHECK_FILES
            )
            print(
                run(
                    hpc,
                    f"cd {shlex.quote(remote_root)} && {compile_command}",
                    timeout=120,
                    check=False,
                ),
                flush=True,
            )
            print(
                run(
                    hpc,
                    f"cd {shlex.quote(remote_root)} && {shell_check_command}",
                    timeout=120,
                    check=False,
                ),
                flush=True,
            )
        finally:
            hpc.close()
    finally:
        gateway.close()


if __name__ == "__main__":
    sys.exit(main())
