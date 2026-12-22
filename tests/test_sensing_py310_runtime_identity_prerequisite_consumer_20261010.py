"""Only the new inline caller, with imports/bootstrap removed and memory fakes."""
import ast
import datetime
import json
from pathlib import Path
from types import SimpleNamespace

PREPARATION = Path(__file__).resolve().parents[1] / "logs/sensing_py310_runtime_identity_prerequisite_consumer_preparation_20261010_r1.json"
RECORD = json.loads(PREPARATION.read_text(encoding="utf-8"))
REQUEST = "configs/stage1_v10k_parent_runtime_identity_request_20261009_r1.json"
SCOPE = "logs/sensing_py310_runtime_identity_prerequisite_consumer_preparation_20261010_r1.json"
FLAGS = ("scientific_execution", "runtime_identity_observed", "actual_submit",
         "snapshot_installed", "software_dispatch_attempted")


def run_caller(allocated=0, result=None, local_records=(), preflight_error=None):
    calls = {"build": 0, "sessions": 0, "login": [], "preflight": [], "commands": []}
    payload = {"reconciliation": {"existing": [], "matching": [], "accounting": ""},
               "capacity": {"mem_available_kib": 1048576, "load_1m": 0.1, "logical_cpus": 192}}
    contract = {"request_id": "py310_identity_20261009_r1",
                "allocation": {"node": "node006", "cpus": 1, "account_cpu_limit": 48}}
    texts = {REQUEST: "{}", SCOPE: json.dumps(RECORD)}

    class MemoryPath:
        def __init__(self, value):
            self.value = str(value)

        def __str__(self):
            return self.value

        def __truediv__(self, part):
            return MemoryPath(self.value + "/" + part)

        def glob(self, pattern):
            assert pattern == "*"
            return [MemoryPath(value) for value in local_records]

        def read_text(self, encoding):
            assert encoding == "utf-8"
            return texts[self.value]

    def build_contract(request):
        calls["build"] += 1
        assert request == {}
        return contract

    def python_command(source, **kwargs):
        calls["commands"].append((source, kwargs))
        return ("account-observation", source, kwargs)

    class Session:
        selected_gateway = "GPU2"

        def __enter__(self):
            calls["sessions"] += 1
            return self

        def __exit__(self, *_):
            return False

        def login(self, command):
            calls["login"].append(command)
            return result or SimpleNamespace(
                returncode=0, stderr="",
                stdout=json.dumps({"uid": 1004, "gid": 1008, "owner": "zhengliang01",
                                   "queue": "19337|R|24|stage1|seq8",
                                   "account_allocated_cpus": allocated}))

    def preflight(session, c, primitives, local_existing, installed):
        calls["preflight"].append((session, c, primitives, local_existing, installed))
        assert c is contract and local_existing == [] and installed is False
        assert vars(primitives) == {"python_command": python_command}
        if preflight_error:
            raise preflight_error
        return payload

    tree = ast.parse(RECORD["consumer"])
    # Do not import either real controller, transport, or execute the sys.path bootstrap.
    tree.body = [node for node in tree.body if not isinstance(node, (ast.Import, ast.ImportFrom))
                 and not (isinstance(node, ast.Expr) and ast.unparse(node).startswith("sys.path.insert("))]
    printed = []
    namespace = {"datetime": datetime, "json": json, "Path": MemoryPath, "SimpleNamespace": SimpleNamespace,
                 "controller": SimpleNamespace(LOCAL_ROOT=MemoryPath("."), FAMILY="stage1_v10k_parent_runtime_identity",
                                               build_contract=build_contract, preflight=preflight),
                 "transport": SimpleNamespace(Session=Session, python_command=python_command),
                 "print": lambda text: printed.append(json.loads(text))}
    try:
        exec(compile(tree, str(PREPARATION), "exec"), namespace)
    except SystemExit as exc:
        exit_code = exc.code
    else:
        raise AssertionError("caller must terminate")
    assert len(printed) == 1
    assert all(printed[0][flag] is False for flag in FLAGS)
    return printed[0], calls, exit_code, payload


def test_eligible_calls_original_preflight_once_and_retains_payload():
    report, calls, code, payload = run_caller(allocated=24)
    assert code == 0 and report["capture_complete"] is True and report["eligible"] is True
    assert report["preflight_observation"] == payload and report["selected_gateway"] == "GPU2"
    assert (calls["build"], calls["sessions"], len(calls["login"]), len(calls["preflight"])) == (1, 1, 1, 1)
    assert calls["commands"] == [(RECORD["readonly_account_source"], {"environment": {"PYTHONDONTWRITEBYTECODE": "1"}})]
    assert report["account_result"]["returncode"] == 0


def test_account_48_plus_one_waits_without_preflight():
    report, calls, code, _ = run_caller(allocated=48)
    assert code == 0 and report["state"] == "WAIT_ACCOUNT_CPU_CAPACITY"
    assert report["capture_complete"] is True and report["eligible"] is False
    assert report["preflight_called"] is False and calls["preflight"] == []
    assert calls["sessions"] == 1 and len(calls["login"]) == 1


def test_nonzero_or_invalid_json_keeps_raw_result_without_reconnect():
    for result in (SimpleNamespace(returncode=1, stdout="partial queue", stderr="scheduler unavailable"),
                   SimpleNamespace(returncode=0, stdout="not-json", stderr="")):
        report, calls, code, _ = run_caller(result=result)
        assert code == 2 and report["capture_complete"] is False
        assert report["account_result"] == vars(result)
        assert "account_observation" not in report and report["preflight_called"] is False
        assert calls["sessions"] == 1 and len(calls["login"]) == 1 and calls["preflight"] == []


def test_local_records_hold_before_session_and_preflight_error_is_not_retried():
    report, calls, code, _ = run_caller(local_records=("logs/stage1_v10k_parent_runtime_identity/submit_intent.json",))
    assert code == 2 and report["local_existing"]
    assert (calls["build"], calls["sessions"], len(calls["login"]), len(calls["preflight"])) == (0, 0, 0, 0)
    report, calls, code, _ = run_caller(preflight_error=ValueError("fresh measured software capacity held"))
    assert code == 2 and report["error_type"] == "ValueError" and report["capture_complete"] is False
    assert report["account_result"]["returncode"] == 0 and report["preflight_called"] is True
    assert (calls["build"], calls["sessions"], len(calls["login"]), len(calls["preflight"])) == (1, 1, 1, 1)
