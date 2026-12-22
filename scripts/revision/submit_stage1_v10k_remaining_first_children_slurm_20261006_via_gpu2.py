"""Read-only admission by default; --submit consumes one first-child target once."""

from __future__ import annotations

import argparse
import base64
import json
import os
import shlex
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport
import submit_stage1_v10k_slot3_slurm_r3_via_gpu2 as base
import submit_stage1_v10k_postpilot_slurm_20261006_via_gpu2 as approved_control
import stage1_v10k_remaining_first_children_slurm_runner_20261006 as worker

LOCAL_ROOT = Path(__file__).resolve().parents[2]
REMOTE_ROOT = worker.ROOT.as_posix()
Session = transport.Session
LAUNCHER_REL = Path("scripts/revision/launch_stage1_v10k_remaining_first_children_slurm_20261006.sh")
NODE_OBSERVATION = approved_control.NODE_OBSERVATION
SAVE_RECEIPT = approved_control.SAVE_RECEIPT


def local_attempt_paths(sequence):
    if sequence not in worker.SEQUENCES:
        raise base.SubmissionError("only first children 9/11/13/15/17/19 are supported")
    stem = f"logs/stage1_v10k_remaining_first_child_seq{sequence}_actual_20261006"
    return Path(stem + ".intent.json"), Path(stem + ".receipt.json")


def save_local_record(relative, payload):
    path = LOCAL_ROOT / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def local_contract(sequence, node):
    if node not in worker.engine.CPU_NODES:
        raise base.SubmissionError("first children require node001-node006")
    release = json.loads((LOCAL_ROOT / worker.RELEASE_REL).read_text(encoding="utf-8"))
    configuration = json.loads((LOCAL_ROOT / worker.CONFIG_REL).read_text(encoding="utf-8"))
    batch_bytes = (LOCAL_ROOT / worker.release_builder.BATCH_REL).read_bytes()
    task = worker.task_binding(configuration, sequence, batch_bytes, release)
    control = next(item for item in release["evidence_files"]
                   if item["remote_relative_path"] == worker.release_builder.BATCH_REL)
    if not 0 < len(batch_bytes) <= 65536 or control["size"] != len(batch_bytes):
        raise base.SubmissionError("frozen batch control size differs")
    snapshot = worker.snapshot_relative(sequence)
    files = {(snapshot / Path(relative)).as_posix(): base.sha256_bytes((LOCAL_ROOT / relative).read_bytes())
             for relative in worker.BUNDLE_FILES}
    launcher = (LOCAL_ROOT / LAUNCHER_REL).read_text(encoding="utf-8")
    for text in ("#SBATCH --partition=cpu", "#SBATCH --nodes=1", "#SBATCH --ntasks=1",
                 "#SBATCH --cpus-per-task=24", "#SBATCH --mem=64G", "#SBATCH --time=1-00:00:00",
                 "#SBATCH --no-requeue", "S1_V10K_SEQUENCE", "S1_MANIFEST_SHA256",
                 "stage1_v10k_remaining_first_children_slurm_runner_20261006.py"):
        if text not in launcher:
            raise base.SubmissionError("first-child launcher contract differs: " + text)
    if files[(snapshot / "scripts/revision/stage1_slepc_spectrum_slice.py").as_posix()] != worker.v3.EXPECTED_SOLVER_SHA256:
        raise base.SubmissionError("accepted scientific solver source differs")
    return dict(sequence=sequence, task=task, prefix=task["prefix"], interval=task["interval"],
        requested_node=node, job_name=f"s1-v10k-postpilot-seq{sequence}", release=release,
        configuration=configuration, files=files, code_snapshot=snapshot.as_posix(),
        prepared_control_file=dict(control, body_b64=base64.b64encode(batch_bytes).decode()),
        scientific_dependencies={relative.as_posix(): digest for relative, digest in worker.v3.EXPECTED_HASHES.items()},
        cache_relative_path=worker.v3.CACHE_REL.as_posix(), cache_bytes=transport.EXPECTED_CACHE_BYTES,
        **worker.SETTINGS)


# The established generic target/admission checks are unchanged; only the
# frozen first-child relationship above them is specific to this new entry.
REMOTE_PREFLIGHT = r'''
import base64, csv, fcntl, hashlib, io, json, pathlib, re, subprocess, sys
root=pathlib.Path(sys.argv[1]); contract=json.loads(sys.argv[2]); installed=sys.argv[3]=='1'
ns={'__name__':'release_check','__file__':str(root/'scripts/revision/build_stage1_v10k_post_pilot_release_20261006.py')}
exec(compile(sys.argv[4],'<settled-release-reader>','exec'),ns)
ns['verify_release_record'](contract['release'])
prepared=contract['prepared_control_file']; body=base64.b64decode(prepared['body_b64'],validate=True)
binding=next(item for item in contract['release']['evidence_files'] if item['remote_relative_path']==ns['BATCH_REL'])
if (prepared['remote_relative_path']!=ns['BATCH_REL'] or prepared['sha256']!=ns['BATCH_SHA256']
        or not 0<len(body)<=65536 or len(body)!=prepared['size'] or hashlib.sha256(body).hexdigest()!=prepared['sha256']
        or any(prepared[key]!=binding[key] for key in ('remote_relative_path','sha256','size'))):
    raise RuntimeError('frozen batch binding differs')
rows={int(row['sequence']):row for row in csv.DictReader(io.StringIO(body.decode('utf-8-sig')))}
number=contract['sequence']; task=contract['task']; row=rows[number]
if (number not in (9,11,13,15,17,19) or task['sequence']!=number
        or contract['prefix']!=row['proposed_prefix'] or task['prefix']!=contract['prefix']
        or contract['interval']!=[float(row['lower']),float(row['upper'])] or task['interval']!=contract['interval']
        or task['parent_prefix']!=row['parent_prefix'] or task['child_index']!=1
        or task['execution_role']!='parallel_v3_regular' or task['dependency_sequence'] is not None
        or task['dependency_prefix'] is not None or row['depends_on']!='parallel_v3_three_way_pilot_terminal_pass'
        or contract['job_name']!='s1-v10k-postpilot-seq'+str(number)):
    raise RuntimeError('frozen first-child coordinate differs')
release_missing=[]; release_mismatched=[]; control_uninstalled=False
for item in contract['release']['evidence_files']:
    path=root/item['remote_relative_path']
    if not path.is_file():
        if item['remote_relative_path']==ns['BATCH_REL'] and not installed: control_uninstalled=True
        else: release_missing.append(item['remote_relative_path'])
    elif path.stat().st_size!=item['size']: release_mismatched.append(item['remote_relative_path'])
    elif hashlib.sha256(path.read_bytes()).hexdigest()!=item['sha256']: release_mismatched.append(item['remote_relative_path'])
prefix=contract['prefix']; result=root/'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2'
targets=[result/(prefix+suffix) for suffix in ('.json','.npz','.time.txt')]
targets += [root/'.slurm_claims/stage1_v10k'/prefix, root/'.slurm_submit_intents/stage1_v10k'/(prefix+'.json'),
    root/'.slurm_submit_receipts/stage1_v10k'/(prefix+'.json'), root/'.direct_claims/stage1_v10k'/prefix,
    root/'.direct_launch_intents/stage1_v10k'/(prefix+'.json'), root/'.direct_transition_claims/stage1_v10k_by_prefix'/prefix]
existing=[str(path) for path in targets if path.exists()]
coordinate=prefix.removeprefix('all4_w10_').removesuffix('_recert_r2')
for family in ('.slurm_runs/stage1_v10k','.direct_runs/stage1_v10k','.direct_dispatches/stage1_v10k',
        '.slurm_claims/stage1_v10k','.slurm_submit_intents/stage1_v10k','.slurm_submit_receipts/stage1_v10k',
        '.direct_claims/stage1_v10k','.direct_launch_intents/stage1_v10k',
        '.direct_transition_claims/stage1_v10k_by_prefix'):
    existing.extend(str(path) for path in (root/family).glob('*'+coordinate+'*'))
existing.extend(str(path) for path in result.glob('*'+coordinate+'*'))
if (root/'.direct_locks/stage1_v10k_orphan_block.json').exists(): existing.append('legacy_orphan_block')
existing.extend(str(path) for path in (root/'.direct_locks/stage1_v10k_orphans').glob('*.json'))
if (root/contract['code_snapshot']).exists() and not installed: existing.append(contract['code_snapshot'])
missing=[]; mismatched=[]
for relative,expected in contract['files'].items():
    path=root/relative
    if not path.is_file(): missing.append(relative)
    elif hashlib.sha256(path.read_bytes()).hexdigest()!=expected: mismatched.append(relative)
dependency_mismatch=[]
for relative,expected in contract['scientific_dependencies'].items():
    path=root/relative
    if relative==contract['cache_relative_path']:
        if not path.is_file() or path.stat().st_size!=contract['cache_bytes']: dependency_mismatch.append(relative)
    elif not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=expected: dependency_mismatch.append(relative)
query=subprocess.run(['squeue','-h','-o','%A|%u|%j|%T|%N'],capture_output=True,text=True,timeout=30)
if query.returncode: raise RuntimeError('squeue failed: '+query.stderr)
queue=[line.split('|') for line in query.stdout.splitlines() if line.strip()]
pattern=re.compile(r'(?:slepc|v10k|s1.*slice|stage1.*slice)',re.I)
peers=[row for row in queue if len(row)==5 and pattern.search(row[2])]
bad_peers=[row for row in peers if row[1]!='zhengliang01' or not row[2].startswith('s1-v10k-postpilot-')
           or row[4] not in [f'node{i:03d}' for i in range(1,7)]]
node=contract['requested_node']; node_queue=[row for row in queue if len(row)==5 and row[4]==node]
sinfo=subprocess.run(['sinfo','-N','-h','-n',node,'-o','%N|%T|%O|%e|%m|%c'],capture_output=True,text=True,timeout=30)
if sinfo.returncode: raise RuntimeError('sinfo failed: '+sinfo.stderr)
fields=sinfo.stdout.strip().split('|'); node_ok=False
if len(fields)==6:
    try: node_ok=(fields[0]==node and fields[1]=='idle' and float(fields[2])<=18
                  and int(fields[3])>=98304 and int(fields[4])>=65536 and int(fields[5])>=24)
    except ValueError: pass
def available(path,mode,absent_is_unoccupied=False):
    if not path.is_file(): return absent_is_unoccupied
    with path.open('r+b',buffering=0) as stream:
        try: fcntl.flock(stream.fileno(),mode|fcntl.LOCK_NB)
        except OSError: return False
        fcntl.flock(stream.fileno(),fcntl.LOCK_UN); return True
legacy=available(root/'.direct_locks/stage1_v10k.lock',fcntl.LOCK_SH)
node_lock=available(root/'.direct_locks/resources'/(node+'.v10k.lock'),fcntl.LOCK_EX,True)
payload=dict(existing=existing,missing=missing,mismatched=mismatched,peers=peers,node_queue=node_queue,
    node_observation=sinfo.stdout.strip(),node_ok=node_ok,legacy_shared_guard_available=legacy,
    node_lock_available=node_lock,release_bytes_bound=True,scientific_dependency_mismatch=dependency_mismatch,
    missing_release_evidence=release_missing,mismatched_release_evidence=release_mismatched,
    prepared_control_file_uninstalled=control_uninstalled)
print(json.dumps(payload,sort_keys=True))
if existing or mismatched or release_missing or release_mismatched or dependency_mismatch or bad_peers or len(peers)>=6 or node_queue or not node_ok or not legacy or not node_lock: raise SystemExit(20)
if installed and missing: raise SystemExit(21)
'''


def preflight(session, contract, installed=False):
    source = (LOCAL_ROOT / "scripts/revision/build_stage1_v10k_post_pilot_release_20261006.py").read_text(encoding="utf-8")
    reply = session.login(transport.python_command(REMOTE_PREFLIGHT, REMOTE_ROOT, json.dumps(contract),
        "1" if installed else "0", source, environment={"PYTHONDONTWRITEBYTECODE": "1"})).require("first-child release/admission")
    payload = json.loads(reply.stdout)
    jobs = {row[0]: row[4] for row in payload["peers"]}
    observations = []
    for node in transport.ALL_NODES:
        observed = json.loads(session.node(node, transport.python_command(NODE_OBSERVATION, node,
            environment={"PYTHONDONTWRITEBYTECODE": "1"}), timeout=60).require("V10k process observation").stdout)
        if any(item["job_id"] not in jobs or jobs[item["job_id"]] != node for item in observed["processes"]):
            raise base.SubmissionError("unreconciled V10k process on " + node)
        if node == contract["requested_node"] and (observed["mem_available_kib"] < 100663296
                or observed["load_1m"] > 18 or observed["logical_cpus"] < 24 or observed["processes"]):
            raise base.SubmissionError("requested CPU node lacks unchanged live admission")
        observations.append(observed)
    payload["node_observations"] = observations
    if installed:
        launcher = f"{REMOTE_ROOT}/{contract['code_snapshot']}/{LAUNCHER_REL.as_posix()}"
        test = shlex.join(["sbatch", "--test-only", f"--nodelist={contract['requested_node']}", launcher])
    else:
        encoded = base64.b64encode((LOCAL_ROOT / LAUNCHER_REL).read_bytes()).decode()
        test = "printf %s " + shlex.quote(encoded) + " | base64 -d | " + shlex.join([
            "sbatch", "--test-only", f"--nodelist={contract['requested_node']}"])
    session.login(test).require("first-child Slurm test-only admission")
    return payload


def install(session, contract):
    snapshot = worker.snapshot_relative(contract["sequence"])
    control = contract["prepared_control_file"]
    payloads = [(control["remote_relative_path"], base64.b64decode(control["body_b64"]), 0o440)]
    payloads.extend(((snapshot / Path(relative)).as_posix(), (LOCAL_ROOT / relative).read_bytes(),
        0o755 if Path(relative) == LAUNCHER_REL else 0o644) for relative in worker.BUNDLE_FILES)
    manifest = json.dumps(contract, sort_keys=True).encode() + b"\n"
    payloads.append((worker.manifest_relative(contract["sequence"]).as_posix(), manifest, 0o440))
    for relative, data, mode in payloads:
        session.login(transport.python_command(base.INSTALL_FILE, REMOTE_ROOT, relative, base.sha256_bytes(data),
            base64.b64encode(data).decode(), f"{mode:o}", environment={"PYTHONDONTWRITEBYTECODE": "1"})).require("exclusive first-child install")
    return base.sha256_bytes(manifest)


def main(argv=None):
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments[:1] == ["--scheduleurm-seq19"]:
        import prepare_submit_stage1_v10k_seq19_scheduleurm_once_20261020_r3 as scheduleurm_seq19
        return scheduleurm_seq19.main(arguments[1:])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sequence", type=int, choices=worker.SEQUENCES, required=True)
    parser.add_argument("--node", choices=worker.engine.CPU_NODES, required=True)
    parser.add_argument("--submit", action="store_true")
    args = parser.parse_args(argv)
    local_consumed = installation_attempted = attempted = called = False
    run_id = ""
    task = {}
    receipt_rel = None
    try:
        contract = local_contract(args.sequence, args.node)
        task = contract["task"]
        run_id = worker.explicit.run_id_prefix(task) + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
        if args.submit:
            intent_rel, receipt_rel = local_attempt_paths(args.sequence)
            if any((LOCAL_ROOT / relative).exists() for relative in (intent_rel, receipt_rel)):
                local_consumed = True
                receipt_rel = None  # Never replace the receipt for a previous invocation.
                raise base.SubmissionError("target actual-mode dispatch already consumed; automatic replay forbidden")
            local_consumed = True
            save_local_record(intent_rel, dict(state="ACTUAL_ENTRY_DISPATCH_STARTED", sequence=args.sequence,
                prefix=task["prefix"], node=args.node, run_id=run_id, automatic_retry_forbidden=True,
                local_actual_dispatch_consumed=True, scientific_computation_performed=False))
        with Session() as session:
            observed = preflight(session, contract)
            if not args.submit:
                print(json.dumps(dict(state="PREFLIGHT_OK", sequence=args.sequence, write_performed=False,
                    scientific_computation_performed=False, remote=observed), sort_keys=True))
                return 0
            installation_attempted = True
            manifest_hash = install(session, contract)
            preflight(session, contract, installed=True)
            intent = dict(state="SUBMIT_INTENT", sequence=args.sequence, prefix=task["prefix"], run_id=run_id,
                contract=contract, execution_manifest_sha256=manifest_hash, automatic_retry_forbidden=True)
            attempted = True
            session.login(transport.python_command(base.CREATE_INTENT, REMOTE_ROOT, json.dumps(intent),
                environment={"PYTHONDONTWRITEBYTECODE": "1"})).require("exclusive Stage1 first-child intent")
            launcher = f"{REMOTE_ROOT}/{contract['code_snapshot']}/{LAUNCHER_REL.as_posix()}"
            command = shlex.join(["sbatch", "--parsable", f"--nodelist={args.node}", f"--job-name={contract['job_name']}",
                f"--comment={run_id}", f"--export=ALL,S1_V10K_SEQUENCE={args.sequence},S1_V10K_RUN_ID={run_id},S1_MANIFEST_SHA256={manifest_hash}",
                f"--output={REMOTE_ROOT}/logs/{run_id}_%j.out", f"--error={REMOTE_ROOT}/logs/{run_id}_%j.err", launcher])
            called = True
            reply = session.login(command).require("single Stage1 first-child sbatch")
            job_id = base.parse_job_id(reply.stdout)
            receipt = dict(state="SUBMITTED", sequence=args.sequence, prefix=task["prefix"], run_id=run_id,
                job_id=job_id, node=args.node, execution_manifest_sha256=manifest_hash,
                local_actual_dispatch_consumed=True, installation_attempted=True, submit_intent_attempted=True,
                sbatch_called=True, automatic_retry_forbidden=True, scientific_computation_performed=None)
            session.login(transport.python_command(SAVE_RECEIPT, REMOTE_ROOT, json.dumps(receipt),
                environment={"PYTHONDONTWRITEBYTECODE": "1"})).require("retain first-child submit receipt")
            save_local_record(receipt_rel, receipt)
            print(json.dumps(receipt, sort_keys=True))
            return 0
    except Exception as exc:
        failure = dict(state="UNKNOWN_SUBMITTED" if called else "UNKNOWN_ACTIVE" if installation_attempted or attempted else "BLOCKED",
            error=str(exc), error_type=type(exc).__name__, sequence=args.sequence, node=args.node,
            prefix=task.get("prefix"), run_id=run_id, local_actual_dispatch_consumed=local_consumed,
            installation_attempted=installation_attempted, submit_intent_attempted=attempted, sbatch_called=called,
            automatic_retry_forbidden=local_consumed or installation_attempted or attempted,
            scientific_computation_performed=None if called else False)
        if local_consumed and receipt_rel is not None:
            try:
                save_local_record(receipt_rel, failure)
            except Exception as receipt_exc:
                failure["local_receipt_error_type"] = type(receipt_exc).__name__
        print(json.dumps(failure, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
