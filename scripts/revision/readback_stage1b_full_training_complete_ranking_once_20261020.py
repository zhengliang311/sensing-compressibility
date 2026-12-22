"""First small originals for the five sole submitted full-training node orders."""
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_full_training_complete_ranking_once_20261020 as dispatch

BASE = dispatch.LOCAL / "logs/stage1b_full_training_complete_ranking_readback_20261020_r1"
DESTINATION = dispatch.LOCAL / "logs/stage1b_full_training_complete_ranking_originals_20261020_r1"
TASKS = {"pems_l0": "t11466", "epa_l0": "t11467", "eea_l0": "t11468",
         "webtris_l0": "t11469", "tamu_load": "t11470"}
MAX_FILE_BYTES = 16384
MAX_RESPONSE_BYTES = 32768
SOURCE = r'''
import base64,json,os,pathlib,socket,sys
node,task,exit_path,token,log_path,output,case=sys.argv[1:8];expected=json.loads(sys.argv[8])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('ranking original node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('ranking original exit missing/oversized')
fields=raw.decode().strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('ranking original launch token differs')
code=int(fields[0]);report=dict(task_id=task,node=node,case=case,uid=1004,gid=1008,original_exit_code=code,original_exit=raw.decode(),original_exit_identity_matches=True,arrays_read=False)
if code:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='FAILED_RANKING_ORIGINAL_EXIT_ONLY',log_bytes=size,log_tail=tail.decode('utf-8','replace'))
else:
    path=pathlib.Path(output)/'complete.json'
    with path.open('rb') as stream:body=stream.read(16385)
    if not 0<len(body)<=16384:raise RuntimeError('ranking complete missing/oversized')
    value=json.loads(body)
    if type(value) is not dict or type(value.get('summary')) is not dict:raise RuntimeError('ranking complete or summary type differs')
    for key,wanted in expected['top'].items():
        if type(value.get(key)) is not type(wanted) or value[key]!=wanted:raise RuntimeError('ranking original source/task/scope differs: '+key)
    for key,wanted in expected['summary'].items():
        observed=value['summary'].get(key)
        if type(observed) is not type(wanted) or observed!=wanted:raise RuntimeError('ranking original N/K/type/method differs: '+key)
    if value.get('artifacts')!=expected['artifacts']:raise RuntimeError('ranking published artifact names/shapes/types differ')
    report.update(state='RANKING_SMALL_ORIGINAL_CAPTURED_ONLY',remote_path=str(path),bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>32768:raise RuntimeError('ranking original response exceeds32KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def candidates():
    receipts = json.loads(Path(str(dispatch.BASE) + ".receipts.json").read_text(encoding="utf-8"))
    prepared = json.loads(Path(str(dispatch.BASE) + ".prepared.json").read_text(encoding="utf-8"))
    if (type(receipts) is not list or len(receipts) != 5
            or [(r.get("case"), r.get("task_id")) for r in receipts] != list(TASKS.items())
            or prepared.get("state") != "FIVE_RANKING_TASKS_PREPARED_NOT_SUBMITTED"
            or len(prepared.get("tasks", [])) != 5):
        raise RuntimeError("exact five sole actual ranking receipts and original prepared tasks required")
    nodes = prepared["tasks"][0]["allowed_nodes"]
    if (not nodes or len(set(nodes)) != len(nodes) or any(node not in dispatch.NODES for node in nodes)
            or prepared["tasks"] != [dispatch.task(case, nodes) for case in dispatch.CASES]):
        raise RuntimeError("original fixed five ranking command definitions differ")
    records = dispatch.shared.records.exact_queue_records(list(TASKS.values()))
    selected = []
    all_terminal = True
    for receipt, original in zip(receipts, prepared["tasks"]):
        if ({key: receipt.get(key) for key in original} != original
                or receipt.get("state") != "RANKING_TASK_SUBMITTED_NOT_ACCEPTED"
                or receipt.get("scientific_acceptance") is not False):
            raise RuntimeError("actual ranking receipt differs from its sole prepared command")
        task = records[receipt["task_id"]]
        if (task.get("id"), task.get("signature"), task.get("cwd"), task.get("cmd")) != (
                receipt["task_id"], original["signature"], dispatch.ROOT, original["command"]):
            raise RuntimeError("ranking original queue task/command differs")
        if task.get("status") not in ("done", "failed"):
            all_terminal = False
        elif (task.get("node") not in original["allowed_nodes"] or any(
                not isinstance(task.get(key), str) or not task[key]
                for key in ("exit_status_token", "exit_status_path", "log_path"))):
            raise RuntimeError("terminal ranking original exit/token/log identity missing")
        selected.append((receipt, task))
    return (selected, prepared["source_bindings"]) if all_terminal else None


def expected_complete(case, task, config):
    item = config["cases"][case]
    graph = dispatch.ROOT + "/" + item["graph_relative_directory"]
    boundary = dispatch.ROOT + "/" + item["boundary_relative_directory"]
    top = dict(schema=dispatch.SCHEMA, state="FULL_TRAINING_COMPLETE_ROW_RANKING_PUBLISHED_ONLY",
        case=case, scale_id=item["scale_id"], view="full_training", original_graph_task=item["accepted_graph_task"],
        original_graph_complete=graph + "/complete.json", original_boundary_manifest=boundary + "/manifest.json",
        inputs=dict(accepted_full_basis=graph + "/" + item["basis_filename"], basis_columns=[0, item["K"]],
            original_node_axis=graph + "/" + item["axis_filename"], boundary_node_axis=boundary + "/" + item["axis_filename"],
            original_analysis_center_reference=graph + "/" + item["analysis_center_filename"]),
        existing_operator_identity=item["operator_sha256_existing"],
        source_binding="fixed_accepted_full_training_task_directory_axis_shape_dtype_and_K",
        full_ranking_computations=1, original_pure_ranking_source=dispatch.SNAPSHOT + "/" + dispatch.NAMES[1],
        new_publisher_source=dispatch.SNAPSHOT + "/" + dispatch.NAMES[0],
        scheduler_task_id=task["id"], node=task["node"], uid=1004, gid=1008,
        runtime=dict(python="3.10.14", numpy="2.1.3"))
    for key in ("public_digest_manifest_schema_claimed", "new_hashes_computed", "old_public_core_modified",
                "ranking_rebuilt_for_verification", "graph_refit", "eigensolve_run", "K_reselected",
                "analysis_center_recomputed_or_read", "observation_arrays_read", "held_or_future_read",
                "complete_deployment_guidance_claimed", "complete_stage1b_mechanism",
                "stage2_reconstruction_service_or_sensor_quantity_selection", "scientific_acceptance"):
        top[key] = False
    summary = dict(N=item["N"], K_op=item["K"], deployable_capacity=item["N"],
        full_column_rank_at_K_op=True, complete_permutation=True,
        primary_rule="rank_revealing_seed_then_frozen_d_optimal_marginal_gain",
        oversampling_score="log(1 + u_i^T (U_S^T U_S)^-1 u_i)", oversampling_reference="fixed_full_rank_K_op_seed",
        tie_break="ascending_node_index_within_machine_precision_tolerance", mandatory_nodes=[], reserved_nodes=[],
        ranking_coordinate="zero_based_row_index_into_original_node_ids", all_budgets_use_prefix_of_this_one_ranking=True,
        node_id_dtype=item["axis_dtype"], ranking_dtype="int64")
    artifacts = {"ranking.npy": dict(shape=[item["N"]], dtype="int64"),
                 "ranked_node_ids.npy": dict(shape=[item["N"]], dtype=item["axis_dtype"])}
    return dict(top=top, summary=summary, artifacts=artifacts)


def run():
    if Path.cwd().resolve() != dispatch.LOCAL.resolve() or DESTINATION.exists():
        raise RuntimeError("canonical cwd and unused ranking originals destination required")
    result = candidates()
    if result is None:
        return dict(state="FIVE_RANKING_TASKS_NOT_ALL_TERMINAL_NO_SESSION", scientific_acceptance=False)
    selected, config = result
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", targets=[dict(task_id=t["id"], node=t["node"], case=r["case"])
        for r, t in selected], files_per_task=1, bytes_per_file_max=MAX_FILE_BYTES,
        arrays_read=False, complete_guidance_count_increment=0))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    originals = []
    with dispatch.shared.KeyObservationSession(keys) as session:
        for receipt, task in selected:
            case = receipt["case"]
            expected = expected_complete(case, task, config)
            command = dispatch.shared.transport.python_command(SOURCE, task["node"], task["id"], task["exit_status_path"],
                task["exit_status_token"], task["log_path"], receipt["output"], case, json.dumps(expected),
                environment={"PYTHONDONTWRITEBYTECODE": "1"})
            reply = session.node(task["node"], command, timeout=35)
            save(case + "_result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode()) > MAX_RESPONSE_BYTES:
                raise RuntimeError("ranking selected request incomplete; no later request or replay")
            observed = json.loads(reply.stdout)
            if (observed.get("task_id"), observed.get("node"), observed.get("case"), observed.get("uid"),
                    observed.get("gid"), observed.get("arrays_read"), observed.get("original_exit_identity_matches")) != (
                    task["id"], task["node"], case, 1004, 1008, False, True):
                raise RuntimeError("ranking original capture scope differs")
            if observed["original_exit_code"] != 0:
                save(case + "_failure", observed)
                raise RuntimeError("ranking original exit nonzero; preserve and stop later requests")
            if observed.get("state") != "RANKING_SMALL_ORIGINAL_CAPTURED_ONLY":
                raise RuntimeError("ranking original small-file state differs")
            body = base64.b64decode(observed["data_base64"], validate=True)
            if (not 0 < len(body) <= MAX_FILE_BYTES or len(body) != observed["bytes"]
                    or observed["remote_path"] != receipt["output"] + "/complete.json"):
                raise RuntimeError("ranking original path or bounded bytes differ")
            directory = DESTINATION / case
            directory.mkdir(parents=True)
            path = directory / "complete.json"
            with path.open("xb") as stream:
                stream.write(body)
            if path.read_bytes() != body:
                raise RuntimeError("ranking first small original copy differs")
            originals.append(dict(case=case, task_id=task["id"], node=task["node"], bytes=len(body),
                local_path=str(path.relative_to(dispatch.LOCAL)).replace("\\", "/"), first_copy_bytes_compared=True))
    report = dict(state="FIVE_RANKING_FIRST_SMALL_ORIGINALS_COPIED_PENDING_ACCEPTANCE", originals=originals,
        bytes=sum(item["bytes"] for item in originals), arrays_read=False, scientific_acceptance=False,
        complete_guidance_count_increment=0)
    save("disposition", report)
    return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--execute"]:
            raise RuntimeError("explicit execute required")
        report = run()
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_RANKING_READBACK_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
        save("failure_disposition", report)
    finally:
        for name in dispatch.shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
