from __future__ import annotations

import json
import shlex
from pathlib import PurePosixPath
from types import SimpleNamespace

import pytest

from scripts.revision import provision_stage2_pems_l1_selector_runtime_20261001_via_gpu2 as provisioner


def remote_namespace():
    namespace = {"__name__": "mocked_runtime_preparation"}
    exec(provisioner.REMOTE_PROVISION, namespace)
    namespace["pathlib"] = SimpleNamespace(Path=PurePosixPath)
    return namespace


def test_default_is_zero_action_without_session(monkeypatch, capsys):
    monkeypatch.setattr(provisioner, "Session", lambda: pytest.fail("default must not create a session"))
    assert provisioner.main([]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["write_performed"] is False and result["runtime_provisioning_performed"] is False
    assert result["scientific_computation_performed"] is False
    assert result["runtime_status"] == "UNPROVISIONED_UNVERIFIED"


def test_pinned_bootstrap_and_real_create_command_isolation():
    namespace = remote_namespace()
    plan = provisioner.PLAN
    command = namespace["create_argv"](plan)
    assert command[:5] == [plan["tool_root"] + "/bin/micromamba", "--no-rc", "--root-prefix", plan["tool_root"] + "/root", "create"]
    assert "--copy" in command and "--strict-channel-priority" in command
    assert command[command.index("--prefix") + 1] == plan["runtime_prefix"]
    assert command[-3:] == ["python=3.13", "python_abi=3.13=*_cp313", "numpy=2.4.4=py313hf6604e3_0"]
    assert plan["micromamba_sha256"] == "8761c382127e6363bd9e0a2451aa3ef90d071a79133f736e2f759a3bf13040dd"
    assert plan["micromamba_member"] == "bin/micromamba"
    compile(provisioner.RUNTIME_IDENTITY_SOURCE, "<runtime-import-only>", "exec")
    assert "numpy.arange" not in provisioner.RUNTIME_IDENTITY_SOURCE
    assert "numpy.array" not in provisioner.RUNTIME_IDENTITY_SOURCE


def test_tools_cache_and_environment_do_not_borrow_other_runtime():
    namespace = remote_namespace()
    namespace["os"] = SimpleNamespace(environ={"PYTHONPATH": "/existing-env", "LD_LIBRARY_PATH": "/existing-lib",
        "CONDA_PREFIX": "/existing-env", "GPU2_PASSWORD": "transient", "HPC_PASSWORD": "transient"})
    environment = namespace["isolated_environment"](provisioner.PLAN)
    assert not set(("PYTHONPATH", "LD_LIBRARY_PATH", "CONDA_PREFIX", "GPU2_PASSWORD", "HPC_PASSWORD")) & set(environment)
    for name in ("MAMBA_ROOT_PREFIX", "CONDA_PKGS_DIRS", "CONDA_ENVS_PATH", "XDG_CACHE_HOME", "TMPDIR"):
        assert environment[name].startswith(provisioner.PLAN["tool_root"] + "/")


@pytest.mark.parametrize("existing", ["runtime_prefix", "tool_root", "intent"])
def test_existing_prefix_or_intent_refuses_before_writes(existing):
    namespace = remote_namespace()
    plan = provisioner.PLAN
    occupied = plan[existing] if existing != "intent" else plan["tool_root"] + "/provision_intent.json"

    class FakePath:
        def __init__(self, value): self.value = str(value)
        def __truediv__(self, value): return FakePath(self.value + "/" + value)
        def exists(self): return self.value == occupied

    namespace["pathlib"] = SimpleNamespace(Path=FakePath)
    namespace["socket"] = SimpleNamespace(gethostname=lambda: "node004")
    namespace["os"] = SimpleNamespace(getuid=lambda: 1004, getgid=lambda: 1008)
    with pytest.raises(FileExistsError, match="forbids"):
        namespace["precheck"](plan)


@pytest.mark.parametrize("mode", ["confirmed", "blocked", "failed", "disconnect", "unparseable"])
def test_one_remote_request_timeout_quoting_and_no_retry(monkeypatch, capsys, mode):
    calls = []

    class FakeSession:
        def __enter__(self): return self
        def __exit__(self, *_args): return None
        def node(self, node, command, *, timeout):
            calls.append((node, command, timeout))
            if mode == "disconnect": raise EOFError("transport disconnected")
            state = {"confirmed": "RUNTIME_VERIFIED", "blocked": "BLOCKED", "failed": "RUNTIME_PROVISIONING_FAILED"}.get(mode)
            return SimpleNamespace(returncode=0 if mode == "confirmed" else 20,
                stdout="not-json" if mode == "unparseable" else json.dumps(dict(state=state, automatic_retry_forbidden=True)))

    monkeypatch.setattr(provisioner, "Session", FakeSession)
    assert provisioner.main(["--provision"]) == (0 if mode == "confirmed" else 2)
    assert len(calls) == 1 and calls[0][0] == "node004"
    assert calls[0][2] == 1500 > provisioner.PLAN["create_timeout_seconds"]
    command = calls[0][1]
    arguments = shlex.split(command)
    assert json.loads(arguments[-2]) == provisioner.PLAN
    assert arguments[-1] == provisioner.RUNTIME_IDENTITY_SOURCE
    outer = provisioner.direct.Session.wrap_node("node004", command)
    inner = shlex.split(outer)[-1]
    assert shlex.split(inner)[-1] == command
    result = json.loads(capsys.readouterr().out)
    assert result["automatic_retry_forbidden"] is True
    if mode in ("disconnect", "unparseable"):
        assert result["state"] == "UNKNOWN_PROVISIONING_OUTCOME"
