"""New once-only sequence8 controls, entirely synthetic and without SSH/science."""

from copy import deepcopy
import builtins
import datetime
import fnmatch
import json
from pathlib import Path, PurePosixPath
import shlex
from types import SimpleNamespace

import pytest

from scripts.revision import submit_stage1_v10k_postpilot_siblings_slurm_20261006_via_gpu2 as entry


class RecordPath:
    def __init__(self, records, name=""):
        self.records, self.name = records, name

    def __truediv__(self, other):
        name = str(other).replace("\\", "/")
        return RecordPath(self.records, self.name + "/" + name if self.name else name)

    def exists(self):
        return self.name in self.records

    def read_text(self, **_kwargs):
        if not self.exists():
            raise FileNotFoundError(self.name)
        return json.dumps(self.records[self.name])


@pytest.fixture
def records(monkeypatch):
    authority = dict(schema="stage1_v10k_seq8_once_recovery_authority_v1",
        state="HUMAN_AUTHORIZED_ONCE_ONLY_RECOVERY", sequence=8, node="node004", prefix=entry.SEQ8_PREFIX,
        entry=entry.ENTRY_REL, recovery_mode="recover_seq8_once", human_statement="请你处理好，我不知道怎么处理",
        original_modes_replay_allowed=False, max_actual_recovery_invocations=1)
    arguments = ["--sequence", "8", "--node", "node004", "--submit"]
    dispatch = dict(state="ACTUAL_ENTRY_DISPATCH_INTENT", entry=entry.ENTRY_REL, arguments=arguments,
        sequence=8, node="node004", prefix=entry.SEQ8_PREFIX, automatic_retry_forbidden=True,
        once_only_actual_entry_invocation=True, prior_default_state="PREFLIGHT_OK")
    response = dict(state="BLOCKED", sequence=8, run_id="seq8_09875000_10000000_r2_slurm_20261007T091641Z",
        error_type="SSHException", installation_attempted=False, submit_intent_attempted=False,
        sbatch_called=False, scientific_computation_performed=False, automatic_retry_forbidden=False)
    failed = dict(state="CONSUMED_ACTUAL_ENTRY_TRANSPORT_FAILURE_READONLY_RECONCILIATION_REQUIRED",
        entry=entry.ENTRY_REL, arguments=arguments, exit_code=2, local_dispatch_intent_consumed=True,
        automatic_retry_forbidden=True, confirmed_job_id=None, entry_response=response)
    absence = dict(sequence=8, node="node004", prefix=entry.SEQ8_PREFIX, original_actual_entry_consumed=True,
        existing_target_paths=[], matching_logs=[], accounting=dict(returncode=0, lines=[]))
    observation = dict(local_python_exit_code=0, observation=dict(capture_complete=True, host="zndx",
        user="zhengliang01", uid=1004, gid=1008, write_performed=False, scientific_computation_performed=False,
        observed_at_utc="2026-10-07T09:37:53.467488+00:00", sequence8_reconciliation=absence))
    records = {relative.as_posix(): value for relative, value in (
        (entry.SEQ8_AUTHORITY_REL, authority), (entry.SEQ8_DISPATCH_REL, dispatch),
        (entry.SEQ8_FAILED_REL, failed), (entry.SEQ8_ABSENCE_REL, observation))}
    monkeypatch.setattr(entry, "LOCAL_ROOT", RecordPath(records))
    return records


def test_original_evidence_is_consumed_as_history_not_current_admission(records):
    before = deepcopy(records)
    evidence = entry.seq8_recovery_evidence(8, "node004")
    assert records == before
    assert evidence["fresh_reconciliation_still_required"] is True
    assert evidence["original_failure"]["automatic_retry_forbidden"] is False
    assert evidence["authority"]["original_modes_replay_allowed"] is False


def test_new_consumer_accepts_actual_saved_1737_metadata_schema_without_science_readback(records):
    source = Path(__file__).resolve().parents[1] / entry.SEQ8_ABSENCE_REL
    records[entry.SEQ8_ABSENCE_REL.as_posix()] = json.loads(source.read_text(encoding="utf-8"))
    evidence = entry.seq8_recovery_evidence(8, "node004")
    assert evidence["historical_absence_observed_at_utc"] == "2026-10-07T09:37:53.467488+00:00"
    assert evidence["fresh_reconciliation_still_required"] is True
    assert "baseline" not in evidence and "stage1" not in evidence


@pytest.mark.parametrize("field,value", [
    ("schema", "other"), ("state", "REQUESTED_NOT_RECEIVED"), ("sequence", 6), ("node", "node006"),
    ("prefix", "old-prefix"), ("entry", "other.py"), ("recovery_mode", "submit"),
    ("human_statement", "进度如何？"), ("original_modes_replay_allowed", True),
    ("max_actual_recovery_invocations", 2), ("max_actual_recovery_invocations", True)])
def test_wrong_authority_is_held(records, field, value):
    records[entry.SEQ8_AUTHORITY_REL.as_posix()][field] = value
    with pytest.raises(entry.base.SubmissionError, match="authority"):
        entry.seq8_recovery_evidence(8, "node004")


def test_absent_authority_is_held_without_search(records):
    del records[entry.SEQ8_AUTHORITY_REL.as_posix()]
    with pytest.raises(FileNotFoundError):
        entry.seq8_recovery_evidence(8, "node004")


@pytest.mark.parametrize("target", [(8, "node006"), (4, "node004"), (6, "node006")])
def test_recovery_never_accepts_a_different_target(records, target):
    with pytest.raises(entry.base.SubmissionError, match="fixed"):
        entry.seq8_recovery_evidence(*target)


@pytest.mark.parametrize("change", ["dispatch", "installed", "sbatch", "job", "historical_path", "historical_accounting"])
def test_adverse_original_or_historical_evidence_is_held(records, change):
    if change == "dispatch":
        records[entry.SEQ8_DISPATCH_REL.as_posix()]["prefix"] = "other"
    elif change in ("installed", "sbatch", "job"):
        failed = records[entry.SEQ8_FAILED_REL.as_posix()]
        if change == "job":
            failed["confirmed_job_id"] = "123"
        else:
            failed["entry_response"]["installation_attempted" if change == "installed" else "sbatch_called"] = True
    else:
        absence = records[entry.SEQ8_ABSENCE_REL.as_posix()]["observation"]["sequence8_reconciliation"]
        if change == "historical_path":
            absence["existing_target_paths"] = ["old-attempt"]
        else:
            absence["accounting"]["returncode"] = 1
    with pytest.raises(entry.base.SubmissionError):
        entry.seq8_recovery_evidence(8, "node004")


def mock_invocation(monkeypatch, records, failure=""):
    events = []
    task = dict(sequence=8, prefix=entry.SEQ8_PREFIX, interval=[0.9875, 1.0])
    contract = dict(sequence=8, task=task, prefix=entry.SEQ8_PREFIX, requested_node="node004",
        job_name="s1-v10k-postpilot-seq8", code_snapshot="code_snapshots/stage1_v10k_postpilot_siblings_seq8_20261006",
        allocated_logical_cpus=24)
    def save(relative, payload):
        events.append(("save", relative.as_posix()))
        if relative.as_posix() in records:
            raise FileExistsError(relative.as_posix())
        records[relative.as_posix()] = deepcopy(payload)
        if failure == "local_receipt" and relative == entry.SEQ8_RECOVERY_RECEIPT_REL:
            raise OSError("mock receipt fsync response lost; original record preserved")
    class Session:
        def __init__(self):
            events.append(("session_construct",))
            assert entry.SEQ8_RECOVERY_INTENT_REL.as_posix() in records
        def __enter__(self):
            events.append(("session_enter",))
            if failure == "connection":
                raise EOFError("mock connection response lost")
            return self
        def __exit__(self, *_args):
            events.append(("session_exit",))
        def login(self, command):
            if isinstance(command, str):
                assert command.startswith("sbatch --parsable ")
                events.append(("sbatch", command))
                if failure == "sbatch":
                    raise EOFError("mock sbatch response lost")
                return entry.transport.Result("19399\n", "", 0)
            source, args = command
            stage = "remote_intent" if source == entry.base.CREATE_INTENT else "remote_receipt"
            assert source in (entry.base.CREATE_INTENT, entry.SAVE_RECEIPT)
            events.append((stage, json.loads(args[1])))
            if failure == stage:
                raise EOFError("mock " + stage + " response lost")
            return entry.transport.Result("{}", "", 0)
    def preflight(_session, _contract, installed=False):
        events.append(("preflight", installed))
        if failure == "preflight":
            raise entry.base.SubmissionError("mock fresh ordinary admission held")
        return {}
    def reconcile(_session, _contract, installed=False):
        events.append(("reconcile", installed))
        if failure == ("after" if installed else "before"):
            raise entry.base.SubmissionError("mock target or account capacity held")
        return dict(account_allocated_cpus=24, installed_snapshot_allowed=installed)
    def install(_session, _contract):
        events.append(("install",))
        if failure == "install":
            raise EOFError("mock partial exclusive installation")
        return "f" * 64
    monkeypatch.setattr(entry, "Session", Session)
    monkeypatch.setattr(entry, "local_contract", lambda *_args: deepcopy(contract))
    monkeypatch.setattr(entry, "save_continuation_record", save)
    monkeypatch.setattr(entry, "preflight", preflight)
    monkeypatch.setattr(entry, "seq8_recovery_reconciliation", reconcile)
    monkeypatch.setattr(entry, "install", install)
    monkeypatch.setattr(entry.transport, "python_command", lambda source, *args, **_kwargs: (source, args))
    return events


RECOVERY_ARGS = ["--sequence", "8", "--node", "node004", "--recover-seq8-once"]


@pytest.mark.parametrize("mode", [[], ["--submit"]])
def test_consumed_original_modes_hold_locally_before_contract_or_connection(records, monkeypatch, capsys, mode):
    monkeypatch.setattr(entry, "Session", lambda: pytest.fail("consumed original mode connected"))
    monkeypatch.setattr(entry, "local_contract", lambda *_args: pytest.fail("consumed original mode read science inputs"))
    assert entry.main(["--sequence", "8", "--node", "node004"] + mode) == 2
    output = json.loads(capsys.readouterr().out)
    assert output["automatic_retry_forbidden"] is True
    assert output["installation_attempted"] is False and output["sbatch_called"] is False


@pytest.mark.parametrize("relative", [entry.SEQ8_RECOVERY_INTENT_REL, entry.SEQ8_RECOVERY_RECEIPT_REL])
def test_any_new_recovery_record_holds_without_write_or_connection(records, monkeypatch, capsys, relative):
    records[relative.as_posix()] = {"state": "UNKNOWN"}
    before = deepcopy(records)
    events = mock_invocation(monkeypatch, records)
    assert entry.main(RECOVERY_ARGS) == 2
    assert events == [] and records == before
    assert json.loads(capsys.readouterr().out)["automatic_retry_forbidden"] is True


def test_connection_loss_consumes_local_intent_before_session_and_never_replays(records, monkeypatch, capsys):
    events = mock_invocation(monkeypatch, records, "connection")
    assert entry.main(RECOVERY_ARGS) == 2
    output = json.loads(capsys.readouterr().out)
    assert events[:3] == [("save", entry.SEQ8_RECOVERY_INTENT_REL.as_posix()), ("session_construct",), ("session_enter",)]
    assert output["automatic_retry_forbidden"] is True and output["local_actual_dispatch_consumed"] is True
    assert output["installation_attempted"] is False
    assert entry.SEQ8_RECOVERY_RECEIPT_REL.as_posix() in records
    count = len(events)
    assert entry.main(RECOVERY_ARGS) == 2
    assert len(events) == count


def test_success_reuses_single_original_scientific_path_with_distinct_provenance(records, monkeypatch, capsys):
    events = mock_invocation(monkeypatch, records)
    before = deepcopy({name: record for name, record in records.items()})
    assert entry.main(RECOVERY_ARGS) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["state"] == "SUBMITTED" and output["job_id"] == "19399"
    assert output["scientific_computation_performed"] is None
    assert [event[0] for event in events] == ["save", "session_construct", "session_enter", "reconcile", "preflight",
        "install", "preflight", "reconcile", "remote_intent", "sbatch", "remote_receipt", "save", "session_exit"]
    assert [(event[0], event[1]) for event in events if event[0] in ("preflight", "reconcile")] == [
        ("reconcile", False), ("preflight", False), ("preflight", True), ("reconcile", True)]
    intent = next(event[1] for event in events if event[0] == "remote_intent")
    assert intent["prefix"] == entry.SEQ8_PREFIX
    assert intent["recovery_provenance"]["authority_path"] == entry.SEQ8_AUTHORITY_REL.as_posix()
    command = shlex.split(next(event[1] for event in events if event[0] == "sbatch"))
    assert "--nodelist=node004" in command and "--job-name=s1-v10k-postpilot-seq8" in command
    assert any("S1_V10K_SEQUENCE=8" in arg and "S1_MANIFEST_SHA256=" in arg for arg in command)
    assert all(records[name] == record for name, record in before.items())
    remote_receipt = next(event[1] for event in events if event[0] == "remote_receipt")
    assert remote_receipt["recovery_mode"] == "recover_seq8_once"


@pytest.mark.parametrize("failure,state,sbatch_count", [
    ("preflight", "BLOCKED", 0), ("before", "BLOCKED", 0), ("install", "UNKNOWN_ACTIVE", 0),
    ("after", "UNKNOWN_ACTIVE", 0), ("remote_intent", "UNKNOWN_ACTIVE", 0),
    ("sbatch", "UNKNOWN_SUBMITTED", 1), ("remote_receipt", "UNKNOWN_SUBMITTED", 1),
    ("local_receipt", "UNKNOWN_SUBMITTED", 1)])
def test_failure_is_preserved_and_single_attempt_cannot_repeat(records, monkeypatch, capsys, failure, state, sbatch_count):
    events = mock_invocation(monkeypatch, records, failure)
    assert entry.main(RECOVERY_ARGS) == 2
    output = json.loads(capsys.readouterr().out)
    assert output["state"] == state and output["automatic_retry_forbidden"] is True
    assert sum(event[0] == "sbatch" for event in events) == sbatch_count
    assert sum(event[0] == "install" for event in events) <= 1
    if failure in ("remote_receipt", "local_receipt"):
        assert output["job_id"] == "19399"
    if failure == "local_receipt":
        assert output["recovery_receipt_error_type"] == "FileExistsError"
        assert records[entry.SEQ8_RECOVERY_RECEIPT_REL.as_posix()]["state"] == "SUBMITTED"
    assert entry.SEQ8_RECOVERY_INTENT_REL.as_posix() in records
    count = len(events)
    assert entry.main(RECOVERY_ARGS) == 2
    assert len(events) == count


def remote_reconciliation(paths=(), queue="", accounting="", node_queue="", node_state="node004|idle|0|120000|200000|192",
        installed=False, identity=("zndx", "zhengliang01", 1004, 1008)):
    root = PurePosixPath("/remote")
    names = {str(root / path) for path in paths}
    calls = []
    class StatOnlyPath:
        def __init__(self, value):
            self.path = PurePosixPath(value)
        def __truediv__(self, value):
            return StatOnlyPath(self.path / value)
        def __str__(self):
            return str(self.path)
        def __eq__(self, other):
            return isinstance(other, StatOnlyPath) and self.path == other.path
        def glob(self, pattern):
            calls.append(("glob", str(self), pattern))
            return [StatOnlyPath(path) for path in sorted(names)
                if PurePosixPath(path).parent == self.path and fnmatch.fnmatchcase(PurePosixPath(path).name, pattern)]
        def is_dir(self):
            return str(self) in names
        def read_bytes(self):
            pytest.fail("reconciliation opened file content")
        read_text = open = read_bytes
    def query(words, **_kwargs):
        calls.append(("command", words))
        assert words[0] in ("squeue", "sacct", "sinfo")
        if words[0] == "sacct":
            output = accounting
        elif words[0] == "sinfo":
            output = node_state
        else:
            output = node_queue if "-w" in words else queue
        return SimpleNamespace(returncode=0, stdout=output, stderr="")
    contract = dict(sequence=8, requested_node="node004", prefix=entry.SEQ8_PREFIX,
        code_snapshot="code_snapshots/stage1_v10k_postpilot_siblings_seq8_20261006", allocated_logical_cpus=24)
    modules = {"datetime": datetime, "json": json, "pathlib": SimpleNamespace(Path=StatOnlyPath),
        "os": SimpleNamespace(getuid=lambda: identity[2], getgid=lambda: identity[3]),
        "pwd": SimpleNamespace(getpwuid=lambda _uid: SimpleNamespace(pw_name=identity[1])),
        "socket": SimpleNamespace(gethostname=lambda: identity[0]), "subprocess": SimpleNamespace(run=query),
        "sys": SimpleNamespace(argv=["mock", str(root), json.dumps(contract), "1" if installed else "0"])}
    builtin_scope = vars(builtins).copy()
    builtin_scope["__import__"] = lambda name, *_args, **_kwargs: modules[name]
    scope = {"__builtins__": builtin_scope}
    exit_code = 0
    try:
        exec(compile(entry.REMOTE_SEQ8_RECOVERY_RECONCILIATION, "<new reconciliation only>", "exec"), scope)
    except SystemExit as exc:
        exit_code = exc.code
    return scope.get("payload"), calls, exit_code


@pytest.mark.parametrize("family", [".slurm_runs/stage1_v10k", ".direct_runs/stage1_v10k",
    ".direct_dispatches/stage1_v10k", ".slurm_claims/stage1_v10k", ".slurm_submit_intents/stage1_v10k",
    ".slurm_submit_receipts/stage1_v10k", ".direct_claims/stage1_v10k", ".direct_launch_intents/stage1_v10k",
    ".direct_transition_claims/stage1_v10k_by_prefix"])
def test_actual_remote_body_holds_current_and_earlier_coordinate_families(family, capsys):
    path = family + "/old_09875000_10000000_recert_r3"
    payload, _calls, code = remote_reconciliation(paths=[path])
    assert code == 20 and payload["existing_target_paths"] == ["/remote/" + path]


@pytest.mark.parametrize("suffix", [".json", ".npz", ".time.txt"])
def test_actual_remote_body_holds_canonical_outputs_without_reading_them(suffix, capsys):
    path = "figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2/" + entry.SEQ8_PREFIX + suffix
    payload, _calls, code = remote_reconciliation(paths=[path])
    assert code == 20 and payload["existing_target_paths"] == ["/remote/" + path]


@pytest.mark.parametrize("path", ["code_snapshots/stage1_v10k_postpilot_siblings_seq8_20261006",
    "code_snapshots/old_seq8_source", "logs/seq8_09875000_10000000_r2_slurm_old.out"])
def test_actual_remote_body_holds_old_snapshot_partial_install_or_matching_log(path, capsys):
    payload, _calls, code = remote_reconciliation(paths=[path])
    assert code == 20
    assert payload["existing_target_paths"] or payload["matching_logs"]


def test_only_complete_own_installation_snapshot_is_allowed_after_install(capsys):
    snapshot = "code_snapshots/stage1_v10k_postpilot_siblings_seq8_20261006"
    payload, _calls, code = remote_reconciliation(paths=[snapshot], installed=True)
    assert code == 0 and payload["existing_target_paths"] == []
    payload, _calls, code = remote_reconciliation(paths=[snapshot, "code_snapshots/old_seq8_source"], installed=True)
    assert code == 20 and payload["existing_target_paths"] == ["/remote/code_snapshots/old_seq8_source"]


@pytest.mark.parametrize("source", ["job_name", "comment", "accounting", "node_queue"])
def test_actual_remote_body_holds_scheduler_or_accounting_target(source, capsys):
    values = dict(queue="", accounting="", node_queue="")
    if source == "job_name":
        values["queue"] = "123|PENDING|24|s1-v10k-postpilot-seq8|"
    elif source == "comment":
        values["queue"] = "123|PENDING|24|custom|seq8_09875000_10000000_r2_slurm_old"
    elif source == "accounting":
        values["accounting"] = "123|custom|FAILED|node004|seq8_09875000_10000000_r2_slurm_old"
    else:
        values["node_queue"] = "123|other-user|RUNNING|other-job"
    _payload, _calls, code = remote_reconciliation(**values)
    assert code == 20


@pytest.mark.parametrize("cpus,expected", [(24, 0), (48, 20)])
def test_actual_remote_body_uses_expanded_actual_account_cpus_not_pending_requests(cpus, expected, capsys):
    queue = f"19271_5|RUNNING|{cpus}|s2-pems-baseline|\n19271_7|PENDING|12|s2-pems-baseline|"
    payload, calls, code = remote_reconciliation(queue=queue)
    assert code == expected and payload["account_allocated_cpus"] == cpus
    assert payload["account_cpu_limit"] == 48 and payload["requested_allocated_cpus"] == 24
    commands = [event[1] for event in calls if event[0] == "command"]
    assert all(words[0] in ("squeue", "sacct", "sinfo") for words in commands)
    assert "-r" in commands[0]
    assert payload["write_performed"] is False and payload["scientific_computation_performed"] is False


@pytest.mark.parametrize("identity", [("other", "zhengliang01", 1004, 1008),
    ("zndx", "other", 1004, 1008), ("zndx", "zhengliang01", 0, 1008)])
def test_actual_remote_body_checks_login_identity_before_path_or_scheduler_reads(identity):
    with pytest.raises(RuntimeError, match="identity"):
        remote_reconciliation(identity=identity)
