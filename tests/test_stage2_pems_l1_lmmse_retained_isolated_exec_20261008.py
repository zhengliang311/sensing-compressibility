"""New isolated-entry interface tests; all files and namespace syscalls mocked."""

import copy
import hashlib
import io
import json
from pathlib import PurePosixPath
from types import SimpleNamespace

import pytest

from scripts.revision import stage2_pems_l1_lmmse_retained_isolated_exec_20261008 as control

ORIGINAL_LAUNCH_CHILD = control.launch_child


def record(role, source, virtual):
    return {"role": role, "source_path": source, "virtual_path": virtual,
            "byte_count": 10, "sha256": "a" * 64, "device": 1, "inode": 2}


@pytest.fixture
def binding():
    files = [record("code", "/prepared/" + name, "/scope/code/scripts/revision/" + name)
             for name in sorted(control.CODE_FILES)]
    files += [record(role, "/reviewed/" + virtual.removeprefix("/scope/decoder/"), virtual)
              for virtual, role in control.INPUTS.items()]
    files += [record("runtime", control.RUNTIME_SOURCE_ROOT + "/bin/python", "/scope/runtime/bin/python"),
              record("runtime", "/lib64/ld-linux-x86-64.so.2", "/lib64/ld-linux-x86-64.so.2"),
              record("runtime", control.RUNTIME_SOURCE_ROOT + "/lib/python3.10/site-packages/example.pth",
                     "/scope/runtime/lib/python3.10/site-packages/example.pth")]
    return {**{name: True for name in control.REQUIRED_REVIEWS}, "run_uid": 1004, "run_gid": 1008,
            "runtime_source_root": control.RUNTIME_SOURCE_ROOT, "runtime_python_version": "mock-exact-python",
            "runtime_numpy_version": "mock-exact-numpy", "allocation_cpu_threads": 3,
            "python_virtual_path": "/scope/runtime/bin/python", "python_home_virtual_path": "/scope/runtime/home",
            "forbidden_host_paths": ["/forbidden/raw"], "forbidden_virtual_paths": ["/scope/full_future"], "files": files}


class Stream(io.BytesIO):
    def __init__(self, fs, path):
        super().__init__()
        self.fs, self.path = fs, path

    def close(self):
        if not self.closed:
            self.fs.data[self.path] = self.getvalue()
        super().close()


class Path:
    def __init__(self, fs, path):
        self.fs, self.path = fs, str(path)

    def __str__(self): return self.path
    def __eq__(self, other): return self.path == str(other)
    def __truediv__(self, name): return Path(self.fs, self.path.rstrip("/") + "/" + name)
    @property
    def parent(self): return Path(self.fs, PurePosixPath(self.path).parent)
    def exists(self): return self.path in self.fs.dirs or self.path in self.fs.data
    def mkdir(self, **kwargs):
        self.fs.events.append(("mkdir", self.path, kwargs))
        if self.exists() and not kwargs.get("exist_ok", False): raise FileExistsError(self.path)
        self.fs.dirs.add(self.path)
    def read_text(self):
        self.fs.events.append(("read_text", self.path))
        return "63"
    def read_bytes(self):
        self.fs.events.append(("read_bytes", self.path))
        return self.fs.data[self.path]
    def stat(self):
        self.fs.events.append(("stat", self.path))
        return SimpleNamespace(st_size=len(self.fs.data[self.path]))
    def open(self, mode):
        self.fs.events.append(("open_file", self.path, mode))
        assert mode == "xb"
        if self.path in self.fs.data: raise FileExistsError(self.path)
        self.fs.data[self.path] = b""
        return Stream(self.fs, self.path)


class Executed(BaseException): pass


@pytest.fixture
def fake(monkeypatch, binding):
    fs = SimpleNamespace(data={}, dirs=set(), events=[], namespace_same=False, unshare_failure=False,
                         deny_failure=False, read_only=True)
    events = fs.events
    identity = {"uid": 0, "gid": 0, "groups": [1008]}
    namespace_calls, opened = [], []

    def readlink(path):
        namespace_calls.append(path)
        return "mnt-parent" if len(namespace_calls) == 1 or fs.namespace_same else "mnt-child"
    def open_reviewed(file_identity, label):
        events.append(("identity_bind", file_identity.path, label))
        opened.append(file_identity)
        return 19
    def assert_denied(path):
        events.append(("denied", path))
        if fs.deny_failure: raise RuntimeError("forbidden path remains readable")
    def execve(path, command, environment):
        events.append(("exec", path, command, environment))
        raise Executed()
    def setgroups(value): events.append(("groups", value)); identity["groups"] = value
    def setgid(value): events.append(("gid", value)); identity["gid"] = value
    def setuid(value): events.append(("uid", value)); identity["uid"] = value
    p = SimpleNamespace(
        FileIdentity=lambda **kwargs: SimpleNamespace(**kwargs), _open_reviewed_file=open_reviewed,
        _libc=lambda: SimpleNamespace(unshare=lambda flag: events.append(("unshare",)) or (1 if fs.unshare_failure else 0)),
        _mount=lambda source, target, flags: events.append(("mount", source, target, flags)),
        _prepare_irreversible_privilege_drop=lambda last: events.append(("prepare_drop", last)),
        _clear_and_verify_capabilities=lambda last: events.append(("clear_caps", last)) or {"effective": 0},
        _assert_denied=assert_denied, MS_REC=1, MS_PRIVATE=2, MS_BIND=4, MS_REMOUNT=8,
        MS_RDONLY=16, MS_NOSUID=32, MS_NODEV=64, MS_NOEXEC=128,
    )
    fake_os = SimpleNamespace(
        readlink=readlink, strerror=lambda error: "mock unshare failed", close=lambda fd: events.append(("closefd", fd)),
        chown=lambda *args: events.append(("chown", *args)), walk=lambda root: [(str(root), [], [])],
        chmod=lambda *args: events.append(("chmod", *args)), listdir=lambda path: ["0", "1", "2", "19"],
        chroot=lambda root: events.append(("chroot", str(root))), chdir=lambda path: events.append(("chdir", path)),
        closerange=lambda start, stop: events.append(("close_all", start, stop)), setgroups=setgroups, setgid=setgid, setuid=setuid,
        getuid=lambda: identity["uid"], geteuid=lambda: identity["uid"], getgid=lambda: identity["gid"],
        getegid=lambda: identity["gid"], getgroups=lambda: identity["groups"], O_RDONLY=0, O_WRONLY=1, O_CREAT=64, O_EXCL=128,
        open=lambda path, flags, mode=None: events.append(("osopen", path, flags)) or 20,
        dup2=lambda source, target: events.append(("dup2", source, target)),
        statvfs=lambda path: SimpleNamespace(f_flag=p.MS_RDONLY if fs.read_only else 0),
        environ={"SLURM_JOB_ID": "mock-job", "SLURMD_NODENAME": "node004", "SLURM_CPUS_PER_TASK": "3"}, execve=execve,
    )
    monkeypatch.setattr(control, "os", fake_os)
    monkeypatch.setattr(control, "Path", lambda path: Path(fs, path))
    monkeypatch.setattr(control.namespace_tools, "assert_root_cpu_context", lambda: events.append(("root_guard",)) or "node004")
    monkeypatch.setattr(control.namespace_tools, "primitives", lambda: events.append(("primitives",)) or p)
    inventory = {"status": "PREDICTIONS_PUBLISHED_NOT_REVIEWED", "decoder_id": "train_only_sample_lmmse",
                 "model_run_coordinate": 0, "files": [{"path": name, "bytes": 10} for name in sorted(control.NPY_NAMES)]}

    def complete_outputs(*_args):
        events.append(("launch",))
        root = "/private/scope/output/lmmse/"
        fs.data[root + "inventory.json"] = json.dumps(inventory).encode()
        for name in control.NPY_NAMES: fs.data[root + name] = b"mock-bytes"
    monkeypatch.setattr(control, "launch_child", complete_outputs)
    body = json.dumps(binding).encode()
    fs.data["/binding.json"] = body
    return SimpleNamespace(fs=fs, p=p, opened=opened, inventory=inventory, complete_outputs=complete_outputs,
                           pin=hashlib.sha256(body).hexdigest(), root=Path(fs, "/private"))


def test_exact_closure_and_explicit_runtime_threads(binding):
    assert control.validate_binding(binding) is binding
    assert len(control.CODE_FILES) == 7 and len(control.INPUTS) == 9
    assert any(record["virtual_path"].endswith(".pth") for record in binding["files"])


@pytest.mark.parametrize("change", ["review", "missing_code", "missing_input", "full_future", "wrong_role", "runtime_input", "runtime_output", "runtime_proc", "python", "versions", "threads_zero", "threads_bool", "duplicate", "identity", "forbidden"])
def test_binding_reachable_mismatch_holds(binding, change):
    if change == "review": binding[control.REQUIRED_REVIEWS[0]] = False
    elif change == "missing_code": binding["files"].pop(0)
    elif change == "missing_input": binding["files"].pop(7)
    elif change == "full_future": binding["files"].append(record("retained_input", "/raw/future.npy", "/scope/decoder/future_target_flow.npy"))
    elif change == "wrong_role": binding["files"][7]["role"] = "code"
    elif change == "runtime_input": binding["files"].append(record("runtime", "/runtime/file", "/scope/decoder/extra"))
    elif change == "runtime_output": binding["files"].append(record("runtime", "/runtime/file", "/scope/output"))
    elif change == "runtime_proc": binding["files"].append(record("runtime", "/runtime/file", "/proc"))
    elif change == "python": binding["files"][-3]["source_path"] = "/other/bin/python"
    elif change == "versions": binding["runtime_numpy_version"] = ""
    elif change == "threads_zero": binding["allocation_cpu_threads"] = 0
    elif change == "threads_bool": binding["allocation_cpu_threads"] = True
    elif change == "duplicate": binding["files"].append(copy.deepcopy(binding["files"][0]))
    elif change == "identity": binding["files"][0]["sha256"] = "unknown"
    else: binding["forbidden_host_paths"] = ["/reviewed"]
    with pytest.raises(control.LmmseRetainedIsolationError): control.validate_binding(binding)


def test_execute_root_guard_before_binding_path_or_primitives(fake, monkeypatch):
    def deny():
        fake.fs.events.append(("root_guard",))
        raise RuntimeError("root allocation authority hold")
    monkeypatch.setattr(control.namespace_tools, "assert_root_cpu_context", deny)
    with pytest.raises(RuntimeError): control.execute("/binding.json", fake.pin, "/private")
    assert fake.fs.events == [("root_guard",)]


def test_external_binding_pin_holds_before_install_or_child(fake):
    with pytest.raises(control.LmmseRetainedIsolationError): control.execute("/binding.json", "b" * 64, "/private")
    assert [event[0] for event in fake.fs.events] == ["root_guard", "read_bytes"]


def test_execute_only_reviewed_unique_root_then_metadata_stat_ready(fake):
    result = control.execute("/binding.json", fake.pin, "/private")
    assert result == {"status": "PREDICTIONS_PUBLISHED_NOT_REVIEWED", "prediction_directory": "/private/scope/output/lmmse"}
    reads = [event[1] for event in fake.fs.events if event[0] == "read_bytes"]
    assert reads == ["/binding.json", "/private/scope/output/lmmse/inventory.json"]
    assert not any(path.endswith(".npy") for path in reads)
    assert fake.fs.events[0] == ("root_guard",) and sum(event[0] == "launch" for event in fake.fs.events) == 1


def test_consumed_private_root_is_not_reused(fake):
    fake.fs.dirs.add("/private")
    with pytest.raises(control.LmmseRetainedIsolationError): control.execute("/binding.json", fake.pin, "/private")
    assert not any(event[0] == "launch" for event in fake.fs.events)


def test_same_child_drop_forbidden_checks_direct_fixed_exec(binding, fake):
    with pytest.raises(Executed): control.namespace_child(binding, fake.root, fake.p)
    phases = [event[0] for event in fake.fs.events]
    assert phases.index("chroot") < phases.index("close_all") < phases.index("prepare_drop") < phases.index("groups")
    assert phases.index("groups") < phases.index("gid") < phases.index("uid") < phases.index("clear_caps") < phases.index("denied") < phases.index("exec")
    assert len(fake.opened) == len(binding["files"])
    assert [identity.path for identity in fake.opened] == [record["source_path"] for record in binding["files"]]
    event = fake.fs.events[-1]
    assert event[0] == "exec" and event[2] == [binding["python_virtual_path"], "-B", "-s", "-u", "-m", control.WORKER_MODULE, "--run"]
    assert event[3]["OMP_NUM_THREADS"] == event[3]["OPENBLAS_NUM_THREADS"] == event[3]["MKL_NUM_THREADS"] == "3"
    assert sum(phase == "exec" for phase in phases) == 1
    assert not any(phase == "read_bytes" for phase in phases)
    assert not any("release_namespace_worker" in str(event) for event in fake.fs.events)


@pytest.mark.parametrize("failure", ["unshare_failure", "namespace_same", "read_only", "deny_failure"])
def test_failed_namespace_prerequisite_cannot_exec(binding, fake, failure):
    setattr(fake.fs, failure, False if failure == "read_only" else True)
    with pytest.raises((control.LmmseRetainedIsolationError, OSError, RuntimeError)):
        control.namespace_child(binding, fake.root, fake.p)
    assert not any(event[0] == "exec" for event in fake.fs.events)


@pytest.mark.parametrize("exit_code", [0, 1])
def test_single_child_wait_and_failure_no_retry(binding, fake, exit_code):
    fake_os = control.os
    fake_os.fork = lambda: fake.fs.events.append(("fork",)) or 901
    fake_os.waitpid = lambda pid, flags: fake.fs.events.append(("wait", pid, flags)) or (pid, exit_code)
    fake_os.WIFEXITED = lambda status: True
    fake_os.WEXITSTATUS = lambda status: status
    if exit_code:
        with pytest.raises(control.LmmseRetainedIsolationError): ORIGINAL_LAUNCH_CHILD(binding, fake.root, fake.p)
    else: ORIGINAL_LAUNCH_CHILD(binding, fake.root, fake.p)
    assert fake.fs.events == [("fork",), ("wait", 901, 0)]


@pytest.mark.parametrize("failure", ["status", "wrong_decoder", "seed_ensemble", "extra_name", "zero_bytes", "wrong_bytes", "oversized"])
def test_child_exit_zero_is_not_complete_prediction_closure(fake, failure):
    fake.complete_outputs()
    inventory = fake.inventory
    if failure == "status": inventory["status"] = "accepted"
    elif failure == "wrong_decoder": inventory["decoder_id"] = "train_only_graph_support"
    elif failure == "seed_ensemble": inventory["model_run_coordinate"] = 1
    elif failure == "extra_name": inventory["files"][0]["path"] = "future_truth.npy"
    elif failure == "zero_bytes": inventory["files"][0]["bytes"] = 0
    elif failure == "wrong_bytes": inventory["files"][0]["bytes"] = 999
    path = "/private/scope/output/lmmse/inventory.json"
    fake.fs.data[path] = b" " * 65537 if failure == "oversized" else json.dumps(inventory).encode()
    with pytest.raises(control.LmmseRetainedIsolationError): control.prediction_closure(fake.root)
    assert not any(event[0] == "read_bytes" and event[1].endswith(".npy") for event in fake.fs.events)


def test_default_cli_no_action_and_explicit_run_requires_binding(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(control, "execute", lambda *args: calls.append(args) or {"status": "mock"})
    assert control.main([]) == 0 and calls == [] and capsys.readouterr().out == ""
    with pytest.raises(SystemExit): control.main(["--run"])
    assert not calls
    assert control.main(["--run", "--binding", "/b", "--expected-binding-sha256", "pin", "--private-root", "/p"]) == 0
    assert calls == [("/b", "pin", "/p")]
