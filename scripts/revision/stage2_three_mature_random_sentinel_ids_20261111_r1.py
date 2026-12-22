"""One adopted fixed random sentinel partition on three saved training ID axes."""
from __future__ import annotations
import argparse
import copy
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

import numpy as np

NAME = "stage2_three_mature_random_sentinel_ids_20261111_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = ROOT.parent / "conda_envs/scomp-py310/bin/python"
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
CASE, RANKING = "three_cases", "stage1b_full_training_complete_ranking_20261020_r1"
ADOPTION = "logs/stage2_three_mature_random_sentinel_policy_adopted_20261111_r1.json"
MEMORY_BYTES, ROOT_SEED = 1024**3, 20261111
NODES = tuple("node%03d" % i for i in range(1,7))
COHORTS = {
    "eea_l0": dict(N=146,K_op=103,sentinel_count=15,case_index=101,physical_dtype="<U7",ranking_case="eea_l0",
        ranking_task="t11468",graph_task="t7273",scale_id="eea_hourly_pm25_germany_L0",
        graph="stage1b_eea_air_graph_20261017_r1__full_training",boundary="stage1b_eea_germany_calendar_boundary_20261017_r1",
        budgets=[3,7,15,22,29,44,52,73,77,102,103,129],original_above_capacity_requests=4),
    "webtris_l0": dict(N=743,K_op=123,sentinel_count=75,case_index=102,physical_dtype="<U5",ranking_case="webtris_l0",
        ranking_task="t11469",graph_task="t8397",scale_id="webtris_m25_L0",
        graph="stage1b_webtris_traffic_graph_20261018_r1__full_training",boundary="stage1b_webtris_m25_training_boundary_20261017_r1",
        budgets=[15,37,62,74,92,111,123,149,154,185,223,246,369,372,492,520],original_above_capacity_requests=0),
    "tamu_load_l0": dict(N=1125,K_op=951,sentinel_count=113,case_index=103,physical_dtype="int64",ranking_case="tamu_load",
        ranking_task="t11470",graph_task="t10578",scale_id="tamu_load_N1125",
        graph="stage1b_tamu_load_training_graph_20261018_r1__full_training",boundary="stage1b_tamu_load_calendar_boundary_20261018_r1",
        budgets=[23,56,113,169,225,338,476,563,713,788,951],original_above_capacity_requests=5)}


def binding_definition():
    return dict(schema=NAME,case=CASE,cohorts=copy.deepcopy(COHORTS),adoption=ADOPTION,root_seed=ROOT_SEED,
        seed_fields=["root_seed","case_index",0],rng="Generator(PCG64(SeedSequence(seed_fields)))",
        sample="choice(N,size=ceil(N/10),replace=False); one draw, then ascending original row order for sentinel storage",
        baseline_extra_mandatory_physical_ids=[],candidate_order="original_ranking_with_sampled_sentinels_removed",
        constrained_full_order="candidate_order_followed_by_sentinels_in_original_ranking_order",
        output=(OUTPUT/CASE).as_posix(),execution=dict(cpu_cores=1,ram_mib=1024,virtual_limit_bytes=MEMORY_BYTES,
            timeout_seconds=300,blas_threads=1,allowed_nodes=list(NODES),max_auto_retry=0,result_sync=False),
        validation_or_future_read=False,graph_K_ranking_or_model_refit=False,old_EPA_policy_changed=False,
        output_policy="all_arrays_server_only; summary_at_most32768B_contains203_sentinel_IDs_not_all_candidate_IDs")


def cohort_inputs(case):
    s=COHORTS[case];rank=ROOT/"data"/(RANKING+"__"+s["ranking_case"])
    size=s["N"]*np.dtype(s["physical_dtype"]).itemsize+512
    return dict(ranking_complete=dict(path=(rank/"complete.json").as_posix(),max_bytes=32768),
        physical_ids=dict(path=(ROOT/"data"/s["graph"]/"node_ids.npy").as_posix(),max_bytes=size),
        boundary_ids=dict(path=(ROOT/"data"/s["boundary"]/"full_training/node_ids.npy").as_posix(),max_bytes=size),
        ranking=dict(path=(rank/"ranking.npy").as_posix(),max_bytes=s["N"]*8+512),
        ranked_ids=dict(path=(rank/"ranked_node_ids.npy").as_posix(),max_bytes=size))


def source_inputs():
    return {case+"__"+role:item for case in COHORTS for role,item in cohort_inputs(case).items()}


def bind_metadata(case, complete):
    s=COHORTS[case];summary=complete.get("summary",{});paths=cohort_inputs(case)
    if ((complete.get("schema"),complete.get("state"),complete.get("scheduler_task_id"),complete.get("case"),
            complete.get("view"),complete.get("scale_id"),complete.get("original_graph_task")) !=
            (RANKING,"FULL_TRAINING_COMPLETE_ROW_RANKING_PUBLISHED_ONLY",s["ranking_task"],s["ranking_case"],"full_training",s["scale_id"],s["graph_task"])
            or (summary.get("N"),summary.get("K_op"),summary.get("node_id_dtype"),summary.get("complete_permutation"),
                summary.get("all_budgets_use_prefix_of_this_one_ranking")) != (s["N"],s["K_op"],s["physical_dtype"],True,True)
            or summary.get("mandatory_nodes")!=[] or summary.get("reserved_nodes")!=[]
            or complete.get("held_or_future_read") is not False
            or complete.get("inputs",{}).get("original_node_axis")!=paths["physical_ids"]["path"]
            or complete.get("inputs",{}).get("boundary_node_axis")!=paths["boundary_ids"]["path"]
            or complete.get("artifacts",{}).get("ranking.npy")!=dict(shape=[s["N"]],dtype="int64")
            or complete.get("artifacts",{}).get("ranked_node_ids.npy")!=dict(shape=[s["N"]],dtype=s["physical_dtype"])):
        raise ValueError("own accepted original training ranking/physical-axis binding differs")


def select_partition(case, physical_ids, boundary_ids, ranking, ranked_ids):
    s=COHORTS[case];n=s["N"];count=s["sentinel_count"]
    if (physical_ids.shape!=(n,) or physical_ids.dtype!=np.dtype(s["physical_dtype"]) or len(np.unique(physical_ids))!=n
            or boundary_ids.dtype!=physical_ids.dtype or not np.array_equal(boundary_ids,physical_ids)
            or ranking.shape!=(n,) or ranking.dtype!=np.int64 or not np.array_equal(np.sort(ranking),np.arange(n,dtype=np.int64))
            or ranked_ids.dtype!=physical_ids.dtype or not np.array_equal(ranked_ids,physical_ids[ranking])
            or count!=(n+9)//10 or max(s["budgets"])>n-count):
        raise ValueError("own training IDs/permutation or adopted count/budget differs")
    rng=np.random.Generator(np.random.PCG64(np.random.SeedSequence([ROOT_SEED,s["case_index"],0])))
    sentinels=np.sort(rng.choice(n,size=count,replace=False)).astype(np.int64,copy=False)
    excluded=np.zeros(n,dtype=np.bool_);excluded[sentinels]=True
    candidates=ranking[~excluded[ranking]]
    constrained=np.concatenate((candidates,ranking[excluded[ranking]])).astype(np.int64,copy=False)
    arrays=dict(candidate_row_positions=candidates,candidate_physical_ids=physical_ids[candidates],
        fixed_sentinel_row_positions=sentinels,fixed_sentinel_physical_ids=physical_ids[sentinels],
        constrained_ranking_rows=constrained,constrained_ranked_physical_ids=physical_ids[constrained])
    summary=dict(case=case,N=n,K_op=s["K_op"],ranking_task=s["ranking_task"],candidate_capacity=len(candidates),
        fixed_sentinel_count=count,seed_sequence=[ROOT_SEED,s["case_index"],0],rng="PCG64",draws=1,
        fixed_sentinel_row_positions=sentinels.tolist(),fixed_sentinel_physical_ids=physical_ids[sentinels].tolist(),
        baseline_extra_mandatory_physical_ids=[],original_budgets=s["budgets"],original_above_capacity_requests=s["original_above_capacity_requests"],
        original_ranking_recomputed=False,candidate_relative_order_preserved=True,partition_disjoint_complete=True,
        original_budgets_all_feasible=True,training_identity_metadata_only=True)
    return arrays,summary


def read_inputs(case):
    inputs=cohort_inputs(case)
    def checked(role):
        item=inputs[role];path=Path(item["path"])
        if not path.is_file() or not 0<path.stat().st_size<=item["max_bytes"]: raise RuntimeError("bound training identity asset absent/oversized: "+role)
        return path
    bind_metadata(case,json.loads(checked("ranking_complete").read_text(encoding="utf-8")))
    return {role:np.load(checked(role),allow_pickle=False) for role in ("physical_ids","boundary_ids","ranking","ranked_ids")}


def publish(task,node,resources):
    output=Path(OUTPUT/CASE);output.mkdir(parents=True,exist_ok=False);rows=[]
    for case in COHORTS:
        arrays,summary=select_partition(case,**read_inputs(case));directory=output/case;directory.mkdir()
        for name,value in arrays.items():
            with (directory/(name+".npy")).open("xb") as stream:np.save(stream,value,allow_pickle=False)
        summary["artifacts"]={name+".npy":dict(shape=list(value.shape),dtype=str(value.dtype)) for name,value in arrays.items()}
        rows.append(summary)
    report=dict(schema=NAME,state="ADOPTED_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY",case=CASE,
        scheduler_task_id=task,node=node,uid=1004,gid=1008,adoption=ADOPTION,results=rows,
        total_training_stations=sum(s["N"] for s in COHORTS.values()),total_sentinel_stations=sum(s["sentinel_count"] for s in COHORTS.values()),
        runtime=dict(python=sys.version.split()[0],numpy=np.__version__),start_resources=resources,source_inputs=source_inputs(),
        training_ID_and_ranking_arrays_read=True,scientific_observation_arrays_read=False,validation_coverage_or_errors_read=False,
        future_read=False,graph_K_ranking_or_model_refit=False,old_EPA_policy_changed=False,
        candidate_arrays_returned_locally=False,service_threshold_or_final_sensor_count_selected=False,scientific_acceptance=False)
    body=(json.dumps(report,sort_keys=True,allow_nan=False,separators=(",",":"))+"\n").encode()
    if len(body)>32768:raise RuntimeError("three-case sentinel summary exceeds32768B")
    with (output/"complete.json").open("xb") as stream:stream.write(body)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--write",action="store_true");args=parser.parse_args(argv)
    if not args.write:print(json.dumps(dict(state="PREPARED_NOT_EXECUTED",binding=binding_definition())));return 0
    if json.loads(Path(SNAPSHOT/(NAME+".json")).read_text(encoding="utf-8"))!=binding_definition():raise RuntimeError("installed adopted-ID configuration differs")
    node,task=socket.gethostname().split(".",1)[0],os.environ.get("SCHEDULEURM_TASK_ID","")
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or re.fullmatch(r"t\d+",task) is None
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve()!=Path(ROOT).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+".py")).resolve() or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or (sys.version.split()[0],np.__version__)!=("3.10.14","2.1.3")
            or any(os.environ.get(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
        raise RuntimeError("fixed Scheduleurm compute-node/source/runtime/BLAS1 context required")
    memory=next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"));affinity=len(os.sched_getaffinity(0))
    if memory<MEMORY_BYTES//1024 or affinity<1:raise RuntimeError("three-case IDs require1CPU and1GiB live memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,MEMORY_BYTES))
    report=publish(task,node,dict(mem_available_kib=memory,affinity_cpu_count=affinity,virtual_limit_bytes=MEMORY_BYTES))
    print(json.dumps(dict(state=report["state"],complete=(OUTPUT/CASE/"complete.json").as_posix())),flush=True);return 0


if __name__=="__main__":raise SystemExit(main())
