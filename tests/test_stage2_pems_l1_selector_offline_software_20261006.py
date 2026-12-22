"""Mocked software preparation; never invoke a remote entry or resolve packages."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.revision import prepare_stage2_pems_l1_selector_offline_software_20261006_via_gpu2 as entry


@pytest.fixture
def observations():
    plan = json.loads((Path(__file__).resolve().parents[1] / entry.PLAN_REL).read_text(encoding="utf-8"))
    gpu = dict(host="erzhu419-Super-Server",user="erzhu419",uid=1000,gid=1000,home="/home/erzhu419",account_home="/home/erzhu419",
               system="Linux",machine="x86_64",linux_release="mock-gpu-kernel",libc="glibc 2.31",occupied=[])
    hpc = dict(gpu,host="node004",user="zhengliang01",uid=1004,gid=1008,home="/home/zhengliang01",account_home="/home/zhengliang01",
               linux_release="3.10.0-1160.mock",libc="glibc 2.17")
    return plan,gpu,hpc


def test_pinned_transport_and_fixed_native_resolution_command(observations):
    plan,gpu,hpc = observations
    target,bundle = entry.target_and_commands(plan,gpu,hpc)
    assert entry.Session is entry.pinned_transport.Session
    assert target["linux_release"] == hpc["linux_release"]
    assert bundle["resolve_argv"][-3:] == list(entry.contract.SPECS)
    assert "--dry-run" in bundle["resolve_argv"] and "--json" in bundle["resolve_argv"]
    assert "--download-only" not in bundle["resolve_argv"]


@pytest.mark.parametrize("side,field,value", [("gpu","host","wrong-host"),("gpu","home","/root"),("gpu","uid",0),
    ("hpc","host","node007"),("hpc","uid",0),("hpc","machine","aarch64"),("hpc","libc","glibc 2.28")])
def test_actual_host_identity_and_target_facts_are_required(observations,side,field,value):
    plan,gpu,hpc = observations
    (gpu if side == "gpu" else hpc)[field] = value
    with pytest.raises(ValueError): entry.target_and_commands(plan,gpu,hpc)


@pytest.mark.parametrize("side", ["gpu","hpc"])
def test_existing_or_ambiguous_attempt_stops_before_mutation(observations,side):
    plan,gpu,hpc = observations
    (gpu if side == "gpu" else hpc)["occupied"] = ["/mock/prior-intent-root"]
    with pytest.raises(FileExistsError): entry.target_and_commands(plan,gpu,hpc)


def test_native_info_binds_virtual_target_and_private_cache(observations):
    plan,gpu,hpc = observations
    target,bundle = entry.target_and_commands(plan,gpu,hpc)
    info = {"micromamba version":"2.9.0","platform":"linux-64","package cache":[bundle["gpu2_tool_root"]+"/root/pkgs"],
            "virtual packages":["__glibc=2.17=0","__linux="+hpc["linux_release"]+"=0","__archspec=1=x86_64","__unix=0=0"]}
    entry.validate_native_target(info,target,bundle["gpu2_tool_root"])
    for mode in ("glibc","linux","arch","cuda","cache"):
        altered = deepcopy(info)
        if mode == "cache": altered["package cache"] = ["/old-env/pkgs"]
        elif mode == "cuda": altered["virtual packages"].append("__cuda=12=0")
        else:
            index = {"glibc":0,"linux":1,"arch":2}[mode]
            altered["virtual packages"][index] = {"glibc":"__glibc=2.31=0","linux":"__linux=9.0=0","arch":"__archspec=1=x86_64_v3"}[mode]
        with pytest.raises(ValueError): entry.validate_native_target(altered,target,bundle["gpu2_tool_root"])


def test_software_subprocess_environment_removes_credentials_and_pollution(observations):
    plan,gpu,hpc = observations
    target,bundle = entry.target_and_commands(plan,gpu,hpc)
    inherited = dict(GPU2_PASSWORD="fake-secret",HPC_PASSWORD="fake-secret",PYTHONPATH="/old-runtime",LD_LIBRARY_PATH="/old-libs")
    env = entry.contract._environment(inherited,bundle["gpu2_tool_root"],None,target)
    assert not set(inherited) & set(env)
    assert env["CONDA_OVERRIDE_GLIBC"] == "2.17"
    assert env["CONDA_OVERRIDE_LINUX"] == hpc["linux_release"]
    assert env["CONDA_OVERRIDE_CUDA"] == ""


def fake_main_transport(monkeypatch,observations,mode):
    _plan,gpu,hpc = observations
    calls = []
    class FakeSession:
        def __enter__(self): return self
        def __exit__(self,*_args): pass
        def node(self,node,command,*,timeout):
            calls.append(("node",node,timeout))
            return entry.pinned_transport.Result(json.dumps(hpc),"",0)
    def gateway_request(_session,command,timeout):
        calls.append(("gateway",command,timeout))
        if len([call for call in calls if call[0]=="gateway"]) == 1:
            return entry.pinned_transport.Result(json.dumps(gpu),"",0)
        if mode == "disconnect": raise EOFError("mock interrupted transport")
        state = "TARGET_BOUND_NATIVE_CLOSURE_PREPARED" if mode == "success" else "GPU2_PREPARATION_FAILED"
        return entry.pinned_transport.Result(json.dumps(dict(state=state,automatic_retry_forbidden=True,
            dependency_archives_downloaded=False,software_transferred=False,hpc_runtime_installed=False,
            scientific_computation_performed=False,runtime_verified=False)),"",0 if mode=="success" else 20)
    monkeypatch.setattr(entry,"Session",FakeSession)
    monkeypatch.setattr(entry,"gateway_request",gateway_request)
    return calls


def test_default_observes_only_without_bootstrap_resolution_or_writes(monkeypatch,capsys,observations):
    calls = fake_main_transport(monkeypatch,observations,"success")
    assert entry.main([]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["state"] == "READ_ONLY_OBSERVATION_OK"
    assert report["write_performed"] is report["package_resolution_performed"] is False
    assert [call[0] for call in calls] == ["gateway","node"]
    assert "urllib" not in calls[0][1]


@pytest.mark.parametrize("mode", ["success","failed","disconnect"])
def test_prepare_is_one_gpu2_attempt_preserves_failure_and_no_retry(monkeypatch,capsys,observations,mode):
    calls = fake_main_transport(monkeypatch,observations,mode)
    assert entry.main(["--prepare"]) == (0 if mode=="success" else 2)
    report = json.loads(capsys.readouterr().out)
    assert [call[0] for call in calls] == ["gateway","node","gateway"]
    assert calls[-1][2] == 1500
    assert report["automatic_retry_forbidden"] is True
    assert report["scientific_computation_performed"] is False
    if mode == "disconnect": assert report["state"] == "UNKNOWN_PREPARATION_OUTCOME"
    else:
        assert report["dependency_archives_downloaded"] is report["software_transferred"] is False
        assert report["hpc_runtime_installed"] is report["runtime_verified"] is False


def test_remote_source_exclusive_intent_receipt_and_no_later_stage_commands():
    compile(entry.REMOTE_PREPARE,"<software-prepare-only>","exec")
    assert "tool.mkdir(parents=True,exist_ok=False)" in entry.REMOTE_PREPARE
    assert "prepare_intent.json" in entry.REMOTE_PREPARE and "prepare_receipt.json" in entry.REMOTE_PREPARE
    assert "native_link_records" in entry.REMOTE_PREPARE
    assert "subprocess.run(bundle['download_argv']" not in entry.REMOTE_PREPARE
    assert "sbatch" not in entry.REMOTE_PREPARE and "unshare" not in entry.REMOTE_PREPARE
    assert "unlink" not in entry.REMOTE_PREPARE and "rmtree" not in entry.REMOTE_PREPARE
