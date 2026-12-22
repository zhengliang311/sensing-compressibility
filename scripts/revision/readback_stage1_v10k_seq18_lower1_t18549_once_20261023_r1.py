"""First seven terminal originals for t18549; local child-only qualification."""
from __future__ import annotations

import base64
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_seq18_lower1_verifiedfirst_once_20261022_r1 as dispatch

TASK, NODE = "t18549", "node002"
RUN = "seq18_lower1_verifiedfirst_09625000_09687500_r2_scheduleurm_20261022T022519Z"
PROTOCOL = "scheduleurm_seq18_failed_child_lower1_verifiedfirst_20261022_r1"
INTERVAL = [.9625, .96875]
BASE = dispatch.LOCAL / "logs/stage1_v10k_seq18_lower1_t18549_terminal_readback_20261023_r1"
DESTINATION = dispatch.LOCAL / "logs/stage1_v10k_seq18_lower1_t18549_terminal_originals_20261023_r1"
QUALIFICATION = dispatch.LOCAL / "logs/stage1_v10k_seq18_lower1_t18549_focused_child_qualification_20261023_r1.json"
CANONICAL = PurePosixPath(dispatch.ROOT) / "figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2" / dispatch.PREFIX
NAMES = ("run_exit.json", "run_published.json", "claim_complete.json", "canonical.json", "canonical.time.txt", "solver.stdout.log", "solver.stderr.log")

SOURCE = r'''
import base64,json,math,os,pathlib,socket,sys
node,task,exit_path,token,log_path,root,run,prefix=sys.argv[1:9];root=pathlib.Path(root);expected=json.loads(sys.argv[9])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('seq18 lower original node/account differs')
def small(path,limit,empty=False):
    with pathlib.Path(path).open('rb') as stream:body=stream.read(limit+1)
    if len(body)>limit or(not body and not empty):raise RuntimeError('seq18 lower original small file missing/oversized')
    return body
raw=small(exit_path,4096);fields=raw.decode().strip().split(chr(9))
if len(fields)!=3 or fields[2]!=token or not math.isfinite(float(fields[1])) or float(fields[1])<=0:raise RuntimeError('seq18 lower original exit/token/time differs')
code=int(fields[0]);report=dict(task_id=task,node=node,sequence=18,uid=1004,gid=1008,original_exit_code=code,
    original_exit=raw.decode(),original_exit_identity_matches=True,arrays_read=False,new_hashes=False)
if code:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='SEQ18_LOWER_ORIGINAL_FAILURE_LOG_ONLY',complete_read=False,log_tail=tail.decode('utf-8','replace'),log_bytes=size)
else:
    directory=root/'.scheduleurm_runs/stage1_v10k'/run
    canonical=root/'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2'/prefix
    files=[(directory/'exit.json','run_exit.json'),(directory/'published.json','run_published.json'),
        (root/'.scheduleurm_claims/stage1_v10k'/prefix/'complete.json','claim_complete.json'),
        (canonical.with_suffix('.json'),'canonical.json'),(pathlib.Path(str(canonical)+'.time.txt'),'canonical.time.txt'),
        (directory/'solver.stdout.log','solver.stdout.log'),(directory/'solver.stderr.log','solver.stderr.log')]
    originals=[];total=0
    for path,name in files:
        body=small(path,65536,empty=name=='solver.stderr.log');total+=len(body)
        if name in ('run_exit.json','run_published.json','claim_complete.json'):
            value=json.loads(body)
            if any(value.get(key)!=wanted for key,wanted in expected.items()):raise RuntimeError('seq18 lower original scientific identity differs')
        originals.append(dict(name=name,remote_path=str(path),bytes=len(body),data_base64=base64.b64encode(body).decode('ascii')))
    if total>360448:raise RuntimeError('seq18 lower original aggregate exceeds352KiB')
    report.update(state='SEQ18_LOWER_SEVEN_SMALL_ORIGINALS_CAPTURED_PENDING_ACCEPTANCE',originals=originals,original_bytes=total)
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>524288:raise RuntimeError('seq18 lower original response exceeds512KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def common_identity():
    return dict(execution_protocol=PROTOCOL, scheduler_task_id=TASK, run_id=RUN, node=NODE, sequence=18,
        child_index=1, prefix=dispatch.PREFIX, interval=INTERVAL, tol=1e-9, residual_gate=1e-7,
        parent_prefix="all4_w10_09625000_09750000_recert_r2")


def bind_candidate(receipt, prepared, task):
    if (receipt.get("state") != "SEQ18_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED" or receipt.get("task_id") != TASK
            or receipt.get("run_id") != RUN or receipt.get("prefix") != dispatch.PREFIX or receipt.get("interval") != INTERVAL
            or prepared.get("state") != "SEQ18_PREPARED_NOT_SUBMITTED"
            or any(receipt.get(key) != value for key, value in prepared.items() if key != "state")
            or prepared.get("command") != dispatch.phase_command(RUN)
            or (task.get("id"), task.get("signature"), task.get("cmd"), task.get("cwd")) != (
                TASK, dispatch.SIGNATURE, prepared["command"], dispatch.ROOT)):
        raise RuntimeError("sole actual t18549 command/prepared receipt required; no target substitution")
    if task.get("status") not in ("done", "failed"):
        return None
    if (task.get("node") != NODE or NODE not in prepared["allowed_nodes"] or type(task.get("exit_code")) is not int
            or any(not isinstance(task.get(key), str) or not task[key] for key in ("exit_status_path", "exit_status_token", "log_path"))):
        raise RuntimeError("t18549 terminal original node/exit/token/log identity missing")
    return receipt, task


def remote_paths():
    root = PurePosixPath(dispatch.ROOT)
    directory = root / ".scheduleurm_runs/stage1_v10k" / RUN
    return dict(zip(NAMES, map(str, (directory / "exit.json", directory / "published.json",
        root / ".scheduleurm_claims/stage1_v10k" / dispatch.PREFIX / "complete.json", CANONICAL.with_suffix(".json"),
        PurePosixPath(str(CANONICAL) + ".time.txt"), directory / "solver.stdout.log", directory / "solver.stderr.log"))))


def decode_originals(observed):
    if observed.get("state") != "SEQ18_LOWER_SEVEN_SMALL_ORIGINALS_CAPTURED_PENDING_ACCEPTANCE" or [row.get("name") for row in observed.get("originals", [])] != list(NAMES):
        raise ValueError("exact seven new seq18 lower originals required")
    paths, result = remote_paths(), {}
    for item in observed["originals"]:
        body = base64.b64decode(item["data_base64"], validate=True)
        if (len(body) != item["bytes"] or len(body) > 65536 or (not body and item["name"] != "solver.stderr.log")
                or item["remote_path"] != paths[item["name"]]):
            raise ValueError("seq18 lower original bounded path/bytes differ")
        result[item["name"]] = body
    if sum(map(len, result.values())) != observed.get("original_bytes") or sum(map(len, result.values())) > 360448:
        raise ValueError("seq18 lower original aggregate differs")
    return result


def terminal_summary(stdout):
    summaries = []
    for match in re.finditer(r"(?m)^\{", stdout):
        try:
            value, end = json.JSONDecoder().raw_decode(stdout, match.start())
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and "n_eigenpairs" in value and "status" in value:
            if stdout[end:].strip():
                raise ValueError("solver terminal summary is not the complete final stdout object")
            summaries.append(value)
    if len(summaries) != 1:
        raise ValueError("exactly one complete final solver summary required")
    return summaries[0]


def qualify_originals(files, manifest):
    """Only new small scalar records; rely on original compute all-record validation."""
    if set(files) != set(NAMES):
        raise ValueError("all seven newly copied original files required")
    worker, published, claim, canonical = [json.loads(files[name]) for name in NAMES[:4]]
    identity = common_identity()
    for record in (worker, published, claim):
        if any(record.get(key) != value for key, value in identity.items()):
            raise ValueError("new original child identity/settings differ")
        if record.get("dependency_sha256") != manifest["scientific_dependencies"]:
            raise ValueError("original published scientific dependency bindings differ")
    if published != claim or published.get("state") != "COMPLETED" or published.get("json_published_last") is not True:
        raise ValueError("original publication and claim must agree on completed atomic publication")
    canonical_targets = dict(json=str(CANONICAL.with_suffix(".json")), npz=str(CANONICAL.with_suffix(".npz")), time=str(CANONICAL) + ".time.txt")
    if published.get("canonical") != canonical_targets:
        raise ValueError("original publication canonical target paths differ; no NPZ is read")
    if (worker.get("exit_code"), worker.get("solver_returncode"), worker.get("status"), worker.get("reason"), worker.get("cleanup_error")) != (0, 0, "complete", "scientific_result_published", None):
        raise ValueError("original worker/solver did not complete successfully")
    for record in (worker, published):
        if any(record.get(key) != manifest[key] for key in ("bisection", "failed_parent", "prescience_predecessor", "startup_order", "real_boundary")):
            raise ValueError("original lower-first lineage/work-order metadata differs")
    fixed = dict(status="complete", scale_id="tamu_voltage_N10000", subset="L1+L2+L3+L4", system="power", layer_count=4,
        spectral_contract="parseval_full_lifted_projector_v2", backend="slepc-3.14.2-krylovschur-spectrum-slicing",
        matrix_sha256="ce40e2cc6a0d160bc7f79b32b43a1d9abeedb91327c813589c4d7cbbfc7a28c1",
        cache_path="data/path_b_cache_fullscale/tamu_voltage_full2016_N10000.pkl", matrix_shape=[40000, 40000], matrix_nnz=67942238,
        omega=10., tol=1e-9, max_relative_residual_allowed=1e-7, interval=INTERVAL, n_eigenpairs=119,
        validation=dict(performed=False, reason="not requested"))
    if any(canonical.get(key) != value for key, value in fixed.items()) or terminal_summary(files["solver.stdout.log"].decode()) != canonical:
        raise ValueError("canonical/final stdout or original numerical settings differ")
    def number(key):
        value = canonical.get(key)
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("invalid original scalar: " + key)
        return value
    minimum, maximum, residual = number("eigenvalue_min"), number("eigenvalue_max"), number("relative_residual_max")
    gaps = [minimum - INTERVAL[0], INTERVAL[1] - maximum]
    if not 0 <= residual <= 1e-7 or not minimum <= maximum or min(gaps) <= 1e-8:
        raise ValueError("new child residual or original1e-8 boundary exclusion failed")
    fraction, total, modal = number("captured_energy_fraction"), number("parseval_total_energy"), number("modal_energy_sum")
    if (not 0 <= fraction <= 1 or total <= 0 or modal < 0 or not math.isclose(total, 15915.344416774478, rel_tol=1e-12, abs_tol=1e-9)
            or not math.isclose(fraction, modal / total, rel_tol=1e-12, abs_tol=1e-15)
            or canonical.get("eps_converged_reason", 0) <= 0 or canonical.get("eps_iteration_count", 0) <= 0):
        raise ValueError("new child scalar energy/convergence record inconsistent")
    expected_validation = {key: canonical[key] for key in ("n_eigenpairs", "eigenvalue_min", "eigenvalue_max", "relative_residual_max", "captured_energy_fraction")}
    if published.get("validation") != expected_validation:
        raise ValueError("original all-record publication validation disagrees with canonical metadata")
    time_text = files["canonical.time.txt"].decode()
    lines = [line.strip() for line in time_text.splitlines() if line.strip().startswith("Command being timed: ")]
    if len(lines) != 1 or re.search(r"(?m)^\s*Exit status: 0\s*$", time_text) is None or files["solver.stderr.log"]:
        raise ValueError("original GNU time/empty solver stderr agreement failed")
    command = shlex.split(lines[0].split(": ", 1)[1][1:-1])
    solver = dispatch.ROOT + "/code_snapshots/stage1_v10k_seq17_half1_direct_20261015/scripts/revision/stage1_slepc_spectrum_slice.py"
    def option(name):
        for index, value in enumerate(command):
            if value == name:
                return command[index + 1]
            if value.startswith(name + "="):
                return value.split("=", 1)[1]
        raise ValueError("GNU time original solver argument absent: " + name)
    if (command[:3] != [dispatch.PYTHON, "-u", solver] or float(option("--lower")) != INTERVAL[0]
            or float(option("--upper")) != INTERVAL[1] or float(option("--tol")) != 1e-9
            or float(option("--max-relative-residual")) != 1e-7
            or option("--out-prefix") != ".scheduleurm_runs/stage1_v10k/" + RUN + "/staging/" + dispatch.PREFIX):
        raise ValueError("GNU time original fixed solver/interval/output command differs")
    return dict(verdict="PASS_CHILD_ONLY", state="SEQ18_LOWER1_FOCUSED_QUALIFICATION_PASS_PENDING_INDEPENDENT_ACCEPTANCE",
        task_id=TASK, node=NODE, run_id=RUN, prefix=dispatch.PREFIX, interval=INTERVAL, n_eigenpairs=119,
        max_relative_residual=residual, eigenvalue_min=minimum, eigenvalue_max=maximum, boundary_distances=gaps,
        tol=1e-9, residual_gate=1e-7, boundary_exclusion=1e-8, original_outer_all_record_validation_relied_on=True,
        canonical_stdout_publication_claim_worker_gnu_time_agree=True, new_arrays_validator_or_hashes=False,
        upper_real_right_neighbor="UNOBSERVED", upper_ready=False, parent_full_spectrum_or_energy_promoted=False)


def run():
    if (Path.cwd().resolve() != dispatch.LOCAL.resolve() or DESTINATION.exists() or Path(str(BASE) + ".intent.json").exists()):
        raise RuntimeError("canonical cwd and unused new t18549 readback identity/destination required")
    receipt, prepared = dispatch.load("receipt"), dispatch.load("prepared")
    task = dispatch.records.exact_queue_records([TASK])[TASK]
    selected = bind_candidate(receipt, prepared, task)
    if selected is None:
        return dict(state="T18549_NOT_CACHED_TERMINAL_NO_SESSION", scientific_acceptance=False)
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", task_id=TASK, node=NODE, run_id=RUN, files=7,
        per_file_max_bytes=65536, original_aggregate_max_bytes=360448, arrays_read=False, new_hashes=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with dispatch.access.KeyObservationSession(keys) as session:
        command = dispatch.access.transport.python_command(SOURCE, NODE, TASK, task["exit_status_path"], task["exit_status_token"],
            task["log_path"], dispatch.ROOT, RUN, dispatch.PREFIX, json.dumps(common_identity()), environment={"PYTHONDONTWRITEBYTECODE": "1"})
        reply = session.node(NODE, command, timeout=45)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 524288:
            raise RuntimeError("t18549 selected original request incomplete; no replay or later action")
        observed = json.loads(reply.stdout)
    if (observed.get("task_id"), observed.get("node"), observed.get("sequence"), observed.get("uid"), observed.get("gid"),
            observed.get("original_exit_identity_matches"), observed.get("arrays_read"), observed.get("new_hashes")) != (TASK, NODE, 18, 1004, 1008, True, False, False):
        raise RuntimeError("t18549 retained original target/scope differs")
    fields = observed.get("original_exit", "").strip().split("\t")
    if len(fields) != 3 or fields[2] != task["exit_status_token"] or int(fields[0]) != observed.get("original_exit_code") or int(fields[0]) != task["exit_code"]:
        raise RuntimeError("t18549 retained original exit/token differs")
    if observed["original_exit_code"]:
        save("failure", observed); raise RuntimeError("t18549 original failure preserved; no copy or later action")
    bodies = decode_originals(observed); DESTINATION.mkdir(); copied = []
    for name, body in bodies.items():
        path = DESTINATION / name
        with path.open("xb") as stream:
            stream.write(body)
        if path.read_bytes() != body:
            raise RuntimeError("t18549 first original copy byte comparison differs")
        copied.append(dict(name=name, remote_path=remote_paths()[name], bytes=len(body), first_copy_bytes_compared=True))
    report = dict(state="T18549_SEVEN_SMALL_ORIGINALS_FIRST_COPIED_PENDING_CHILD_ACCEPTANCE", task_id=TASK, node=NODE,
        files=copied, bytes=sum(map(len, bodies.values())), arrays_read=False, new_hashes=False, scientific_acceptance=False)
    save("disposition", report); return report


def qualify():
    copied = json.loads(Path(str(BASE) + ".disposition.json").read_text(encoding="utf-8"))
    if (copied.get("state") != "T18549_SEVEN_SMALL_ORIGINALS_FIRST_COPIED_PENDING_CHILD_ACCEPTANCE"
            or copied.get("task_id") != TASK or [row.get("name") for row in copied.get("files", [])] != list(NAMES)
            or any(row.get("first_copy_bytes_compared") is not True for row in copied["files"])):
        raise RuntimeError("first complete t18549 copied originals required; copies are not reverified")
    files = {name: (DESTINATION / name).read_bytes() for name in NAMES}
    report = qualify_originals(files, dispatch.load("manifest"))
    with QUALIFICATION.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, allow_nan=False); stream.write("\n")
    return report


def main(argv=None):
    code = 2
    try:
        argument = sys.argv[1:] if argv is None else argv
        if argument not in (["--execute"], ["--qualify"]):
            raise RuntimeError("explicit new terminal readback or local focused qualification required")
        report = run() if argument == ["--execute"] else qualify(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_T18549_TERMINAL_SCOPE_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
        save("failure_disposition", report)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
