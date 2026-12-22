"""Reconcile by default; --download fetches the already frozen GPU2 closure once.

Only original-URL explicit download-only is executed. Micromamba writes and
extracts its private cache and may create prefix metadata; this is not runtime
installation, server transfer, or scientific execution.
"""

from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as pinned_transport
import prepare_stage2_pems_l1_selector_offline_software_20261006_via_gpu2 as prepared
import stage2_pems_l1_selector_offline_runtime_contract_20261002 as contract

LOCAL_ROOT = Path(__file__).resolve().parents[2]
PLAN_REL = prepared.PLAN_REL
COPIES_REL = "logs/stage2_pems_l1_selector_offline_prepare_20261006_r1"
LOCAL_INTENT_REL = "logs/stage2_pems_l1_selector_offline_download_20261006_r1_intent.json"
LOCAL_RECEIPT_REL = "logs/stage2_pems_l1_selector_offline_download_20261006_r1_receipt.json"
SOURCE_NAMES = ("prepare_intent.json", "prepare_receipt.json", "closure.json",
                "source_explicit.txt", "native_target.json")
PHASE_NAMES = ("download_intent.json", "download_receipt.json", "archive_inventory.json",
               "download.stdout.log", "download.stderr.log", "download-prefix")
PHASE_ID = "scomp-selector-offline-download-20261006-r1"
Session = pinned_transport.Session


def read_small(path):
    if not 0 < path.stat().st_size <= 65536:
        raise ValueError("software metadata is missing or larger than 64KiB: " + str(path))
    return path.read_bytes()


def validate_prepared_inputs(plan, inputs):
    intent, receipt, closure = (inputs[name] for name in SOURCE_NAMES[:3])
    gpu, target = intent["gpu2_identity"], closure["target"]
    if (intent["state"] != "PREPARATION_STARTED"
            or receipt["state"] != "TARGET_BOUND_NATIVE_CLOSURE_PREPARED"
            or receipt.get("native_solver_target_bound") is not True
            or receipt.get("native_resolution_success") is not True
            or intent["observed_target"] != target or receipt["observed_target"] != target
            or gpu["host"] != plan["gpu2"]["hostname"] or gpu["user"] != "erzhu419"
            or gpu["uid"] != 1000 or gpu["gid"] != 1000
            or gpu["home"] != gpu["account_home"]
            or gpu["system"] != "Linux" or gpu["machine"] != "x86_64"):
        raise ValueError("successful first-phase target/account identity differs")
    for original in (intent, receipt):
        if any(original.get(key) is not False for key in
               ("dependency_archives_downloaded", "software_transferred", "hpc_runtime_installed",
                "scientific_computation_performed", "runtime_verified")):
            raise ValueError("first phase has an unsupported later-phase state")
    bundle = contract.command_bundle(plan, gpu["home"], target["linux_release"], {})
    tool = bundle["gpu2_tool_root"]
    packages = contract.validate_closure(closure["packages"], target)
    prepared.validate_native_target(inputs["native_target.json"], target, tool)
    if (receipt["native_target"] != inputs["native_target.json"]
            or receipt["resolve_argv"] != bundle["resolve_argv"]
            or intent["tool_root"] != tool or receipt["tool_root"] != tool
            or receipt["closure"] != tool + "/closure.json"
            or receipt["package_count"] != len(packages)
            or inputs["source_explicit.txt"] != contract.source_explicit(packages, target)):
        raise ValueError("frozen native closure/source-explicit identity differs")
    return dict(gpu2_identity=gpu, tool_root=tool, target=target, packages=list(packages),
                download_argv=bundle["download_argv"],
                archive_total_bytes=sum(item["archive_size"] for item in packages))


def load_local_preparation(plan):
    directory = LOCAL_ROOT / COPIES_REL
    manifest = json.loads(read_small(directory / "copy_manifest.json"))
    items = manifest.get("files", [])
    if (manifest.get("copied_byte_verification") != "MATCHED_REMOTE_BYTE_COUNTS_AND_SHA256"
            or manifest.get("file_count") != len(SOURCE_NAMES) or len(items) != len(SOURCE_NAMES)
            or {item["name"] for item in items} != set(SOURCE_NAMES)
            or manifest.get("total_bytes") != sum(item["size"] for item in items)):
        raise ValueError("first-phase copied-byte manifest differs")
    bindings, inputs = {}, {}
    for item in items:
        name = item["name"]
        body = read_small(directory / name)
        if len(body) != item["size"] or hashlib.sha256(body).hexdigest() != item["sha256"]:
            raise ValueError("copied first-phase bytes differ: " + name)
        bindings[name] = dict(size=len(body), sha256=item["sha256"])
        inputs[name] = body.decode("utf-8") if name.endswith(".txt") else json.loads(body)
    context = validate_prepared_inputs(plan, inputs)
    context["source_bindings"] = bindings
    return context


def cache_archive_relative_path(package):
    # micromamba 2.9.0 package_cache.cpp prefers the original URL directory.
    return "root/pkgs/https/conda.anaconda.org/conda-forge/" + package["subdir"] + "/" + package["filename"]


def minimum_free_bytes(context):
    # Space for archives, private extraction and metadata, not a Slurm allocation.
    return max(1024 ** 3, context["archive_total_bytes"] * 8)


def phase_identity(context):
    return dict(phase_id=PHASE_ID, tool_root=context["tool_root"], target=context["target"],
                source_bindings=context["source_bindings"], download_argv=context["download_argv"],
                package_count=len(context["packages"]), archive_total_bytes=context["archive_total_bytes"],
                automatic_retry_forbidden=True, software_transferred=False,
                hpc_runtime_installed=False, scientific_computation_performed=False, runtime_verified=False)


def verify_archive_inventory(inventory, context):
    expected = phase_identity(context)
    if (inventory.get("state") != "GPU2_FROZEN_ARCHIVES_READY"
            or any(inventory.get(key) != value for key, value in expected.items())
            or inventory.get("inventory_published_last") is not True
            or inventory.get("dependency_archives_downloaded") is not True):
        raise ValueError("download archive inventory identity differs")
    records = inventory.get("archives", [])
    expected_records = [dict({key: item[key] for key in
        ("name", "version", "build", "subdir", "filename", "source_url", "archive_size", "sha256")},
        cache_relative_path=cache_archive_relative_path(item)) for item in context["packages"]]
    if records != expected_records:
        raise ValueError("download archive inventory is not the complete frozen closure")


def read_remote_state(request):
    import pwd
    plan, bindings = request["plan"], request["source_bindings"]
    tool = Path(request["tool_root"])
    inputs = {}
    for name in SOURCE_NAMES:
        body = read_small(tool / name)
        if len(body) != bindings[name]["size"] or hashlib.sha256(body).hexdigest() != bindings[name]["sha256"]:
            raise ValueError("remote first-phase bytes differ: " + name)
        inputs[name] = body.decode("utf-8") if name.endswith(".txt") else json.loads(body)
    context = validate_prepared_inputs(plan, inputs)
    context["source_bindings"] = bindings
    account = pwd.getpwuid(os.getuid())
    identity = dict(host=socket.gethostname().split(".", 1)[0], user=account.pw_name,
                    uid=os.getuid(), gid=os.getgid(), home=str(Path.home()), account_home=account.pw_dir,
                    system=platform.system(), machine=platform.machine())
    if identity != context["gpu2_identity"] or str(tool) != context["tool_root"]:
        raise ValueError("GPU2 pinned account/tool identity changed")
    return context, reconcile_download_state(context, tool, shutil.disk_usage(tool).free)


def reconcile_download_state(context, tool, free):
    report = dict(phase_identity(context), free_bytes=free, required_free_bytes=minimum_free_bytes(context),
                  write_performed=False, package_resolution_performed=False)
    intent_path, receipt_path, inventory_path = (tool / name for name in PHASE_NAMES[:3])
    expected = phase_identity(context)
    if inventory_path.exists():
        inventory = json.loads(read_small(inventory_path))
        verify_archive_inventory(inventory, context)
        if not intent_path.is_file() or not receipt_path.is_file():
            raise ValueError("download inventory lacks its one-shot intent/receipt")
        intent, receipt = (json.loads(read_small(path)) for path in (intent_path, receipt_path))
        if (intent.get("state") != "DOWNLOAD_STARTED"
                or receipt.get("state") != "GPU2_DOWNLOAD_ARCHIVES_VERIFIED"
                or receipt.get("dependency_archives_downloaded") is not True
                or any(payload.get(key) != value for payload in (intent, receipt)
                       for key, value in expected.items())):
            raise ValueError("download terminal intent/receipt differs")
        if any((tool / item["cache_relative_path"]).stat().st_size != item["archive_size"]
               for item in inventory["archives"]):
            raise ValueError("a retained download archive is absent or its size changed")
        return dict(report, state="GPU2_FROZEN_ARCHIVES_READY", inventory=str(inventory_path))
    occupied = [name for name in PHASE_NAMES if (tool / name).exists()]
    if occupied:
        state = "UNKNOWN_DOWNLOAD_OUTCOME"
        if receipt_path.is_file():
            receipt = json.loads(read_small(receipt_path))
            if (receipt.get("state") == "GPU2_DOWNLOAD_FAILED"
                    and all(receipt.get(key) == value for key, value in expected.items())):
                state = "GPU2_DOWNLOAD_FAILED"
        return dict(report, state=state, occupied=occupied)
    existing_packages = []
    for item in context["packages"]:
        archive = tool / cache_archive_relative_path(item)
        stem = item["filename"][:-6] if item["filename"].endswith(".conda") else item["filename"][:-8]
        if archive.exists() or (archive.parent / stem).exists():
            existing_packages.append(item["filename"])
    if existing_packages:
        return dict(report, state="UNKNOWN_DOWNLOAD_OUTCOME", existing_packages=existing_packages)
    if free < minimum_free_bytes(context):
        return dict(report, state="WAITING_FOR_GPU2_SOFTWARE_SPACE")
    return dict(report, state="READ_ONLY_DOWNLOAD_READY")


def exclusive_json(path, payload):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def execute_download(context, inherited_environment):
    tool = Path(context["tool_root"])
    receipt = phase_identity(context)
    created, phase = False, "exclusive_intent"
    try:
        exclusive_json(tool / "download_intent.json", dict(receipt, state="DOWNLOAD_STARTED",
                       started_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())))
        created = True
        environment = contract._environment(inherited_environment, str(tool), None, context["target"])
        environment["MAMBA_PLATFORM"] = "linux-64"
        phase = "explicit_download_only"
        with (tool / "download.stdout.log").open("xb") as stdout, (tool / "download.stderr.log").open("xb") as stderr:
            result = subprocess.run(context["download_argv"], env=environment, cwd=tool,
                                    stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr, timeout=3600)
        if result.returncode:
            raise RuntimeError("explicit download-only failed; exit=" + str(result.returncode) + "; logs retained on GPU2")
        phase = "frozen_archive_verification"
        archives = []
        for item in context["packages"]:
            relative = cache_archive_relative_path(item)
            path = tool / relative
            if path.stat().st_size != item["archive_size"]:
                raise ValueError("frozen archive size differs: " + item["filename"])
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            if digest.hexdigest() != item["sha256"]:
                raise ValueError("frozen archive SHA256 differs: " + item["filename"])
            archives.append(dict({key: item[key] for key in
                ("name", "version", "build", "subdir", "filename", "source_url", "archive_size", "sha256")},
                cache_relative_path=relative))
        receipt.update(state="GPU2_DOWNLOAD_ARCHIVES_VERIFIED", phase=phase,
                       dependency_archives_downloaded=True)
        inventory = dict(phase_identity(context), state="GPU2_FROZEN_ARCHIVES_READY", archives=archives,
                         dependency_archives_downloaded=True, inventory_published_last=True)
        verify_archive_inventory(inventory, context)
        phase = "exclusive_inventory_publication"
        exclusive_json(tool / "download_receipt.json", receipt)
        exclusive_json(tool / "archive_inventory.json", inventory)
        return dict(receipt, state="GPU2_FROZEN_ARCHIVES_READY", inventory=str(tool / "archive_inventory.json"))
    except Exception as exc:
        receipt.update(state="GPU2_DOWNLOAD_FAILED" if created else "BLOCKED", phase=phase, error=str(exc))
        if created and not (tool / "download_receipt.json").exists():
            exclusive_json(tool / "download_receipt.json", receipt)
        return receipt


def remote_source():
    functions = (read_small, validate_prepared_inputs, cache_archive_relative_path, minimum_free_bytes,
                 phase_identity, verify_archive_inventory, read_remote_state, reconcile_download_state,
                 exclusive_json, execute_download)
    imports = "import hashlib,json,os,pathlib,platform,pwd,shutil,socket,subprocess,sys,time,types\nfrom pathlib import Path\n"
    constants = f"SOURCE_NAMES={SOURCE_NAMES!r}\nPHASE_NAMES={PHASE_NAMES!r}\nPHASE_ID={PHASE_ID!r}\n"
    driver = '''
request=json.loads(sys.argv[1]); pure={}; exec(compile(sys.argv[2],'<offline-contract>','exec'),pure)
contract=types.SimpleNamespace(**pure); checks={}; exec(compile(sys.argv[3],'<native-target>','exec'),checks)
prepared=types.SimpleNamespace(**checks)
try:
    context,report=read_remote_state(request)
    if request['execute'] and report['state']=='READ_ONLY_DOWNLOAD_READY':
        report=execute_download(context,os.environ)
    print(json.dumps(report,sort_keys=True),flush=True)
except Exception as exc:
    print(json.dumps(dict(state='BLOCKED',error=str(exc),scientific_computation_performed=False),sort_keys=True),flush=True)
    raise SystemExit(20)
'''
    return imports + constants + "\n".join(inspect.getsource(function) for function in functions) + driver


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args(argv)
    attempted = False
    try:
        plan = json.loads((LOCAL_ROOT / PLAN_REL).read_text(encoding="utf-8"))
        context = load_local_preparation(plan)
        local_intent, local_receipt = LOCAL_ROOT / LOCAL_INTENT_REL, LOCAL_ROOT / LOCAL_RECEIPT_REL
        request = dict(plan=plan, source_bindings=context["source_bindings"], tool_root=context["tool_root"], execute=False)
        pure_source = (LOCAL_ROOT / "scripts/revision/stage2_pems_l1_selector_offline_runtime_contract_20261002.py").read_text(encoding="utf-8")
        source = remote_source()
        def command(execute):
            return prepared.gpu_command(source, json.dumps(dict(request, execute=execute)),
                                        pure_source, inspect.getsource(prepared.validate_native_target))
        with Session() as session:
            reply = prepared.gateway_request(session, command(False), 60).require("GPU2 download reconciliation")
            report = json.loads(reply.stdout.splitlines()[-1])
            prior_local = local_intent.exists() or local_receipt.exists()
            if prior_local and report["state"] == "READ_ONLY_DOWNLOAD_READY":
                report.update(state="UNKNOWN_DOWNLOAD_OUTCOME", local_dispatch_evidence_exists=True)
            if not args.download:
                print(json.dumps(report, sort_keys=True))
                return 0 if report["state"] in ("READ_ONLY_DOWNLOAD_READY", "GPU2_FROZEN_ARCHIVES_READY") else 2
            if prior_local or report["state"] != "READ_ONLY_DOWNLOAD_READY":
                print(json.dumps(dict(report, automatic_retry_forbidden=prior_local or report.get("automatic_retry_forbidden", False)), sort_keys=True))
                return 2
            exclusive_json(local_intent, dict(phase_identity(context), state="DOWNLOAD_DISPATCH_STARTED"))
            attempted = True
            reply = prepared.gateway_request(session, command(True), 3900)
            report = json.loads(reply.stdout.splitlines()[-1])
            exclusive_json(local_receipt, report)
            print(json.dumps(report, sort_keys=True))
            return 0 if reply.returncode == 0 and report["state"] == "GPU2_FROZEN_ARCHIVES_READY" else 2
    except Exception as exc:
        report = dict(state="UNKNOWN_DOWNLOAD_OUTCOME" if attempted else "BLOCKED", error=str(exc),
                      automatic_retry_forbidden=attempted or isinstance(exc, FileExistsError),
                      scientific_computation_performed=False)
        if attempted and not (LOCAL_ROOT / LOCAL_RECEIPT_REL).exists():
            exclusive_json(LOCAL_ROOT / LOCAL_RECEIPT_REL, report)
        print(json.dumps(report, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
