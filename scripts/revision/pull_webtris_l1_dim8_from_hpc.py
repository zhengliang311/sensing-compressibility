"""Pull WebTRIS dim=8 Stage 2 outputs from the HPC workspace via GPU2."""

from __future__ import annotations

import argparse
import os
import posixpath
import sys
from pathlib import Path

from deploy_stage2_masked_st_transformer_unified_to_hpc import REPO_ROOT, connect_client, env_secret, run


REMOTE_ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris"
def pull_file(sftp, rel: str, remote_root: str, log_tag: str) -> None:
    remote = posixpath.join(remote_root, rel)
    local_rel = rel
    if rel.startswith("logs/"):
        local_rel = f"logs/{log_tag}/" + rel.split("/", 1)[1]
    local = REPO_ROOT / local_rel
    local.parent.mkdir(parents=True, exist_ok=True)
    sftp.get(remote, str(local))
    print(f"pulled {rel} -> {local.relative_to(REPO_ROOT)} size={local.stat().st_size}", flush=True)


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
    parser.add_argument("--remote-root", default=REMOTE_ROOT)
    parser.add_argument("--scale-id", default="webtris_major_motorways_L1")
    parser.add_argument("--out-tag", default="webtris_l1_dim8")
    parser.add_argument("--out-stem", default="stage2_masked_st_transformer_webtris_l1_dim8")
    parser.add_argument("--job-id", default="18572")
    parser.add_argument("--include-checkpoints", action="store_true")
    args = parser.parse_args()

    gpu2_password = env_secret(args.gateway_password_env)
    hpc_password = env_secret(args.hpc_password_env)
    gateway = connect_client(args.gateway_host, args.gateway_port, args.gateway_user, gpu2_password)
    try:
        sock = gateway.get_transport().open_channel(
            "direct-tcpip",
            (args.hpc_host, args.hpc_port),
            ("127.0.0.1", 0),
        )
        hpc = connect_client(args.hpc_host, args.hpc_port, args.hpc_user, hpc_password, sock=sock)
        try:
            files = [
                f"figures/revision/stage2_masked_st_transformer/{args.out_stem}.csv",
                f"figures/revision/stage2_masked_st_transformer/shards/{args.out_tag}__true_none.csv",
                f"figures/revision/stage2_masked_st_transformer/shards/{args.out_tag}__spectral_only.csv",
                f"figures/revision/stage2_masked_st_transformer/shards/{args.out_tag}__stage1_graph.csv",
                f"logs/stage2_masked_st_transformer_{args.out_tag}__true_none.log",
                f"logs/stage2_masked_st_transformer_{args.out_tag}__spectral_only.log",
                f"logs/stage2_masked_st_transformer_{args.out_tag}__stage1_graph.log",
                f"logs/slurm_scomp_{args.out_tag}_{args.job_id}.out",
            ]
            find_selection = (
                f"cd {args.remote_root!r} && "
                "find figures/revision/stage2_stage1_guided/selection_checkpoints "
                "figures/revision/stage2_masked_st_transformer/selection_checkpoints "
                f"-maxdepth 1 -type f -name '*{args.scale_id}*.npz' -printf '%p\\n' | sed 's#^./##'"
            )
            selection_out = run(hpc, find_selection, timeout=120, check=False)
            for line in selection_out.splitlines():
                line = line.strip()
                if line and line not in files:
                    files.append(line)
            if args.include_checkpoints:
                cmd = (
                    f"cd {args.remote_root!r} && "
                    "find figures/revision/stage2_masked_st_transformer/model_checkpoints "
                    f"-type f \\( -name '*{args.scale_id}*node8*.pt' -o -name '*{args.scale_id}*node0*.pt' \\) "
                    "-printf '%p\\n' | sed 's#^./##'"
                )
                out = run(hpc, cmd, timeout=120, check=False)
                for line in out.splitlines():
                    line = line.strip()
                    if line and line not in files:
                        files.append(line)
            sftp = hpc.open_sftp()
            try:
                for rel in files:
                    pull_file(sftp, rel, args.remote_root, args.out_tag)
            finally:
                sftp.close()
        finally:
            hpc.close()
    finally:
        gateway.close()


if __name__ == "__main__":
    sys.exit(main())
