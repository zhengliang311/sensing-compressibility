"""Prepared Slurm adapter for the fixed parent file worker; not submitted or run.

Allocation, admission, installed-source binding and once-only dispatch remain
pending. This adapter neither grants scientific acceptance nor changes reports.
"""

import argparse
import json
import os
from pathlib import Path

from scripts.revision import hpc_compute_guard


def fixed_worker():
    from scripts.revision import stage1_v10k_postpilot_parent_file_worker_20261007
    return stage1_v10k_postpilot_parent_file_worker_20261007


def run(binding_path):
    """Guard before reading a real reviewed binding or loading the fixed worker."""
    node = hpc_compute_guard.assert_slurm_compute_context()
    if node not in {f"node{i:03d}" for i in range(1, 7)}:
        raise ValueError("CPU node001-node006 required")
    if not hasattr(os, "getuid") or os.getuid() != 1004 or os.getgid() != 1008:
        raise ValueError("UID1004/GID1008 required before binding or NumPy loads")
    body = Path(binding_path).read_bytes()
    if not 0 < len(body) <= 65536:
        raise ValueError("small explicit binding required")
    binding = json.loads(body)
    if not isinstance(binding, dict) or binding.get("reviewed") is not True:
        raise ValueError("reviewed production binding required; preparation candidate remains held")
    return fixed_worker().run(binding)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binding", required=True)
    args = parser.parse_args(argv)
    report = run(args.binding)
    print(json.dumps(report, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
