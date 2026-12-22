"""Toy software records only; no resolver, transport, install or scientific calls."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import pytest

from scripts.revision import stage2_pems_l1_selector_offline_runtime_contract_20261002 as contract


@pytest.fixture
def target():
    # This is a mocked kernel release, not a claim about node004.
    return dict(platform="linux-64", glibc="2.17", archspec="x86_64", linux_release="3.10.0", cuda=None)


@pytest.fixture
def records():
    def package(name, version, build, digest, depends):
        filename = f"{name}-{version}-{build}.conda"
        return dict(name=name, version=version, build=build, subdir="linux-64", filename=filename,
                    source_url=f"https://conda.anaconda.org/conda-forge/linux-64/{filename}",
                    archive_size=1234, sha256=digest * 64, depends=depends, constrains=[])

    return [
        package("python", "3.13.9", "htoy_0_cp313", "a", ["__glibc >=2.17", "__linux >=3.10", "__archspec 1 x86_64", "__unix"]),
        package("python_abi", "3.13", "8_cp313", "b", ["python >=3.13,<3.14"]),
        package("numpy", "2.4.4", "py313hf6604e3_0", "c", ["python >=3.13,<3.14", "python_abi 3.13.* *_cp313", "__glibc >=2.17"]),
    ]


@pytest.fixture
def plan():
    path = Path(__file__).resolve().parents[1] / "configs/stage2_pems_l1_selector_offline_runtime_plan_20261001.json"
    return json.loads(path.read_text(encoding="utf-8"))


def rejects(records, target):
    with pytest.raises(ValueError):
        contract.validate_closure(records, target)


def test_complete_toy_closure_preserves_fixed_identities(records, target):
    normalized = contract.validate_closure(records, target)
    assert isinstance(normalized, tuple)
    assert {row["name"]: (row["version"], row["build"]) for row in normalized} == {
        "python": ("3.13.9", "htoy_0_cp313"), "python_abi": ("3.13", "8_cp313"),
        "numpy": ("2.4.4", "py313hf6604e3_0"),
    }
    assert records[0]["depends"] == ["__glibc >=2.17", "__linux >=3.10", "__archspec 1 x86_64", "__unix"]


def test_missing_frozen_field_and_invalid_archive_identity_reject(records, target):
    for field, value in (("archive_size", 0), ("sha256", "not-a-digest"), ("depends", None)):
        altered = deepcopy(records)
        altered[0][field] = value
        rejects(altered, target)
    altered = deepcopy(records)
    del altered[0]["constrains"]
    rejects(altered, target)


def test_python_and_exact_numpy_requirements_cannot_be_relaxed(records, target):
    for index, field, value in ((0, "version", "3.12.9"), (1, "version", "3.12"),
                                (1, "build", "8_cp313t"), (2, "version", "2.4.3"),
                                (2, "build", "py313other_0")):
        altered = deepcopy(records)
        altered[index][field] = value
        row = altered[index]
        row["filename"] = f"{row['name']}-{row['version']}-{row['build']}.conda"
        row["source_url"] = "https://conda.anaconda.org/conda-forge/linux-64/" + row["filename"]
        rejects(altered, target)


def test_duplicate_name_and_filename_reject(records, target):
    altered = deepcopy(records)
    altered.append(deepcopy(records[0]))
    rejects(altered, target)
    altered = deepcopy(records)
    altered[1]["filename"] = altered[0]["filename"]
    rejects(altered, target)


def test_non_conda_forge_and_wrong_subdir_reject(records, target):
    for field, value in (("source_url", "https://example.invalid/numpy.conda"), ("subdir", "linux-aarch64")):
        altered = deepcopy(records)
        altered[2][field] = value
        rejects(altered, target)


def test_missing_transitive_dependency_name_rejects(records, target):
    altered = deepcopy(records)
    altered[2]["depends"].append("libopenblas >=0.3.30")
    rejects(altered, target)


def test_cuda_and_unapproved_virtual_dependencies_reject(records, target):
    for dependency in ("__cuda >=12", "__osx >=10.13"):
        altered = deepcopy(records)
        altered[2]["depends"].append(dependency)
        rejects(altered, target)


def test_limits_preserve_constraints_without_claiming_native_compatibility(records, target, plan):
    # This name-coverage contract is deliberately not a native MatchSpec solver.
    for dependency in ("__glibc >=2.28", "__linux >=5.0", "__archspec 1 x86_64_v3"):
        altered = deepcopy(records)
        altered[2]["depends"].append(dependency)
        normalized = contract.validate_closure(altered, target)
        assert dependency in next(row for row in normalized if row["name"] == "numpy")["depends"]
    report = contract.command_bundle(plan, "/toy/gpu2-home", target["linux_release"], {})
    assert report["native_matchspec_target_binding_status"] == "NOT_IMPLEMENTED"
    assert report["runtime_verified"] is False


def test_target_requires_fixed_linux_glibc_cpu_and_confirmed_release(records, target):
    for field, value in (("platform", "linux-aarch64"), ("glibc", "2.28"), ("archspec", "x86_64_v3"),
                         ("linux_release", ""), ("cuda", "12.0")):
        altered = dict(target, **{field: value})
        rejects(records, altered)


def test_source_explicit_uses_only_frozen_original_urls(records, target):
    explicit = contract.source_explicit(records, target)
    lines = explicit.splitlines()
    assert "@EXPLICIT" in lines
    assert {line for line in lines if line and not line.startswith(("#", "@"))} == {row["source_url"] for row in records}
    assert "file:///" not in explicit


def test_local_explicit_requires_complete_verified_archive_matches(records, target):
    verified = {row["filename"]: {"archive_size": row["archive_size"], "sha256": row["sha256"]} for row in records}
    directory = contract.HPC_TOOL + "/archives"
    explicit = contract.local_explicit(records, target, directory, verified)
    assert "@EXPLICIT" in explicit.splitlines()
    assert {line for line in explicit.splitlines() if line and not line.startswith(("#", "@"))} == {
        "file://" + directory + "/" + row["filename"] for row in records
    }
    assert "https://" not in explicit
    for mode in ("missing", "size", "sha", "extra"):
        altered = deepcopy(verified)
        filename = records[0]["filename"]
        if mode == "missing": del altered[filename]
        elif mode == "size": altered[filename]["archive_size"] += 1
        elif mode == "sha": altered[filename]["sha256"] = "f" * 64
        else: altered["unexpected.conda"] = {"archive_size": 1, "sha256": "e" * 64}
        with pytest.raises(ValueError):
            contract.local_explicit(records, target, directory, altered)


def test_command_bundle_keeps_original_plan_commands(plan):
    home = "/toy/gpu2-home"
    bundle = contract.command_bundle(plan, home, "3.10.0", {})
    root = home + "/" + plan["gpu2"]["tool_root_relative_to_authenticated_home"]
    assert bundle["resolve_argv"][-3:] == plan["software_contract"]["specifications"]
    assert "--dry-run" in bundle["resolve_argv"] and "--json" in bundle["resolve_argv"]
    assert "--download-only" in bundle["download_argv"] and "--dry-run" not in bundle["download_argv"]
    assert bundle["download_argv"][-2:] == ["--file", root + "/source_explicit.txt"]
    assert "--offline" in bundle["install_argv"]
    assert bundle["install_argv"][-2:] == ["--file", plan["hpc"]["tool_root"] + "/local_explicit.txt"]
    for key in ("resolve_argv", "download_argv", "install_argv"):
        assert "--no-rc" in bundle[key] and "--copy" in bundle[key]


def test_environment_isolation_does_not_export_credentials_or_target_overrides(plan):
    inherited = {name: "/borrowed-or-transient" for name in plan["environment_cleanup"]}
    inherited.update(CONDA_OVERRIDE_GLIBC="2.40", CONDA_OVERRIDE_ARCHSPEC="x86_64_v4", CONDA_OVERRIDE_CUDA="12", CONDA_OVERRIDE_LINUX="9.0")
    bundle = contract.command_bundle(plan, "/toy/gpu2-home", "3.10.0", inherited)
    for environment in (bundle["gpu2_environment"], bundle["hpc_environment"]):
        assert not set(plan["environment_cleanup"]) & set(environment)
    assert bundle["gpu2_environment"]["CONDA_OVERRIDE_GLIBC"] == "2.17"
    assert bundle["gpu2_environment"]["CONDA_OVERRIDE_CUDA"] == ""
    assert bundle["gpu2_environment"]["CONDA_OVERRIDE_ARCHSPEC"] == "x86_64"
    assert bundle["gpu2_environment"]["CONDA_OVERRIDE_LINUX"] == "3.10.0"
    assert not any(key.startswith("CONDA_OVERRIDE_") for key in bundle["hpc_environment"])
    for environment, root in ((bundle["gpu2_environment"], "/toy/gpu2-home/" + plan["gpu2"]["tool_root_relative_to_authenticated_home"]),
                              (bundle["hpc_environment"], plan["hpc"]["tool_root"])):
        for key in ("MAMBA_ROOT_PREFIX", "CONDA_PKGS_DIRS", "CONDA_ENVS_PATH", "XDG_CACHE_HOME", "TMPDIR"):
            assert environment[key].startswith(root + "/")


def test_changed_plan_settings_stop_command_preparation(plan):
    for section, field, value in (("software_contract", "glibc_target", "2.28"),
                                  ("software_contract", "specifications", ["numpy=2.4.3"]),
                                  ("hpc", "node", "node005")):
        altered = deepcopy(plan)
        altered[section][field] = value
        with pytest.raises(ValueError):
            contract.command_bundle(altered, "/toy/gpu2-home", "3.10.0", {})


def test_installed_identity_requires_exact_complete_closure(records, target):
    installed = [{key: row[key] for key in ("name", "version", "build", "subdir")} for row in records]
    assert contract.installed_identity_matches(records, target, installed) is True
    for mode in ("missing", "build", "extra"):
        altered = deepcopy(installed)
        if mode == "missing": altered.pop()
        elif mode == "build": altered[-1]["build"] = "py313other_0"
        else: altered.append(dict(name="unexpected", version="1", build="0", subdir="noarch"))
        with pytest.raises(ValueError):
            contract.installed_identity_matches(records, target, altered)


def test_command_preparation_explicitly_grants_no_execution_or_runtime_acceptance(plan):
    report = contract.command_bundle(plan, "/toy/gpu2-home", "3.10.0", {})
    assert report["state"] == "PREPARATION_ONLY_NOT_AUTHORIZED_NOT_EXECUTED"
    assert report["execution_entry_status"] == "NOT_IMPLEMENTED"
    assert report["native_matchspec_target_binding_status"] == "NOT_IMPLEMENTED"
    assert report["write_performed"] is False
    assert report["scientific_computation_performed"] is False
    assert report["runtime_verified"] is False
    assert report["dry_run_is_read_only"] is False


def native_solution(records):
    rename = {"filename": "fn", "source_url": "url", "archive_size": "size"}
    linked = [{rename.get(key, key): deepcopy(value) for key, value in row.items()} for row in records]
    return dict(success=True, dry_run=True, actions={"LINK": linked, "FETCH": linked[:1], "UNLINK": []})


def test_native_link_keeps_complete_closure_when_fetch_is_a_cache_subset(records, target):
    solution = native_solution(records)
    normalized = contract.native_link_records(solution, target)
    assert {row["name"] for row in normalized} == {row["name"] for row in records}
    assert len(normalized) == 3 and len(solution["actions"]["FETCH"]) == 1
    assert normalized == contract.validate_closure(records, target)
    assert solution["actions"]["LINK"][0]["fn"] == records[0]["filename"]


def test_native_missing_sha_stops_without_inference_or_resolution(records, target):
    solution = native_solution(records)
    del solution["actions"]["LINK"][-1]["sha256"]
    with pytest.raises(ValueError, match="incomplete"):
        contract.native_link_records(solution, target)
    assert "sha256" not in solution["actions"]["LINK"][-1]


def test_native_failed_or_existing_prefix_unlink_transaction_rejects(records, target):
    for mode in ("failed", "not-dry-run", "unlink"):
        solution = native_solution(records)
        if mode == "failed": solution["success"] = False
        elif mode == "not-dry-run": solution["dry_run"] = False
        else: solution["actions"]["UNLINK"] = [deepcopy(solution["actions"]["LINK"][0])]
        with pytest.raises(ValueError):
            contract.native_link_records(solution, target)
