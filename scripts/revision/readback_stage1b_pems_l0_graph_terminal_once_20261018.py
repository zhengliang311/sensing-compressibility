"""First terminal complete or bounded failure log for exactly t8513 or t8514."""
import argparse
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_pems_l0_training_graph_once_20261018 as dispatch
import pull_hpc_files_nonoverwriting as pull

TARGETS = {"t8513": ("full_training", 303, 4032, 2), "t8514": ("train1w_hold1w", 320, 2016, 1)}
BASES = {task: dispatch.LOCAL / ("logs/stage1b_pems_l0_" + task + "_graph_readback_20261018_r1") for task in TARGETS}
DESTINATIONS = {task: "logs/stage1b_pems_l0_" + task + "_graph_original_20261018_r1" for task in TARGETS}
SOURCE = r'''
import base64,hashlib,json,os,pathlib,socket,sys
node,task,view,exit_name,token,log_name=sys.argv[1:7]
allowed={'t8513':('full_training',303,4032,2),'t8514':('train1w_hold1w',320,2016,1)}
expected=allowed.get(task)
if expected is None or view!=expected[0] or node not in tuple('node%03d'%i for i in range(1,7)):
    raise RuntimeError('new PeMS graph exact task/view/node scope differs')
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('new PeMS graph original exit host/account differs')
with pathlib.Path(exit_name).open('rb') as stream:exit_raw=stream.read(4097)
if not 0<len(exit_raw)<=4096:raise RuntimeError('new PeMS graph original exit absent/oversized')
fields=exit_raw.decode('utf-8').strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('new PeMS graph original exit token differs')
code=int(fields[0]);finished=float(fields[1])
root='/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2'
output=root+'/data/stage1b_pems_l0_training_graph_20261018_r1__'+view
report=dict(task=task,view=view,node=node,uid=1004,gid=1008,original_exit_code=code,
 original_exit_identity_matches=True,original_finished_epoch=finished,source_root=root,output=output,
 arrays_or_observation_payloads_read=False,publication_copied=False,scientific_acceptance=False)
if code:
    tail=dict(path=log_name,exists=False,bytes=None,tail='',stdout_stderr_combined=True)
    if log_name:
        try:
            with pathlib.Path(log_name).open('rb') as stream:
                stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));body=stream.read(4096)
            tail.update(exists=True,bytes=size,tail=body.decode('utf-8','replace'))
        except FileNotFoundError:pass
    report.update(state='FAILED_NEW_PEMS_L0_GRAPH_ORIGINAL_EXIT_AND_LOG_ONLY',combined_log_tail=tail)
else:
    path=pathlib.Path(output)/'complete.json'
    with path.open('rb') as stream:raw=stream.read(32769)
    if not 0<len(raw)<=32768:raise RuntimeError('new PeMS graph complete exceeds fixed32KiB bound')
    value=json.loads(raw)
    if (value.get('schema'),value.get('state'),value.get('view'),value.get('scheduler_task_id'),
        value.get('node'),value.get('uid'),value.get('gid'),value.get('scale_id'),value.get('source_unit'))!=(
        'stage1b_pems_l0_training_graph_20261018_r1','TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY',
        view,task,node,1004,1008,'pems_d4_us101_L0','vehicles_per_5_minute_reporting_interval'):
        raise RuntimeError('new PeMS graph complete task/view/unit identity differs')
    source=root+'/data/stage1b_pems_d4_us101_training_boundary_20261018_r1/'+view
    bindings=dict(source_view=source,source_manifest=source+'/manifest.json',
        source_target_flow=source+'/train_target_flow.npy',raw_observation_mask=source+'/train_observed.npy',
        source_timestamps=source+'/train_timestamps_us.npy')
    if any(value.get(key)!=binding for key,binding in bindings.items()):raise RuntimeError('new PeMS graph input path differs')
    assets={'stage1b_pems_l0_training_graph_adapter_20261018':root+'/code_snapshots/stage1b_pems_l0_training_graph_20261018_r1/stage1b_pems_l0_training_graph_adapter_20261018.py',
      'scripts.revision.stage2_train_only_multilayer_v2':root+'/scripts/revision/stage2_train_only_multilayer_v2.py',
      'scripts.revision.stage2_train_only_multilayer_cpu_parallel':root+'/scripts/revision/stage2_train_only_multilayer_cpu_parallel.py',
      'stage2_actionable_node_bandwidth':root+'/code_snapshots/stage1b_epa_air_graph_20261017_r1/scripts/revision/stage2_actionable_node_bandwidth.py'}
    if value.get('actual_source_assets')!=assets:raise RuntimeError('new PeMS graph actual source-path binding differs')
    if any(value.get(key) is not False for key in ('held_block_read','validation_or_future_read',
        'source_boundary_reaccepted_or_modified','complete_stage1b_mechanism','stage2_prediction_or_budget_selection')):
        raise RuntimeError('new PeMS graph fitting-only scope differs')
    summary=value.get('summary',{});n,rows,weeks=expected[1:]
    primary=['W_road','W_corr','W_mi','W_gran']+(['W_layer5'] if view=='full_training' else [])
    if (summary.get('physical_node_count'),summary.get('fitting_rows'),summary.get('mi_rows'),summary.get('granger_rows'),
        summary.get('sampling_minutes'),summary.get('granger_lag_samples'),summary.get('granger_lag_minutes'),
        summary.get('weekly_slice_count'),summary.get('primary_layer_names'))!=(n,rows,rows,rows,5,2,10,weeks,primary):
        raise RuntimeError('new PeMS graph own physical/time/primary-layer axis differs')
    if (summary.get('energy_signal')!='fitting_observed_median_filled_log1p_minus_fitting_analysis_mean_scale_ones'
        or summary.get('analysis_normalization')!='none' or summary.get('analysis_scale')!='ones'
        or summary.get('boundary_z_used_as_spectral_signal') is not False):
        raise RuntimeError('new PeMS graph spectral signal domain differs')
    report.update(state='NEW_PEMS_L0_GRAPH_TERMINAL_COMPLETE_CAPTURED_ONLY',remote_path=str(path),
        bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),data_base64=base64.b64encode(raw).decode('ascii'))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode('utf-8'))>65536:raise RuntimeError('new PeMS graph response exceeds64KiB')
print(encoded)
'''


def save(task_id, label, value):
    with Path(str(BASES[task_id]) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def terminal_candidate(task_id):
    view = TARGETS[task_id][0]
    output = dispatch.OUTPUTS[view]
    receipt = json.loads(Path(str(dispatch.BASE) + ".submission_" + view + "_receipt.json").read_text(encoding="utf-8"))
    prepared = json.loads(Path(str(dispatch.BASE) + ".prepared.json").read_text(encoding="utf-8"))
    if (receipt.get("task_id"), receipt.get("view"), receipt.get("output")) != (task_id, view, output):
        raise RuntimeError("sole original PeMS graph receipt differs")
    queue = json.loads((dispatch.STATE / "queue.json").read_text(encoding="utf-8"))
    matches = [task for task in queue["tasks"] if task.get("id") == task_id]
    if not matches:
        with (dispatch.STATE / "queue_archive.jsonl").open(encoding="utf-8") as archive:
            for line in archive:
                if task_id not in line:
                    continue
                record = json.loads(line)
                if record.get("id") == task_id:
                    matches.append(record)
    if len(matches) != 1:
        raise RuntimeError("exact original PeMS graph queue identity unavailable")
    task = matches[0]
    if (task.get("signature"), task.get("cwd"), task.get("cmd")) != (
            dispatch.SIGNATURE + view, dispatch.ROOT, prepared["commands"][view]):
        raise RuntimeError("original PeMS graph signature/root/command differs")
    if task.get("status") not in ("done", "failed"):
        return None
    if task.get("node") not in dispatch.NODES or not task.get("exit_status_path") or not task.get("exit_status_token"):
        raise RuntimeError("original PeMS graph terminal node/launch identity absent")
    return task


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=tuple(TARGETS), required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    task_id, view = args.task, TARGETS[args.task][0]
    destination, output = DESTINATIONS[task_id], dispatch.OUTPUTS[view]
    report, code = dict(state="NEW_PEMS_L0_GRAPH_TERMINAL_ORIGINAL_PENDING", task=task_id, view=view,
                        scientific_acceptance=False), 2
    try:
        if Path.cwd().resolve() != dispatch.LOCAL.resolve():
            raise RuntimeError("canonical cwd required")
        task = terminal_candidate(task_id)
        if not args.execute or task is None:
            print(json.dumps(dict(state="LOCAL_PEMS_GRAPH_TERMINAL_SCOPE_ONLY" if task else
                "LOCAL_PEMS_GRAPH_NOT_TERMINAL_NO_INTENT_OR_SESSION", task=task_id, view=view,
                terminal_candidate=task is not None, destination=destination, remote_requests=0,
                original_bytes_max=32768, response_bytes_max=65536, failed_combined_log_tail_bytes=4096)))
            return 0 if not args.execute else 2
        if (dispatch.LOCAL / destination).exists():
            raise RuntimeError("new PeMS graph original destination already occupied")
        save(task_id, "intent", dict(state="CONSUMED_BEFORE_SESSION", task=task_id, view=view, node=task["node"],
            output=output, destination=destination, only_original="complete.json", failed_combined_log_tail_bytes=4096))
        keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
        with dispatch.KeyObservationSession(keys) as session:
            command = dispatch.transport.python_command(SOURCE, task["node"], task_id, view, task["exit_status_path"],
                task["exit_status_token"], task.get("log_path") or "", environment={"PYTHONDONTWRITEBYTECODE": "1"})
            reply = session.node(task["node"], command, timeout=45)
            save(task_id, "result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 65536:
                raise RuntimeError("new PeMS graph terminal capture incomplete; no further remote action or replay")
            observed = json.loads(reply.stdout)
            if (observed.get("task"), observed.get("view"), observed.get("node"), observed.get("uid"), observed.get("gid"),
                observed.get("original_exit_identity_matches"), observed.get("source_root"), observed.get("output"),
                observed.get("arrays_or_observation_payloads_read")) != (
                    task_id, view, task["node"], 1004, 1008, True, dispatch.ROOT, output, False):
                raise RuntimeError("new PeMS graph retained original scope differs")
            if observed["original_exit_code"]:
                if observed.get("state") != "FAILED_NEW_PEMS_L0_GRAPH_ORIGINAL_EXIT_AND_LOG_ONLY":
                    raise RuntimeError("new PeMS graph failure capture scope differs")
                report.update(state="FAILED_NEW_PEMS_L0_GRAPH_ORIGINAL_EXIT_AND_LOG_RETAINED", observation=observed)
            else:
                if (observed.get("state"), observed.get("remote_path")) != (
                        "NEW_PEMS_L0_GRAPH_TERMINAL_COMPLETE_CAPTURED_ONLY", output + "/complete.json"):
                    raise RuntimeError("new PeMS graph complete original path differs")
                raw = base64.b64decode(observed["data_base64"], validate=True)
                if not 0 < len(raw) <= 32768 or len(raw) != observed["bytes"]:
                    raise RuntimeError("new PeMS graph original transfer byte count differs")
                spec = pull.make_spec(remote_path=observed["remote_path"], local_path=destination + "/complete.json",
                    expected_sha256=observed["sha256"], expected_bytes=len(raw), repo_root=dispatch.LOCAL,
                    origin="new PeMS L0 fitting graph complete through sole exact-node SSH response")
                temporary = pull.create_owned_temp(spec.local_path, dispatch.LOCAL)
                try:
                    with temporary.open("wb") as stream:
                        stream.write(raw)
                    pull.verify_download(temporary, spec, len(raw))
                    pull.install_exclusively(temporary, spec, dispatch.LOCAL)
                finally:
                    temporary.unlink(missing_ok=True)
                report.update(state="ONE_NEW_PEMS_L0_GRAPH_ORIGINAL_FIRST_COPY_BYTE_VERIFIED_ONLY", destination=destination,
                    node=task["node"], original_exit_code=0, original_files=1, original_bytes=len(raw))
        code = 0
    except Exception as exc:
        report.update(state="HOLD_NEW_PEMS_GRAPH_NO_FURTHER_REMOTE_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in dispatch.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(task_id, "disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
