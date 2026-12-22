"""Terminal-only first readback of t8507's five small training-boundary JSONs."""
from __future__ import annotations

import argparse
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access
import pull_hpc_files_nonoverwriting as pull

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / "logs/stage1b_tamu_load_t8507_boundary_readback_20261018_r1"
DISPATCH = LOCAL / "logs/stage1b_tamu_load_boundary_dispatch_20261018_r1"
QUEUE = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json")
ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2"
OUTPUT = ROOT + "/data/stage1b_tamu_load_calendar_boundary_20261018_r1"
DESTINATION = "logs/stage1b_tamu_load_t8507_boundary_originals_20261018_r1"
TASK, NODE = "t8507", "node001"
SIGNATURE = "sensing-compressibility/tamu-load-calendar-boundary-20261018-r1"
FILES = ("complete.json", "source_scope.json", "full_training/manifest.json",
         "train_janfeb_hold_marapr/manifest.json", "train_janapr_hold_mayjun/manifest.json")
SOURCE = r'''
import base64,hashlib,json,os,pathlib,socket,sys
node,exit_name,token,cache_exit,log_name,header_json=sys.argv[1:7]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('TAMU terminal readback node/account differs')
root=pathlib.Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
output=root/'data/stage1b_tamu_load_calendar_boundary_20261018_r1'
source=root/'data/stage1b_tamu_load_raw_20261018_r1'
schema='stage1b_tamu_load_calendar_boundary_20261018_r1'
signal='causally_filled_MW_minus_this_view_fitting_complete_observation_mean_MW'
header=json.loads(header_json)
names=('complete.json','source_scope.json','full_training/manifest.json',
    'train_janfeb_hold_marapr/manifest.json','train_janapr_hold_mayjun/manifest.json')
def small(path,limit):
    with path.open('rb') as stream:raw=stream.read(limit+1)
    if not 0<len(raw)<=limit:raise RuntimeError('TAMU original absent/oversized: '+path.name)
    return raw
fields=small(pathlib.Path(exit_name),4096).decode('utf-8').strip().split('\t')
if len(fields)!=3 or fields[2]!=token or int(fields[0])!=int(cache_exit):
    raise RuntimeError('TAMU original exit/token differs from exact terminal queue identity')
exit_code=int(fields[0]);epoch=float(fields[1])
report=dict(task_id='t8507',node=node,uid=1004,gid=1008,original_exit_code=exit_code,
    original_exit_identity_matches=True,original_finished_epoch=epoch,arrays_read=False,
    old_source_audit=False,scientific_acceptance=False)
if exit_code:
    with pathlib.Path(log_name).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='NEW_TAMU_BOUNDARY_FAILED_ORIGINAL_EXIT_LOG_ONLY',
        combined_log=dict(path=log_name,bytes=size,tail_bytes=len(tail),tail=tail.decode('utf-8','replace')),
        output_JSONs_read=False)
else:
    originals=[];records={};total=0
    for name in names:
        raw=small(output/name,16384);total+=len(raw)
        if total>32768:raise RuntimeError('TAMU five original JSON total exceeds32KiB')
        value=json.loads(raw)
        if not isinstance(value,dict):raise RuntimeError('TAMU original is not a JSON object')
        records[name]=value
        originals.append(dict(name=name,remote_path=str(output/name),bytes=len(raw),
            sha256=hashlib.sha256(raw).hexdigest(),data_base64=base64.b64encode(raw).decode('ascii')))
    complete=records['complete.json'];scope=records['source_scope.json']
    expected=dict(schema=schema,state='TRAINING_BOUNDARY_PUBLISHED_ONLY',scale_id='tamu_load_N1125',
        source=str(source),source_unit='MW',model_signal=signal,scheduler_task_id='t8507',node=node,uid=1004,gid=1008,
        delivered_header=header,validation_or_future_numeric_cells_parsed=False,nontraining_cells_mechanically_tokenized=True,
        future_access_isolation_established=False,old_cache_or_full_window_eligibility_used=False,
        graph_fit=False,spectral_computation=False,deployment_selection=False,source_files_modified=False,scientific_acceptance=False)
    if any(complete.get(key)!=value for key,value in expected.items()):raise RuntimeError('TAMU original complete scope differs')
    roles=complete['calendar_roles']
    for role,first,stop in (('training',0,4368),('validation',4368,6576),('future',6576,8784)):
        if roles[role]['half_open_rows']!=[first,stop] or roles[role]['count']!=stop-first:
            raise RuntimeError('TAMU original calendar partition differs')
    source_expected=dict(source=str(source),source_csv=str(source/'Time Series/ACTIVISg2000_load_time_series_MW.csv'),
        source_publication=str(source/'complete.json'),delivered_header=header,full_calendar_rows=8784,
        calendar_continuous_hourly=True,calendar_timezone='source_unspecified_preserved_calendar_labels',
        all_contribution_bus_ids_in_static_bus_table=True,training_numeric_rows=4368,
        validation_or_future_numeric_cells_parsed=False,nontraining_cells_mechanically_tokenized=True,
        future_access_isolation_established=False,source_first_copy_reverified=False,
        branch_values_read=False,old_cache_or_full_window_eligibility_used=False)
    if any(scope.get(key)!=value for key,value in source_expected.items()):
        raise RuntimeError('TAMU original source_scope actual fields differ')
    if scope['training_contribution_quality']!=complete['training_contribution_quality']:
        raise RuntimeError('TAMU original training quality summaries differ')
    for view,rows,held_rows in (('full_training',4368,None),('train_janfeb_hold_marapr',1440,1464),('train_janapr_hold_mayjun',2904,1464)):
        manifest=records[view+'/manifest.json'];summary=manifest['summary']
        n=summary['retained_buses'];c=summary['retained_contributions'];candidate=header['distinct_BUS_I']
        if (any(manifest.get(key)!=value for key,value in dict(schema=schema,scale_id='tamu_load_N1125',source=str(source),
                source_unit='MW',validation_or_future_numeric_cells_parsed=False,old_cache_or_full_window_eligibility_used=False).items())
                or summary!=complete['views'][view] or summary['name']!=view or summary['candidate_buses']!=candidate
                or not 2<=n<=candidate or not n<=c<=header['MW_contribution_columns'] or summary['train_rows']!=rows
                or summary['source_unit']!='MW' or summary['model_signal']!=signal
                or summary['zero_load_is_valid_observation'] is not True or summary['standard_deviation_scaling'] is not False
                or summary['log1p_applied'] is not False):raise RuntimeError('TAMU original fitting view definition differs')
        axes={'node_ids.npy':([n],'int64'),'candidate_bus_ids.npy':([candidate],'int64'),
            'candidate_activity_fraction.npy':([candidate],'float64'),'candidate_complete_observation_fraction.npy':([candidate],'float64'),
            'candidate_eligible.npy':([candidate],'bool'),'contribution_bus_ids.npy':([c],'int64'),
            'contribution_load_ids.npy':([c],'int64'),'train_load_mw.npy':([rows,n],'float64'),
            'train_observed.npy':([rows,n],'bool'),'train_contribution_observed.npy':([rows,c],'bool'),
            'train_center_mw.npy':([n],'float64'),'train_model_input_centered_mw.npy':([rows,n],'float64'),
            'train_timestamps_us.npy':([rows],'int64')}
        if held_rows is not None:
            if summary['held_rows']!=held_rows or summary['held_role']!='training_internal_roll_forward_only':
                raise RuntimeError('TAMU original held-training view rows differ')
            axes.update({'held_training_load_mw.npy':([held_rows,n],'float64'),'held_training_observed.npy':([held_rows,n],'bool'),
                'held_training_contribution_observed.npy':([held_rows,c],'bool'),
                'held_training_model_input_centered_mw.npy':([held_rows,n],'float64'),'held_training_timestamps_us.npy':([held_rows],'int64')})
        if set(manifest['artifacts'])!=set(axes) or any(manifest['artifacts'][name]!=dict(shape=shape,dtype=dtype)
                for name,(shape,dtype) in axes.items()):raise RuntimeError('TAMU original array metadata axes differ')
    report.update(state='FIVE_NEW_TAMU_BOUNDARY_ORIGINALS_CAPTURE_COMPLETE_ONLY',originals=originals,
        original_bytes=total,output_JSONs_read=True,retained_node_counts_not_assumed=True)
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode('utf-8'))>65536:raise RuntimeError('TAMU terminal response exceeds64KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write("\n")


def terminal_task():
    receipt = json.loads(Path(str(DISPATCH) + ".receipt.json").read_text())
    prepared = json.loads(Path(str(DISPATCH) + ".prepared.json").read_text())
    expected = dict(state="NEW_TAMU_LOAD_BOUNDARY_SUBMITTED_ONLY", task_id=TASK, signature=SIGNATURE,
        output=OUTPUT, allowed_nodes=[f"node{i:03d}" for i in range(1, 7)], scientific_acceptance=False,
        source_upload_record="logs/stage1b_tamu_load_source_stream_upload_20261018_r1.disposition.json")
    if any(receipt.get(key) != value for key, value in expected.items()):
        raise RuntimeError("sole TAMU boundary submission receipt differs")
    tasks = [item for item in json.loads(QUEUE.read_text())["tasks"] if item.get("id") == TASK]
    if (len(tasks) != 1 or tasks[0].get("signature") != SIGNATURE or tasks[0].get("cmd") != prepared["task"]["command"]
            or tasks[0].get("cwd") != ROOT or prepared.get("state") != "NEW_TAMU_LOAD_BOUNDARY_PREPARED_NOT_SUBMITTED"
            or prepared["task"]["output"] != OUTPUT or prepared["task"]["allowed_nodes"] != expected["allowed_nodes"]):
        raise RuntimeError("exact TAMU boundary local task/prepared command differs")
    task = tasks[0]
    if task.get("status") not in ("done", "failed") or type(task.get("exit_code")) is not int:
        return None, None
    if task.get("node") != NODE or not task.get("exit_status_path") or not task.get("exit_status_token") or not task.get("log_path"):
        raise RuntimeError("TAMU terminal actual node/original exit/log identity unavailable")
    return task, prepared["source_publication"]["publication"]["load_header"]


def copy_originals(observed):
    originals = observed.get("originals", [])
    if ([item.get("name") for item in originals] != list(FILES)
            or sum(item["bytes"] for item in originals) != observed["original_bytes"]
            or observed["original_bytes"] > 32768):
        raise RuntimeError("TAMU retained five-original scope/byte counts differ")
    for item in originals:
        raw = base64.b64decode(item["data_base64"], validate=True)
        if item.get("remote_path") != OUTPUT + "/" + item["name"] or not 0 < len(raw) == item["bytes"] <= 16384:
            raise RuntimeError("TAMU original path/byte count differs")
        spec = pull.make_spec(remote_path=item["remote_path"], local_path=DESTINATION + "/" + item["name"],
            expected_sha256=item["sha256"], expected_bytes=len(raw), repo_root=LOCAL,
            origin="first exact t8507 terminal original JSON response")
        temporary = pull.create_owned_temp(spec.local_path, LOCAL)
        try:
            with temporary.open("wb") as stream:
                stream.write(raw)
            pull.verify_download(temporary, spec, len(raw))
            pull.install_exclusively(temporary, spec, LOCAL)
        finally:
            temporary.unlink(missing_ok=True)


def run_once():
    if Path.cwd().resolve() != LOCAL.resolve() or (LOCAL / DESTINATION).exists():
        raise RuntimeError("canonical cwd and unused original destination required")
    task, header = terminal_task()
    if task is None:
        return dict(state="LOCAL_TAMU_NOT_TERMINAL_NO_INTENT_OR_SESSION", task_id=TASK)
    save("intent", dict(state="NEW_T8507_TERMINAL_READBACK_CONSUMED_BEFORE_SESSION", task_id=TASK, node=NODE,
        files=list(FILES), per_file_bytes_max=16384, original_total_bytes_max=32768, response_bytes_max=65536))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.KeyObservationSession(keys) as session:
        reply = session.node(NODE, access.transport.python_command(SOURCE, NODE, task["exit_status_path"],
            task["exit_status_token"], str(task["exit_code"]), task["log_path"], json.dumps(header),
            environment={"PYTHONDONTWRITEBYTECODE": "1"}), timeout=45)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 65536:
            raise RuntimeError("TAMU terminal response incomplete; stop without replay or later remote action")
        observed = json.loads(reply.stdout)
    expected = dict(task_id=TASK, node=NODE, uid=1004, gid=1008, original_exit_code=task["exit_code"],
        original_exit_identity_matches=True, arrays_read=False, old_source_audit=False, scientific_acceptance=False)
    if any(observed.get(key) != value for key, value in expected.items()):
        raise RuntimeError("TAMU terminal retained response identity differs")
    if task["exit_code"]:
        if observed.get("state") != "NEW_TAMU_BOUNDARY_FAILED_ORIGINAL_EXIT_LOG_ONLY" or observed.get("output_JSONs_read") is not False:
            raise RuntimeError("TAMU failed terminal observation scope differs")
        return observed
    if observed.get("state") != "FIVE_NEW_TAMU_BOUNDARY_ORIGINALS_CAPTURE_COMPLETE_ONLY":
        raise RuntimeError("TAMU success original response incomplete")
    copy_originals(observed)
    return dict(state="FIVE_NEW_TAMU_BOUNDARY_ORIGINALS_COPIED_BYTE_VERIFIED_ONLY", task_id=TASK, node=NODE,
        destination=DESTINATION, original_exit_code=0, original_exit_identity_matches=True,
        original_files=5, original_bytes=observed["original_bytes"], arrays_read=False, scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="LOCAL_T8507_TERMINAL_READBACK_SCOPE_ONLY", task_id=TASK, files=FILES,
            destination=DESTINATION, per_file_bytes_max=16384, original_total_bytes_max=32768, response_bytes_max=65536)))
        return 0
    code = 2
    try:
        report = run_once()
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_NEW_T8507_READBACK_NO_LATER_REMOTE_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if report["state"] != "LOCAL_TAMU_NOT_TERMINAL_NO_INTENT_OR_SESSION":
        save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
