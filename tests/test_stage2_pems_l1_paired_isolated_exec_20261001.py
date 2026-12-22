"""Mocked paired-route contracts; no real files, namespace or producer calls."""

from __future__ import annotations

import errno
import hashlib
import io
import json
from types import SimpleNamespace

import pytest

from scripts.revision import stage2_pems_l1_paired_isolated_exec_20261001 as route


def reviewed_binding():
    files = []

    def add(role, virtual, sha="a" * 64, source=None):
        files.append({"role": role, "virtual_path": virtual,
                      "source_path": source or "/approved" + virtual,
                      "byte_count": 10, "sha256": sha, "device": 1,
                      "inode": len(files) + 1})

    for name, sha in route.CODE_IDENTITIES.items():
        add("code", "/scope/code/scripts/revision/" + name, sha)
    add("runtime", "/scope/runtime/bin/python", source=route.PY310_ROOT + "/bin/python")
    inputs = {name: "/scope/inputs/" + name + ".json" for name in route.INPUT_FILES}
    for value in inputs.values():
        add("metadata", value)
    inputs["prediction_directories"] = [f"/scope/inputs/predictions/run{i}" for i in range(17)]
    for directory in inputs["prediction_directories"]:
        add("metadata", directory + "/inventory.json")
        add("metadata", directory + "/prediction.json")
        add("validation_payload", directory + "/prediction.npz")
    return {"schema": route.BINDING_SCHEMA, "reviewed_for_paired_production": True,
            "runtime_file_closure_reviewed": True, "input_file_closure_reviewed": True,
            "runtime_source_root": route.PY310_ROOT, "runtime_python_version": "3.10",
            "run_uid": 1004, "run_gid": 1008, "files": files,
            "python_virtual_path": "/scope/runtime/bin/python",
            "python_home_virtual_path": "/scope/runtime", "inputs": inputs,
            "forbidden_host_paths": ["/host/sealed_future/future_target.npy"],
            "forbidden_virtual_paths": ["/scope/sealed_future/future_target.npy"]}


def test_default_plan_has_zero_action(monkeypatch, capsys):
    monkeypatch.setattr(route, "execute", lambda *args: pytest.fail("default must not run"))
    assert route.main([]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["status"] == "PREPARATION" and plan["runtime"] == "existing_scomp_py310"
    assert all(plan[key] is False for key in (
        "input_read", "write_performed", "namespace_created", "scientific_execution_started"))


def test_guard_precedes_even_binding_read(monkeypatch):
    def blocked():
        raise route.PairedIsolationError("CPU root context absent")

    monkeypatch.setattr(route.namespace_tools, "assert_root_cpu_context", blocked)
    unread = SimpleNamespace(read_bytes=lambda: pytest.fail("guard must precede reads"))
    with pytest.raises(route.PairedIsolationError, match="CPU root"):
        route.execute(unread, "a" * 64, None, None)


@pytest.mark.parametrize("field,value", [
    ("input_file_closure_reviewed", False), ("runtime_file_closure_reviewed", False),
    ("runtime_python_version", "3.13"), ("run_uid", 0), ("run_gid", 1004)])
def test_missing_review_or_wrong_runtime_identity_is_not_inferred(field, value):
    binding = reviewed_binding()
    binding[field] = value
    with pytest.raises(route.PairedIsolationError):
        route.validate_binding(binding)


def test_original_five_module_closure_excludes_selector_and_restored_service():
    binding = route.validate_binding(reviewed_binding())
    assert len(route.CODE_IDENTITIES) == 5
    assert not any("selector" in name or "minimum_deployment" in name
                   for name in route.CODE_IDENTITIES)
    service = next(item for item in binding["files"]
                   if item["virtual_path"].endswith("stage2_retention_service_validation.py"))
    service["sha256"] = "6941c6dfd0a3a200fe63d8c3736c9cae942394c10faf2b37be32b71325954c68"
    with pytest.raises(route.PairedIsolationError, match="closure identity differs"):
        route.validate_binding(binding)


def test_validation_payload_is_required_and_future_is_not_allowed():
    binding = reviewed_binding()
    binding["files"] = [item for item in binding["files"] if item["role"] != "validation_payload"]
    with pytest.raises(route.PairedIsolationError, match="payload closure is absent"):
        route.validate_binding(binding)
    binding = reviewed_binding()
    binding["files"][-1]["source_path"] = binding["forbidden_host_paths"][0]
    with pytest.raises(route.PairedIsolationError, match="forbidden host"):
        route.validate_binding(binding)


def test_fixed_paired_worker_cli_seventeen_dirs_and_real_memory_limit():
    binding = route.validate_binding(reviewed_binding())
    command = route.producer_command(binding)
    assert command[:6] == [binding["python_virtual_path"], "-B", "-s", "-u", "-m", route.WORKER_MODULE]
    assert command.count("--prediction-directory") == 17
    assert command[-5:] == ["--output-directory", route.OUTPUT,
                            "--process-memory-limit-bytes", "171798691840", "--run"]
    assert not any("selector" in value or "future" in value for value in command)


def test_namespace_mount_drop_actual_denials_then_direct_producer_exec(monkeypatch):
    events, written = [], {}

    class MockPath:
        def __init__(self, path):
            self.path = str(path)

        def __truediv__(self, value):
            return MockPath(self.path.rstrip("/") + "/" + str(value))

        @property
        def parent(self):
            return MockPath(self.path.rsplit("/", 1)[0])

        def __str__(self):
            return self.path

        def __eq__(self, other):
            return self.path == getattr(other, "path", None)

        def mkdir(self, **kwargs):
            pass

        def read_text(self):
            assert self.path == "/proc/sys/kernel/cap_last_cap"
            return "40"

        def open(self, mode):
            assert mode == "xb"
            path = self.path

            class Capture(io.BytesIO):
                def close(self):
                    written[path] = self.getvalue()
                    super().close()

            return Capture()

    monkeypatch.setattr(route, "Path", MockPath)
    namespaces = iter(("mnt:[parent]", "mnt:[child]"))
    monkeypatch.setattr(route.os, "readlink", lambda path: next(namespaces))
    monkeypatch.setattr(route.os, "walk", lambda path: [(str(path), [], [])])
    monkeypatch.setattr(route.os, "listdir", lambda path: ["0", "1", "2", "19"])
    for name in ("chroot", "chdir", "chown", "chmod", "close", "setgroups", "setgid", "setuid"):
        monkeypatch.setattr(route.os, name, lambda *args, name=name: events.append((name, *args)), raising=False)
    monkeypatch.setattr(route.os, "closerange", lambda *args: events.append(("close_inherited", *args)))
    for name, value in (("getuid", 1004), ("geteuid", 1004), ("getgid", 1008),
                        ("getegid", 1008), ("getgroups", [])):
        monkeypatch.setattr(route.os, name, lambda value=value: value, raising=False)
    monkeypatch.setattr(route.os, "open", lambda *args: 11)
    monkeypatch.setattr(route.os, "dup2", lambda *args: None)
    monkeypatch.setattr(route.os, "statvfs", lambda path: SimpleNamespace(f_flag=1), raising=False)
    binding = reviewed_binding()
    by_path = {item["virtual_path"]: item for item in binding["files"]}

    def deny(path):
        events.append(("deny", path))
        return errno.ENOENT

    class ExecReachedError(Exception):
        pass

    def execve(executable, command, environment):
        events.append(("execve", executable))
        assert command == route.producer_command(binding)
        assert environment["PYTHONHOME"] == binding["python_home_virtual_path"]
        raise ExecReachedError

    monkeypatch.setattr(route.os, "execve", execve)
    primitives = SimpleNamespace(
        _libc=lambda: SimpleNamespace(unshare=lambda flag: events.append(("unshare", flag.value)) or 0),
        _mount=lambda *args: events.append(("mount", *args)), FileIdentity=lambda **args: args,
        _open_reviewed_file=lambda *args: 19,
        _prepare_irreversible_privilege_drop=lambda cap: events.append(("no_new_privs", cap)),
        _clear_and_verify_capabilities=lambda cap: events.append(("clear_capabilities", cap)),
        _hash_visible_file=lambda path: (by_path[path]["byte_count"], by_path[path]["sha256"]),
        _assert_denied=deny, MS_REC=16384, MS_PRIVATE=1 << 18, MS_BIND=4096,
        MS_REMOUNT=32, MS_RDONLY=1, MS_NOSUID=2, MS_NODEV=4, MS_NOEXEC=8)
    with pytest.raises(ExecReachedError):
        route.namespace_child(binding, MockPath("/private/new"), primitives)
    tags = [event[0] for event in events]
    assert tags.index("unshare") < tags.index("chroot") < tags.index("close_inherited")
    assert tags.index("close_inherited") < tags.index("no_new_privs") < tags.index("setuid")
    assert tags.index("setuid") < tags.index("clear_capabilities") < tags.index("deny") < tags.index("execve")
    assert ("close_inherited", 0, 20) in events
    for record in binding["files"]:
        if record["role"] == "validation_payload":
            assert ("mount", None, "/private/new" + record["virtual_path"], 4096 | 32 | 1 | 2 | 4 | 8) in events
    receipt = json.loads(written["/scope/output/isolation_receipt.json"])
    assert receipt["phase"] == "paired_production" and receipt["same_namespace_direct_execve"] is True
    assert receipt["future_observations_read"] is False


def test_child_failure_has_no_scientific_publication(monkeypatch):
    binding = reviewed_binding()
    raw = route.namespace_tools.canonical(binding)
    monkeypatch.setattr(route.namespace_tools, "assert_root_cpu_context", lambda: None)
    monkeypatch.setattr(route.namespace_tools, "primitives", lambda: object())

    def failed(*args):
        raise route.PairedIsolationError("child did not complete")

    monkeypatch.setattr(route, "launch_child", failed)
    monkeypatch.setattr(route, "publish_results", lambda *args: pytest.fail("failed child must not publish"))
    path = SimpleNamespace(exists=lambda: False, mkdir=lambda **args: None)
    with pytest.raises(route.PairedIsolationError, match="did not complete"):
        route.execute(SimpleNamespace(read_bytes=lambda: raw), hashlib.sha256(raw).hexdigest(), path, path)


def test_complete_packages_stream_exclusively_and_inventory_last(monkeypatch):
    files, writes = {}, []
    records = []
    base = "/private/new" + route.OUTPUT
    for decoder in sorted(route.DECODERS):
        name = decoder + ".resample_package.json"
        raw = route.namespace_tools.canonical({"decoder_id": decoder, "bundle": {}})
        files[base + "/" + name] = raw
        records.append({"decoder_id": decoder, "path": name,
                        "file_sha256": hashlib.sha256(raw).hexdigest()})
    files[base + "/inventory.json"] = route.namespace_tools.canonical({
        "schema": "stage2_pems_l1_validation_resample_inventory_v1", "status": "complete",
        "partition": "validation", "expected_package_count": 5, "completed_package_count": 5,
        "inventory_published_last": True, "failed_decoder_ids": [], "missing_decoder_ids": [],
        "packages": records})
    files["/private/new/scope/output/isolation_receipt.json"] = b"{}"

    class MockPath:
        def __init__(self, path):
            self.path = path

        def __truediv__(self, value):
            return MockPath(self.path + "/" + value)

        def read_bytes(self):
            assert not self.path.endswith(".resample_package.json")
            return files[self.path]

        def mkdir(self, **kwargs):
            assert kwargs == {"parents": False, "exist_ok": False}
            writes.append("mkdir")

        def open(self, mode):
            if mode == "rb":
                return io.BytesIO(files[self.path])
            assert mode == "xb"
            writes.append(self.path.rsplit("/", 1)[1])

            class Output(io.BytesIO):
                def fileno(self):
                    return 10

            return Output()

    monkeypatch.setattr(route.os, "fsync", lambda descriptor: None)
    route.publish_results(MockPath("/private/new"), MockPath("/published"))
    assert writes[0] == "mkdir" and writes[-2:] == ["isolation_receipt.json", "inventory.json"]
    assert len(writes) == 8


def test_run_without_binding_stays_unavailable():
    with pytest.raises(SystemExit) as caught:
        route.main(["--run"])
    assert caught.value.code == 2
