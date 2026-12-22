"""Synthetic admission, original interface and metadata only; no data or queue access."""
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts.revision import stage2_pems_first_statistics_binding_20261213_r1 as binding

v, files, check = binding.validation, binding.files, binding.check


def metadata():
    ranking = tuple(range(935))
    id64 = "a" * 64
    service = files.ServiceInputs("synthetic", "fixed", ranking, 145, 800, id64, id64, id64, id64, id64, ())
    decoder = files.DecoderBundle(check.DECODER, check.core.DETERMINISTIC_DECODER, (0,))
    resample = dict(block_definition_sha256=id64, resample_plan_sha256=id64, cross_bundle_scope_sha256=id64)
    requirements = files.ScientificRequirements((decoder,), (), resample, id64)
    observed = {}
    for k in check.BUDGETS:
        item = dict(scale_id="synthetic", placement_id="fixed", k=k, model_seed=0, decoder_id=check.DECODER,
                    artifact_identity_sha256=f"{k:064x}",
                    payloads={key: dict(shape=[300, 935]) for key in v.SHARED_PAYLOADS},
                    **{key: id64 for key in v.SHARED_EXPECTATIONS})
        item["ranking_sha256"] = check.core.index_sha256(ranking, domain=check.core.COMPLETE_RANKING_DOMAIN)
        observed[k, 0] = files.ArtifactSource(id64, item, id64, Path(f"{k}.json"), id64, Path(f"{k}.npz"))
    return service, requirements, {check.DECODER: observed}


class FirstBinding(unittest.TestCase):
    def setUp(self):
        def start(p):
            self.addCleanup(p.stop)
            return p.start()
        root = Path(__file__).resolve().parents[1]
        start(patch.object(binding, "SNAPSHOT", root))
        start(patch.object(v, "assert_scheduleurm_context", return_value="node002"))
        order = dict(actual_execution_authorized=True, remote_root=str(root.parent), snapshot_relative=root.name,
                     attempt_id=binding.ATTEMPT, candidate_shard_count=12, output_directory=str(binding.OUTPUT),
                     production_preparation_relative="ordinary_preparation.json")
        self.sample = dict(decoder_id=check.DECODER, runs=[dict(model_seed=0,
            prediction_directory=v.expected_prediction_directory(check.DECODER, 0))])
        self.plan = dict(decoder_bundles=[self.sample, dict(decoder_id="other", runs=[])])
        start(patch.object(v, "load_work_order", return_value=(order, self.plan)))
        start(patch.object(Path, "read_text", return_value='{"synthetic":true}'))
        # Keep module file resolution real; fake stat only for bound JSON inputs.
        real_stat = Path.stat
        start(patch.object(Path, "stat", lambda p, **kw: SimpleNamespace(st_size=123)
            if p.suffix == ".json" else real_stat(p, **kw)))
        self.preflight = start(patch.object(v, "validate_preparation_receipt"))
        self.inputs = start(patch.object(v, "_load_inputs", return_value=metadata()))
        start(patch.object(files, "_load_artifact", side_effect=AssertionError("no array reads")))
        self.checker = start(patch.object(check, "check_first_statistics", return_value={"scientific_acceptance":False}))
        first = dict(scheduler_task_id="t111", decoder_id=check.DECODER, start=0, stop=54)
        self.usage = dict(first, node="node003", elapsed_seconds=1., maximum_rss_bytes=5000,
                          read_bytes=0, read_characters=2345, write_bytes=1234)
        first.update(signature=binding.layout.shard_signature(order, binding.FIRST),
                     command=binding.layout.worker_command(order, phase="shard", coordinate=binding.FIRST))
        self.release = dict(capture_complete=True, arrays_read=False, resource_observation=self.usage.copy(),
            original_exit=dict(task_id="t111", node="node003", uid=1004, gid=1008, original_finished_epoch=1234.,
                               original_exit_code=0, original_exit_identity_matches=True))
        self.kwargs = dict(first_receipt=first, first_resource_release=self.release, verification_task_id="t112")
        self.read = start(patch.object(files, "_load_canonical_json",
            side_effect=[(self.usage, b""), (dict(header={"observation_count": 999}), b"")]))

    def test_one_directory_original_pair_and_independent_header(self):
        result = binding.bind_first_statistics(**self.kwargs)
        self.assertEqual(self.inputs.call_args.args[1]["decoder_bundles"], [self.sample])
        self.assertEqual(len(self.plan["decoder_bundles"]), 2)
        folder = binding.OUTPUT / "shards" / "train_only_sample_lmmse__r0000_0054"
        self.assertEqual([c.args[0] for c in self.read.call_args_list],
                         [folder / "resource.json", folder / "shard.json"])
        self.assertEqual(self.preflight.call_args.kwargs["node"], "node003")
        self.assertEqual(result["verification_node"], "node002")
        args = self.checker.call_args.kwargs
        self.assertEqual(args["expected_header"]["observation_count"], 300)
        self.assertEqual(list(args["contract"]["expected_artifact_identities"]), [(k, 0) for k in check.BUDGETS])

    def test_stop_before_design_on_bad_exit_or_changed_usage(self):
        self.release["original_exit"]["original_exit_code"] = 1
        with self.assertRaisesRegex(ValueError, "original exit"):
            binding.bind_first_statistics(**self.kwargs)
        self.read.assert_not_called()
        self.release["original_exit"]["original_exit_code"] = 0
        self.usage["read_bytes"] += 1
        with self.assertRaisesRegex(ValueError, "stored resource"):
            binding.bind_first_statistics(**self.kwargs)
        self.inputs.assert_not_called()

    def test_reject_other_budget_common_metadata_before_shard(self):
        observed = self.inputs.return_value[2][check.DECODER]
        observed[655, 0].metadata["payloads"]["observation_mask"]["shape"][0] += 1
        with self.assertRaisesRegex(ValueError, "common validation records"):
            binding.bind_first_statistics(**self.kwargs)
        self.assertEqual(self.read.call_count, 1)
        self.checker.assert_not_called()
