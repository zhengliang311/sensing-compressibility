"""Prepare and, only on explicit request, install the two-system mechanism code.

This entry never schedules or runs scientific calculations.  It uses the
existing Stage2 Python import-closure builder and the pinned key transport.  A
new source snapshot is installed once, byte verified, and published READY last;
any incomplete installation remains occupied.  Training arrays are not opened.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import shlex
import sys
from collections.abc import Mapping, Sequence
from importlib import import_module
from pathlib import Path, PurePosixPath
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.revision import upload_stage2_pems_formal_code_workspace as uploader

LOCAL_ROOT = Path(__file__).resolve().parents[2]
FORMAL_ROOT = PurePosixPath(uploader.REMOTE_ROOT)
SNAPSHOT = FORMAL_ROOT / "code_snapshots/stage2_roll_forward_mechanism_20261015_r1"
WORKER = "scripts/revision/stage2_roll_forward_mechanism.py"
PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
INTENT = LOCAL_ROOT / "logs/stage2_roll_forward_mechanism_source_install_20261015_r1.intent.json"
RECEIPT = LOCAL_ROOT / "logs/stage2_roll_forward_mechanism_source_install_20261015_r1.json"
BINDINGS = {
    "pems": "configs/stage2_roll_forward_mechanism_pems_input_binding_20261015_r1.json",
    "simbench": "configs/stage2_roll_forward_mechanism_simbench_input_binding_20261015_r1.json",
}
OUTPUTS = {
    name: str(FORMAL_ROOT / f"data/stage2_roll_forward_mechanism_{name}_20261015_r1")
    for name in BINDINGS
}
NODES = {"pems": "node004", "simbench": "node006"}
SCHEMA = "stage2_roll_forward_mechanism_source_preparation_v1"
PASSWORD_ENVIRONMENTS = ("GPU2_PASSWORD", "GPU1_PASSWORD", "LINUX311_PASSWORD", "HPC_PASSWORD")

BEGIN_SOURCE = r"""
import json,os,pathlib,socket,sys
snapshot=pathlib.Path(sys.argv[1]);outputs=json.loads(sys.argv[2])
host=socket.gethostname().split('.',1)[0]
if (host,os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('login host/account differs')
if not snapshot.parent.is_dir():raise RuntimeError('original snapshot parent is absent')
if any(pathlib.Path(output).exists() for output in outputs):
    raise RuntimeError('new mechanism scientific output identity is already occupied')
snapshot.mkdir(mode=0o750)
print(json.dumps(dict(host=host,uid=os.getuid(),gid=os.getgid(),snapshot=str(snapshot),
    state='EXCLUSIVE_NEW_SOURCE_SNAPSHOT_CREATED',scientific_execution=False),sort_keys=True))
"""


class PreparationError(RuntimeError):
    """The new mechanism source or source-only installation is not complete."""


def build_preparation() -> tuple[tuple[uploader.UploadItem, ...], dict[str, Any]]:
    """Read only code and the two already-observed small input-binding JSONs."""
    paths = uploader.dependency_closure((WORKER,))
    items: list[uploader.UploadItem] = []
    for relative in paths:
        body = (LOCAL_ROOT / relative).read_bytes()
        # The target runtime is the observed frozen 3.10 environment, not the
        # newer Windows interpreter used to prepare these bytes.
        ast.parse(body, filename=relative, feature_version=(3, 10))
        items.append(
            uploader.UploadItem(relative, body, hashlib.sha256(body).hexdigest(), "source")
        )
    for name, relative in BINDINGS.items():
        body = (LOCAL_ROOT / relative).read_bytes()
        binding = json.loads(body)
        expected_scale = "pems_d4_all_mainline_L1" if name == "pems" else "simbench_power_L0"
        if (
            binding.get("schema") != "stage2_roll_forward_mechanism_input_binding_v1"
            or binding.get("scale_id") != expected_scale
        ):
            raise PreparationError("mechanism binding schema or system differs")
        if binding.get("epsilon") != 0.05:
            raise PreparationError("mechanism epsilon differs from the scientific work order")
        for key in ("graph_artifact", "training_graph_input"):
            path = PurePosixPath(binding[key])
            if not path.is_relative_to(FORMAL_ROOT / "data"):
                raise PreparationError("mechanism input is outside the original formal data root")
        if PurePosixPath(binding["training_graph_input"]).name != "training_graph_input":
            raise PreparationError("mechanism input is not the training-only view")
        items.append(
            uploader.UploadItem(relative, body, hashlib.sha256(body).hexdigest(), "binding")
        )
    tasks = []
    for name, relative in BINDINGS.items():
        tasks.append(
            {
                "system": name,
                "node": NODES[name],
                "node_status": "PROPOSED_NOT_ADMITTED",
                "allowed_nodes": [NODES[name]],
                "cwd": str(SNAPSHOT),
                "command": shlex.join(
                    [
                        "env",
                        "PYTHONDONTWRITEBYTECODE=1",
                        "OMP_NUM_THREADS=1",
                        "MKL_NUM_THREADS=1",
                        "OPENBLAS_NUM_THREADS=1",
                        PYTHON,
                        "-B",
                        str(SNAPSHOT / WORKER),
                        "--binding-json",
                        str(SNAPSHOT / relative),
                        "--output-directory",
                        OUTPUTS[name],
                        "--run",
                    ]
                ),
                "cpu_physical_cores": 1,
                "ram_mb": 8192,
                "vram_mb": 0,
                "max_auto_retry": 0,
                "skip_launch_staging": True,
                "protect_from_auto_eviction": True,
                "env_spec": "none",
                "result_sync": False,
                "wait_for_files": [],
            }
        )
    report = {
        "schema": SCHEMA,
        "state": "PREPARED_REQUIRE_COMPUTE_VALIDATION",
        "snapshot": str(SNAPSHOT),
        "entrypoint": WORKER,
        "expected_runtime": {
            "python": "3.10.14",
            "numpy": "2.1.3",
            "scipy": "1.13.1",
            "interpreter": PYTHON,
        },
        "files": [
            {
                "path": item.relative_path,
                "bytes": item.byte_count,
                "sha256": item.sha256,
                "role": item.role,
            }
            for item in items
        ],
        "total_bytes": sum(item.byte_count for item in items),
        "scheduler_tasks": tasks,
        "dispatch_condition": (
            "source installation plus independently reviewed fresh whole-account/node admission"
        ),
        "scientific_inputs_read": False,
        "scientific_execution": False,
        "scientific_acceptance": False,
        "production_paired_binding_changed": False,
    }
    return tuple(items), report


def _write_verified(sftp: Any, target: str, body: bytes) -> None:
    with sftp.open(target, "wx") as stream:
        stream.write(body)
        stream.flush()
    with sftp.open(target, "rb") as stream:
        if stream.read(len(body) + 1) != body:
            raise PreparationError("new source byte readback differs: " + target)
    sftp.chmod(target, 0o440)


def _begin_command() -> str:
    # The no-network preparation path does not need the transport dependency.
    from scripts.revision import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport

    return transport.python_command(BEGIN_SOURCE, str(SNAPSHOT), json.dumps(list(OUTPUTS.values())))


def install_bundle(
    session: Any,
    items: tuple[uploader.UploadItem, ...],
    preparation: Mapping[str, Any],
    report: dict[str, Any],
) -> None:
    """Use this one selected Session only; the caller may never replay failure."""
    reply = session.login(_begin_command(), timeout=60)
    report["begin_result"] = {
        "stdout": reply.stdout,
        "stderr": reply.stderr,
        "returncode": reply.returncode,
    }
    if reply.returncode or reply.stderr:
        raise PreparationError("exclusive snapshot creation failed; no further remote request")
    begin = json.loads(reply.stdout)
    if (
        begin.get("host"),
        begin.get("uid"),
        begin.get("gid"),
        begin.get("snapshot"),
        begin.get("state"),
    ) != ("zndx", 1004, 1008, str(SNAPSHOT), "EXCLUSIVE_NEW_SOURCE_SNAPSHOT_CREATED"):
        raise PreparationError("exclusive source snapshot identity differs")
    created = {str(SNAPSHOT)}
    report["installed_files"] = []
    sftp = session.hpc.open_sftp()
    try:
        for item in items:
            target = SNAPSHOT / item.relative_path
            for parent in reversed(target.parents):
                if parent == SNAPSHOT or SNAPSHOT in parent.parents:
                    if str(parent) not in created:
                        sftp.mkdir(str(parent), mode=0o750)
                        created.add(str(parent))
            _write_verified(sftp, str(target), item.payload)
            report["installed_files"].append(
                {"path": item.relative_path, "bytes": item.byte_count, "sha256": item.sha256}
            )
        ready = (json.dumps(dict(preparation), sort_keys=True) + "\n").encode("utf-8")
        _write_verified(sftp, str(SNAPSHOT / "READY.json"), ready)
    finally:
        sftp.close()
    report["state"] = "SOURCE_SNAPSHOT_INSTALLED_NOT_SCIENTIFIC_DISPATCH"
    report["ready_path"] = str(SNAPSHOT / "READY.json")


def install_once(
    identities: Mapping[str, Path], *, session_factory: Any = None
) -> tuple[dict[str, Any], int]:
    try:
        items, preparation = build_preparation()
        # The original uploader's cwd/Git-root check is local-only.
        uploader.verify_local_repository()
        with INTENT.open("x", encoding="utf-8") as stream:
            json.dump(
                {
                    "state": "CONSUMED_BEFORE_SESSION",
                    "snapshot": str(SNAPSHOT),
                    "scientific_execution": False,
                },
                stream,
            )
            stream.write("\n")
        report: dict[str, Any] = {
            "state": "HOLD_SOURCE_INSTALL_INCOMPLETE",
            "preparation": preparation,
            "scientific_execution": False,
            "scientific_acceptance": False,
        }
        code = 2
        with RECEIPT.open("x", encoding="utf-8") as stream:
            try:
                if session_factory is None:
                    key_transport = import_module(
                        "scripts.revision."
                        "observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015"
                    )

                    def session_factory():
                        return key_transport.KeyObservationSession(identities)

                with session_factory() as session:
                    report["selected_gateway"] = session.selected_gateway
                    install_bundle(session, items, preparation, report)
                    code = 0
            except Exception as exc:
                report.update(error_type=type(exc).__name__, error=str(exc), no_remote_replay=True)
            finally:
                json.dump(report, stream, sort_keys=True)
                stream.write("\n")
        return report, code
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)


def main(argv: Sequence[str] | None = None) -> int:
    try:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--install-once", action="store_true")
        for name in ("gpu2", "gpu1", "linux311", "hpc"):
            parser.add_argument("--" + name + "-identity-file", type=Path)
        args = parser.parse_args(argv)
        if not args.install_once:
            _items, report = build_preparation()
            print(json.dumps(report, sort_keys=True))
            return 0
        paths = {
            "GPU2": args.gpu2_identity_file,
            "GPU1": args.gpu1_identity_file,
            "311linux": args.linux311_identity_file,
            "HPC": args.hpc_identity_file,
        }
        if any(path is None for path in paths.values()):
            parser.error("--install-once requires all four explicit IdentityFile paths")
        report, code = install_once(paths)
        print(json.dumps(report, sort_keys=True))
        return code
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)


if __name__ == "__main__":
    raise SystemExit(main())
