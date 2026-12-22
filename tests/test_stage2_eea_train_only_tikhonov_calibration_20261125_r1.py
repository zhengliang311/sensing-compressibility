"""New EEA binding/selection contracts only; synthetic arrays, no file inputs."""
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
import numpy as np
import scipy.sparse as sp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts/revision"))
import stage2_eea_train_only_tikhonov_calibration_20261125_r1 as w
import stage2_train_only_graph_signal_validation as core


class EEATrainingCalibrationContracts(unittest.TestCase):
    def test_eea_random_partition_and_real_schema_reject_epa_or_directory_identity(self):
        ids=np.asarray(["DE%05d"%i for i in range(w.N)],dtype="U7")
        sentinels=np.arange(0,150,10,dtype=np.int64)
        original=np.arange(w.N-1,-1,-1,dtype=np.int64)
        rank=np.concatenate((original[~np.isin(original,sentinels)],original[np.isin(original,sentinels)]))
        row=dict(case="eea_l0",N=w.N,K_op=103,ranking_task="t11468",candidate_capacity=131,
            fixed_sentinel_count=15,original_budgets=list(w.BUDGETS),baseline_extra_mandatory_physical_ids=[],
            fixed_sentinel_row_positions=sentinels.tolist(),fixed_sentinel_physical_ids=ids[sentinels].tolist())
        record=dict(schema=w.IDS_NAME,scheduler_task_id="t30932",state="ADOPTED_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY",results=[row])
        np.testing.assert_array_equal(w.bind_partition(record,ids,rank,sentinels,np=np),rank)
        for change in ({"schema":"stage2_epa_88101_baseline_sentinel_ids_20261107_r1"},{"scheduler_task_id":"t30664"}):
            wrong=copy.deepcopy(record);wrong.update(change)
            with self.assertRaisesRegex(ValueError,"partition identity"):w.bind_partition(wrong,ids,rank,sentinels,np=np)
        swapped=rank.copy();swapped[[0,-1]]=swapped[[-1,0]]
        with self.assertRaisesRegex(ValueError,"physical axis"):w.bind_partition(record,ids,swapped,sentinels,np=np)
        graph=dict(schema="stage1b_eea_air_training_graph_20261017_r1",scheduler_task_id="t7273",
            state="TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY",view="full_training",
            scale_id="eea_hourly_pm25_germany_L0",source_view=str(w.BOUNDARY/"full_training"),
            validation_or_future_read=False,held_block_read=False,summary=dict(physical_node_count=146,K_op=103,fitting_rows=35064))
        w.bind_graph(graph)
        graph["schema"]="stage1b_eea_air_graph_20261017_r1__full_training"
        with self.assertRaisesRegex(ValueError,"schema is not"):w.bind_graph(graph)

    def test_new_worker_to_math_preserves_raw_truth_mask_and_pooled_four_block_loss(self):
        z=np.arange(60,dtype=np.float64).reshape(12,5)/7
        mask=np.ones_like(z,dtype=bool);mask[1::2,4]=False;mask[3,0]=False
        z[~mask]=999.
        scale=np.asarray([2.,3.,4.,5.,6.])
        spans=((0,2),(2,4),(4,7),(7,12))
        folds=tuple(core.TrainingTuningFold(label,np.arange(a,b,dtype=np.int64)) for (label,_,_),(a,b) in zip(w.BLOCKS,spans))
        context=SimpleNamespace(node_ids=np.arange(5),complete_ranking=np.arange(5),training_model_input_z=z,
            training_observation_mask=mask,training_scale_transformed=scale,
            laplacian=sp.csr_matrix((5,5),dtype=np.float64),training_tuning_folds=folds,lambda_grid=w.LAMBDAS)
        result=w.calibrate_budget(context,3,core=core)
        target=mask.copy();target[:,:3]=False
        expected_count=int(target.sum());expected_sse=float(np.dot((z*scale)[target],(z*scale)[target]))
        self.assertEqual(result["selected_lambda"],min(w.LAMBDAS))
        self.assertEqual((result["lambda_coordinates"],result["training_block_coordinates"]),(7,28))
        for row in result["curve_rows"]:
            self.assertEqual(row[1],expected_count);self.assertAlmostEqual(row[2],expected_sse)
            self.assertAlmostEqual(row[3],expected_sse/expected_count)
            self.assertEqual(row[1],sum(row[j] for j in (4,6,8,10)))
            self.assertNotAlmostEqual(row[3],sum(row[j+1]/row[j] for j in (4,6,8,10))/4)
        prediction,_=core._tikhonov_z(context,z[:,:3],mask[:,:3],lam=1.)
        self.assertEqual(prediction[3,0],0.)
        np.testing.assert_allclose(prediction[mask[:,0],0],z[mask[:,0],0]*scale[0]/(1+core.TIKHONOV_RIDGE))

    def test_config_and_input_role_set_exclude_validation_covariance_and_future(self):
        stored=json.loads((ROOT/"configs"/(w.NAME+".json")).read_text(encoding="utf-8"))
        self.assertEqual(stored,w.binding_definition())
        self.assertEqual(len(w.BUDGETS),12);self.assertEqual(w.BLOCKS[-1][2],35064)
        inputs=w.source_inputs()
        self.assertEqual(len(inputs),17)
        self.assertTrue(all("validation_" not in r["path"] and "future" not in r["path"] and "covariance.npy" not in r["path"] for r in inputs.values()))
        self.assertEqual(inputs["model"]["path"],str(w.BOUNDARY/"full_training/train_model_input_z.npy"))
        self.assertEqual(inputs["mask"]["path"],str(w.BOUNDARY/"full_training/train_observed.npy"))
        with self.assertRaisesRegex(ValueError,"original EEA"):w.calibrate_budget(None,2,core=core)


if __name__=="__main__":
    unittest.main()
