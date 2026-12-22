"""Probe candidate Python environments on GPU2 for WebTRIS cache dependencies."""

from __future__ import annotations

import argparse
import shlex
import sys

from deploy_stage2_masked_st_transformer_unified_to_hpc import connect_client, env_secret, run


DEFAULT_PYTHONS = [
    "/home/erzhu419/miniconda3/bin/python",
    "/home/erzhu419/resac_tools/miniconda3/bin/python",
    "/home/erzhu419/resac_envs/resac-jax-535-py310-final/bin/python",
    "/home/erzhu419/resac_envs/resac-jax-535-py310/bin/python",
    "/home/erzhu419/.conda/envs/resac-jax/bin/python",
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway-host", default="tf290q6n.zjz-service.cn")
    parser.add_argument("--gateway-port", type=int, default=23035)
    parser.add_argument("--gateway-user", default="erzhu419")
    parser.add_argument("--gateway-password-env", default="GPU2_PASSWORD")
    args = parser.parse_args()

    gpu2_password = env_secret(args.gateway_password_env)
    gateway = connect_client(args.gateway_host, args.gateway_port, args.gateway_user, gpu2_password)
    try:
        print(run(gateway, "hostname; whoami; date '+%F %T %Z'", timeout=60, check=False), flush=True)
        probe = (
            "import importlib\n"
            "mods=['numpy','pandas','scipy','sklearn','joblib','tqdm']\n"
            "for m in mods:\n"
            "    try:\n"
            "        mod=importlib.import_module(m)\n"
            "        print(m, 'OK', getattr(mod, '__version__', 'unknown'))\n"
            "    except Exception as e:\n"
            "        print(m, 'MISSING', repr(e))\n"
        )
        for py in DEFAULT_PYTHONS:
            print(f"## {py}", flush=True)
            cmd = f"if [ -x {shlex.quote(py)} ]; then {shlex.quote(py)} - <<'PY'\n{probe}PY\nelse echo MISSING_PYTHON; fi"
            print(run(gateway, cmd, timeout=120, check=False), flush=True)
    finally:
        gateway.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
