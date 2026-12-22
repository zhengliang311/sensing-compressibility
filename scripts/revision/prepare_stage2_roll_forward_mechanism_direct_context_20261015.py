"""Install only the fixed direct context; never fill admission or run science."""

from __future__ import annotations

import argparse
import ast
import json
import os
import sys
from collections.abc import Mapping, Sequence
from importlib import import_module
from pathlib import Path, PurePosixPath
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.revision import prepare_stage2_roll_forward_mechanism_snapshot_20261015 as transfer
from scripts.revision import stage2_roll_forward_mechanism_direct_context_20261015 as context

LOCAL_ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = PurePosixPath(context.CONTROL_SNAPSHOT.as_posix())
SCIENTIFIC_SNAPSHOT = PurePosixPath(context.SCIENTIFIC_SNAPSHOT.as_posix())
CONTROL = context.CONTROL_REL
INTENT = LOCAL_ROOT / "logs/stage2_roll_forward_mechanism_control_install_20261015_r2.intent.json"
RECEIPT = LOCAL_ROOT / "logs/stage2_roll_forward_mechanism_control_install_20261015_r2.json"
PASSWORD_ENVIRONMENTS = context.PASSWORD_ENVIRONMENTS

BEGIN_SOURCE = r"""
import json,os,pathlib,socket,sys
snapshot=pathlib.Path(sys.argv[1]);scientific=pathlib.Path(sys.argv[2])
host=socket.gethostname().split('.',1)[0]
if (host,os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('login host/account differs')
if not snapshot.parent.is_dir() or not (scientific/'READY.json').is_file():
    raise RuntimeError('original snapshot parent or installed scientific READY is absent')
snapshot.mkdir(mode=0o750)
print(json.dumps(dict(host=host,uid=os.getuid(),gid=os.getgid(),snapshot=str(snapshot),
    state='EXCLUSIVE_NEW_CONTROL_SNAPSHOT_CREATED',scientific_execution=False),sort_keys=True))
"""


def build_preparation() -> tuple[bytes, dict[str, Any]]:
    body = (LOCAL_ROOT / CONTROL).read_bytes()
    ast.parse(body, filename=CONTROL, feature_version=(3, 10))
    return body, {
        "state": "CONTROL_ONLY_PREPARED_NO_ADMISSION",
        "snapshot": str(SNAPSHOT),
        "scientific_snapshot": str(SCIENTIFIC_SNAPSHOT),
        "entrypoint": CONTROL,
        "files": [{"path": CONTROL, "bytes": len(body)}],
        "admission_files_installed": False,
        "scientific_snapshot_reinstalled": False,
        "scientific_execution": False,
    }


def _begin_command() -> str:
    from scripts.revision import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport

    return transport.python_command(BEGIN_SOURCE, str(SNAPSHOT), str(SCIENTIFIC_SNAPSHOT))


def install_bundle(session: Any, body: bytes, preparation: Mapping[str, Any], report: dict) -> None:
    reply = session.login(_begin_command(), timeout=60)
    report["begin_result"] = {
        "stdout": reply.stdout,
        "stderr": reply.stderr,
        "returncode": reply.returncode,
    }
    if reply.returncode or reply.stderr:
        raise transfer.PreparationError("control creation failed; no further remote request")
    begin = json.loads(reply.stdout)
    if (
        begin.get("host"),
        begin.get("uid"),
        begin.get("gid"),
        begin.get("snapshot"),
        begin.get("state"),
    ) != ("zndx", 1004, 1008, str(SNAPSHOT), "EXCLUSIVE_NEW_CONTROL_SNAPSHOT_CREATED"):
        raise transfer.PreparationError("exclusive control snapshot identity differs")
    sftp = session.hpc.open_sftp()
    try:
        for relative in ("scripts", "scripts/revision", "configs"):
            sftp.mkdir(str(SNAPSHOT / relative), mode=0o750)
        transfer._write_verified(sftp, str(SNAPSHOT / CONTROL), body)
        report["installed_files"] = list(preparation["files"])
        ready = (json.dumps(dict(preparation), sort_keys=True) + "\n").encode()
        transfer._write_verified(sftp, str(SNAPSHOT / "READY.json"), ready)
    finally:
        sftp.close()
    report.update(
        state="CONTROL_INSTALLED_ADMISSION_UNPOPULATED_NO_SCIENCE",
        ready_path=str(SNAPSHOT / "READY.json"),
    )


def install_once(
    identities: Mapping[str, Path], *, session_factory: Any = None
) -> tuple[dict, int]:
    try:
        body, preparation = build_preparation()
        transfer.uploader.verify_local_repository()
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
        report = {
            "state": "HOLD_CONTROL_INSTALL_INCOMPLETE",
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
                    install_bundle(session, body, preparation, report)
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
            _body, report = build_preparation()
            print(json.dumps(report, sort_keys=True))
            return 0
        identities = {
            "GPU2": args.gpu2_identity_file,
            "GPU1": args.gpu1_identity_file,
            "311linux": args.linux311_identity_file,
            "HPC": args.hpc_identity_file,
        }
        if any(path is None for path in identities.values()):
            parser.error("--install-once requires all four explicit IdentityFile paths")
        report, code = install_once(identities)
        print(json.dumps(report, sort_keys=True))
        return code
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)


if __name__ == "__main__":
    raise SystemExit(main())
