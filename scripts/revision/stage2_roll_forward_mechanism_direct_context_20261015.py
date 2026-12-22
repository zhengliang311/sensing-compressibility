"""Bind two new training-only mechanism tasks to actual scheduler CPU resources.

The installed scientific snapshot is immutable and is imported in place only
after this fixed direct context is satisfied.  Admission values must come from
a fresh reviewed account/node observation; this entry neither discovers spare
capacity nor supplies missing observations.  No scientific arrays are read by
the context guard itself.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import re
import signal
import socket
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

FORMAL_ROOT = Path(
    "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2"
)
SCIENTIFIC_SNAPSHOT = FORMAL_ROOT / "code_snapshots/stage2_roll_forward_mechanism_20261015_r1"
CONTROL_SNAPSHOT = (
    FORMAL_ROOT / "code_snapshots/stage2_roll_forward_mechanism_direct_context_20261015_r2"
)
RESOURCE_ROOT = Path(
    "/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/.direct_locks/resources"
)
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
WORKER_REL = "scripts/revision/stage2_roll_forward_mechanism.py"
CONTROL_REL = "scripts/revision/stage2_roll_forward_mechanism_direct_context_20261015.py"
NODES = {"pems": "node004", "simbench": "node006"}
SCHEMA = "stage2_roll_forward_mechanism_direct_admission_v2"
MEMORY_BYTES = 8 * 1024**3
BATCH_LOGICAL_CPUS = 4
WALL_SECONDS = 3600
PASSWORD_ENVIRONMENTS = ("GPU2_PASSWORD", "GPU1_PASSWORD", "LINUX311_PASSWORD", "HPC_PASSWORD")
SOURCE_RELATIVES = (
    "scripts/revision/stage2_actionable_node_bandwidth.py",
    "scripts/revision/stage2_retention_service_validation.py",
    WORKER_REL,
    "scripts/revision/stage2_simbench_power_l0_boundary_adapter.py",
    "scripts/revision/stage2_simbench_power_l0_guidance_file_worker.py",
    "scripts/revision/stage2_simbench_power_l0_multilayer_graph.py",
    "scripts/revision/stage2_stage1_guided_complete_ranking.py",
    "scripts/revision/stage2_train_only_guidance_file_worker.py",
    "scripts/revision/stage2_train_only_multilayer_v2.py",
)
BINDINGS = {
    name: f"configs/stage2_roll_forward_mechanism_{name}_input_binding_20261015_r1.json"
    for name in NODES
}
OUTPUTS = {
    name: FORMAL_ROOT / f"data/stage2_roll_forward_mechanism_{name}_20261015_r1" for name in NODES
}


class ContextError(RuntimeError):
    """Actual compute resources or installed scientific source are not bound."""


def validate_context(
    admission: Mapping[str, Any],
    system: str,
    task_id: str,
    *,
    hostname: str,
    uid: int,
    gid: int,
    environment: Mapping[str, str],
    allowed: Sequence[int],
    topology: Mapping[int, tuple[int, int]],
    live_mem_available_kib: int,
    now: float,
) -> tuple[int, int]:
    """Validate supplied current observations without inventing account evidence."""
    node = hostname.split(".", 1)[0]
    if system not in NODES or (node, uid, gid) != (NODES[system], 1004, 1008):
        raise ContextError("mechanism node/system/account differs from the fixed work order")
    if (
        re.fullmatch(r"t\d+", task_id) is None
        or environment.get("SCHEDULEURM_TASK_ID") != task_id
        or not environment.get("SCHEDULEURM_LAUNCH_TOKEN")
    ):
        raise ContextError("a real matching scheduleurm launch is required")
    if (
        admission.get("schema") != SCHEMA
        or admission.get("system") != system
        or admission.get("node") != node
        or admission.get("scientific_snapshot") != SCIENTIFIC_SNAPSHOT.as_posix()
    ):
        raise ContextError("admission does not bind this fixed system/node/scientific snapshot")
    captured = admission.get("captured_at_epoch")
    if type(captured) not in (int, float) or not 0 <= now - captured <= 120:
        raise ContextError("current target-node admission is older than 120 seconds")
    reference = admission.get("node_evidence_reference")
    if not isinstance(reference, str) or not reference.startswith("logs/"):
        raise ContextError("the original current target-node observation reference is required")
    pair = admission.get("logical_cpu_pair")
    occupied = admission.get("occupied_logical_cpus")
    if (
        not isinstance(pair, list)
        or len(pair) != 2
        or any(type(cpu) is not int or cpu < 0 for cpu in pair)
        or len(set(pair)) != 2
        or not set(pair).issubset(allowed)
        or not isinstance(occupied, list)
        or any(type(cpu) is not int or cpu < 0 for cpu in occupied)
        or set(pair).intersection(occupied)
    ):
        raise ContextError("one unoccupied complete physical-core SMT pair must be bound")
    if pair[0] not in topology or pair[1] not in topology or topology[pair[0]] != topology[pair[1]]:
        raise ContextError("the two logical CPUs do not share one observed physical core")
    if (
        admission.get("memory_bytes") != MEMORY_BYTES
        or admission.get("mem_available_kib", -1) < MEMORY_BYTES // 1024
        or live_mem_available_kib < MEMORY_BYTES // 1024
    ):
        raise ContextError("the fixed 8-GiB process allocation is not available")
    return tuple(sorted(pair))


def _read_json_small(path: Path) -> dict[str, Any]:
    with path.open("rb") as handle:
        body = handle.read(65537)
    if len(body) > 65536:
        raise ContextError("context JSON exceeds the fixed small-metadata bound")
    value = json.loads(body)
    if not isinstance(value, dict):
        raise ContextError("context metadata must contain one JSON object")
    return value


def validate_ready(ready: Mapping[str, Any]) -> None:
    expected = set(SOURCE_RELATIVES) | set(BINDINGS.values())
    observed = [item["path"] for item in ready.get("files", [])]
    if (
        ready.get("snapshot") != SCIENTIFIC_SNAPSHOT.as_posix()
        or ready.get("entrypoint") != WORKER_REL
        or len(observed) != 11
        or set(observed) != expected
    ):
        raise ContextError("the original installed source-only READY inventory differs")


def load_scientific_worker():
    """Import the byte-verified r1 closure in place, never recopy or rewrite it."""
    sys.path.insert(0, SCIENTIFIC_SNAPSHOT.as_posix())
    worker = importlib.import_module("scripts.revision.stage2_roll_forward_mechanism")
    for relative in SOURCE_RELATIVES:
        name = relative.removesuffix(".py").replace("/", ".")
        module = sys.modules.get(name)
        if (
            module is None
            or Path(module.__file__).resolve() != (SCIENTIFIC_SNAPSHOT / relative).resolve()
        ):
            raise ContextError(
                "scientific module was not imported from the installed r1 snapshot: " + name
            )
    numpy, scipy = importlib.import_module("numpy"), importlib.import_module("scipy")
    if (
        Path(sys.executable).resolve() != PYTHON.resolve()
        or sys.version.split()[0] != "3.10.14"
        or numpy.__version__ != "2.1.3"
        or scipy.__version__ != "1.13.1"
    ):
        raise ContextError("actual scientific Python/NumPy/SciPy runtime differs")
    return worker


def run(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--system", choices=tuple(NODES), required=True)
    parser.add_argument("--admission-json", type=Path, required=True)
    parser.add_argument("--scheduler-task-id", required=True)
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args(argv)
    if not args.run:
        print(
            json.dumps(
                {
                    "state": "PLAN_ONLY_NO_INPUT_READ",
                    "system": args.system,
                    "scientific_snapshot": SCIENTIFIC_SNAPSHOT.as_posix(),
                    "physical_cores": 1,
                    "memory_bytes": MEMORY_BYTES,
                    "reserved_batch_logical_cpus": BATCH_LOGICAL_CPUS,
                    "scientific_execution": False,
                },
                sort_keys=True,
            )
        )
        return 0
    if (
        Path(__file__).resolve() != (CONTROL_SNAPSHOT / CONTROL_REL).resolve()
        or Path.cwd().resolve() != CONTROL_SNAPSHOT.resolve()
        or args.admission_json.resolve()
        != (CONTROL_SNAPSHOT / f"configs/{args.system}_admission.json").resolve()
    ):
        raise ContextError(
            "actual control source/cwd/admission must use the distinct fixed snapshot"
        )
    admission = _read_json_small(args.admission_json)
    pair = admission.get("logical_cpu_pair", [])
    topology = {}
    for cpu in pair:
        base = Path(f"/sys/devices/system/cpu/cpu{cpu}/topology")
        topology[cpu] = (
            int((base / "physical_package_id").read_text()),
            int((base / "core_id").read_text()),
        )
    mem = {
        line.split(":", 1)[0]: int(line.split()[1])
        for line in Path("/proc/meminfo").read_text().splitlines()
    }
    logical = validate_context(
        admission,
        args.system,
        args.scheduler_task_id,
        hostname=socket.gethostname(),
        uid=os.getuid(),
        gid=os.getgid(),
        environment=os.environ,
        allowed=tuple(os.sched_getaffinity(0)),
        topology=topology,
        live_mem_available_kib=mem["MemAvailable"],
        now=time.time(),
    )
    validate_ready(_read_json_small(SCIENTIFIC_SNAPSHOT / "READY.json"))
    import fcntl
    import resource

    # Same representative-core lock namespace as the running V10k route.
    with (RESOURCE_ROOT / f"{NODES[args.system]}.cpu{min(logical):03d}.lock").open(
        "ab", buffering=0
    ) as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.sched_setaffinity(0, logical)
        if set(os.sched_getaffinity(0)) != set(logical):
            raise ContextError("actual process affinity does not match the reserved SMT pair")
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
        for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
            os.environ[name] = "1"
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
        run_root = FORMAL_ROOT / ".scheduleurm_runs/stage2_roll_forward_mechanism"
        run_root.mkdir(parents=True, exist_ok=True)
        with (run_root / f"{args.system}.intent.json").open("x", encoding="utf-8") as intent:
            json.dump(
                {
                    "system": args.system,
                    "task_id": args.scheduler_task_id,
                    "node": NODES[args.system],
                    "logical_cpu_pair": logical,
                    "admission": admission,
                    "state": "CONSUMED_BEFORE_SCIENTIFIC_IMPORT",
                },
                intent,
                sort_keys=True,
            )
            intent.write("\n")
        previous = signal.signal(signal.SIGALRM, signal.SIG_DFL)
        signal.alarm(WALL_SECONDS)
        try:
            worker = load_scientific_worker()
            return worker.run(
                [
                    "--binding-json",
                    str(SCIENTIFIC_SNAPSHOT / BINDINGS[args.system]),
                    "--output-directory",
                    str(OUTPUTS[args.system]),
                    "--run",
                ]
            )
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous)


def main(argv: Sequence[str] | None = None) -> int:
    try:
        return run(argv)
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)


if __name__ == "__main__":
    raise SystemExit(main())
