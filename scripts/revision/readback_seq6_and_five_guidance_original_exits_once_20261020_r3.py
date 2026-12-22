"""Six fixed sole originals, using real launch exits rather than stale cache state."""
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_seq6_parent_once_20261020_r2 as seq
import prepare_submit_stage1b_source_bound_train_only_guidance_once_20261020_r2 as guidance

LOCAL = seq.LOCAL
BASE = LOCAL / "logs/sensing_seq6_and_five_guidance_original_exit_readback_20261020_r3"
DESTINATION = LOCAL / "logs/sensing_seq6_and_five_guidance_originals_20261020_r3"
IDS = ("t12087", "t12112", "t12113", "t12114", "t12115", "t12116")
SOURCE = r'''
import base64,json,os,pathlib,socket,sys
node,phase=sys.argv[1:3];items=json.loads(sys.argv[3])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('six original readback node/account differs')
rows=[]
for item in items:
    row=dict(task_id=item['task_id'],node=node,kind=item['kind'],arrays_read=False)
    if phase=='exits':
        path=pathlib.Path(item['exit_path'])
        if not path.is_file():
            row.update(state='NOT_TERMINAL_ORIGINAL_EXIT_ABSENT',original_exit_present=False);rows.append(row);continue
        with path.open('rb') as stream:body=stream.read(4097)
        if not 0<len(body)<=4096:raise RuntimeError('original launch exit empty/oversized')
        raw=body.decode();fields=raw.strip().split('\t')
        if len(fields)!=3 or fields[2]!=item['token']:raise RuntimeError('sole original launch token differs')
        code=int(fields[0]);row.update(state='ORIGINAL_EXIT_CHECKED',original_exit_present=True,original_exit=raw,original_exit_code=code,original_exit_token_matches=True)
        if code:
            with pathlib.Path(item['log_path']).open('rb') as stream:
                stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
            row.update(state='FAILED_ORIGINAL_EXIT_LOG_ONLY',log_bytes=size,log_tail=tail.decode('utf-8','replace'))
    elif phase=='payload':
        path=pathlib.Path(item['output'])/'complete.json'
        with path.open('rb') as stream:body=stream.read(item['max_bytes']+1)
        if not 0<len(body)<=item['max_bytes']:raise RuntimeError('fixed complete JSON missing/oversized')
        value=json.loads(body)
        for key,wanted in item['expected_top'].items():
            if type(value.get(key)) is not type(wanted) or value[key]!=wanted:raise RuntimeError('fixed original complete identity/scope differs: '+key)
        for key,wanted in item['expected_section'].items():
            section=value[item['section_name']]
            if type(section.get(key)) is not type(wanted) or section[key]!=wanted:raise RuntimeError('fixed original complete source/coordinate differs: '+key)
        row.update(state='SIX_FIXED_SMALL_ORIGINAL_CAPTURED_ONLY',remote_path=str(path),bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
    else:raise RuntimeError('only fixed exits then payload phases permitted')
    rows.append(row)
report=dict(state='FIXED_ORIGINAL_EXITS_BATCH' if phase=='exits' else 'FIXED_SMALL_ORIGINALS_BATCH',node=node,uid=1004,gid=1008,phase=phase,rows=rows,arrays_read=False,new_hashes=False,queue_modified=False)
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>262144:raise RuntimeError('six original node batch exceeds256KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def expectations(item, task):
    identity = dict(scheduler_task_id=task["id"], node=task["node"], uid=1004, gid=1008)
    if "sequence" in item:
        parent, interval, boundary, lower, nl, upper, nu, _, _ = seq.worker.TARGETS[6]
        top = dict(identity, schema=seq.worker.SCHEMA, sequence=6,
            state="SEQ6_PARENT_SCALAR_COMPARISON_COMPLETE_PENDING_INDEPENDENT_ACCEPTANCE",
            original_lower_comparison_reused=True, settled_lower_npz_read=False, residual_validator_repeated=False,
            existing_file_pins_reused=True, original_file_hashes_recomputed=False, new_eigensolver_run=False,
            scientific_execution=True, scientific_acceptance=False, full_Stage1_or_energy_promoted=False)
        section = dict(sequence=6, parent_prefix=parent, parent_interval=interval, boundary=boundary,
            child_prefixes=[lower, upper], child_count=nl + nu, parent_diagnostic_count=nl + nu, count_difference=0)
        return top, "comparison", section, 65536, "seq6_parent"
    case = item["case"]; spec = guidance.worker.definition(case)
    top = dict(identity, schema=guidance.SCHEMA, state="SOURCE_BOUND_TRAIN_ONLY_DEPLOYMENT_GUIDANCE_PUBLISHED", case=case,
        scale_id=spec["scale_id"], view="full_training", N=spec["N"], K_op=spec["K_op"], graph_task=spec["graph_task"],
        ranking_task=spec["ranking_task"], source_definition=spec)
    top.update({key: False for key in ("arrays_copied_or_republished", "new_hashes_computed", "graph_refit", "eigensolve_run", "ranking_recomputed", "K_reselected", "original_numerical_acceptance_repeated", "observation_or_held_or_future_arrays_read", "stage2_work_order_or_target_domain_claimed", "stage2_science_run", "complete_stage1b_mechanism", "scientific_acceptance")})
    section = dict(physical_id_dtype=spec["physical_id_dtype"], row_index_dtype="int64", low_frequency_basis_shape=[spec["N"], spec["K_op"]],
        normalized_operator_shape=[spec["N"], spec["N"]], original_axis_join=True, original_ranked_id_join=True,
        complete_saved_ranking_consumed=True, graph_signal_guidance_loaded=True, sample_lmmse_guidance_loaded=True,
        original_analysis_center_loaded=True, fitted_parameter_names=sorted(spec["preprocessing"]["fitted_parameter_files"]))
    return top, "summary", section, 16384, case


def fixed_targets():
    seq_receipts, seq_prepared = seq.load("receipts"), seq.load("prepared")
    if len(seq_receipts) != 1 or seq_receipts[0].get("task_id") != IDS[0] or seq_prepared.get("state") != "ONE_FIXED_SEQ6_PARENT_COMPARISON_PREPARED_NOT_SUBMITTED":
        raise RuntimeError("sole actual t12087 seq6 receipt/preparation required")
    seq_original = seq_prepared["tasks"][0]
    if seq_original != seq.task(6, seq_original["allowed_nodes"]):
        raise RuntimeError("original seq6 fixed command differs")
    g_receipts = json.loads(Path(str(guidance.BASE) + ".receipts.json").read_text(encoding="utf-8"))
    g_prepared = json.loads(Path(str(guidance.BASE) + ".prepared.json").read_text(encoding="utf-8"))
    if ([row.get("task_id") for row in g_receipts] != list(IDS[1:])
            or g_prepared.get("state") != "FIVE_GUIDANCE_JOINS_PREPARED_NOT_SUBMITTED"
            or g_prepared.get("source_bindings") != {case: guidance.worker.definition(case) for case in guidance.CASES}):
        raise RuntimeError("five sole actual guidance receipts/preparation required")
    records = seq.records.exact_queue_records(list(IDS))
    result = []
    for item, original, root, kind_state in [(seq_receipts[0], seq_original, seq.ROOT, "NEW_PARENT_COMPARISON_SUBMITTED_ONLY")] + [
            (receipt, original, guidance.ROOT, "GUIDANCE_JOIN_SUBMITTED_NOT_ACCEPTED") for receipt, original in zip(g_receipts, g_prepared["tasks"])]:
        if (any(item.get(key) != value for key, value in original.items()) or item.get("state") != kind_state
                or ("case" in item and original != guidance.task(item["case"], original["allowed_nodes"]))):
            raise RuntimeError("fixed sole receipt differs from original prepared command")
        task = records[item["task_id"]]
        if ((task.get("id"), task.get("cwd"), task.get("cmd"), task.get("signature")) != (item["task_id"], root, original["command"], original["signature"])
                or task.get("node") not in original["allowed_nodes"]
                or any(not isinstance(task.get(key), str) or not task[key] for key in ("exit_status_path", "exit_status_token", "log_path"))):
            raise RuntimeError("actual original node/launch token/command binding missing or different")
        top, section_name, section, limit, kind = expectations(item, task)
        result.append(dict(task_id=task["id"], node=task["node"], cached_status_at_capture=task.get("status"), kind=kind,
            exit_path=task["exit_status_path"], token=task["exit_status_token"], log_path=task["log_path"], output=item["output"],
            max_bytes=limit, expected_top=top, section_name=section_name, expected_section=section))
    if tuple(row["task_id"] for row in result) != IDS:
        raise RuntimeError("exact six fixed sole originals required")
    return result


def request(session, node, phase, items):
    command = seq.transport.python_command(SOURCE, node, phase, json.dumps(items), environment={"PYTHONDONTWRITEBYTECODE": "1"})
    reply = session.node(node, command, timeout=35)
    save(phase + "_" + node + "_result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 262144:
        raise RuntimeError("six-original selected request incomplete; no later request or replay")
    value = json.loads(reply.stdout)
    if ((value.get("node"), value.get("uid"), value.get("gid"), value.get("phase"), value.get("arrays_read"), value.get("new_hashes"), value.get("queue_modified")) != (node, 1004, 1008, phase, False, False, False)
            or [row.get("task_id") for row in value.get("rows", [])] != [item["task_id"] for item in items]):
        raise RuntimeError("six-original node batch scope differs")
    return value["rows"]


def run():
    if Path.cwd().resolve() != LOCAL.resolve() or DESTINATION.exists():
        raise RuntimeError("canonical cwd and exclusive unused six-original destination required")
    if any((LOCAL / path).exists() for path in ("logs/stage1_v10k_seq6_parent_originals_20261020_r2", "logs/stage1b_source_bound_train_only_guidance_originals_20261020_r2")):
        raise RuntimeError("an original destination is already used; no duplicate small original readback")
    targets = fixed_targets()
    groups = {node: [item for item in targets if item["node"] == node] for node in sorted({item["node"] for item in targets})}
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", targets=targets, terminal_authority="original_exit_and_launch_token_not_cached_status",
        queue_modified=False, arrays_read=False, new_hashes=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    exits, originals = {}, []
    with seq.KeyObservationSession(keys) as session:
        for node, items in groups.items():
            rows = request(session, node, "exits", items)
            for item, row in zip(items, rows):
                if row.get("original_exit_present") is False and row.get("state") == "NOT_TERMINAL_ORIGINAL_EXIT_ABSENT":
                    exits[item["task_id"]] = row; continue
                fields = row.get("original_exit", "").strip().split("\t")
                if len(fields) != 3 or fields[2] != item["token"] or row.get("original_exit_token_matches") is not True or int(fields[0]) != row.get("original_exit_code"):
                    raise RuntimeError("six-original retained exit/token differs")
                exits[item["task_id"]] = row
                if row["original_exit_code"] != 0:
                    report = dict(state="SIX_FIXED_ORIGINAL_EXIT_FAILURE_LOG_ONLY_NO_PAYLOAD", exits=exits, scientific_acceptance=False, arrays_read=False, queue_modified=False)
                    save("disposition", report); return report
        if any(not row.get("original_exit_present") for row in exits.values()):
            report = dict(state="SIX_FIXED_ORIGINALS_NOT_ALL_TERMINAL_NO_PAYLOAD", exits=exits, scientific_acceptance=False, arrays_read=False, queue_modified=False)
            save("disposition", report); return report
        if set(exits) != set(IDS):
            raise RuntimeError("all six original exit0 proofs required before any complete payload")
        for node, items in groups.items():
            rows = request(session, node, "payload", items)
            for item, row in zip(items, rows):
                if row.get("state") != "SIX_FIXED_SMALL_ORIGINAL_CAPTURED_ONLY" or row.get("remote_path") != item["output"] + "/complete.json":
                    raise RuntimeError("fixed original complete state/path differs")
                body = base64.b64decode(row["data_base64"], validate=True)
                if not 0 < len(body) <= item["max_bytes"] or len(body) != row["bytes"]:
                    raise RuntimeError("fixed original complete bounded bytes differ")
                directory = DESTINATION / item["task_id"]; directory.mkdir(parents=True)
                path = directory / "complete.json"
                with path.open("xb") as stream: stream.write(body)
                if path.read_bytes() != body:
                    raise RuntimeError("six-original first small-copy byte comparison differs")
                originals.append(dict(task_id=item["task_id"], node=node, kind=item["kind"], bytes=len(body),
                    local_path=str(path.relative_to(LOCAL)).replace("\\", "/"), first_copy_bytes_compared=True))
    report = dict(state="SIX_FIXED_SMALL_ORIGINALS_COPIED_PENDING_INDEPENDENT_ACCEPTANCE", originals=originals, exits=exits,
        bytes=sum(row["bytes"] for row in originals), first_copy_bytes_compared=True, arrays_read=False, new_hashes=False,
        cached_status_not_terminal_authority=True, queue_modified=False, scientific_acceptance=False)
    save("disposition", report); return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--execute"]:
            raise RuntimeError("explicit fixed six-original execute required")
        report = run(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_SIX_ORIGINALS_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc)); save("failure_disposition", report)
    finally:
        for name in seq.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
