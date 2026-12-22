"""Human-requested recovery of the still-absent t8514 scalar result only."""
import argparse
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import readback_stage1b_pems_l0_graph_terminal_once_20261018 as original

dispatch, pull = original.dispatch, original.pull
TASK, VIEW = "t8514", "train1w_hold1w"
BASE = dispatch.LOCAL / "logs/stage1b_pems_l0_t8514_complete_recovery_20261018_r1"
DESTINATION = original.DESTINATIONS[TASK]


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def recover():
    if Path.cwd().resolve() != dispatch.LOCAL.resolve():
        raise RuntimeError("canonical project cwd required")
    prior = json.loads(Path(str(original.BASES[TASK]) + ".result.json").read_text(encoding="utf-8"))
    if (prior.get("returncode"), prior.get("stdout"), prior.get("stderr")) != (-1, "", ""):
        raise RuntimeError("the retained interrupted t8514 capture differs")
    if (dispatch.LOCAL / DESTINATION).exists():
        raise RuntimeError("original result destination occupied; no repeat copy")
    task = original.terminal_candidate(TASK)
    if task is None or (task.get("status"), task.get("exit_code"), task.get("node")) != ("done", 0, "node001"):
        raise RuntimeError("the original t8514 terminal identity differs")
    save("intent", dict(state="HUMAN_REQUESTED_RECOVERY_CONSUMED_BEFORE_SESSION", task=TASK, view=VIEW,
        original_failed_capture=str(original.BASES[TASK]) + ".result.json", node=task["node"],
        original_destination=DESTINATION, only_original="complete.json", scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with dispatch.KeyObservationSession(keys) as session:
        command = dispatch.transport.python_command(original.SOURCE, task["node"], TASK, VIEW,
            task["exit_status_path"], task["exit_status_token"], task.get("log_path") or "",
            environment={"PYTHONDONTWRITEBYTECODE": "1"})
        reply = session.node(task["node"], command, timeout=45)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
            stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 65536:
            raise RuntimeError("recovery capture incomplete; stop all remote action without replay")
        observed = json.loads(reply.stdout)
    expected = dict(state="NEW_PEMS_L0_GRAPH_TERMINAL_COMPLETE_CAPTURED_ONLY", task=TASK, view=VIEW,
        node="node001", uid=1004, gid=1008, original_exit_code=0, original_exit_identity_matches=True,
        source_root=dispatch.ROOT, output=dispatch.OUTPUTS[VIEW],
        remote_path=dispatch.OUTPUTS[VIEW] + "/complete.json", arrays_or_observation_payloads_read=False)
    if any(observed.get(key) != value for key, value in expected.items()):
        raise RuntimeError("retained recovery identity/completeness differs")
    raw = base64.b64decode(observed["data_base64"], validate=True)
    if not 0 < len(raw) <= 32768 or len(raw) != observed["bytes"]:
        raise RuntimeError("original complete transfer byte count differs")
    spec = pull.make_spec(remote_path=observed["remote_path"], local_path=DESTINATION + "/complete.json",
        expected_sha256=observed["sha256"], expected_bytes=len(raw), repo_root=dispatch.LOCAL,
        origin="human-requested first successful t8514 original complete recovery")
    temporary = pull.create_owned_temp(spec.local_path, dispatch.LOCAL)
    try:
        with temporary.open("wb") as stream:
            stream.write(raw)
        pull.verify_download(temporary, spec, len(raw))
        pull.install_exclusively(temporary, spec, dispatch.LOCAL)
    finally:
        temporary.unlink(missing_ok=True)
    return dict(state="T8514_ORIGINAL_COMPLETE_RECOVERED_FIRST_COPY_BYTE_VERIFIED_ONLY", task=TASK,
        view=VIEW, destination=DESTINATION, original_files=1, original_bytes=len(raw), original_exit_code=0,
        original_exit_identity_matches=True, scientific_acceptance=False, scientific_execution=False,
        earlier_failure_preserved=True, t8513_read=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute:
        print(json.dumps(dict(state="LOCAL_T8514_RECOVERY_SCOPE_ONLY", task=TASK, remote_requests=0)))
        return 0
    code = 2
    try:
        report = recover()
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_T8514_RECOVERY_NO_FURTHER_REMOTE_ACTION_OR_REPLAY",
            error_type=type(exc).__name__, error=str(exc), scientific_acceptance=False)
    finally:
        for name in dispatch.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
