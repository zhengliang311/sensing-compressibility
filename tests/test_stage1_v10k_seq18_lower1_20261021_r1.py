"""First lower-bisection contracts only; no old tests, solver or remote calls."""
import ast
import copy
import importlib.util
import io
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LOCAL=Path(__file__).resolve().parents[1]
NAME="stage1_v10k_seq18_lower1_scheduleurm_20261021_r1"


def configuration():
    return json.loads((LOCAL/"configs"/(NAME+".json")).read_text())


def worker():
    config=configuration()
    keys=("allocated_logical_cpus","scientific_physical_cores","memory_gib","minimum_live_available_memory_gib",
        "load_is_independent_veto","walltime_seconds","watchdog_seconds","heartbeat_seconds","tol","residual_gate",
        "cpu_resource_policy","max_parallel_jobs","max_jobs_per_node")
    engine=SimpleNamespace(CPU_NODES=tuple(config["allowed_nodes"]))
    v3=SimpleNamespace(DirectRunError=RuntimeError,
        EXPECTED_HASHES={Path(key):value for key,value in config["scientific_dependencies"].items()},
        PYTHON_BIN=Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"))
    fresh=SimpleNamespace(engine=engine,v3=v3,RESOURCE_POLICY=config["cpu_resource_policy"],
        SETTINGS={key:config[key] for key in keys},validate_preparation_binding=lambda value:None,
        solver_environment=None,discover_solver=None,validate_compute_chain=None,terminate_science=None)
    spec=importlib.util.spec_from_file_location("new_seq18_lower_binding",LOCAL/"scripts/revision"/(NAME+".py"))
    module=importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules,{"stage1_v10k_seq17_half2_freshcore_worker_20261016":fresh}):
        spec.loader.exec_module(module)
    return module


class NewLowerBisection(unittest.TestCase):
    def test_new_lower_only_identity_preserves_original_math_and_holds_upper(self):
        w=worker();config=configuration();actual=dict(config,run_id=w.RUN_ID_PREFIX+"20261021T120000Z")
        self.assertEqual(w.validate_work_order(actual),actual["run_id"])
        self.assertEqual(w.INTERVAL,[.9625,.96875])
        self.assertNotIn("run_id",config)
        self.assertIsNone(config["bisection"]["required_child_count"])
        self.assertFalse(config["bisection"]["shared_midpoint_observed"])
        self.assertFalse(config["failed_parent"]["scientific_acceptance"])
        self.assertEqual(config["bisection"]["upper_state"],"HOLD_UNTIL_LOWER_ACCEPTED_AND_REAL_BOUNDARY_REVIEWED")
        command=w.solver_command(w.ROOT,w.ROOT/"original.py",w.ROOT/"staging"/w.PREFIX,tuple(range(12)))
        self.assertEqual(float(command[next(i for i,x in enumerate(command) if x.startswith("--lower="))].split("=")[1]),.9625)
        self.assertEqual(float(command[next(i for i,x in enumerate(command) if x.startswith("--upper="))].split("=")[1]),.96875)
        self.assertEqual(command[command.index("--tol")+1],"1e-9")
        self.assertEqual(command[command.index("--max-relative-residual")+1],"1e-7")
        self.assertNotIn("243",command)
        for group,key,value in (("bisection","required_child_count",243),
                ("bisection","shared_midpoint_observed",True),("failed_parent","scientific_acceptance",True)):
            changed=copy.deepcopy(actual);changed[group][key]=value
            with self.assertRaises(RuntimeError):w.validate_work_order(changed)

    def test_only_original_terminal_parent_exit_triggers_new_child_admission(self):
        w=worker()
        terminal=dict(run_id=w.FAILED_PARENT_RUN,scheduler_task_id="t13492",sequence=18,
            prefix=w.FAILED_PARENT_PREFIX,interval=[.9625,.975],node="node004",status="solver_failed",
            exit_code=1,solver_returncode=1,tol=1e-9,residual_gate=1e-7)
        with patch.object(Path,"open",return_value=io.BytesIO(json.dumps(terminal).encode())):
            w.validate_parent_terminal(w.ROOT)
        for key,value in (("exit_code",None),("scheduler_task_id","t_other"),("solver_returncode",0)):
            changed=dict(terminal,**{key:value})
            with patch.object(Path,"open",return_value=io.BytesIO(json.dumps(changed).encode())):
                with self.assertRaises(RuntimeError):w.validate_parent_terminal(w.ROOT)

    def test_new_lower_cli_target_and_stop_before_session_after_consumed_prepare(self):
        path=LOCAL/"scripts/revision/prepare_submit_stage1_v10k_seq18_lower1_once_20261021_r1.py"
        spec=importlib.util.spec_from_file_location("new_seq18_lower_entry",path)
        c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)
        config=c.validate_local_target();self.assertEqual(config["interval"],[.9625,.96875])
        run_id=c.RUN_PREFIX+"20261021T120000Z"
        prepared=dict(state="SEQ18_PREPARED_NOT_SUBMITTED",signature=c.SIGNATURE,prefix=c.PREFIX,
            interval=[.9625,.96875],run_id=run_id,allowed_nodes=["node003"],command=c.phase_command(run_id),
            complete_account_nodes=list(c.NODES),account_reconciled_for_allowed_nodes=True,
            worker_reobserves_and_holds_resources=True,failed_parent_task="t13492",upper_child_held=True,
            prepared_at_epoch=time.time())
        argv=c.submission_argv(prepared)
        self.assertIn("seq18_lower1",prepared["command"])
        self.assertEqual(argv[argv.index("--cpu")+1],"12")
        self.assertEqual(argv[argv.index("--ram-mb")+1],"65536")
        self.assertEqual(argv[argv.index("--max-auto-retry")+1],"0")
        with self.assertRaises(RuntimeError):c.submission_argv(dict(prepared,upper_child_held=False))
        with patch.object(c,"require_unattempted"),patch.object(Path,"exists",return_value=True), \
                patch.object(c.access,"KeyObservationSession",side_effect=AssertionError("must stop before Session")):
            with self.assertRaisesRegex(RuntimeError,"preparation already consumed"):c.prepare()
        for source in ((LOCAL/"scripts/revision"/(NAME+".py")).read_text(),path.read_text(),
                c.TARGET_SOURCE,c.EXIT_SOURCE,c.INSTALL_SOURCE,c.NODE_SOURCE):
            ast.parse(source,feature_version=(3,10))


if __name__=="__main__":unittest.main()
