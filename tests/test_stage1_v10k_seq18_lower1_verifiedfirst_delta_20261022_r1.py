"""Only the authorized startup-order and exact predecessor delta; no science."""
import ast
import copy
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LOCAL=Path(__file__).resolve().parents[1]
NAME="stage1_v10k_seq18_lower1_verifiedfirst_20261022_r1"


def configuration():return json.loads((LOCAL/"configs"/(NAME+".json")).read_text())


def worker():
    config=configuration()
    original=json.loads((LOCAL/"configs/stage1_v10k_seq18_lower1_scheduleurm_20261021_r1.json").read_text())
    keys=("allocated_logical_cpus","scientific_physical_cores","memory_gib","minimum_live_available_memory_gib",
        "load_is_independent_veto","walltime_seconds","watchdog_seconds","heartbeat_seconds","tol","residual_gate",
        "cpu_resource_policy","max_parallel_jobs","max_jobs_per_node")
    engine=SimpleNamespace(CPU_NODES=tuple(original["allowed_nodes"]))
    v3=SimpleNamespace(DirectRunError=RuntimeError,
        EXPECTED_HASHES={Path(key):value for key,value in original["scientific_dependencies"].items()},
        PYTHON_BIN=Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"))
    fresh=SimpleNamespace(engine=engine,v3=v3,RESOURCE_POLICY=original["cpu_resource_policy"],
        SETTINGS={key:original[key] for key in keys},validate_preparation_binding=lambda value:None,
        solver_environment=None,discover_solver=None,validate_compute_chain=None,terminate_science=None)
    path=LOCAL/"scripts/revision"/(NAME+".py")
    spec=importlib.util.spec_from_file_location("new_verifiedfirst_worker",path)
    module=importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules,{"stage1_v10k_seq17_half2_freshcore_worker_20261016":fresh}):spec.loader.exec_module(module)
    return module,path,original


class NewVerifiedFirstDelta(unittest.TestCase):
    def test_mandatory_verification_precedes_new_placement_without_scientific_changes(self):
        w,path,old=worker();new=configuration()
        unchanged=("interval","prefix","original_files","scientific_dependencies","preceding_replacement_acceptance",
            "real_boundary","failed_parent","bisection","allocated_logical_cpus","scientific_physical_cores",
            "memory_gib","minimum_live_available_memory_gib","tol","residual_gate","watchdog_seconds",
            "heartbeat_seconds","max_parallel_jobs","max_jobs_per_node")
        self.assertTrue(all(new[key]==old[key] for key in unchanged))
        tree=ast.parse(path.read_text(),feature_version=(3,10));main=next(item for item in tree.body if isinstance(item,ast.FunctionDef) and item.name=="main")
        calls={}
        for node in ast.walk(main):
            if isinstance(node,ast.Call):
                name=node.func.attr if isinstance(node.func,ast.Attribute) else node.func.id if isinstance(node.func,ast.Name) else None
                if name=="sched_setaffinity":name="setaffinity"
                if name in w.STARTUP_ORDER:calls.setdefault(name,[]).append(node.lineno)
        self.assertTrue(all(len(calls[name])==1 for name in w.STARTUP_ORDER))
        lines=[calls[name][0] for name in w.STARTUP_ORDER]
        self.assertEqual(lines,sorted(lines))
        self.assertNotEqual(w.RUN_ID_PREFIX,"seq18_lower1_09625000_09687500_r2_scheduleurm_")

    def test_exact_old_pre_science_failure_is_linked_but_not_an_open_retry_exception(self):
        w,_,_=worker();config=configuration();actual=dict(config,run_id=w.RUN_ID_PREFIX+"20261022T120000Z")
        self.assertEqual(w.validate_work_order(actual),actual["run_id"])
        for key,value in (("task_id","t_other"),("scientific_solver_started",True),("old_actual_identity_consumed",False)):
            changed=copy.deepcopy(actual);changed["prescience_predecessor"][key]=value
            with self.assertRaises(RuntimeError):w.validate_work_order(changed)
        path=LOCAL/"scripts/revision/prepare_submit_stage1_v10k_seq18_lower1_verifiedfirst_once_20261022_r1.py"
        spec=importlib.util.spec_from_file_location("new_verifiedfirst_entry",path)
        c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)
        self.assertEqual(c.validate_local_target(),config)
        receipt={"command":"original-t18098-command"}
        row=dict(id="t18098",node="node002",status="failed",signature="sensing-compressibility/v10k-seq18-lower1-20261021-r1",
            cmd=receipt["command"],exit_status_path=config["prescience_predecessor"]["exit_status_path"],
            exit_status_token=config["prescience_predecessor"]["exit_status_token"])
        self.assertTrue(c.known_pre_science_predecessor(row,receipt))
        self.assertFalse(c.known_pre_science_predecessor(dict(row,id="t_other"),receipt))
        self.assertFalse(c.known_pre_science_predecessor(dict(row,status="running"),receipt))
        self.assertEqual(c.RETAINED_UNKNOWN_NODES,("node001","node004","node005"))
        predecessor_tree=ast.parse(c.PREDECESSOR_SOURCE)
        self.assertTrue(any(isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=="chr"
            and len(node.args)==1 and isinstance(node.args[0],ast.Constant) and node.args[0].value==9
            for node in ast.walk(predecessor_tree)))
        for source in (path.read_text(),c.TARGET_SOURCE,c.PREDECESSOR_SOURCE,c.EXIT_SOURCE,c.INSTALL_SOURCE,c.NODE_SOURCE):
            ast.parse(source,feature_version=(3,10))


if __name__=="__main__":unittest.main()
