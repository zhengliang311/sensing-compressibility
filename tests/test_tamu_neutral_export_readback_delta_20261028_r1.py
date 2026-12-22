"""FIRST two small JSON-only contracts of the new export collector."""
import base64
import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import readback_tamu_neutral_export_once_20261028_r1 as readback


def fixture():
    item = readback.control.description()
    task = dict(id="t99999", signature=readback.control.SIGNATURE, cmd=item["command"], cwd=readback.control.SNAPSHOT,
        cpu_cores=1, ram_mb=8192, allowed_nodes=["node002"], max_auto_retry=0, status="done", node="node002",
        exit_code=0, exit_status_path="/synthetic/exit", exit_status_token="synthetic-only", log_path="/synthetic/log")
    wanted = readback.expected_complete(task)
    comparison = dict(exact=True, primitive_arrays_compared=8, unique_csr_compared=16, csr_component_arrays_compared=48,
        dense_dtype_shape_layout_values_equal=True, physical_axis_dtype_order_names_values_equal=True,
        dates_dtype_unit_name_frequency_values_equal=True, scalar_meta_keys_types_values_equal=True,
        ordered_l5_components_equal=True, road_dist_alias_preserved=True, original_cache_members_preserved=True, metadata_values_returned=False)
    cases = []
    for key, source in readback.loader.CASES.items():
        directory = (readback.loader.NEUTRAL / key).as_posix()
        consumer = dict(state=readback.loader.SOFTWARE_STATE, schema=readback.loader.SCHEMA, case=key, case_dir=directory,
            runtime=dict(readback.loader.EXACT_CORE_RUNTIME, pandas="observed-only"), complete_cache_contract_verified=True,
            pickle_read=False, scientific_execution=False, new_hashes=False, road_dist_same_object=True,
            native_array_files_loaded=8, unique_csr_files_loaded=16, metadata_values_returned=False,
            conversion_performed_by_consumer=False, numerical_analysis_or_fitting=False, scientific_acceptance=False,
            dates=dict(dtype="datetime64[us]"), coords=dict(column_dtypes=["int64", "float64", "int64"]))
        cases.append(dict(key=key, source_cache=source["source_cache"], source_bytes=source["source_bytes"],
            N=source["N"], T=source["T"], neutral_directory=directory, native_roundtrip=dict(comparison),
            original_runtime_consumer=dict(returncode=0, stderr="", result=consumer)))
    value = dict(wanted, cases=cases)
    return item, task, wanted, value


def envelope(task, value):
    body = (json.dumps(value, sort_keys=True) + "\n").encode()
    report = dict(state="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY", task_id=task["id"], node=task["node"],
        original_exit_code=0, original_exit_token_matches=True, remote_path=readback.control.OUTPUT + "/complete.json",
        bytes=len(body), data_base64=base64.b64encode(body).decode())
    return body, report


class FirstNeutralReadbackContracts(unittest.TestCase):
    def test_original_bytes_two_cases_and_actual_old_runtime_not_a_scientific_promotion(self):
        item, task, wanted, value = fixture(); body, report = envelope(task, value)
        received, result = readback.decode_complete(report, task, wanted)
        self.assertEqual(received, body); self.assertFalse(result["scientific_acceptance"])
        bad = copy.deepcopy(value); bad["cases"][1]["original_runtime_consumer"]["result"]["runtime"]["numpy"] = "2.4.4"
        with self.assertRaisesRegex(RuntimeError, "unchanged-runtime"): readback.decode_complete(envelope(task, bad)[1], task, wanted)
        bad = copy.deepcopy(value); bad["cases"][1]["native_roundtrip"]["csr_component_arrays_compared"] = 47
        with self.assertRaisesRegex(RuntimeError, "lossless case"): readback.decode_complete(envelope(task, bad)[1], task, wanted)

    def test_new_single_task_binding_and_nonterminal_gate_precede_session(self):
        item, task, wanted, value = fixture()
        prepared = dict(state="TAMU_NEUTRAL_EXPORT_PREPARED_NOT_SUBMITTED", task=item)
        receipt = dict(item, state="TAMU_NEUTRAL_EXPORT_TASK_SUBMITTED_NOT_ACCEPTED", task_id=task["id"], scientific_acceptance=False)
        self.assertIs(readback.bind_task(prepared, receipt, task), task)
        self.assertIsNone(readback.bind_task(prepared, receipt, dict(task, status="running")))
        with self.assertRaisesRegex(RuntimeError, "identity/resources"): readback.bind_task(prepared, receipt, dict(task, ram_mb=4096))
        self.assertLess(len(envelope(task, value)[0]), 32768)


if __name__ == "__main__": unittest.main()
