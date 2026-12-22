"""Run a diagnostic shell command on the GPU2 gateway."""

from __future__ import annotations

import argparse
import os
import sys

from deploy_stage2_masked_st_transformer_unified_to_hpc import connect_client, env_secret, run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cmd", default=None)
    parser.add_argument("--cmd-env", default=None, help="Read the remote command from this environment variable.")
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--gateway-host", default="tf290q6n.zjz-service.cn")
    parser.add_argument("--gateway-port", type=int, default=23035)
    parser.add_argument("--gateway-user", default="erzhu419")
    parser.add_argument("--gateway-password-env", default="GPU2_PASSWORD")
    args = parser.parse_args()
    if args.cmd_env:
        args.cmd = os.environ.get(args.cmd_env)
    if not args.cmd:
        parser.error("--cmd or --cmd-env is required")

    gpu2_password = env_secret(args.gateway_password_env)
    gateway = connect_client(args.gateway_host, args.gateway_port, args.gateway_user, gpu2_password)
    try:
        print(run(gateway, args.cmd, timeout=args.timeout, check=False), flush=True)
    finally:
        gateway.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
