"""First synthetic RAM contracts for the new lower-child terminal scope."""
import base64
from contextlib import ExitStack, redirect_stdout
import io
import json
from pathlib import Path, PurePosixPath
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import readback_stage1_v10k_seq18_lower1_t18549_once_20261023_r1 as new


def synthetic_originals(residual=7.561279756505327e-8, minimum=.9625058426192565):
    manifest = dict(scientific_dependencies={"fixed_source": "synthetic_existing_binding"},
        bisection=dict(split=.96875, child_index=1, upper_state="HOLD"), failed_parent=dict(task_id="t13492"),
        prescience_predecessor=dict(task_id="t18098"), startup_order=["verify_dependency_hashes", "observe_cpu_placement"],
        real_boundary=dict(boundary=.9625))
    shared = dict(new.common_identity(), dependency_sha256=manifest["scientific_dependencies"],
        **{key: manifest[key] for key in ("bisection", "failed_parent", "prescience_predecessor", "startup_order", "real_boundary")})
    canonical = dict(status="complete", scale_id="tamu_voltage_N10000", subset="L1+L2+L3+L4", system="power", layer_count=4,
        spectral_contract="parseval_full_lifted_projector_v2", backend="slepc-3.14.2-krylovschur-spectrum-slicing",
        matrix_sha256="ce40e2cc6a0d160bc7f79b32b43a1d9abeedb91327c813589c4d7cbbfc7a28c1",
        cache_path="data/path_b_cache_fullscale/tamu_voltage_full2016_N10000.pkl", matrix_shape=[40000, 40000], matrix_nnz=67942238,
        omega=10., tol=1e-9, max_relative_residual_allowed=1e-7, interval=new.INTERVAL, n_eigenpairs=119,
        validation=dict(performed=False, reason="not requested"), eigenvalue_min=minimum, eigenvalue_max=.9686627669865958,
        relative_residual_max=residual, parseval_total_energy=15915.344416774478, modal_energy_sum=120.16498035928143,
        captured_energy_fraction=120.16498035928143/15915.344416774478, eps_converged_reason=1, eps_iteration_count=8)
    validation = {key: canonical[key] for key in ("n_eigenpairs", "eigenvalue_min", "eigenvalue_max", "relative_residual_max", "captured_energy_fraction")}
    pub = dict(shared, state="COMPLETED", json_published_last=True, validation=validation,
        canonical=dict(json=str(new.CANONICAL.with_suffix(".json")), npz=str(new.CANONICAL.with_suffix(".npz")), time=str(new.CANONICAL)+".time.txt"))
    worker = dict(shared, state="RUNNING", exit_code=0, solver_returncode=0, status="complete", reason="scientific_result_published", cleanup_error=None)
    solver = new.dispatch.ROOT + "/code_snapshots/stage1_v10k_seq17_half1_direct_20261015/scripts/revision/stage1_slepc_spectrum_slice.py"
    command = new.dispatch.PYTHON + " -u " + solver + " --lower=0.96250000000000002 --upper=0.96875 --tol 1e-9 --max-relative-residual 1e-7 --out-prefix .scheduleurm_runs/stage1_v10k/" + new.RUN + "/staging/" + new.dispatch.PREFIX
    files = {"run_exit.json": json.dumps(worker).encode(), "run_published.json": json.dumps(pub).encode(),
        "claim_complete.json": json.dumps(pub).encode(), "canonical.json": json.dumps(canonical).encode(),
        "canonical.time.txt": ('\tCommand being timed: "'+command+'"\n\tExit status: 0\n').encode(),
        "solver.stdout.log": ('SLEPc original setup\n'+json.dumps(dict(event="slepc_solve_complete", n_eigenpairs=119))+'\n'+json.dumps(canonical, indent=2)+'\n').encode(),
        "solver.stderr.log": b""}
    return files, manifest


class Seq18TerminalDelta(unittest.TestCase):
    def test_fixed_actual_binding_and_exact_seven_no_npz_scope(self):
        prepared = dict(state="SEQ18_PREPARED_NOT_SUBMITTED", run_id=new.RUN, prefix=new.dispatch.PREFIX, interval=new.INTERVAL,
            command=new.dispatch.phase_command(new.RUN), allowed_nodes=["node002", "node003"])
        receipt = dict(prepared, state="SEQ18_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED", task_id=new.TASK)
        task = dict(id=new.TASK, node=new.NODE, status="done", exit_code=0, signature=new.dispatch.SIGNATURE,
            cmd=prepared["command"], cwd=new.dispatch.ROOT, exit_status_path="/memory/exit", exit_status_token="memory-token", log_path="/memory/log")
        self.assertIsNotNone(new.bind_candidate(receipt, prepared, task))
        task["status"] = "running"
        self.assertIsNone(new.bind_candidate(receipt, prepared, task))
        files, _ = synthetic_originals()
        report = dict(state="SEQ18_LOWER_SEVEN_SMALL_ORIGINALS_CAPTURED_PENDING_ACCEPTANCE", original_bytes=sum(map(len,files.values())),
            originals=[dict(name=name, remote_path=new.remote_paths()[name], bytes=len(files[name]), data_base64=base64.b64encode(files[name]).decode()) for name in new.NAMES])
        self.assertEqual(new.decode_originals(report), files)
        self.assertFalse(any(name.endswith(".npz") for name in new.decode_originals(report)))
        report["originals"][0]["remote_path"] += ".npz"
        with self.assertRaises(ValueError):
            new.decode_originals(report)

    def test_child_only_qualification_and_original_residual_boundary_gates(self):
        files, manifest = synthetic_originals()
        accepted = new.qualify_originals(files, manifest)
        self.assertEqual(accepted["verdict"], "PASS_CHILD_ONLY")
        self.assertFalse(accepted["upper_ready"])
        self.assertEqual(accepted["upper_real_right_neighbor"], "UNOBSERVED")
        bad_residual, manifest = synthetic_originals(residual=1.01e-7)
        with self.assertRaises(ValueError):
            new.qualify_originals(bad_residual, manifest)
        bad_boundary, manifest = synthetic_originals(minimum=.9625+1e-10)
        with self.assertRaises(ValueError):
            new.qualify_originals(bad_boundary, manifest)

    def test_failed_original_only_reads_exit_and_four_kib_log(self):
        opened=[]; bodies={"/memory/exit":b"1\t100.0\tmemory-token\n", "/memory/log":b"original failure\n"*600}
        class MemoryPath:
            def __init__(self,value):self.value=PurePosixPath(str(value))
            def __str__(self):return str(self.value)
            def __truediv__(self,value):return MemoryPath(self.value/value)
            def open(self,mode):
                opened.append(str(self))
                if mode!="rb" or str(self) not in bodies:raise AssertionError("no partial canonical/NPZ/array access")
                return io.BytesIO(bodies[str(self)])
        argv=["memory-source",new.NODE,new.TASK,"/memory/exit","memory-token","/memory/log",new.dispatch.ROOT,new.RUN,new.dispatch.PREFIX,json.dumps(new.common_identity())]
        captured=io.StringIO()
        with ExitStack() as stack:
            stack.enter_context(patch("pathlib.Path",MemoryPath));stack.enter_context(patch("socket.gethostname",return_value=new.NODE))
            stack.enter_context(patch("os.getuid",return_value=1004,create=True));stack.enter_context(patch("os.getgid",return_value=1008,create=True))
            stack.enter_context(patch.object(sys,"argv",argv))
            with redirect_stdout(captured):exec(compile(new.SOURCE,"<new-seq18-failed-source-RAM>","exec"),{})
        result=json.loads(captured.getvalue())
        self.assertEqual(opened,["/memory/exit","/memory/log"])
        self.assertFalse(result["complete_read"])
        self.assertEqual(len(result["log_tail"].encode()),4096)
        self.assertNotIn("originals",result)


if __name__=="__main__":unittest.main()
