"""Sole bounded TAMU load source metadata request; no installation or science."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access
import observe_stage1b_tamu_load_source_metadata_20261018 as scope

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / "logs/stage1b_tamu_load_source_metadata_20261018_r1"
RESPONSE_MAX = 16384


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write("\n")


def qualify(observed):
    expected = dict(host="zndx", uid=1004, gid=1008, payload_fields_numerically_parsed=False,
        full_year_scanned=False, old_cache_read=False, voltage_source_read=False, scientific_execution=False)
    if any(observed.get(key) != value for key, value in expected.items()):
        raise RuntimeError("TAMU metadata returned identity/scope differs")
    candidates = observed.get("candidates", [])
    if len(candidates) != 2 or [item.get("root") for item in candidates] != list(scope.SOURCE_ROOTS):
        raise RuntimeError("TAMU metadata two exact source roots incomplete")
    for candidate in candidates:
        files = candidate.get("files", [])
        if [item.get("relative_path") for item in files] != list(scope.INPUTS):
            raise RuntimeError("TAMU metadata six exact file observations incomplete")
        for item in files:
            if (type(item.get("exists")) is not bool or type(item.get("readable")) is not bool
                    or (item["exists"] and (type(item.get("bytes")) is not int or item["bytes"] < 0))
                    or (not item["exists"] and (item["readable"] or item.get("bytes") is not None))):
                raise RuntimeError("TAMU metadata file existence/size observation incomplete")
    selected = next((item for item in candidates if item["files"][0]["readable"]), None)
    source = None if selected is None else selected["root"] + "/" + scope.INPUTS[0]
    if (observed.get("source_csv_available") is not (selected is not None)
            or observed.get("selected_source_csv") != source):
        raise RuntimeError("TAMU metadata selected original CSV differs from observed priority")
    state = "TAMU_LOAD_EXACT_SOURCE_METADATA_HELD" if selected is None else "TAMU_LOAD_EXACT_SOURCE_METADATA_OBSERVED_ONLY"
    if observed.get("state") != state:
        raise RuntimeError("TAMU metadata source availability disposition differs")
    if selected is not None:
        header = observed.get("load_header", {})
        required = ("first_header_columns", "second_header_columns", "date_index", "time_index",
            "metadata_labels", "MW_contribution_columns", "distinct_BUS_I", "multiple_contribution_bus_count",
            "maximum_contributions_per_bus", "duplicate_contribution_keys", "first_calendar_label")
        if (any(key not in header for key in required) or header["MW_contribution_columns"] < 1
                or header["distinct_BUS_I"] < 1 or header["duplicate_contribution_keys"] != 0
                or set(header["first_calendar_label"]) != {"Date", "Time"}
                or any(observed.get(key) is not False for key in
                       ("calendar_continuity_observed", "training_missingness_observed", "static_tables_read"))
                or observed.get("first_data_other_cells_mechanically_tokenized_not_numerically_parsed") is not True):
            raise RuntimeError("TAMU metadata selected header/calendar scope incomplete")
    return dict(state="NEW_TAMU_LOAD_SOURCE_METADATA_CAPTURE_COMPLETE_ONLY", capture_complete=True,
        source_csv_available=selected is not None, selected_source_csv=source, observation=observed,
        installation_performed=False, scientific_execution=False, future_numeric_values_read=False)


def run_once():
    if Path.cwd().resolve() != LOCAL.resolve():
        raise RuntimeError("canonical project cwd required")
    save("intent", dict(state="NEW_TAMU_LOAD_SOURCE_METADATA_CONSUMED_BEFORE_SESSION",
        source_roots=list(scope.SOURCE_ROOTS), relative_paths=list(scope.INPUTS), exact_stat_count=6,
        selected_CSV_header_only=True, response_bytes_max=RESPONSE_MAX, scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.KeyObservationSession(keys) as session:
        result = session.login(access.transport.python_command(scope.REMOTE_SOURCE,
            environment={"PYTHONDONTWRITEBYTECODE": "1"}), timeout=35)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=result.returncode,
            stdout=result.stdout, stderr=result.stderr))
        if result.returncode or result.stderr or len(result.stdout.encode("utf-8")) > RESPONSE_MAX:
            raise RuntimeError("TAMU metadata request incomplete; stop without any later remote request or replay")
        return qualify(json.loads(result.stdout))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="LOCAL_NEW_TAMU_METADATA_CALLER_ONLY", response_bytes_max=RESPONSE_MAX,
            source_roots=list(scope.SOURCE_ROOTS), relative_paths=list(scope.INPUTS), remote_requests=0), sort_keys=True))
        return 0
    code = 2
    try:
        report = run_once()
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_NEW_TAMU_SOURCE_METADATA_NO_LATER_REMOTE_ACTION_OR_REPLAY",
            error_type=type(exc).__name__, error=str(exc), capture_complete=False, scientific_execution=False)
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
