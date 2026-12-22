"""FIRST four-target bindings, RAM publication adapter, and queued-node contracts."""
import ast
from copy import deepcopy
import importlib.util
import io
import json
from pathlib import Path, PurePosixPath
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LOCAL=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(LOCAL/"scripts/revision"))
import prepare_submit_stage1_v10k_released_targets_verifiedfirst_once_20261026_r1 as entry


def ram_worker(config):
    settings=("allocated_logical_cpus","scientific_physical_cores","memory_gib","minimum_live_available_memory_gib",
        "load_is_independent_veto","walltime_seconds","watchdog_seconds","heartbeat_seconds","tol","residual_gate",
        "cpu_resource_policy","max_parallel_jobs","max_jobs_per_node")
    engine=SimpleNamespace(CPU_NODES=tuple(entry.NODES))
    v3=SimpleNamespace(DirectRunError=RuntimeError,EXPECTED_HASHES={Path(k):v for k,v in config["scientific_dependencies"].items()},
        PYTHON_BIN=PurePosixPath(entry.PYTHON),RESULT_DIR_REL=PurePosixPath("results"))
    fresh=SimpleNamespace(engine=engine,v3=v3,RESOURCE_POLICY=config["cpu_resource_policy"],SETTINGS={k:config[k] for k in settings},
        validate_preparation_binding=lambda value:None,solver_environment=lambda root:{},discover_solver=lambda *args:(12,1),
        validate_compute_chain=lambda *args:{},terminate_science=lambda *args:None)
    path=LOCAL/"scripts/revision"/entry.WORKER
    spec=importlib.util.spec_from_file_location("new_four_target_ram_worker",path);module=importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules,{"stage1_v10k_seq17_half2_freshcore_worker_20261016":fresh}):spec.loader.exec_module(module)
    return module


class NewReleasedTargetDelta(unittest.TestCase):
    def test_four_actual_bindings_null_counts_unchanged_resources_and_startup_ast(self):
        worker=None
        for key,target in entry.TARGETS.items():
            c=entry.context(key);config=entry.validate_local_target(c)
            worker=ram_worker(config) if worker is None else worker
            manifest=dict(config,run_id=target["run_prefix"]+"20261026T030000Z")
            self.assertEqual(worker.validate_work_order(manifest),manifest["run_id"])
            self.assertIsNone(manifest["expected_count"])
            self.assertEqual((config["scientific_physical_cores"],config["allocated_logical_cpus"],config["memory_gib"],
                config["minimum_live_available_memory_gib"],config["load_is_independent_veto"]),(12,24,64,96,False))
            command=worker.solver_command(Path("/work"),Path("/work/solver.py"),Path("/work/stage/result"),list(range(12)),config["interval"])
            self.assertEqual([float(next(part.split("=",1)[1] for part in command if part.startswith(prefix))) for prefix in ("--lower=","--upper=")],config["interval"])
            self.assertEqual(command[command.index("--tol")+1],"1e-9")
            self.assertEqual(command[command.index("--max-relative-residual")+1],"1e-7")
            bad=deepcopy(manifest);bad["expected_count"]=124
            with self.assertRaises(RuntimeError):worker.validate_work_order(bad)
            source=(LOCAL/"scripts/revision"/entry.WORKER).read_bytes();body=json.dumps(manifest,sort_keys=True).encode()
            self.assertLess((len(source)+len(body))*4//3+1024,65536)
        lower=entry.validate_local_target(entry.context("seq18_lower2"))["scientific_binding"]
        self.assertEqual(lower["bisection"]["split"],.971875)
        self.assertFalse(lower["bisection"]["shared_midpoint_observed"])
        self.assertEqual(lower["failed_parent"]["task_id"],"t19717")
        tree=ast.parse((LOCAL/"scripts/revision"/entry.WORKER).read_bytes(),feature_version=(3,10))
        main=next(node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name=="main")
        calls={node.func.attr:(node.lineno,node.col_offset) for node in ast.walk(main) if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute)}
        self.assertLess(calls["verify_dependency_hashes"],calls["observe_cpu_placement"])
        self.assertLess(calls["observe_cpu_placement"],calls["acquire_locks"])
        for source in ((LOCAL/"scripts/revision"/entry.WORKER).read_bytes(),Path(entry.__file__).read_bytes(),Path(__file__).read_bytes(),entry.TARGET_SOURCE,entry.INSTALL_SOURCE,entry.NODE_SOURCE):
            ast.parse(source,feature_version=(3,10))

    def test_new_target_receipts_and_original_publication_loop_in_ram(self):
        config=entry.validate_local_target(entry.context("seq14_right"));worker=ram_worker(config)
        written={};commands=[]
        class Buffer(io.BytesIO):
            def fileno(self):return 99
        class MemoryPath:
            def __init__(self,value):self.path=PurePosixPath(str(value))
            def __str__(self):return self.path.as_posix()
            def __truediv__(self,value):return MemoryPath(self.path/str(value))
            def as_posix(self):return self.path.as_posix()
            def mkdir(self,**kwargs):pass
            def open(self,*args,**kwargs):return Buffer()
            def with_suffix(self,suffix):return MemoryPath(self.path.with_suffix(suffix))
            def relative_to(self,root):return self.path.relative_to(str(root))
        worker.engine.ensure_absent=lambda path:None
        worker.engine.check_interrupted=lambda *args:None
        worker.engine.utc_now=lambda:"fixed-time"
        worker.engine.RunInterruptedError=type("RamInterrupted",(Exception,),{})
        worker.engine.publish_with_signal_barrier=lambda staged,canonical,signals,after_publish:after_publish({},dict(json=str(canonical)+".json"))
        worker.v3.atomic_json_no_replace=lambda path,value:written.setdefault(str(path),value)
        worker.v3.process_start_ticks=lambda pid:1
        worker.v3.validate_staged_result=lambda *args:dict(all_records_validated=True)
        process=SimpleNamespace(pid=11,returncode=0,poll=lambda:0,wait=lambda **kwargs:0)
        def popen(command,**kwargs):commands.append(command);return process
        with patch.object(worker,"Path",MemoryPath),patch.object(worker.subprocess,"Popen",side_effect=popen),patch.object(worker.os,"fsync"), \
                patch.object(worker.signal,"getsignal",return_value=None),patch.object(worker.signal,"signal"):
            for key,target in entry.TARGETS.items():
                manifest=entry.validate_local_target(entry.context(key));manifest["run_id"]=target["run_prefix"]+"20261026T030000Z"
                closed=[];locks=SimpleNamespace(fds=tuple(range(13)),close=lambda:closed.append(True))
                code=worker.run_science(MemoryPath("/work"),MemoryPath("/work/solver.py"),manifest,manifest["run_id"],"t99999","node002",list(range(12)),list(range(24)),locks)
                self.assertEqual(code,0);self.assertEqual(len(closed),1)
                run="/work/.scheduleurm_runs/stage1_v10k/"+manifest["run_id"]
                receipt=written[run+"/receipt.json"];published=written[run+"/published.json"];exit_record=written[run+"/exit.json"]
                self.assertEqual((receipt["sequence"],receipt["prefix"],receipt["interval"]),(target["sequence"],target["prefix"],target["interval"]))
                self.assertEqual(receipt["scientific_binding"],target["scientific_binding"])
                self.assertEqual(published["validation"],dict(all_records_validated=True))
                self.assertEqual((exit_record["exit_code"],exit_record["status"]),(0,"complete"))
        self.assertEqual(len(commands),4)

    def test_queued_singleton_node_reservations_and_fresh_sole_submit(self):
        rows=[dict(id="t111",node=None,status="queued",allowed_nodes=["node002"]),dict(id="t112",node="node003",status="running",allowed_nodes=["node003"])]
        self.assertEqual(entry.reserved_nodes(rows),{"node002","node003"})
        shaped=[dict(row,signature="sensing-compressibility/v10k-test",cmd="stage1_v10k --run-id new",cpu_cores=12) for row in rows]
        shaped += [dict(shaped[0],id="t113",status="done"),dict(shaped[0],id="t114",cpu_cores=1)]
        with patch.object(entry.records,"queue_tasks",return_value=shaped):
            self.assertEqual([row["id"] for row in entry.reservation_snapshot()],["t111","t112"])
        c=entry.context("seq14_right");run=c["target"]["run_prefix"]+"20261026T030000Z"
        prepared=dict(state="NEW_TARGET_PREPARED_NOT_SUBMITTED",target_key=c["key"],signature=c["signature"],prefix=c["target"]["prefix"],interval=c["target"]["interval"],
            complete_account_nodes=list(entry.NODES),account_reconciled_for_allowed_nodes=True,worker_reobserves_and_holds_resources=True,expected_count=None,
            startup_order=entry.STARTUP_ORDER,run_id=run,allowed_nodes=["node002"],command=entry.phase_command(c,run),prepared_at_epoch=100)
        with patch.object(entry.time,"time",return_value=110),patch.object(entry,"reservation_snapshot",return_value=[]):
            argv=entry.submission_argv(c,prepared)
            self.assertEqual(argv[argv.index("--allowed-node")+1],"node002")
            self.assertEqual(argv[argv.index("--cpu")+1],"12")
            self.assertIn("OMP_NUM_THREADS=12",prepared["command"])
            bad=dict(prepared,allowed_nodes=["node002","node003"])
            with self.assertRaises(RuntimeError):entry.submission_argv(c,bad)
        with patch.object(entry.time,"time",return_value=110),patch.object(entry,"reservation_snapshot",return_value=rows):
            with self.assertRaises(RuntimeError):entry.submission_argv(c,prepared)
        with patch.object(entry,"load",side_effect=FileNotFoundError("previous sole submission absent")):
            with self.assertRaises(FileNotFoundError):entry.require_release_order(entry.context("seq16_right"))
        with patch.object(entry,"load",return_value=dict(state="NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED",task_id="t111")):
            entry.require_release_order(entry.context("seq20_right"))


if __name__=="__main__":unittest.main()
