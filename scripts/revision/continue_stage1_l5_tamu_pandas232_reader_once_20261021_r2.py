"""First relay/install from the reconciled original wheel and unattempted site."""
import inspect
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import provision_stage1_l5_tamu_pandas232_reader_once_20261020_r7 as original
import reconcile_stage1_l5_tamu_pandas232_reader_once_20261021_r1 as reconciliation

BASE = original.LOCAL / "logs/stage1_l5_tamu_pandas232_reader_linked_installation_20261021_r2"
QUALIFICATION = original.LOCAL / "logs/stage1_l5_tamu_pandas232_reader_reconciliation_20261021_r1_independent_qualification.json"


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("linked reader request incomplete; no later request/reconnection/replay")
    return json.loads(reply.stdout)


def reconciled_original():
    report_path = Path(str(reconciliation.BASE) + ".report.json")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    qualified = json.loads(QUALIFICATION.read_text(encoding="utf-8"))
    if qualified.get("verdict") != "PASS_EXISTING_WHEEL_AND_UNATTEMPTED_TARGET_ONLY" or qualified.get("report") != str(report_path.relative_to(original.LOCAL)).replace("\\", "/"):
        raise RuntimeError("actual reconciled original wheel/claim independent qualification required")
    if report != reconciliation.qualify(report["gateway"], report["hpc"]):
        raise RuntimeError("actual existing-wheel/unattempted-site report differs")
    gateway = report["gateway"]
    if (gateway.get("path"), gateway.get("gateway_user"), gateway["binding"].get("bytes")) != (
            "/home/erzhu419/scheduleurm_offline_readers/" + original.NAME + "/" + original.WHEEL, "erzhu419", 12349533):
        raise RuntimeError("actual reconciled GPU2 source identity differs")
    return report


def relay(session, source, count):
    copied = 0
    try:
        with session.gateway.open_sftp() as origin, session.hpc.open_sftp() as destination:
            origin.get_channel().settimeout(120)
            destination.get_channel().settimeout(120)
            if origin.stat(source).st_size != count:
                raise RuntimeError("reconciled existing GPU2 wheel size changed")
            with origin.open(source, "rb") as inp, destination.open(original.ARCHIVE, "wx") as out:
                while copied < count:
                    chunk = inp.read(min(1048576, count - copied))
                    if not chunk:
                        raise RuntimeError("existing GPU2 wheel ended before reconciled byte count")
                    out.write(chunk)
                    copied += len(chunk)
                out.flush()
            if destination.stat(original.ARCHIVE).st_size != count:
                raise RuntimeError("first linked HPC wheel copy size differs")
    except Exception as exc:
        save("relay_result", dict(state="LINKED_RELAY_FAILED_OR_UNCERTAIN_NO_REPLAY", copied_bytes=copied,
            error_type=type(exc).__name__, error=str(exc)))
        raise
    value = dict(state="EXISTING_WHEEL_FIRST_LINKED_RAM_RELAY_COMPLETED_ONLY", source=source,
        destination=original.ARCHIVE, bytes=copied, chunk_bytes_max=1048576, local_disk_archive=False,
        original_download_replayed=False, new_hashes_computed=False)
    save("relay_result", value)
    return value


def preflight(session, observed):
    value = retain("preflight", session.login(original.python_command(reconciliation.HPC,
        original.TOOL, original.ARCHIVE)), session.selected_gateway)
    reconciliation.qualify(observed["gateway"], value)
    return value


def continue_linked(session_factory=None):
    observed = reconciled_original()
    expected = original.original_numerical_paths()
    save("intent", dict(state="LINKED_FIRST_RELAY_INSTALL_CONSUMED_BEFORE_SESSION", original_tool=original.TOOL,
        source=observed["gateway"]["path"], bytes=observed["gateway"]["binding"]["bytes"],
        reconciliation=str(reconciliation.BASE.relative_to(original.LOCAL)) + ".report.json",
        original_claim_replayed=False, original_download_replayed=False, shared_environment_upgrade=False,
        local_disk_archive=False, scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    factory = session_factory or (lambda: original.shared.KeyObservationSession(keys))
    with factory() as session:
        if session.selected_gateway != "GPU2":
            raise RuntimeError("existing original wheel is on GPU2; no request/relay on another gateway")
        preflight(session, observed)
        relay(session, observed["gateway"]["path"], observed["gateway"]["binding"]["bytes"])
        source = inspect.getsource(original.wheel_requirements) + inspect.getsource(original.pip_failure_message) + original.INSTALL
        installed = retain("installation", session.login(original.python_command(source, original.TOOL,
            original.WHEEL, str(observed["gateway"]["binding"]["bytes"])), timeout=240), session.selected_gateway)
        if installed.get("state") != "PANDAS232_TARGET_INSTALLED_NATIVE_RUNTIME_NOT_YET_VERIFIED" or installed.get("target") != original.TARGET:
            raise RuntimeError("first linked offline target installation differs")
        nodes = []
        for node in original.NODES:
            value = retain("native_" + node, session.node(node, original.python_command(original.NATIVE, node,
                original.TARGET, original.PYTHON, json.dumps(expected[node])), timeout=40), session.selected_gateway)
            if (value.get("state"), value.get("node"), value.get("target"), value.get("native_na_value"), value.get("source_cache_read"), value.get("compatibility_monkeypatch")) != (
                    "PANDAS232_NATIVE_NAN_READER_SOFTWARE_ONLY", node, original.TARGET, "NaN", False, False):
                raise RuntimeError("first native linked reader observation differs")
            nodes.append(value)
        report = dict(state="TAMU_PANDAS232_NATIVE_READER_SOFTWARE_READY_ONLY", reader_tool=original.TOOL,
            reader_target=original.TARGET, wheel=observed["gateway"]["binding"],
            actual_wheel_metadata=installed["actual_wheel_metadata"], nodes=nodes, native_nan_semantics=True,
            source_cache_native_load_verified=False, source_cache_modified=False, shared_environment_upgrade=False,
            local_disk_archive=False, archive_transport="bounded_RAM_relay_existing_Session",
            original_failed_provision_preserved=True, original_claim_replayed=False, original_download_replayed=False,
            linked_reconciliation=str(reconciliation.BASE.relative_to(original.LOCAL)) + ".report.json",
            linked_installation=str(BASE.relative_to(original.LOCAL)), new_hashes_computed=False, scientific_acceptance=False)
        published = retain("ready_publication", session.login(original.python_command(original.READY, original.TOOL,
            json.dumps(report))), session.selected_gateway)
        if published != dict(state="PANDAS232_SOFTWARE_READY_RECORD_PUBLISHED_ONLY", path=original.TOOL + "/READY.json"):
            raise RuntimeError("first linked software-ready publication differs")
    save("report", report)
    return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--continue-linked"] or Path.cwd().resolve() != original.LOCAL.resolve():
            raise RuntimeError("canonical cwd and explicit linked continuation required")
        report = continue_linked()
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_LINKED_READER_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in original.shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
