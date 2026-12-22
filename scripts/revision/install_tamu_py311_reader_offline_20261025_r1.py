"""One independent39-package reader installation; no native/cache/science read."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time
from urllib.parse import urlsplit

NAME = "tamu_py311_pd302_glibc217_20261025_r1"
TOOL = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/software_readers") / NAME
INSTALLER = "/home/zhengliang01/scheduleurm_work/runtime_tools/scomp-selector-offline-20261001-r1/bin/micromamba"
MANIFEST = TOOL / "accepted_installation.json"
PREFIX = TOOL / "reader_prefix"
COUNT, TOTAL, RAM_MIB, INSTALL_SECONDS = 39, 103981526, 4096, 1500
NODES = tuple(f"node{i:03d}" for i in range(2, 7))


def checked_manifest(value):
    packages = value.get("packages", [])
    if (value.get("schema"), value.get("tool"), value.get("prefix"), value.get("installer"),
            len(packages), sum(row["bytes"] for row in packages)) != (NAME, TOOL.as_posix(), PREFIX.as_posix(), INSTALLER, COUNT, TOTAL):
        raise RuntimeError("fixed independent39-package installation manifest required")
    if len({row["name"] for row in packages}) != COUNT:
        raise RuntimeError("unique accepted package names required")
    for row in packages:
        filename = row["name"] + "-" + row["version"] + "-" + row["build"] + ".conda"
        if (row["archive"] != (TOOL / "archives" / filename).as_posix() or type(row["bytes"]) is not int or row["bytes"] <= 0
                or row["subdir"] not in ("linux-64", "noarch")
                or row["url"] != "https://conda.anaconda.org/conda-forge/" + row["subdir"] + "/" + filename):
            raise RuntimeError("frozen local archive filename/build/source/size differs")
    return packages


def explicit_text(packages):
    return "@EXPLICIT\n" + "\n".join("file://" + row["archive"] for row in packages) + "\n"


def install_argv():
    return [INSTALLER, "--no-rc", "--root-prefix", (TOOL / "root").as_posix(), "create", "--yes", "--offline", "--copy",
        "--prefix", PREFIX.as_posix(), "--platform", "linux-64", "--file", (TOOL / "local_explicit.txt").as_posix()]


def install_environment(inherited):
    ignored = {"PYTHONPATH", "PYTHONHOME", "CONDA_PREFIX", "CONDA_DEFAULT_ENV", "CONDA_SHLVL", "MAMBA_EXE"}
    env = {key: val for key, val in inherited.items() if key not in ignored and not key.startswith("CONDA_OVERRIDE_")}
    env.update(MAMBA_ROOT_PREFIX=(TOOL / "root").as_posix(), CONDA_PKGS_DIRS=(TOOL / "pkgs").as_posix(),
        CONDA_ENVS_PATH=(TOOL / "root/envs").as_posix(), XDG_CACHE_HOME=(TOOL / "cache").as_posix(), TMPDIR=(TOOL / "tmp").as_posix(),
        PYTHONNOUSERSITE="1", PATH="/usr/bin:/bin", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    return env


def write(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def installed_records(packages):
    records = []
    for path in sorted((PREFIX / "conda-meta").glob("*.json")):
        with path.open("rb") as stream: body = stream.read(1048577)
        if len(body) > 1048576: raise RuntimeError("single package installation metadata exceeds1MiB")
        value = json.loads(body)
        records.append({key: value[key] for key in ("name", "version", "build", "subdir")})
    expected = [{key: row[key] for key in ("name", "version", "build", "subdir")} for row in packages]
    if sorted(records, key=lambda row: row["name"]) != sorted(expected, key=lambda row: row["name"]):
        raise RuntimeError("installed39-package name/version/build/subdir closure differs")
    return records


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--write", action="store_true")
    if not parser.parse_args(argv).write: return dict(state="OFFLINE_READER_INSTALL_PREPARED_NOT_EXECUTED")
    node = socket.gethostname().split(".", 1)[0]
    task, token = os.environ.get("SCHEDULEURM_TASK_ID", ""), os.environ.get("SCHEDULEURM_LAUNCH_TOKEN", "")
    if node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or not re.fullmatch(r"t\d+", task) or not token:
        raise RuntimeError("new Scheduleurm software compute context required")
    with MANIFEST.open("rb") as stream: body = stream.read(65537)
    if len(body) > 65536: raise RuntimeError("installation manifest exceeds64KiB")
    packages = checked_manifest(json.loads(body))
    if (not (TOOL / "TRANSFER_READY.json").is_file() or PREFIX.exists()
            or any((TOOL / name).exists() for name in ("root", "pkgs", "cache", "tmp", "install_intent.json"))
            or (TOOL / "local_explicit.txt").read_text() != explicit_text(packages)
            or not Path(INSTALLER).is_file() or Path(INSTALLER).stat().st_size != 18292808 or not os.access(INSTALLER, os.X_OK)
            or any(not Path(row["archive"]).is_file() or Path(row["archive"]).stat().st_size != row["bytes"] for row in packages)):
        raise RuntimeError("new reader inputs/installer/output occupancy differs; no repeat installation")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    if memory < RAM_MIB * 1024 or len(os.sched_getaffinity(0)) < 1 or shutil.disk_usage(TOOL).free < 2 * 1024**3:
        raise RuntimeError("software installation needs1CPU/4GiB/2GiB disk at actual start")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (RAM_MIB * 1024**2, RAM_MIB * 1024**2))
    identity = dict(schema=NAME, task_id=task, launch_token=token, node=node, uid=1004, gid=1008,
        tool=str(TOOL), prefix=str(PREFIX), installer=INSTALLER, package_count=COUNT, package_bytes=TOTAL,
        package_solver_or_download_run=False, stage2_python_environment_borrowed=False,
        old_numerical_environment_modified=False, scientific_cache_read=False, native_imports_performed=False,
        scientific_execution=False, new_hashes=False, user_environment_registry_append_possible=True)
    write(TOOL / "install_intent.json", dict(identity, state="NEW_OFFLINE_INSTALL_CONSUMED_BEFORE_MAMBA"))
    started = time.monotonic(); phase = "new_independent_directories"
    try:
        for name in ("root", "pkgs", "cache", "tmp"): (TOOL / name).mkdir()
        phase = "explicit_offline_create"
        with (TOOL / "install.stdout.log").open("xb") as out, (TOOL / "install.stderr.log").open("xb") as err:
            reply = subprocess.run(install_argv(), env=install_environment(os.environ), cwd=TOOL, stdin=subprocess.DEVNULL,
                stdout=out, stderr=err, timeout=INSTALL_SECONDS)
        if reply.returncode: raise RuntimeError("offline micromamba create failed; original logs retained")
        phase = "installed_metadata_closure"
        records = installed_records(packages)
        if not (PREFIX / "bin/python").is_file(): raise RuntimeError("installed independent Python executable absent")
        report = dict(identity, state="TAMU_READER_39_PACKAGES_INSTALLED_NATIVE_NOT_YET_OBSERVED", installed_packages=records,
            offline_create_exit=0, elapsed_seconds=time.monotonic() - started, complete_cache_compatible=False)
        write(TOOL / "installation_receipt.json", report)
        return report, 0
    except Exception as exc:
        report = dict(identity, state="HOLD_NEW_OFFLINE_READER_INSTALL_PARTIAL_OR_UNCERTAIN", phase=phase,
            error_type=type(exc).__name__, error=str(exc)[:1024], elapsed_seconds=time.monotonic() - started)
        write(TOOL / "installation_failure.json", report)
        return report, 2


if __name__ == "__main__":
    value = run()
    report, code = value if isinstance(value, tuple) else (value, 0)
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True)
    raise SystemExit(code)
