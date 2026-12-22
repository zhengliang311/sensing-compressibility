"""One adopted SimBench training-ID partition; no observation or basis reads."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import numpy as np

NAME = "stage2_simbench_l0_random_sentinel_ids_20261112_r1"
STATE = "ADOPTED_SIMBENCH_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = ROOT.parent / "conda_envs/scomp-py310/bin/python"
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
CASE, CASES = "simbench_l0", ("simbench_l0",)
ADOPTION = "logs/stage2_simbench_l0_random_sentinel_rule_adopted_20261112_r1.json"
GUIDANCE = ROOT / "data/stage2_simbench_power_l0_guidance_deployment_formal_20260913_r2"
TRAINING = ROOT / "data/stage2_simbench_power_l0_boundary_v1/training_graph_input"
GUIDANCE_SCHEMA = "stage2_simbench_power_l0_stage1_guidance_v1"
N, K, COUNT, CAPACITY = 1942, 81, 195, 1747
SEED = (20261112,104,0)
BUDGETS = (39,41,61,81,97,101,122,162,194,243,291,324,388,583,971,1359)
MEMORY_BYTES = 1024**3
NODES = tuple("node%03d" % i for i in range(1,7))


def specification(case=CASE):
    if case != CASE: raise ValueError("only the adopted SimBench L0 partition exists")
    return dict(case=CASE,scale_id="simbench_power_L0",N=N,K_op=K,sentinel_count=COUNT,candidate_capacity=CAPACITY,
        physical_dtype="int64",budgets=list(BUDGETS),seed_sequence=list(SEED),output=(OUTPUT/CASE).as_posix())


def binding_definition():
    return dict(schema=NAME,target=specification(),adoption=ADOPTION,
        baseline_extra_mandatory_physical_ids=[],rng="Generator(PCG64(SeedSequence(seed_fields)))",
        sample="choice(N,size=ceil(N/10),replace=False); one draw; sorted original-row sentinel storage",
        candidate_order="original_ranking_with_sampled_sentinels_removed",
        constrained_full_order="candidate_order_followed_by_sentinels_in_original_ranking_order",
        execution=dict(cpu_cores=1,ram_mib=1024,virtual_limit_bytes=MEMORY_BYTES,timeout_seconds=300,
            blas_threads=1,allowed_nodes=list(NODES),max_auto_retry=0,result_sync=False),
        guidance_members_read=["bus_ids","complete_ranking","ranked_bus_ids"],
        training_histories_remain_in_existing_fit=True,validation_or_future_read=False,
        basis_or_scientific_observation_arrays_read=False,graph_K_ranking_or_model_refit=False,
        old_EPA_or_three_case_partitions_changed=False,
        output_policy="six_identity_arrays_server_only; complete_json_at_most32768B_contains195_sentinel_IDs")


def load_math():
    return dict(rng="numpy.random.Generator(PCG64(SeedSequence))",numpy=np.__version__)


def source_inputs(case=CASE):
    specification(case)
    return dict(guidance_manifest=dict(path=(GUIDANCE/"manifest.json").as_posix(),max_bytes=65536),
        guidance_identity_members=dict(path=(GUIDANCE/"guidance.npz").as_posix(),max_bytes=8*1024**2,
            members=["bus_ids","complete_ranking","ranked_bus_ids"]),
        ranking=dict(path=(GUIDANCE/"ranking.npy").as_posix(),max_bytes=N*8+65536),
        boundary_ids=dict(path=(TRAINING/"bus_ids.npy").as_posix(),max_bytes=N*8+512))


def bind_metadata(record):
    placement=record.get("detector_placement",{}); ranking=placement.get("ranking_manifest",{}); spectral=record.get("spectral_analysis",{})
    if (record.get("schema")!=GUIDANCE_SCHEMA or record.get("scale_id")!="simbench_power_L0"
            or record.get("graph_artifact",{}).get("mode")!="deployment_all_train"
            or (spectral.get("K_op"),spectral.get("complete_spectrum"),spectral.get("resolved"))!=(K,True,True)
            or placement.get("deployable_capacity")!=N
            or (ranking.get("basis",{}).get("node_count"),ranking.get("basis",{}).get("K_op"))!=(N,K)
            or ranking.get("node_policy",{}).get("mandatory_nodes")!=[]
            or ranking.get("node_policy",{}).get("reserved_nodes")!=[]
            or ranking.get("ranking",{}).get("complete_permutation") is not True):
        raise ValueError("accepted own all-training guidance identity differs")
    declarations=record.get("artifacts",{}).get("guidance.npz",{}).get("arrays",{})
    if any(declarations.get(name)!=dict(shape=[N],dtype="int64") for name in ("bus_ids","complete_ranking","ranked_bus_ids")):
        raise ValueError("saved SimBench physical-ID/ranking declaration differs")


def read_inputs():
    paths=source_inputs()
    def checked(role):
        item=paths[role];path=Path(item["path"])
        if not 0<path.stat().st_size<=item["max_bytes"]: raise ValueError("bound identity source absent/oversized: "+role)
        return path
    bind_metadata(json.loads(checked("guidance_manifest").read_text(encoding="utf-8")))
    # NpzFile is lazy: the spectral basis and all other members remain unopened.
    with np.load(checked("guidance_identity_members"),allow_pickle=False) as archive:
        ids,order,ranked_ids=(archive[key] for key in ("bus_ids","complete_ranking","ranked_bus_ids"))
    ranking=np.load(checked("ranking"),allow_pickle=False)
    boundary=np.load(checked("boundary_ids"),allow_pickle=False)
    if not np.array_equal(ranking,order): raise ValueError("own saved ranking and guidance ranking differ")
    return ids,boundary,ranking,ranked_ids


def select_partition(physical_ids,boundary_ids,ranking,ranked_ids):
    if (physical_ids.shape!=(N,) or physical_ids.dtype!=np.int64 or len(np.unique(physical_ids))!=N
            or boundary_ids.dtype!=physical_ids.dtype or not np.array_equal(boundary_ids,physical_ids)
            or ranking.shape!=(N,) or ranking.dtype!=np.int64 or not np.array_equal(np.sort(ranking),np.arange(N,dtype=np.int64))
            or ranked_ids.dtype!=physical_ids.dtype or not np.array_equal(ranked_ids,physical_ids[ranking])
            or COUNT!=(N+9)//10 or CAPACITY!=N-COUNT or max(BUDGETS)>CAPACITY):
        raise ValueError("own training axis/ranking or adopted count/budget differs")
    rng=np.random.Generator(np.random.PCG64(np.random.SeedSequence(SEED)))
    sentinels=np.sort(rng.choice(N,size=COUNT,replace=False)).astype(np.int64,copy=False)
    excluded=np.zeros(N,dtype=np.bool_);excluded[sentinels]=True
    candidates=ranking[~excluded[ranking]]
    constrained=np.concatenate((candidates,ranking[excluded[ranking]])).astype(np.int64,copy=False)
    arrays=dict(candidate_row_positions=candidates,candidate_physical_ids=physical_ids[candidates],
        fixed_sentinel_row_positions=sentinels,fixed_sentinel_physical_ids=physical_ids[sentinels],
        constrained_ranking_rows=constrained,constrained_ranked_physical_ids=physical_ids[constrained])
    summary=dict(specification(),fixed_sentinel_row_positions=sentinels.tolist(),fixed_sentinel_physical_ids=physical_ids[sentinels].tolist(),
        baseline_extra_mandatory_physical_ids=[],rng="PCG64",draws=1,partition_disjoint_complete=True,
        candidate_relative_order_preserved=True,original_budgets_all_feasible=True,original_ranking_recomputed=False)
    return arrays,summary


def publish(task,node,resources):
    directory=Path(OUTPUT/CASE);directory.mkdir(parents=True,exist_ok=False)
    arrays,summary=select_partition(*read_inputs())
    for name,value in arrays.items():
        with (directory/(name+".npy")).open("xb") as stream:np.save(stream,value,allow_pickle=False)
    report=dict(schema=NAME,state=STATE,case=CASE,scheduler_task_id=task,node=node,uid=1004,gid=1008,
        adoption=ADOPTION,summary=summary,source_inputs=source_inputs(),
        artifacts={name+".npy":dict(shape=list(value.shape),dtype=str(value.dtype)) for name,value in arrays.items()},
        runtime=dict(python=sys.version.split()[0],numpy=np.__version__),start_resources=resources,
        training_identity_and_ranking_arrays_read=True,basis_or_scientific_observation_arrays_read=False,
        validation_or_future_read=False,graph_K_ranking_or_model_refit=False,old_EPA_or_three_case_partitions_changed=False,
        training_histories_remain_in_existing_fit=True,service_threshold_or_final_sensor_count_selected=False,scientific_acceptance=False)
    body=(json.dumps(report,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
    if len(body)>32768:raise RuntimeError("SimBench identity summary exceeds32768B")
    with (directory/"complete.json").open("xb") as stream:stream.write(body)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--write",action="store_true");args=parser.parse_args(argv)
    if not args.write:print(json.dumps(dict(state="PREPARED_NOT_EXECUTED",binding=binding_definition())));return 0
    node,task=socket.gethostname().split(".",1)[0],os.environ.get("SCHEDULEURM_TASK_ID","")
    if (json.loads(Path(SNAPSHOT/(NAME+".json")).read_text(encoding="utf-8"))!=binding_definition()
            or node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or re.fullmatch(r"t\d+",task) is None
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve()!=Path(ROOT).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+".py")).resolve() or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or (sys.version.split()[0],np.__version__)!=("3.10.14","2.1.3")
            or any(os.environ.get(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
        raise RuntimeError("fixed Scheduleurm account/source/runtime/BLAS1 context required")
    memory=next(int(x.split()[1]) for x in Path("/proc/meminfo").read_text().splitlines() if x.startswith("MemAvailable:"))
    affinity=len(os.sched_getaffinity(0))
    if memory<MEMORY_BYTES//1024 or affinity<1:raise RuntimeError("training-ID partition requires1CPU and1GiB live memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,MEMORY_BYTES))
    report=publish(task,node,dict(mem_available_kib=memory,affinity_cpu_count=affinity,virtual_limit_bytes=MEMORY_BYTES))
    print(json.dumps(dict(state=report["state"],complete=(OUTPUT/CASE/"complete.json").as_posix())),flush=True);return 0


if __name__=="__main__":raise SystemExit(main())
