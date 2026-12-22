"""FIRST three new pilot-adapter contracts; RAM inputs/mocked old math, no science."""
import ast
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts/revision"))
import prepare_submit_stage1_l5_tamu_neutral_pilots_once_20261028_r1 as control
worker,loader=control.worker,control.loader


def acceptance():
    return dict(state=worker.ACCEPTANCE_STATE,task_id="t90002",node="node002",neutral_schema=loader.SCHEMA,neutral_root=loader.NEUTRAL.as_posix(),
        cases=["tamu_load","tamu_v2k"],original_core_runtime=loader.EXACT_CORE_RUNTIME,main="PASS",independent="PASS",scientific_acceptance=False)


def accepted_conversion():
    cases={key:dict(cache=item["source_cache"],observed_cache_bytes=item["source_bytes"],N=item["N"],T=item["T"],neutral_directory=(loader.NEUTRAL/key).as_posix()) for key,item in loader.CASES.items()}
    rows=[]
    for key,item in cases.items():
        result=dict(state=loader.SOFTWARE_STATE,case=key,case_dir=item["neutral_directory"],runtime=dict(loader.EXACT_CORE_RUNTIME,pandas="2.2.3"),
            complete_cache_contract_verified=True,pickle_read=False,scientific_execution=False)
        rows.append(dict(key=key,source_cache=item["cache"],source_bytes=item["observed_cache_bytes"],neutral_directory=item["neutral_directory"],N=item["N"],T=item["T"],
            native_roundtrip=dict(primitive_arrays_compared=8,unique_csr_compared=16,csr_component_arrays_compared=48,exact=True),
            original_runtime_consumer=dict(returncode=0,stderr="",result=result)))
    original=dict(state="TWO_TAMU_NEUTRAL_CACHES_LOSSLESS_AND_ORIGINAL_RUNTIME_CANDIDATE",schema="tamu_neutral_export_20261028_r1",task_id="t90002",neutral_schema=loader.SCHEMA,
        native_pickle_load_count=2,native_roundtrip_load_count=2,original_runtime_consumer_count=2,cases=rows)
    return dict(cases=cases,accepted_neutral=acceptance()),original


class FirstNeutralPilotDelta(unittest.TestCase):
    def test_missing_actual_acceptance_is_no_session_no_consumption_and_cleanup(self):
        with patch.object(Path,"is_file",return_value=False),patch.object(control.access.shared,"KeyObservationSession",side_effect=AssertionError("no acceptance means no Session")),patch.object(
                control,"save",side_effect=AssertionError("no consumed intent/disposition while waiting")),patch.dict(os.environ,{name:"RAM_ONLY" for name in control.access.shared.PASSWORD_ENVIRONMENTS}):
            output=io.StringIO()
            with redirect_stdout(output):code=control.main(["prepare"])
            self.assertTrue(all(name not in os.environ for name in control.access.shared.PASSWORD_ENVIRONMENTS))
        self.assertEqual(code,0)
        self.assertEqual(json.loads(output.getvalue())["state"],"TWO_NEUTRAL_PILOTS_WAITING_FOR_ACTUAL_ACCEPTANCE_NO_SESSION")

    def test_actual_two_case_lossless_and_old_runtime_proof_gates_science(self):
        config,original=accepted_conversion()
        self.assertEqual(worker.validate_conversion_value(config,loader,original),config["accepted_neutral"])
        bad=json.loads(json.dumps(original));bad["cases"][1]["native_roundtrip"]["exact"]=False
        with self.assertRaisesRegex(RuntimeError,"lossless roundtrip"):worker.validate_conversion_value(config,loader,bad)
        bad=json.loads(json.dumps(original));bad["cases"][0]["original_runtime_consumer"]["result"]["runtime"]["numpy"]="2.4.4"
        with self.assertRaisesRegex(RuntimeError,"original-runtime consumer"):worker.validate_conversion_value(config,loader,bad)
        bad=dict(config,accepted_neutral=dict(config["accepted_neutral"],independent="PENDING"))
        with self.assertRaisesRegex(RuntimeError,"actual main and independent"):worker.validate_conversion_value(bad,loader,original)

    def test_thin_adapter_one_original_decomposition_all_epsilon_baseline_reference_and_resources(self):
        target=dict(case="tamu_load",scale_id="tamu_load_N1125",role="l5_alone",subset="L5",omega=1,key="tamu_load__L5__w1",output=str(worker.ROOT/"data"/(worker.NAME+"__tamu_load__L5__w1")))
        row=dict(target=target,original_failed_task_id="t12239",original_output="preserved_original",native_reader_output="preserved_reader_output")
        item=dict(N=2,T=3,n_modes_max=1600,cache="original_unchanged",neutral_directory="RAM/tamu_load",snapshot_baseline="baselines/tamu_load.csv")
        config=dict(scope="descriptive_static_full_window_stable_L5_only_not_training_guidance_or_Stage2",cases=dict(tamu_load=item),accepted_neutral=acceptance())
        cache=dict(X=np.array([[1.,3.],[2.,6.],[3.,9.]]));native=SimpleNamespace(load_case=Mock(return_value=cache))
        eps=(.05,.1,.2,.5)
        old=SimpleNamespace(decomposition=Mock(return_value=("operator",np.array([0.,1.]),np.eye(2),True,"original_low_spectrum_dense")),
            same_decomposition_quality=Mock(return_value=dict(finite=True,numerical_candidate=True)),baseline_rows=Mock(return_value=[dict(epsilon=value) for value in eps]))
        l5=SimpleNamespace(collapse_layer5=Mock(return_value=("temporal",dict(original_metric=.5))))
        s1=SimpleNamespace(layer_laplacians=Mock(return_value={}),sparse_normalized_laplacian=Mock(return_value="L5operator"),EPSILONS=eps,SPECTRAL_CONTRACT="parseval_full_lifted_projector_v2",
            spectral_energy_from_evecs=Mock(return_value=(np.array([1.,2.]),3.)),projector_effective_bandwidths=Mock(return_value=({value:1 for value in eps},{value:True for value in eps},1.)))
        class RamText(io.StringIO):
            def close(self):pass
        output=RamText()
        with patch.object(Path,"mkdir"),patch.object(Path,"open",return_value=output):
            report=worker.execute(row,config,task="t90003",node="node002",old=old,s1=s1,l5=l5,loader=native,np=np,
                scipy=SimpleNamespace(__version__="1.13.1",__file__="original_scipy"),pandas=SimpleNamespace(__version__="2.2.3"))
        native.load_case.assert_called_once_with("RAM/tamu_load");l5.collapse_layer5.assert_called_once_with(cache,"stable")
        old.decomposition.assert_called_once_with(["L5operator"],cap=1600,omega=1,s1=s1)
        old.baseline_rows.assert_called_once_with(worker.ORIGINAL/"baselines/tamu_load.csv",item)
        np.testing.assert_array_equal(s1.spectral_energy_from_evecs.call_args.args[0],cache["X"]-cache["X"].mean(axis=0,keepdims=True))
        self.assertEqual((report["decomposition_count"],len(report["results"])),(1,4))
        for name in ("static_baseline_recomputed","graph_refit","remaining21_released","scientific_acceptance","global_count_promotion","original_pickle_read"):
            self.assertIs(report[name],False)
        actual=control.task(row,["node002","node006"])
        self.assertEqual(actual["cpu_cores"],2);self.assertEqual(actual["ram_mib"],8192);self.assertEqual(actual["max_auto_retry"],0)
        self.assertIn(worker.NAME,actual["output"]);self.assertIn("OMP_NUM_THREADS=2",actual["command"])
        self.assertNotIn("reader_prefix/bin/python",actual["command"])
        for source in (Path(worker.__file__).read_bytes(),Path(control.__file__).read_bytes(),control.VISIBLE,Path(__file__).read_bytes()):ast.parse(source,feature_version=(3,10))


if __name__=="__main__":unittest.main()
