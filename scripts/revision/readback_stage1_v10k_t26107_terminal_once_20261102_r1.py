"""Sole t26107's first seven terminal originals; no arrays or acceptance."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import observe_stage1_v10k_seq20_lower2_first_runtime_once_20261101_r1 as binding
import readback_stage1_v10k_seq20lower_seq16upper_terminal_once_20261031_r1 as small

dispatch = binding.dispatch
LOCAL, ROOT = dispatch.LOCAL, dispatch.ROOT
BASE = LOCAL / "logs/stage1_v10k_t26107_terminal_readback_20261102_r1"
DESTINATION = LOCAL / "logs/stage1_v10k_t26107_terminal_originals_20261102_r1"
TASK, NODE, RUN = binding.TASK, binding.NODE, binding.RUN
ITEM = dict(key="seq20_lower2", task=TASK, node=NODE, run=RUN)
STATUS_PATH = "/tmp/scheduleurm_exit_t26107_7ddea65849bd43b49532adf8.status"
STATUS_TOKEN = "1793497861228280500:14252:14256"
NAMES, SOURCE = small.NAMES, small.SOURCE
WAIT = "T26107_NOT_CACHED_SUCCESS_TERMINAL_NO_SESSION"


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def bind_candidate(receipt, task, manifest):
    # Only these two pure binding functions are reused; no initial observer runs.
    if binding.candidate(receipt, task) != "STARTED_CANDIDATE": return None
    if task.get("status") != "done" or type(task.get("exit_code")) is not int or task["exit_code"] != 0: return None
    small.require(task, dict(exit_status_path=STATUS_PATH, exit_status_token=STATUS_TOKEN), "sole t26107 original scheduler exit identity")
    return binding.expected_metadata(manifest)


def paths(manifest):
    return small.paths(ITEM, manifest)


def decode_files(task, manifest, observed):
    # Existing fixed seven-file limits, original exit/token and byte decoding.
    return small.decode_files(ITEM, task, manifest, observed)


def collect(task, manifest, wanted, session):
    command = dispatch.access.transport.python_command(SOURCE, NODE, TASK, STATUS_PATH, STATUS_TOKEN, ROOT,
        RUN, manifest["prefix"], "0", json.dumps(wanted), environment={"PYTHONDONTWRITEBYTECODE": "1"})
    reply = session.node(NODE, command, timeout=45)
    save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 524288:
        raise RuntimeError("sole t26107 terminal request incomplete; no later request/reconnect/replay")
    observed = json.loads(reply.stdout); files = decode_files(task, manifest, observed)
    expected_paths = paths(manifest); DESTINATION.mkdir()
    for name, body in files.items():
        path = DESTINATION / name
        with path.open("xb") as stream: stream.write(body)
        if path.read_bytes() != body: raise ValueError("first t26107 original copy bytes differ; no recovery replay")
    report = dict(state="T26107_SEVEN_SMALL_ORIGINALS_FIRST_COPIED_PENDING_CHILD_ONLY_INTERPRETATION",
        task_id=TASK, target_key=ITEM["key"], node=NODE, run_id=RUN, prefix=manifest["prefix"], interval=manifest["interval"],
        original_scheduler_exit=observed["original_scheduler_exit"], original_exit_code=0, original_exit_token_matches=True,
        files=[dict(name=name, remote_path=expected_paths[name], bytes=len(body), first_copy_bytes_compared=True)
               for name, body in files.items()], original_bytes=sum(map(len, files.values())),
        destination=str(DESTINATION.relative_to(LOCAL)).replace("\\", "/"),
        arrays_read=False, source_audit=False, initial_chain_read=False, new_hashes=False,
        scientific_execution=False, scientific_acceptance=False, parent_full_stage1_or_energy_promoted=False)
    save("copy", report); return report


def execute():
    if (Path.cwd().resolve() != LOCAL.resolve() or small.LOCAL != LOCAL or small.ROOT != ROOT
            or DESTINATION.exists() or Path(str(BASE) + ".intent.json").exists()):
        raise RuntimeError("canonical cwd and unused sole t26107 terminal identity/destination required")
    c = dispatch.context(); manifest = dispatch.load(c, "manifest"); receipt = dispatch.load(c, "receipt")
    task = dispatch.records.exact_queue_records([TASK])[TASK]
    wanted = bind_candidate(receipt, task, manifest)
    if wanted is None: return dict(state=WAIT, task_id=TASK, remote_requests=0, scientific_acceptance=False)
    save("intent", dict(state="CONSUMED_BEFORE_SOLE_T26107_TERMINAL_REQUEST", task_id=TASK, node=NODE, run_id=RUN,
        files=list(NAMES), scheduler_exit_path=STATUS_PATH, scheduler_exit_token=STATUS_TOKEN,
        scheduler_exit_max_bytes=4096, per_file_max_bytes=65536, aggregate_max_bytes=360448,
        response_max_bytes=524288, remote_requests_max=1, arrays_read=False,
        source_audit=False, initial_chain_read=False, new_hashes=False, scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with dispatch.access.KeyObservationSession(keys) as session: return collect(task, manifest, wanted, session)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--execute", action="store_true"); args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="SOLE_T26107_SEVEN_TERMINAL_ORIGINALS_PREPARED_ONLY", task_id=TASK, remote_requests=0))); return 0
    code = 2
    try: report = execute(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_T26107_TERMINAL_NO_LATER_REMOTE_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc), scientific_acceptance=False)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get("state") != WAIT: save("disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
