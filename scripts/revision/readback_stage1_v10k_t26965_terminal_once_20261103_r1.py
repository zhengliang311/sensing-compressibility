"""Sole t26965 first seven terminal originals and scalar child-only review."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import observe_stage1_v10k_seq20_upper2_t26965_first_runtime_once_20261102_r1 as binding
import readback_stage1_v10k_seq20lower_seq16upper_terminal_once_20261031_r1 as small

dispatch = binding.dispatch
LOCAL, ROOT = dispatch.LOCAL, dispatch.ROOT
BASE = LOCAL / "logs/stage1_v10k_t26965_terminal_readback_20261103_r1"
DESTINATION = LOCAL / "logs/stage1_v10k_t26965_terminal_originals_20261103_r1"
TASK, NODE, RUN = binding.TASK, binding.NODE, binding.RUN
STATUS_PATH, STATUS_TOKEN = binding.EXIT_PATH, binding.EXIT_TOKEN
ITEM = dict(key="seq20_upper2", task=TASK, node=NODE, run=RUN)
NAMES, SOURCE = small.NAMES, small.SOURCE
WAIT = "T26965_NOT_CACHED_SUCCESS_TERMINAL_NO_SESSION"


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def bind_candidate(receipt, task, manifest, reviewed):
    if binding.candidate(receipt, task, reviewed) != "STARTED_CANDIDATE": return None
    if task.get("status") != "done" or type(task.get("exit_code")) is not int or task["exit_code"] != 0: return None
    small.require(task, dict(exit_status_path=STATUS_PATH, exit_status_token=STATUS_TOKEN), "sole t26965 original exit identity")
    return binding.expected_metadata(manifest)


def collect(task, manifest, wanted, session):
    command = dispatch.access.transport.python_command(SOURCE, NODE, TASK, STATUS_PATH, STATUS_TOKEN, ROOT,
        RUN, manifest["prefix"], "0", json.dumps(wanted), environment={"PYTHONDONTWRITEBYTECODE": "1"})
    reply = session.node(NODE, command, timeout=45)
    save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 524288:
        raise RuntimeError("sole t26965 terminal request incomplete; no later request/reconnect/replay")
    observed = json.loads(reply.stdout); files = small.decode_files(ITEM, task, manifest, observed)
    expected_paths = small.paths(ITEM, manifest); DESTINATION.mkdir()
    for name, body in files.items():
        path = DESTINATION / name
        with path.open("xb") as stream: stream.write(body)
        if path.read_bytes() != body: raise ValueError("first t26965 original copy differs; no replay")
    total = sum(map(len, files.values()))
    save("copy", dict(state="T26965_SEVEN_SMALL_ORIGINALS_FIRST_COPIED_PENDING_CHILD_ONLY_REVIEW", task_id=TASK,
        target_key=ITEM["key"], node=NODE, run_id=RUN, prefix=manifest["prefix"], interval=manifest["interval"],
        original_scheduler_exit=observed["original_scheduler_exit"], original_exit_code=0, original_exit_token_matches=True,
        files=[dict(name=name, remote_path=expected_paths[name], bytes=len(body), first_copy_bytes_compared=True)
               for name, body in files.items()], original_bytes=total, destination=str(DESTINATION.relative_to(LOCAL)).replace("\\", "/"),
        arrays_read=False, source_audit=False, initial_chain_read=False, new_hashes=False, scientific_acceptance=False))
    return files, total


def execute():
    if (Path.cwd().resolve() != LOCAL.resolve() or small.LOCAL != LOCAL or small.ROOT != ROOT
            or DESTINATION.exists() or Path(str(BASE) + ".intent.json").exists()):
        raise RuntimeError("canonical cwd and unused sole t26965 terminal identity/destination required")
    c = dispatch.context(); manifest = dispatch.load(c, "manifest"); receipt = dispatch.load(c, "receipt")
    reviewed = json.loads((LOCAL / binding.SUBMISSION_REVIEW).read_text(encoding="utf-8"))
    task = dispatch.records.exact_queue_records([TASK])[TASK]
    wanted = bind_candidate(receipt, task, manifest, reviewed)
    if wanted is None: return dict(state=WAIT, task_id=TASK, remote_requests=0, scientific_acceptance=False)
    save("intent", dict(state="CONSUMED_BEFORE_SOLE_T26965_TERMINAL_REQUEST", task_id=TASK, node=NODE, run_id=RUN,
        files=list(NAMES), scheduler_exit_path=STATUS_PATH, scheduler_exit_token=STATUS_TOKEN,
        scheduler_exit_max_bytes=4096, per_file_max_bytes=65536, aggregate_max_bytes=360448,
        response_max_bytes=524288, remote_requests_max=1, arrays_read=False, source_audit=False,
        initial_chain_read=False, new_hashes=False, scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with dispatch.access.KeyObservationSession(keys) as session:
        files, total = collect(task, manifest, wanted, session)
    main = small.qualify(ITEM, manifest, wanted, files); main["original_bytes"] = total
    save("main", main)
    return dict(state="T26965_MAIN_PASS_CHILD_ONLY_PENDING_INDEPENDENT_ACCEPTANCE", task_id=TASK,
        main=main, original_bytes=total, remote_requests=1, expected_count=None, arrays_read=False,
        new_scientific_execution=False, scientific_acceptance=False, parent_full_stage1_or_energy_promoted=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--execute", action="store_true"); args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="SOLE_T26965_SEVEN_TERMINAL_ORIGINALS_PREPARED_ONLY", task_id=TASK, remote_requests=0))); return 0
    code = 2
    try: report = execute(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_T26965_TERMINAL_NO_LATER_REMOTE_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc), scientific_acceptance=False)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get("state") != WAIT: save("disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
