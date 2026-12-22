"""New small synthetic tests only; no real array or remote access."""
import copy
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import scipy.sparse as sp

from scripts.revision import stage2_actionable_node_bandwidth as actionable
from scripts.revision import stage2_simbench_l0_identity_file_inputs_20261017 as adapter
from scripts.revision import stage2_simbench_power_l0_boundary_adapter as boundary
from scripts.revision import stage2_stage1_guided_complete_ranking as ranking_core


class SimBenchIdentityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="simbench_identity_")
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        n, train_rows, validation_rows, future_rows = 6, 24, 6, 6
        count = train_rows + validation_rows + future_rows
        self.spec = replace(boundary.SIMBENCH_L0, bus_count=n, row_count=count,
            train_rows=train_rows, validation_rows=validation_rows, future_rows=future_rows,
            last_timestamp="2016-01-01T08:45:00")
        ticks = np.datetime64(self.spec.first_timestamp, "us").astype(np.int64) + np.arange(count, dtype=np.int64) * 900000000
        voltage = 1.0 + 0.01 * np.random.default_rng(41017).normal(size=(count, n))
        center, scale = voltage[:train_rows].mean(axis=0), voltage[:train_rows].std(axis=0)
        z = (voltage - center) / scale
        ids = np.arange(700, 700 + n, dtype=np.int64)
        topology = sp.diags([np.ones(n-1), np.ones(n-1)], [-1, 1], shape=(n, n), format="csr")
        prepared = boundary.PreparedBoundary(Path("synthetic_only"), ids, ticks, topology,
            voltage[:train_rows], voltage[train_rows:train_rows+validation_rows], voltage[-future_rows:],
            z[:train_rows], z[train_rows:train_rows+validation_rows], z[-future_rows:], center, scale)
        self.boundary_directory = self.root / "published_boundary"
        boundary.publish_boundary(prepared, output=self.boundary_directory, spec=self.spec)
        self.training = self.boundary_directory / "training_graph_input"
        self.validation = self.boundary_directory / "validation_visible"
        self.train_manifest = json.loads((self.training / "manifest.json").read_bytes())
        self.validation_manifest = json.loads((self.validation / "manifest.json").read_bytes())
        self.guide_directory = self.root / "published_guidance"
        self.guide_directory.mkdir()
        laplacian = actionable.normalized_laplacian(topology)
        eigenvalues, vectors = np.linalg.eigh(laplacian.toarray())
        basis = np.ascontiguousarray(vectors[:, :2])
        identities = ranking_core.TrainingBasisIdentities("simbench_power_L0",
            ranking_core.basis_content_sha256(basis), "3"*64, "4"*64, "5"*64, "2"*64)
        ranked = ranking_core.build_stage1_guided_complete_ranking(basis, identities=identities)
        self.guide_manifest = {
            "schema": adapter.guidance.SCHEMA, "scale_id": "simbench_power_L0",
            "graph_artifact": {"mode": "deployment_all_train", "graph_identity_sha256": "1"*64,
                "training_graph_input_manifest_sha256": self.train_manifest["manifest_sha256"]},
            "spectral_analysis": {"K_op": 2, "complete_spectrum": True,
                "eigensolver": "dense-eigh", "resolved": True,
                "certified_eigenspace_block_ends": list(range(1, n+1)),
                "operator_sha256": actionable.sparse_matrix_sha256(laplacian), "identity_sha256": "2"*64},
            "detector_placement": {"deployable_capacity": n, "ranking_manifest": ranked.manifest},
        }
        (self.guide_directory / "manifest.json").write_text(json.dumps(self.guide_manifest), encoding="utf-8")
        np.savez(self.guide_directory / "guidance.npz", bus_ids=ids,
            low_frequency_basis=basis, complete_ranking=ranked.ranking,
            ranked_bus_ids=ids[ranked.ranking], eigenvalues=eigenvalues,
            K_op=np.asarray(2, dtype=np.int64), deployable_capacity=np.asarray(n, dtype=np.int64))
        sp.save_npz(self.guide_directory / "normalized_laplacian.npz", laplacian)

    def load(self, **overrides):
        arguments = dict(expected_training_manifest_sha256=self.train_manifest["manifest_sha256"],
            expected_validation_manifest=self.validation_manifest,
            expected_guidance_manifest=self.guide_manifest)
        arguments.update(overrides)
        with patch.object(boundary, "SIMBENCH_L0", self.spec):
            return adapter.load_inputs(self.training, self.validation, self.guide_directory, **arguments)

    def test_visible_file_join_reads_no_future_and_keeps_pu(self):
        opened = []
        original = np.load
        def observe(path, *args, **kwargs):
            opened.append(str(path))
            return original(path, *args, **kwargs)
        with patch.object(np, "load", observe):
            inputs = self.load()
        self.assertFalse(any("future" in name for name in opened))
        self.assertEqual(inputs.validation_voltage_pu.shape, (6, 6))
        self.assertTrue(np.all(inputs.validation_voltage_pu < 1.1))
        np.testing.assert_array_equal(inputs.validation_voltage_pu,
            inputs.validation_z * inputs.scale_pu + inputs.center_pu)

    def test_unknown_or_different_recorded_guidance_is_not_inferred(self):
        wrong = copy.deepcopy(self.guide_manifest)
        wrong["spectral_analysis"]["K_op"] = 3
        with self.assertRaisesRegex(adapter.InputError, "actual recorded publication"):
            self.load(expected_guidance_manifest=wrong)

    def test_validation_cannot_link_to_another_training_publication(self):
        changed = copy.deepcopy(self.validation_manifest)
        changed["training_graph_input_manifest_sha256"] = "9" * 64
        changed.pop("manifest_sha256")
        changed = boundary._manifest(changed)
        (self.validation / "manifest.json").write_text(json.dumps(changed), encoding="utf-8")
        with self.assertRaisesRegex(adapter.InputError, "contract differs"):
            self.load(expected_validation_manifest=changed)

    def test_lmmse_identity_mapping_and_all_prefixes(self):
        inputs = self.load()
        arguments = adapter.lmmse_arguments(inputs)
        self.assertEqual(arguments["inverse_transform"], "identity")
        self.assertNotIn("validation_voltage_pu", arguments)
        np.testing.assert_array_equal(arguments["training_center_transformed"], inputs.center_pu)
        for budget in arguments["budgets"]:
            np.testing.assert_array_equal(budget.selected_model_input_z,
                inputs.validation_z[:, inputs.ranking[:budget.k]])
            self.assertTrue(budget.selected_observation_mask.all())

    def test_accepted_ranking_binding_never_rebuilds_and_rejects_a_wrong_permutation(self):
        def forbidden(*args, **kwargs):
            raise AssertionError("accepted complete ranking must not be scientifically rebuilt")
        with patch.object(ranking_core, "build_stage1_guided_complete_ranking", forbidden), \
                patch.object(ranking_core, "verify_complete_ranking_result", forbidden):
            accepted = self.load()
            self.assertEqual(accepted.K_op, 2)
            path = self.guide_directory / "guidance.npz"
            with np.load(path, allow_pickle=False) as original:
                arrays = {name: original[name] for name in original.files}
            arrays["complete_ranking"] = arrays["complete_ranking"].copy()
            arrays["complete_ranking"][[0, 1]] = arrays["complete_ranking"][[1, 0]]
            arrays["ranked_bus_ids"] = arrays["bus_ids"][arrays["complete_ranking"]]
            np.savez(path, **arrays)
            with self.assertRaisesRegex(adapter.InputError, "accepted publication"):
                self.load()

    def test_original_lmmse_core_uses_identity_original_units(self):
        arguments = adapter.lmmse_arguments(self.load())
        core = adapter.lmmse
        verifier_id = "a" * 64
        receipt_bytes = core.construct_untrusted_input_binding_receipt(
            verifier_identity_sha256=verifier_id, **arguments)
        receipt = core.load_canonical_json_bytes(receipt_bytes)
        def synthetic_verifier(value, expected, implementation):
            self.assertEqual(value["receipt_identity_sha256"], expected)
            self.assertEqual(implementation, verifier_id)
            return {"schema": core.INPUT_BINDING_VERIFIER_RECEIPT_SCHEMA,
                "verifier_abi": core.INPUT_BINDING_VERIFIER_ABI, "verification_status": "verified",
                "input_binding_receipt_identity_sha256": expected,
                "verifier_identity_sha256": implementation}
        trust = dict(expected_input_binding_receipt_identity_sha256=receipt["receipt_identity_sha256"],
            expected_input_binding_verifier_identity_sha256=verifier_id,
            input_binding_verifier=synthetic_verifier)
        order = core.build_work_order(input_binding_receipt_bytes=receipt_bytes, **arguments, **trust)
        result = core.run_formal_validation(order, **trust)
        self.assertTrue(all(np.max(prediction.prediction_original) < 1.1 for prediction in result.predictions))
        self.assertTrue(all(np.min(prediction.prediction_original) > 0.9 for prediction in result.predictions))

    def test_graph_identity_context_and_strict_unavailable(self):
        inputs = self.load()
        arguments = adapter.graph_arguments(inputs)
        self.assertEqual(arguments["inverse_transform"], "identity")
        self.assertEqual([fold.row_indices.tolist() for fold in arguments["training_tuning_folds"]],
            [list(range(12)), list(range(12, 24))])
        context = adapter.graph_core.build_context(**arguments)
        result = adapter.graph_core.run_budget(context, adapter.graph_budget(inputs, 1))
        self.assertIsNone(result.strict_prediction_original)
        self.assertEqual(result.tikhonov_prediction_original.shape, (6, 6))
        self.assertLess(float(result.tikhonov_prediction_original.max()), 1.1)
        self.assertGreater(float(result.tikhonov_prediction_original.min()), 0.9)


if __name__ == "__main__":
    unittest.main()
