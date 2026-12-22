"""Mocked execution-route contracts; never create a real namespace or runtime."""

from __future__ import annotations

import errno
import hashlib
import io
import json
from types import SimpleNamespace

import pytest

from scripts.revision import stage2_pems_l1_selection_isolated_exec_20261001 as route


def reviewed_binding():
    files = []

    def add(role, virtual, sha="a" * 64):
        files.append(
            {
                "role": role,
                "virtual_path": virtual,
                "source_path": "/approved" + virtual,
                "byte_count": 10,
                "sha256": sha,
                "device": 1,
                "inode": len(files) + 1,
            }
        )

    for filename, sha in route.CODE_IDENTITIES.items():
        add("code", "/scope/code/scripts/revision/" + filename, sha)
    add("runtime", "/scope/runtime/bin/python")
    inputs = {name: "/scope/metadata/" + name + ".json" for name in route.INPUT_FILES}
    for path in inputs.values():
        add("metadata", path)
    inputs["prediction_directories"] = [
        f"/scope/metadata/predictions/run{index}" for index in range(17)
    ]
    for directory in inputs["prediction_directories"]:
        add("metadata", directory + "/inventory.json")
    inputs["paired_directory"] = "/scope/metadata/paired"
    add("metadata", inputs["paired_directory"] + "/inventory.json")
    for decoder in route.DECODERS:
        add("metadata", inputs["paired_directory"] + f"/{decoder}.resample_package.json")
    return {
        "schema": route.BINDING_SCHEMA,
        "reviewed_for_model_selection": True,
        "runtime_file_closure_reviewed": True,
        "run_uid": 1004,
        "run_gid": 1008,
        "files": files,
        "python_virtual_path": "/scope/runtime/bin/python",
        "python_home_virtual_path": "/scope/runtime",
        "inputs": inputs,
        "forbidden_host_paths": ["/host/sealed_future/future_target.npy"],
        "forbidden_virtual_paths": ["/scope/sealed_future/future_target.npy"],
    }


def test_default_cli_zero_action(monkeypatch, capsys):
    monkeypatch.setattr(route, "execute", lambda *args: pytest.fail("default must not launch"))
    assert route.main([]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert all(
        plan[key] is False
        for key in (
            "input_read",
            "write_performed",
            "namespace_created",
            "scientific_execution_started",
        )
    )


def test_guard_precedes_binding_read(monkeypatch):
    def blocked():
        raise route.SelectionIsolationError("root CPU context unavailable")

    monkeypatch.setattr(route, "assert_root_cpu_context", blocked)
    unread = SimpleNamespace(read_bytes=lambda: pytest.fail("binding read before guard"))
    with pytest.raises(route.SelectionIsolationError, match="CPU context"):
        route.execute(unread, "a" * 64, None, None)


@pytest.mark.parametrize(
    "field,value",
    [
        ("runtime_file_closure_reviewed", False),
        ("run_uid", 0),
        ("run_gid", 1004),
        ("forbidden_host_paths", []),
    ],
)
def test_missing_reviewed_runtime_or_identity_is_not_inferred(field, value):
    binding = reviewed_binding()
    binding[field] = value
    with pytest.raises(route.SelectionIsolationError):
        route.validate_binding(binding)


def test_forbidden_array_cannot_become_an_allowed_metadata_binding():
    binding = reviewed_binding()
    binding["files"][-1]["source_path"] = binding["forbidden_host_paths"][0]
    with pytest.raises(route.SelectionIsolationError, match="forbidden host"):
        route.validate_binding(binding)


def test_fixed_worker_command_has_no_cross_decoder_winner_or_future_route():
    binding = route.validate_binding(reviewed_binding())
    command = route.selection_command(binding)
    assert command[:6] == [
        binding["python_virtual_path"],
        "-B",
        "-s",
        "-u",
        "-m",
        route.WORKER_MODULE,
    ]
    assert command.count("--prediction-directory") == 17
    assert command[-3:] == ["--output-directory", route.OUTPUT, "--run"]
    assert not any("future" in item or "winner" in item for item in command)


def test_immutable_science_source_identity_is_retained():
    binding = reviewed_binding()
    source = next(
        item
        for item in binding["files"]
        if item["virtual_path"].endswith("stage2_retention_service_validation.py")
    )
    source["sha256"] = "2db0a86ef16ff97c7a68db98ed81b3c7db6b2ecd0bf95ecd42dc52f556359730"
    with pytest.raises(route.SelectionIsolationError, match="approved source"):
        route.validate_binding(binding)


def test_child_drops_closes_denies_and_executes_in_same_namespace(monkeypatch):
    events = []
    writes = {}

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
            events.append(("mkdir", self.path))

        def read_text(self):
            assert self.path == "/proc/sys/kernel/cap_last_cap"
            return "40"

        def open(self, mode):
            path = self.path

            class Capture(io.BytesIO):
                def close(self):
                    writes[path] = self.getvalue()
                    super().close()

            assert mode == "xb"
            return Capture()

    monkeypatch.setattr(route, "Path", MockPath)
    namespaces = iter(("mnt:[parent]", "mnt:[child]"))
    monkeypatch.setattr(route.os, "readlink", lambda path: next(namespaces))
    monkeypatch.setattr(route.os, "walk", lambda path: [(str(path), [], [])])
    monkeypatch.setattr(route.os, "listdir", lambda path: ["0", "1", "2", "19"])
    monkeypatch.setattr(
        route.os, "chroot", lambda path: events.append(("chroot", str(path))), raising=False
    )
    monkeypatch.setattr(route.os, "chdir", lambda path: events.append(("chdir", path)))
    monkeypatch.setattr(
        route.os, "chown", lambda *args: events.append(("chown", *args)), raising=False
    )
    monkeypatch.setattr(route.os, "chmod", lambda *args: None)
    monkeypatch.setattr(route.os, "close", lambda fd: events.append(("close", fd)))
    monkeypatch.setattr(
        route.os, "closerange", lambda first, last: events.append(("close_inherited", first, last))
    )
    monkeypatch.setattr(
        route.os, "setgroups", lambda groups: events.append(("groups", groups)), raising=False
    )
    monkeypatch.setattr(route.os, "setgid", lambda gid: events.append(("gid", gid)), raising=False)
    monkeypatch.setattr(route.os, "setuid", lambda uid: events.append(("uid", uid)), raising=False)
    for name, value in (
        ("getuid", 1004),
        ("geteuid", 1004),
        ("getgid", 1008),
        ("getegid", 1008),
        ("getgroups", []),
    ):
        monkeypatch.setattr(route.os, name, lambda value=value: value, raising=False)
    monkeypatch.setattr(route.os, "open", lambda path, flags, mode: 11)
    monkeypatch.setattr(route.os, "dup2", lambda *args: None)
    monkeypatch.setattr(route.os, "statvfs", lambda path: SimpleNamespace(f_flag=1), raising=False)
    binding = reviewed_binding()
    by_path = {item["virtual_path"]: item for item in binding["files"]}

    def denied(path):
        events.append(("denied", path))
        return errno.ENOENT

    class ExecReachedError(Exception):
        pass

    def execve(executable, command, environment):
        events.append(("execve", executable))
        assert command == route.selection_command(binding)
        assert environment["PYTHONHOME"] == binding["python_home_virtual_path"]
        assert environment["PYTHONPATH"] == "/scope/code"
        raise ExecReachedError

    monkeypatch.setattr(route.os, "execve", execve)
    p = SimpleNamespace(
        _libc=lambda: SimpleNamespace(
            unshare=lambda flags: events.append(("unshare", flags.value)) or 0
        ),
        _mount=lambda *args: events.append(("mount", *args)),
        FileIdentity=lambda **args: args,
        _open_reviewed_file=lambda *args: 19,
        _prepare_irreversible_privilege_drop=lambda cap: events.append(
            ("no_new_privs_bounding_drop", cap)
        ),
        _clear_and_verify_capabilities=lambda cap: events.append(("capabilities_cleared", cap)),
        _hash_visible_file=lambda path: (by_path[path]["byte_count"], by_path[path]["sha256"]),
        _assert_denied=denied,
        MS_REC=16384,
        MS_PRIVATE=1 << 18,
        MS_BIND=4096,
        MS_REMOUNT=32,
        MS_RDONLY=1,
        MS_NOSUID=2,
        MS_NODEV=4,
        MS_NOEXEC=8,
    )
    with pytest.raises(ExecReachedError):
        route.namespace_child(binding, MockPath("/private/new"), p)
    tags = [event[0] for event in events]
    assert tags.index("unshare") < tags.index("chroot") < tags.index("close_inherited")
    assert tags.index("close_inherited") < tags.index("uid") < tags.index("capabilities_cleared")
    assert tags.index("capabilities_cleared") < tags.index("denied") < tags.index("execve")
    assert ("close_inherited", 0, 20) in events
    assert ("uid", 1004) in events and ("gid", 1008) in events
    assert set(path for tag, path, *rest in events if tag == "denied") >= set(
        binding["forbidden_host_paths"]
    )
    receipt = json.loads(writes["/scope/output/isolation_receipt.json"])
    assert (
        receipt["mount_namespace"] == "mnt:[child]"
        and receipt["same_namespace_direct_execve"] is True
    )
    assert receipt["future_observations_read"] is False


def test_failed_same_namespace_check_never_reaches_exec(monkeypatch):
    monkeypatch.setattr(route.os, "readlink", lambda path: "mnt:[unchanged]")
    monkeypatch.setattr(route, "Path", lambda path: SimpleNamespace(read_text=lambda: "40"))
    p = SimpleNamespace(_libc=lambda: SimpleNamespace(unshare=lambda flags: 0))
    with pytest.raises(route.SelectionIsolationError, match="namespace did not change"):
        route.namespace_child(reviewed_binding(), None, p)


def test_run_without_reviewed_binding_is_rejected():
    with pytest.raises(SystemExit) as caught:
        route.main(["--run"])
    assert caught.value.code == 2


def test_complete_five_records_and_receipt_publish_inventory_last(monkeypatch):
    files, writes = {}, []
    records = []
    base = "/private/new" + route.OUTPUT
    for decoder in sorted(route.DECODERS):
        name = f"{decoder}.minimum_deployment.json"
        raw = route.canonical({"decoder_id": decoder, "selection": {"status": "not_identified"}})
        files[base + "/" + name] = raw
        records.append(
            {
                "decoder_id": decoder,
                "path": name,
                "file_sha256": hashlib.sha256(raw).hexdigest(),
                "selection_status": "not_identified",
            }
        )
    files[base + "/inventory.json"] = route.canonical(
        {
            "schema": "stage2_pems_l1_minimum_deployment_inventory_v1",
            "status": "complete",
            "completed_record_count": 5,
            "inventory_published_last": True,
            "records": records,
        }
    )
    files["/private/new/scope/output/isolation_receipt.json"] = route.canonical(
        {"same_namespace_direct_execve": True}
    )

    class MockPath:
        def __init__(self, path):
            self.path = path

        def __truediv__(self, value):
            return MockPath(self.path + "/" + value)

        def read_bytes(self):
            return files[self.path]

        def mkdir(self, **kwargs):
            assert kwargs == {"parents": False, "exist_ok": False}
            writes.append("mkdir")

        def open(self, mode):
            assert mode == "xb"
            writes.append(self.path.rsplit("/", 1)[1])

            class Output(io.BytesIO):
                def fileno(self):
                    return 10

            return Output()

    monkeypatch.setattr(route.os, "fsync", lambda descriptor: None)
    route.publish_results(MockPath("/private/new"), MockPath("/published"))
    assert writes[0] == "mkdir" and writes[-1] == "inventory.json"
    assert writes[-2] == "isolation_receipt.json"
    assert len(writes) == 8  # mkdir, five independent records, receipt, inventory.
