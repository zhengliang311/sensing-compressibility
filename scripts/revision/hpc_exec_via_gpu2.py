"""Run a diagnostic command on the HPC login or an approved compute node via GPU2."""

from __future__ import annotations

import argparse
import os
import shlex
import sys

from deploy_stage2_masked_st_transformer_unified_to_hpc import connect_client, env_secret


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cmd", default=None)
    parser.add_argument(
        "--cmd-env", default=None, help="Read the remote command from this environment variable."
    )
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--gateway-host", default="tf290q6n.zjz-service.cn")
    parser.add_argument("--gateway-port", type=int, default=23035)
    parser.add_argument("--gateway-user", default="erzhu419")
    parser.add_argument("--gateway-password-env", default="GPU2_PASSWORD")
    parser.add_argument("--hpc-host", default="202.197.46.16")
    parser.add_argument("--hpc-port", type=int, default=22)
    parser.add_argument(
        "--compute-node",
        choices=[f"node{index:03d}" for index in range(1, 8)],
        default=None,
        help="Run on this compute node through the HPC login tunnel instead of on the login node.",
    )
    parser.add_argument("--hpc-user", default="zhengliang01")
    parser.add_argument("--hpc-password-env", default="HPC_PASSWORD")
    args = parser.parse_args()
    if args.cmd_env:
        args.cmd = os.environ.get(args.cmd_env)
    if not args.cmd:
        parser.error("--cmd or --cmd-env is required")

    gpu2_password = env_secret(args.gateway_password_env)
    hpc_password = env_secret(args.hpc_password_env)
    gateway = connect_client(args.gateway_host, args.gateway_port, args.gateway_user, gpu2_password)
    try:
        hpc_sock = gateway.get_transport().open_channel(
            "direct-tcpip",
            (args.hpc_host, args.hpc_port),
            ("127.0.0.1", 0),
        )
        hpc = connect_client(
            args.hpc_host, args.hpc_port, args.hpc_user, hpc_password, sock=hpc_sock
        )
        try:
            target_command = args.cmd
            if args.compute_node:
                remote_command = (
                    "runuser -u "
                    + shlex.quote(args.hpc_user)
                    + " -- bash -lc "
                    + shlex.quote(args.cmd)
                )
                target_command = (
                    "sudo -n /usr/bin/ssh "
                    + shlex.quote(args.compute_node)
                    + " "
                    + shlex.quote(remote_command)
                )
            _stdin, stdout, stderr = hpc.exec_command(
                target_command,
                timeout=args.timeout,
            )
            output = stdout.read().decode("utf-8", "replace")
            error = stderr.read().decode("utf-8", "replace")
            return_code = stdout.channel.recv_exit_status()
            if output:
                print(output, end="" if output.endswith("\n") else "\n", flush=True)
            if error:
                print(
                    error,
                    end="" if error.endswith("\n") else "\n",
                    file=sys.stderr,
                    flush=True,
                )
        finally:
            hpc.close()
    finally:
        gateway.close()
    return return_code


if __name__ == "__main__":
    sys.exit(main())
