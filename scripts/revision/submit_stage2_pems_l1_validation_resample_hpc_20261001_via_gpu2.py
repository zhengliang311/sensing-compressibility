"""Held isolated paired entry; --submit remains the sole future submission attempt."""

from __future__ import annotations

import argparse
import ast
import base64
from copy import deepcopy
import hashlib
import json
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as direct

LOCAL_ROOT = Path(__file__).resolve().parents[2]
ATTEMPT_ID = "stage2_pems_l1_validation_resample_hpc_20261001"
MANIFEST_REL = Path(f"configs/{ATTEMPT_ID}.json")
LAUNCHER_REL = Path(f"scripts/revision/launch_{ATTEMPT_ID}.sh")
PLAN_REL = Path("configs/stage2_pems_l1_validation_resample_plan_20260930.json")
REMOTE_ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2"
REMOTE_PYTHON = direct.REMOTE_PYTHON
JOB_NAME = "s2-pems-l1-paired639"
Session = direct.Session


class SubmissionError(RuntimeError):
    """This CPU entry cannot currently be admitted."""

    def __init__(self, message: str, *, automatic_retry_forbidden: bool = False) -> None:
        super().__init__(message)
        self.automatic_retry_forbidden = automatic_retry_forbidden


def install_file_literal() -> str:
    source = LOCAL_ROOT / "scripts/revision/submit_stage1_v10k_slot3_slurm_r3_via_gpu2.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    return ast.literal_eval(next(node.value for node in tree.body if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "INSTALL_FILE" for target in node.targets)))


def parse_job_id(text: str) -> str:
    match = re.fullmatch(r"^(?P<job>[1-9][0-9]*)(?:;[A-Za-z0-9_.-]+)?$", text.strip())
    if not match:
        raise ValueError(f"unparseable sbatch --parsable output: {text!r}")
    return match.group("job")


def local_contract() -> dict:
    manifest = json.loads((LOCAL_ROOT / MANIFEST_REL).read_bytes())
    plan = json.loads((LOCAL_ROOT / PLAN_REL).read_bytes())
    expected_slurm = dict(job_name=JOB_NAME, partition="cpu", nodelist="node004", nodes=1,
                          tasks=1, cpus_per_task=12, memory_gib=176, walltime="2-00:00:00", requeue=False)
    if (manifest["schema"] != "stage2_pems_l1_validation_resample_hpc_entry_v1"
        or manifest["attempt_id"] != ATTEMPT_ID or manifest["remote_root"] != REMOTE_ROOT
        or manifest["python"] != REMOTE_PYTHON or manifest["slurm"] != expected_slurm
        or manifest["preparation_plan_relative"] != PLAN_REL.as_posix()
        or manifest["snapshot_relative"] != f"code_snapshots/{ATTEMPT_ID}"
        or manifest["worker_module"] != "scripts.revision.stage2_pems_l1_validation_resample_file_worker"
        or manifest["process_memory_limit_bytes"] != 160 * 1024**3
        or manifest["node_admission"] != dict(minimum_available_memory_bytes=176 * 1024**3,
            maximum_load_1m=12.0, required_slurm_state="idle", required_node_queue_empty=True)):
        raise SubmissionError("CPU allocation differs from the fixed entry")
    expected_seeds = {"train_only_sample_lmmse": [0], "train_only_laplacian_tikhonov": [0],
                      "true_none": list(range(5)), "spectral_only": list(range(5)),
                      "train_only_graph_support": list(range(5))}
    expected_inputs = dict(
        service_manifest=f"{REMOTE_ROOT}/data/stage2_pems_l1_stage1_guided_service_py310_r1/service_manifest.json",
        service_binding=f"{REMOTE_ROOT}/data/stage2_pems_l1_stage1_guided_service_py310_r1/service_binding.json",
        scientific_requirements=f"{REMOTE_ROOT}/data/stage2_pems_l1_scientific_requirements_formal_20260913_r2/scientific_requirements.json")
    if ({row["decoder_id"]: row["model_seeds"] for row in plan["decoder_bundles"]} != expected_seeds
        or plan["inputs"] != expected_inputs
        or plan["formal_budget_ks"] != [19, 47, 73, 94, 109, 140, 145, 181, 187, 218, 281, 290, 435, 468, 580, 655]
        or plan["resampling"] != dict(scheme="paired_spatiotemporal_block_bootstrap",
            replicate_count=639, root_seed=20260912, time_block_length=288,
            definition_source="existing_scientific_requirements_unchanged")
        or plan["output_directory"] != f"{REMOTE_ROOT}/data/stage2_pems_l1_validation_resample_formal_20260930_r1"):
        raise SubmissionError("preparation plan differs from the existing scientific design")
    expected_modules = {"stage2_pems_l1_validation_resample_file_worker.py",
                        "stage2_validation_curve_resample_bundle.py", "stage2_retention_service_validation.py",
                        "stage2_stage1_guided_complete_ranking.py", "hpc_compute_guard.py"}
    if set(manifest["source_files"]) != {f"scripts/revision/{name}" for name in expected_modules}:
        raise SubmissionError("CPU source closure differs")
    for relative, digest in manifest["source_files"].items():
        if hashlib.sha256((LOCAL_ROOT / relative).read_bytes()).hexdigest() != digest:
            raise SubmissionError(f"prepared CPU source changed: {relative}")
    launcher = (LOCAL_ROOT / LAUNCHER_REL).read_text(encoding="utf-8")
    runs = [(bundle["decoder_id"], run) for bundle in plan["decoder_bundles"] for run in bundle["runs"]]
    if len(runs) != 17 or len({run["prediction_directory"] for _, run in runs}) != 17:
        raise SubmissionError("preparation plan must contain the 17 distinct decoder runs")
    for decoder, bundle in zip(expected_seeds, plan["decoder_bundles"], strict=True):
        if bundle["decoder_id"] != decoder or [run["model_seed"] for run in bundle["runs"]] != expected_seeds[decoder]:
            raise SubmissionError("prediction run seeds differ from their decoder bundle")
        for run in bundle["runs"]:
            seed = run["model_seed"]
            if decoder == "train_only_sample_lmmse":
                suffix = "stage2_pems_l1_sample_lmmse_predictions_formal_20260912_r1"
            elif decoder == "train_only_laplacian_tikhonov":
                suffix = "stage2_pems_l1_graph_signal_predictions_formal_20260913_r2"
            else:
                date = ("20260929_r3" if seed < 2 else "20260930_extension") if decoder == "train_only_graph_support" else ("20260923_r1" if seed == 0 else "20260930_baseline_extension")
                suffix = f"stage2_pems_l1_transformer_all_{decoder}_seed{seed}_formal_{date}"
            if run["prediction_directory"] != f"{REMOTE_ROOT}/data/{suffix}":
                raise SubmissionError("prediction directory differs from the existing plan")
    required = ["#SBATCH --partition=cpu", "#SBATCH --nodelist=node004", "#SBATCH --cpus-per-task=12",
                "#SBATCH --mem=176G", "#SBATCH --time=2-00:00:00", "#SBATCH --no-requeue",
                'cd "$CODE"', "assert_slurm_compute_context()", '-m ' + manifest["worker_module"],
                "--process-memory-limit-bytes 171798691840 --run"]
    required += [f'--prediction-directory "$DATA/{Path(run["prediction_directory"]).name}"' for _, run in runs]
    required += [f'--{key.replace("_", "-")} "$DATA/{value.removeprefix(REMOTE_ROOT + "/data/")}"'
                 for key, value in expected_inputs.items()]
    required += ['readonly OUTPUT="$DATA/stage2_pems_l1_validation_resample_formal_20260930_r1"',
                 '--output-directory "$OUTPUT"']
    if any(value not in launcher for value in required) or launcher.count("--prediction-directory ") != 17:
        raise SubmissionError("CPU launcher differs from the exact planned interface")
    relatives = [MANIFEST_REL, PLAN_REL, LAUNCHER_REL, *(Path(value) for value in manifest["source_files"])]
    files = {f'{manifest["snapshot_relative"]}/{relative.as_posix()}':
             hashlib.sha256((LOCAL_ROOT / relative).read_bytes()).hexdigest() for relative in relatives}
    return dict(manifest=manifest, plan=plan, files=files,
                launcher=f'{REMOTE_ROOT}/{manifest["snapshot_relative"]}/{LAUNCHER_REL.as_posix()}',
                sbatch_argv=['sbatch', '--parsable',
                            f'{REMOTE_ROOT}/{manifest["snapshot_relative"]}/{LAUNCHER_REL.as_posix()}'])


REMOTE_COMMON = r'''
import base64, hashlib, json, os, pathlib, re, subprocess, sys, time
class PriorSubmissionReceipt(RuntimeError): pass
def read_json(path):
    return json.loads(pathlib.Path(path).read_text())
def prediction_inventory_audit(plan):
    count=0
    for bundle in plan['decoder_bundles']:
        for run in bundle['runs']:
            directory=pathlib.Path(run['prediction_directory'])
            inventory=read_json(directory/'inventory.json')
            if inventory.get('schema')!='stage2_validation_prediction_artifact_inventory_v1':
                raise RuntimeError('prediction inventory schema differs: '+str(directory))
            coordinates=[]
            for record in inventory['artifacts']:
                metadata=read_json(directory/record['metadata_path'])
                if metadata.get('decoder_id')!=bundle['decoder_id']: continue
                if (metadata.get('partition')!='validation' or metadata.get('scientific_result') is not True
                    or metadata.get('k')!=record['k'] or metadata.get('model_seed')!=record['model_seed']
                    or not (directory/record['payload_path']).is_file()):
                    raise RuntimeError('prediction metadata or payload path differs: '+str(directory))
                coordinates.append((record['k'],record['model_seed']))
            expected=[(k,run['model_seed']) for k in plan['formal_budget_ks']]
            if sorted(coordinates)!=sorted(expected):
                raise RuntimeError('required prediction coordinates differ: '+str(directory))
            count+=len(coordinates)
    return dict(run_count=17,required_coordinate_count=count,prediction_payload_read=False)
def scheduler_audit(manifest):
    node=manifest['slurm']['nodelist']; job=manifest['slurm']['job_name']
    queue=subprocess.run(['squeue','-h','-u','zhengliang01','-o','%A|%j|%T|%N'],capture_output=True,text=True)
    if queue.returncode or any(line.split('|')[1]==job for line in queue.stdout.splitlines() if '|' in line):
        raise RuntimeError('paired-analysis queue is nonempty or unavailable')
    node_queue=subprocess.run(['squeue','-h','-w',node,'-o','%A|%j|%T|%N'],capture_output=True,text=True)
    if node_queue.returncode or node_queue.stdout.strip(): raise RuntimeError('CPU node queue is nonempty or unavailable')
    info=subprocess.run(['sinfo','-N','-h','-n',node,'-p','cpu','-o','%N|%T|%c|%m'],capture_output=True,text=True)
    rows=[line.split('|') for line in info.stdout.splitlines() if line.strip()]
    if (info.returncode or len(rows)!=1 or len(rows[0])!=4 or rows[0][0]!=node
        or rows[0][1].rstrip('*')!='idle' or int(rows[0][2])<manifest['slurm']['cpus_per_task']
        or int(rows[0][3])<manifest['slurm']['memory_gib']*1024):
        raise RuntimeError('CPU Slurm allocation is unavailable')
    return rows[0]
def remote_audit(contract,require_bundle):
    manifest=contract['manifest']; plan=contract['plan']; root=pathlib.Path(manifest['remote_root'])
    receipts=root/'.slurm_submit_intents/stage2_pems_l1_validation_resample'
    prior=list(receipts.glob('*.json')) if receipts.exists() else []
    if prior: raise PriorSubmissionReceipt('prior or uncertain paired-analysis submission receipt: '+str(prior))
    if pathlib.Path(plan['output_directory']).exists(): raise RuntimeError('analysis output already exists')
    if not (root/'logs').is_dir(): raise RuntimeError('existing HPC logs directory is missing')
    missing=[]
    for relative,digest in contract['files'].items():
        path=root/relative
        if not path.is_file(): missing.append(relative); continue
        if hashlib.sha256(path.read_bytes()).hexdigest()!=digest: raise RuntimeError('installed source differs: '+relative)
    if require_bundle and missing: raise RuntimeError('CPU snapshot is incomplete: '+str(missing))
    return dict(missing_snapshot_files=missing,node_observation=scheduler_audit(manifest))
'''

REMOTE_AUDIT = REMOTE_COMMON + r'''
try: print(json.dumps(remote_audit(json.loads(sys.argv[1]),sys.argv[2]=='1'),sort_keys=True))
except Exception as exc:
    print(json.dumps(dict(error=str(exc),automatic_retry_forbidden=isinstance(exc,PriorSubmissionReceipt)),sort_keys=True)); raise SystemExit(20)
'''

NODE_AUDIT = r'''
import json, os, pathlib, socket, sys
contract=json.loads(sys.argv[1]); manifest=contract['manifest']; installed=sys.argv[2]=='1'
if socket.gethostname().split('.',1)[0]!=manifest['slurm']['nodelist']: raise SystemExit('wrong CPU node')
memory={line.split(':')[0]:int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines()}
available=memory['MemAvailable']*1024; load=float(pathlib.Path('/proc/loadavg').read_text().split()[0])
paths=[manifest['python']]
if installed: paths += [manifest['remote_root']+'/'+relative for relative in contract['files']]
missing=[path for path in paths if not pathlib.Path(path).is_file()]
result=dict(available_memory_bytes=available,load_1m=load,logical_cpus=os.cpu_count(),missing_shared_paths=missing)
print(json.dumps(result,sort_keys=True))
if (available<manifest['node_admission']['minimum_available_memory_bytes']
    or load>manifest['node_admission']['maximum_load_1m'] or missing):
    raise SystemExit('CPU memory/load/shared-path admission failed')
'''

ATOMIC_SUBMIT = REMOTE_COMMON + r'''
import fcntl
contract=json.loads(sys.argv[1]); manifest=contract['manifest']; root=pathlib.Path(manifest['remote_root'])
lock_dir=root/'.slurm_submit_locks'; lock_dir.mkdir(parents=True,exist_ok=True)
lock=open(lock_dir/'stage2_pems_l1_validation_resample.lock','a+b',buffering=0)
try: fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
except OSError: raise SystemExit('paired-analysis submission admission is held')
remote_audit(contract,True)
node_reply=subprocess.run(['bash','-lc',sys.argv[2]],capture_output=True,text=True)
if node_reply.returncode: raise SystemExit('CPU final audit failed: '+node_reply.stdout+node_reply.stderr)
receipt=root/'.slurm_submit_intents/stage2_pems_l1_validation_resample'/(manifest['attempt_id']+'.json')
receipt.parent.mkdir(parents=True,exist_ok=True)
payload=dict(schema='stage2_pems_l1_validation_resample_submit_receipt_v1',attempt_id=manifest['attempt_id'],
             job_name=manifest['slurm']['job_name'],state='SUBMISSION_ATTEMPT_STARTED',automatic_retry_forbidden=True,
             created_at=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()))
fd=os.open(receipt,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o440)
with os.fdopen(fd,'w') as stream:
    json.dump(payload,stream,sort_keys=True); stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
reply=subprocess.run(contract['sbatch_argv'],capture_output=True,text=True)
job=reply.stdout.strip(); confirmed=reply.returncode==0 and re.fullmatch(r'[1-9][0-9]*(?:;[A-Za-z0-9_.-]+)?',job)
payload.update(state='SUBMITTED' if confirmed else 'UNKNOWN_SUBMITTED',sbatch_returncode=reply.returncode,
               stdout=job,stderr=reply.stderr.strip())
temp=receipt.with_suffix('.tmp')
with temp.open('x') as stream:
    json.dump(payload,stream,sort_keys=True); stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
os.chmod(temp,0o440); os.replace(temp,receipt)
print(json.dumps(dict(payload,receipt=str(receipt)),sort_keys=True),flush=True)
if not confirmed: raise SystemExit(30)
'''


def node_command(contract: dict, *, installed: bool) -> str:
    command = direct.python_command(NODE_AUDIT, json.dumps(contract), "1" if installed else "0",
                                    environment={"PYTHONDONTWRITEBYTECODE": "1"})
    return direct.Session.wrap_node("node004", command)


def run_audit(session, contract: dict, *, require_bundle: bool) -> dict:
    reply = session.login(direct.python_command(REMOTE_AUDIT, json.dumps(contract),
                          "1" if require_bundle else "0", environment={"PYTHONDONTWRITEBYTECODE": "1"}))
    payload = json.loads(reply.stdout)
    if reply.returncode:
        raise SubmissionError(f"CPU preflight blocked: {payload}",
                              automatic_retry_forbidden=payload.get("automatic_retry_forbidden", False))
    reply = session.login(node_command(contract, installed=require_bundle))
    if reply.returncode:
        raise SubmissionError(f"CPU node admission blocked: {reply.stdout}; {reply.stderr}")
    payload["node004"] = json.loads(reply.stdout)
    return payload


def test_admission(session, contract: dict, *, installed: bool, launcher_bytes: bytes | None = None) -> str:
    script = shlex.quote(contract["launcher"])
    pipe = ""
    if not installed:
        if launcher_bytes is None:
            if contract.get("state") == "PREPARATION_ONLY":
                raise SubmissionError("uninstalled isolated admission requires explicit local launcher bytes")
            launcher_bytes = (LOCAL_ROOT / LAUNCHER_REL).read_bytes()
        pipe = "printf %s " + shlex.quote(base64.b64encode(launcher_bytes).decode("ascii")) + " | base64 -d | "
    session.login("bash -n " + script if installed else pipe + "bash -n").require("CPU launcher Bash syntax")
    admission_argv = ['sbatch', '--test-only', *contract['sbatch_argv'][2:-1]]
    if installed:
        admission_argv.append(contract['sbatch_argv'][-1])
    return session.login(pipe + shlex.join(admission_argv)).require(
        "CPU Slurm test-only admission").stdout.strip()


def install_bundle(session, contract: dict) -> list[dict]:
    installed = []
    install_source = install_file_literal()
    prefix = contract["manifest"]["snapshot_relative"] + "/"
    for destination, digest in contract["files"].items():
        relative = Path(destination.removeprefix(prefix))
        reply = session.login(direct.python_command(install_source, REMOTE_ROOT, destination, digest,
            base64.b64encode((LOCAL_ROOT / relative).read_bytes()).decode("ascii"),
            "755" if relative == LAUNCHER_REL else "644", environment={"PYTHONDONTWRITEBYTECODE": "1"}))
        installed.append(json.loads(reply.require(f"exclusive CPU install {destination}").stdout))
    return installed


def install_isolated_members(session, contract: dict) -> list[dict]:
    """Unused preparation adapter for build_isolated_contract's byte members."""
    installed = []
    install_source = install_file_literal()
    for member in contract["install_members"]:
        destination = member["remote_relative_path"]
        reply = session.login(direct.python_command(install_source, REMOTE_ROOT, destination,
            member["sha256"], base64.b64encode(member["body"]).decode("ascii"), f'{member["mode"]:o}',
            environment={"PYTHONDONTWRITEBYTECODE": "1"}))
        installed.append(json.loads(reply.require(f"exclusive isolated CPU install {destination}").stdout))
    return installed


def isolated_remote_envelope(contract: dict) -> dict:
    """PREPARATION ONLY: unused JSON projection; byte install members stay local."""
    held_fields = ("allocation_root_bootstrap_provided", "named_entry_adaptation_complete",
                   "actual_execution_authorized", "write_performed", "scientific_computation_performed")
    if contract.get("state") != "PREPARATION_ONLY" or any(contract.get(name) is not False for name in held_fields):
        raise SubmissionError("isolated projection requires the unchanged held preparation contract")
    binding_hash = contract["manifest"]["binding_sha256"]
    expected_environment = {"S2_PEMS_PAIRED_BINDING_SHA256": binding_hash}
    expected_argv = ["sbatch", "--parsable", "--export=ALL,S2_PEMS_PAIRED_BINDING_SHA256=" + binding_hash,
                     contract["launcher"]]
    if (contract["launcher_environment"] != expected_environment or contract["sbatch_argv"] != expected_argv):
        raise SubmissionError("isolated projection must retain the prepared binding export and sbatch argv")
    keys = ("state", "admission_state", "manifest", "plan", "files", "launcher", "launcher_environment",
            "sbatch_argv", *held_fields)
    envelope = {name: deepcopy(contract[name]) for name in keys}
    try:
        json.dumps(envelope)
    except TypeError as exc:
        raise SubmissionError("isolated remote envelope contains a non-JSON value") from exc
    return envelope


def isolated_main_contract(binding_path: Path) -> tuple[dict, dict, bytes]:
    """Assemble the existing isolated members; never grant missing authority."""
    sys.path.insert(0, str(LOCAL_ROOT))
    from scripts.revision import prepare_stage2_pems_l1_paired_slurm_integration_20261006 as integration

    prepared = integration.build_isolated_contract(
        (LOCAL_ROOT / MANIFEST_REL).read_bytes(), (LOCAL_ROOT / PLAN_REL).read_bytes(),
        binding_path.read_bytes(),
        {relative: (LOCAL_ROOT / relative).read_bytes()
         for relative in integration.preparation.CONTROL_FILES},
        (LOCAL_ROOT / integration.LAUNCHER_REL).read_bytes())
    envelope = isolated_remote_envelope(prepared)
    launcher_members = [member for member in prepared["install_members"]
                        if member["remote_relative_path"] == integration.SNAPSHOT_REL + "/" + integration.LAUNCHER_REL]
    if len(launcher_members) != 1:
        raise SubmissionError("isolated main requires the unique prepared launcher member")
    return prepared, envelope, launcher_members[0]["body"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--submit", action="store_true")
    route = parser.add_mutually_exclusive_group(required=True)
    route.add_argument("--isolated-binding", type=Path,
                        help="Final independently reviewed paired binding JSON; candidates remain held")
    route.add_argument("--ordinary-user-work-order", type=Path,
                        help="Ordinary-user validation; actual preparation is required before explicit production phases")
    parser.add_argument("--ordinary-action", choices=("plan", "prepare", "submit", "observe-first", "continue", "collect", "merge"), default="plan")
    parser.add_argument("--ordinary-node", action="append", default=[])
    args = parser.parse_args(argv)
    attempted = False
    try:
        if args.ordinary_user_work_order is not None:
            sys.path.insert(0, str(LOCAL_ROOT))
            from scripts.revision import stage2_pems_l1_user_validation_files_20261017 as ordinary

            order, plan = ordinary.load_work_order(args.ordinary_user_work_order, repository_root=LOCAL_ROOT)
            if args.ordinary_action != "plan":
                from scripts.revision import stage2_pems_l1_ordinary_scheduleurm_coordinator_20261030 as coordinator

                report = coordinator.run_action(order, plan, action=args.ordinary_action, nodes=args.ordinary_node, submit=args.submit)
                print(json.dumps(report, sort_keys=True))
                return 0
            if args.submit or args.ordinary_node:
                raise SubmissionError("ordinary plan opens no Session; choose the explicit prepared action")
            report = ordinary.preparation_plan(order, plan)
            bundles = ordinary.build_source_bundles(order, repository_root=LOCAL_ROOT)
            report["source_bundles_prepared_in_memory"] = True
            report["source_bundles"] = {snapshot: [dict(relative_path=relative, byte_count=len(payload))
                for relative, payload in members.items()] for snapshot, members in bundles.items()}
            report["source_bundle_written_or_installed"] = False
            report["selector_dependency_reference"] = ordinary.selector_dependency_reference(order)
            from scripts.revision import stage2_pems_l1_scheduleurm_interfaces_20261017 as scheduler_interfaces

            report["dispatch_preparation"] = scheduler_interfaces.dispatch_descriptions(order)
            print(json.dumps(report, sort_keys=True))
            return 0
        prepared, contract, launcher_bytes = isolated_main_contract(args.isolated_binding)
        required_authority = ("allocation_root_bootstrap_provided", "named_entry_adaptation_complete",
                              "actual_execution_authorized")
        if any(prepared.get(name) is not True for name in required_authority):
            raise SubmissionError("isolated paired entry held: allocation-root authority and complete main adaptation are not supplied")
        with Session() as session:
            audit = run_audit(session, contract, require_bundle=False)
            admission = test_admission(session, contract, installed=False, launcher_bytes=launcher_bytes)
            if not args.submit:
                print(json.dumps(dict(state="PREFLIGHT_OK", write_performed=False, remote=audit,
                                      sbatch_test_only=admission), sort_keys=True))
                return 0
            installed = install_isolated_members(session, prepared)
            audit = run_audit(session, contract, require_bundle=True)
            admission = test_admission(session, contract, installed=True)
            attempted = True
            reply = session.login(direct.python_command(ATOMIC_SUBMIT, json.dumps(contract),
                    node_command(contract, installed=True), environment={"PYTHONDONTWRITEBYTECODE": "1"}), timeout=180)
            outcome = json.loads(reply.stdout.splitlines()[-1])
            if reply.returncode or outcome["state"] != "SUBMITTED":
                raise SubmissionError(f"CPU atomic submit did not confirm success: {outcome}")
            job_id = parse_job_id(outcome["stdout"])
            print(json.dumps(dict(state="SUBMITTED", job_id=job_id, installed=installed,
                                  remote=audit, sbatch_test_only=admission, receipt=outcome["receipt"],
                                  automatic_retry_forbidden=True), sort_keys=True))
            return 0
    except Exception as exc:
        actual_attempted = attempted or getattr(exc, "submission_attempted", False)
        print(json.dumps(dict(state="UNKNOWN_SUBMITTED" if actual_attempted else "BLOCKED", error=str(exc),
                              automatic_retry_forbidden=actual_attempted or getattr(exc, "automatic_retry_forbidden", False)), sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
