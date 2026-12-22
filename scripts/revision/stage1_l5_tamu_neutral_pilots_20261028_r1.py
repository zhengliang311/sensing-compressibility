"""Two original L5-alone coordinates using accepted lossless neutral inputs."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import sys
import time

NAME="stage1_l5_tamu_neutral_pilots_20261028_r1"
ROOT=Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT=ROOT/"code_snapshots"/NAME
ORIGINAL=ROOT/"code_snapshots/stage1_l5_missing_three_scales_20261020_r2"
TOOL=Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/software_readers/tamu_py311_pd302_glibc217_20261025_r1")
EXPORT=TOOL/"software_checks/tamu_neutral_export_20261028_r1"
LOADER=EXPORT/"tamu_l5_neutral_loader_20261028_r1.py"
CONVERSION_COMPLETE=EXPORT/"result/complete.json"
PYTHON=Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
PILOTS=("tamu_load__L5__w1","tamu_v2k__L5__w1")
ACCEPTANCE_STATE="LOSSLESS_NEUTRAL_CACHES_AND_ORIGINAL_RUNTIME_SOFTWARE_ACCEPTED"


def import_file(name,path):
    spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def validate_conversion_value(config,loader,complete):
    proof=config["accepted_neutral"]
    wanted=dict(state=ACCEPTANCE_STATE,neutral_schema=loader.SCHEMA,neutral_root=loader.NEUTRAL.as_posix(),cases=["tamu_load","tamu_v2k"],
        original_core_runtime=loader.EXACT_CORE_RUNTIME,node="node002",main="PASS",independent="PASS",scientific_acceptance=False)
    if any(proof.get(key)!=value for key,value in wanted.items()) or not re.fullmatch(r"t\d+",proof.get("task_id","")):
        raise RuntimeError("actual main and independent lossless-conversion/old-consumer acceptance required")
    expected=dict(state="TWO_TAMU_NEUTRAL_CACHES_LOSSLESS_AND_ORIGINAL_RUNTIME_CANDIDATE",schema="tamu_neutral_export_20261028_r1",
        task_id=proof["task_id"],neutral_schema=loader.SCHEMA,native_pickle_load_count=2,native_roundtrip_load_count=2,original_runtime_consumer_count=2)
    if any(complete.get(key)!=value for key,value in expected.items()):raise RuntimeError("accepted original export identity/count binding differs")
    if [row.get("key") for row in complete.get("cases",[])]!=["tamu_load","tamu_v2k"]:raise RuntimeError("accepted original two-case order differs")
    for row in complete["cases"]:
        item=config["cases"][row["key"]];native=row.get("native_roundtrip",{});consumer=row.get("original_runtime_consumer",{});result=consumer.get("result",{})
        if (row.get("source_cache"),row.get("source_bytes"),row.get("neutral_directory"),row.get("N"),row.get("T"))!=(
                item["cache"],item["observed_cache_bytes"],item["neutral_directory"],item["N"],item["T"]):raise RuntimeError("accepted original neutral case binding differs")
        if any(native.get(key)!=value for key,value in dict(primitive_arrays_compared=8,unique_csr_compared=16,csr_component_arrays_compared=48,exact=True).items()):
            raise RuntimeError("accepted native lossless roundtrip binding differs")
        if ((consumer.get("returncode"),consumer.get("stderr"),result.get("state"),result.get("case"),result.get("case_dir"),result.get("complete_cache_contract_verified"),result.get("pickle_read"),result.get("scientific_execution"))!=(
                0,"",loader.SOFTWARE_STATE,row["key"],item["neutral_directory"],True,False,False)
                or any(result.get("runtime",{}).get(key)!=value for key,value in loader.EXACT_CORE_RUNTIME.items())):
            raise RuntimeError("accepted complete original-runtime consumer binding differs")
    return proof


def conversion_binding(config,loader):
    with CONVERSION_COMPLETE.open("rb") as stream:body=stream.read(32769)
    if not 0<len(body)<=32768:raise RuntimeError("accepted small neutral export complete absent/oversized")
    return validate_conversion_value(config,loader,json.loads(body))


def execute(row,config,*,task,node,old,s1,l5,loader,np,scipy,pandas):
    target=row["target"];item=config["cases"][target["case"]];output=Path(target["output"]);output.mkdir();started=time.monotonic()
    cache=loader.load_case(item["neutral_directory"])
    signal=np.asarray(cache["X"],dtype=np.float64)
    if signal.shape!=(item["T"],item["N"]) or not np.isfinite(signal).all():raise ValueError("original static signal axes/finiteness differ")
    signal=signal-signal.mean(axis=0,keepdims=True)
    temporal,metrics=l5.collapse_layer5(cache,"stable")
    layers=s1.layer_laplacians(cache);layers["L5"]=s1.sparse_normalized_laplacian(temporal)
    selected=[layers[name] for name in target["subset"].split("+")]
    operator,values,basis,complete,solver_call=old.decomposition(selected,cap=item["n_modes_max"],omega=target["omega"],s1=s1)
    quality=old.same_decomposition_quality(operator,values,basis,np=np)
    if not quality["finite"]:raise ValueError("new original L5 decomposition contains nonfinite arrays")
    energy,total=s1.spectral_energy_from_evecs(signal,basis,len(selected))
    ranks,resolved,captured=s1.projector_effective_bandwidths(values,energy,total,spectrum_complete=complete)
    eps_results=[dict(epsilon=eps,r_super=int(ranks[eps]),k_star=float(ranks[eps]/len(selected)),rho=float(1-ranks[eps]/(item["N"]*len(selected))),
        resolved=bool(resolved[eps]),cap_hit=not bool(resolved[eps])) for eps in s1.EPSILONS]
    baselines=old.baseline_rows(ORIGINAL/item["snapshot_baseline"],item)
    report=dict(schema=NAME,state="TAMU_NEUTRAL_L5_PILOT_CANDIDATE_PUBLISHED",target=target,scheduler_task_id=task,node=node,uid=1004,gid=1008,
        scope=config["scope"],original_failed_task_id=row["original_failed_task_id"],original_failed_output_preserved=row["original_output"],
        original_native_reader_output_preserved=row["native_reader_output"],source_cache=item["cache"],source_neutral_directory=item["neutral_directory"],
        accepted_neutral=config["accepted_neutral"],original_scientific_adapter=str(ORIGINAL/"stage1_l5_missing_three_scales_20261020_r2.py"),
        baseline_reference=str(ORIGINAL/item["snapshot_baseline"]),baseline_rows_reused_without_recomputation=baselines,N=item["N"],T=item["T"],
        subset_size=len(selected),n_modes_max=item["n_modes_max"],modes_returned=len(values),spectrum_complete=bool(complete),solver_call=solver_call,
        spectral_contract=s1.SPECTRAL_CONTRACT,captured_energy_fraction=float(captured),total_full_lifted_energy=float(total),results=eps_results,
        layer5_metrics={key:float(value) if np.isfinite(value) else None for key,value in metrics.items()},quality=quality,elapsed_seconds=time.monotonic()-started,
        runtime=dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__,pandas=pandas.__version__),
        numerical_package_paths=dict(numpy=np.__file__,scipy=scipy.__file__),decomposition_count=1,epsilon_decompositions_shared=True,
        neutral_complete_load=True,original_pickle_read=False,graph_refit=False,static_baseline_recomputed=False,new_hashes_computed=False,
        arrays_published=False,stage1b_or_stage2_science=False,source_cache_modified=False,neutral_source_modified=False,shared_environment_upgrade=False,
        remaining21_released=False,scientific_acceptance=False,global_count_promotion=False)
    text=json.dumps(report,sort_keys=True,allow_nan=False)
    if len(text.encode())>32768:raise RuntimeError("new L5 pilot scalar report exceeds32KiB")
    with (output/"complete.json").open("x",encoding="utf-8") as stream:stream.write(text+"\n")
    return report


def run(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--key",required=True);parser.add_argument("--write",action="store_true");args=parser.parse_args(argv)
    if not args.write:return dict(state="TAMU_NEUTRAL_TWO_PILOTS_PREPARED_NOT_EXECUTED",key=args.key),0
    node,task=socket.gethostname().split(".",1)[0],os.environ.get("SCHEDULEURM_TASK_ID","")
    if ((node not in ("node002","node003","node006")) or (os.getuid(),os.getgid())!=(1004,1008) or not re.fullmatch(r"t\d+",task)
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path(sys.executable).resolve()!=PYTHON.resolve() or Path.cwd().resolve()!=ROOT.resolve()
            or Path(__file__).resolve()!=(SNAPSHOT/(NAME+".py")).resolve()
            or any(os.environ.get(name)!="2" for name in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
        raise RuntimeError("fixed original runtime/two-CPU scheduled neutral pilot context required")
    config=json.loads((SNAPSHOT/(NAME+".json")).read_text())
    if config.get("schema")!=NAME or args.key not in PILOTS or config.get("original_snapshot")!=str(ORIGINAL) or config.get("remaining21_released") is not False:
        raise RuntimeError("fixed two original L5-alone neutral work order required")
    rows=[row for row in config["pilots"] if row["target"]["key"]==args.key]
    if len(rows)!=1 or rows[0]["target"]["subset"]!="L5" or rows[0]["target"]["omega"]!=1:raise RuntimeError("only unchanged L5-alone omega1 pilots released")
    available=next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    if len(os.sched_getaffinity(0))<2 or available<8388608:raise RuntimeError("original2CPU/8GiB pilot admission held")
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(8589934592,8589934592))
    loader=import_file("accepted_tamu_neutral_loader",LOADER);loader.original_runtime();conversion_binding(config,loader)
    sys.path.insert(0,str(ORIGINAL))
    import numpy as np
    import scipy
    import pandas
    from scripts.revision import stage1_fullscale_sweep as s1
    from scripts.revision import stage1_l5_ablation as l5
    old=import_file("unchanged_original_static_l5_adapter",ORIGINAL/"stage1_l5_missing_three_scales_20261020_r2.py")
    for name,module in (("numpy",np),("scipy",scipy)):
        if Path(module.__file__).resolve()!=Path(config["original_numerical_paths"][node][name]).resolve():raise RuntimeError("original numerical package path changed")
    for module,relative in ((s1,"scripts/revision/stage1_fullscale_sweep.py"),(l5,"scripts/revision/stage1_l5_ablation.py")):
        if Path(module.__file__).resolve()!=(ORIGINAL/relative).resolve():raise RuntimeError("original installed L5 mathematical source differs")
    return execute(rows[0],config,task=task,node=node,old=old,s1=s1,l5=l5,loader=loader,np=np,scipy=scipy,pandas=pandas),0


if __name__=="__main__":
    report,code=run();print(json.dumps(report,sort_keys=True,allow_nan=False),flush=True);raise SystemExit(code)
