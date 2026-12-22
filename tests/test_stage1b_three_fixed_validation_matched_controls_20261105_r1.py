"""FIRST3 for new full-training validation coordinates, joins and control delegation."""
import base64
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

import numpy as np
import scipy.sparse as sp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/revision"))
import stage1b_three_fixed_validation_matched_controls_20261105_r1 as worker
import stage1b_three_saved_cohort_fixed_validation_transfer_20261104_r1 as transfer
import stage1b_fixed_basis_paired_controls_20261018 as controls
import stage1b_pems_tamu_matched_controls_20261020_r1 as tamu_random


def primary(case):
    item = worker.CASES[case]
    return dict(schema=worker.TRANSFER_NAME, state="FIXED_TRAINING_SUBSPACE_VALIDATION_TRANSFER_AND_RAW_AVAILABILITY_ONLY",
        case=case, scheduler_task_id=item["primary_task"], target=transfer.specification(case),
        graph_basis_K_analysis_center_or_ranking_refit=False, future_read=False,
        random_controls_or_decoder_or_service_selection=False, scientific_acceptance=False,
        fixed_operational_subspace_energy=dict(physical_nodes=item["N"], held_rows=item["rows"], fixed_K=item["K"],
            captured_operational_input_energy=item["numerator"], held_operational_input_energy=item["denominator"],
            captured_fraction_at_fixed_K=item["fraction"], denominator="full_held_operational_input_energy_not_energy_in_supplied_modes",
            mask_role="coverage_only_not_filled_values_as_truth", basis_refit=False, K_reselected=False, held_mean_reestimated=False))


class FirstValidationControlContracts(unittest.TestCase):
    def test_first_three_new_full_training_coordinates_and_fixed_source_pair(self):
        config = ROOT / "configs" / (worker.NAME + ".json")
        self.assertEqual(json.loads(config.read_text()), worker.binding_definition())
        self.assertEqual([(x["N"], x["K"], x["primary_task"]) for x in worker.CASES.values()],
            [(146, 103, "t28709"), (743, 123, "t28710"), (1125, 951, "t28711")])
        coordinates = [(x["root_seed"], x["family_index"], x["fold_index"]) for x in worker.CASES.values()]
        self.assertEqual(coordinates, [(20261018, 1, 3), (20261018, 2, 3), (20261020, 4, 3)])
        for case in worker.CASES:
            target, inputs = worker.specification(case), worker.source_inputs(case)
            self.assertEqual(target["physical"], "W_dist.npz")
            self.assertEqual(len(inputs), 14)
            self.assertTrue(all(x["path"].startswith("/home/") and "\\" not in x["path"] for x in inputs.values()))
            self.assertNotIn("raw_mask", inputs); self.assertNotIn("ranking", inputs)
            self.assertEqual(worker.validate_primary(case, primary(case), transfer)["captured_fraction_at_fixed_K"], target["fraction"])
            wrong = primary(case); wrong["target"] = {**wrong["target"], "K": target["K"] + 1}
            with self.assertRaises(RuntimeError): worker.validate_primary(case, wrong, transfer)
            wrong = primary(case); wrong["scheduler_task_id"] = "t1"
            with self.assertRaises(RuntimeError): worker.validate_primary(case, wrong, transfer)
        paths = [ROOT / "scripts/revision" / (worker.NAME + ".py"), config]
        wire = json.dumps([dict(name=p.name, bytes=p.stat().st_size, body_b64=base64.b64encode(p.read_bytes()).decode("ascii")) for p in paths])
        self.assertLessEqual(len(wire.encode("ascii")), 65536)
        self.assertEqual(worker.binding_definition()["execution"]["max_auto_retry"], 0)

    def test_first_real_EEA_schema_join_uses_only_synthetic_own_axis_and_calendar(self):
        case = "eea_l0"; item = worker.specification(case); old = transfer.CASES[case]; n, rows = item["N"], item["rows"]
        inputs = worker.source_inputs(case)
        ticks = np.arange(np.datetime64(old["start"], "us"), np.datetime64(old["stop"], "us"), np.timedelta64(60, "m")).astype(np.int64)
        ids = np.array(["%07d" % i for i in range(n)])
        values = dict(validation_model=np.zeros((rows, n)), timestamps=ticks, validation_ids=ids,
            graph_ids=ids.copy(), full_basis=np.eye(n), eigenvalues=np.arange(n, dtype=np.float64), analysis_center=np.zeros(n))
        sparse = sp.eye(n, dtype=np.float64, format="csr")
        artifact = {"node_ids.npy": dict(shape=[n], dtype="<U7"), "node_basis.npy": dict(shape=[n, n], dtype="float64"),
            "eigenvalues.npy": dict(shape=[n], dtype="float64"), item["center"]: dict(shape=[n], dtype="float64"),
            "W_dist.npz": dict(format="scipy_csr_npz", shape=[n, n], dtype="float64", nnz=sparse.nnz)}
        graph = dict(schema="stage1b_eea_air_training_graph_20261017_r1", state="TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY",
            scheduler_task_id=item["graph_task"], view="full_training", source_view=item["boundary_path"], source_unit="ug/m3",
            summary=dict(physical_node_count=n, K_op=item["K"], complete_spectrum=True, resolved=True,
                certified_eigenspace_block_ends=list(range(1, n + 1))), held_block_read=False, validation_or_future_read=False, artifacts=artifact)
        input_record = dict(schema=old["input_name"], scheduler_task_id=old["input_task"], case=case, state=old["input_state"],
            future_numeric_values_read=False, scientific_acceptance=False, physical_stations=n, validation_rows=rows,
            observed_count=old["observed_count"], station_or_stream_membership_reselected=False,
            fitted_center_scale_or_carry_refitted=False, raw_mask_is_scoring_truth=True, filled_values_are_truth=False,
            artifacts={old["model"]: dict(shape=[rows, n], dtype="float64"), "validation_observed.npy": dict(shape=[rows, n], dtype="bool"),
                "validation_timestamps_us.npy": dict(shape=[rows], dtype="int64"), "node_ids.npy": dict(shape=[n], dtype="<U7")})
        records = {inputs[role]["path"]: json.dumps(value) for role, value in
            (("input_complete", input_record), ("graph_complete", graph), ("primary_complete", primary(case)))}
        arrays = {inputs[role]["path"]: value for role, value in values.items()}
        with mock.patch.object(Path, "read_text", autospec=True, side_effect=lambda p, **kw: records[p.as_posix()]), \
                mock.patch.object(np, "load", side_effect=lambda p, **kw: arrays[str(p)]), mock.patch.object(sp, "load_npz", return_value=sparse):
            got, _, energy = worker.read_inputs(case, transfer, np=np, sp=sp)
            self.assertEqual(got["validation_model"].shape, (rows, n)); self.assertEqual(energy["held_operational_input_energy"], item["denominator"])
            arrays[inputs["validation_ids"]["path"]] = ids[::-1]
            with self.assertRaisesRegex(RuntimeError, "physical graph axis"): worker.read_inputs(case, transfer, np=np, sp=sp)

    def test_first_original_direct_and_Haar_tail_mapping_keep_full_denominator_and_main_scalar(self):
        n, rank = 6, 3
        model = np.array([[10., 1., 0., 2., 0., 4.], [8., 0., 3., 0., 5., 0.], [12., 3., 0., 2., 1., 0.]])
        center = np.array([10., 0., 0., 0., 0., 0.]); signal = model - center
        total = float(np.einsum("ij,ij->", signal, signal)); fraction = .123
        arrays = dict(validation_model=model, analysis_center=center, full_basis=np.eye(n), eigenvalues=np.arange(n, dtype=np.float64),
            physical=np.ones((n, n)) - np.eye(n))
        graph = dict(summary=dict(certified_eigenspace_block_ends=list(range(1, n + 1))))
        energy = dict(held_operational_input_energy=total, captured_operational_input_energy=fraction * total,
            captured_fraction_at_fixed_K=fraction)
        for algorithm, family in (("direct_projected_gaussian_thin_qr", 1), ("projected_gaussian_Haar_tail", 4)):
            coordinate = dict(algorithm=algorithm, family_index=family, fold_index=3)
            result = worker.compute_controls(arrays, graph, energy, rank=rank, coordinates=coordinate, controls=controls, tamu_random=tamu_random, np=np)
            self.assertEqual(result["accepted_main_fraction"], fraction); self.assertEqual(result["control_full_held_denominator"], total)
            self.assertEqual(result["random"]["replicate_indices"], list(range(99)))
            self.assertEqual(result["physical"]["exact_rank_K_status"], "not_identified")
            zero = np.eye(n)[:, :1]
            if algorithm.startswith("direct"):
                matrix = controls.matched_random_basis(zero, rank, family, 3, 0)
                expected = controls.projection_fraction(signal, matrix, total)
                self.assertEqual(result["random"]["root_seed"], 20261018)
            else:
                matrix = tamu_random.random_matrix(zero, rank, family, 3, 0, algorithm, np, controls)
                expected = (total - float(np.einsum("ij,ij->", signal @ matrix, signal @ matrix))) / total
                self.assertEqual(result["random"]["root_seed"], 20261020)
            self.assertEqual(result["random"]["replicates"][0]["fraction"], expected)
        with self.assertRaisesRegex(RuntimeError, "complete validation signal denominator"):
            worker.compute_controls(arrays, graph, {**energy, "held_operational_input_energy": total + 1}, rank=rank,
                coordinates=coordinate, controls=controls, tamu_random=tamu_random, np=np)


if __name__ == "__main__": unittest.main()
