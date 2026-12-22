"""Pure in-memory preparation for the distinct selector software route.

No I/O, sessions, solver calls, downloads, installation or scientific imports.
Record coverage is checked here; native Conda MatchSpec compatibility and the
observed target/solver binding still belong to the missing execution entry.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any, Mapping, Sequence
from urllib.parse import urlsplit

ROUTE = "scomp-selector-offline-20261001-r1"
HPC_TOOL = "/home/zhengliang01/scheduleurm_work/runtime_tools/" + ROUTE
HPC_PREFIX = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-selector-py313-np244-offline-20261001-r1"
SPECS = ("python=3.13", "python_abi=3.13=*_cp313", "numpy=2.4.4=py313hf6604e3_0")
FIELDS = ("name", "version", "build", "subdir", "filename", "source_url",
          "archive_size", "sha256", "depends", "constrains")
VIRTUAL_NAMES = {"__glibc", "__linux", "__archspec", "__unix"}
POLLUTION = {"PYTHONHOME", "PYTHONPATH", "LD_LIBRARY_PATH", "CONDA_PREFIX",
             "CONDA_DEFAULT_ENV", "CONDA_SHLVL", "CONDA_PYTHON_EXE", "MAMBARC",
             "CONDARC", "GPU2_PASSWORD", "HPC_PASSWORD"}


def _target(target: Mapping[str, Any]) -> None:
    expected = {"platform": "linux-64", "glibc": "2.17", "archspec": "x86_64", "cuda": None}
    if any(key not in target or target[key] != value for key, value in expected.items()):
        raise ValueError("target differs from the fixed CPU/glibc software contract")
    if not isinstance(target.get("linux_release"), str) or not target["linux_release"].strip():
        raise ValueError("confirmed node004 Linux release is required")


def validate_closure(records: Sequence[Mapping[str, Any]], target: Mapping[str, Any]) -> tuple[dict, ...]:
    """Validate fixed identities, archive records and dependency-name coverage.

    This is not a dependency-version solver or a runtime acceptance result.
    The complete native transaction, target evidence and MatchSpec validation
    must be retained and reviewed before any eventual execution entry uses it.
    """
    _target(target)
    if not records:
        raise ValueError("complete software closure is empty")
    result = []
    names, filenames = set(), set()
    for original in records:
        if any(field not in original for field in FIELDS):
            raise ValueError("software closure lacks a required field")
        item = {field: original[field] for field in FIELDS}
        for field in ("name", "version", "build", "subdir", "filename", "source_url", "sha256"):
            if not isinstance(item[field], str) or not item[field]:
                raise ValueError("software closure has an empty identity/archive field")
        if item["name"] in names or item["filename"] in filenames:
            raise ValueError("duplicate package name or archive filename")
        if "cuda" in item["name"].lower():
            raise ValueError("CUDA package is outside the CPU runtime contract")
        if item["subdir"] not in ("linux-64", "noarch"):
            raise ValueError("software package subdirectory differs")
        stem = f'{item["name"]}-{item["version"]}-{item["build"]}'
        if item["filename"] not in (stem + ".conda", stem + ".tar.bz2"):
            raise ValueError("archive filename does not match package identity")
        source = urlsplit(item["source_url"])
        expected_path = f'/conda-forge/{item["subdir"]}/{item["filename"]}'
        if (source.scheme != "https" or source.netloc != "conda.anaconda.org"
                or source.path != expected_path or source.query or source.fragment):
            raise ValueError("package source is not its frozen conda-forge archive URL")
        if type(item["archive_size"]) is not int or item["archive_size"] <= 0:
            raise ValueError("archive size is missing or invalid")
        if not re.fullmatch(r"[0-9a-f]{64}", item["sha256"]):
            raise ValueError("archive SHA256 is missing or invalid")
        for field in ("depends", "constrains"):
            if not isinstance(item[field], (list, tuple)) or any(
                not isinstance(spec, str) or not spec.strip() for spec in item[field]
            ):
                raise ValueError("dependency metadata is missing or invalid")
            item[field] = list(item[field])
        names.add(item["name"])
        filenames.add(item["filename"])
        result.append(item)
    packages = {item["name"]: item for item in result}
    python = packages.get("python", {})
    abi = packages.get("python_abi", {})
    numpy = packages.get("numpy", {})
    if not python.get("version", "").startswith("3.13."):
        raise ValueError("Python must remain 3.13")
    if abi.get("version") != "3.13" or not abi.get("build", "").endswith("_cp313"):
        raise ValueError("conventional cp313 ABI is required")
    if "cp313t" in python.get("build", ""):
        raise ValueError("free-threaded Python is outside the conventional ABI contract")
    if numpy.get("version") != "2.4.4" or numpy.get("build") != "py313hf6604e3_0":
        raise ValueError("exact NumPy version/build differs")
    for item in result:
        for spec in item["depends"] + item["constrains"]:
            match = re.match(r"([A-Za-z0-9_.-]+)", spec.strip())
            if not match:
                raise ValueError("dependency name cannot be read; native adapter is required")
            name = match.group(1)
            if "cuda" in name.lower():
                raise ValueError("CUDA dependency is outside the CPU runtime contract")
            if spec in item["depends"] and name not in names | VIRTUAL_NAMES:
                raise ValueError("software closure is missing dependency " + name)
    return tuple(result)


def native_link_records(solution: Mapping, target: Mapping) -> tuple[dict, ...]:
    """Map micromamba 2.9.0's complete LINK set, never the cache-dependent FETCH set.

    Field names follow PackageInfo::to_json and MTransaction::log_json in the
    upstream 2.9.0 sources. Missing SHA256/dependency fields stop preparation;
    no values are fabricated or inferred from archive filenames. A successful
    JSON record alone does not prove the solver used the observed target.
    """
    if solution.get("success") is not True or solution.get("dry_run") is not True:
        raise ValueError("a successful native dry-run transaction is required")
    actions = solution.get("actions", {})
    if actions.get("UNLINK") or not actions.get("LINK"):
        raise ValueError("a complete new-prefix installation LINK set is required")
    rename = {"fn": "filename", "url": "source_url", "size": "archive_size"}
    records = []
    for original in actions["LINK"]:
        native_fields = ("name", "version", "build", "subdir", "fn", "url", "size",
                         "sha256", "depends", "constrains")
        if any(field not in original for field in native_fields):
            raise ValueError("native LINK metadata is incomplete; frozen metadata is required")
        if "build_string" in original and original["build_string"] != original["build"]:
            raise ValueError("native build fields disagree")
        records.append({rename.get(field, field): original[field] for field in native_fields})
    return validate_closure(records, target)


def source_explicit(records, target) -> str:
    return "@EXPLICIT\n" + "\n".join(
        item["source_url"] for item in validate_closure(records, target)
    ) + "\n"


def local_explicit(records, target, archive_directory: str, verified_archives: Mapping) -> str:
    """Consume archive verification receipts; never verify/read archive bodies here."""
    closure = validate_closure(records, target)
    if archive_directory != HPC_TOOL + "/archives":
        raise ValueError("offline archives must be in the distinct planned HPC directory")
    if set(verified_archives) != {item["filename"] for item in closure}:
        raise ValueError("verified archive set is incomplete or differs")
    for item in closure:
        expected = {"archive_size": item["archive_size"], "sha256": item["sha256"]}
        if verified_archives[item["filename"]] != expected:
            raise ValueError("verified archive size/SHA256 differs")
    return "@EXPLICIT\n" + "\n".join(
        (PurePosixPath(archive_directory) / item["filename"]).as_uri() for item in closure
    ) + "\n"


def installed_identity_matches(records, target, installed_records: Sequence[Mapping]) -> bool:
    """Compare the complete conda-meta identity set, not runtime import acceptance."""
    closure = validate_closure(records, target)
    fields = ("name", "version", "build", "subdir")
    expected = {tuple(item[field] for field in fields) for item in closure}
    if any(any(field not in item for field in fields) for item in installed_records):
        raise ValueError("installed conda-meta identity fields are incomplete")
    actual = [tuple(item[field] for field in fields) for item in installed_records]
    if len(actual) != len(set(actual)) or set(actual) != expected:
        raise ValueError("installed conda-meta identities differ from the complete closure")
    return True


def _environment(inherited, tool: str, prefix: str | None, target=None) -> dict:
    env = {key: value for key, value in inherited.items()
           if key not in POLLUTION and not key.startswith("CONDA_OVERRIDE_")}
    env.update(MAMBA_ROOT_PREFIX=tool + "/root", CONDA_PKGS_DIRS=tool + "/root/pkgs",
               CONDA_ENVS_PATH=tool + "/root/envs", XDG_CACHE_HOME=tool + "/cache",
               TMPDIR=tool + "/tmp", PYTHONNOUSERSITE="1",
               PATH=(prefix + "/bin:" if prefix else "") + tool + "/bin:/usr/bin:/bin")
    if target is not None:
        env.update(CONDA_OVERRIDE_GLIBC="2.17", CONDA_OVERRIDE_CUDA="",
                   CONDA_OVERRIDE_ARCHSPEC="x86_64", CONDA_OVERRIDE_LINUX=target["linux_release"])
    return env


def command_bundle(plan: Mapping, gpu2_home: str, linux_release: str, inherited_environment: Mapping) -> dict:
    """Expand only the reviewed software plan; returned commands are never run."""
    target = dict(platform="linux-64", glibc="2.17", archspec="x86_64", cuda=None,
                  linux_release=linux_release)
    _target(target)
    home = PurePosixPath(gpu2_home)
    if not home.is_absolute() or home == PurePosixPath("/") or ".." in home.parts:
        raise ValueError("an observed absolute GPU2 account home is required")
    software = plan["software_contract"]
    if (plan["route_id"] != ROUTE or software["platform"] != "linux-64"
            or software["glibc_target"] != "2.17" or software["cpu_archspec_target"] != "x86_64"
            or software["channel"] != "conda-forge"
            or software["cuda_virtual_package"] != "absent"
            or tuple(software["specifications"]) != SPECS
            or plan["hpc"]["tool_root"] != HPC_TOOL or plan["hpc"]["runtime_prefix"] != HPC_PREFIX
            or plan["hpc"]["node"] != "node004"
            or (plan["hpc"]["uid"], plan["hpc"]["gid"]) != (1004, 1008)):
        raise ValueError("software plan differs from the distinct frozen route")
    relative = "scheduleurm_work/runtime_tools/" + ROUTE
    if plan["gpu2"]["tool_root_relative_to_authenticated_home"] != relative:
        raise ValueError("GPU2 software root differs from the distinct route")
    if (plan["gpu2"]["dry_run_prefix_relative_to_tool_root"] != "resolve-prefix"
            or plan["gpu2"]["download_only_prefix_relative_to_tool_root"] != "download-prefix"
            or plan["hpc"]["archive_directory"] != HPC_TOOL + "/archives"):
        raise ValueError("software working directories differ from the distinct route")
    tool = str(home / relative)
    gpu_base = [tool + "/bin/micromamba", "--no-rc", "--root-prefix", tool + "/root", "create"]
    hpc_base = [HPC_TOOL + "/bin/micromamba", "--no-rc", "--root-prefix", HPC_TOOL + "/root", "create"]
    return dict(
        state="PREPARATION_ONLY_NOT_AUTHORIZED_NOT_EXECUTED", write_performed=False,
        scientific_computation_performed=False, runtime_verified=False,
        execution_entry_status="NOT_IMPLEMENTED", native_matchspec_target_binding_status="NOT_IMPLEMENTED",
        required_transport="dispatch_stage1_v10k_parallel_v3_via_gpu2.connect_pinned_client",
        gpu2_tool_root=tool, hpc_tool_root=HPC_TOOL, hpc_runtime_prefix=HPC_PREFIX,
        resolve_argv=gpu_base + ["--dry-run", "--json", "--copy", "--prefix", tool + "/resolve-prefix",
            "--platform", "linux-64", "--override-channels", "--channel", "conda-forge",
            "--strict-channel-priority", *SPECS],
        download_argv=gpu_base + ["--yes", "--download-only", "--copy", "--prefix", tool + "/download-prefix",
            "--platform", "linux-64", "--file", tool + "/source_explicit.txt"],
        install_argv=hpc_base + ["--yes", "--offline", "--copy", "--prefix", HPC_PREFIX,
            "--platform", "linux-64", "--file", HPC_TOOL + "/local_explicit.txt"],
        gpu2_environment=_environment(inherited_environment, tool, None, target),
        hpc_environment=_environment(inherited_environment, HPC_TOOL, HPC_PREFIX),
        execution_write_scope=plan["software_write_scope"],
        dry_run_is_read_only=False,
    )
