"""New release-control contracts with mocked syscalls and small fake metadata."""

import copy
import hashlib
import io
import json
from dataclasses import dataclass
from pathlib import PurePosixPath
from types import SimpleNamespace

import pytest

from scripts.revision import stage2_pems_l1_retained_release_isolated_exec_20261008 as control


def binding():
    value = {name: True for name in control.REQUIRED_REVIEWS}
    value.update(runtime_source_root=control.RUNTIME_SOURCE_ROOT, runtime_python_version="3.10.19",
                 runtime_numpy_version="2.2.6", run_uid=1004, run_gid=1008,
                 forbidden_host_paths=["/raw", "/audit", "/models"],
                 forbidden_virtual_paths=["/scope/raw", "/scope/audit", "/scope/decoder"],
                 python_virtual_path="/scope/runtime/py310/bin/python", python_home_virtual_path="/scope/runtime/py310")

    def record(role, source, virtual):
        return dict(role=role, source_path=source, virtual_path=virtual, byte_count=10, sha256="a" * 64, device=1, inode=2)

    files = [record("code", f"/prepared/{name}", f"/scope/code/scripts/revision/{name}") for name in sorted(control.CODE_FILES)]
    files += [record(role, "/frozen/" + PurePosixPath(path).name, path) for path, role in control.INPUTS.items()]
    files += [record("runtime", control.RUNTIME_SOURCE_ROOT + "/bin/python", value["python_virtual_path"]),
              record("runtime", "/usr/lib64/libc.so.6", "/usr/lib64/libc.so.6"),
              record("runtime", control.RUNTIME_SOURCE_ROOT + "/lib/python3.10/site-packages/site.pth",
                     "/scope/runtime/py310/lib/python3.10/site-packages/site.pth")]
    value["files"] = files
    return value


@pytest.fixture
def fake(monkeypatch):
    state = SimpleNamespace(events=[], bodies={}, sizes={}, directories=set(), descriptors=30,
                            uid=0, gid=0, groups=[0], readable_forbidden=None, readonly=True, unshare_result=0)
    monkeypatch.setattr(control, "os", SimpleNamespace(**vars(control.os)))

    class Stream(io.BytesIO):
        def __init__(self, name):
            super().__init__()
            self.name = name

        def close(self):
            if not self.closed:
                state.bodies[self.name] = self.getvalue()
                state.events.append(("stream_close", self.name))
            super().close()

    class Path:
        def __init__(self, value):
            self.value = str(value)

        def __str__(self):
            return self.value

        def __eq__(self, other):
            return isinstance(other, Path) and self.value == other.value

        def __truediv__(self, name):
            return Path(str(PurePosixPath(self.value) / name))

        @property
        def parent(self):
            return Path(str(PurePosixPath(self.value).parent))

        def read_text(self):
            assert self.value == "/proc/sys/kernel/cap_last_cap"
            state.events.append(("cap_range",))
            return "40"

        def read_bytes(self):
            state.events.append(("read", self.value))
            return state.bodies[self.value]

        def exists(self):
            state.events.append(("exists", self.value))
            return self.value in state.directories or self.value in state.bodies

        def mkdir(self, *, parents=False, exist_ok=False, mode=0o777):
            state.events.append(("mkdir", self.value, parents, exist_ok, mode))
            if not exist_ok and self.value in state.directories:
                raise FileExistsError(self.value)
            state.directories.add(self.value)

        def open(self, mode):
            assert mode == "xb"
            state.events.append(("file_open", self.value, mode))
            if self.value in state.bodies:
                raise FileExistsError(self.value)
            return Stream(self.value)

        def stat(self):
            state.events.append(("stat", self.value))
            if self.value not in state.sizes:
                raise FileNotFoundError(self.value)
            return SimpleNamespace(st_size=state.sizes[self.value])

    @dataclass
    class FileIdentity:
        path: str
        byte_count: int
        sha256: str
        device: int
        inode: int

    def open_reviewed(identity, label):
        state.events.append(("reviewed_open", identity.path, label))
        state.descriptors += 1
        return state.descriptors

    def mount(source, target, flags):
        state.events.append(("mount", source, target, flags))

    def unshare(flags):
        state.events.append(("unshare", flags.value))
        return state.unshare_result

    def drop(cap_last):
        state.events.append(("prepare_drop", cap_last))

    def clear(cap_last):
        state.events.append(("clear_caps", cap_last))
        return dict(effective=0, permitted=0, inheritable=0, ambient=0, bounding=0, no_new_privs=1)

    def deny(path):
        state.events.append(("deny", path))
        if path == state.readable_forbidden:
            raise control.RetainedReleaseIsolationError("forbidden path remains readable")
        return 2

    p = SimpleNamespace(FileIdentity=FileIdentity, _open_reviewed_file=open_reviewed, _mount=mount,
                        _libc=lambda: SimpleNamespace(unshare=unshare), _prepare_irreversible_privilege_drop=drop,
                        _clear_and_verify_capabilities=clear, _assert_denied=deny,
                        MS_REC=16384, MS_PRIVATE=1 << 18, MS_BIND=4096, MS_REMOUNT=32,
                        MS_RDONLY=1, MS_NOSUID=2, MS_NODEV=4, MS_NOEXEC=8)
    reads = iter(("parent-mount", "child-mount"))
    monkeypatch.setattr(control, "Path", Path)
    monkeypatch.setattr(control.os, "readlink", lambda path: next(reads))
    monkeypatch.setattr(control.os, "close", lambda fd: state.events.append(("close_fd", fd)))
    monkeypatch.setattr(control.os, "chown", lambda path, uid, gid: state.events.append(("chown", str(path), uid, gid)), raising=False)
    monkeypatch.setattr(control.os, "chmod", lambda path, mode: state.events.append(("chmod", str(path), mode)))
    monkeypatch.setattr(control.os, "walk", lambda path: iter(((str(path), [], []), (str(path / "scope/output"), [], []))))
    monkeypatch.setattr(control.os, "listdir", lambda path: ["0", "1", "2", "5"])
    monkeypatch.setattr(control.os, "chroot", lambda path: state.events.append(("chroot", str(path))), raising=False)
    monkeypatch.setattr(control.os, "chdir", lambda path: state.events.append(("chdir", path)))
    monkeypatch.setattr(control.os, "closerange", lambda first, last: state.events.append(("close_all", first, last)))

    def groups(values):
        state.groups = values
        state.events.append(("setgroups", values))

    def gid(value):
        state.gid = value
        state.events.append(("setgid", value))

    def uid(value):
        state.uid = value
        state.events.append(("setuid", value))

    monkeypatch.setattr(control.os, "setgroups", groups, raising=False)
    monkeypatch.setattr(control.os, "setgid", gid, raising=False)
    monkeypatch.setattr(control.os, "setuid", uid, raising=False)
    monkeypatch.setattr(control.os, "getuid", lambda: state.uid, raising=False)
    monkeypatch.setattr(control.os, "geteuid", lambda: state.uid, raising=False)
    monkeypatch.setattr(control.os, "getgid", lambda: state.gid, raising=False)
    monkeypatch.setattr(control.os, "getegid", lambda: state.gid, raising=False)
    monkeypatch.setattr(control.os, "getgroups", lambda: state.groups, raising=False)

    def open_fd(path, flags, mode=None):
        state.events.append(("open_fd", path, flags, mode))
        state.descriptors += 1
        return state.descriptors

    monkeypatch.setattr(control.os, "open", open_fd)
    monkeypatch.setattr(control.os, "dup2", lambda source, target: state.events.append(("dup2", source, target)))
    monkeypatch.setattr(control.os, "statvfs", lambda path: SimpleNamespace(f_flag=1 if state.readonly else 0), raising=False)
    monkeypatch.setenv("SLURM_JOB_ID", "synthetic-allocation")
    monkeypatch.setenv("SLURMD_NODENAME", "node004")

    class ExecReached(RuntimeError):
        pass

    def execve(path, command, environment):
        state.events.append(("exec", path, command, environment))
        raise ExecReached("fixed exec reached")

    monkeypatch.setattr(control.os, "execve", execve)
    state.Path, state.p, state.ExecReached = Path, p, ExecReached
    return state


def test_final_interface_keeps_exact_closure_and_normal_runtime_pth():
    value = binding()
    assert control.validate_binding(value) is value
    assert len([record for record in value["files"] if record["role"] == "code"]) == 6
    assert any(record["source_path"].endswith(".pth") for record in value["files"])


@pytest.mark.parametrize("name", control.REQUIRED_REVIEWS)
def test_missing_final_review_or_authority_holds(name):
    value = binding()
    value[name] = False
    with pytest.raises(control.RetainedReleaseIsolationError):
        control.validate_binding(value)


@pytest.mark.parametrize("fault", ["missing_code", "extra_future", "duplicate_virtual", "borrowed_python", "missing_version", "incomplete_identity", "wrong_uid", "forbidden_future"])
def test_wrong_supported_binding_closure_holds(fault):
    value = binding()
    if fault == "missing_code":
        value["files"].pop(0)
    elif fault == "extra_future":
        record = copy.deepcopy(next(item for item in value["files"] if item["role"] == "future_partition"))
        record["source_path"] = "/frozen/future_model_input_z.npy"
        record["virtual_path"] = "/scope/release/future/future_model_input_z.npy"
        value["files"].append(record)
    elif fault == "duplicate_virtual":
        value["files"].append(copy.deepcopy(value["files"][0]))
    elif fault == "borrowed_python":
        next(item for item in value["files"] if item["virtual_path"] == value["python_virtual_path"])["source_path"] = "/another-project/bin/python"
    elif fault == "missing_version":
        value["runtime_numpy_version"] = ""
    elif fault == "incomplete_identity":
        value["files"][0].pop("inode")
    elif fault == "wrong_uid":
        value["run_uid"] = 0
    else:
        value["forbidden_virtual_paths"].append("/scope/release/future")
    with pytest.raises(control.RetainedReleaseIsolationError):
        control.validate_binding(value)


def test_root_guard_before_binding_path_or_read(monkeypatch):
    def denied():
        raise RuntimeError("root route absent")

    monkeypatch.setattr(control.namespace_tools, "assert_root_cpu_context", denied)
    monkeypatch.setattr(control, "Path", lambda *_: pytest.fail("binding path before root guard"))
    with pytest.raises(RuntimeError, match="root route absent"):
        control.execute(object(), "a" * 64, object())


def test_external_binding_change_holds_before_primitive_or_install(fake, monkeypatch):
    fake.bodies["/binding.json"] = json.dumps(binding()).encode()
    monkeypatch.setattr(control.namespace_tools, "assert_root_cpu_context", lambda: fake.events.append(("root_guard",)))
    monkeypatch.setattr(control.namespace_tools, "primitives", lambda: pytest.fail("binding changed but primitive loaded"))
    with pytest.raises(control.RetainedReleaseIsolationError, match="externally reviewed"):
        control.execute("/binding.json", "b" * 64, "/private")
    assert fake.events == [("root_guard",), ("read", "/binding.json")]


def inventory(fake, root="/private"):
    directory = root + "/scope/output/retained"
    records = [{"path": name, "bytes": 8} for name in sorted(control.NPY_NAMES)]
    value = dict(status="RETAINED_INPUT_FILES_PUBLISHED_NOT_REVIEWED", inventory_published_last=True, files=records)
    fake.bodies[directory + "/inventory.json"] = json.dumps(value).encode()
    for record in records:
        fake.sizes[directory + "/" + record["path"]] = 8
    return directory, value


def test_execute_only_after_review_waits_then_stat_ready_closure(fake, monkeypatch):
    raw = json.dumps(binding()).encode()
    fake.bodies["/binding.json"] = raw
    monkeypatch.setattr(control.namespace_tools, "assert_root_cpu_context", lambda: fake.events.append(("root_guard",)))
    monkeypatch.setattr(control.namespace_tools, "primitives", lambda: fake.events.append(("primitive",)) or fake.p)

    def child(bound, root, p):
        assert p is fake.p
        fake.events.append(("child_exit0",))
        inventory(fake)

    monkeypatch.setattr(control, "launch_child", child)
    result = control.execute("/binding.json", hashlib.sha256(raw).hexdigest(), "/private")
    assert result == {"status": "RELEASED_NOT_REVIEWED", "retained_directory": "/private/scope/output/retained"}
    assert [event for event in fake.events if event[0] == "read"] == [
        ("read", "/binding.json"), ("read", "/private/scope/output/retained/inventory.json")]
    assert len([event for event in fake.events if event[0] == "stat"]) == 3
    assert fake.events[0] == ("root_guard",)


def test_same_child_mount_chroot_close_drop_checks_direct_fixed_exec(fake):
    value = binding()
    with pytest.raises(fake.ExecReached):
        control.namespace_child(value, fake.Path("/private"), fake.p)
    events = fake.events
    assert len([event for event in events if event[0] == "reviewed_open"]) == len(value["files"])
    assert events.index(("chroot", "/private")) < events.index(("close_all", 0, 6))
    assert events.index(("close_all", 0, 6)) < events.index(("prepare_drop", 40))
    assert events.index(("setgroups", [])) < events.index(("setgid", 1008)) < events.index(("setuid", 1004)) < events.index(("clear_caps", 40))
    last = events[-1]
    assert last[0] == "exec" and events[-2][0] == "deny"
    assert last[2] == [value["python_virtual_path"], "-B", "-s", "-u", "-m", control.WORKER_MODULE, "--run"]
    assert last[3]["OMP_NUM_THREADS"] == last[3]["OPENBLAS_NUM_THREADS"] == last[3]["MKL_NUM_THREADS"] == "1"
    assert last[3]["PYTHONHOME"] == value["python_home_virtual_path"]
    receipt = json.loads(fake.bodies["/scope/output/release_isolation_receipt.json"])
    assert receipt["uid"] == 1004 and receipt["gid"] == 1008 and receipt["phase"] == "release_only_child_ready"
    remounts = [event for event in events if event[0] == "mount" and event[1] is None and event[2] != "/"]
    assert len(remounts) == len(value["files"]) and all(event[3] & fake.p.MS_RDONLY for event in remounts)


@pytest.mark.parametrize("fault", ["unshare", "forbidden", "readonly"])
def test_failed_namespace_conditions_never_exec(fake, fault):
    if fault == "unshare":
        fake.unshare_result = -1
        expected = OSError
    elif fault == "forbidden":
        fake.readable_forbidden = "/scope/audit"
        expected = control.RetainedReleaseIsolationError
    else:
        fake.readonly = False
        expected = control.RetainedReleaseIsolationError
    with pytest.raises(expected):
        control.namespace_child(binding(), fake.Path("/private"), fake.p)
    assert not any(event[0] == "exec" for event in fake.events)


@pytest.mark.parametrize("code", [0, 1])
def test_parent_waits_one_child_and_holds_failure(monkeypatch, code):
    calls = []
    monkeypatch.setattr(control.os, "fork", lambda: calls.append("fork") or 321, raising=False)
    monkeypatch.setattr(control.os, "waitpid", lambda pid, flags: calls.append(("wait", pid, flags)) or (pid, code), raising=False)
    monkeypatch.setattr(control.os, "WIFEXITED", lambda status: True, raising=False)
    monkeypatch.setattr(control.os, "WEXITSTATUS", lambda status: status, raising=False)
    monkeypatch.setattr(control, "namespace_child", lambda *_: pytest.fail("parent loaded child data"))
    if code:
        with pytest.raises(control.RetainedReleaseIsolationError, match="preserve partial"):
            control.launch_child(binding(), object(), object())
    else:
        control.launch_child(binding(), object(), object())
    assert calls == ["fork", ("wait", 321, 0)]


@pytest.mark.parametrize("fault", ["absent", "status", "names", "bytes"])
def test_exit0_does_not_establish_retained_closure_ready(fake, fault):
    directory, value = inventory(fake)
    if fault == "absent":
        fake.bodies.pop(directory + "/inventory.json")
        expected = KeyError
    else:
        expected = control.RetainedReleaseIsolationError
        if fault == "status":
            value["status"] = "partial"
        elif fault == "names":
            value["files"][0]["path"] = "future_target_flow.npy"
        else:
            fake.sizes[directory + "/" + value["files"][0]["path"]] = 7
        fake.bodies[directory + "/inventory.json"] = json.dumps(value).encode()
    with pytest.raises(expected):
        control.retained_closure(fake.Path("/private"))
    assert not any(event[0] == "file_open" for event in fake.events)


def test_default_cli_no_io_and_run_missing_external_binding_holds(monkeypatch, capsys):
    monkeypatch.setattr(control, "execute", lambda *_: pytest.fail("default CLI executed"))
    assert control.main([]) == 0 and capsys.readouterr().out == ""
    with pytest.raises(SystemExit) as error:
        control.main(["--run", "--binding", "/binding.json", "--private-root", "/private"])
    assert error.value.code == 2
