"""Install missing Python packages in the HPC conda environment via GPU2."""

from __future__ import annotations

import argparse
import shlex
import sys

from deploy_stage2_masked_st_transformer_unified_to_hpc import connect_client, env_secret, run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packages", nargs="+")
    parser.add_argument("--gateway-host", default="tf290q6n.zjz-service.cn")
    parser.add_argument("--gateway-port", type=int, default=23035)
    parser.add_argument("--gateway-user", default="erzhu419")
    parser.add_argument("--gateway-password-env", default="GPU2_PASSWORD")
    parser.add_argument("--hpc-host", default="202.197.46.16")
    parser.add_argument("--hpc-port", type=int, default=22)
    parser.add_argument("--hpc-user", default="zhengliang01")
    parser.add_argument("--hpc-password-env", default="HPC_PASSWORD")
    parser.add_argument("--python-bin", default="/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
    parser.add_argument("--index-url", default="")
    parser.add_argument(
        "--trusted-host",
        action="append",
        default=["pypi.org", "files.pythonhosted.org", "pypi.python.org"],
    )
    args = parser.parse_args()

    gpu2_password = env_secret(args.gateway_password_env)
    hpc_password = env_secret(args.hpc_password_env)
    gateway = connect_client(args.gateway_host, args.gateway_port, args.gateway_user, gpu2_password)
    try:
        hpc_sock = gateway.get_transport().open_channel(
            "direct-tcpip",
            (args.hpc_host, args.hpc_port),
            ("127.0.0.1", 0),
        )
        hpc = connect_client(args.hpc_host, args.hpc_port, args.hpc_user, hpc_password, sock=hpc_sock)
        try:
            pip_options: list[str] = ["--no-cache-dir"]
            if args.index_url:
                pip_options.extend(["--index-url", shlex.quote(args.index_url)])
            for host in args.trusted_host:
                pip_options.extend(["--trusted-host", shlex.quote(host)])
            packages = " ".join(shlex.quote(pkg) for pkg in args.packages)
            options = " ".join(pip_options)
            cmd = f"""
set -e
{shlex.quote(args.python_bin)} -m pip install {options} {packages}
{shlex.quote(args.python_bin)} - <<'PY'
import importlib
for name in {args.packages!r}:
    mod = importlib.import_module(name.split('==')[0].split('>=')[0].split('<=')[0].replace('-', '_'))
    print(name, 'OK', getattr(mod, '__version__', 'unknown'))
PY
"""
            print(run(hpc, cmd, timeout=1800, check=True), flush=True)
        finally:
            hpc.close()
    finally:
        gateway.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
