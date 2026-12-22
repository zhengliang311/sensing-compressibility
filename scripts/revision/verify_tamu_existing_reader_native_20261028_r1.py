"""Verify an existing independent reader; no install, transfer or cache read."""
import argparse
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time

NAME = "tamu_existing_reader_native_20261028_r1"
WORKER_NAME = "verify_" + NAME + ".py"
TOOL = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/software_readers/tamu_py311_pd302_glibc217_20261025_r1")
PREFIX = TOOL / "reader_prefix"
SNAPSHOT = TOOL / "software_checks" / NAME
OUTPUT = SNAPSHOT / "result"
PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
FIELDS = ("name", "version", "build", "subdir")
VERSIONS = dict(python="3.11.15", numpy="2.4.4", pandas="3.0.2", scipy="1.17.1")

NATIVE = r'''
import json,pathlib,sys
prefix=pathlib.Path(sys.argv[1]);expected=json.loads(sys.argv[2])
if pathlib.Path(sys.executable).resolve()!=(prefix/'bin/python').resolve() or pathlib.Path(sys.prefix).resolve()!=prefix.resolve():raise RuntimeError('existing independent native prefix differs')
import numpy,pandas,scipy
versions=dict(python=sys.version.split()[0],numpy=numpy.__version__,pandas=pandas.__version__,scipy=scipy.__version__)
paths={name:str(pathlib.Path(module.__file__).resolve()) for name,module in [('numpy',numpy),('pandas',pandas),('scipy',scipy)]}
if versions!=expected or any(not pathlib.Path(path).is_relative_to(prefix.resolve()) for path in paths.values()):raise RuntimeError('existing reader native versions/module paths differ')
print(json.dumps(dict(versions=versions,module_paths=paths,executable=str(pathlib.Path(sys.executable).resolve()),native_imports_performed=True,scientific_cache_read=False,scientific_execution=False),sort_keys=True))
'''


def package_fields(value):
    return {key: value[key] for key in FIELDS}


def installed_records(metadata_directory, expected):
    rows = []
    for path in sorted(metadata_directory.glob("*.json")):
        # Read server-side only; actual conda filelists exceed the retired1MiB cap.
        with path.open("r", encoding="utf-8") as stream:
            rows.append(package_fields(json.load(stream)))
    wanted = sorted(expected, key=lambda row: row["name"])
    rows.sort(key=lambda row: row["name"])
    if rows != wanted:
        raise RuntimeError("existing installed package name/version/build/subdir closure differs")
    return rows


def native_imports(prefix, versions, runner=subprocess.run):
    command = [str(prefix / "bin/python"), "-I", "-B", "-c", NATIVE, str(prefix), json.dumps(versions, sort_keys=True)]
    reply = runner(command, stdin=subprocess.DEVNULL, capture_output=True, check=False, timeout=120)
    if reply.returncode or reply.stderr or len(reply.stdout) > 8192:
        raise RuntimeError("existing-prefix native import failed: " + reply.stderr[-2048:].decode("utf-8", "replace"))
    value = json.loads(reply.stdout)
    if value.get("versions") != versions or value.get("native_imports_performed") is not True or any(
            value.get(key) is not False for key in ("scientific_cache_read", "scientific_execution")):
        raise RuntimeError("existing-prefix native software result differs")
    return value


def write(name, value):
    text = json.dumps(value, sort_keys=True, allow_nan=False)
    if len(text.encode("utf-8")) > 16384: raise RuntimeError("new software summary exceeds16KiB")
    with (OUTPUT / name).open("x", encoding="utf-8") as stream: stream.write(text + "\n")


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--write", action="store_true")
    if not parser.parse_args(argv).write: return dict(state="EXISTING_READER_CHECK_PREPARED_NOT_RUN"), 0
    node = socket.gethostname().split(".", 1)[0]
    task, token = os.environ.get("SCHEDULEURM_TASK_ID", ""), os.environ.get("SCHEDULEURM_LAUNCH_TOKEN", "")
    if (node != "node002" or (os.getuid(), os.getgid()) != (1004, 1008) or not re.fullmatch(r"t\d+", task) or not token
            or Path(sys.executable).resolve() != Path(PYTHON).resolve() or Path.cwd().resolve() != SNAPSHOT.resolve()
            or Path(__file__).resolve() != (SNAPSHOT / WORKER_NAME).resolve()):
        raise RuntimeError("new fixed using-node software context required")
    with (SNAPSHOT / (NAME + ".json")).open(encoding="utf-8") as stream: config = json.load(stream)
    expected = config["packages"]
    if ((config.get("schema"), config.get("reader_tool"), config.get("reader_prefix"), config.get("original_task_id"),
            config.get("native_versions"), config.get("allowed_nodes"), config.get("cpu"), config.get("ram_mib"), config.get("timeout_seconds")) != (
            NAME, TOOL.as_posix(), PREFIX.as_posix(), "t21103", VERSIONS, ["node002"], 1, 4096, 300)
            or len(expected) != 39 or len({row["name"] for row in expected}) != 39):
        raise RuntimeError("fixed accepted39-package existing-reader configuration required")
    with (TOOL / "accepted_installation.json").open(encoding="utf-8") as stream: original_manifest = json.load(stream)
    if ([package_fields(row) for row in original_manifest["packages"]] != expected
            or original_manifest.get("prefix") != PREFIX.as_posix()): raise RuntimeError("original accepted package manifest differs")
    with (TOOL / "installation_failure.json").open(encoding="utf-8") as stream: old_failure = json.load(stream)
    if (old_failure.get("task_id"), old_failure.get("phase"), old_failure.get("error"), old_failure.get("native_imports_performed"), old_failure.get("prefix")) != (
            "t21103", "installed_metadata_closure", "single package installation metadata exceeds1MiB", False, PREFIX.as_posix()):
        raise RuntimeError("preserved original post-create metadata failure required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    if memory < 4194304 or len(os.sched_getaffinity(0)) < 1 or not (PREFIX / "bin/python").is_file() or not os.access(PREFIX / "bin/python", os.X_OK):
        raise RuntimeError("existing reader executable or1CPU/4GiB admission unavailable")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (4294967296, 4294967296))
    OUTPUT.mkdir()
    identity = dict(schema=NAME, task_id=task, launch_token=token, node=node, uid=1004, gid=1008,
        reader_prefix=PREFIX.as_posix(), original_failed_task_id="t21103", package_count=39,
        cpu=1, virtual_limit_bytes=4294967296, old_failure_preserved=True, existing_reader_reinstalled=False,
        downloads_or_archive_stats=False, package_filelists_returned=False, old_numerical_environment_modified=False,
        scientific_cache_read=False, scientific_execution=False, new_hashes=False)
    write("intent.json", dict(identity, state="NEW_EXISTING_PREFIX_SOFTWARE_CHECK_CONSUMED"))
    started, phase = time.monotonic(), "existing_metadata_closure"
    try:
        rows = installed_records(PREFIX / "conda-meta", expected)
        phase = "existing_prefix_native_imports"
        native = native_imports(PREFIX, VERSIONS)
        report = dict(identity, state="EXISTING_READER_PACKAGE_CLOSURE_AND_NATIVE_IMPORTS_SOFTWARE_CANDIDATE",
            installed_packages=rows, native=native, elapsed_seconds=time.monotonic() - started, complete_cache_compatible=False)
        write("complete.json", report); return report, 0
    except Exception as exc:
        report = dict(identity, state="HOLD_EXISTING_READER_SOFTWARE_CHECK_FAILED", phase=phase,
            error_type=type(exc).__name__, error=str(exc)[:4096], elapsed_seconds=time.monotonic() - started)
        write("failure.json", report); return report, 2


if __name__ == "__main__":
    report, code = run(); print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True); raise SystemExit(code)
