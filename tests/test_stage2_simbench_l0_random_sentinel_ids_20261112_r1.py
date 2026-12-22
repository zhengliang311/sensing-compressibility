"""New SimBench identity binding checks; the adopted RNG draw is mocked locally."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

from scripts.revision import stage2_simbench_l0_random_sentinel_ids_20261112_r1 as worker
from scripts.revision import prepare_submit_stage2_simbench_l0_random_sentinel_ids_once_20261112_r1 as controller
from tests.test_stage2_three_mature_retained_service_20261112_r1 import MemoryPublication

REPO=Path(__file__).resolve().parents[1]


def metadata():
    return dict(schema=worker.GUIDANCE_SCHEMA,scale_id="simbench_power_L0",graph_artifact=dict(mode="deployment_all_train"),
        spectral_analysis=dict(K_op=81,complete_spectrum=True,resolved=True),
        detector_placement=dict(deployable_capacity=1942,ranking_manifest=dict(basis=dict(node_count=1942,K_op=81),
            node_policy=dict(mandatory_nodes=[],reserved_nodes=[]),ranking=dict(complete_permutation=True))),
        artifacts={"guidance.npz":dict(arrays={key:dict(shape=[1942],dtype="int64") for key in ("bus_ids","complete_ranking","ranked_bus_ids")})})


def identities():
    ids=np.arange(50000,51942,dtype=np.int64);ranking=np.arange(1941,-1,-1,dtype=np.int64)
    return ids,ids.copy(),ranking,ids[ranking]


class NewSimBenchIdentityContracts(unittest.TestCase):
    def test_config_adopted_count_seed_and_exact_identity_only_sources(self):
        # Detect policy drift or a source manifest that would open observations/basis.
        config=json.loads((REPO/"configs"/(worker.NAME+".json")).read_text(encoding="utf-8"))
        adoption=json.loads((REPO/worker.ADOPTION).read_text(encoding="utf-8"))
        self.assertEqual(config,worker.binding_definition())
        self.assertEqual(config["target"]["sentinel_count"],adoption["fixed_sentinel_count"])
        self.assertEqual(config["target"]["candidate_capacity"],1747)
        self.assertEqual(config["target"]["seed_sequence"],adoption["seed_policy_for_implementation"]["seed_sequence"])
        self.assertEqual(config["target"]["budgets"],adoption["original_budget_union"])
        inputs=worker.source_inputs()
        self.assertEqual(set(inputs),{"guidance_manifest","guidance_identity_members","ranking","boundary_ids"})
        self.assertEqual(inputs["guidance_identity_members"]["members"],["bus_ids","complete_ranking","ranked_bus_ids"])
        self.assertNotIn("low_frequency_basis",str(inputs))
        self.assertNotIn("validation",str(inputs));self.assertNotIn("future",str(inputs))

    def test_actual_guidance_schema_and_wrong_axis_rejected_before_draw(self):
        # Detect accidental early-fit/held-view substitution or physical-ID permutation.
        worker.bind_metadata(metadata())
        wrong=copy.deepcopy(metadata());wrong["graph_artifact"]["mode"]="mechanism_roll_forward"
        with self.assertRaisesRegex(ValueError,"all-training guidance"):worker.bind_metadata(wrong)
        ids,boundary,ranking,ranked=identities();boundary=boundary[::-1]
        with patch.object(worker.np.random,"Generator") as generator:
            with self.assertRaisesRegex(ValueError,"own training axis"):
                worker.select_partition(ids,boundary,ranking,ranked)
            generator.assert_not_called()

    def test_new_partition_keeps_all_budgets_and_original_relative_order(self):
        # The mock exercises indexing/publication semantics, not the production draw.
        ids,boundary,ranking,ranked=identities();choice=Mock(return_value=np.arange(194, -1, -1,dtype=np.int64))
        with patch.object(worker.np.random,"Generator",return_value=SimpleNamespace(choice=choice)):
            arrays,summary=worker.select_partition(ids,boundary,ranking,ranked)
        choice.assert_called_once_with(1942,size=195,replace=False)
        self.assertEqual(summary["candidate_capacity"],1747)
        self.assertEqual(summary["draws"],1)
        self.assertEqual(summary["budgets"],list(worker.BUDGETS))
        np.testing.assert_array_equal(arrays["candidate_row_positions"],ranking[ranking>=195])
        np.testing.assert_array_equal(np.sort(arrays["constrained_ranking_rows"]),np.arange(1942))
        self.assertFalse(np.intersect1d(arrays["constrained_ranking_rows"][:1359],arrays["fixed_sentinel_row_positions"]).size)

    def test_complete_read_identity_partition_publish_path_is_lazy_and_small(self):
        # Detect missing metadata/member joins in the complete worker path.
        ids,boundary,ranking,ranked=identities();opened=[];publication=MemoryPublication()
        class LazyIdentityArchive:
            def __enter__(self):return self
            def __exit__(self,*args):return False
            def __getitem__(self,key):
                opened.append(key)
                return {"bus_ids":ids,"complete_ranking":ranking,"ranked_bus_ids":ranked}[key]
        def numpy_load(path,**kwargs):
            name=Path(path).name
            if name=="guidance.npz":return LazyIdentityArchive()
            if name=="ranking.npy":return ranking
            if name=="bus_ids.npy":return boundary
            raise AssertionError("unrequested identity source: "+name)
        with publication.patches(),patch.object(Path,"stat",return_value=SimpleNamespace(st_size=128)),\
                patch.object(Path,"read_text",return_value=json.dumps(metadata())),patch.object(worker.np,"load",side_effect=numpy_load),\
                patch.object(worker.np.random,"Generator",return_value=SimpleNamespace(choice=Mock(return_value=np.arange(195,dtype=np.int64)))):
            report=worker.publish("synthetic_task","synthetic_node",{})
        self.assertEqual(opened,["bus_ids","complete_ranking","ranked_bus_ids"])
        self.assertEqual(report["state"],worker.STATE)
        self.assertFalse(report["basis_or_scientific_observation_arrays_read"])
        self.assertFalse(report["scientific_acceptance"])
        complete=publication.files[str(Path(worker.OUTPUT/worker.CASE/"complete.json"))]
        self.assertLessEqual(len(complete),32768)
        self.assertEqual(json.loads(complete)["summary"]["sentinel_count"],195)

    def test_controller_specific_authority_wire_and_one_shot_descriptor(self):
        # Detect consuming an install/session with the wrong195-bus authority or target.
        adopted=json.loads((REPO/worker.ADOPTION).read_text(encoding="utf-8"))
        values={controller.REVIEW:dict(independent="PASS",reviewed_worker=controller.WORKER,
                    reviewed_config=controller.CONFIG,reviewed_controller=controller.CONTROLLER),
            controller.AUTHORITY:adopted,controller.CONFIG:worker.binding_definition(),
            controller.WORKORDER:dict(state="PREPARED_SIMBENCH_FIXED_IDS_PENDING_REVIEW_AND_FIRST_TESTS",worker=controller.WORKER,
                configuration=controller.CONFIG,controller=controller.CONTROLLER,authority=worker.ADOPTION)}
        with patch.object(controller,"read",side_effect=lambda path:values[path]):controller.require_reviews()
        values[controller.AUTHORITY]=dict(adopted,fixed_sentinel_count=194)
        with patch.object(controller,"read",side_effect=lambda path:values[path]),patch.object(controller.access,"KeyObservationSession") as session:
            with self.assertRaisesRegex(RuntimeError,"195-bus"):controller.prepare()
            session.assert_not_called()
        wire,members=controller.members();self.assertLessEqual(len(wire),65536)
        self.assertEqual({m["name"] for m in members},{worker.NAME+".py",worker.NAME+".json"})
        descriptor=controller.descriptor("node003")
        self.assertEqual((descriptor["case"],descriptor["cpu_cores"],descriptor["ram_mib"]),(worker.CASE,1,1024))
        self.assertIn("timeout 300s",descriptor["command"])
        self.assertEqual(controller.inputs_for()["runtime"]["path"],worker.PYTHON.as_posix())

    def test_actual_new_controller_path_joins_actual_workorder_and_authority(self):
        # New review finding: never derive the expected path from the constant under test.
        actual_path=Path(controller.__file__).resolve().relative_to(REPO).as_posix()
        self.assertEqual(actual_path,"scripts/revision/prepare_submit_stage2_simbench_l0_random_sentinel_ids_once_20261112_r1.py")
        self.assertEqual(controller.CONTROLLER,actual_path)
        review=dict(independent="PASS",reviewed_worker="scripts/revision/stage2_simbench_l0_random_sentinel_ids_20261112_r1.py",
            reviewed_config="configs/stage2_simbench_l0_random_sentinel_ids_20261112_r1.json",reviewed_controller=actual_path)
        original_read=controller.read
        def bound_read(path):
            if path==controller.REVIEW:return review
            return original_read(path)
        with patch.object(controller,"read",side_effect=bound_read),patch.object(controller.access,"KeyObservationSession") as session:
            controller.require_reviews()
            session.assert_not_called()
        review["reviewed_controller"]="scripts/revision/prepare_submit_stage2_three_mature_random_sentinel_ids_once_20261111_r1.py"
        with patch.object(controller,"read",side_effect=bound_read):
            with self.assertRaisesRegex(RuntimeError,"independent review"):
                controller.require_reviews()


if __name__=="__main__":unittest.main()
