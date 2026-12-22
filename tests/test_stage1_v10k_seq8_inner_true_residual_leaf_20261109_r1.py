"""New memory/AST contracts only; no numerical run, installation or remote access.

Failures stop this new entry: wrong library/inner marker, historical occupancy
mistaken for a new opportunity, oversized install wire, or stale resource facts.
"""
import ast
import base64
import copy
import importlib.util
import io
import json
from pathlib import Path, PurePosixPath
from fnmatch import fnmatch
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
NAME="stage1_v10k_seq8_inner_true_residual_leaf_20261109_r1"
WORKER=ROOT/"scripts/revision"/(NAME+".py")
SOLVER=ROOT/"scripts/revision/stage1_v10k_seq8_inner_true_residual_solve_20261109_r1.py"
CONTROLLER=ROOT/"scripts/revision/prepare_submit_stage1_v10k_seq8_inner_true_residual_leaf_once_20261109_r1.py"
CONFIG=ROOT/"configs"/(NAME+".json")
spec=importlib.util.spec_from_file_location("new_leaf_test",WORKER)
worker=importlib.util.module_from_spec(spec); spec.loader.exec_module(worker)


def function(path,name,namespace):
    tree=ast.parse(path.read_text(encoding="utf-8"))
    node=next(row for row in tree.body if isinstance(row,ast.FunctionDef) and row.name==name)
    module=ast.Module(body=[node],type_ignores=[])
    exec(compile(module,str(path),"exec"),namespace)
    return namespace[name]


class MemoryPath:
    entries=set()
    def __init__(self,value):
        self.path=PurePosixPath(str(value).replace("\\","/"))
    def __truediv__(self,value): return MemoryPath(self.path/str(value).replace("\\","/"))
    def __str__(self): return str(self.path)
    def relative_to(self,root): return self.path.relative_to(root.path)
    def exists(self): return str(self) in self.entries
    def glob(self,pattern):
        return [MemoryPath(p) for p in self.entries
                if PurePosixPath(p).parent==self.path and fnmatch(PurePosixPath(p).name,pattern)]


class ResolvePath(PurePosixPath):
    def resolve(self): return self


class NewLeafTests(unittest.TestCase):
    def test_new_source_embedded_admission_and_three_member_wire(self):
        texts={p:p.read_text(encoding="utf-8") for p in (WORKER,SOLVER,CONTROLLER)}
        trees={p:ast.parse(text,feature_version=(3,10)) for p,text in texts.items()}
        for key in ("TARGET_SOURCE","NODE_SOURCE"):
            node=next(n for n in trees[CONTROLLER].body if isinstance(n,ast.Assign)
                and any(isinstance(t,ast.Name) and t.id==key for t in n.targets)
                and isinstance(n.value,ast.Constant))
            ast.parse(node.value.value,feature_version=(3,10))
        config=json.loads(CONFIG.read_text(encoding="utf-8"))
        worker.validate_definition(config)
        wrong=copy.deepcopy(config);wrong["expected_count"]=73
        with self.assertRaises(RuntimeError): worker.validate_definition(wrong)
        config["run_id"]=worker.RUN_PREFIX+"20261109T120000Z"
        bodies=(WORKER.read_bytes(),SOLVER.read_bytes(),(json.dumps(config,sort_keys=True,allow_nan=False)+"\n").encode())
        names=(worker.WORKER_NAME,worker.SOLVER_NAME,"configs/target.json")
        wire=json.dumps([dict(name=name,bytes=len(body),body_base64=base64.b64encode(body).decode("ascii"))
                        for name,body in zip(names,bodies)]).encode("ascii")
        self.assertLessEqual(len(wire),65536)
        source=texts[SOLVER]
        self.assertLess(source.index("runtime = actual_runtime_binding()"),source.index("row, cache = legacy.load_scale"))
        self.assertLess(source.index("eps.setFromOptions()"),source.index("eps.setTrueResidual(True)"))
        self.assertLess(source.index("eps.setTrueResidual(True)"),source.index("eps.setUp()"))

    def test_new_library_priority_preserves_original_threads(self):
        old={"SLEPC_DIR":"/old","LD_LIBRARY_PATH":"/old/lib","OMP_NUM_THREADS":"12","PETSC_ARCH":"test"}
        fake=SimpleNamespace(fresh=SimpleNamespace(solver_environment=lambda root:dict(old)))
        with patch.object(worker,"core_module",return_value=fake):
            env=worker.solver_environment(worker.ROOT)
        self.assertEqual(env["SLEPC_DIR"],worker.NEW_SOURCE.as_posix())
        self.assertEqual(env["OMP_NUM_THREADS"],"12")
        self.assertTrue(env["LD_LIBRARY_PATH"].startswith(str(worker.NEW_LIBRARY.parent)+":"))
        self.assertEqual(old["SLEPC_DIR"],"/old")

    def test_actual_runtime_mapping_rejects_original_slepc(self):
        namespace=dict(Path=ResolvePath,re=__import__("re"),
            NEW_SLEPC=ResolvePath("/new/libslepc.so.3.14.2"),
            ORIGINAL_PETSC=ResolvePath("/original/libpetsc.so.3.14.0"),
            METHOD=worker.METHOD,sys=SimpleNamespace(version="3.10.14 other"),
            np=SimpleNamespace(__version__="2.1.3"),
            SLEPc=SimpleNamespace(Sys=SimpleNamespace(getVersion=lambda:(3,14,2))),
            PETSc=SimpleNamespace(Sys=SimpleNamespace(getVersion=lambda:(3,14,0)),
                COMM_WORLD=SimpleNamespace(getSize=lambda:1)))
        check=function(SOLVER,"actual_runtime_binding",namespace)
        maps="a b c d e /new/libslepc.so.3.14.2\na b c d e /original/libpetsc.so.3.14.0\n"
        namespace["open"]=lambda *a,**k:io.StringIO(maps)
        self.assertTrue(check()["mapped_before_scientific_cache_and_matrix"])
        maps=maps.replace("/new/","/original/")
        with self.assertRaises(RuntimeError): check()

    def test_this_scientific_marker_requires_actual_phase_and_inner_one(self):
        namespace=dict(sys=SimpleNamespace(stdout=SimpleNamespace(flush=lambda:None)),MARKER=worker.MARKER)
        check=function(SOLVER,"inner_evidence_from_own_stdout",namespace)
        body=('{"event": "slepc_setup_start"}\n'+worker.MARKER+' outer=1 inner=1\n'+
              '{"event": "slepc_solve_complete"}\n').encode()
        namespace["open"]=lambda *a,**k:io.BytesIO(body)
        self.assertFalse(check()["synthetic_evidence_reused"])
        body=body.replace(b"inner=1",b"inner=0")
        with self.assertRaises(RuntimeError):check()
        body=(worker.MARKER+' outer=1 inner=1\n{"event": "slepc_setup_start"}\n{"event": "slepc_solve_complete"}\n').encode()
        with self.assertRaises(RuntimeError):check()

    def test_outer_publication_requires_matching_actual_method_summary(self):
        runtime=dict(method=worker.METHOD,new_slepc_mapped=worker.NEW_LIBRARY.as_posix(),
            original_petsc_mapped=worker.PETSC_LIBRARY.as_posix(),python="3.10.14",numpy="2.1.3",
            petsc=[3,14,0],slepc=[3,14,2],numpy_imported_first=True,mapped_before_scientific_cache_and_matrix=True)
        inner=dict(marker=worker.MARKER,outer=1,inner=1,occurrences=1,
            observed_in_this_scientific_process_stdout=True,synthetic_evidence_reused=False)
        metadata=dict(numerical_method=worker.METHOD,scientific_runtime_binding=runtime,inner_true_residual_observation=inner)
        body=(worker.MARKER+" outer=1 inner=1\n").encode()
        path=SimpleNamespace(open=lambda *a,**k:io.BytesIO(body))
        self.assertEqual(worker.qualify_scientific_method(path,metadata)["numerical_method"],worker.METHOD)
        bad=copy.deepcopy(metadata);bad["inner_true_residual_observation"]["synthetic_evidence_reused"]=True
        with self.assertRaises(RuntimeError):worker.qualify_scientific_method(path,bad)
        bad=copy.deepcopy(metadata);bad["scientific_runtime_binding"]["new_slepc_mapped"]="/old"
        with self.assertRaises(RuntimeError):worker.qualify_scientific_method(path,bad)

    def test_known_failed_coordinate_is_not_blanket_occupancy_exception(self):
        root=MemoryPath("/r")
        oldrun=root/(".scheduleurm_runs/stage1_v10k/"+worker.FAILED["run_id"])
        oldclaim=root/(".scheduleurm_claims/stage1_v10k/"+worker.FAILED["prefix"])
        MemoryPath.entries={str(oldrun),str(oldclaim),str(root/worker.SNAPSHOT)}
        identity=dict(scheduler_task_id="t28740",run_id=worker.FAILED["run_id"],
            prefix=worker.FAILED["prefix"],node="node002",interval=[.9875,.990625],sequence=8)
        exit_record=dict(identity,status="solver_failed",exit_code=1,solver_returncode=1,cleanup_error=None)
        data={str(oldrun/"exit.json"):exit_record,str(oldclaim/"claim.json"):identity}
        with patch.object(worker,"small_json",side_effect=lambda p:data[str(p)]):
            self.assertEqual(worker.reconcile_coordinate(root,True)["unknown_coordinate_paths"],[])
            MemoryPath.entries.add(str(root/".scheduleurm_runs/stage1_v10k/unknown_09875000_09906250"))
            with self.assertRaises(RuntimeError):worker.reconcile_coordinate(root,True)
            MemoryPath.entries.remove(str(root/".scheduleurm_runs/stage1_v10k/unknown_09875000_09906250"))
            exit_record["exit_code"]=0
            with self.assertRaises(RuntimeError):worker.reconcile_coordinate(root,True)

    def test_original_queue_exception_and_local_monotonic_freshness(self):
        old=dict(signature="old",command="original command")
        namespace=dict(worker=worker,read_record=lambda path:old)
        check=function(CONTROLLER,"known_failed_queue_row",namespace)
        row=dict(id="t28740",status="failed",signature="old",cmd="original command")
        self.assertTrue(check(row))
        self.assertFalse(check(dict(row,status="running")))
        self.assertFalse(check(dict(row,id="t99999")))
        self.assertFalse(check(dict(row,cmd="different command")))
        now=[100.0]
        namespace=dict(time=SimpleNamespace(monotonic=lambda:now[0],time=lambda:-999999.))
        check=function(CONTROLLER,"require_fresh_account_window",namespace)
        check(0.0)
        now[0]=121.
        with self.assertRaises(RuntimeError):check(0.0)


if __name__=="__main__":
    unittest.main()
