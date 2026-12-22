import ast
import json
from types import SimpleNamespace

import pytest

from scripts.revision import stage1_v10k_slot1_r3 as worker


def observation(node="node001", **updates):
    result = dict(
        node=node,
        active=[],
        queue=[],
        logical_cpus=192,
        load1=8,
        mem_available_kib=180_000_000,
        cpus=list(range(12)),
        core_busy=[0.01] * 12,
    )
    result.update(updates)
    return result


@pytest.mark.parametrize(
    "updates",
    [
        {"active": [123]},
        {"queue": ["123"]},
        {"mem_available_kib": 100},
        {"core_busy": [1] * 12},
        {"cpus": [0] * 12},
        {"load1": 180},
    ],
)
def test_unavailable_resources_block(updates):
    with pytest.raises(worker.direct.SafetyError):
        worker.select_node([observation(**updates)])


def test_node007_never_selected_but_active_process_blocks():
    assert worker.select_node([observation(), observation("node007")])["node"] == "node001"
    with pytest.raises(worker.direct.SafetyError):
        worker.select_node([observation(), observation("node007", active=[123])])


def test_command_is_fixed_and_has_exact_cpu_limit():
    b = SimpleNamespace(manifest_sha256="bundle", runner_sha256="runner")
    cmd = worker.runner_command("node001", list(range(12)), b, "run")
    assert cmd[:3] == ["/usr/bin/taskset", "-c", ",".join(map(str, range(12)))]
    assert cmd[cmd.index("--prefix") + 1] == worker.PREFIX
    assert cmd[cmd.index("--lower") + 1] == "1.05"
    assert cmd[cmd.index("--upper") + 1] == "1.053125"
    assert "--force" not in cmd


def test_default_main_never_installs_or_launches(monkeypatch, capsys):
    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def node(self, *args, **kwargs):
            pytest.fail("launch attempted")

    monkeypatch.setattr(worker.direct, "Session", Session)
    monkeypatch.setattr(worker.direct, "local_bundle", lambda: None)
    monkeypatch.setattr(worker, "plan", lambda *args: {"action": "plan", "write_performed": False})
    monkeypatch.setattr(
        worker.direct, "install_bundle", lambda *args: pytest.fail("upload attempted")
    )
    assert worker.main([]) == 0
    assert json.loads(capsys.readouterr().out)["write_performed"] is False


def test_probe_sources_compile_and_do_not_include_mutations():
    for source in [worker.NODE_PROBE, worker.PATH_PROBE]:
        ast.parse(source)
        for token in ["mkdir", "unlink", "write_text", "write_bytes", "flock", "Popen"]:
            assert token not in source
    ast.parse(worker.LAUNCH)
    assert "resource.RLIMIT_AS" in worker.LAUNCH
    assert "intent.open('x')" in worker.LAUNCH


def test_launch_error_is_unknown_and_not_retried(monkeypatch, capsys):
    calls = []

    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def node(self, *args, **kwargs):
            calls.append("launch")
            raise OSError("transport disconnected")

    monkeypatch.setattr(worker.direct, "Session", Session)
    monkeypatch.setattr(worker.direct, "local_bundle", lambda: None)
    monkeypatch.setattr(worker.direct, "install_bundle", lambda *args: calls.append("upload"))
    monkeypatch.setattr(worker, "plan", lambda *args: {"node": "node001"})
    assert worker.main(["--launch"]) == 2
    assert calls == ["upload", "launch"]
    assert json.loads(capsys.readouterr().out)["state"] == "UNKNOWN_ACTIVE"
