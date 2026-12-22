"""Reconcile software metadata; --transfer copies frozen archives GPU2 -> HPC once.

Archive bodies use a pinned SFTP connection made on GPU2, never the workstation.
This phase neither extracts packages nor installs or verifies a runtime.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import inspect
import json
import os
from pathlib import Path
import platform
import shlex
import shutil
import socket
import sys
import time
import types

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as pinned_transport
import download_stage2_pems_l1_selector_offline_packages_20261006_via_gpu2 as download
import prepare_stage2_pems_l1_selector_offline_software_20261006_via_gpu2 as prepared
import stage2_pems_l1_selector_offline_runtime_contract_20261002 as contract

LOCAL_ROOT = Path(__file__).resolve().parents[2]
PLAN_REL = download.PLAN_REL
PHASE_ID = "scomp-selector-offline-transfer-20261006-r1"
LOCAL_INTENT_REL = "logs/stage2_pems_l1_selector_offline_transfer_20261006_r1_intent.json"
LOCAL_RECEIPT_REL = "logs/stage2_pems_l1_selector_offline_transfer_20261006_r1_receipt.json"
LOCAL_TERMINAL_COPIES_REL = "logs/stage2_pems_l1_selector_offline_transfer_terminal_20261006_r1"
DOWNLOAD_COPIES_REL = "logs/stage2_pems_l1_selector_offline_download_terminal_20261006_r1"
DOWNLOAD_NAMES = ("download_intent.json", "download_receipt.json", "archive_inventory.json")
BOOTSTRAP_NAME = "micromamba-2.9.0-0.tar.bz2"
BOOTSTRAP_BYTES = 6988090
Session = pinned_transport.Session


def load_local_download(context):
    directory = LOCAL_ROOT / DOWNLOAD_COPIES_REL
    manifest = json.loads(download.read_small(directory / "copy_manifest.json"))
    items = manifest.get("files", [])
    if (manifest.get("copied_byte_verification") != "MATCHED_REMOTE_BYTE_COUNTS_AND_SHA256"
            or manifest.get("file_count") != 3 or len(items) != 3
            or {item["name"] for item in items} != set(DOWNLOAD_NAMES)
            or manifest.get("total_bytes") != sum(item["size"] for item in items)):
        raise ValueError("copied successful download manifest differs")
    bindings, payloads = {}, {}
    for item in items:
        body = download.read_small(directory / item["name"])
        if len(body) != item["size"] or hashlib.sha256(body).hexdigest() != item["sha256"]:
            raise ValueError("copied download metadata bytes differ: " + item["name"])
        bindings[item["name"]] = dict(size=len(body), sha256=item["sha256"])
        payloads[item["name"]] = json.loads(body)
    download.verify_archive_inventory(payloads["archive_inventory.json"], context)
    expected = download.phase_identity(context)
    for name, state in (("download_intent.json", "DOWNLOAD_STARTED"),
                        ("download_receipt.json", "GPU2_DOWNLOAD_ARCHIVES_VERIFIED")):
        payload = payloads[name]
        if payload.get("state") != state or any(payload.get(key) != value for key, value in expected.items()):
            raise ValueError("copied download terminal identity differs")
    if payloads["download_receipt.json"].get("dependency_archives_downloaded") is not True:
        raise ValueError("copied download receipt does not verify actual archives")
    return bindings


def transfer_identity(context, plan):
    return dict(phase_id=PHASE_ID, source_tool_root=context["tool_root"],
        tool_root=plan["hpc"]["tool_root"], archive_directory=plan["hpc"]["archive_directory"],
        runtime_prefix=plan["hpc"]["runtime_prefix"], target=context["target"],
        source_bindings=context["source_bindings"], download_bindings=context["download_bindings"],
        package_count=len(context["packages"]), archive_total_bytes=context["archive_total_bytes"],
        bootstrap=dict(filename=BOOTSTRAP_NAME, archive_size=BOOTSTRAP_BYTES,
                       sha256=prepared.MICROMAMBA_SHA256),
        automatic_retry_forbidden=True, dependency_archives_downloaded=True,
        hpc_runtime_installed=False, scientific_computation_performed=False, runtime_verified=False)


def source_state(request):
    import pwd
    context, report = download.read_remote_state(request)
    if report["state"] != "GPU2_FROZEN_ARCHIVES_READY" or len(context["packages"]) != 31:
        raise ValueError("the complete successful 31-package GPU2 download is required")
    tool = Path(context["tool_root"])
    context["download_bindings"] = {}
    for name in DOWNLOAD_NAMES:
        body = download.read_small(tool / name)
        context["download_bindings"][name] = dict(size=len(body), sha256=hashlib.sha256(body).hexdigest())
    if request.get("download_bindings") is not None and request["download_bindings"] != context["download_bindings"]:
        raise ValueError("successful GPU2 download metadata changed after reconciliation")
    if (tool / BOOTSTRAP_NAME).stat().st_size != BOOTSTRAP_BYTES:
        raise ValueError("retained pinned bootstrap archive size differs")
    # Import only: availability has not previously been established on GPU2.
    version = pinned_transport.paramiko.__version__
    return context, dict(state="GPU2_TRANSFER_SOURCE_READY", download_bindings=context["download_bindings"],
        paramiko_version=version, package_count=31, source_archive_sizes_verified=True,
        write_performed=False, scientific_computation_performed=False)


def expected_files(context):
    files = [(name, name, value["size"], value["sha256"])
             for bindings in (context["source_bindings"], context["download_bindings"])
             for name, value in bindings.items()]
    files.append((BOOTSTRAP_NAME, BOOTSTRAP_NAME, BOOTSTRAP_BYTES, prepared.MICROMAMBA_SHA256))
    files.extend((download.cache_archive_relative_path(item), "archives/" + item["filename"],
                  item["archive_size"], item["sha256"]) for item in context["packages"])
    return files


def hpc_identity():
    import pwd
    account = pwd.getpwuid(os.getuid())
    if (os.getuid(), os.getgid(), account.pw_name, str(Path.home()), account.pw_dir) != (
            1004, 1008, "zhengliang01", "/home/zhengliang01", "/home/zhengliang01"):
        raise ValueError("HPC transfer account/home differs")


def verify_transfer_inventory(inventory, context, plan):
    identity = transfer_identity(context, plan)
    records = [dict(item, archive_relative_path="archives/" + item["filename"])
               for item in context["packages"]]
    if (inventory.get("state") != "HPC_FROZEN_ARCHIVES_READY"
            or any(inventory.get(key) != value for key, value in identity.items())
            or inventory.get("archives") != records or inventory.get("software_transferred") is not True
            or inventory.get("inventory_published_last") is not True):
        raise ValueError("HPC inventory differs from the complete frozen transfer")


def hpc_state(request):
    hpc_identity()
    context, plan = request["context"], request["plan"]
    tool = Path(plan["hpc"]["tool_root"])
    identity = transfer_identity(context, plan)
    if tool.exists():
        inventory_path = tool / "transfer_inventory.json"
        if not inventory_path.is_file():
            state = "UNKNOWN_TRANSFER_OUTCOME"
            receipt_path = tool / "transfer_receipt.json"
            if receipt_path.is_file():
                receipt = json.loads(download.read_small(receipt_path))
                if receipt.get("state") == "GPU2_TO_HPC_TRANSFER_FAILED" and all(
                        receipt.get(key) == value for key, value in identity.items()):
                    state = "GPU2_TO_HPC_TRANSFER_FAILED"
            return dict(identity, state=state, write_performed=False,
                        software_transferred=False, occupied=str(tool))
        inventory = json.loads(download.read_small(inventory_path))
        verify_transfer_inventory(inventory, context, plan)
        for name, state in (("transfer_intent.json", "TRANSFER_STARTED"),
                            ("transfer_receipt.json", "HPC_TRANSFER_ARCHIVES_VERIFIED")):
            payload = json.loads(download.read_small(tool / name))
            if payload.get("state") != state or any(payload.get(key) != value for key, value in identity.items()):
                raise ValueError("HPC transfer terminal evidence differs")
        for _source, relative, size, _digest in expected_files(context):
            if (tool / relative).stat().st_size != size:
                raise ValueError("retained HPC transfer file is missing or resized: " + relative)
            if relative in context["source_bindings"] or relative in context["download_bindings"]:
                if hashlib.sha256(download.read_small(tool / relative)).hexdigest() != _digest:
                    raise ValueError("retained HPC software metadata bytes differ: " + relative)
        verified = {item["filename"]: {key: item[key] for key in ("archive_size", "sha256")}
                    for item in context["packages"]}
        if download.read_small(tool / "local_explicit.txt").decode() != contract.local_explicit(
                context["packages"], context["target"], plan["hpc"]["archive_directory"], verified):
            raise ValueError("HPC offline explicit input differs")
        return dict(identity, state="HPC_FROZEN_ARCHIVES_READY", write_performed=False,
                    software_transferred=True, inventory=str(inventory_path))
    if Path(plan["hpc"]["runtime_prefix"]).exists():
        raise FileExistsError("dedicated runtime prefix already exists; transfer refused")
    free = shutil.disk_usage(tool.parent).free
    required = max(1024 ** 3, (context["archive_total_bytes"] + BOOTSTRAP_BYTES) * 2)
    return dict(identity, state="READ_ONLY_TRANSFER_READY" if free >= required else "WAITING_FOR_HPC_SOFTWARE_SPACE",
                free_bytes=free, required_free_bytes=required, write_performed=False, software_transferred=False)


def hpc_claim(request):
    report = hpc_state(request)
    if report["state"] != "READ_ONLY_TRANSFER_READY":
        raise FileExistsError("HPC path/attempt or available space forbids a new transfer")
    tool = Path(request["plan"]["hpc"]["tool_root"])
    tool.mkdir(exist_ok=False)
    download.exclusive_json(tool / "transfer_intent.json",
        dict(transfer_identity(request["context"], request["plan"]), state="TRANSFER_STARTED",
             software_transferred=False, started_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())))
    (tool / "archives").mkdir(exist_ok=False)
    return dict(state="TRANSFER_CLAIMED")


def hpc_finish(request):
    hpc_identity()
    context, plan = request["context"], request["plan"]
    tool = Path(plan["hpc"]["tool_root"])
    identity = transfer_identity(context, plan)
    intent = json.loads(download.read_small(tool / "transfer_intent.json"))
    if intent.get("state") != "TRANSFER_STARTED" or any(intent.get(key) != value for key, value in identity.items()):
        raise ValueError("HPC exclusive transfer intent differs")
    verified = {}
    for _source, relative, size, expected in expected_files(context):
        path = tool / relative
        if path.stat().st_size != size:
            raise ValueError("transferred size differs: " + relative)
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != expected:
            raise ValueError("transferred SHA256 differs: " + relative)
        if relative.startswith("archives/"):
            verified[path.name] = dict(archive_size=size, sha256=expected)
    explicit = contract.local_explicit(context["packages"], context["target"], plan["hpc"]["archive_directory"], verified)
    with (tool / "local_explicit.txt").open("x", encoding="utf-8") as stream:
        stream.write(explicit); stream.flush(); os.fsync(stream.fileno())
    receipt = dict(identity, state="HPC_TRANSFER_ARCHIVES_VERIFIED", software_transferred=True)
    inventory = dict(identity, state="HPC_FROZEN_ARCHIVES_READY", software_transferred=True,
        archives=[dict(item, archive_relative_path="archives/" + item["filename"]) for item in context["packages"]],
        inventory_published_last=True)
    verify_transfer_inventory(inventory, context, plan)
    download.exclusive_json(tool / "transfer_receipt.json", receipt)
    download.exclusive_json(tool / "transfer_inventory.json", inventory)
    return dict(receipt, state="HPC_FROZEN_ARCHIVES_READY", inventory=str(tool / "transfer_inventory.json"))


def hpc_failure(request):
    hpc_identity()
    tool = Path(request["plan"]["hpc"]["tool_root"])
    if (tool / "transfer_intent.json").is_file() and not (tool / "transfer_receipt.json").exists():
        download.exclusive_json(tool / "transfer_receipt.json", dict(
            transfer_identity(request["context"], request["plan"]), state="GPU2_TO_HPC_TRANSFER_FAILED",
            software_transferred=False, phase=request["phase"], error=request["error"]))
    return dict(state="GPU2_TO_HPC_TRANSFER_FAILED", automatic_retry_forbidden=True)


def hpc_command(source, request, helpers, pure):
    return shlex.join([pinned_transport.REMOTE_PYTHON, "-B", "-c", source, json.dumps(request), helpers, pure])


def run_hpc(client, command):
    stdin, stdout, stderr = client.exec_command(command, timeout=180)
    stdin.close()
    output, error = stdout.read().decode(), stderr.read().decode()
    if stdout.channel.recv_exit_status():
        raise RuntimeError("HPC transfer step failed: " + (output or error)[-1600:])
    return json.loads(output.splitlines()[-1])


def execute_transfer(request, context, hpc_source, helpers, pure):
    password = os.environ.pop("HPC_PASSWORD")
    client = pinned_transport.connect_pinned_client(*pinned_transport.HPC[:3], password, label="hpc")
    del password
    claimed, phase = False, "exclusive_hpc_claim"
    hpc_request = dict(request, context=context)
    try:
        client.get_transport().set_keepalive(30)
        run_hpc(client, hpc_command(hpc_source, dict(hpc_request, action="claim"), helpers, pure))
        claimed = True
        phase = "direct_pinned_sftp"
        sftp = client.open_sftp()
        try:
            sftp.get_channel().settimeout(120)
            source_tool, target_tool = Path(context["tool_root"]), request["plan"]["hpc"]["tool_root"]
            for relative, destination, size, expected in expected_files(context):
                source = source_tool / relative
                if source.stat().st_size != size:
                    raise ValueError("GPU2 source size changed: " + relative)
                digest = hashlib.sha256()
                with source.open("rb") as inp, sftp.open(target_tool + "/" + destination, "wx") as out:
                    for chunk in iter(lambda: inp.read(1024 * 1024), b""):
                        digest.update(chunk); out.write(chunk)
                if digest.hexdigest() != expected:
                    raise ValueError("GPU2 source SHA256 changed: " + relative)
        finally:
            sftp.close()
        phase = "hpc_frozen_archive_verification"
        return run_hpc(client, hpc_command(hpc_source, dict(hpc_request, action="finish"), helpers, pure))
    except Exception as exc:
        if claimed:
            try:
                run_hpc(client, hpc_command(hpc_source, dict(hpc_request, action="failure", phase=phase, error=str(exc)), helpers, pure))
            except Exception:
                pass
        return dict(transfer_identity(context, request["plan"]), state="GPU2_TO_HPC_TRANSFER_FAILED" if claimed else "UNKNOWN_TRANSFER_OUTCOME",
                    software_transferred=False, phase=phase, error=str(exc))
    finally:
        client.close()


def helper_source():
    functions = (download.read_small, download.validate_prepared_inputs, download.cache_archive_relative_path,
        download.minimum_free_bytes, download.phase_identity, download.verify_archive_inventory,
        download.read_remote_state, download.reconcile_download_state, download.exclusive_json)
    return ("import hashlib,json,os,platform,pwd,shutil,socket,time\nfrom pathlib import Path\n"
        + f"SOURCE_NAMES={download.SOURCE_NAMES!r}\nPHASE_NAMES={download.PHASE_NAMES!r}\nPHASE_ID={download.PHASE_ID!r}\n"
        + "\n".join(inspect.getsource(function) for function in functions))


def transport_source():
    return ("from __future__ import annotations\nimport hashlib,paramiko\n"
        + f"EXPECTED_TRANSPORT_HOST_KEY_SHA256={pinned_transport.EXPECTED_TRANSPORT_HOST_KEY_SHA256!r}\n"
        + f"EXPECTED_TRANSPORT_HOST_KEY_TYPE={pinned_transport.EXPECTED_TRANSPORT_HOST_KEY_TYPE!r}\n"
        + f"HPC={pinned_transport.HPC!r}\nREMOTE_PYTHON={pinned_transport.REMOTE_PYTHON!r}\n"
        + "\n".join(inspect.getsource(item) for item in (pinned_transport.SafetyError,
                    pinned_transport.PinnedHostKeyPolicy, pinned_transport.connect_pinned_client)))


def remote_source(hpc=False):
    functions = (transfer_identity, expected_files, hpc_identity, verify_transfer_inventory, hpc_state,
                 hpc_claim, hpc_finish, hpc_failure) if hpc else (
                 transfer_identity, expected_files, source_state, hpc_command, run_hpc, execute_transfer)
    imports = "import hashlib,json,os,platform,pwd,shlex,shutil,socket,sys,time,types\nfrom pathlib import Path\n"
    constants = f"PHASE_ID={PHASE_ID!r}\nDOWNLOAD_NAMES={DOWNLOAD_NAMES!r}\nBOOTSTRAP_NAME={BOOTSTRAP_NAME!r}\nBOOTSTRAP_BYTES={BOOTSTRAP_BYTES!r}\n"
    driver = '''
try:
    request=json.loads(sys.argv[1]); pure={}; exec(compile(sys.argv[3],'<offline-contract>','exec'),pure)
    contract=types.SimpleNamespace(**pure)
    prep={}; exec(compile(request['native_target_source'],'<native-target>','exec'),prep)
    prepared=types.SimpleNamespace(**prep,MICROMAMBA_SHA256=request['bootstrap_sha256'])
    ds=dict(contract=contract,prepared=prepared); exec(compile(sys.argv[2],'<download-reader>','exec'),ds)
    download=types.SimpleNamespace(**ds)
'''
    if hpc:
        driver += "    action=request.get('action','observe'); report={'observe':hpc_state,'claim':hpc_claim,'finish':hpc_finish,'failure':hpc_failure}[action](request)\n"
    else:
        driver += '''    ts={}; exec(compile(sys.argv[4],'<pinned-transport>','exec'),ts); pinned_transport=types.SimpleNamespace(**ts)
    context,report=source_state(request)
    if request.get('execute'):
        frame=json.loads(sys.stdin.readline()); os.environ['HPC_PASSWORD']=frame['HPC_PASSWORD']; del frame
        report=execute_transfer(request,context,sys.argv[5],sys.argv[2],sys.argv[3])
'''
    driver += '''    print(json.dumps(report,sort_keys=True),flush=True)
except Exception as exc:
    os.environ.pop('HPC_PASSWORD',None)
    print(json.dumps(dict(state='BLOCKED',error=str(exc),automatic_retry_forbidden=True,
        scientific_computation_performed=False,runtime_verified=False),sort_keys=True),flush=True)
    raise SystemExit(20)
'''
    return imports + constants + "\n".join(inspect.getsource(function) for function in functions) + driver


def gateway_call(session, command, timeout, password=None):
    stdin, stdout, stderr = session.gateway.exec_command(command, timeout=timeout)
    if password is not None:
        stdin.write(json.dumps({"HPC_PASSWORD": password}) + "\n"); stdin.flush()
    stdin.close()
    return pinned_transport.Result(pinned_transport.channel_text(stdout.read(), "GPU2 stdout"),
        pinned_transport.channel_text(stderr.read(), "GPU2 stderr"), stdout.channel.recv_exit_status())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transfer", action="store_true")
    args = parser.parse_args(argv)
    attempted = False
    try:
        plan = json.loads((LOCAL_ROOT / PLAN_REL).read_text(encoding="utf-8"))
        context = download.load_local_preparation(plan)
        if len(context["packages"]) != 31:
            raise ValueError("the frozen 31-package closure is required")
        context["download_bindings"] = load_local_download(context)
        helpers = helper_source()
        pure = (LOCAL_ROOT / "scripts/revision/stage2_pems_l1_selector_offline_runtime_contract_20261002.py").read_text(encoding="utf-8")
        request = dict(plan=plan, source_bindings=context["source_bindings"], tool_root=context["tool_root"],
            download_bindings=context["download_bindings"],
            native_target_source=inspect.getsource(prepared.validate_native_target),
            bootstrap_sha256=prepared.MICROMAMBA_SHA256, execute=False)
        gpu_source, hpc_source = remote_source(), remote_source(True)
        with Session() as session:
            source = gateway_call(session, prepared.gpu_command(gpu_source, json.dumps(request), helpers, pure, transport_source()), 60).require("GPU2 frozen transfer source")
            gpu_report = json.loads(source.stdout.splitlines()[-1])
            context["download_bindings"] = gpu_report["download_bindings"]
            request.update(context=context, download_bindings=context["download_bindings"])
            target = session.login(hpc_command(hpc_source, request, helpers, pure)).require("HPC transfer reconciliation")
            report = json.loads(target.stdout.splitlines()[-1])
            report["gpu2_paramiko_version"] = gpu_report["paramiko_version"]
            intent, receipt = LOCAL_ROOT / LOCAL_INTENT_REL, LOCAL_ROOT / LOCAL_RECEIPT_REL
            prior = intent.exists() or receipt.exists()
            if prior and report["state"] == "READ_ONLY_TRANSFER_READY":
                report.update(state="UNKNOWN_TRANSFER_OUTCOME", local_dispatch_evidence_exists=True)
            if not args.transfer:
                print(json.dumps(report, sort_keys=True))
                return 0 if report["state"] in ("READ_ONLY_TRANSFER_READY", "HPC_FROZEN_ARCHIVES_READY") else 2
            if prior or report["state"] != "READ_ONLY_TRANSFER_READY":
                print(json.dumps(report, sort_keys=True)); return 2
            download.exclusive_json(intent, dict(transfer_identity(context, plan), state="TRANSFER_DISPATCH_STARTED", software_transferred=False))
            attempted = True
            reply = gateway_call(session, prepared.gpu_command(gpu_source, json.dumps(dict(request, execute=True)),
                helpers, pure, transport_source(), hpc_source), 1500,
                password=pinned_transport.env_secret(pinned_transport.HPC[3]))
            report = json.loads(reply.stdout.splitlines()[-1])
            download.exclusive_json(receipt, report)
            print(json.dumps(report, sort_keys=True))
            return 0 if reply.returncode == 0 and report["state"] == "HPC_FROZEN_ARCHIVES_READY" else 2
    except Exception as exc:
        report = dict(state="UNKNOWN_TRANSFER_OUTCOME" if attempted else "BLOCKED", error=str(exc),
            automatic_retry_forbidden=attempted or isinstance(exc, FileExistsError),
            scientific_computation_performed=False, runtime_verified=False)
        if attempted and not (LOCAL_ROOT / LOCAL_RECEIPT_REL).exists():
            download.exclusive_json(LOCAL_ROOT / LOCAL_RECEIPT_REL, report)
        print(json.dumps(report, sort_keys=True)); return 2


if __name__ == "__main__":
    raise SystemExit(main())
