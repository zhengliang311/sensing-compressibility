"""Prepared software-only identity observer; its route has not been submitted.

A future observation records exact versions, not scientific or production review.
The caller must supply a new run directory outside the runtime and source trees.
"""

import argparse
import json
import os
from pathlib import Path
import socket
import sys

from scripts.revision import hpc_compute_guard


EXPECTED_PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
CPU_NODES = frozenset(f"node{index:03d}" for index in range(1, 7))
REPORT_NAME = "runtime_identity.json"


def _load_numpy():
    import numpy
    return numpy


def run(run_dir):
    """Observe software identity only after the required compute/account checks."""
    node = hpc_compute_guard.assert_slurm_compute_context()
    host = socket.gethostname().split(".", 1)[0].lower()
    if node not in CPU_NODES or host != node:
        raise ValueError("matching CPU host node001-node006 required")
    if not hasattr(os, "getuid") or not hasattr(os, "getgid"):
        raise ValueError("UID1004/GID1008 required")
    uid, gid = os.getuid(), os.getgid()
    if (uid, gid) != (1004, 1008):
        raise ValueError("UID1004/GID1008 required")
    if sys.executable != EXPECTED_PYTHON:
        raise ValueError("the fixed scomp-py310 Python executable is required")

    destination = Path(run_dir)
    if not destination.is_absolute():
        raise ValueError("explicit absolute new run directory required")
    destination = destination.resolve()
    source = Path(__file__).resolve().parents[2]
    runtime = Path(EXPECTED_PYTHON).parent.parent.resolve()
    if destination.is_relative_to(source) or destination.is_relative_to(runtime):
        raise ValueError("software-only run directory must be outside source and runtime")
    if destination.exists():
        raise FileExistsError("a new software-only run directory is required")
    if not destination.parent.is_dir():
        raise ValueError("the explicit run directory parent must already exist")

    numpy = _load_numpy()
    report = dict(
        schema="stage1_v10k_parent_runtime_identity_20261007",
        state="SOFTWARE_IDENTITY_OBSERVED_NOT_REVIEWED",
        scope="software_identity_only",
        python_executable=sys.executable,
        sys_version=sys.version,
        numpy_version=numpy.__version__,
        compute_node=node,
        uid=uid,
        gid=gid,
        slurm_job_id=os.environ["SLURM_JOB_ID"].strip(),
        source_snapshot=str(source),
    )
    destination.mkdir()
    with (destination / REPORT_NAME).open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", required=True)
    args = parser.parse_args(argv)
    print(json.dumps(run(args.run_dir), sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
