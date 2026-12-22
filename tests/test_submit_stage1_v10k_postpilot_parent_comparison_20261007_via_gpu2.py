"""New control mocks only; True review/resource values are synthetic interface fixtures."""

import base64
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

from scripts.revision import submit_stage1_v10k_postpilot_parent_comparison_20261007_via_gpu2 as controller


def request(sequence=2):
    p, lower, upper, interval, count, run, job = controller.preparation.TARGETS[sequence]
    worker = controller.preparation.worker
    rel = dict(release=worker.RELEASE, lower_summary=f"{worker.BASE}/v10k_slepc_slices_r2/{lower}.json",
        parent_summary=f"{worker.BASE}/v10k_slepc_slices/{p}.json", parent_npz=f"{worker.BASE}/v10k_slepc_slices/{p}.npz",
        upper_summary=f"{worker.BASE}/v10k_slepc_slices_r2/{upper}.json", upper_npz=f"{worker.BASE}/v10k_slepc_slices_r2/{upper}.npz",
        upper_publication=f".slurm_runs/stage1_v10k/{run}/published.json")
    files = {role: dict(path=f"{worker.ROOT}/{path}", size=12, sha256="a" * 64) for role, path in rel.items()}
    release = dict(schema="stage1_v10k_post_pilot_release_v1", state="RELEASE_VERIFIED",
        historical_parent_reconciliation="pending_all_ten_original_parents", submission_evidence_status="provisional_excluded",
        evidence_files=[dict(remote_relative_path=rel[role], size=12, sha256="a" * 64)
                        for role in ("lower_summary", "parent_summary", "parent_npz")],
        boundary_reviews=[dict(sequence=sequence - 1, parent_prefix=p, accepted_leaf_prefixes=[lower], boundary_review_passed=True)])
    pub = dict(sequence=sequence, prefix=upper, run_id=run, slurm_job_id=job, interval=interval, state="COMPLETED",
        json_published_last=True, tol=1e-9, residual_gate=1e-7, validation=dict(n_eigenpairs=count),
        canonical=dict(json=files["upper_summary"]["path"], npz=files["upper_npz"]["path"]), sha256=dict(json="a" * 64, npz="a" * 64))
    raw = {}
    for role, record in (("release", release), ("upper_publication", pub)):
        raw[role] = json.dumps(record).encode()
        files[role].update(size=len(raw[role]), sha256=hashlib.sha256(raw[role]).hexdigest())
    snapshot = worker.ROOT + f"/code_snapshots/explicit_synthetic_parent_seq{sequence}"
    names = dict(controller.preparation.SOURCE_NAMES, **controller.OUTER_NAMES)
    bodies = {role: f"synthetic {role} source".encode() for role in names}
    sources = {role: dict(path=f"{snapshot}/scripts/revision/{name}", size=len(bodies[role]),
                         sha256=hashlib.sha256(bodies[role]).hexdigest()) for role, name in names.items()}
    binding = dict(schema=worker.SCHEMA, reviewed=True, sequence=sequence, files=files,
        sources={role: sources[role] for role in controller.preparation.SOURCE_NAMES},
        runtime=dict(python_executable="/explicit/observed/python", python_version="observed", numpy_version="observed"),
        output_relative_path=f"logs/stage1_v10k_postpilot_parent_comparison_20261007/synthetic_seq{sequence}.json")
    return dict(reviewed=True, binding=binding, snapshot=snapshot, binding_path=snapshot + "/configs/explicit_binding.json",
        release_b64=base64.b64encode(raw["release"]).decode(), publication_b64=base64.b64encode(raw["upper_publication"]).decode(),
        outer_sources={role: sources[role] for role in controller.OUTER_NAMES},
        source_b64={role: base64.b64encode(body).decode() for role, body in bodies.items()},
        allocation=dict(reviewed=True, node="node003", partition="cpu", cpus=2, memory_mib=512,
            walltime="00:10:00", account_cpu_limit=48, minimum_live_memory_mib=512, maximum_live_load=2.))


@pytest.fixture
def dispatch(monkeypatch):
    events, records, failures = [], {}, set()
    def save(prefix, kind, payload):
        events.append("local_" + kind)
        if kind in records: raise FileExistsError("retained")
        records[kind] = deepcopy(payload)
        if "local_" + kind in failures: raise OSError("partial write retained")
    def python(source, *args, **kwargs):
        phase = {controller.controls.INSTALL_FILE: "install", controller.CREATE_INTENT: "remote_intent",
                 controller.SAVE_RECEIPT: "remote_receipt"}.get(source, "other")
        return phase
    class Session:
        def __init__(self):
            events.append("connect")
            if "connect" in failures: raise EOFError("transport")
        def __enter__(self): return self
        def __exit__(self, *args):
            if "exit" in failures: raise EOFError("response")
        def login(self, command):
            phase = "sbatch" if command.startswith("sbatch --parsable ") else command
            events.append(phase)
            if phase in failures: raise EOFError("uncertain " + phase)
            class Result:
                stdout = "19777;cluster" if phase == "sbatch" else json.dumps(dict(state="INSTALLED"))
                def require(self, label): return self
            return Result()
    def preflight(session, contract, installed=False):
        events.append("postinstall_admission" if installed else "admission")
        if "capacity" in failures: raise ValueError("48 CPUs; unavailable")
        return dict(scientific_computation_performed=False)
    monkeypatch.setattr(controller, "Session", Session)
    monkeypatch.setattr(controller.transport, "python_command", python)
    monkeypatch.setattr(controller, "preflight", preflight)
    monkeypatch.setattr(controller, "save_local", save)
    monkeypatch.setattr(controller, "local_consumed", lambda prefix: bool(records))
    return events, records, failures


@pytest.mark.parametrize("sequence", [2, 4])
def test_explicit_target_closure_never_inherits_solver_allocation(sequence):
    r = request(sequence)
    before = deepcopy(r)
    contract = controller.build_contract(r)
    assert len(contract["members"]) == 7 and contract["allocation"]["cpus"] == 2
    assert contract["remote_modes_state"] == "NOT_INVOKED" and r == before
    assert controller.OUTER_NAMES["entry"] in {Path(item["path"]).name for item in contract["members"]}


@pytest.mark.parametrize("failure", ["candidate", "allocation", "node", "resources", "runtime", "entry", "source", "snapshot", "binding_path", "lower_npz"])
def test_incomplete_or_wrong_contract_holds_before_connection(dispatch, failure):
    r = request()
    if failure == "candidate": r["binding"]["reviewed"] = False
    elif failure == "allocation": r["allocation"]["reviewed"] = False
    elif failure == "node": r["allocation"]["node"] = "node007"
    elif failure == "resources": r["allocation"].pop("cpus")
    elif failure == "runtime": r["binding"]["runtime"].pop("numpy_version")
    elif failure == "entry": r["outer_sources"].pop("entry")
    elif failure == "source": r["source_b64"]["entry"] = base64.b64encode(b"changed").decode()
    elif failure == "snapshot": r["snapshot"] = "/another/project"
    elif failure == "binding_path": r["binding_path"] = r["snapshot"] + "/scripts/revision/" + controller.OUTER_NAMES["entry"]
    else: r["binding"]["files"]["lower_npz"] = {}
    with pytest.raises((ValueError, KeyError)): controller.execute(r, submit=True)
    assert dispatch[0] == []


def test_default_is_readonly_only_after_full_contract(dispatch):
    events, records, _ = dispatch
    result = controller.execute(request())
    assert result["state"] == "PREFLIGHT_OK" and result["write_performed"] is False
    assert events == ["connect", "admission"] and not records


def test_sole_dispatch_orders_local_intent_install_fresh_admission_remote_intent_sbatch_receipt(dispatch):
    events, records, _ = dispatch
    result = controller.execute(request(), submit=True)
    assert result["state"] == "SUBMITTED" and result["job_id"] == "19777"
    assert events[:3] == ["local_intent", "connect", "admission"]
    assert events.count("install") == 7 and events.count("sbatch") == 1
    assert events[-5:] == ["postinstall_admission", "remote_intent", "sbatch", "remote_receipt", "local_receipt"]
    assert records["receipt"] == result
    with pytest.raises(ValueError, match="consumed"): controller.execute(request(), submit=True)
    assert events.count("connect") == 1


@pytest.mark.parametrize("phase", ["local_intent", "connect", "capacity", "install", "remote_intent", "sbatch", "remote_receipt", "local_receipt", "exit"])
def test_uncertain_actual_retains_consumed_semantics_and_never_reconnects(dispatch, phase):
    events, records, failures = dispatch
    failures.add(phase)
    result = controller.execute(request(), submit=True)
    assert result["state"] == ("UNKNOWN_SUBMITTED" if phase in ("sbatch", "remote_receipt", "local_receipt", "exit") else "UNKNOWN_DISPATCH")
    assert result["automatic_retry_forbidden"] is True and "intent" in records
    if phase in ("remote_receipt", "local_receipt", "exit"): assert result["job_id"] == "19777"
    if phase in ("local_receipt", "exit"): assert result["local_receipt_error_type"] == "FileExistsError"
    assert events.count("connect") <= 1 and events.count("sbatch") <= 1
    with pytest.raises(ValueError, match="consumed"): controller.execute(request(), submit=True)


def test_admission_observation_loss_is_not_scientific_failure(dispatch):
    dispatch[2].add("connect")
    result = controller.execute(request())
    assert result["state"] == "OBSERVATION_FAILED" and result["scientific_computation_performed"] is False
    assert result["automatic_retry_forbidden"] is False and not dispatch[1]


def test_fixed_parent_family_reuses_pinned_transport_and_exclusive_controls():
    assert controller.Session is controller.transport.Session
    assert controller.FAMILY in controller.CREATE_INTENT and controller.FAMILY in controller.SAVE_RECEIPT
    assert "O_EXCL" in controller.CREATE_INTENT and "path.open('x')" in controller.SAVE_RECEIPT
    assert "not role.endswith('npz')" in controller.REMOTE_RECONCILIATION
    args = controller.scheduler_args(controller.build_contract(request()), "--parsable", "synthetic")
    assert "--cpus-per-task=2" in args and "--mem=512M" in args and "--no-requeue" in args


def test_standard_direct_script_help_requires_no_request_remote_or_science(tmp_path):
    result = subprocess.run([sys.executable, "-B", str(Path(controller.__file__).resolve()), "--help"],
        cwd=tmp_path, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert "--request" in result.stdout and "--submit" in result.stdout


def reconciliation_session(monkeypatch, allocated_cpus):
    """Execute the actual remote admission body with an in-memory filesystem only."""
    contract = controller.build_contract(request())
    contents, roles, events = {}, {}, []
    for role, record in contract["binding"]["files"].items():
        body = ("synthetic " + role).encode()
        contents[record["path"]] = body
        roles[record["path"]] = role
        record.update(size=len(body), sha256=hashlib.sha256(body).hexdigest())
    class FakePath:
        def __init__(self, value): self.value = str(value)
        def __str__(self): return self.value
        def __truediv__(self, part): return FakePath(self.value + "/" + str(part))
        def exists(self): return self.value in contents
        def glob(self, pattern): return []
        def is_file(self): return self.value == contract["binding"]["runtime"]["python_executable"]
        def stat(self):
            events.append(("stat", roles[self.value]))
            return SimpleNamespace(st_size=len(contents[self.value]))
        def read_bytes(self):
            role = roles[self.value]
            assert not role.endswith("npz"), "NPZ payload must never be read during admission"
            events.append(("read", role))
            return contents[self.value]
    def query(argv, text):
        events.append(("query", argv[0]))
        if argv[0] == "squeue" and "-u" in argv:
            return f"19111|R|{allocated_cpus}|unrelated\n" if allocated_cpus else ""
        if argv[0] == "sinfo": return "node003|idle|32\n"
        return ""
    class Result:
        def __init__(self, stdout): self.stdout = stdout
        def require(self, label): return self
    class Session:
        def login(self, command):
            if isinstance(command, str):
                assert "--test-only" in command
                events.append(("test_only", None))
                return Result("")
            source, args = command
            assert source == controller.REMOTE_RECONCILIATION
            output = []
            with monkeypatch.context() as patch:
                patch.setitem(sys.modules, "pathlib", SimpleNamespace(Path=FakePath))
                patch.setitem(sys.modules, "os", SimpleNamespace(getuid=lambda: 1004, getgid=lambda: 1008,
                    access=lambda path, mode: True, X_OK=1))
                patch.setitem(sys.modules, "pwd", SimpleNamespace(getpwuid=lambda uid: SimpleNamespace(pw_name="synthetic")))
                patch.setitem(sys.modules, "subprocess", SimpleNamespace(check_output=query))
                patch.setitem(sys.modules, "sys", SimpleNamespace(argv=["synthetic"] + list(args)))
                exec(source, {"print": output.append})
            return Result(output[0])
        def node(self, node, command):
            events.append(("capacity", node))
            return Result(json.dumps(dict(mem_available_kib=1024 * 512, load_1m=0., logical_cpus=32)))
    monkeypatch.setattr(controller.transport, "python_command", lambda source, *args, **kwargs: (source, args))
    return Session(), contract, contents, events


def test_actual_preflight_body_holds_at_48_cpu_quota_before_capacity_or_test_only(monkeypatch):
    session, contract, _, events = reconciliation_session(monkeypatch, 48)
    with pytest.raises(RuntimeError, match="resource reconciliation held"):
        controller.preflight(session, contract)
    assert not any(kind in ("capacity", "test_only") for kind, _ in events)


def test_actual_preflight_body_stats_npz_only_and_checks_small_metadata_pins(monkeypatch):
    session, contract, contents, events = reconciliation_session(monkeypatch, 0)
    observed = controller.preflight(session, contract)
    assert observed["reconciliation"]["account_allocated_cpus"] == 0
    assert {role for kind, role in events if kind == "read"} == {
        "release", "lower_summary", "upper_publication", "upper_summary", "parent_summary"}
    assert {role for kind, role in events if kind == "stat" and role.endswith("npz")} == {"parent_npz", "upper_npz"}
    path = contract["binding"]["files"]["parent_summary"]["path"]
    contents[path] = b"x" + contents[path][1:]
    events.clear()
    with pytest.raises(RuntimeError, match="metadata identity differs: parent_summary"):
        controller.preflight(session, contract)
    assert not any(kind in ("capacity", "test_only") for kind, _ in events)
