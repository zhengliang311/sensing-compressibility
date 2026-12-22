"""NEW in-memory source-asset caller contracts; no real worker bytes or SSH."""
import ast
import base64
import datetime
import io
import json
from pathlib import Path
import stat
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[1]
PREP = "logs/stage2_pems_l1_paired_worker_source_asset_consumer_preparation_20261010_r1.json"
INPUT = "configs/stage2_pems_l1_paired_worker_source_asset_input_20261010_r1.json"
SCOPE = json.loads((ROOT / PREP).read_text(encoding="utf-8"))
PLAN = json.loads((ROOT / INPUT).read_text(encoding="utf-8"))
INTENT = SCOPE["intent_path"]
RECEIPT = SCOPE["receipt_path"]
BODY = PLAN["installation_input"]["body_source_local_relative_path"]
TARGET = PLAN["proposed_source_path"]
DIRECTORY = TARGET.split("/scripts/revision/")[0]
PRIMITIVE = "scripts/revision/submit_stage1_v10k_slot3_slurm_r3_via_gpu2.py"
SYNTHETIC_BODY = b"synthetic worker fixture\n"


def execute(source, namespace, *, exits):
    nodes = [node for node in ast.parse(source).body
             if not isinstance(node, (ast.Import, ast.ImportFrom))]
    printed = []
    namespace.update(ast=ast, base64=base64, datetime=datetime, json=json,
                     print=printed.append)
    if exits:
        with pytest.raises(SystemExit) as ended:
            exec(compile(ast.Module(body=nodes, type_ignores=[]), "<new-source-asset>", "exec"), namespace)
        code = ended.value.code
    else:
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "<new-source-asset>", "exec"), namespace)
        code = 0
    assert len(printed) == 1
    return code, json.loads(printed[0])


class MemoryPath:
    def __init__(self, fs, name):
        self.fs, self.name = fs, str(name)

    def __str__(self):
        return self.name

    def resolve(self):
        return self

    def exists(self):
        return self.name in self.fs.files

    def read_text(self, encoding):
        self.fs.events.append(("read_text", self.name))
        return self.fs.files[self.name]

    def read_bytes(self):
        assert self.name == BODY
        self.fs.events.append(("body_read", self.name))
        return self.fs.files[self.name]

    def open(self, mode, encoding):
        assert mode == "x"
        self.fs.events.append(("exclusive_open", self.name))
        if self.name in self.fs.files:
            raise FileExistsError(self.name)
        if self.name == RECEIPT and self.fs.receipt_error:
            raise OSError("synthetic receipt write failure")
        self.fs.files[self.name] = ""
        fs, name = self.fs, self.name

        class Writer(io.StringIO):
            def __exit__(self, *args):
                fs.files[name] = self.getvalue()
                self.close()

        return Writer()


class Caller:
    def __init__(self):
        self.files = {PREP: json.dumps(SCOPE), INPUT: json.dumps(PLAN),
                      PRIMITIVE: 'INSTALL_FILE = "existing primitive fixture"\n',
                      BODY: SYNTHETIC_BODY}
        self.events, self.calls = [], []
        self.receipt_error = False
        self.session_error = None
        self.session_count = 0
        self.replies = [
            {"host": "zndx", "uid": 1004, "gid": 1008,
             "asset_directory": DIRECTORY, "occupied": False},
            {"state": "INSTALLED", "path": TARGET,
             "sha256": PLAN["installation_input"]["expected_sha256"]},
            {"host": "zndx", "uid": 1004, "gid": 1008, "source_path": TARGET,
             "byte_count": len(SYNTHETIC_BODY), "device": 41, "inode": 12345}]

    def session(self):
        assert INTENT in self.files
        self.events.append(("session", None))
        self.session_count += 1
        if self.session_error:
            raise self.session_error
        owner = self

        class Session:
            selected_gateway = "GPU2"

            def __enter__(self):
                return self

            def __exit__(self, *args):
                owner.events.append(("session_closed", None))

            def login(self, command):
                owner.calls.append(command)
                value = owner.replies[len(owner.calls) - 1]
                if isinstance(value, Exception):
                    raise value
                if isinstance(value, SimpleNamespace):
                    return value
                return SimpleNamespace(returncode=0, stdout=json.dumps(value), stderr="")

        return Session()

    def run(self):
        return execute(SCOPE["consumer"], {
            "Path": lambda name: MemoryPath(self, name),
            "sys": SimpleNamespace(path=SimpleNamespace(insert=lambda *args: None)),
            "transport": SimpleNamespace(Session=self.session,
                python_command=lambda source, *args, environment: (source, args, environment))}, exits=True)


@pytest.mark.parametrize("consumed", [INTENT, RECEIPT])
def test_local_consumed_attempt_holds_before_session_or_body_read(consumed):
    caller = Caller()
    caller.files[consumed] = "preserved"
    code, report = caller.run()
    assert code == 2 and "already consumed" in report["error"]
    assert caller.session_count == 0 and caller.calls == caller.events == []
    assert caller.files[consumed] == "preserved"


def test_success_single_session_three_requests_and_once_only_body_transfer():
    caller = Caller()
    code, report = caller.run()
    assert code == 0 and report["capture_complete"] is True
    assert caller.session_count == 1 and len(caller.calls) == 3
    assert caller.events.count(("body_read", BODY)) == 1
    assert caller.events.index(("exclusive_open", INTENT)) < caller.events.index(("session", None))
    assert [item["phase"] for item in report["raw_results"]] == [
        "directory_occupancy", "exclusive_installation", "installed_file_stat"]
    source, args, env = caller.calls[1]
    assert source == "existing primitive fixture"
    values = PLAN["installation_input"]
    assert args == (values["remote_root"], values["remote_relative_path"],
                    values["expected_sha256"], base64.b64encode(SYNTHETIC_BODY).decode(), "644")
    assert all(command[2] == {"PYTHONDONTWRITEBYTECODE": "1"} for command in caller.calls)
    assert set(report["file_identity"]) == {
        "role", "source_path", "virtual_path", "byte_count", "sha256", "device", "inode"}
    assert report["file_identity"]["role"] == "code"
    assert report["file_identity"]["virtual_path"] == "/scope/code/scripts/revision/" + BODY.rsplit("/", 1)[1]
    assert json.loads(caller.files[RECEIPT])["capture_complete"] is True
    assert report["scientific_execution"] is report["reviewed_for_paired_production"] is False


def test_occupied_unknown_and_reused_or_nonzero_receipts_preserve_raw_without_next_request():
    for phase, reply in [
        (0, {"host": "zndx", "uid": 1004, "gid": 1008, "asset_directory": DIRECTORY, "occupied": True}),
        (0, SimpleNamespace(returncode=1, stdout="", stderr="observation failed")),
        (1, {"state": "REUSED", "path": TARGET, "sha256": PLAN["installation_input"]["expected_sha256"]}),
        (1, SimpleNamespace(returncode=1, stdout="", stderr="installation failed"))]:
        caller = Caller()
        caller.replies[phase] = reply
        code, report = caller.run()
        assert code == 2 and report["capture_complete"] is False
        assert len(caller.calls) == len(report["raw_results"]) == phase + 1
        assert caller.session_count == 1 and INTENT in caller.files and RECEIPT in caller.files
        if phase == 0:
            assert ("body_read", BODY) not in caller.events
        else:
            assert report["installation_performed"] is False


def test_connection_install_and_receipt_uncertainty_consumes_without_retry():
    for failure in ("connection", "installation", "receipt"):
        caller = Caller()
        if failure == "connection":
            caller.session_error = EOFError("synthetic connection loss")
        elif failure == "installation":
            caller.replies[1] = EOFError("synthetic response loss")
        else:
            caller.receipt_error = True
        code, report = caller.run()
        assert code == 2 and report["capture_complete"] is False
        assert caller.session_count == 1 and INTENT in caller.files
        if failure == "installation":
            assert report["installation_command_attempted"] is True
            assert len(caller.calls) == 2 and len(report["raw_results"]) == 1
        before = (caller.session_count, len(caller.calls))
        code, second = caller.run()
        assert code == 2 and "already consumed" in second["error"]
        assert (caller.session_count, len(caller.calls)) == before


def test_remote_identity_precedes_occupancy_and_single_regular_stat_without_content_reads():
    operations = []
    namespace = {"os": SimpleNamespace(getuid=lambda: 0, getgid=lambda: 1008),
                 "socket": SimpleNamespace(gethostname=lambda: "zndx"),
                 "pathlib": SimpleNamespace(Path=lambda name: pytest.fail("identity must precede occupancy"))}
    with pytest.raises(RuntimeError, match="identity differs"):
        execute(SCOPE["occupancy_source"], namespace, exits=False)
    namespace["os"].getuid = lambda: 1004
    namespace["pathlib"].Path = lambda name: SimpleNamespace(
        exists=lambda: operations.append(("exists", name)) or False)
    _, observed = execute(SCOPE["occupancy_source"], namespace, exits=False)
    assert observed["occupied"] is False and operations == [("exists", DIRECTORY)]
    operations.clear()
    namespace["os"].stat = lambda name: operations.append(("stat", name)) or SimpleNamespace(
        st_mode=stat.S_IFREG, st_size=len(SYNTHETIC_BODY), st_dev=41, st_ino=12345)
    namespace.update(stat=stat, open=lambda *args: pytest.fail("source reread forbidden"))
    _, observed = execute(SCOPE["stat_source"], namespace, exits=False)
    assert operations == [("stat", TARGET)] and observed["device"] == 41
    namespace["os"].stat = lambda name: SimpleNamespace(st_mode=stat.S_IFDIR, st_size=20)
    with pytest.raises(RuntimeError, match="nonempty regular file"):
        execute(SCOPE["stat_source"], namespace, exits=False)
