"""New synthetic contracts only; no saved scientific arrays or remote requests."""
from __future__ import annotations

import copy
from contextlib import ExitStack
import io
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from scripts.revision import stage2_three_mature_retained_service_20261112_r1 as worker
from scripts.revision import stage2_train_only_sample_lmmse_validation as core

REPO = Path(__file__).resolve().parents[1]


def metadata_fixture(case):
    """Actual loader's full shape/metadata ABI, with entirely synthetic values."""
    s = worker.specification(case); paths = worker.source_inputs(case); n,t = s["N"],s["rows"]
    ids = np.arange(n,dtype=np.int64) if s["axis_dtype"]=="int64" else np.array([str(i) for i in range(n)],dtype=s["axis_dtype"])
    rows = np.arange(n,dtype=np.int64); sentinels = rows[:s["sentinel_count"]]
    ranking = np.concatenate((rows[s["sentinel_count"]:],sentinels))
    mask = np.zeros((t,n),dtype=np.bool_);mask.flat[:s["observed_count"]] = True
    arrays = dict(validation_ids=ids,fit_ids=ids,boundary_ids=ids,row_indices=rows,
        timestamps=np.arange(np.datetime64(s["start"],"us"),np.datetime64(s["stop"],"us"),np.timedelta64(s["step_minutes"],"m")).astype(np.int64),
        model=np.zeros((t,n)),mask=mask,mean_model=np.zeros(n),covariance=np.eye(n),
        center=np.full(n,1.),scale=np.full(n,2.),ranking=ranking,sentinel_rows=sentinels,sentinel_ids=ids[sentinels],
        reference=np.full(n,20.),reference_ids=ids)
    def declarations(roles):
        return {paths[r]["filename"]:dict(shape=paths[r]["shape"],dtype=paths[r]["dtype"]) for r in roles}
    records = dict(
        input_complete=dict(schema=s["input_name"],scheduler_task_id=s["input_task"],case=case,state=s["input_state"],
            future_numeric_values_read=False,artifacts=declarations(("validation_ids","timestamps","model","mask","truth"))),
        fit_complete=dict(schema=worker.FIT_NAME,scheduler_task_id=s["fit_task"],case=case,
            state="OWN_TRAINING_COVARIANCE_PUBLISHED_NOT_SERVICE_ACCEPTANCE",training_rows=s["train_rows"],
            shrinkage_policy=core.SHRINKAGE_POLICY,target=dict(boundary_task=s["boundary_task"]),validation_or_future_read=False,
            fit_scalars=dict(shrinkage_alpha=1.,spherical_variance=1.,dimensionless_delta=0.,dimensionless_beta=0.,covariance_rcond_lower_bound=1.),
            artifacts=declarations(("mean_model","covariance","fit_ids","row_indices"))),
        sentinel_complete=dict(schema=worker.IDS_NAME,scheduler_task_id="t30932",state="ADOPTED_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY",
            results=[dict(case=case,N=n,fixed_sentinel_count=len(sentinels),candidate_capacity=s["candidate_capacity"],original_budgets=s["budgets"],
                baseline_extra_mandatory_physical_ids=[],fixed_sentinel_row_positions=sentinels.tolist(),fixed_sentinel_physical_ids=ids[sentinels].tolist(),
                artifacts=declarations(("ranking","sentinel_rows","sentinel_ids")))]),
        boundary_manifest=dict(schema=s["boundary"],artifacts=declarations(("boundary_ids","center",*(("scale",) if s["scale"] else ())))))
    if case=="webtris_l0":
        records["reference_complete"] = dict(schema=worker.MEAN_NAME,scheduler_task_id="t30931",case=case,available_station_count=n,
            artifacts=declarations(("reference","reference_ids")))
    return records, arrays


def tiny_loaded():
    n = 3
    fit = core.ShrinkageCovarianceFit(np.zeros(n),np.eye(n),1.,1.,0.,0.,1.)
    spec = dict(budgets=[1,2],unit="synthetic_unit")
    binding = SimpleNamespace(case="synthetic_contract",spec=spec,physical_ids=np.array(["a","b","c"]),
        complete_ranking=np.array([1,0,2],dtype=np.int64),sentinel_rows=np.array([2],dtype=np.int64),fit=fit,
        training_center_transformed=np.array([0.,1.,2.]),training_scale_transformed=np.array([1.,2.,3.]),
        inverse_transform="identity",training_mean_original=np.array([100.,200.,10.]))
    # Unretained cells are NaN deliberately: a full-input finite scan or use would fail.
    model = np.array([[2.,4.,np.nan],[3.,77.,np.nan]])
    mask = np.array([[True,True,True],[True,False,True]])
    return SimpleNamespace(binding=binding,model=model,mask=mask,timestamps=np.array([0,1]),sources={},truth_artifacts={})


class MemoryPublication:
    """Exercise the real publisher without OS temporary-directory permissions."""
    def __init__(self):
        self.files={};self.directories=set()

    def mkdir(self,path,**kwargs):
        key=str(path)
        if key in self.directories and not kwargs.get("exist_ok",False): raise FileExistsError(key)
        self.directories.add(key)

    def open(self,path,mode):
        key=str(path)
        if mode!="xb":raise AssertionError("publication is not exclusive binary")
        if key in self.files:raise FileExistsError(key)
        parent=self
        class Buffer(io.BytesIO):
            def close(self):
                if not self.closed:parent.files[key]=self.getvalue()
                super().close()
        return Buffer()

    def patches(self):
        stack=ExitStack()
        stack.enter_context(patch.object(Path,"mkdir",new=lambda path,**kw:self.mkdir(path,**kw)))
        stack.enter_context(patch.object(Path,"open",new=lambda path,mode:self.open(path,mode)))
        return stack


class NewServiceContracts(unittest.TestCase):
    def test_actual_configuration_and_bound_read_phases(self):
        # Detect a coordinator/config split or accidentally broadened data source.
        config=json.loads((REPO/"configs"/(worker.NAME+".json")).read_text(encoding="utf-8"))
        self.assertEqual(config,worker.binding_definition())
        self.assertEqual(sum(len(x["budgets"]) for x in config["cases"].values()),39)
        for case in worker.CASES:
            sources=worker.source_inputs(case)
            self.assertEqual(sources["truth"]["read_phase"],"downstream_scoring_after_prediction")
            self.assertNotIn("train_model",str(sources))
            self.assertNotIn("future",str(sources))
            self.assertIn("stage2_three_mature_train_only_covariance_20261110_r1",sources["covariance"]["path"])
        self.assertIn(worker.MEAN_NAME,worker.source_inputs("webtris_l0")["reference"]["path"])

    def test_actual_loader_joins_three_fits_partition_and_m25_reference(self):
        # Detect source-record / worker ABI failures before any actual solver call.
        for case in worker.CASES:
            records,arrays=metadata_fixture(case); touched=[]
            def read_array(sources,role,artifacts):
                touched.append(role)
                self.assertNotEqual(role,"truth")
                return arrays[role]
            with self.subTest(case=case),patch.object(worker,"_compute_node"),patch.object(worker,"_json",side_effect=lambda s,r:records[r]),patch.object(worker,"_array",side_effect=read_array):
                loaded=worker.load_case(case)
                self.assertIsInstance(loaded.binding.fit,core.ShrinkageCovarianceFit)
                self.assertEqual(loaded.binding.spec["fit_task"],worker.CASES[case]["fit_task"])
                self.assertFalse(np.intersect1d(loaded.binding.complete_ranking[:max(loaded.binding.spec["budgets"])],loaded.binding.sentinel_rows).size)
                if case=="webtris_l0":
                    np.testing.assert_array_equal(loaded.binding.training_mean_original,np.full(743,20.))
                    self.assertNotEqual(20.,float(np.expm1(loaded.binding.training_center_transformed[0])))
                self.assertNotIn("truth",touched)
            bad=copy.deepcopy(records);bad["fit_complete"]["case"]="another_case"
            with patch.object(worker,"_compute_node"),patch.object(worker,"_json",side_effect=lambda s,r:bad[r]),patch.object(worker,"_array") as no_array:
                with self.assertRaisesRegex(ValueError,"metadata identity"):
                    worker.load_case(case)
                no_array.assert_not_called()

    def test_real_shared_predictor_and_same_information_scoring(self):
        # Detect leaked unretained inputs, wrong inverse, filled-mask use or unmatched gain.
        loaded=tiny_loaded(); prediction,ids,diagnostics=worker.predict_coordinate(loaded,2)
        np.testing.assert_array_equal(ids,["b","a"])
        np.testing.assert_allclose(prediction,[[2.,9.,2.],[3.,1.,2.]])
        self.assertLessEqual(diagnostics["maximum_normalized_backward_error"],1e-10)
        truth=np.array([[8.,10.,4.],[0.,np.nan,3.]])
        score=worker.score_coordinate(loaded,2,prediction,truth)
        self.assertEqual(score["views"]["all_network"]["target_observation_count"],5)
        self.assertEqual(score["views"]["all_network"]["sum_squared_error"],5.)
        self.assertEqual(score["views"]["all_network"]["matched_reference_sum_squared_error"],85.)
        self.assertAlmostEqual(score["views"]["all_network"]["skill"],1.-5./85.)
        self.assertEqual(score["views"]["fixed_sentinel"]["target_observation_count"],2)
        self.assertEqual(score["sites"][1]["skill_undefined_reason"],"zero_matched_reference_SSE")
        bad=prediction.copy();bad[0,2]=np.nan
        with self.assertRaisesRegex(ValueError,"coverage is incomplete"):
            worker.score_coordinate(loaded,2,bad,truth)
        loaded.mask[:,2]=False
        unavailable=worker.score_coordinate(loaded,2,prediction,truth)["views"]["fixed_sentinel"]
        self.assertEqual(unavailable["skill_undefined_reason"],"no_observed_truth")
        self.assertIsNone(unavailable["rmse_original"])

    def test_publication_orders_prediction_before_truth_and_retains_complete_grid(self):
        # Detect premature raw-truth reads, omitted/duplicated budgets or oversized receipt.
        loaded=tiny_loaded();truth=np.array([[8.,10.,4.],[0.,np.nan,3.]])
        archive=MemoryPublication()
        with archive.patches():
            s=dict(case="synthetic_contract",budgets=[1,2],output=str(REPO/"tests/memory_only_result"),placement="synthetic_ranking",
                above_capacity_requests=4,rows=2,N=3,unit="synthetic_unit",start="a",stop="b",time_basis="synthetic",
                candidate_capacity=2,sentinel_count=1,fit_task="synthetic_fit")
            predicted=[];original=worker.predict_coordinate
            def predict(data,k):
                result=original(data,k);predicted.append(k);return result
            def read(sources,role,artifacts):
                self.assertEqual(role,"truth")
                self.assertIn(str(Path(s["output"])/("k%04d"%predicted[-1])/"prediction_original.npy"),archive.files)
                return truth
            with patch.object(worker,"specification",return_value=s),patch.object(worker,"load_case",return_value=loaded),patch.object(worker,"predict_coordinate",side_effect=predict),patch.object(worker,"_array",side_effect=read):
                report=worker.publish("synthetic_contract",task="synthetic_task",node="synthetic_node",resources={})
            self.assertEqual([x["budget"] for x in report["results"]],[1,2])
            self.assertFalse(report["five_placement_comparison"])
            self.assertFalse(report["scientific_acceptance"])
            complete=Path(s["output"])/"complete.json"
            self.assertLessEqual(len(archive.files[str(complete)]),32768)
            self.assertEqual(json.loads(archive.files[str(complete)]),report)

    def test_failed_coordinate_never_publishes_case_complete(self):
        # A solver failure must leave retained partial evidence, never a success receipt.
        loaded=tiny_loaded();truth=np.array([[8.,10.,4.],[0.,np.nan,3.]])
        archive=MemoryPublication()
        with archive.patches():
            s=dict(output=str(REPO/"tests/memory_only_failed"),budgets=[1,2]);original=worker.predict_coordinate
            def predict(data,k):
                if k==2: raise RuntimeError("synthetic numerical failure")
                return original(data,k)
            with patch.object(worker,"specification",return_value=s),patch.object(worker,"load_case",return_value=loaded),patch.object(worker,"predict_coordinate",side_effect=predict),patch.object(worker,"_array",return_value=truth):
                with self.assertRaisesRegex(RuntimeError,"synthetic numerical failure"):
                    worker.publish("synthetic_contract",task="synthetic_task",node="synthetic_node",resources={})
            self.assertNotIn(str(Path(s["output"])/"complete.json"),archive.files)
            self.assertIn(str(Path(s["output"])/"k0001/score.json"),archive.files)

    def test_full_metadata_loader_to_shared_kernel_and_publication(self):
        # New end-to-end check: an adapter's missing metadata/attribute must fail here,
        # not on a compute node. Only filesystem reads/writes and node identity are mocked.
        synthetic=copy.deepcopy(worker.CASES["eea_l0"])
        synthetic.update(N=3,K_op=2,rows=2,sentinel_count=1,budgets=[1,2],observed_count=5,
            start="2022-01-01T00:00:00",stop="2022-01-01T02:00:00")
        archive=MemoryPublication()
        with patch.dict(worker.CASES,{"eea_l0":synthetic}),archive.patches():
            records,arrays=metadata_fixture("eea_l0")
            arrays["truth"]=np.array([[8.,10.,4.],[0.,2.,np.nan]])
            seen=[]
            def numpy_read(role,**kwargs):
                seen.append(role)
                if role=="truth":
                    self.assertTrue(any(key.endswith("prediction_original.npy") for key in archive.files))
                return arrays[role]
            with patch.object(worker,"_compute_node"),patch.object(worker,"_json",side_effect=lambda sources,role:records[role]),\
                    patch.object(worker,"_path",side_effect=lambda sources,role:role),patch.object(worker.np,"load",side_effect=numpy_read):
                report=worker.publish("eea_l0",task="synthetic_task",node="synthetic_node",resources={})
            self.assertEqual(report["expected_budgets"],[1,2])
            self.assertEqual([r["budget"] for r in report["results"]],[1,2])
            self.assertEqual(report["results"][0]["views"]["all_network"]["target_observation_count"],5)
            self.assertEqual(report["results"][1]["views"]["fixed_sentinel"]["target_observation_count"],2)
            self.assertEqual(seen.count("truth"),2)
            self.assertIn(str(Path(worker.specification("eea_l0")["complete"])),archive.files)


if __name__=="__main__":unittest.main()
