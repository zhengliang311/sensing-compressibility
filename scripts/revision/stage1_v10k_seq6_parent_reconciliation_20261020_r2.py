"""Fixed seq6 parent scalar reconciliation; no accepted child is recomputed."""
from __future__ import annotations
import argparse
import io
import json
import math
import os
from pathlib import Path
import re
import socket
import sys
import numpy as np

ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007"
NAME = "stage1_v10k_seq6_parent_reconciliation_20261020_r2"
SNAPSHOT = ROOT + "/code_snapshots/" + NAME
BINDING = SNAPSHOT + "/configs/sequence6.json"
PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
SCHEMA = NAME
MEMORY_BYTES = 1024**3
BASE = "figures/revision/stage1_parseval_v2/tamu_resolution_20260714"
TARGETS = {6: ("all4_w10_075_080", [0.75,0.8],0.775,
    "all4_w10_07500000_07750000_recert_r3",245,
    "all4_w10_07750000_08000000_recert_r2",207,
    "seq6_07750000_08000000_r2_slurm_20261006T204120Z","19280")}
BOUNDARY_ATOL = SPECTRAL_ATOL = 1e-8
MODAL_ATOL = 1e-6
PARSEVAL_TOTAL = 15915.344416774478
IDENTITY = dict(scale_id="tamu_voltage_N10000", subset="L1+L2+L3+L4", omega=10.0,
    matrix_sha256="ce40e2cc6a0d160bc7f79b32b43a1d9abeedb91327c813589c4d7cbbfc7a28c1",
    spectral_contract="parseval_full_lifted_projector_v2")
def require(condition, message):
    if not condition:
        raise ValueError(message)


def same(record, expected, label):
    require(all(record.get(key) == value for key, value in expected.items()),
            f"{label} binding differs")


def scalar(record, key):
    value = float(record[key])
    require(math.isfinite(value), f"nonfinite {key}")
    return value


def close(actual, expected, label, absolute=1e-14):
    require(math.isclose(actual, expected, rel_tol=1e-12, abs_tol=absolute),
            f"{label} summary differs")


def compare_parent(sequence, lower_review, lower_summary, upper_publication,
                   upper_summary, parent_summary, parent_values, parent_energy,
                   upper_values, upper_energy):
    """Compare new upper modes; reuse, rather than recompute, the settled lower review."""
    require(type(sequence) is int and sequence in TARGETS, "only sequence6 is supported")
    parent, interval, boundary, lower, nl, upper, nu, run, job = TARGETS[sequence]
    for summary in (lower_summary, upper_summary, parent_summary):
        same(summary, IDENTITY, "canonical identity")
        close(scalar(summary, "parseval_total_energy"), PARSEVAL_TOTAL, "Parseval total", 1e-9)
        require(scalar(summary, "modal_energy_sum") >= 0, "negative summary energy")
    same(parent_summary, dict(interval=interval, n_eigenpairs=nl + nu), "historical parent")
    for summary, bounds, count in ((lower_summary, [interval[0], boundary], nl),
                                   (upper_summary, [boundary, interval[1]], nu)):
        same(summary, dict(status="complete", interval=bounds, n_eigenpairs=count,
             tol=1e-9, max_relative_residual_allowed=1e-7), "accepted child summary")
    same(lower_review, dict(sequence=sequence - 1, parent_prefix=parent, boundary=boundary,
        accepted_leaf_prefixes=[lower], accepted_count=nl, parent_diagnostic_count=nl + nu,
        diagnostic_lower_count=nl, boundary_review_passed=True), "settled lower review")
    for key, limit in (("spectral_match_max_abs", SPECTRAL_ATOL),
                       ("modal_match_max_abs", MODAL_ATOL)):
        require(0 <= scalar(lower_review, key) <= limit, "settled lower comparison differs")
    same(upper_publication, dict(sequence=sequence, prefix=upper, run_id=run,
        slurm_job_id=job, interval=[boundary, interval[1]], state="COMPLETED",
        json_published_last=True, tol=1e-9, residual_gate=1e-7), "upper publication")
    validation = upper_publication.get("validation", {})
    for key in ("n_eigenpairs", "eigenvalue_min", "eigenvalue_max",
                "relative_residual_max", "captured_energy_fraction"):
        require(key in validation and validation[key] == upper_summary[key],
                "original upper all-record validation differs")
    require(0 <= scalar(validation, "relative_residual_max") <= 1e-7,
            "original upper residual validation failed")
    # These are scalar mode arrays supplied by a caller, never loaded here.
    pv, pe, uv, ue = [np.asarray(array, dtype=np.float64) for array in
                     (parent_values, parent_energy, upper_values, upper_energy)]
    for values, energy, count in ((pv, pe, nl + nu), (uv, ue, nu)):
        require(values.shape == energy.shape == (count,) and
                np.all(np.isfinite(values)) and np.all(np.isfinite(energy)),
                "mode array shape/count/finite contract differs")
        require(np.all(np.diff(values) > 0), "mode spectrum is not strictly ordered")
        require(np.all(energy >= 0), "negative modal energy")
    mask = pv > boundary
    require(np.count_nonzero(pv < boundary) == nl and np.count_nonzero(mask) == nu,
            "parent diagnostic boundary split differs")
    for summary, values, energy in ((parent_summary, pv, pe), (upper_summary, uv, ue)):
        close(scalar(summary, "eigenvalue_min"), float(values[0]), "mode minimum")
        close(scalar(summary, "eigenvalue_max"), float(values[-1]), "mode maximum")
        close(scalar(summary, "modal_energy_sum"), float(np.sum(energy)), "mode energy", 1e-9)
    left = scalar(lower_summary, "eigenvalue_max")
    close(scalar(lower_review, "left_max"), left, "settled left maximum")
    close(scalar(lower_review, "right_min"), float(pv[mask][0]), "diagnostic right minimum")
    close(scalar(lower_review, "gap"), float(pv[mask][0]) - left, "settled boundary gap")
    require(scalar(lower_summary, "eigenvalue_min") > interval[0] + BOUNDARY_ATOL
            and left < boundary - BOUNDARY_ATOL and uv[0] > boundary + BOUNDARY_ATOL
            and pv[nl - 1] < boundary - BOUNDARY_ATOL and pv[nl] > boundary + BOUNDARY_ATOL
            and pv[0] > interval[0] + BOUNDARY_ATOL
            and max(pv[-1], uv[-1]) < interval[1] - BOUNDARY_ATOL,
            "declared coverage boundary intersects the spectrum")
    spectral = float(np.max(np.abs(uv - pv[mask])))
    modal = float(np.max(np.abs(ue - pe[mask])))
    require(spectral <= SPECTRAL_ATOL and modal <= MODAL_ATOL,
            "upper per-mode parent comparison differs")
    child_energy = scalar(lower_summary, "modal_energy_sum") + float(np.sum(ue))
    return dict(state="PREPARATION_ONLY", execution_status="HPC_FILE_BINDING/SLURM_ENTRY_PENDING",
        scientific_execution_authorized=False, sequence=sequence, parent_prefix=parent,
        child_prefixes=[lower, upper], parent_interval=list(interval), boundary=boundary,
        child_count=nl + nu, parent_diagnostic_count=pv.size, count_difference=0,
        boundary_gap=float(uv[0]) - left, spectral_match_max_abs=spectral,
        modal_match_max_abs=modal, child_modal_energy_sum=child_energy,
        parent_diagnostic_modal_energy_sum=float(np.sum(pe)),
        total_modal_energy_difference=child_energy - float(np.sum(pe)),
        upper_modal_energy_difference=float(np.sum(ue)) - float(np.sum(pe[mask])))



def fixed_paths():
    parent, _, _, lower, _, upper, _, run, _ = TARGETS[6]
    return dict(lower_summary=f"{BASE}/v10k_slepc_slices_r2/{lower}.json",
        upper_publication=f".slurm_runs/stage1_v10k/{run}/published.json",
        upper_summary=f"{BASE}/v10k_slepc_slices_r2/{upper}.json",
        upper_npz=f"{BASE}/v10k_slepc_slices_r2/{upper}.npz",
        parent_summary=f"{BASE}/v10k_slepc_slices/{parent}.json",
        parent_npz=f"{BASE}/v10k_slepc_slices/{parent}.npz")


def validate_binding(binding):
    require(binding.get("schema")==SCHEMA and binding.get("sequence")==6, "fixed seq6 manifest required")
    require(binding.get("runtime")==dict(python_executable=PYTHON,python_version="3.10.14",numpy_version="2.1.3"),"runtime binding differs")
    files=binding["files"];require(set(files)==set(fixed_paths()),"fixed six roles required")
    for role,relative in fixed_paths().items():
        record=files[role]
        require(record.get("path")==ROOT+"/"+relative and record.get("max_bytes")==65536,"fixed seq6 path/bound differs")
        if role=="upper_npz":
            require(record.get("size_source")=="FIRST_PREPARATION_METADATA_OBSERVATION","upper archive size is not an invented observation")
        else:
            require(type(record.get("size")) is int and 0<record["size"]<=65536,"original known size differs")
    return files


def read_scalar_file(record):
    with Path(record["path"]).open("rb") as stream:body=stream.read(record["max_bytes"]+1)
    require(0<len(body)<=record["max_bytes"],"small original scalar file missing/oversized")
    if "size" in record:require(len(body)==record["size"],"original scalar file size changed")
    return body


def compare_bound(binding, read=read_scalar_file):
    files=validate_binding(binding)
    metadata={role:json.loads(read(record)) for role,record in files.items() if not role.endswith("npz")}
    pub=metadata["upper_publication"]
    for role,suffix in (("upper_summary","json"),("upper_npz","npz")):
        require(pub["canonical"][suffix]==files[role]["path"] and pub["sha256"][suffix]==files[role]["sha256"],
                "existing accepted upper publication identity differs")
    values=[]
    for role in ("parent_npz","upper_npz"):
        with np.load(io.BytesIO(read(files[role])),allow_pickle=False) as archive:
            values.extend((archive["eigenvalues"].copy(),archive["modal_energy"].copy()))
    result=compare_parent(6,binding["settled_lower_comparison"],metadata["lower_summary"],pub,
        metadata["upper_summary"],metadata["parent_summary"],*values)
    return {key:value for key,value in result.items()
        if key not in ("state","execution_status","scientific_execution_authorized")}


def write_new(path,value):
    body=(json.dumps(value,sort_keys=True,allow_nan=False)+"\n").encode()
    require(len(body)<=65536,"small parent output exceeds bound")
    with path.open("xb") as stream:stream.write(body);stream.flush();os.fsync(stream.fileno())


def run(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binding",type=Path,required=True)
    args=parser.parse_args(argv)
    node=socket.gethostname().split(".",1)[0];task=os.environ.get("SCHEDULEURM_TASK_ID","")
    require(node in tuple(f"node{i:03d}" for i in range(1,7)) and (os.getuid(),os.getgid())==(1004,1008)
        and re.fullmatch(r"t\d+",task) is not None and bool(os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")),
        "actual Scheduleurm CPU-node identity required")
    require(Path.cwd().resolve()==Path(ROOT).resolve() and Path(__file__).resolve()==Path(SNAPSHOT+"/"+NAME+".py").resolve()
        and args.binding.resolve()==Path(BINDING).resolve() and Path(sys.executable).resolve()==Path(PYTHON).resolve(),
        "fixed new worker/cwd/runtime/binding differs")
    require((sys.version.split()[0],np.__version__)==("3.10.14","2.1.3"),"actual Python/NumPy differs")
    require(all(os.environ.get(key)=="1" for key in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS")),"BLAS1 required")
    available=next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    require(available>=1048576 and len(os.sched_getaffinity(0))>=1,"oneCPU/1GiB live resources required")
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,MEMORY_BYTES))
    with args.binding.open("rb") as stream:body=stream.read(65537)
    require(0<len(body)<=65536,"small fixed seq6 binding required")
    binding=json.loads(body);validate_binding(binding)
    output=Path(ROOT)/"logs"/NAME;output.mkdir()
    identity=dict(schema=SCHEMA,sequence=6,scheduler_task_id=task,node=node,uid=1004,gid=1008,
        runtime=binding["runtime"],cpu_count=1,virtual_limit_bytes=MEMORY_BYTES)
    write_new(output/"intent.json",dict(identity,state="CONSUMED_BEFORE_NEW_SEQ6_PARENT_COMPARISON"))
    result=compare_bound(binding)
    report=dict(identity,state="SEQ6_PARENT_SCALAR_COMPARISON_COMPLETE_PENDING_INDEPENDENT_ACCEPTANCE",comparison=result,
        original_lower_comparison_reused=True,settled_lower_npz_read=False,scalar_fields_read=["eigenvalues","modal_energy"],
        residual_validator_repeated=False,existing_file_pins_reused=True,original_file_hashes_recomputed=False,
        new_eigensolver_run=False,scientific_execution=True,scientific_acceptance=False,full_Stage1_or_energy_promoted=False)
    write_new(output/"complete.json",report);print(json.dumps(report,sort_keys=True,allow_nan=False))
    return 0


if __name__=="__main__":
    raise SystemExit(run())

