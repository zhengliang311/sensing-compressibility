"""FIRST three case-release/control deltas; JSON and RAM visibility, no math."""
import ast
from contextlib import ExitStack,redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LOCAL=Path(__file__).resolve().parents[1];sys.path.insert(0,str(LOCAL/"scripts/revision"))
import prepare_submit_stage1_l5_tamu_neutral_remaining_once_20261028_r1 as entry
worker,loader=entry.worker,entry.loader
FROZEN=json.loads((LOCAL/"configs/stage1_l5_tamu_native_reader_20261020_r7.json").read_text(encoding="utf-8"))


def neutral_base():
    return dict(schema="old_pilot",scope=FROZEN["scope"],original_snapshot=worker.ORIGINAL.as_posix(),original_numerical_paths=FROZEN["original_numerical_paths"],
        cases={key:dict(item,neutral_directory=(loader.NEUTRAL/key).as_posix()) for key,item in FROZEN["cases"].items()},
        accepted_neutral=dict(state=entry.pilot.worker.ACCEPTANCE_STATE,task_id="t90001",node="node002",neutral_schema=loader.SCHEMA,neutral_root=loader.NEUTRAL.as_posix(),
            cases=["tamu_load","tamu_v2k"],original_core_runtime=loader.EXACT_CORE_RUNTIME,main="PASS",independent="PASS",scientific_acceptance=False),pilots=[],remaining21_released=False)


def pilot_proof(case):
    item=FROZEN["cases"][case]
    return dict(state=worker.PILOT_STATE,case=case,task_id="t90052" if case=="tamu_load" else "t90053",N=item["N"],T=item["T"],subset="L5",omega=1,
        original_core_runtime=loader.EXACT_CORE_RUNTIME,scientific_acceptance=True,main="PASS",independent="PASS",original="logs/settled/"+case+".complete.json")


def conversion(base):
    rows=[]
    for case,item in base["cases"].items():
        result=dict(state=loader.SOFTWARE_STATE,case=case,case_dir=item["neutral_directory"],complete_cache_contract_verified=True,pickle_read=False,
            scientific_execution=False,runtime=dict(loader.EXACT_CORE_RUNTIME,pandas="2.2.3"))
        rows.append(dict(key=case,source_cache=item["cache"],source_bytes=item["observed_cache_bytes"],neutral_directory=item["neutral_directory"],N=item["N"],T=item["T"],
            native_roundtrip=dict(primitive_arrays_compared=8,unique_csr_compared=16,csr_component_arrays_compared=48,exact=True),original_runtime_consumer=dict(returncode=0,stderr="",result=result)))
    return dict(state="TWO_TAMU_NEUTRAL_CACHES_LOSSLESS_AND_ORIGINAL_RUNTIME_CANDIDATE",schema="tamu_neutral_export_20261028_r1",task_id="t90001",neutral_schema=loader.SCHEMA,
        native_pickle_load_count=2,native_roundtrip_load_count=2,original_runtime_consumer_count=2,cases=rows)


class FirstRemainingNaturalCoordinates(unittest.TestCase):
    def test_original_held_nine_twelve_own_pilot_only_and_both_software_cases(self):
        base=neutral_base()
        for case,count in (("tamu_load",9),("tamu_v2k",12)):
            c=entry.context(case);proof=pilot_proof(case)
            def text(path,*args,**kwargs):
                if path in (c["main"],c["independent"]):return json.dumps(proof)
                if path==LOCAL/"configs/stage1_l5_tamu_native_reader_20261020_r7.json":return json.dumps(FROZEN)
                raise AssertionError("other case scientific acceptance must not be read")
            receipt=dict(task_id=proof["task_id"],state="NEW_NEUTRAL_L5_PILOT_SUBMITTED_NOT_ACCEPTED",row=dict(target=dict(key=case+"__L5__w1")))
            with patch.object(Path,"read_text",text),patch.object(entry.pilot,"definition",return_value=base),patch.object(entry.pilot,"load",return_value=receipt):
                config=entry.definition(c)
            self.assertEqual(len(config["targets"]),count)
            self.assertEqual([row["target"] for row in config["targets"]],worker.coordinates(case))
            self.assertEqual(len({row["target"]["key"] for row in config["targets"]}),count)
            self.assertTrue(all(row["target"]["subset"]!="L5" for row in config["targets"]))
            self.assertEqual(config["accepted_pilot"]["case"],case)
            self.assertEqual(set(config["cases"]),{"tamu_load","tamu_v2k"})
            # Real pure helper traverses both accepted software cases; no peer KeyError.
            entry.pilot.worker.validate_conversion_value(config,loader,conversion(base))
            with self.assertRaisesRegex(RuntimeError,"this case"):
                worker.validate_pilot(dict(config,accepted_pilot=dict(config["accepted_pilot"],case="wrong")),loader)

    def test_missing_own_pilot_no_consumption_peer_queue_does_not_global_hold(self):
        with patch.object(Path,"is_file",return_value=False),patch.object(entry,"save",side_effect=AssertionError("missing own proof must not consume")),patch.object(
                entry.access.shared,"KeyObservationSession",side_effect=AssertionError("missing own proof must not open Session")),patch.dict(
                os.environ,{name:"RAM_ONLY" for name in entry.access.shared.PASSWORD_ENVIRONMENTS}):
            output=io.StringIO()
            with redirect_stdout(output):code=entry.main(["tamu_load","prepare"])
            self.assertTrue(all(name not in os.environ for name in entry.access.shared.PASSWORD_ENVIRONMENTS))
        self.assertEqual(code,0);self.assertEqual(json.loads(output.getvalue())["remote_requests"],0)
        own,peer=entry.context("tamu_load"),entry.context("tamu_v2k")
        peer_row=dict(signature=peer["prefix"]+"L2_L5__w1",cmd=peer["snapshot"]+"/"+worker.NAME+".py")
        with patch.object(Path,"exists",return_value=False),patch.object(Path,"open",return_value=io.StringIO("")),patch.object(entry.records,"queue_tasks",return_value=[peer_row]):
            entry.unattempted(own)
        with patch.object(Path,"exists",return_value=False),patch.object(entry.records,"queue_tasks",return_value=[dict(signature=own["prefix"]+"L2_L5__w1",cmd="")]):
            with self.assertRaisesRegex(RuntimeError,"already queued"):entry.unattempted(own)

    def test_actual_visibility_argument_nine_case_targets_resources_and_ast310(self):
        c=entry.context("tamu_load");base=neutral_base();config=dict(base,targets=[dict(target=row) for row in worker.coordinates("tamu_load")])
        row=config["targets"][0];item=entry.task(c,row,["node002","node003","node006"])
        self.assertEqual((item["cpu_cores"],item["ram_mib"],item["max_auto_retry"],item["result_sync"]),(2,8192,0,False))
        self.assertIn("timeout 86400s",item["command"]);self.assertIn("--case tamu_load",item["command"])
        self.assertNotIn("epsilon",item["command"]);self.assertIn(worker.NAME,item["output"])
        members=[dict(name=worker.NAME+".py",bytes=100),dict(name=worker.NAME+".json",bytes=200)];lookups=[]
        class RamPath:
            def __init__(self,value):self.value=str(value)
            def __truediv__(self,value):return RamPath(self.value.rstrip("/")+"/"+str(value))
            def __str__(self):return self.value
            def is_file(self):lookups.append(self.value);return True
            def exists(self):return False
            def stat(self):return SimpleNamespace(st_size=100 if self.value.endswith(".py") else 200)
            def read_text(self):return "MemAvailable: 9000000 kB\n"
        args=["RAM","node002",c["snapshot"],worker.ORIGINAL.as_posix(),entry.pilot.worker.LOADER.as_posix(),entry.pilot.worker.CONVERSION_COMPLETE.as_posix(),
            worker.PYTHON.as_posix(),json.dumps(members),json.dumps(config),worker.PILOT_SOURCE.as_posix()]
        with ExitStack() as stack:
            stack.enter_context(patch("pathlib.Path",RamPath));stack.enter_context(patch.object(socket,"gethostname",return_value="node002"))
            stack.enter_context(patch.object(os,"getuid",return_value=1004,create=True));stack.enter_context(patch.object(os,"getgid",return_value=1008,create=True))
            stack.enter_context(patch.object(os,"access",return_value=True));stack.enter_context(patch.object(os,"sched_getaffinity",return_value=set(range(8)),create=True))
            stack.enter_context(patch.object(sys,"argv",args));output=io.StringIO()
            with redirect_stdout(output):exec(entry.VISIBLE,{"__name__":"RAM_VISIBLE"})
        facts=json.loads(output.getvalue());self.assertTrue(facts["resource_ready_at_capture"]);self.assertTrue(facts["case_only"])
        self.assertIn(worker.PILOT_SOURCE.as_posix(),lookups);self.assertEqual(set(facts["input_visibility"]),{"tamu_load","tamu_v2k"})
        self.assertNotIn("remaining21_released",facts)
        for source in (Path(worker.__file__).read_bytes(),Path(entry.__file__).read_bytes(),entry.VISIBLE,Path(__file__).read_bytes()):ast.parse(source,feature_version=(3,10))


if __name__=="__main__":unittest.main()
