"""New second-recovery control only; all remote effects are mocked."""

from copy import deepcopy
import json
from pathlib import Path
import shlex

import pytest

from scripts.revision import submit_stage1_v10k_postpilot_siblings_slurm_20261006_via_gpu2 as entry


ARGS = ["--sequence", "8", "--node", "node004", "--recover-seq8-second-once"]
HISTORY_FILES = (entry.SEQ8_SECOND_AUTHORITY_REL, entry.SEQ8_RECOVERY_INTENT_REL,
    entry.SEQ8_RECOVERY_RECEIPT_REL, entry.SEQ8_SECOND_HISTORY_REL)


class RecordPath:
    def __init__(self, records, name=""):
        self.records, self.name = records, name

    def __truediv__(self, relative):
        relative = str(relative).replace("\\", "/")
        return RecordPath(self.records, self.name + "/" + relative if self.name else relative)

    def exists(self):
        return self.name in self.records

    def read_text(self, **_kwargs):
        if not self.exists():
            raise FileNotFoundError(self.name)
        return json.dumps(self.records[self.name])


@pytest.fixture
def records(monkeypatch):
    # Only the four existing, small authority/history JSON records are read.
    root = Path(__file__).resolve().parents[1]
    records = {relative.as_posix(): json.loads((root/relative).read_text(encoding="utf-8"))
               for relative in HISTORY_FILES}
    monkeypatch.setattr(entry, "LOCAL_ROOT", RecordPath(records))
    return records


def test_real_saved_history_is_consumed_without_promoting_it_to_fresh_admission(records):
    original = deepcopy(records)
    evidence = entry.seq8_second_recovery_evidence(8, "node004")
    assert records == original
    assert evidence["authority_path"] == entry.SEQ8_SECOND_AUTHORITY_REL.as_posix()
    assert evidence["prior_recovery_intent_path"] == entry.SEQ8_RECOVERY_INTENT_REL.as_posix()
    assert evidence["prior_recovery_receipt_path"] == entry.SEQ8_RECOVERY_RECEIPT_REL.as_posix()
    assert evidence["historical_absence_observed_at_utc"] == "2026-10-09T08:42:18.393779+00:00"
    assert evidence["fresh_reconciliation_still_required"] is True
    assert evidence["prior_recovery_receipt"]["installation_attempted"] is False
    assert evidence["historical_post_failure"]["consumer_record"]["reconciliation"]["node_state"] == [
        "node004|idle|13.00|20981|192793|192"]
    assert "historical_absence" not in evidence  # No historical record is returned as current admission.


@pytest.mark.parametrize("field,value", [
    ("human_statement", "进度如何？"), ("recovery_mode", "recover_seq8_once"),
    ("original_modes_replay_allowed", True), ("max_actual_recovery_invocations", True),
    ("prior_recovery_receipt", "other.json"),
])
def test_new_authority_must_be_exact(records, field, value):
    records[entry.SEQ8_SECOND_AUTHORITY_REL.as_posix()][field] = value
    with pytest.raises(entry.base.SubmissionError, match="authority"):
        entry.seq8_second_recovery_evidence(8, "node004")


@pytest.mark.parametrize("target", [(8, "node006"), (4, "node004")])
def test_second_mode_is_fixed_to_original_seq8_node004_before_history_reads(records, target):
    records.clear()
    with pytest.raises(entry.base.SubmissionError, match="fixed"):
        entry.seq8_second_recovery_evidence(*target)


@pytest.mark.parametrize("change", ["prior_run", "uncertain_prior", "partial_capture"])
def test_adverse_or_incomplete_preserved_history_is_held(records, change):
    if change == "prior_run":
        records[entry.SEQ8_RECOVERY_INTENT_REL.as_posix()]["run_id"] = "other"
    elif change == "uncertain_prior":
        records[entry.SEQ8_RECOVERY_RECEIPT_REL.as_posix()]["state"] = "UNKNOWN_SUBMITTED"
    else:
        records[entry.SEQ8_SECOND_HISTORY_REL.as_posix()]["consumer_record"]["capture_complete"] = False
    with pytest.raises(entry.base.SubmissionError):
        entry.seq8_second_recovery_evidence(8, "node004")


def mock_invocation(monkeypatch, records, failure=""):
    events = []
    task = dict(sequence=8, prefix=entry.SEQ8_PREFIX, interval=[0.9875, 1.0])
    contract = dict(sequence=8, task=task, prefix=entry.SEQ8_PREFIX, requested_node="node004",
        job_name="s1-v10k-postpilot-seq8", code_snapshot="code_snapshots/stage1_v10k_postpilot_siblings_seq8_20261006",
        allocated_logical_cpus=24)

    def save(relative, payload):
        events.append(("save", relative.as_posix()))
        assert relative in (entry.SEQ8_SECOND_INTENT_REL, entry.SEQ8_SECOND_RECEIPT_REL)
        if relative.as_posix() in records:
            raise FileExistsError(relative.as_posix())
        records[relative.as_posix()] = deepcopy(payload)
        if failure == "local_receipt" and relative == entry.SEQ8_SECOND_RECEIPT_REL:
            raise OSError("mock receipt fsync response lost")

    class Session:
        def __init__(self):
            events.append(("session_construct",))
            assert entry.SEQ8_SECOND_INTENT_REL.as_posix() in records
            if failure == "connection":
                raise EOFError("mock connection response lost")

        def __enter__(self):
            events.append(("session_enter",))
            return self

        def __exit__(self, *_args):
            events.append(("session_exit",))

        def login(self, command):
            if isinstance(command, str):
                assert command.startswith("sbatch --parsable ")
                events.append(("sbatch", command))
                if failure == "sbatch":
                    raise EOFError("mock sbatch response lost")
                return entry.transport.Result("19499\n", "", 0)
            source, arguments = command
            assert source in (entry.base.CREATE_INTENT, entry.SAVE_RECEIPT)
            stage = "remote_intent" if source == entry.base.CREATE_INTENT else "remote_receipt"
            events.append((stage, json.loads(arguments[1])))
            if failure == stage:
                raise EOFError("mock " + stage + " response lost")
            return entry.transport.Result("{}", "", 0)

    def reconcile(_session, _contract, installed=False):
        events.append(("reconcile", installed))
        if failure == ("after" if installed else "before"):
            raise entry.base.SubmissionError("mock fresh target/accounting held")
        return dict(observed_at_utc="fresh-after" if installed else "fresh-before",
            account_allocated_cpus=0, installed_snapshot_allowed=installed)

    def preflight(_session, _contract, installed=False):
        events.append(("preflight", installed))
        if failure == "preflight":
            raise entry.base.SubmissionError("mock fresh ordinary resource admission held")
        return {}

    def install(_session, _contract):
        events.append(("install",))
        if failure == "install":
            raise EOFError("mock partial exclusive installation")
        return "f" * 64

    monkeypatch.setattr(entry, "Session", Session)
    monkeypatch.setattr(entry, "local_contract", lambda *_args: deepcopy(contract))
    monkeypatch.setattr(entry, "save_continuation_record", save)
    monkeypatch.setattr(entry, "seq8_recovery_reconciliation", reconcile)
    monkeypatch.setattr(entry, "preflight", preflight)
    monkeypatch.setattr(entry, "install", install)
    monkeypatch.setattr(entry.transport, "python_command", lambda source, *args, **_kwargs: (source, args))
    return events


@pytest.mark.parametrize("relative", [entry.SEQ8_SECOND_INTENT_REL, entry.SEQ8_SECOND_RECEIPT_REL])
def test_either_new_record_blocks_replay_before_contract_or_connection(records, monkeypatch, capsys, relative):
    records[relative.as_posix()] = dict(state="UNKNOWN")
    original = deepcopy(records)
    events = mock_invocation(monkeypatch, records)
    assert entry.main(ARGS) == 2
    assert events == [] and records == original
    assert json.loads(capsys.readouterr().out)["automatic_retry_forbidden"] is True


@pytest.mark.parametrize("mode", [[], ["--submit"], ["--recover-seq8-once"]])
def test_second_authority_does_not_reopen_any_consumed_original_mode(records, monkeypatch, capsys, mode):
    monkeypatch.setattr(entry, "Session", lambda: pytest.fail("consumed original mode connected"))
    monkeypatch.setattr(entry, "local_contract", lambda *_args: pytest.fail("consumed original mode rebuilt a contract"))
    original = deepcopy(records)
    assert entry.main(["--sequence", "8", "--node", "node004"] + mode) == 2
    assert json.loads(capsys.readouterr().out)["automatic_retry_forbidden"] is True
    assert records == original


def test_success_consumes_new_intent_before_session_then_reuses_original_atomic_block(records, monkeypatch, capsys):
    original = deepcopy(records)
    events = mock_invocation(monkeypatch, records)
    assert entry.main(ARGS) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["state"] == "SUBMITTED" and output["job_id"] == "19499"
    assert output["recovery_mode"] == "recover_seq8_second_once"
    assert output["recovery_intent"] == entry.SEQ8_SECOND_INTENT_REL.as_posix()
    assert output["recovery_authority"] == entry.SEQ8_SECOND_AUTHORITY_REL.as_posix()
    assert output["scientific_computation_performed"] is None
    assert [event[0] for event in events] == ["save", "session_construct", "session_enter", "reconcile", "preflight",
        "install", "preflight", "reconcile", "remote_intent", "sbatch", "remote_receipt", "save", "session_exit"]
    assert [(event[0], event[1]) for event in events if event[0] in ("reconcile", "preflight")] == [
        ("reconcile", False), ("preflight", False), ("preflight", True), ("reconcile", True)]
    intent = next(event[1] for event in events if event[0] == "remote_intent")
    provenance = intent["recovery_provenance"]
    assert provenance["mode"] == "recover_seq8_second_once"
    assert provenance["local_intent_path"] == entry.SEQ8_SECOND_INTENT_REL.as_posix()
    assert provenance["prior_recovery_intent_path"] == entry.SEQ8_RECOVERY_INTENT_REL.as_posix()
    assert provenance["original_failed_run_id"] == "seq8_09875000_10000000_r2_slurm_20261009T071512Z"
    assert provenance["fresh_before_install"]["observed_at_utc"] == "fresh-before"
    assert provenance["fresh_after_install"]["observed_at_utc"] == "fresh-after"
    assert provenance["original_modes_replay_allowed"] is provenance["consumed_recovery_replay_allowed"] is False
    command = shlex.split(next(event[1] for event in events if event[0] == "sbatch"))
    assert "--nodelist=node004" in command and "--job-name=s1-v10k-postpilot-seq8" in command
    assert any("S1_V10K_SEQUENCE=8" in word for word in command)
    assert all(records[name] == value for name, value in original.items())
    assert records[entry.SEQ8_SECOND_INTENT_REL.as_posix()]["state"] == "SEQ8_SECOND_ONCE_RECOVERY_DISPATCH_INTENT"


@pytest.mark.parametrize("failure,state,sbatch_count", [
    ("connection", "BLOCKED", 0), ("before", "BLOCKED", 0), ("preflight", "BLOCKED", 0),
    ("install", "UNKNOWN_ACTIVE", 0), ("after", "UNKNOWN_ACTIVE", 0),
    ("remote_intent", "UNKNOWN_ACTIVE", 0), ("sbatch", "UNKNOWN_SUBMITTED", 1),
    ("remote_receipt", "UNKNOWN_SUBMITTED", 1), ("local_receipt", "UNKNOWN_SUBMITTED", 1),
])
def test_failures_are_preserved_exclusively_and_cannot_repeat(records, monkeypatch, capsys, failure, state, sbatch_count):
    original = deepcopy(records)
    events = mock_invocation(monkeypatch, records, failure)
    assert entry.main(ARGS) == 2
    output = json.loads(capsys.readouterr().out)
    assert output["state"] == state and output["automatic_retry_forbidden"] is True
    assert output["local_actual_dispatch_consumed"] is True
    assert output["recovery_mode"] == "recover_seq8_second_once"
    assert events[0] == ("save", entry.SEQ8_SECOND_INTENT_REL.as_posix())
    assert sum(event[0] == "sbatch" for event in events) == sbatch_count
    assert sum(event[0] == "install" for event in events) <= 1
    assert entry.SEQ8_SECOND_RECEIPT_REL.as_posix() in records
    assert all(records[name] == value for name, value in original.items())
    if failure in ("remote_receipt", "local_receipt"):
        assert output["job_id"] == "19499"
    if failure == "local_receipt":
        assert output["recovery_receipt_error_type"] == "FileExistsError"
        assert records[entry.SEQ8_SECOND_RECEIPT_REL.as_posix()]["state"] == "SUBMITTED"
    count = len(events)
    assert entry.main(ARGS) == 2
    assert len(events) == count
